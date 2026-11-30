"""32766 / 4.1.2-ly: 蓝鱼攒批改造。

把 overlay/32766/ 下的完整文件覆盖到已打完全部 32765 补丁的上游树。
只包含 32766 相对 32765 的真实差异（61 个文件），不改上游未涉及的文件。
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

VERSION_CODE = "32767"
VERSION_NAME = "4.1.3-ly"
HERE = Path(__file__).resolve().parent
OVERLAY = HERE / "32766"


def _drop_between(text: str, start_marker: str, end_marker: str, replacement: str, label: str) -> str:
    if start_marker not in text:
        if replacement.strip() in text:
            return text
        raise SystemExit(f"FATAL: {label} 起点缺失")
    start = text.index(start_marker)
    end = text.index(end_marker, start)
    return text[:start] + replacement + text[end:]


def _drop_superuser_nav(text: str) -> str:
    if "onOpenSulog" not in text:
        return text
    start = text.index("navigationIcon = {")
    end = text.index("actions = {", start)
    return text[:start] + text[end:]


ROOT_SERVICE_HELPER = '''    /**
     * RootService（KsuService）枚举：`getPackages(0)` 在 root 进程里调用
     * `PackageManager.getInstalledPackagesAsUser()`，能拿到完整 PackageInfo，
     * 不受调用方 App 的包可见性限制，也不会因 `/data/app` 不可读而丢掉 path。
     */
    private suspend fun loadPackagesViaRootService(): Pair<List<AppInfo>, List<Int>> {
        check(KsuCli.SHELL.isRoot) { "Root access is required" }
        val (binder, connection) = connectKsuService { Log.w(TAG, "KsuService disconnected") }
        try {
            val iface = IKsuInterface.Stub.asInterface(binder)
            val ids = iface.userIds.toList()
            val packages = iface.getPackages(0).list
            val pm = ksuApp.packageManager
            val apps = packages.mapNotNull { info ->
                val ai = info.applicationInfo ?: return@mapNotNull null
                if (ai.uid == WEBVIEW_ZYGOTE_UID || (ai.flags and ApplicationInfo.FLAG_HAS_CODE) == 0) {
                    return@mapNotNull null
                }
                val profile = runCatching { Natives.getAppProfile(info.packageName, ai.uid) }.getOrNull()
                val label = runCatching { ai.loadLabel(pm).toString() }.getOrDefault(info.packageName)
                AppInfo(
                    label = label.ifBlank { info.packageName },
                    packageInfo = info,
                    profile = profile,
                    authorizationUnknown = profile == null,
                )
            }
            Log.i(TAG, "root service packages=${apps.size} users=$ids")
            return apps to ids
        } finally {
            withContext(Dispatchers.Main) { RootService.unbind(connection) }
        }
    }

'''


def _install_root_service_enum(text: str) -> str:
    """KSU 枚举优先走 root 侧 PackageManager，避免 App uid 读不到 /data/app。"""
    if "loadPackagesViaRootService" in text:
        return text
    marker = "    /**\n     * KSU 模式：应用清单来自 PackageManager"
    if marker not in text:
        raise SystemExit("FATAL: KSU 枚举插入锚点缺失")
    text = text.replace(marker, ROOT_SERVICE_HELPER + marker, 1)
    old_decl = "    private fun loadKsuAppList(): Result<Pair<List<AppInfo>, List<Int>>> = runCatching {"
    new_decl = "    private suspend fun loadKsuAppList(): Result<Pair<List<AppInfo>, List<Int>>> = runCatching {"
    if old_decl not in text:
        raise SystemExit("FATAL: loadKsuAppList 声明锚点缺失")
    text = text.replace(old_decl, new_decl, 1)
    old_head = "        val users = rootUsers()\n        val apps = LinkedHashMap<String, AppInfo>()"
    new_head = (
        "        val rootService = runCatching { loadPackagesViaRootService() }.getOrNull()\n"
        "        val users = rootService?.second?.takeIf { it.isNotEmpty() } ?: rootUsers()\n"
        "        val apps = LinkedHashMap<String, AppInfo>()\n\n"
        "        rootService?.first?.forEach { app ->\n"
        "            if (app.uid == WEBVIEW_ZYGOTE_UID) return@forEach\n"
        "            apps.putIfAbsent(\"${app.packageName}:${app.uid}\", app)\n"
        "        }"
    )
    if old_head not in text:
        raise SystemExit("FATAL: loadKsuAppList 头部锚点缺失")
    return text.replace(old_head, new_head, 1)


def _add_system_apps_toggle(root: Path) -> None:
    miuix = root / "manager/src/main/java/com/maplesu/core/ui/screen/superuser/SuperUserMiuix.kt"
    text = miuix.read_text(encoding="utf-8")
    if "show-system-apps" in text:
        return
    anchor = "                        items(uiState.groupedApps, key = { it.uid }, contentType = { \"group\" }) { group ->"
    block = """                        item(key = "show-system-apps") {
                            Row(
                                modifier = Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 2.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Text(
                                    text = stringResource(R.string.show_system_apps),
                                    fontSize = 14.sp,
                                    color = colorScheme.onSurfaceVariantSummary,
                                    modifier = Modifier.weight(1f),
                                )
                                Switch(
                                    checked = uiState.showSystemApps,
                                    onCheckedChange = {
                                        if (it != uiState.showSystemApps) actions.onToggleShowSystemApps()
                                    },
                                )
                            }
                        }
