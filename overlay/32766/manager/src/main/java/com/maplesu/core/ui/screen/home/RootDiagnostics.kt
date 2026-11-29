package com.maplesu.core.ui.screen.home

import android.content.ContentValues
import android.content.Context
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.system.Os
import dev.maplesu.manager.ksu.KsuCommands
import dev.maplesu.manager.ksu.KsuRootChannel
import java.io.File
import java.io.RandomAccessFile
import java.security.MessageDigest
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.TimeUnit
import kotlin.math.min

/**
 * One Root/environment probe event. The buffer is intentionally in memory only:
 * the user decides when to copy/export it, and package/certificate data never
 * reaches Logcat through this path.
 */
internal data class RootDiagnosticEvent(
    val atMillis: Long,
    val stage: String,
    val result: String,
    val detail: String = "",
)

internal object RootDiagnosticEvents {
    private const val LIMIT = 50
    private val events = ArrayDeque<RootDiagnosticEvent>()

    @Synchronized
    fun record(stage: String, result: String, detail: String = "") {
        events.addLast(RootDiagnosticEvent(System.currentTimeMillis(), stage, result, detail))
        while (events.size > LIMIT) events.removeFirst()
    }

    @Synchronized
    fun snapshot(): List<RootDiagnosticEvent> = events.toList()
}

internal data class RootFileProbe(
    val path: String,
    val exists: Boolean,
    val size: Long?,
    val sha256: String?,
    val canExecute: Boolean,
    val error: String?,
)

internal data class RootDiagnosticsSnapshot(
    val generatedAt: Long,
    val packageName: String,
    val versionName: String,
    val versionCode: Long,
    val apkPath: String,
    val certificateSha256: String,
    val hasV2: Boolean,
    val hasV3: Boolean,
    val signingError: String?,
    val gen2Asset: Boolean,
    val kernelRelease: String,
    val kmi: String,
    val modules: String,
    val dfm6: Boolean,
    val dfme0: Boolean,
    val dfme1: Boolean,
    val dfme2: Boolean,
    val adbKsud: RootFileProbe,
    val userDeKsud: RootFileProbe,
    val ksudVersion: String,
    val ksudProcess: String,
    val systemSuAttempt: String,
    val suDashCId: String,
    val sucompatEffective: Boolean,
    val ksuRootChannelLastError: String,
    val suReadiness: String,
    val isManager: Boolean,
    val isRootAvailable: Boolean,
    val isLateLoadMode: Boolean,
    val environmentFailure: String,
    val hiddenConfirming: Boolean,
    val environmentChecking: Boolean,
    val litePending: Boolean,
    val selinux: String,
    val seccomp: String,
    val events: List<RootDiagnosticEvent>,
    val conclusion: String,
    val error: String? = null,
)

private data class SigningSchemes(
    val hasV2: Boolean,
    val hasV3: Boolean,
    val error: String?,
)

private data class HashCacheEntry(val size: Long, val modified: Long, val sha256: String)

private val hashCache = ConcurrentHashMap<String, HashCacheEntry>()

private fun hex(bytes: ByteArray): String =
    bytes.joinToString("") { "%02x".format(it.toInt() and 0xff) }

private fun sha256(file: File): String {
    val size = file.length()
    val modified = file.lastModified()
    val key = file.absolutePath
    val cached = hashCache[key]
    if (cached != null && cached.size == size && cached.modified == modified) return cached.sha256
    val digest = MessageDigest.getInstance("SHA-256")
    file.inputStream().use { input ->
        val buffer = ByteArray(64 * 1024)
        while (true) {
            val count = input.read(buffer)
            if (count <= 0) break
            digest.update(buffer, 0, count)
        }
    }
    val result = hex(digest.digest())
    hashCache[key] = HashCacheEntry(size, modified, result)
    return result
}

private fun probeFile(path: String): RootFileProbe {
    val file = File(path)
    if (!file.exists()) {
        return RootFileProbe(path, false, null, null, false, null)
    }
    var error: String? = null
    val size = runCatching { file.length() }.getOrNull()
    val sha = if (file.isFile && file.canRead()) {
        runCatching { sha256(file) }.onFailure { error = it.javaClass.simpleName }.getOrNull()
    } else {
        error = "unreadable"
        null
    }
    val canExecute = runCatching { file.canExecute() }.getOrDefault(false)
    return RootFileProbe(path, true, size, sha, canExecute, error)
}

