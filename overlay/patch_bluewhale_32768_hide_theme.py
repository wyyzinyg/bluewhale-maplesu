#!/usr/bin/env python3
"""
32768 r5：单模式隐藏收口 + 主题商店下架。

只改 generated src，不碰内核/native。所有替换都带幂等标记：
已经改过的文件直接跳过，锚点找不到才 fail，避免静默打歪。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "src")


def read(rel: str) -> tuple[Path, str]:
    p = ROOT / rel
    if not p.is_file():
        raise SystemExit(f"FATAL: missing {p}")
    return p, p.read_text(encoding="utf-8")


def write(p: Path, s: str) -> None:
    p.write_text(s, encoding="utf-8")


def replace_once(p: Path, old: str, new: str, tag: str) -> bool:
    s = p.read_text(encoding="utf-8")
    if new in s:
        print(f"skip {tag}: already applied")
        return False
    if old not in s:
        raise SystemExit(f"FATAL {tag}: anchor not found in {p}")
    p.write_text(s.replace(old, new, 1), encoding="utf-8")
    print(f"patch {tag}")
    return True


# 1. 首页工作模式入口：单模式收口。
p, s = read("manager/src/main/java/com/maplesu/core/ui/screen/home/HomeScreen.kt")
replace_once(
    p,
    '''    val workModeEntry = if (suppressEntries) {
        dev.maplesu.manager.workmode.ui.WorkModeEntryPolicy.NONE
    } else {
        entryFacts.workModeEntry
    }
''',
    '''    // 单模式：首页不再提供工作模式入口；内部 WorkMode 仅作为安装/后端事实保留。
    val workModeEntry = dev.maplesu.manager.workmode.ui.WorkModeEntryPolicy.NONE
''',
    "home.workModeEntry",
)

for rel, tag, block in [
    (
        "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeMiuix.kt",
        "home.miuix.workModeButton",
        '''                        // 首页「切换工作模式」入口（Miuix）——紧贴状态卡下方，整行按钮。
                        // 与 Material 版共用 HomeWorkModeSwitchState 判据和同一个导航落点。
                        if (workModeSwitch.visible) {
                            Column(modifier = sideInset) {
                                HomeWorkModeSwitchEntryMiuix(
                                    state = workModeSwitch,
                                    onClick = onOpenWorkMode,
                                    modifier = Modifier.fillMaxWidth(),
                                )
                            }
                        }
''',
    ),
    (
        "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeMaterial.kt",
        "home.material.workModeButton",
        '''            // 首页「切换工作模式」入口（Material）——紧贴状态卡下方，整行 tonal 按钮。
            // 可见性/可用性全部来自 workModeSwitch（ModeRuntime.active 判定 + 切换事务 + 隐身），
            // 与 Miuix 版共用同一份判据与同一个导航落点（WorkModeNavigation）。
            HomeWorkModeSwitchEntryMaterial(
                state = workModeSwitch,
                onClick = onOpenWorkMode,
                modifier = Modifier.fillMaxWidth(),
            )
''',
    ),
]:
    p, s = read(rel)
    if "单模式：首页不再渲染「切换工作模式」入口。" in s:
        print(f"skip {tag}: already applied")
        continue
    if block not in s:
        raise SystemExit(f"FATAL {tag}: anchor not found in {p}")
    p.write_text(s.replace(block, "            // 单模式：首页不再渲染「切换工作模式」入口。\\n", 1), encoding="utf-8")
    print(f"patch {tag}")

# 2. 主题商店入口/路由/页面全部下架。
p, s = read("manager/src/main/java/com/maplesu/core/ui/screen/settings/AppearanceSettingsBody.kt")
if "R.string.theme_store" in s:
    old = '''            AppearanceGroup(stringResource(R.string.theme_section_theme), listOf {
                ThemeRow(stringResource(R.string.theme_store),stringResource(R.string.theme_appearance_store_summary),
                    Icons.Rounded.Storefront,onClick=actions.onOpenThemeStore)
            })
'''
    if old not in s:
        raise SystemExit("FATAL theme.store group: anchor not found")
    s = s.replace(old, '            // 主题商店已下架：这里只保留本地主题/外观设置，不再提供任何在线主题入口。\\n', 1)
    write(p, s)
    print("patch theme.store.entry")
else:
    print("skip theme.store.entry: already applied")

p, s = read("manager/src/main/java/com/maplesu/core/ui/MainActivity.kt")
for line in [
    '                            entry<Route.ThemeStore>(swipeDismiss = swipeDismiss) { com.maplesu.core.ui.screen.settings.ThemeStoreScreen() }\n',
    '                            entry<Route.MyThemes>(swipeDismiss = swipeDismiss) { com.maplesu.core.ui.screen.settings.ThemeStoreScreen(localOnly = true) }\n',
]:
    if line in s:
        s = s.replace(line, '', 1)
        print("patch theme.route.entry")
write(p, s)

p, s = read("manager/src/main/java/com/maplesu/core/ui/navigation3/Routes.kt")
for line in [
    '    @Parcelize @Serializable data object ThemeStore : Route\n',
    '    @Parcelize @Serializable data object MyThemes : Route\n',
]:
    if line in s:
        s = s.replace(line, '', 1)
        print("patch theme.route.object")
write(p, s)

p, s = read("manager/src/main/java/com/maplesu/core/theme/ThemeWallpaper.kt")
old = '''        Route.Settings, Route.Appearance, Route.AppearanceImages, Route.Wallpaper, Route.ThemeStore,
        Route.MyThemes, Route.ThemeFont, Route.ThemeLayout, Route.ThemeMedia, Route.ColorPalette -> 3
'''
new = '''        Route.Settings, Route.Appearance, Route.AppearanceImages, Route.Wallpaper,
        Route.ThemeFont, Route.ThemeLayout, Route.ThemeMedia, Route.ColorPalette -> 3
'''
replace_once(p, old, new, "theme.route.wallpaper")

p, s = read("manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsScreen.kt")
old = '        onOpenThemeStore = { navigator.push(Route.ThemeStore) },\n'
replace_once(p, old, '        onOpenThemeStore = {},\n', "theme.settings.action")

screen = ROOT / "manager/src/main/java/com/maplesu/core/ui/screen/settings/ThemeStoreScreen.kt"
if screen.exists():
    screen.unlink()
    print("remove ThemeStoreScreen.kt")
else:
    print("skip ThemeStoreScreen.kt: already removed")

# 3. 诊断：A0/A1/A2 只读状态 + bw_trace 全文。
p, s = read("manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnostics.kt")
if "val hideLevel: String" not in s:
    old = '''    val isLateLoadMode: Boolean,
    val environmentFailure: String,
'''
    new = '''    val isLateLoadMode: Boolean,
    val hideLevel: String,
    val hideReason: String,
    val hideLedgerEntries: Int,
    val hideAuditEntries: Int,
    val hideA2Ready: Boolean,
    val environmentFailure: String,
'''
    s = s.replace(old, new, 1)
    print("patch diag.fields")
else:
    print("skip diag.fields: already applied")

if "val hideRuntime =" not in s:
    old = '''    val snapshot = RootDiagnosticsSnapshot(
'''
    new = '''    // 单模式 A0/A1/A2：只按本 App 实际拿到的能力判定，不提供用户开关。
    // A2 需要 BL 解锁 + 本设备内核 token；KSU/临时 root 只能到 A1。
    val hideRuntime = runCatching { dev.maplesu.manager.hide.HideRuntime(context) }.getOrNull()
    val hideAudit = hideRuntime?.let { runCatching { it.auditSelf() }.getOrNull() } ?: emptyList()
    val hideLevel = if (!state.isRootAvailable) "A0" else "A1"
    val hideReason = when (hideLevel) {
        "A0" -> "未获得可用的 root（或管理器未被授权）；只做应用层自身隐藏"
        "A1" -> "已获得运行时 root；只清 BluefishSU 自有痕迹，不做 mount/proc 伪装"
        else -> "A2 需要 BL 解锁且本设备内核 token 就绪"
    }
    val snapshot = RootDiagnosticsSnapshot(
'''
    if old not in s:
        raise SystemExit("FATAL diag.compute: anchor not found")
    s = s.replace(old, new, 1)
    print("patch diag.compute")

old = '''        isLateLoadMode = state.isLateLoadMode,
        environmentFailure = state.environmentFailure?.name ?: "null",
'''
new = '''        isLateLoadMode = state.isLateLoadMode,
        hideLevel = hideLevel,
        hideReason = hideReason,
        hideLedgerEntries = hideRuntime?.let { runCatching { it.ledger.all().size }.getOrDefault(0) } ?: 0,
        hideAuditEntries = hideAudit.size,
        hideA2Ready = false,
        environmentFailure = state.environmentFailure?.name ?: "null",
'''
if "hideLevel = hideLevel" not in s:
    if old not in s:
        raise SystemExit("FATAL diag.constructor: anchor not found")
    s = s.replace(old, new, 1)
    print("patch diag.constructor")
else:
    print("skip diag.constructor: already applied")

if 'appendLine("hideLevel=' not in s:
    old = '''    appendLine("isLateLoadMode=${snapshot.isLateLoadMode}")
    appendLine("HomeEnvironmentFailure=${snapshot.environmentFailure}")
'''
    new = '''    appendLine("isLateLoadMode=${snapshot.isLateLoadMode}")
    appendLine("hideLevel=${snapshot.hideLevel}")
    appendLine("hideReason=${snapshot.hideReason}")
    appendLine("hideA2Ready=${snapshot.hideA2Ready}")
    appendLine("hideLedgerEntries=${snapshot.hideLedgerEntries}")
    appendLine("hideAuditEntries=${snapshot.hideAuditEntries}")
    appendLine("bw_trace_content_begin")
    appendLine(readText("/data/local/tmp/bw-trace.log")?.take(65536) ?: "unreadable")
    appendLine("bw_trace_content_end")
    appendLine("HomeEnvironmentFailure=${snapshot.environmentFailure}")
'''
    if old not in s:
        raise SystemExit("FATAL diag.report: anchor not found")
    s = s.replace(old, new, 1)
    print("patch diag.report")
else:
    print("skip diag.report: already applied")
write(p, s)

p, s = read("manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnosticsUi.kt")
if 'DiagnosticLine("hideLevel"' not in s:
    old = '''            DiagnosticLine("isLateLoadMode", snapshot.isLateLoadMode.toString())
            DiagnosticLine("HomeEnvironmentFailure", snapshot.environmentFailure)
'''
    new = '''            DiagnosticLine("isLateLoadMode", snapshot.isLateLoadMode.toString())
            DiagnosticLine("hideLevel", snapshot.hideLevel)
            DiagnosticLine("hideReason", snapshot.hideReason)
            DiagnosticLine("hideA2Ready", snapshot.hideA2Ready.toString())
            DiagnosticLine("hideLedgerEntries", snapshot.hideLedgerEntries.toString())
            DiagnosticLine("hideAuditEntries", snapshot.hideAuditEntries.toString())
            DiagnosticLine("HomeEnvironmentFailure", snapshot.environmentFailure)
'''
    if old not in s:
        raise SystemExit("FATAL diag.ui: anchor not found")
    s = s.replace(old, new, 1)
    p.write_text(s, encoding="utf-8")
    print("patch diag.ui")
else:
    print("skip diag.ui: already applied")

# 4. A0/A1 自有痕迹清理接口 + 启动清扫。
p, s = read("manager/src/main/java/dev/maplesu/manager/hide/HideRuntime.kt")
if "fun cleanOwn(" not in s:
    old = '''    fun auditSelf(): List<AuditItem> = engine.audit(selfRoots())
'''
    new = '''    fun auditSelf(): List<AuditItem> = engine.audit(selfRoots())

    /**
     * A0/A1 自有痕迹清理：只扫 cache、files/logs、files/tmp，逐项登记后移入 3 天隔离区。
     * 不碰外部私有目录（里面可能有用户导出），不碰 /data/local/tmp 的第三方文件，
     * 也不碰当前 root provider 的 su/ksud/daemon。
     */
    fun cleanOwn(level: HideLevel = HideLevel.A0): Int {
        val roots = listOf(context.cacheDir, File(context.filesDir, "logs"), File(context.filesDir, "tmp"))
        val entries = ArrayList<PathEntry>()
        for (item in engine.audit(roots)) {
            if (!item.exists || item.protected) continue
            if (!File(item.path).isFile) continue
            val entry = PathEntry(
                path = item.path,
                owner = context.packageName,
                kind = item.suggestedKind,
                minLevel = HideLevel.A0,
                note = "self-sweep",
            )
            ledger.record(entry)
            entries += entry
        }
        return engine.clean(entries, level)
    }
'''
    if old not in s:
        raise SystemExit("FATAL hide.cleanOwn: anchor not found")
    s = s.replace(old, new, 1)
    p.write_text(s, encoding="utf-8")
    print("patch hide.cleanOwn")
else:
    print("skip hide.cleanOwn: already applied")

p, s = read("manager/src/main/java/com/maplesu/core/KernelSUApplication.kt")
if "hide.cleanOwn(" not in s:
    old = '''            val hide = dev.maplesu.manager.hide.HideRuntime(this)
            hide.purgeExpired()
            hide.purgeLegacyModuleCards()
'''
    new = '''            val hide = dev.maplesu.manager.hide.HideRuntime(this)
            hide.purgeExpired()
            hide.purgeLegacyModuleCards()
            // A0/A1 自有痕迹清扫：只动 cache / files/logs / files/tmp，移入 3 天隔离区。
            hide.cleanOwn(dev.maplesu.manager.hide.HideLevel.A0)
'''
    if old not in s:
        raise SystemExit("FATAL app.cleanOwn: anchor not found")
    s = s.replace(old, new, 1)
    p.write_text(s, encoding="utf-8")
    print("patch app.cleanOwn")
else:
    print("skip app.cleanOwn: already applied")

print("OK: 32768 r5 hide/theme patch applied")
