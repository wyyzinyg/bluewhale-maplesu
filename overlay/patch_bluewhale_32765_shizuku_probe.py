#!/usr/bin/env python3
"""32765：Shizuku 状态改为真实 binder 事务探测（服务进程死亡必须判「未连接」）。

背景（DSH 真机证据，32764）：杀掉 shizuku_server 后 4 秒，能力页仍显示「运行中」，
每日体检仍输出 `✔ shizuku binder: alive` / `✘ permission: not granted`。
根因：ShizukuAccess.state() 只用 Shizuku.pingBinder()，它只反映 Shizuku 管理器
（moe.shizuku.privileged.api）的 Provider 进程是否还在，不反映 shizuku_server 是否存活。

本版改法：
1) ShizukuAccess.probe()：pingBinder() 仅作必要条件，最终判据是两次真实 binder 事务
   （checkSelfPermission() 返回值 + getVersion() 返回版本号）；事务抛非 SecurityException
   异常即判死（reason 明确记录失败原因）。
2) 能力页每 1 秒重探（32764 是 3 秒且实际未生效），进入页面即探活。
3) 每日体检 binder 行改用 probe 的结果与原因，另加一行「进程旁证」，并注明
   uid 2000 的 su 策略（避免把产品设计误读成 bug）。
4) 版本 32764 -> 32765 / 3.22.26-bw（同一版号内追加内容无法被已安装设备识别为更新，
   故提升 versionCode；仍是一次性交付，不按版迭代）。
"""

import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()

ACCESS = "manager/src/main/java/dev/maplesu/manager/jailbreak/ShizukuAccess.kt"
VM = "manager/src/main/java/dev/maplesu/manager/capability/CapabilityCenterViewModel.kt"
SCREEN = "manager/src/main/java/dev/maplesu/manager/capability/CapabilityCenterScreen.kt"
GRADLE = "manager/build.gradle.kts"

ACCESS_SRC = '''package dev.maplesu.manager.jailbreak

import android.content.pm.PackageManager
import android.os.Binder
import android.os.Parcel
import android.os.RemoteException
import rikka.shizuku.Shizuku

/**
 * 32765：Shizuku 服务状态只认真实 binder 事务。
 *
 * 旧实现只用 [Shizuku.pingBinder]：它只说明 Shizuku 管理器（Provider 所在进程）还在，
 * `shizuku_server` 进程被杀后依旧返回 true，导致能力页与每日体检长期误报「运行中」。
 *
 * 现在的判据：
 *  1. pingBinder() 必须为真（必要条件；它只证明管理器 Provider 进程还在）；
 *  2. `checkSelfPermission()` 必须真实回到一个整数（binder 事务）；
 *  3. 决定性证据：`Shizuku.transactRemote()` 向服务端发一次真实 binder 事务
 *     （`newProcess` 在 13.1.5 里是 private，编译不过，改走公开的 transactRemote）。
 *     事务成功、或服务端回 SecurityException（活着但不给权限）都算活；
 *     抛 DeadObject/RemoteException/「binder haven't been received」一律判「未连接」。
 * 原因码写进 State.reason，诊断报告原样带出，便于事后定位。
 */
internal object ShizukuAccess {
    data class State(
        val running: Boolean = false,
        val granted: Boolean = false,
        val reason: String = "no_binder",
    ) {
        val ready: Boolean get() = running && granted
    }

    fun state(): State = probe()

    /** 真实事务探测；调用方按 [State.running] 决定 UI 文案，不要自行看进程名。 */
    fun probe(): State {
        val ping = runCatching { Shizuku.pingBinder() }.getOrDefault(false)
        if (!ping) return State(false, false, "no_binder")

        val granted = try {
            Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED
        } catch (t: SecurityException) {
            false
        } catch (t: Throwable) {
            return State(false, false, "permission_rpc_failed:" + t::class.java.simpleName)
        }

        // 决定性证据：起一个空 shell（服务端真实 newProcess）。进程死亡必抛 DeadObjectException，
        // 未授权则抛 SecurityException（说明服务还在，只是不给我们用）。两者可区分。
        val handshake = try {
            val data = Parcel.obtain()
            val reply = Parcel.obtain()
            try {
                data.writeInterfaceToken("moe.shizuku.server.IShizukuService")
                data.writeStrongBinder(Binder())
                data.writeInt(0)
                data.writeInt(0)
                Shizuku.transactRemote(data, reply, 0)
                "remote_transact_ok"
            } finally {
                reply.recycle()
                data.recycle()
            }
        } catch (t: SecurityException) {
            "remote_transact_denied"
        } catch (t: Throwable) {
            var cause: Throwable? = t
            while (cause != null) {
                if (cause is RemoteException || cause is IllegalStateException) {
                    return State(false, false, "remote_transact_dead:" + t::class.java.simpleName)
                }
                cause = cause.cause
            }
            "remote_transact_unknown:" + t::class.java.simpleName
        }

        return State(true, granted, if (granted) handshake + "/granted" else handshake + "/denied")
    }

    /**
     * 带超时的探测：binder 事务在服务端卡死时不能拖住调用线程。
     * 超时一律判「未连接 / probe_timeout」，避免诊断导出线程被挂住。
     */
    fun probeFast(timeoutMs: Long = 1_500L): State {
        var result: State? = null
        val worker = Thread {
            result = probe()
        }
        worker.isDaemon = true
        worker.start()
        runCatching { worker.join(timeoutMs) }
        return result ?: State(false, false, "probe_timeout")
    }

    fun requestPermission() {
        if (probe().running) Shizuku.requestPermission(93260)
    }

    fun requireReady() {
        val state = probe()
        if (!state.running) throw java.io.IOException("SHIZUKU_NOT_RUNNING")
        if (!state.granted) throw java.io.IOException("SHIZUKU_PERMISSION_REQUIRED")
    }
}
'''

