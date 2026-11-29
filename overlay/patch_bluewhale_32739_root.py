#!/usr/bin/env python3
"""BluefishSU 32739 root-transport fix (applied after patch_bluewhale_32739.py).

1. KsuRootChannel: try /system/bin/su (KernelSU sucompat) first, without any
   File.exists() gate; keep libksud debug su as the last fallback.
2. KsuCommands: add a dedicated sucompat constructor that never goes through
   assertDaemon().
3. SuRootCandidates: add an independent ksu-sucompat:/system/bin/su candidate
   whose argv differs from maplesu-su:ultra, so distinctBy(argv) cannot erase it.
4. RootDiagnostics: expose the /system/bin/su attempt, su -c id, sucompat result
   and KsuRootChannel.lastFailure.
5. Re-enable the Ultra bridge packaging path (the 32738 tree hard-disabled it).
"""
from pathlib import Path
import sys

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "src").resolve()
failures: list[str] = []
changed: list[str] = []

SUCOMPAT = "/system/bin/su"


def read(rel: str) -> str | None:
    path = ROOT / rel
    if not path.is_file():
        failures.append(f"missing file: {rel}")
        return None
    return path.read_text(encoding="utf-8")


def write(rel: str, text: str) -> None:
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if rel not in changed:
        changed.append(rel)


def replace_once(rel: str, old: str, new: str, note: str, count: int = 1) -> None:
    text = read(rel)
    if text is None:
        return
    hits = text.count(old)
    if hits != count:
        failures.append(f"{rel}: {note}: expected {count}, got {hits} -> {old[:80]!r}")
        return
    write(rel, text.replace(old, new))
    print(f"patched {rel}: {note}")


# ── 1. KsuRootChannel ─────────────────────────────────────────────────────
CHANNEL = "manager/src/main/java/dev/maplesu/manager/ksu/KsuRootChannel.kt"
channel = read(CHANNEL)
already = channel is not None and "openSucompat" in channel

if channel is not None and not already:
    replace_once(
        CHANNEL,
        '''    override fun openShell(context: Context): Shell = openShell(context, globalMnt = false)

    override fun openShell(context: Context, globalMnt: Boolean): Shell {
        val daemon = daemonPathProvider(context)
        return openVerified(daemon, globalMnt) { tokens -> launcher.launch(context, tokens) }
    }
''',
        '''    override fun openShell(context: Context): Shell = openShell(context, globalMnt = false)

    override fun openShell(context: Context, globalMnt: Boolean): Shell {
        // 1) KernelSU sucompat: execute /system/bin/su directly. Do not File.exists()
        //    first: the kernel redirects execve even when the path is not visible on disk.
        val sucompatError = try {
            return openSucompat(context, globalMnt)
        } catch (error: IllegalStateException) {
            recordFailure("sucompat:${error.message}")
            error
        }
        // 2) Last fallback: the APK's libksud_ksu.so debug su, with the existing
        //    command-constructor and native isRoot/isAlive validation.
        val daemon = daemonPathProvider(context)
        return try {
            val shell = openVerified(daemon, globalMnt) { tokens -> launcher.launch(context, tokens) }
            recordFailure("sucompat:${sucompatError.message}; libksud:ok")
            shell
        } catch (error: IllegalStateException) {
            recordFailure("sucompat:${sucompatError.message}; libksud:${error.message}")
            throw error
        }
    }

    /**
     * sucompat probe. The command construction is intentionally separate from
     * [KsuCommands.su]; [KsuCommands.assertDaemon] only accepts libksud/ksud and
     * must never reject /system/bin/su.
     */
    private fun openSucompat(context: Context, globalMnt: Boolean): Shell {
        val tokens = try {
            KsuCommands.suCompat(globalMnt)
        } catch (error: Exception) {
            throw unavailable("SUCOMPAT_COMMAND_REJECTED:${error.message}", error)
        }
        val shell = try {
            launcher.launch(context, tokens)
        } catch (error: Exception) {
            throw unavailable("SUCOMPAT_LAUNCH_FAILED:${error.javaClass.simpleName}", error)
        }
        val cause = unusableCause(shell.isRoot, shell.isAlive)
        if (cause != null) {
            runCatching { shell.close() }
            throw unavailable("SUCOMPAT_$cause")
        }
        recordFailure(null)
        return shell
    }
''',
        "KsuRootChannel sucompat-first",
    )
    replace_once(
        CHANNEL,
        '''    companion object {
        /** 失败 token 前缀；`<cause>` 由 [unusableCause] / 起进程失败给出。 */
        const val UNAVAILABLE = "KSU_ROOT_CHANNEL_UNAVAILABLE"
''',
        '''    companion object {
        /** 失败 token 前缀；`<cause>` 由 [unusableCause] / 起进程失败给出。 */
        const val UNAVAILABLE = "KSU_ROOT_CHANNEL_UNAVAILABLE"

        /** Last error seen by any channel instance; diagnostics reads this without opening root. */
        @Volatile private var lastFailureValue: String? = null
        val lastFailure: String? get() = lastFailureValue
        internal fun recordFailure(value: String?) {
            lastFailureValue = value
        }
''',
        "KsuRootChannel lastFailure",
    )