"""
    if anchor not in text:
        raise SystemExit("FATAL: Miuix 系统应用开关锚点缺失")
    text = text.replace(anchor, block + anchor, 1)
    text = text.replace(
        "import top.yukonga.miuix.kmp.basic.Scaffold",
        "import top.yukonga.miuix.kmp.basic.Scaffold\nimport top.yukonga.miuix.kmp.basic.Switch",
        1,
    )
    text = text.replace(
        "import androidx.compose.foundation.layout.fillMaxSize",
        "import androidx.compose.foundation.layout.fillMaxSize\nimport androidx.compose.foundation.layout.fillMaxWidth",
        1,
    )
    miuix.write_text(text, encoding="utf-8")

    material = root / "manager/src/main/java/com/maplesu/core/ui/screen/superuser/SuperUserMaterial.kt"
    text = material.read_text(encoding="utf-8")
    anchor = "                itemsIndexed(uiState.groupedApps, key = { _, item -> item.uid }) { index, group ->"
    block = """                item(key = "show-system-apps") {
                    ListItem(
                        headlineContent = { Text(stringResource(R.string.show_system_apps)) },
                        trailingContent = {
                            Switch(
                                checked = uiState.showSystemApps,
                                onCheckedChange = {
                                    if (it != uiState.showSystemApps) actions.onToggleShowSystemApps()
                                },
                            )
                        },
                    )
                }