private fun readText(path: String): String? =
    runCatching { File(path).readText() }.getOrNull()

private fun modulesState(): String {
    val text = readText("/proc/modules") ?: return "unreadable"
    val loaded = text.lineSequence()
        .mapNotNull { line -> line.substringBefore(' ').takeIf { it.isNotBlank() } }
        .toSet()
    return listOf("kernelsu", "dfroot", "maplesu_vr").joinToString(" · ") { name ->
        "$name=${if (name in loaded) "present" else "absent"}"
    }
}

private data class SucompatProbe(
    val attempt: String,
    val id: String,
    val effective: Boolean,
)

/** Directly executes `/system/bin/su -c id`; no File.exists() gate. */
private fun probeSucompat(): SucompatProbe {
    val command = KsuCommands.suCompatCommand("id")
    return runCatching {
        val process = ProcessBuilder(command).redirectErrorStream(true).start()
        process.outputStream.close()
        val finished = process.waitFor(3, TimeUnit.SECONDS)
        if (!finished) {
            process.destroyForcibly()
            return@runCatching SucompatProbe("${command.first()} -c id: timeout", "", false)
        }
        val output = process.inputStream.bufferedReader().use { it.readText() }.trim()
        SucompatProbe(
            attempt = "${command.first()} -c id: exit=${process.exitValue()}",
            id = output.take(500),
            effective = output.contains("uid=0"),
        )
    }.getOrElse {
        SucompatProbe(
            attempt = "${command.first()} -c id: start_failed=${it.javaClass.simpleName}:${it.message}",
            id = "",
            effective = false,
        )
    }
}

private fun scanKsudProcess(): String {
    val proc = File("/proc")
    val entries = runCatching { proc.listFiles() }.getOrNull() ?: return "unreadable"
    var readAny = false
    var found = false
    for (entry in entries) {
        if (!entry.isDirectory || entry.name.toIntOrNull() == null) continue
        val cmdline = runCatching { File(entry, "cmdline").readBytes() }.getOrNull() ?: continue
        if (cmdline.isEmpty()) continue
        readAny = true
        val command = cmdline.toString(Charsets.UTF_8).replace('\u0000', ' ').trim()
        if (command.contains("ksud")) {
            found = true
            break
        }
    }
    return when {
        found -> "found"
        readAny -> "not found"
        else -> "unreadable"
    }
}

private fun readKsudVersion(path: String): String {
    if (!File(path).exists()) return "not present"
    return runCatching {
        val process = ProcessBuilder(path, "--version").redirectErrorStream(true).start()
        val finished = process.waitFor(2, TimeUnit.SECONDS)
        if (!finished) {
            process.destroyForcibly()
            return@runCatching "timeout"
        }
        val output = process.inputStream.bufferedReader().use { it.readText() }.trim()
        "exit=${process.exitValue()} ${output.take(300)}".trim()
    }.getOrElse { "error=${it.javaClass.simpleName}" }
}

private fun kmiFor(release: String): String {
    // Match the longer suffix first: 6.12 must not be mistaken for 6.1.
    val pair = listOf("6.18", "6.12", "6.6", "5.10", "5.15", "6.1")
        .firstOrNull { release.contains(it) } ?: return "unknown"
    val android = when (pair) {
        "5.10" -> "android12"
        "5.15" -> "android13"
        "6.1" -> "android14"
        "6.6" -> "android15"
        "6.12" -> "android16"
        "6.18" -> "android17"
        else -> "android?"
    }
    return "$android-$pair"
}

/**
 * Parses the APK Signing Block only. KernelSU's `apk_sign.c` accepts the v2 block
 * (`0x7109871a`) and does not fall back to v3 (`0xf05368c0`); showing both is the
 * whole point of this diagnostic.
 */