# ── 2. KsuCommands sucompat constructor ───────────────────────────────────
COMMANDS = "manager/src/ksu/java/dev/maplesu/manager/ksu/KsuCommandBackend.kt"
commands = read(COMMANDS)
if commands is not None and "fun suCompat(" not in commands:
    replace_once(
        COMMANDS,
        '''object KsuCommands {
    const val DAEMON_LIB_NAME = "libksud_ksu.so"
''',
        '''object KsuCommands {
    const val DAEMON_LIB_NAME = "libksud_ksu.so"

    /** KernelSU's sucompat entry. It is not a libksud filename and is deliberately
     * excluded from [assertDaemon]. */
    const val SUCOMPAT_PATH = "/system/bin/su"
''',
        "KsuCommands SUCOMPAT_PATH",
    )
    replace_once(
        COMMANDS,
        '''    fun su(daemon: String, globalMount: Boolean): List<String> {
        assertDaemon(daemon)
        return if (globalMount) listOf(daemon, "debug", "su", "-g") else listOf(daemon, "debug", "su")
    }
''',
        '''    /**
     * sucompat shell argv. Do not call [assertDaemon]: that guard intentionally
     * only accepts the APK's libksud and the deployed ksud, and must not reject
     * /system/bin/su. `-M` asks ksud's su implementation for the global mount
     * namespace when the caller needs it.
     */
    fun suCompat(globalMount: Boolean): List<String> =
        if (globalMount) listOf(SUCOMPAT_PATH, "-M") else listOf(SUCOMPAT_PATH)

    /** One-shot sucompat command used by diagnostics; `command` is a single argv. */
    fun suCompatCommand(command: String): List<String> =
        listOf(SUCOMPAT_PATH, "-c", command)

    fun su(daemon: String, globalMount: Boolean): List<String> {
        assertDaemon(daemon)
        return if (globalMount) listOf(daemon, "debug", "su", "-g") else listOf(daemon, "debug", "su")
    }
''',
        "KsuCommands.suCompat",
    )