"""
    if anchor not in text:
        raise SystemExit("FATAL: Material 系统应用开关锚点缺失")
    text = text.replace(anchor, block + anchor, 1)
    text = text.replace(
        "import androidx.compose.material3.Text",
        "import androidx.compose.material3.Switch\nimport androidx.compose.material3.Text",
        1,
    )
    material.write_text(text, encoding="utf-8")


def patch(root: Path) -> None:
    root = root.resolve()
    if not root.is_dir():
        raise SystemExit(f"FATAL: source root not found: {root}")
    if not OVERLAY.is_dir():
        raise SystemExit(f"FATAL: overlay missing: {OVERLAY}")

    files = sorted(p for p in OVERLAY.rglob("*") if p.is_file())
    if len(files) < 60:
        raise SystemExit(f"FATAL: overlay file count {len(files)} < 60")
    shutil.copytree(OVERLAY, root, dirs_exist_ok=True)

    # ── UI 删除项（按用户 2026-11-30 指定）────────────────────────────────
    # 设置页：隐身 + 网页管理器（开关、复制链接、浏览器打开）整组下架。
    for rel in (
        "manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsMiuix.kt",
        "manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsMaterial.kt",
    ):
        p = root / rel
        text = p.read_text(encoding="utf-8")
        text = _drop_between(
            text,
            "                // W18 三卡",
            "                // 卸载 + 日志 + 关于",
            "                // 隐身 / 网页管理器整组已按用户要求下架。\n\n",
            rel,
        )
        text = text.replace(
            "    val workModeEntry = uiState.workModeEntry\n    val bf = uiState.bFeatures\n",
            "    val workModeEntry = uiState.workModeEntry\n",
            1,
        )
        p.write_text(text, encoding="utf-8")

    # 超级用户页：删掉左上角“Sulog”文档图标，其余排序/搜索入口保留。
    for rel in (
        "manager/src/main/java/com/maplesu/core/ui/screen/superuser/SuperUserMiuix.kt",
        "manager/src/main/java/com/maplesu/core/ui/screen/superuser/SuperUserMaterial.kt",
    ):
        p = root / rel
        text = p.read_text(encoding="utf-8")
        p.write_text(_drop_superuser_nav(text), encoding="utf-8")
    _add_system_apps_toggle(root)

    # ── 超级用户列表根因修复 ─────────────────────────────────────────────
    repo = root / "manager/src/main/java/com/maplesu/core/data/repository/SuperUserRepositoryImpl.kt"
    text = repo.read_text(encoding="utf-8")
    old_split = "val split = body.indexOf('=')"
    new_split = "val split = body.lastIndexOf('=')"
    if old_split in text:
        text = text.replace(old_split, new_split, 1)
    elif new_split not in text:
        raise SystemExit("FATAL: 超级用户包名解析锚点缺失")
    # Android 11+ /data/app/~~xxx==/pkg==/base.apk 的路径本身含 '='，
    # 包名必须按最后一个 '=' 切分；否则整份 root 枚举路径无效，页面只剩 WebView Zygote。
    old_fallback = "if (apps.isEmpty()) {"
    if old_fallback in text:
        text = text.replace(old_fallback, "run {", 1)
    elif "pm.getInstalledPackages(0)" not in text:
        raise SystemExit("FATAL: PackageManager 兜底锚点缺失")
    # 无论 root 枚举是否成功，都合并当前用户 PackageManager 清单；
    # root 侧条目已在 map 中，putIfAbsent 不会覆盖。
    text = _install_root_service_enum(text)
    if "loadPackagesViaRootService" not in text:
        raise SystemExit("FATAL: root 侧 PackageManager 枚举未写入")
    repo.write_text(text, encoding="utf-8")

    gradle = (root / "manager/build.gradle.kts").read_text(encoding="utf-8")
    if f"versionCode = {VERSION_CODE}" not in gradle:
        raise SystemExit(f"FATAL: versionCode 不是 {VERSION_CODE}")
    if f'versionName = "{VERSION_NAME}"' not in gradle:
        raise SystemExit(f"FATAL: versionName 不是 {VERSION_NAME}")
    if not (root / "manager/src/main/assets/theme_market_fallback.json").is_file():
        raise SystemExit("FATAL: 主题兜底索引缺失")
    if not (root / "manager/src/main/res/drawable-nodpi/default_wallpaper.jpg").is_file():
        raise SystemExit("FATAL: 默认壁纸缺失")
    if not (root / "manager/src/main/java/com/maplesu/core/theme/ThemeCatalog.kt").is_file():
        raise SystemExit("FATAL: 5 套主题白名单缺失")
    print(f"32767 overlay applied: {len(files)} files / {VERSION_CODE}/{VERSION_NAME}")


if __name__ == "__main__":
    patch(Path(sys.argv[1] if len(sys.argv) > 1 else "src"))