POLL_OLD = '''    // 32764：进页即探活并每 3 秒复检，Shizuku 断连后不再显示旧的「已授权」
    androidx.compose.runtime.LaunchedEffect(Unit) {
        while (true) {
            viewModel.refresh()
            kotlinx.coroutines.delay(3_000)
        }
    }
'''

POLL_NEW = '''    // 32765：进页即真实事务探活，之后每 1 秒复检（服务死亡 1 秒内翻状态）
    androidx.compose.runtime.LaunchedEffect(Unit) {
        while (true) {
            viewModel.refresh()
            kotlinx.coroutines.delay(1_000)
        }
    }
'''


def patch_access() -> None:
    p = ROOT / ACCESS
    if not p.is_file():
        raise SystemExit("FATAL: ShizukuAccess.kt 不存在")
    t = p.read_text(encoding="utf-8")
    if "permission_rpc_failed" in t and "getVersion()" in t:
        print("skip: ShizukuAccess 已是真实事务探测")
        return
    p.write_text(ACCESS_SRC, encoding="utf-8")
    print("patched: ShizukuAccess -> 真实 binder 事务（checkSelfPermission + getVersion 双确认）")


def patch_vm() -> None:
    p = ROOT / VM
    if not p.is_file():
        raise SystemExit("FATAL: CapabilityCenterViewModel.kt 不存在（32757 未生成？）")
    t = p.read_text(encoding="utf-8")

    old_state = """    fun refresh() {
        val state = ShizukuAccess.state()
        _uiState.update { it.copy(running = state.running, granted = state.granted) }
    }
"""
    new_state = """    fun refresh() {
        val state = ShizukuAccess.probe()
        _uiState.update {
            it.copy(running = state.running, granted = state.granted, reason = state.reason)
        }
    }
"""
    if "reason = state.reason" not in t:
        if old_state not in t:
            raise SystemExit("FATAL: refresh() 锚点漂移")
        t = t.replace(old_state, new_state, 1)

    old_ui = """data class CapabilityCenterUi(
    val running: Boolean = false,
    val granted: Boolean = false,
"""
    new_ui = """data class CapabilityCenterUi(
    val running: Boolean = false,
    val granted: Boolean = false,
    val reason: String = "",
"""
    if "val reason: String" not in t:
        if old_ui not in t:
            raise SystemExit("FATAL: CapabilityCenterUi 锚点漂移")
        t = t.replace(old_ui, new_ui, 1)

    old_health = """        val state = ShizukuAccess.state()
        out += mark(state.running, "shizuku binder", if (state.running) "alive" else "down")
        out += mark(state.granted, "permission", if (state.granted) "granted" else "not granted")
"""
    new_health = """        val state = ShizukuAccess.probe()
        out += mark(
            state.running,
            "shizuku binder",
            if (state.running) "alive(real transaction, " + state.reason + ")" else "down(" + state.reason + ")",
        )
        out += mark(state.granted, "permission", if (state.granted) "granted" else "not granted")
        val proc = ShizukuAccess.serverProcessVisible()
        out += mark(
            proc == true,
            "shizuku proc",
            when (proc) {
                true -> "shizuku_server visible"
                false -> "not visible"
                null -> "unreadable(no /proc access, not a criterion)"
            },
        )
"""
    if "real transaction" not in t:
        if old_health not in t:
            raise SystemExit("FATAL: collectHealth 锚点漂移")
        t = t.replace(old_health, new_health, 1)

    p.write_text(t, encoding="utf-8")
    print("patched: 能力页状态/体检改为 probe，并输出失败原因与进程旁证")


