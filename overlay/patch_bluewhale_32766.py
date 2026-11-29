"""32766 / 4.1.2-ly: 蓝鱼攒批改造。

把 overlay/32766/ 下的完整文件覆盖到已打完全部 32765 补丁的上游树。
只包含 32766 相对 32765 的真实差异（61 个文件），不改上游未涉及的文件。
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

VERSION_CODE = "32766"
VERSION_NAME = "4.1.2-ly"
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
    repo.write_text(text, encoding="utf-8")

    gradle = (root / "manager/build.gradle.kts").read_text(encoding="utf-8")
    if f"versionCode = {VERSION_CODE}" not in gradle:
        raise SystemExit("FATAL: versionCode 不是 32766")
    if f'versionName = "{VERSION_NAME}"' not in gradle:
        raise SystemExit("FATAL: versionName 不是 4.1.2-ly")
    if not (root / "manager/src/main/assets/theme_market_fallback.json").is_file():
        raise SystemExit("FATAL: 主题兜底索引缺失")
    if not (root / "manager/src/main/res/drawable-nodpi/default_wallpaper.jpg").is_file():
        raise SystemExit("FATAL: 默认壁纸缺失")
    if not (root / "manager/src/main/java/com/maplesu/core/theme/ThemeCatalog.kt").is_file():
        raise SystemExit("FATAL: 5 套主题白名单缺失")
    print(f"32766 overlay applied: {len(files)} files / {VERSION_CODE}/{VERSION_NAME}")


if __name__ == "__main__":
    patch(Path(sys.argv[1] if len(sys.argv) > 1 else "src"))