# ── 3. SuRootCandidates independent source ────────────────────────────────
CANDIDATES = "manager/src/main/java/dev/maplesu/manager/runtime/SuRootCandidates.kt"
candidates = read(CANDIDATES)
if candidates is not None and "ksu-sucompat:" not in candidates:
    replace_once(
        CANDIDATES,
        '''    const val LEGACY_MAPLESU_SU = "/dev/maplesu/bin/su"
    val KSU_SU_PATHS = listOf("/system/bin/su", "/system/xbin/su", "/sbin/su", "/data/adb/ksu/bin/su")
''',
        '''    const val LEGACY_MAPLESU_SU = "/dev/maplesu/bin/su"
    const val SUCOMPAT_PATH = "/system/bin/su"
    val KSU_SU_PATHS = listOf("/system/bin/su", "/system/xbin/su", "/sbin/su", "/data/adb/ksu/bin/su")
''',
        "SuRootCandidates SUCOMPAT_PATH",
    )
    replace_once(
        CANDIDATES,
        '''        fun su(source: String, path: String) {
            add(Candidate(source, listOf(path, "-c", "/system/bin/sh")))
        }
        // Ultra intercepts exec of this path even if stat() cannot see a file. It needs no key.
''',
        '''        fun su(source: String, path: String) {
            add(Candidate(source, listOf(path, "-c", "/system/bin/sh")))
        }
        // Independent sucompat source. Its argv deliberately differs from
        // maplesu-su:ultra below, so distinctBy(argv) cannot merge the two and
        // the readiness log always shows this source when it is probed.
        add(Candidate("ksu-sucompat:$SUCOMPAT_PATH", listOf(SUCOMPAT_PATH)))
        // Ultra intercepts exec of this path even if stat() cannot see a file. It needs no key.
''',
        "SuRootCandidates sucompat candidate",
    )
    replace_once(
        CANDIDATES,
        '''        for (path in KSU_SU_PATHS) {
            su("ksu-su:$path", path)
        }
''',
        '''        for (path in KSU_SU_PATHS) {
            // /system/bin/su is represented by ksu-sucompat above with a distinct argv.
            if (path == SUCOMPAT_PATH) continue
            su("ksu-su:$path", path)
        }
''',
        "SuRootCandidates avoid ksu-su duplicate",
    )

# ── 4. Root diagnostics fields ───────────────────────────────────────────
DIAG = "manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnostics.kt"
diag = read(DIAG)
if diag is not None and "systemSuAttempt" not in diag:
    replace_once(
        DIAG,
        "import android.system.Os\n",
        "import android.system.Os\n"
        "import dev.maplesu.manager.ksu.KsuCommands\n"
        "import dev.maplesu.manager.ksu.KsuRootChannel\n",
        "RootDiagnostics imports Ksu channel",
    )
    replace_once(
        DIAG,
        '''    val ksudVersion: String,
    val ksudProcess: String,
    val suReadiness: String,
''',
        '''    val ksudVersion: String,
    val ksudProcess: String,
    val systemSuAttempt: String,
    val suDashCId: String,
    val sucompatEffective: Boolean,
    val ksuRootChannelLastError: String,
    val suReadiness: String,
''',
        "snapshot sucompat fields",
    )
    replace_once(
        DIAG,
        '''private fun scanKsudProcess(): String {
''',
        '''private data class SucompatProbe(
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
''',
        "probeSucompat",
    )
    replace_once(
        DIAG,
        '''    val selinux = state.systemInfo.selinuxStatus.takeIf { it != "Unknown" && it.isNotBlank() }
''',
        '''    val sucompat = probeSucompat()
    val selinux = state.systemInfo.selinuxStatus.takeIf { it != "Unknown" && it.isNotBlank() }
''',
        "call sucompat probe",
    )
    replace_once(
        DIAG,
        '''        ksudProcess = scanKsudProcess(),
        suReadiness = state.rootReadiness?.name ?: "null",
''',
        '''        ksudProcess = scanKsudProcess(),
        systemSuAttempt = sucompat.attempt,
        suDashCId = sucompat.id,
        sucompatEffective = sucompat.effective,
        ksuRootChannelLastError = KsuRootChannel.lastFailure ?: "none",
        suReadiness = state.rootReadiness?.name ?: "null",
''',
        "snapshot sucompat values",
    )
    replace_once(
        DIAG,
        '''    appendLine("ksud --version=${snapshot.ksudVersion}")
    appendLine()
    appendLine("C. Runtime")
    appendLine("ksudProcess=${snapshot.ksudProcess}")
    appendLine("SuReadiness=${snapshot.suReadiness}")
''',
        '''    appendLine("ksud --version=${snapshot.ksudVersion}")
    appendLine("systemSuAttempt=${snapshot.systemSuAttempt}")
    appendLine("sucompatEffective=${snapshot.sucompatEffective}")
    appendLine("su -c id=${snapshot.suDashCId}")
    appendLine("KsuRootChannel.lastFailure=${snapshot.ksuRootChannelLastError}")
    appendLine()
    appendLine("C. Runtime")
    appendLine("ksudProcess=${snapshot.ksudProcess}")
    appendLine("SuReadiness=${snapshot.suReadiness}")
''',
        "report sucompat fields",
    )