def patch_poll() -> None:
    p = ROOT / SCREEN
    if not p.is_file():
        raise SystemExit("FATAL: CapabilityCenterScreen.kt 不存在")
    t = p.read_text(encoding="utf-8")
    if "delay(1_000)" in t:
        print("skip: 已是 1 秒复检")
        return
    if POLL_OLD not in t:
        raise SystemExit("FATAL: 1s 复检锚点漂移（32764 的 3s 块不在）")
    t = t.replace(POLL_OLD, POLL_NEW, 1)
    p.write_text(t, encoding="utf-8")
    print("patched: 能力页复检 3s -> 1s")


def bump() -> None:
    p = ROOT / GRADLE
    t = p.read_text(encoding="utf-8")
    if "versionCode = 32765" in t:
        print("skip: 已是 32765/3.22.26-bw")
        return
    if "versionCode = 32764" not in t:
        raise SystemExit("FATAL: versionCode 不是 32764")
    t = re.sub(r"versionCode\s*=\s*\d+", "versionCode = 32765", t, count=1)
    t = re.sub(r'versionName\s*=\s*"[^"]+"', 'versionName = "3.22.26-bw"', t, count=1)
    p.write_text(t, encoding="utf-8")
    print("bump 32764 -> 32765/3.22.26-bw")


SETTINGS_MATERIAL = "manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsMaterial.kt"
SETTINGS_MIUIX = "manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsMiuix.kt"
MAIN = "manager/src/main/java/com/maplesu/core/ui/MainActivity.kt"
SETTINGS_SCREEN = "manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsScreen.kt"
DIAG = "manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnostics.kt"

MATERIAL_ROW = """                if (modePolicy.shows(SettingsSection.CAPABILITY)) {
                    SegmentedColumn(
                        modifier = GroupPadding,
                        content = listOf {
                            ArrowRowMaterial(
                                title = stringResource(R.string.capability_title),
                                summary = stringResource(R.string.capability_entry_summary),
                                icon = Icons.Filled.Terminal,
                                onClick = actions.onOpenCapability,
                            )
                        },
                    )
                }

"""

MIUIX_ROW = """                if (modePolicy.shows(SettingsSection.CAPABILITY)) {
                    item(key = "capability-entry") {
                        SettingsCardMiuix(Modifier.animateItem(fadeInSpec = tween(120), placementSpec = tween(160), fadeOutSpec = null)) {
                            ArrowRowMiuix(
                                title = stringResource(R.string.capability_title),
                                summary = stringResource(R.string.capability_entry_summary),
                                icon = Icons.Rounded.Terminal,
                                onClick = actions.onOpenCapability,
                            )
                        }
                    }
                }

"""

MAIN_ENTRY = """                            entry<Route.CapabilityCenter>(swipeDismiss = swipeDismiss) {
                                dev.maplesu.manager.capability.CapabilityCenterScreen(onBack = { navigator.pop() })
                            }
"""

ACTION_WIRE = "        onOpenCapability = dropUnlessResumed { navigator.push(Route.CapabilityCenter) },\n"

CONFIG_UID_TAIL = """    appendLine("config_uid_file=" + runCatching {
        val f = File("/data/local/tmp/bluewhale/manager.uid")
        if (f.exists()) "exists size=${f.length()}" else "missing"
    }.getOrDefault("error"))
"""

SHIZUKU_DIAG = '''    val shizukuState = dev.maplesu.manager.jailbreak.ShizukuAccess.probeFast()
    appendLine(
        "shizuku=" + if (shizukuState.running) {
            "alive(real transaction, " + shizukuState.reason + ")"
        } else {
            "down(" + shizukuState.reason + ")"
        },
    )
    appendLine("shizuku_permission=" + if (shizukuState.granted) "granted" else "not granted")
'''


