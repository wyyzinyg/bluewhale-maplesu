package com.maplesu.core.ui.screen.home

import android.content.ContentValues
import android.content.Context
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.system.Os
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
                0xf05368c0 -> v3 = true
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
    @Suppress("DEPRECATION")
    val info = context.packageManager.getPackageInfo(context.packageName, 0)
    val signature = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
        val signing = info.signingInfo
        signing?.apkContentsSigners?.firstOrNull()
            ?: signing?.signingCertificateHistory?.firstOrNull()
    } else {
        @Suppress("DEPRECATION") info.signatures?.firstOrNull()
    } ?: return@runCatching "unavailable"
    hex(MessageDigest.getInstance("SHA-256").digest(signature.toByteArray()))
}.getOrElse { "unavailable" }

private fun seccompText(state: HomeUiState): String {
    val direct = runCatching {
        File("/proc/self/status").readLines()
            .firstOrNull { it.startsWith("Seccomp:") }
            ?.substringAfter(':')
            ?.trim()
    }.getOrNull()
    val mapped = when (state.systemInfo.seccompStatus) {
        -1 -> "not supported"
        0 -> "disabled"
        1 -> "strict"
        2 -> "filter"
        else -> "unknown"
    }
    return if (direct.isNullOrBlank()) mapped else "$direct ($mapped)"
}

private fun conclusion(snapshot: RootDiagnosticsSnapshot): String = when {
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

internal fun formatRootDiagnosticsReport(snapshot: RootDiagnosticsSnapshot): String = buildString {
    appendLine("BluefishSU Root diagnostics")
    appendLine("generated=${formatTime(snapshot.generatedAt)}")
    appendLine()
    appendLine("A. Manager identity")
    appendLine("packageName=${snapshot.packageName}")
    appendLine("versionName=${snapshot.versionName}")
    appendLine("versionCode=${snapshot.versionCode}")
    appendLine("certificateSha256=${snapshot.certificateSha256}")
    appendLine("apkSigningV2=${snapshot.hasV2}")
    appendLine("apkSigningV3=${snapshot.hasV3}")
    if (snapshot.signingError != null) appendLine("apkSigningError=${snapshot.signingError}")
    appendLine("assets/ksu_manager_gen2=${snapshot.gen2Asset}")
    appendLine("apkPath=${snapshot.apkPath}")
    appendLine()
    appendLine("B. Kernel / privilege layer")
    appendLine("uname -r=${snapshot.kernelRelease}")
    appendLine("KMI=${snapshot.kmi}")
    appendLine("/proc/modules=${snapshot.modules}")
    appendLine("/dev/dfm6=${snapshot.dfm6}")
    appendLine("/dev/dfme0=${snapshot.dfme0}")
    appendLine("/dev/dfme1=${snapshot.dfme1}")
    appendLine("/dev/dfme2=${snapshot.dfme2}")
    appendLine("/data/adb/ksud:")
    appendLine("  ${snapshot.adbKsud.reportLine()}")
    appendLine("/data/user_de/0/df.root/ksud:")
    appendLine("  ${snapshot.userDeKsud.reportLine()}")
    appendLine("ksud --version=${snapshot.ksudVersion}")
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
