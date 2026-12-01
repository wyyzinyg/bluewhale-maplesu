#!/usr/bin/env python3
"""
32768 r6：超级用户页修复。

- 系统应用默认隐藏（32766 那版一次性迁移强制打开，导致 uid 1000/1001/bluetooth 等
  系统 UID 全量铺在超级用户页；现在重置一次并把默认值改回 false）。
- 顶栏补筛选菜单：显示系统应用 / 仅显示主用户应用。
- 标签改为「已授权 / 未授权 / 自定义」，不再给每个系统 UID 挂 UMOUNT。
- 列表为空时给空态提示，不再是一整屏空白。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "src")


def read(rel: str) -> tuple[Path, str]:
    p = ROOT / rel
    if not p.is_file():
        raise SystemExit(f"FATAL: missing {p}")
    return p, p.read_text(encoding="utf-8")


def replace_once(p: Path, old: str, new: str, tag: str) -> None:
    s = p.read_text(encoding="utf-8")
    if new in s:
        print(f"skip {tag}: already applied")
        return
    if old not in s:
        raise SystemExit(f"FATAL {tag}: anchor not found in {p}")
    p.write_text(s.replace(old, new, 1), encoding="utf-8")
    print(f"patch {tag}")


# 1. 系统应用默认隐藏：重置 32766 的一次性迁移。
p, s = read("manager/src/main/java/com/maplesu/core/data/repository/SettingsRepositoryImpl.kt")
replace_once(
    p,
    '''    override var superuserShowSystemApps: Boolean
        get() {
            val p = prefs
            // 32766 一次性迁移：旧版默认隐藏系统应用，升级后默认显示一次。
            if (!p.getBoolean("show_system_apps_migrated_32766", false)) {
                p.edit {
                    putBoolean("show_system_apps", true)
                    putBoolean("show_system_apps_migrated_32766", true)
                }
            }
            return p.getBoolean("show_system_apps", true)
        }
        set(value) = prefs.edit { putBoolean("show_system_apps", value) }
''',
    '''    override var superuserShowSystemApps: Boolean
        get() {
            val p = prefs
            // 32766 一次性迁移：旧版默认隐藏系统应用，升级后默认显示一次。
            if (!p.getBoolean("show_system_apps_migrated_32766", false)) {
                p.edit {
                    putBoolean("show_system_apps", true)
                    putBoolean("show_system_apps_migrated_32766", true)
                }
            }
            // 32768 修正：超级用户页默认只列用户应用，系统应用由筛选菜单显式打开。
            // 一次性把 32766 自动打开的开关重置回 false；用户之后手动打开仍会持久化。
            if (!p.getBoolean("show_system_apps_default_hidden_32768", false)) {
                p.edit {
                    putBoolean("show_system_apps", false)
                    putBoolean("show_system_apps_default_hidden_32768", true)
                }
            }
            return p.getBoolean("show_system_apps", false)
        }
        set(value) = prefs.edit { putBoolean("show_system_apps", value) }
''',
    "superuser.systemApps.defaultHidden",
)

# 2. Miuix 顶栏筛选入口。
p, s = read("manager/src/main/java/com/maplesu/core/ui/screen/superuser/SuperUserMiuix.kt")
replace_once(
    p,
    '''                        actions = {
                            Box {
                                val showSortPopup = remember { mutableStateOf(false) }
''',
    '''                        actions = {
                            // 筛选入口：系统应用默认隐藏；这里必须能改回来，否则列表只剩 uid 1000+ 一大堆。
                            Box {
                                val showFilterPopup = remember { mutableStateOf(false) }
                                OverlayListPopup(
                                    show = showFilterPopup.value,
                                    popupPositionProvider = ListPopupDefaults.MenuPositionProvider,
                                    alignment = PopupPositionProvider.Align.TopEnd,
                                    onDismissRequest = { showFilterPopup.value = false },
                                    content = {
                                        ListPopupColumn {
                                            DropdownImpl(
                                                text = "显示系统应用",
                                                optionSize = 2,
                                                isSelected = uiState.showSystemApps,
                                                index = 0,
                                                onSelectedIndexChange = {
                                                    actions.onToggleShowSystemApps()
                                                    showFilterPopup.value = false
                                                }
                                            )
                                            DropdownImpl(
                                                text = "仅显示主用户应用",
                                                optionSize = 2,
                                                isSelected = uiState.showOnlyPrimaryUserApps,
                                                index = 1,
                                                onSelectedIndexChange = {
                                                    actions.onToggleShowOnlyPrimaryUserApps()
                                                    showFilterPopup.value = false
                                                }
                                            )
                                        }
                                    }
                                )

                                IconButton(
                                    onClick = { showFilterPopup.value = true },
                                    holdDownState = showFilterPopup.value,
                                ) {
                                    Icon(
                                        imageVector = MiuixIcons.MoreCircle,
                                        tint = colorScheme.onSurface,
                                        contentDescription = "筛选"
                                    )
                                }
                            }
                            Box {
                                val showSortPopup = remember { mutableStateOf(false) }
''',
    "superuser.miuix.filter",
)

# 3. Miuix 行标签：明确授权状态，不再每个 UID 挂 UMOUNT。
replace_once(
    p,
    '''    val tags = remember(group.anyAllowSu, group.shouldUmount, group.anyCustom, userId) {
        buildList {
            if (group.anyAllowSu) add(StatusMeta("ROOT", rootBg, rootFg))
            if (group.shouldUmount) add(StatusMeta("UMOUNT", unmountBg, unmountFg))
            if (group.anyCustom) add(StatusMeta("CUSTOM", bg, fg))
            if (userId != 0) add(StatusMeta("USER $userId", bg, fg))
        }
    }
''',
    '''    val tags = remember(group.anyAllowSu, group.anyCustom, userId) {
        buildList {
            if (group.anyAllowSu) add(StatusMeta("已授权", rootBg, rootFg))
            else add(StatusMeta("未授权", bg, fg))
            if (group.anyCustom) add(StatusMeta("自定义", bg, fg))
            if (userId != 0) add(StatusMeta("USER $userId", bg, fg))
        }
    }
''',
    "superuser.miuix.tags",
)

# 4. Miuix 删除不再使用的 UMOUNT 颜色/深色判定，避免编译警告与无意义变量。
replace_once(
    p,
    '''    val isInDarkTheme = isInDarkTheme()
    val bg = colorScheme.secondaryContainer.copy(alpha = 0.8f)
''',
    '''    val bg = colorScheme.secondaryContainer.copy(alpha = 0.8f)
''',
    "superuser.miuix.cleanup.dark",
)
replace_once(
    p,
    '''    val rootBg = colorScheme.tertiaryContainer.copy(alpha = 0.6f)
    val unmountBg = if (isInDarkTheme) Color.White.copy(alpha = 0.4f) else Color.Black.copy(alpha = 0.3f)
    val fg = colorScheme.onSecondaryContainer
''',
    '''    val rootBg = colorScheme.tertiaryContainer.copy(alpha = 0.6f)
    val fg = colorScheme.onSecondaryContainer
''',
    "superuser.miuix.cleanup.bg",
)
replace_once(
    p,
    '''    val rootFg = colorScheme.onTertiaryContainer.copy(alpha = 0.8f)
    val unmountFg = if (isInDarkTheme) Color.Black.copy(alpha = 0.4f) else Color.White.copy(alpha = 0.8f)
''',
    '''    val rootFg = colorScheme.onTertiaryContainer.copy(alpha = 0.8f)
''',
    "superuser.miuix.cleanup.fg",
)
replace_once(
    p,
    "import com.maplesu.core.ui.theme.isInDarkTheme\n",
    "",
    "superuser.miuix.cleanup.import",
)

# 5. Miuix 空态。
replace_once(
    p,
    '''                        items(uiState.groupedApps, key = { it.uid }, contentType = { "group" }) { group ->
''',
    '''                        if (uiState.groupedApps.isEmpty() && !uiState.isRefreshing && uiState.error == null) {
                            item { EmptySuperUserCard() }
                        }
                        items(uiState.groupedApps, key = { it.uid }, contentType = { "group" }) { group ->
''',
    "superuser.miuix.empty.item",
)
replace_once(
    p,
    '''@Composable
private fun SimpleAppItem(
''',
    '''@Composable
private fun EmptySuperUserCard() {
    Card(
        modifier = Modifier
            .padding(horizontal = 12.dp)
            .padding(bottom = 12.dp),
        insideMargin = PaddingValues(horizontal = 16.dp, vertical = 20.dp),
    ) {
        Column {
            Text(
                text = "当前没有匹配的应用",
                fontWeight = FontWeight(550),
                color = colorScheme.onSurface,
            )
            Text(
                text = "右上角筛选里打开「显示系统应用」，或关闭「仅显示主用户应用」后再试。",
                fontSize = 12.sp,
                color = colorScheme.onSurfaceVariantSummary,
                modifier = Modifier.padding(top = 6.dp),
            )
        }
    }
}

@Composable
private fun SimpleAppItem(
''',
    "superuser.miuix.empty.card",
)

# 6. Material 顶栏筛选入口。
p, s = read("manager/src/main/java/com/maplesu/core/ui/screen/superuser/SuperUserMaterial.kt")
replace_once(
    p,
    '''                actions = {
                    var showSortMenu by remember { mutableStateOf(false) }
''',
    '''                actions = {
                    var showFilterMenu by remember { mutableStateOf(false) }
                    IconButton(onClick = { showFilterMenu = true }) {
                        Icon(
                            imageVector = Icons.Filled.MoreVert,
                            contentDescription = "筛选"
                        )
                        DropdownMenuPopup(
                            expanded = showFilterMenu,
                            onDismissRequest = { showFilterMenu = false }
                        ) {
                            CheckableDropdownMenuItem(
                                text = { Text("显示系统应用") },
                                checked = uiState.showSystemApps,
                                shapes = MenuDefaults.itemShape(index = 0, count = 2),
                                onCheckedChange = {
                                    actions.onToggleShowSystemApps()
                                    showFilterMenu = false
                                },
                            )
                            CheckableDropdownMenuItem(
                                text = { Text("仅显示主用户应用") },
                                checked = uiState.showOnlyPrimaryUserApps,
                                shapes = MenuDefaults.itemShape(index = 1, count = 2),
                                onCheckedChange = {
                                    actions.onToggleShowOnlyPrimaryUserApps()
                                    showFilterMenu = false
                                },
                            )
                        }
                    }

                    var showSortMenu by remember { mutableStateOf(false) }
''',
    "superuser.material.filter",
)

# 7. Material 行标签。
replace_once(
    p,
    '''    val tags = remember(group.anyAllowSu, group.shouldUmount, group.anyCustom, userId) {
        buildList {
            if (group.anyAllowSu) add(StatusMeta("ROOT", bg, fg))
            if (group.shouldUmount) add(StatusMeta("UMOUNT", umountBg, umountFg))
            if (group.anyCustom) add(StatusMeta("CUSTOM", customBg, customFg))
            if (userId != 0) add(StatusMeta("USER $userId", otherBg, otherFg))
        }
    }
''',
    '''    val tags = remember(group.anyAllowSu, group.anyCustom, userId) {
        buildList {
            if (group.anyAllowSu) add(StatusMeta("已授权", bg, fg))
            else add(StatusMeta("未授权", otherBg, otherFg))
            if (group.anyCustom) add(StatusMeta("自定义", customBg, customFg))
            if (userId != 0) add(StatusMeta("USER $userId", otherBg, otherFg))
        }
    }
''',
    "superuser.material.tags",
)

# 8. Material 删除不再使用的 UMOUNT 颜色。
replace_once(
    p,
    '''    val fg = colorScheme.onPrimary
    val umountBg = colorScheme.tertiaryContainer
    val umountFg = colorScheme.onTertiaryContainer
    val customBg = colorScheme.secondaryContainer
''',
    '''    val fg = colorScheme.onPrimary
    val customBg = colorScheme.secondaryContainer
''',
    "superuser.material.cleanup.bg",
)

# 9. Material 空态。
replace_once(
    p,
    '''            ) {
                itemsIndexed(uiState.groupedApps, key = { _, item -> item.uid }) { index, group ->
''',
    '''            ) {
                if (uiState.groupedApps.isEmpty() && !uiState.isRefreshing && uiState.error == null) {
                    item {
                        Column(modifier = Modifier.padding(horizontal = 16.dp, vertical = 24.dp)) {
                            Text("当前没有匹配的应用")
                            Text(
                                text = "右上角筛选里打开「显示系统应用」，或关闭「仅显示主用户应用」后再试。",
                                color = colorScheme.onSurfaceVariant,
                                modifier = Modifier.padding(top = 6.dp)
                            )
                        }
                    }
                }
                itemsIndexed(uiState.groupedApps, key = { _, item -> item.uid }) { index, group ->
''',
    "superuser.material.empty.item",
)


# 10. D12：首页字标固定显示 BluefishSU Ultra，不再只在 LITE 环境可见时出现。
p, s = read("manager/src/main/java/com/maplesu/core/ui/screen/home/HomeScreen.kt")
#     隐藏/隐身仍由 hidesModeInfo 压住，A0/A1 状态不受影响。
replace_once(
    p,
    """    val ultraVisible = shouldShowUltraBrand(brandFacts)""",
    """    val ultraVisible = shouldShowUltraBrand(brandFacts)
    // D12：首页字标固定显示 BluefishSU Ultra，不再只在 LITE/Ultra 环境可见时出现。
    // 隐藏/隐身仍优先：hidesModeInfo 为真时不画任何品牌字样。
    val wordmarkVisible = !hidesModeInfo(brandFacts)""",
    "home.wordmark.visible",
)
replace_once(
    p,
    """    val ultra = rememberUltraWordmarkState(
        visible = ultraVisible,""",
    """    val ultra = rememberUltraWordmarkState(
        visible = wordmarkVisible,""",
    "home.wordmark.state",
)

# 11. D10：首页状态卡不再使用旧昵称，统一显示 BluefishSU Ultra。
p, s = read("manager/src/main/java/com/maplesu/core/ui/screen/home/About7k.kt")
replace_once(
    p,
    """internal const val STATUS_CARD_TEXT = "肥肥肥肥鱼~" """.rstrip(),
    """internal const val STATUS_CARD_TEXT = "BluefishSU Ultra" """.rstrip(),
    "home.status.brand",
)

print("OK: 32768 r6 superuser fix + D12 wordmark + D10 status brand applied")