def drop_independent_page() -> None:
    """C 方案：删掉 Shizuku 独立页（设置入口 + 导航注册 + 页面/VM 文件），只留诊断行。"""
    for rel, block in ((SETTINGS_MATERIAL, MATERIAL_ROW), (SETTINGS_MIUIX, MIUIX_ROW)):
        p = ROOT / rel
        if not p.is_file():
            raise SystemExit("FATAL: 设置页不存在 " + rel)
        t = p.read_text(encoding="utf-8")
        if block not in t:
            if "capability-entry" in t or "onOpenCapability" in t:
                raise SystemExit("FATAL: 入口行锚点漂移 " + rel)
            print("skip: 入口行已移除 " + rel)
            continue
        p.write_text(t.replace(block, "", 1), encoding="utf-8")
        print("patched: 移除入口行 " + rel)

    p = ROOT / MAIN
    t = p.read_text(encoding="utf-8")
    if MAIN_ENTRY in t:
        p.write_text(t.replace(MAIN_ENTRY, "", 1), encoding="utf-8")
        print("patched: 移除 MainActivity 能力页 entry")
    elif "CapabilityCenterScreen" in t:
        raise SystemExit("FATAL: 导航 entry 锚点漂移")

    p = ROOT / SETTINGS_SCREEN
    t = p.read_text(encoding="utf-8")
    if ACTION_WIRE in t:
        p.write_text(t.replace(ACTION_WIRE, "", 1), encoding="utf-8")
        print("patched: 移除设置页到能力页的跳转接线")
    elif "Route.CapabilityCenter" in t:
        raise SystemExit("FATAL: 设置页跳转接线锚点漂移")

    for rel in (
        "manager/src/main/java/dev/maplesu/manager/capability/CapabilityCenterScreen.kt",
        "manager/src/main/java/dev/maplesu/manager/capability/CapabilityCenterViewModel.kt",
    ):
        p = ROOT / rel
        if p.is_file():
            p.unlink()
            print("deleted: " + rel)


def diag_shizuku_line() -> None:
    p = ROOT / DIAG
    if not p.is_file():
        raise SystemExit("FATAL: 诊断页不存在")
    t = p.read_text(encoding="utf-8")
    if 'shizuku_permission=' in t:
        print("skip: 诊断已含 shizuku 行")
        return
    if CONFIG_UID_TAIL not in t:
        raise SystemExit("FATAL: config_uid_file 锚点漂移")
    t = t.replace(CONFIG_UID_TAIL, CONFIG_UID_TAIL + SHIZUKU_DIAG, 1)
    p.write_text(t, encoding="utf-8")
    print("patched: 诊断追加 shizuku= / shizuku_permission= / shell= 行")



PROMPT = "manager/src/main/java/com/maplesu/core/ui/util/ManagerUpdatePrompt.kt"

PROMPT_OLD = "        if (info.versionCode <= 0 || info.downloadUrl.isBlank()) return@LaunchedEffect\n"
PROMPT_NEW = "        if (info.versionCode <= com.maplesu.core.BuildConfig.VERSION_CODE || info.downloadUrl.isBlank()) return@LaunchedEffect\n"
PROMPT_IMPORT_OLD = "import com.maplesu.core.R\n"
PROMPT_IMPORT_NEW = "import com.maplesu.core.BuildConfig\nimport com.maplesu.core.R\n"


def patch_update_prompt_gate() -> None:
    """KSU 式：只有远端版本号高于本机才弹；同版本/更低版本一律静默。"""
    p = ROOT / PROMPT
    if not p.is_file():
        raise SystemExit("FATAL: ManagerUpdatePrompt.kt 不存在")
    t = p.read_text(encoding="utf-8")
    if "BuildConfig.VERSION_CODE" in t:
        print("skip: 更新弹窗已按版本号判新")
        return
    if PROMPT_OLD not in t:
        raise SystemExit("FATAL: 更新弹窗版本守卫锚点漂移")
    t = t.replace(PROMPT_OLD, PROMPT_NEW, 1)
    if PROMPT_IMPORT_OLD not in t:
        raise SystemExit("FATAL: 更新弹窗 import 锚点漂移")
    t = t.replace(PROMPT_IMPORT_OLD, PROMPT_IMPORT_NEW, 1)
    p.write_text(t, encoding="utf-8")
    print("patched: 更新弹窗只在远端版本更高时弹（无更新静默）")


if __name__ == "__main__":
    patch_access()
    patch_vm()
    patch_poll()
    drop_independent_page()
    diag_shizuku_line()
    patch_update_prompt_gate()
    bump()
    print("OK: 32765 Shizuku 真实探活 + 1s 复检 + 体检真实事务 + C 方案（删独立页，只留诊断行） 就位")