private fun signingSchemes(apkPath: String): SigningSchemes = runCatching {
    RandomAccessFile(apkPath, "r").use { apk ->
        val length = apk.length()
        if (length < 32) return@runCatching SigningSchemes(false, false, "APK too small")
        val tailSize = min(length, 64 * 1024L).toInt()
        val tail = ByteArray(tailSize)
        apk.seek(length - tailSize)
        apk.readFully(tail)
        var eocd = -1
        for (index in tail.size - 22 downTo 0) {
            if (le32(tail, index) == 0x06054b50) {
                eocd = index
                break
            }
        }
        if (eocd < 0) return@runCatching SigningSchemes(false, false, "EOCD not found")
        val centralDir = le32(tail, eocd + 16).toLong() and 0xffffffffL
        if (centralDir < 32 || centralDir > length) {
            return@runCatching SigningSchemes(false, false, "bad central directory offset")
        }
        apk.seek(centralDir - 24)
        val footer = ByteArray(24)
        apk.readFully(footer)
        val blockSize = le64(footer, 0)
        if (blockSize < 24 || blockSize > 64L * 1024 * 1024) {
            return@runCatching SigningSchemes(false, false, "bad APK Signing Block size $blockSize")
        }
        val magic = footer.copyOfRange(8, 24).toString(Charsets.US_ASCII)
        if (magic != "APK Sig Block 42") {
            return@runCatching SigningSchemes(false, false, "APK Signing Block magic missing")
        }
        val total = blockSize + 8
        val start = centralDir - total
        if (start < 0 || total > Int.MAX_VALUE) {
            return@runCatching SigningSchemes(false, false, "APK Signing Block out of range")
        }
        apk.seek(start)
        val block = ByteArray(total.toInt())
        apk.readFully(block)
        var position = 8
        val end = block.size - 24
        var v2 = false
        var v3 = false
        while (position + 12 <= end) {
            val pairLength = le64(block, position)
            if (pairLength < 4 || pairLength > Int.MAX_VALUE) break
            val next = position + 8 + pairLength.toInt()
            if (next > end) break
            when (le32(block, position + 8)) {
                0x7109871a -> v2 = true
                0xf05368c0.toInt() -> v3 = true
            }
            position = next
        }
        SigningSchemes(v2, v3, null)
    }
}.getOrElse { SigningSchemes(false, false, it.javaClass.simpleName + ": " + it.message) }

private fun le32(data: ByteArray, offset: Int): Int =
    (data[offset].toInt() and 0xff) or
        ((data[offset + 1].toInt() and 0xff) shl 8) or
        ((data[offset + 2].toInt() and 0xff) shl 16) or
        ((data[offset + 3].toInt() and 0xff) shl 24)

private fun le64(data: ByteArray, offset: Int): Long {
    var value = 0L
    for (index in 0 until 8) {
        value = value or ((data[offset + index].toLong() and 0xffL) shl (8 * index))
    }
    return value
}

private fun certificateSha256(context: Context): String = runCatching {
    val pm = context.packageManager
    val flags = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
        android.content.pm.PackageManager.GET_SIGNING_CERTIFICATES
    } else {
        @Suppress("DEPRECATION") android.content.pm.PackageManager.GET_SIGNATURES
    }
    val info = pm.getPackageInfo(context.packageName, flags)
    val signature = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
        val signing = info.signingInfo
        signing?.apkContentsSigners?.firstOrNull()
            ?: signing?.signingCertificateHistory?.firstOrNull()
            ?: runCatching {
                @Suppress("DEPRECATION")
                pm.getPackageInfo(context.packageName, android.content.pm.PackageManager.GET_SIGNATURES)
                    .signatures?.firstOrNull()
            }.getOrNull()
    } else {
        @Suppress("DEPRECATION") info.signatures?.firstOrNull()
    } ?: return@runCatching "unavailable"
    hex(MessageDigest.getInstance("SHA-256").digest(signature.toByteArray()))
}.getOrElse { "unavailable" }

private fun systemProp(key: String): String = runCatching {
    val cls = Class.forName("android.os.SystemProperties")
    val get = cls.getMethod("get", String::class.java)
    (get.invoke(null, key) as? String)?.ifBlank { "?" } ?: "?"
}.getOrDefault("error")

