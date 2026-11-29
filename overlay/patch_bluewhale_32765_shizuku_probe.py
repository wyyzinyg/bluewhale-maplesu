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
import rikka.shizuku.Shizuku

/**
 * 32765：Shizuku 服务状态只认真实 binder 事务。
 *
 * 旧实现只用 [Shizuku.pingBinder]：它只说明 Shizuku 管理器（Provider 所在进程）还在，
 * `shizuku_server` 进程被杀后依旧返回 true，导致能力页与每日体检长期误报「运行中」。
 *
 * 现在的判据：
 *  1. pingBinder() 必须为真（必要条件，不单独作为判据）；
 *  2. `Shizuku.checkSelfPermission()` 必须真实返回一个整数（binder 事务；服务死必抛异常）；
 *  3. `Shizuku.getVersion()` 必须真实返回版本号（第二次事务，双确认）。
 * 任一事务抛出非 SecurityException 的异常，一律判「未连接」，并把原因带出去。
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

        val version = try {
            Shizuku.getVersion()
        } catch (t: SecurityException) {
            0
        } catch (t: Throwable) {
            return State(false, false, "version_rpc_failed:" + t::class.java.simpleName)
        }

        return State(
            true,
            granted,
            if (granted) "granted/v" + version else "denied/v" + version,
        )
    }

    /**
     * 进程旁证（仅用于诊断展示，绝不作为判据）：
     * - true：在 /proc 里看到 shizuku_server；
     * - false：能读其它进程 cmdline 但确实没有；
     * - null：读不到（Android 11+ 一般禁止跨 uid 读取），此时只能信 binder 事务。
     */
    fun serverProcessVisible(): Boolean? {
        var readable = false
        val pids = runCatching { java.io.File("/proc").list() }.getOrNull() ?: return null
        for (pid in pids) {
            if (pid.toIntOrNull() == null) continue
            val line = runCatching { java.io.File("/proc/" + pid + "/cmdline").readText() }.getOrNull()
            if (line == null) continue
            readable = true
            if (line.contains("shizuku_server")) return true
        }
        return if (readable) false else null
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


if __name__ == "__main__":
    patch_access()
    patch_vm()
    patch_poll()
    bump()
    print("OK: 32765 Shizuku 真实探活 + 1s 复检 + 体检真实事务 就位")