UI = "manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnosticsUi.kt"
ui = read(UI)
if ui is not None and "sucompatEffective" not in ui:
    replace_once(
        UI,
        '''            DiagnosticLine("ksud --version", snapshot.ksudVersion)

            SectionTitle(stringResource(R.string.root_diag_runtime))
            DiagnosticLine("ksud process", snapshot.ksudProcess)
            DiagnosticLine("SuReadiness", snapshot.suReadiness)
''',
        '''            DiagnosticLine("ksud --version", snapshot.ksudVersion)
            DiagnosticLine("/system/bin/su attempt", snapshot.systemSuAttempt)
            DiagnosticLine("sucompat effective", snapshot.sucompatEffective.toString())
            DiagnosticLine("su -c id", snapshot.suDashCId)
            DiagnosticLine("KsuRootChannel last error", snapshot.ksuRootChannelLastError)

            SectionTitle(stringResource(R.string.root_diag_runtime))
            DiagnosticLine("ksud process", snapshot.ksudProcess)
            DiagnosticLine("SuReadiness", snapshot.suReadiness)
''',
        "UI sucompat fields",
    )

# ── 5. Re-enable the real Ultra bridge build ─────────────────────────────
PROPS = "gradle.properties"
props = read(PROPS)
if props is not None:
    if "bluewhaleSkipUltraBridge=true" in props:
        write(PROPS, props.replace("bluewhaleSkipUltraBridge=true",
                                   "bluewhaleSkipUltraBridge=false"))
        print("patched gradle.properties: build and package libmaplesu_ultra_bridge.so")
    elif "bluewhaleSkipUltraBridge=false" in props:
        print("gradle.properties already builds Ultra bridge")
    else:
        failures.append("gradle.properties: bluewhaleSkipUltraBridge switch missing")

# ── verification ─────────────────────────────────────────────────────────
checks = {
    CHANNEL: ["openSucompat", "SUCOMPAT_LAUNCH_FAILED", "lastFailure"],
    COMMANDS: ["SUCOMPAT_PATH", "fun suCompat(", "fun suCompatCommand("],
    CANDIDATES: ["ksu-sucompat:$SUCOMPAT_PATH", "if (path == SUCOMPAT_PATH) continue"],
    DIAG: ["systemSuAttempt", "sucompatEffective", "KsuRootChannel.lastFailure"],
    UI: ["/system/bin/su attempt", "sucompat effective", "KsuRootChannel last error"],
    PROPS: ["bluewhaleSkipUltraBridge=false"],
}
for rel, needles in checks.items():
    path = ROOT / rel
    if not path.is_file():
        failures.append(f"verify missing: {rel}")
        continue
    text = path.read_text(encoding="utf-8")
    for needle in needles:
        if needle not in text:
            failures.append(f"verify {rel}: missing {needle!r}")

if failures:
    print("\n32739 root fix failed:", file=sys.stderr)
    for item in failures:
        print(" - " + item, file=sys.stderr)
    sys.exit(1)

print(f"32739 root fix applied: {len(changed)} changed files.")