private fun seccompText(state: HomeUiState): String {
    val direct = runCatching {
        File("/proc/self/status").readLines()
            .firstOrNull { it.startsWith("Seccomp:") }
            ?.substringAfter(':')
            ?.trim()
    }.getOrNull()
    val mapped = when (state.systemInfo.seccompStatus.toInt()) {
        -1 -> "not supported"
        0 -> "disabled"
        1 -> "strict"
        2 -> "filter"
        else -> "unknown"
    }
    return if (direct.isNullOrBlank()) mapped else "$direct ($mapped)"
}

private fun conclusion(snapshot: RootDiagnosticsSnapshot): String = when {
    // 32766：先判「能 su 但 root 不完整」。半激活时 isManager/SuReadiness 会让人误以为一切正常。
    snapshot.sucompatEffective && !snapshot.adbKsud.exists && !snapshot.userDeKsud.exists ->
        "SU 可执行但 root 层不完整：su -c id 返回 uid=0，但 /data/adb/ksud 不存在、ksud 进程=${snapshot.ksudProcess}。" +
            "这是半激活/临时提权，不能直接写分区或加载模块；请重启后重新越狱，或改用修补 Boot 镜像。"
    // 32764：完整 root 下才报「已认主且 SU 可用」。
    snapshot.isManager && snapshot.suReadiness == "USABLE" ->
        "已认主且 SU 可用：isManager=true，SuReadiness=USABLE，ksud=${snapshot.ksudProcess}，" +
            "本应用域内 su 可直接执行；无需处理。"
    snapshot.isManager && snapshot.suReadiness != "USABLE" ->
        "已认主但 SU 未就绪（isManager=true，SuReadiness=${snapshot.suReadiness}）。先强制停止并重开本应用，或点「重新检测」。"
    !snapshot.hasV2 && snapshot.hasV3 ->
        "APK 只有 v3 签名，KernelSU 只认 v2，管理器不会被认主。需要用 v2 重签。"
    snapshot.dfme2 ->
        "DirtyFrag 调用 ksud late-load 失败（/dev/dfme2 存在）。"
    snapshot.hasV2 && snapshot.dfm6 && snapshot.ksudProcess != "found" ->
        "内核模块已进，但 SU 守护没起来（/dev/dfm6 存在，未扫到 ksud 进程）。"
    snapshot.hasV2 && snapshot.ksudProcess == "found" && snapshot.suReadiness != "USABLE" ->
        "ksud 进程在，但 App 仍无 root。先强制停止并重开本应用，或点「重新检测」。"
    !snapshot.hasV2 && !snapshot.hasV3 ->
        "APK 没有可识别的 v2/v3 签名块，管理器无法完成内核认主。"
    else ->
        "未命中已知断点；请把报告发给维护者，并结合最近检测事件判断。"
}

