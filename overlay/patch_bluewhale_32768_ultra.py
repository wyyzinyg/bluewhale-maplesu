#!/usr/bin/env python3
"""32768 / 4.2.0-ultra: BluefishSU Ultra 一版全出。

在 32767 完整链之后执行：
  * applicationId / 版本 / 全局品牌
  * 首页固定大卡片、去掉首页布局入口
  * 全字标五色流动
  * 删除 BluefishSU 自建主题，只留 MapleSU / FinaSU
  * 模块卡面统一为自家矢量卡面，关闭自定义入口
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

VERSION_CODE = "32768"
VERSION_NAME = "4.2.0-ultra"
PACKAGE = "com.bluefish.ultra"
OLD_PACKAGE = "com.blue.whale.mask"
HERE = Path(__file__).resolve().parent
OVERLAY = HERE / "32768"


def _die(message: str) -> None:
    raise SystemExit(f"FATAL: {message}")


def _read(path: Path) -> str:
    if not path.is_file():
        _die(f"文件缺失: {path}")
    return path.read_text(encoding="utf-8")


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def _replace_once(path: Path, old: str, new: str, label: str) -> None:
    text = _read(path)
    if new in text and old not in text:
        return
    if old not in text:
        _die(f"{label}: 锚点缺失 {path}")
    _write(path, text.replace(old, new, 1))


def _replace_all(path: Path, old: str, new: str) -> None:
    text = _read(path)
    if old not in text:
        return
    _write(path, text.replace(old, new))


def _drop_between(path: Path, start: str, end: str, label: str, replacement: str = "") -> None:
    text = _read(path)
    if start not in text:
        if replacement.strip() and replacement.strip() in text:
            return
        _die(f"{label}: 起点缺失 {path}")
    start_at = text.index(start)
    end_at = text.index(end, start_at)
    _write(path, text[:start_at] + replacement + text[end_at:])


def patch(root: Path) -> None:
    if not (root / "manager/build.gradle.kts").is_file():
        _die("不是完整源码树")
    # 覆盖层新文件
    shutil.copytree(OVERLAY, root, dirs_exist_ok=True)

    # ── 版本 / 包名 ─────────────────────────────────────────────────────
    gradle = root / "manager/build.gradle.kts"
    text = _read(gradle)
    text = text.replace("applicationId = \"com.blue.whale.mask\"",
                        "applicationId = providers.gradleProperty(\"BLUEFISH_PACKAGE_NAME\").orElse(\"com.bluefish.ultra\").get()", 1)
    text = re.sub(r'versionCode = 3276[67]', f"versionCode = {VERSION_CODE}", text, count=1)
    text = re.sub(r'versionName = "4\.1\.[23]-ly"', f'versionName = "{VERSION_NAME}"', text, count=1)
    if "BLUEFISH_PACKAGE_NAME" not in text or f"versionCode = {VERSION_CODE}" not in text:
        _die("Gradle 版本/包名未写入")
    _write(gradle, text)

    # 包名替换：管理器、运行时、原生树。旧包名只保留在迁移说明/历史文档中。
    for base in (
        root / "manager/src/main/java",
        root / "manager/src/test",
        root / "runtime",
        root / "third_party/kernelsu/applied",
        root / "third_party/kernelsu/manifest.json",
        root / "manager/src/main/AndroidManifest.xml",
    ):
        if base.is_file():
            _replace_all(base, "com.blue.whale.mask", PACKAGE)
        elif base.is_dir():
            for p in base.rglob("*"):
                if not p.is_file() or p.name == "LegacyIdentity.kt":
                    continue
                if p.suffix in {".kt", ".java", ".xml", ".json", ".rs", ".c", ".h", ".mk", ".sh"}:
                    _replace_all(p, "com.blue.whale.mask", PACKAGE)

    # Kbuild 无后缀，上面的扩展名过滤会漏掉；先按 .pr 再按精确值替换。
    kbuild = root / "third_party/kernelsu/applied/kernel/Kbuild"
    if kbuild.is_file():
        text = _read(kbuild)
        text = text.replace("com.blue.whale.mask.pr", PACKAGE)
        text = text.replace("com.blue.whale.mask", PACKAGE)
        text = text.replace("dev.maplesu.manager", PACKAGE)
        _write(kbuild, text)

    # ── 全局用户可见品牌 ───────────────────────────────────────────────
    for p in (root / "manager/src/main/res").rglob("*.xml"):
        text = _read(p)
        if "BluefishSU" not in text:
            continue
        text = text.replace("BluefishSU Ultra", "@@BFSU@@")
        text = text.replace("BluefishSU Normal", "BluefishSU Ultra")
        text = re.sub(r"BluefishSU(?! Ultra)", "BluefishSU Ultra", text)
        text = text.replace("@@BFSU@@", "BluefishSU Ultra")
        text = text.replace("BluefishSU Ultra Ultra", "BluefishSU Ultra")
        _write(p, text)

    # 代码里的用户可见字符串：逐文件定点替换，避免把内部文件名/仓库路径改坏。
    code_files = [
        "manager/src/main/java/com/maplesu/core/ui/screen/home/About7k.kt",
        "manager/src/main/java/com/maplesu/core/ui/component/T3AnnouncementPopup.kt",
        "manager/src/main/java/com/maplesu/core/ui/screen/settings/AppearanceIntroScreen.kt",
        "manager/src/main/java/dev/maplesu/manager/identity/IdentityLines.kt",
        "manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnosticsUi.kt",
        "manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnostics.kt",
        "manager/src/main/java/com/maplesu/core/theme/ThemeDocument.kt",
        "manager/src/main/java/com/maplesu/core/theme/ThemeRepository.kt",
        "manager/src/main/java/com/maplesu/core/ui/component/maple/BrandBannerArt.kt",
        "manager/src/main/java/com/maplesu/core/ui/component/maple/BrandBanner.kt",
    ]
    for rel in code_files:
        p = root / rel
        if not p.is_file():
            continue
        text = _read(p)
        text = text.replace("BluefishSU-diagnostics-", "BluefishSU-Ultra-diagnostics-")
        text = text.replace("Download/BluefishSU", "Download/BluefishSU Ultra")
        text = text.replace("BluefishSU/Themes", "BluefishSU Ultra/Themes")
        text = text.replace('"BluefishSU"', '"BluefishSU Ultra"')
        text = text.replace('"BluefishSU 公告"', '"BluefishSU Ultra 公告"')
        text = text.replace('"BluefishSU（已签名）"', '"BluefishSU Ultra（已签名）"')
        text = text.replace('"BluefishSU Root diagnostics"', '"BluefishSU Ultra Root diagnostics"')
        text = text.replace('"BluefishSU 98260"', '"BluefishSU Ultra 98260"')
        text = text.replace('"BluefishSU 98260 has no packaged escalation profile"',
                            '"BluefishSU Ultra 98260 has no packaged escalation profile"')
        text = text.replace("BluefishSU Ultra Ultra", "BluefishSU Ultra")
        _write(p, text)

    # 代码里仍会显示给用户的旧品牌/旧说明，单独定点收口。
    _replace_once(root / "manager/src/main/java/com/maplesu/core/ui/screen/home/About7k.kt",
                  "### BluefishSU\n", "### BluefishSU Ultra\n", "About 正文标题")
    _replace_once(root / "manager/src/main/java/com/maplesu/core/ui/component/maple/BrandBannerArt.kt",
                  'private const val CREDIT_RIBBON = "BluefishSU · KernelSU · 7kimisu · KernelPatch · GPL-3.0 · "',
                  'private const val CREDIT_RIBBON = "BluefishSU Ultra · KernelSU · 7kimisu · KernelPatch · GPL-3.0 · "',
                  "横幅微缩文字")
    _replace_once(root / "manager/src/main/res/values-zh-rCN/strings_theme.xml",
                  "BluefishSU Ultra主题商店。安装主题会保留你选择的首页排版和设计语言。",
                  "MapleSU 主题商店。安装主题会保留当前首页大卡片和设计语言。",
                  "Maple 主题源说明")
    _replace_once(root / "manager/src/main/res/values/strings_theme.xml",
                  "BluefishSU Ultra theme catalog. Theme packages preserve your home arrangement and design language.",
                  "MapleSU theme catalog. Theme packages preserve the fixed large home card and design language.",
                  "Maple 主题源说明 EN")
    _replace_once(root / "manager/src/main/res/values-zh-rCN/strings.xml",
                  "开始准备临时 root 环境",
                  "请先用月虹提权助手或修补 Boot 获得 root",
                  "无 root 入口旧文案")

    # 旧版模块卡面入口已下架，同时清掉旧的自定义图，避免被备份/迁移带走。
    app = root / "manager/src/main/java/com/maplesu/core/KernelSUApplication.kt"
    _replace_once(app, "        ksuApp = this\n",
                  "        ksuApp = this\n"
                  "        runCatching {\n"
                  "            val hide = dev.maplesu.manager.hide.HideRuntime(this)\n"
                  "            hide.purgeExpired()\n"
                  "            hide.purgeLegacyModuleCards()\n"
                  "        }\n",
                  "HideRuntime 启动清理")

    # 首页备份目录（MediaStore RELATIVE_PATH 之外的返回值也要同步，否则 UI 仍显示旧目录）。
    backup = root / "manager/src/main/java/dev/maplesu/manager/installer/InstallerBootBackup.kt"
    _replace_all(backup, "Download/BluefishSU/backup", "Download/BluefishSU Ultra/backup")

    # ── 主题默认：首次启动跟随系统 ─────────────────────────────────────
    settings_repo = root / "manager/src/main/java/com/maplesu/core/data/repository/SettingsRepositoryImpl.kt"
    if settings_repo.is_file():
        _replace_once(settings_repo, 'getInt("color_mode", 2)', 'getInt("color_mode", 0)', "theme default")
    main_vm = root / "manager/src/main/java/com/maplesu/core/ui/viewmodel/MainActivityViewModel.kt"
    if main_vm.is_file():
        _replace_once(main_vm, 'prefs.getBoolean("bw_brand_skin_v1", false)', 'prefs.getBoolean("bw_brand_skin_v2", false)', "theme default flag")
        _replace_once(main_vm, '.putBoolean("bw_brand_skin_v1", true)', '.putBoolean("bw_brand_skin_v2", true)', "theme default flag write")
        _replace_once(main_vm, 'settingRepo.themeMode = 2', 'settingRepo.themeMode = 0', "theme default value")

    # ── DirtyFrag UMH 路径：包名迁移后内核模块必须 exec 新包 bootstrap ──
    derive = root / "jailbreak-providers/dirtyfrag/derive.py"
    if derive.is_file():
        text = _read(derive)
        text = text.replace('KO_BOOTSTRAP_REPLACEMENT = b"/data/data/dev.maplesu.manager/bs"',
                            'KO_BOOTSTRAP_REPLACEMENT = b"/data/data/com.bluefish.ultra/bs"')
        text = text.replace('"/data/user_de/0/dev.maplesu.manager/', '"/data/user_de/0/com.bluefish.ultra/')
        text = text.replace('"/data/user_de/0/df.root/bootstrap"',
                            '"/data/data/com.bluefish.ultra/bs"')
        text = text.replace(
            "text = _replace(text, '\"/data/data/com.bluefish.ultra/bs\"',\n"
            "                    '\"/data/user_de/0/com.bluefish.ultra/maplesu-bootstrap\"', \"bootstrap path\")",
            "text = _replace(text, '\"/data/user_de/0/df.root/bootstrap\"',\n"
            "                    '\"/data/data/com.bluefish.ultra/bs\"', \"bootstrap path\")")
        _write(derive, text)

    diag = root / "manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnostics.kt"
    if diag.is_file():
        _replace_all(diag, "/data/user_de/0/df.root/", "/data/user_de/0/com.bluefish.ultra/")
    diag_ui = root / "manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnosticsUi.kt"
    if diag_ui.is_file():
        _replace_all(diag_ui, "/data/user_de/0/df.root/", "/data/user_de/0/com.bluefish.ultra/")

    # ── 外部提权模型：首页不再提供“临时 root 模式”入口 ─────────────────
    home_material = root / "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeMaterial.kt"
    _replace_once(home_material, '''        } else if (notInstalled && !state.isLateLoadMode) {
            {
                Button(
                    onClick = actions.onJailbreakClick,
                    colors = ButtonDefaults.buttonColors(
                        containerColor = Color(0xFF2563EB),
                        contentColor = Color.White,
                    ),
                ) {
                    Text(stringResource(R.string.home_jailbreak))
                }
            }
        } else null''', "        } else null", "Material 临时 root 按钮")

    home_miuix = root / "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeMiuix.kt"
    _replace_once(home_miuix, '''                        endActions = {
                            if (!state.isLateLoadMode) {
                                TextButton(
                                    text = stringResource(R.string.home_jailbreak),
                                    onClick = actions.onJailbreakClick,
                                    colors = ButtonDefaults.textButtonColors(
                                        color = Color(0xFF2563EB),
                                        textColor = Color.White,
                                    ),
                                )
                            }
                        },''', "                        endActions = {},", "Miuix 临时 root 按钮")

    home_screen = root / "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeScreen.kt"
    _replace_once(home_screen, "import dev.maplesu.manager.jailbreak.JailbreakSelectionDialog\n", "", "首页提权弹层导入")
    _replace_once(home_screen, "    var showJailbreakSelection by rememberSaveable { mutableStateOf(false) }\n", "", "首页提权弹层状态")
    _replace_once(home_screen, "        onJailbreakClick = { showJailbreakSelection = true },", "        onJailbreakClick = {},", "首页提权动作")

    # 外观页入口已删，路由也不能再留；否则深链/旧导航仍能进入死页面。
    # 该段在 main 变量定义之后执行。

    # ── 诊断口径：/dev/dfm6 只是 late-load 标记，不能等同于内核模块已装 ──
    _replace_once(root / "manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnostics.kt",
                  '        "内核模块已进，但 SU 守护没起来（/dev/dfm6 存在，未扫到 ksud 进程）。"',
                  '        "检测到 late-load 标记（/dev/dfm6），但未扫到 ksud 进程；这不等同于内核模块已装，先确认 seccomp 是否拦截 driver install。"',
                  "诊断结论措辞")
    _replace_once(root / "manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnostics.kt",
                  '''        snapshot.dfm6 ->
            "DirtyFrag 半激活：内核节点在、ksud 缺失；重启后重试越狱，或改用修补 Boot 镜像"''',
                  '''        snapshot.dfm6 ->
            "检测到 DirtyFrag 标记但 ksud 缺失；本应用不再自行 late-load，请在月虹提权助手中确认 BluefishSU Ultra 已授权，或改用修补 Boot 镜像"''',
                  "诊断下一步措辞")

    # ── 首页固定大卡片 / 去掉布局入口 ─────────────────────────────────
    t = root / "manager/src/main/java/com/maplesu/core/theme/ThemeHomeLayout.kt"
    _replace_once(t, "entries.find { it.value == stored } ?: Three", "Large", "固定大卡片")

    mig = root / "manager/src/main/java/com/maplesu/core/ui/util/HomeLayoutMigration.kt"
    if mig.is_file():
        text = _read(mig)
        text = text.replace("if (stored == null || stored == \"large\") editor.putString(LAYOUT_KEY, \"three\")",
                            "editor.putString(LAYOUT_KEY, \"large\")", 1)
        _write(mig, text)

    repo = root / "manager/src/main/java/com/maplesu/core/data/repository/SettingsRepositoryImpl.kt"
    text = _read(repo)
    text = text.replace("get() = appearance.getBoolean(AppearancePrefsPolicy.HOME_LARGE_CARD, true)",
                        "get() = true", 1)
    text = text.replace("putBoolean(AppearancePrefsPolicy.HOME_LARGE_CARD, value)\n            remove(\"home_card_layout\")",
                        "putBoolean(AppearancePrefsPolicy.HOME_LARGE_CARD, true)\n            putString(\"home_card_layout\", \"large\")", 1)
    _write(repo, text)

    body = root / "manager/src/main/java/com/maplesu/core/ui/screen/settings/AppearanceSettingsBody.kt"
    text = _read(body)
    text = text.replace("    val layout = rememberThemeHomeLayout()\n    val layoutLabel = stringResource(when (layout) {\n        ThemeHomeLayout.Large -> R.string.theme_home_large\n        ThemeHomeLayout.Small -> R.string.theme_home_small\n        ThemeHomeLayout.Three -> R.string.theme_home_three\n    })\n", "", 1)
    row = "                { ThemeRow(stringResource(R.string.theme_layout_title),\n                    stringResource(R.string.theme_home_current,layoutLabel),Icons.Rounded.Dashboard,onClick=actions.onOpenLayout) },\n"
    text = text.replace(row, "", 1)
    _write(body, text)

    settings = root / "manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsScreen.kt"
    _replace_once(settings, "        onOpenLayout = { navigator.push(Route.ThemeLayout) },\n", "", "设置页布局入口")

    main = root / "manager/src/main/java/com/maplesu/core/ui/MainActivity.kt"
    _replace_once(main, "                            entry<Route.ThemeLayout>(swipeDismiss = swipeDismiss) { com.maplesu.core.ui.screen.settings.ThemeLayoutScreen() }\n", "", "布局路由")
    _replace_once(main, "                            entry<Route.AppearanceImages>(swipeDismiss = swipeDismiss) { AppearanceImagesScreen() }\n", "", "图片页死路由")
    _replace_once(main, "                            entry<Route.ThemeFont>(swipeDismiss = swipeDismiss) { com.maplesu.core.ui.screen.settings.ThemeFontScreen() }\n", "", "字体页死路由")
    _replace_once(main, "                            entry<Route.ThemeMedia>(swipeDismiss = swipeDismiss) { com.maplesu.core.ui.screen.settings.ThemeMediaScreen() }\n", "", "媒体页死路由")
    _replace_once(settings, "import dev.maplesu.manager.workmode.ui.WorkModeSwitchSheet\n", "", "设置页工作模式导入")
    _replace_once(settings, "    var showWorkModeSheet by rememberSaveable { mutableStateOf(false) }\n", "", "设置页工作模式状态")
    _replace_once(settings, """        onOpenWorkMode = {
            if (!uiState.hiddenMasked && uiState.workModeEntry.showSettingsRow) showWorkModeSheet = true
        },""", "        onOpenWorkMode = {},", "设置页工作模式动作")
    _replace_once(settings, "        WorkModeSwitchSheet(show = showWorkModeSheet && !uiState.hiddenMasked, onDismiss = { showWorkModeSheet = false })\n", "", "设置页工作模式弹层")

    # 工作模式 / 隐藏开关整组下架：单模式后设置页不再提供入口。
    miuix = root / "manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsMiuix.kt"
    if "                // 工作模式与隐藏：同组一张卡片。" in _read(miuix):
        _drop_between(miuix,
                      "                // 工作模式与隐藏：同组一张卡片。",
                      "                // Ultra 专属：MapleSU_Ultra工作环境",
                      "Miuix 工作模式组")
    text = _read(miuix)
    text = text.replace("    val workModeEntry = uiState.workModeEntry\n", "", 1)
    text = text.replace("import dev.maplesu.manager.workmode.ui.workModeNameRes\n", "", 1)
    _write(miuix, text)
    material = root / "manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsMaterial.kt"
    if "                // 工作模式与隐藏：同组。" in _read(material):
        _drop_between(material,
                      "                // 工作模式与隐藏：同组。",
                      "                // Ultra 专属：MapleSU_Ultra工作环境",
                      "Material 工作模式组")
    text = _read(material)
    text = text.replace("import dev.maplesu.manager.workmode.ui.workModeNameRes\n", "", 1)
    _write(material, text)

    # ── 字标：固定完整品牌 + 五色流动 ─────────────────────────────────
    home = root / "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeMiuix.kt"
    text = _read(home)
    text = text.replace("        val defaultTitle = ThemeHomeTitleText(stringResource(R.string.app_name))",
                        "        val defaultTitle = stringResource(R.string.app_name)", 1)
    text = text.replace("            title = if (titleFile != null) \"\" else if (ultra?.visible == true) \"$defaultTitle Ultra\" else defaultTitle,",
                        "            title = if (ultra?.visible == true) \"\" else defaultTitle,", 1)
    text = text.replace("            largeTitle = if (titleFile != null) \"\" else defaultTitle,",
                        "            largeTitle = if (ultra?.visible == true) \"\" else defaultTitle,", 1)
    text = text.replace("else if (ultra?.visible == true) UltraTopBarOverlayMiuix(ultra, scrollBehavior, stringResource(R.string.app_name), Modifier.matchParentSize())",
                        "else if (ultra?.visible == true) UltraTopBarOverlayMiuix(ultra, scrollBehavior, ultraBaseTitle(stringResource(R.string.app_name)), Modifier.matchParentSize())", 1)
    _write(home, text)

    # 字标配色 / 笔刷
    wm = root / "manager/src/main/java/com/maplesu/core/ui/component/maple/UltraWordmark.kt"
    text = _read(wm)
    text = text.replace("    val wordStart: Color,\n    val wordEnd: Color,", "    val wordColors: List<Color>,\n    val wordStart: Color,\n    val wordEnd: Color,", 1)
    text = text.replace("private val DarkPalette = UltraBrandPalette(\n    wordStart = Color(0xFFC4A1FF),",
                        "private val DarkPalette = UltraBrandPalette(\n    wordColors = listOf(\n        Color(0xFF35E0FF), Color(0xFF4C7DFF), Color(0xFF9B5CFF),\n        Color(0xFFFF5CD6), Color(0xFFFFD36E), Color(0xFF35E0FF),\n        Color(0xFF4C7DFF), Color(0xFF9B5CFF), Color(0xFFFF5CD6), Color(0xFFFFD36E),\n    ),\n    wordStart = Color(0xFFC4A1FF),", 1)
    text = text.replace("private val LightPalette = UltraBrandPalette(\n    wordStart = Color(0xFF7C3AED),",
                        "private val LightPalette = UltraBrandPalette(\n    wordColors = listOf(\n        Color(0xFF0E7490), Color(0xFF1D4ED8), Color(0xFF6D28D9),\n        Color(0xFFBE185D), Color(0xFFB45309), Color(0xFF0E7490),\n        Color(0xFF1D4ED8), Color(0xFF6D28D9), Color(0xFFBE185D), Color(0xFFB45309),\n    ),\n    wordStart = Color(0xFF7C3AED),", 1)
    # 替换 brushFor 与缓存字段
    old_brush = '''    private var wordBrush: Brush? = null
    private var wordBrushWidth = -1f

'''
    if old_brush in text:
        text = text.replace(old_brush, "", 1)
    old_func = '''    private fun brushFor(width: Float): Brush {
        val cached = wordBrush
        if (cached != null && wordBrushWidth == width) return cached
        return Brush.linearGradient(
            colors = listOf(palette.wordStart, palette.wordEnd),
            start = Offset.Zero,
            end = Offset(width, 0f),
        ).also {
            wordBrush = it
            wordBrushWidth = width
        }
    }
'''
    new_func = '''    /** 五色品牌渐变，按 6 秒一周期的相位横向流动。 */
    internal fun brushFor(width: Float, time: Float): Brush {
        val phase = ((time / 6f) % 1f + 1f) % 1f
        val span = width.coerceAtLeast(1f) * 2f
        val shift = span * phase
        return Brush.linearGradient(
            colors = palette.wordColors,
            start = Offset(-span + shift, 0f),
            end = Offset(span + shift, 0f),
        )
    }
'''
    if "internal fun brushFor(width: Float, time: Float)" not in text:
        if old_func not in text:
            _die("字标 brushFor 锚点缺失")
        text = text.replace(old_func, new_func, 1)
    text = text.replace("brush = brushFor(wordWidth),", "brush = brushFor(wordWidth, time),", 1)
    # 提供统一去重后缀
    text = text.replace("internal const val ULTRA_WORD = \"Ultra\"\n",
                        "internal const val ULTRA_WORD = \"Ultra\"\n\ninternal fun ultraBaseTitle(title: String): String =\n    if (title.endsWith(\" Ultra\")) title.removeSuffix(\" Ultra\") else title\n", 1)
    # 真实调色板在 UltraBrandTokens.kt（UltraWordmark.kt 只有引用），必须在这里加字段。
    tokens = root / "manager/src/main/java/com/maplesu/core/ui/component/maple/UltraBrandTokens.kt"
    text = _read(tokens)
    if "val wordColors: List<Color>" not in text:
        text = text.replace(
            "internal data class UltraBrandPalette(\n    val wordStart: Color,\n    val wordEnd: Color,",
            "internal data class UltraBrandPalette(\n    /** 五色品牌渐变；brushFor 按 6 秒相位横向流动。 */\n    val wordColors: List<Color>,\n    val wordStart: Color,\n    val wordEnd: Color,",
            1)
        text = text.replace(
            "private val DarkPalette = UltraBrandPalette(\n    wordStart = Color(0xFFC4A1FF),",
            "private val DarkPalette = UltraBrandPalette(\n    wordColors = listOf(\n        Color(0xFF35E0FF), Color(0xFF4C7DFF), Color(0xFF9B5CFF),\n        Color(0xFFFF5CD6), Color(0xFFFFD36E), Color(0xFF35E0FF),\n        Color(0xFF4C7DFF), Color(0xFF9B5CFF), Color(0xFFFF5CD6), Color(0xFFFFD36E),\n    ),\n    wordStart = Color(0xFFC4A1FF),",
            1)
        text = text.replace(
            "private val LightPalette = UltraBrandPalette(\n    wordStart = Color(0xFF7C3AED),",
            "private val LightPalette = UltraBrandPalette(\n    wordColors = listOf(\n        Color(0xFF0E7490), Color(0xFF1D4ED8), Color(0xFF6D28D9),\n        Color(0xFFBE185D), Color(0xFFB45309), Color(0xFF0E7490),\n        Color(0xFF1D4ED8), Color(0xFF6D28D9), Color(0xFFBE185D), Color(0xFFB45309),\n    ),\n    wordStart = Color(0xFF7C3AED),",
            1)
    _write(tokens, text)

    # Miuix 覆盖层：base 也走五色笔刷
    wmm = root / "manager/src/main/java/com/maplesu/core/ui/component/maple/UltraWordmarkMiuix.kt"
    text = _read(wmm)
    text = text.replace("drawText(large.base, topLeft = Offset(titlePadding, wordTop), alpha = largeAlpha)",
                        "drawText(large.base, brush = largeRenderer.brushFor(large.base.size.width, time), topLeft = Offset(titlePadding, wordTop), alpha = largeAlpha)", 1)
    text = text.replace("drawText(small.base, topLeft = Offset(textLeft, textTop), alpha = small0)",
                        "drawText(small.base, brush = smallRenderer.brushFor(small.base.size.width, time), topLeft = Offset(textLeft, textTop), alpha = small0)", 1)
    _write(wmm, text)

    # Material 字标：整段 base 五色 + 防重复 Ultra
    wmat = root / "manager/src/main/java/com/maplesu/core/ui/component/maple/UltraWordmarkMaterial.kt"
    text = _read(wmat)
    text = text.replace(") {\n    if (state == null || !state.visible) {",
                        ") {\n    val brandBase = ultraBaseTitle(baseTitle)\n    if (state == null || !state.visible) {", 1)
    text = text.replace("    val textStyle = LocalTextStyle.current.copy(color = LocalContentColor.current)\n    val brandBase = ultraBaseTitle(baseTitle)\n    val base = rememberTextMeasurer().measure(brandBase, style = textStyle)",
                        "    val textStyle = LocalTextStyle.current.copy(color = LocalContentColor.current)\n    val base = rememberTextMeasurer().measure(brandBase, style = textStyle)", 1)
    text = text.replace("rememberTextMeasurer().measure(baseTitle, style = textStyle)",
                        "rememberTextMeasurer().measure(brandBase, style = textStyle)", 1)
    text = text.replace("        Text(text = \"$baseTitle $ULTRA_WORD\", modifier = modifier, maxLines = 1, overflow = TextOverflow.Ellipsis)",
                        "        Text(text = \"$brandBase $ULTRA_WORD\", modifier = modifier, maxLines = 1, overflow = TextOverflow.Ellipsis)", 1)
    text = text.replace("        measurer.measure(\"$baseTitle $ULTRA_WORD\", style = textStyle).getBoundingBox(baseTitle.length + 1).left",
                        "        measurer.measure(\"$brandBase $ULTRA_WORD\", style = textStyle).getBoundingBox(brandBase.length + 1).left", 1)
    text = text.replace("    Box(modifier = modifier.fillMaxWidth().clearAndSetSemantics { text = AnnotatedString(\"$baseTitle $ULTRA_WORD\"); heading() }) {\n        Text(text = baseTitle, color = Color.Transparent, maxLines = 1, overflow = TextOverflow.Clip)",
                        "    Box(modifier = modifier.fillMaxWidth().clearAndSetSemantics { text = AnnotatedString(\"$brandBase $ULTRA_WORD\"); heading() }) {\n        Text(text = brandBase, color = Color.Transparent, maxLines = 1, overflow = TextOverflow.Clip)", 1)
    text = text.replace("drawText(base, topLeft = Offset(0f, (size.height - base.size.height) / 2f))",
                        "drawText(base, brush = renderer.brushFor(base.size.width, state.time.floatValue), topLeft = Offset(0f, (size.height - base.size.height) / 2f))", 1)
    _write(wmat, text)

    # ── 主题：删除自建源 ───────────────────────────────────────────────
    src = root / "manager/src/main/java/com/maplesu/core/theme/ThemeStoreSource.kt"
    _write(src, '''package com.maplesu.core.theme

import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

/** A catalog endpoint is independent of theme authorship, UI skin and download mode. */
data class ThemeStoreSource(val id: String, val url: String) {
    val urls: List<String> get() = when (this) {
        Maple -> listOf(url, MAPLE_BACKUP)
        else -> listOf(url)
    }

    companion object {
        val Maple = ThemeStoreSource("maplesu", "https://fengqiufq.github.io/maplesu-theme-market/index.json")
        val Fina = ThemeStoreSource("finasu", "https://folk.mysqil.com/api/themes")
        const val MAPLE_BACKUP = "https://raw.githubusercontent.com/FengQiuFQ/maplesu-theme-market/main/index.json"
        const val PREFERENCE = "theme_store_source"
        const val CUSTOM_URL = "theme_store_custom_url"

        fun custom(value: String): ThemeStoreSource {
            val url = requireNotNull(value.trim().toHttpUrlOrNull()) { "Invalid theme index URL" }
            require(url.isHttps && url.username.isEmpty() && url.password.isEmpty() && url.fragment == null) {
                "Use an HTTPS theme index URL without credentials or a fragment"
            }
            return ThemeStoreSource("custom", url.toString())
        }

        internal fun resolve(id: String?, customUrl: String): ThemeStoreSource = when (id) {
            Maple.id -> Maple
            Fina.id -> Fina
            "custom" -> custom(customUrl)
            // 默认不自动应用任何主题；源只作为商店浏览入口，默认给 MapleSU。
            else -> Maple
        }
    }
}
''')

    store = root / "manager/src/main/java/com/maplesu/core/theme/ThemeStore.kt"
    text = _read(store)
    text = text.replace(".getOrDefault(ThemeStoreSource.Bluefish)", ".getOrDefault(ThemeStoreSource.Maple)", 1)
    text = text.replace("        val bluefish = source.id == ThemeStoreSource.Bluefish.id\n", "", 1)
    text = text.replace("            return@withContext if (bluefish) ThemeCatalog.filter(parsed) else parsed", "            return@withContext parsed", 1)
    text = text.replace("                val parsed = if (bluefish) ThemeCatalog.filter(parse(text,origin)) else parse(text,origin)", "                val parsed = parse(text,origin)", 1)
    text = text.replace("                if (!bluefish || parsed.isNotEmpty()) return@withContext parsed", "                return@withContext parsed", 1)
    text = text.replace("        if (bluefish) fallback()?.let { return@withContext it }\n", "", 1)
    # 删除 fallback 函数
    if "    /** 内置 5 套兜底索引" in text:
        start = text.index("    /** 内置 5 套兜底索引")
        end = text.index("    suspend fun local()", start)
        text = text[:start] + text[end:]
    _write(store, text)

    catalog = root / "manager/src/main/java/com/maplesu/core/theme/ThemeCatalog.kt"
    if catalog.is_file():
        catalog.unlink()
    fallback = root / "manager/src/main/assets/theme_market_fallback.json"
    if fallback.is_file():
        fallback.unlink()

    screen = root / "manager/src/main/java/com/maplesu/core/ui/screen/settings/ThemeStoreScreen.kt"
    text = _read(screen)
    text = text.replace('listOf("bluefish","maplesu","finasu","custom").forEach { id ->',
                        'listOf("maplesu","finasu","custom").forEach { id ->', 1)
    text = text.replace('                "bluefish" -> R.string.theme_catalog_bluefish_summary\n', "", 1)
    text = text.replace('    "bluefish" -> "BluefishSU"\n', "", 1)
    text = text.replace('    "bluefish" -> "BluefishSU"\n', "", 1)
    _write(screen, text)

    # ── 模块卡面：关闭自定义，全部自家矢量卡面 ─────────────────────────
    art = root / "manager/src/main/java/com/maplesu/core/ui/util/ModuleCardArt.kt"
    text = _read(art)
    text = text.replace("fun has(context: Context, id: String): Boolean = artFile(context, id).isFile",
                        "fun has(context: Context, id: String): Boolean = false", 1)
    text = text.replace("fun hasAny(context: Context): Boolean = dir(context).listFiles()?.any { it.isFile } == true",
                        "fun hasAny(context: Context): Boolean = false", 1)
    # load 函数体改为 null
    start = text.index("    fun load(context: Context, id: String, targetPx: Int = 0): ImageBitmap?")
    end = text.index("\n    fun loadOriginal", start)
    text = text[:start] + "    fun load(context: Context, id: String, targetPx: Int = 0): ImageBitmap? = null\n" + text[end:]
    _write(art, text)

    for rel in (
        "manager/src/main/java/com/maplesu/core/ui/screen/module/ModuleMiuix.kt",
        "manager/src/main/java/com/maplesu/core/ui/screen/module/ModuleMaterial.kt",
    ):
        p = root / rel
        text = _read(p)
        # 统一卡面：始终自家绘制
        text = text.replace("    val cardArtModifier = if (art != null) {\n        Modifier.squircleClip(CardDefaults.CornerRadius).drawWithContent {\n            drawCardArt(art, size, cardArtScrim)\n            drawContent()\n        }\n    } else Modifier",
                            "    val cardArtModifier = Modifier.bluefishModuleFace()", 1)
        text = text.replace("colors = if (art != null) CardColors(Color.Transparent, colorScheme.onSurfaceContainer)\n            else CardDefaults.defaultColors(),",
                            "colors = CardColors(Color.Transparent, colorScheme.onSurfaceContainer),", 1)
        # 去掉入口按钮与对话框触发
        text = text.replace('''            ModuleCardActionMiuix(
                label = stringResource(R.string.module_card_artwork), icon = Icons.Rounded.Wallpaper,
                background = secondaryContainer, tint = actionIconTint,
                onClick = { showCardArtDialog = true },
            )
''', "", 1)
        text = text.replace('''                FilledTonalButton(
                    modifier = Modifier.defaultMinSize(48.dp, 48.dp),
                    onClick = { showCardArtDialog = true },
                    colors = ButtonDefaults.filledTonalButtonColors(contentColor = MaterialTheme.colorScheme.onSurface),
                    contentPadding = ButtonDefaults.TextButtonContentPadding,
                ) {
                    Icon(Icons.Outlined.Wallpaper, contentDescription = null, modifier = Modifier.size(20.dp))
                    Text(stringResource(R.string.module_card_artwork), modifier = Modifier.padding(start = 6.dp),
                        maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
''', "", 1)
        text = text.replace("    var showCardArtDialog by remember { mutableStateOf(false) }\n", "", 1)
        text = text.replace('''    if (showCardArtDialog) {
        val cardAspect = if (cardSize.height > 0) cardSize.width.toFloat() / cardSize.height else 2.2f
        ModuleCardArtDialog(
            moduleId = module.id, moduleName = module.name, aspect = cardAspect,
            onDismiss = { showCardArtDialog = false },
        )
    }
''', "", 1)
        # import 自家卡面
        if "import com.maplesu.core.ui.component.bluefishModuleFace" not in text:
            anchor = "import com.maplesu.core.ui.util.ModuleCardArt\n"
            if anchor in text:
                text = text.replace(anchor, "import com.maplesu.core.ui.component.bluefishModuleFace\n" + anchor, 1)
            else:
                idx = text.find("\nimport ")
                text = text[:idx + 1] + "import com.maplesu.core.ui.component.bluefishModuleFace\n" + text[idx + 1:]
        _write(p, text)


    # Material 的 TonalCard 分支单独替换（与 Miuix 的 Card 结构不同）。
    mat = root / "manager/src/main/java/com/maplesu/core/ui/screen/module/ModuleMaterial.kt"
    text = _read(mat)
    text = text.replace("""    val cardArtModifier = if (art != null) {
        Modifier.clip(cardShape).drawWithContent {
            drawCardArt(art, size, cardArtScrim)
            drawContent()
        }
    } else Modifier""",
                        "    val cardArtModifier = Modifier.bluefishModuleFace()", 1)
    text = text.replace("        containerColor = if (art != null) Color.Transparent else cardContainer,",
                        "        containerColor = Color.Transparent,", 1)
    _write(mat, text)

    # 旧包名在 client/consumer/jailbreak-providers 里也必须收口，否则 root starter 仍找旧目录。
    text_suffixes = {".kt", ".java", ".kts", ".xml", ".c", ".h", ".rs", ".toml", ".json",
                     ".gradle", ".properties", ".md", ".sh", ".py", ".txt", ".pro", ".mk", ".bp", ".aidl"}
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in text_suffixes:
            continue
        if any(part in {"build", ".gradle", ".git"} for part in path.parts):
            continue
        if path.name == "LegacyIdentity.kt":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        if OLD_PACKAGE in text:
            _write(path, text.replace(OLD_PACKAGE, PACKAGE))

    # 模块卡面旧存储清到隔离区：由后续 DeleteEngine 接管；这里只保证不再读取。
    print(f"32768 overlay applied: {VERSION_CODE}/{VERSION_NAME} package={PACKAGE}")


if __name__ == "__main__":
    patch(Path(sys.argv[1] if len(sys.argv) > 1 else "src"))
