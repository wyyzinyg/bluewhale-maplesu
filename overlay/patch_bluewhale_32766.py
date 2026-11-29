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

    # 热修：Android 11+ /data/app/~~xxx==/pkg==/base.apk 的路径本身含 '='，
    # 包名必须按最后一个 '=' 切分；indexOf 会让整份 root 枚举解析失败，
    # 超级用户页最终只剩 WebView Zygote。
    repo = root / "manager/src/main/java/com/maplesu/core/data/repository/SuperUserRepositoryImpl.kt"
    text = repo.read_text(encoding="utf-8")
    old = "val split = body.indexOf('=')"
    if old in text:
        repo.write_text(text.replace(old, "val split = body.lastIndexOf('=')", 1), encoding="utf-8")
    elif "val split = body.lastIndexOf('=')" not in text:
        raise SystemExit("FATAL: 超级用户包名解析锚点缺失")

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