internal fun collectRootDiagnostics(context: Context, state: HomeUiState): RootDiagnosticsSnapshot {
    RootDiagnosticEvents.record("diagnostics", "collect", "manual")
    val apkPath = context.applicationInfo?.sourceDir.orEmpty()
    val schemes = signingSchemes(apkPath)
    val info = runCatching {
        @Suppress("DEPRECATION")
        context.packageManager.getPackageInfo(context.packageName, 0)
    }.getOrNull()
    val release = runCatching { Os.uname().release }.getOrNull()
        ?: System.getProperty("os.version").orEmpty().ifBlank { "unknown" }
    val versionCode = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
        info?.longVersionCode ?: 0L
    } else {
        @Suppress("DEPRECATION") (info?.versionCode ?: 0).toLong()
    }
    val adbKsud = probeFile("/data/adb/ksud")
    val userDeKsud = probeFile("/data/user_de/0/df.root/ksud")
    val sucompat = probeSucompat()
    val selinux = state.systemInfo.selinuxStatus.takeIf { it != "Unknown" && it.isNotBlank() }
        ?: readText("/proc/self/attr/current")?.trim().orEmpty().ifBlank { "unknown" }
    val snapshot = RootDiagnosticsSnapshot(
        generatedAt = System.currentTimeMillis(),
        packageName = context.packageName,
        versionName = info?.versionName ?: "unknown",
        versionCode = versionCode,
        apkPath = apkPath.ifBlank { "unknown" },
        certificateSha256 = certificateSha256(context),
        hasV2 = schemes.hasV2,
        hasV3 = schemes.hasV3,
        signingError = schemes.error,
        gen2Asset = runCatching {
            context.assets.list("")?.contains("ksu_manager_gen2") == true ||
                context.assets.open("ksu_manager_gen2").use { true }
        }.getOrDefault(false),
        kernelRelease = release,
        kmi = kmiFor(release),
        modules = modulesState(),
        dfm6 = File("/dev/dfm6").exists(),
        dfme0 = File("/dev/dfme0").exists(),
        dfme1 = File("/dev/dfme1").exists(),
        dfme2 = File("/dev/dfme2").exists(),
        adbKsud = adbKsud,
        userDeKsud = userDeKsud,
        ksudVersion = readKsudVersion(
            listOf("/data/adb/ksud", "/data/user_de/0/df.root/ksud")
                .firstOrNull { File(it).exists() } ?: "/data/adb/ksud",
        ),
        ksudProcess = scanKsudProcess(),
        systemSuAttempt = sucompat.attempt,
        suDashCId = sucompat.id,
        sucompatEffective = sucompat.effective,
        ksuRootChannelLastError = KsuRootChannel.lastFailure ?: "none",
        suReadiness = state.rootReadiness?.name ?: "null",
        isManager = state.isManager,
        isRootAvailable = state.isRootAvailable,
        isLateLoadMode = state.isLateLoadMode,
        environmentFailure = state.environmentFailure?.name ?: "null",
        hiddenConfirming = state.hiddenConfirming,
        environmentChecking = state.environmentChecking,
        litePending = state.litePending,
        selinux = selinux,
        seccomp = seccompText(state),
        events = RootDiagnosticEvents.snapshot(),
        conclusion = "",
    )
    return snapshot.copy(conclusion = conclusion(snapshot))
}

private fun formatTime(millis: Long, pattern: String = "yyyy-MM-dd HH:mm:ss"): String =
    SimpleDateFormat(pattern, Locale.US).format(Date(millis))

private fun RootFileProbe.reportLine(): String {
    if (!exists) return "path=$path\n  exists=false"
    return buildString {
        append("path=").append(path).append('\n')
        append("  exists=true size=").append(size ?: "unknown")
        append(" sha256=").append(sha256 ?: "unreadable")
        append(" canExecute=").append(canExecute)
        if (error != null) append(" error=").append(error)
    }
}

