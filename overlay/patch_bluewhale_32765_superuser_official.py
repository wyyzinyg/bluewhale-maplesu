#!/usr/bin/env python3
"""32765-superuser：超级用户页改用官方 KernelSU 管理器源码（tiann/KernelSU）二次开发。

基线：官方 `ui/screen/superuser` 的 SuperUserMaterial / SuperUserMiuix / SuperUserScreen。
保留：我们的 `SuperUserUiState`（超集：含 suEnabled / blockedReason / suState）
与 `SuperUserViewModel`（MapleSU 后端：ModeRuntime、ManagerAuthorizations、SuperuserOps）。
适配：包名 me.weishu.kernelsu -> com.maplesu.core；Screen 进页补 refreshSuState()；
      SuperUserActions 新增字段给默认值，避免官方构造点编译失败。
不搬：官方 ViewModel / UiState / Repository（我们的后端已覆盖且更完整）。
"""

import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()

SRC_DIR = Path(__file__).resolve().parent / "bluefish_superuser"
PKG = "manager/src/main/java/com/maplesu/core/ui/screen/superuser"

FILES = {
    "SuperUserMaterial.kt": PKG + "/SuperUserMaterial.kt",
    "SuperUserMiuix.kt": PKG + "/SuperUserMiuix.kt",
    "SuperUserScreen.kt": PKG + "/SuperUserScreen.kt",
}
UI_STATE = PKG + "/SuperUserUiState.kt"

MARKER = "官方 KernelSU 管理器基线（BluefishSU 二次开发）"
ACTION_OLD = "    val onEnableSu: () -> Unit,\n"
ACTION_NEW = "    val onEnableSu: () -> Unit = {},\n"


def copy_ui() -> None:
    for name, rel in FILES.items():
        src = (SRC_DIR / name).read_text(encoding="utf-8")
        if MARKER not in src:
            raise SystemExit("FATAL: 源文件缺基线标记 " + name)
        dst = ROOT / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(src, encoding="utf-8")
        print(f"wrote: {rel} ({len(src.splitlines())} 行，官方基线)")


def relax_actions() -> None:
    p = ROOT / UI_STATE
    t = p.read_text(encoding="utf-8")
    if ACTION_NEW in t:
        print("skip: onEnableSu 已有默认值")
        return
    if ACTION_OLD not in t:
        raise SystemExit("FATAL: SuperUserActions.onEnableSu 锚点漂移")
    p.write_text(t.replace(ACTION_OLD, ACTION_NEW, 1), encoding="utf-8")
    print("patched: SuperUserActions.onEnableSu 加默认值（官方构造点不带该参数）")


if __name__ == "__main__":
    copy_ui()
    relax_actions()
    print("OK: 超级用户页已切到官方 KernelSU 基线（二次开发：包名映射 + refreshSuState + actions 默认值）")