internal fun formatRootDiagnosticsReport(snapshot: RootDiagnosticsSnapshot, context: Context? = null): String = buildString {
    appendLine("BluefishSU Root diagnostics")
    appendLine("generated=${formatTime(snapshot.generatedAt)}")
    appendLine()
    appendLine("A. Manager identity")
    appendLine("packageName=${snapshot.packageName}")
    appendLine("versionName=${snapshot.versionName}")
    appendLine("versionCode=${snapshot.versionCode}")
    appendLine("certificateSha256=${snapshot.certificateSha256}" +
        if (snapshot.hasV2 && !snapshot.hasV3) "（v3 未开；v2 指纹见 identity.certSha256）" else "")
    appendLine("apkSigningV2=${snapshot.hasV2}")
    appendLine("apkSigningV3=${snapshot.hasV3}")
    if (snapshot.signingError != null) appendLine("apkSigningError=${snapshot.signingError}")
    appendLine("assets/ksu_manager_gen2=${snapshot.gen2Asset}")
    appendLine("apkPath=${snapshot.apkPath}")
    if (context != null) {
        // 32763：身份自检（A 轨签名 / 包名 / 版本号）；B 轨配置认主看内核 bw-trace.log
        val identity = dev.maplesu.manager.identity.BluefishIdentity.snapshot(context)
        dev.maplesu.manager.identity.IdentityLines.export(identity).forEach { appendLine(it) }
        appendLine("identity.badge=" + dev.maplesu.manager.identity.IdentityLines.badge(identity))
    appendLine("bw_trace=" + runCatching {
        val f = File("/data/local/tmp/bw-trace.log")
        if (f.exists()) "exists size=${f.length()}" else "missing"
    }.getOrDefault("error"))
    appendLine("config_uid_file=" + runCatching {
        val f = File("/data/local/tmp/bluewhale/manager.uid")
        if (f.exists()) "exists size=${f.length()}" else "missing"
    }.getOrDefault("error"))
    val shizukuState = dev.maplesu.manager.jailbreak.ShizukuAccess.probeFast()
    appendLine(
        "shizuku=" + if (shizukuState.running) {
            "alive(real transaction, " + shizukuState.reason + ")"
        } else {
            "down(" + shizukuState.reason + ")"
        },
    )
    appendLine("shizuku_permission=" + if (shizukuState.granted) "granted" else "not granted")
    }
    appendLine()
    appendLine("B. Kernel / privilege layer")
    appendLine("uname -r=${snapshot.kernelRelease}")
    appendLine("KMI=${snapshot.kmi}")
    appendLine("/proc/modules=${snapshot.modules}")
    appendLine("/dev/dfm6=${snapshot.dfm6}")
    appendLine("/dev/dfme0=${snapshot.dfme0}")
    appendLine("/dev/dfme1=${snapshot.dfme1}")
    appendLine("/dev/dfme2=${snapshot.dfme2}")
    appendLine("/dev/df* entries=" + runCatching { File("/dev").list()?.filter { it.startsWith("df") }?.sorted()?.joinToString(",") ?: "none" }.getOrDefault("error"))
    appendLine("data/adb entries=" + runCatching { File("/data/adb").list()?.sorted()?.joinToString(",") ?: "none" }.getOrDefault("error"))
    appendLine("mounts(df/ksu)=" + runCatching { File("/proc/mounts").readLines().filter { it.contains("df") || it.contains("ksu") }.take(5).joinToString(" | ") }.getOrDefault("error"))
    appendLine("kernel=" + runCatching { File("/proc/version").readText().trim() }.getOrDefault("error"))
    appendLine("adb/modules=" + runCatching {
        File("/data/adb/modules").list()?.sorted()?.joinToString(",") { id ->
            val dir = File("/data/adb/modules", id)
            val state = when {
                File(dir, "remove").exists() -> "remove"
                File(dir, "disable").exists() -> "disabled"
                else -> "on"
            }
            "$id($state)"
        } ?: "none"
    }.getOrDefault("error"))
    appendLine("data/adb/ksu=" + runCatching { File("/data/adb/ksu").exists() }.getOrDefault(false))
    appendLine("/dev/dfm6 stat=" + runCatching {
        val f = File("/dev/dfm6")
        "exists=${f.exists()} readable=${f.canRead()} writable=${f.canWrite()} len=${f.length()}"
    }.getOrDefault("error"))
    appendLine("props=" + listOf("ro.build.type", "ro.debuggable", "ro.secure", "ro.build.version.sdk", "ro.product.cpu.abi")
        .joinToString(" ") { "$it=${systemProp(it)}" })
    appendLine("/data/adb/ksud:")
    appendLine("  ${snapshot.adbKsud.reportLine()}")
    appendLine("/data/user_de/0/df.root/ksud:")
    appendLine("  ${snapshot.userDeKsud.reportLine()}")
    appendLine("ksud --version=${snapshot.ksudVersion}")
    appendLine("systemSuAttempt=${snapshot.systemSuAttempt}")
    appendLine("sucompatEffective=${snapshot.sucompatEffective}")
    appendLine("su -c id=${snapshot.suDashCId}")
    appendLine("KsuRootChannel.lastFailure=${snapshot.ksuRootChannelLastError}")
    appendLine()
    appendLine("C. Runtime")
    appendLine("ksudProcess=${snapshot.ksudProcess}")
    appendLine("SuReadiness=${snapshot.suReadiness}")
    appendLine("isManager=${snapshot.isManager}")
    appendLine("isRootAvailable=${snapshot.isRootAvailable}")
    appendLine("isLateLoadMode=${snapshot.isLateLoadMode}")
    appendLine("HomeEnvironmentFailure=${snapshot.environmentFailure}")
    appendLine("hiddenConfirming=${snapshot.hiddenConfirming}")
    appendLine("environmentChecking=${snapshot.environmentChecking}")
    appendLine("litePending=${snapshot.litePending}")
    appendLine("SELinux=${snapshot.selinux}")
    appendLine("Seccomp=${snapshot.seccomp}")
    appendLine()
    appendLine("D. Conclusion")
    appendLine(snapshot.conclusion)
    appendLine("nextStep=" + when {
        snapshot.adbKsud.exists || snapshot.userDeKsud.exists ->
            "ksud 已落盘；若 homepage 仍无 root，查 SU 守护启动（SELinux/权限）"
        snapshot.sucompatEffective ->
            "当前只是半激活 root：su 可执行但 ksud 缺失；重启后重新越狱，或改用修补 Boot 镜像"
        snapshot.dfm6 ->
            "DirtyFrag 半激活：内核节点在、ksud 缺失；重启后重试越狱，或改用修补 Boot 镜像"
        else ->
            "无 root 通道；修补 Boot 镜像是最稳路径"
    })
    appendLine()
    appendLine("E. Recent Root detection events (${snapshot.events.size}/50)")
    if (snapshot.events.isEmpty()) {
        appendLine("(none)")
    } else {
        snapshot.events.forEach { event ->
            append("${formatTime(event.atMillis)} | ${event.stage} | ${event.result}")
            if (event.detail.isNotBlank()) append(" | ${event.detail}")
            appendLine()
        }
    }
    if (snapshot.error != null) {
        appendLine()
        appendLine("collectionError=${snapshot.error}")
    }

    appendLine()
    appendLine("F. Runtime evidence (why the last attempt died)")
    appendLine("logcatAvc=" + logcatGrep("avc: denied", 12))
    appendLine("logcatSeccomp=" + logcatGrep("blocked by seccomp", 6))
    appendLine("logcatKsu=" + logcatGrep("KernelSU:", 8))
    appendLine("hookEvidence=" + hookEvidence())
    appendLine("sysModules=" + sysModules())
    appendLine("pstore=" + pstorePanic())
    appendLine()
    appendLine("G. Provider attempt (what the jailbreak path actually did)")
    appendLine("  " + providerAttempt())
    appendLine("liteEvidence=" + liteEvidenceHint())
}


/**
 * Writes into Download through MediaStore. No storage permission is requested or needed;
 * the caller still copies the text to the clipboard first so export failure never loses it.
 */
internal fun saveRootDiagnosticsToDownloads(context: Context, report: String): android.net.Uri? {
    val name = "BluefishSU-diagnostics-" +
        SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date()) + ".txt"
    val resolver = context.contentResolver
    val values = ContentValues().apply {
        put(MediaStore.MediaColumns.DISPLAY_NAME, name)
        put(MediaStore.MediaColumns.MIME_TYPE, "text/plain")
        put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
        put(MediaStore.MediaColumns.IS_PENDING, 1)
    }
    val uri = runCatching {
        resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
    }.getOrNull() ?: return null
    return runCatching {
        resolver.openOutputStream(uri)?.use { output -> output.write(report.toByteArray(Charsets.UTF_8)) }
            ?: error("openOutputStream returned null")
        val done = ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }
        resolver.update(uri, done, null, null)
        uri
    }.getOrElse {
        runCatching { resolver.delete(uri, null, null) }
        null
    }
}

internal fun reportEventNow(stage: String, result: String, detail: String = "") {
    RootDiagnosticEvents.record(stage, result, detail)
}

internal fun formatDiagnosticTimestamp(millis: Long): String = formatTime(millis)

// 3.22.6-bw：F 段证据采集。全部是只读探针；任一失败只写 error，不抛异常。
private fun logcatGrep(needle: String, limit: Int): String = runCatching {
    val p = ProcessBuilder("logcat", "-d", "-v", "brief")
        .redirectErrorStream(true)
        .start()
    val text = p.inputStream.bufferedReader().use { it.readText() }
    p.waitFor()
    val hits = text.lineSequence().filter { it.contains(needle, ignoreCase = true) }
        .toList().takeLast(limit).map { it.trim() }
    if (hits.isEmpty()) "none" else hits.joinToString(" ~ ")
}.getOrDefault("error")

private fun hookEvidence(): String = runCatching {
    val dirs = listOf(
        "/data/user_de/0/com.blue.whale.mask",
        "/data/user/0/com.blue.whale.mask",
    ).map { java.io.File(it) }
    val names = listOf(
        "maplesu-hook.json",
        "maplesu-hook-attest.json",
        "maplesu-hook-unload.json",
        "maplesu-hook-daemon.json",
        "maplesu-handover.json",
        "maplesu-hook-env.log",
        "maplesu-teardown.log",
    )
    val found = names.filter { n -> dirs.any { java.io.File(it, n).exists() } }
    if (found.isEmpty()) "none" else found.joinToString(",")
}.getOrDefault("error")

private fun sysModules(): String = runCatching {
    val out = java.io.File("/sys/module").listFiles()
        ?.map { it.name }
        ?.filter { it.contains("dfroot") || it.contains("ksu") || it.contains("maplesu") }
        ?: emptyList()
    if (out.isEmpty()) "none" else out.joinToString(",")
}.getOrDefault("error")

private fun pstorePanic(): String = runCatching {
    val dir = java.io.File("/sys/fs/pstore")
    val files = dir.listFiles() ?: return@runCatching "unreachable"
    val first = files.firstOrNull() ?: return@runCatching "empty"
    val text = first.readText()
    val hits = text.lineSequence()
        .filter {
            it.contains("Kernel panic") ||
                it.contains("Unable to handle kernel") ||
                it.contains("BUG: unable to handle") ||
                it.contains("Internal error")
        }
        .take(6).map { it.trim() }.toList()
    if (hits.isEmpty()) "clean(" + first.name + ")" else hits.joinToString(" ~ ")
}.getOrDefault("error")

// 3.22.8-bw：G 段。provider 的证据都在 app 私有目录里，只读、失败只写 error。
private fun providerAttempt(): String = runCatching {
    val roots = listOf(
        "/data/user/0/com.blue.whale.mask/files/jailbreak/attempts",
        "/data/user_de/0/com.blue.whale.mask/files/jailbreak/attempts",
    )
    val dir = roots.asSequence()
        .map { java.io.File(it) }
        .filter { it.isDirectory }
        .flatMap { d ->
            val kids = d.listFiles() ?: return@flatMap emptySequence<java.io.File>()
            kids.asSequence()
        }
        .maxByOrNull { it.lastModified() }
        ?: return@runCatching "none"
    val out = mutableListOf<String>()
    out += "attempt=" + dir.name
    fun head(name: String, max: Int): String {
        val f = java.io.File(dir, name)
        if (!f.isFile) return "missing"
        val t = f.readText().replace("\n", " ")
        return if (t.length <= max) t else t.take(max) + "..."
    }
    fun tail(name: String, count: Int, max: Int): String {
        val f = java.io.File(dir, name)
        if (!f.isFile) return "missing"
        val rows = f.readText().lineSequence().filter { it.isNotBlank() }.toList().takeLast(count)
        if (rows.isEmpty()) return "empty"
        val joined = rows.joinToString(" | ")
        return if (joined.length <= max) joined else joined.take(max) + "..."
    }
    out += "request=" + head("request.json", 240)
    out += "outcome=" + head("caller-outcome.json", 240)
    out += "status=" + head("status.json", 180)
    out += "progress=" + tail("progress.jsonl", 4, 320)
    out += "native=" + tail("native-stage.log", 5, 420)
    out.joinToString("\n  ")
}.getOrDefault("error")

private fun liteEvidenceHint(): String = runCatching {
    val roots = listOf(
        "/data/user/0/com.blue.whale.mask/files",
        "/data/user_de/0/com.blue.whale.mask/files",
    ).map { java.io.File(it) }.filter { it.isDirectory }
    val names = roots.flatMap { d ->
        d.listFiles()?.map { it.name } ?: emptyList<String>()
    }
    val hits = names.filter { n ->
        val l = n.lowercase()
        l.contains("lite") || l.contains("mode_a") || l.contains("cred") ||
            l.contains("maplesu") || l.contains("su_state")
    }
    if (hits.isEmpty()) "none" else hits.distinct().take(8).joinToString(",")
}.getOrDefault("error")

