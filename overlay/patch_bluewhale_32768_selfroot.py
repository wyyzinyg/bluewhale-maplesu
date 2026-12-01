#!/usr/bin/env python3
"""Restore the built-in DirtyFrag hand-off as a no-root fallback.

32750 removed every self-jailbreak entry because root was supposed to come
from an external tool.  The K60 test shows the external tool can finish its
own late-load while BluefishSU still gets no manager.  This patch only puts
the old in-app hand-off back for the case "app has no root", behind the
existing JailbreakSelectionDialog; it does not touch the normal root UI.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "src")
HOME_SCREEN = "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeScreen.kt"
DIAG = "manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnostics.kt"


def _replace_once(path: Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise SystemExit("missing anchor: " + label)
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print("patched:", label)


def main() -> None:
    home = (ROOT / HOME_SCREEN)
    text = home.read_text(encoding="utf-8")

    import_line = "import dev.maplesu.manager.jailbreak.JailbreakSelectionDialog\n"
    if import_line not in text:
        anchor = "import dev.maplesu.manager.workmode.ui.WorkModeSwitchSheet\n"
        if anchor not in text:
            raise SystemExit("missing import anchor")
        text = text.replace(anchor, import_line + anchor, 1)

    state_anchor = "    var initialPageEntryHandled by rememberSaveable { mutableStateOf(false) }\n"
    if "var showJailbreakSelection by rememberSaveable" not in text:
        text = text.replace(
            state_anchor,
            state_anchor
            + "    var showJailbreakSelection by rememberSaveable { mutableStateOf(false) }\n",
            1,
        )

    # Auto-open only while the app has neither root nor manager.  Once root is
    # obtained the dialog never appears again.
    effect_anchor = "    LaunchedEffect(isCurrentPage) {\n"
    if "showJailbreakSelection = true" not in text:
        text = text.replace(
            effect_anchor,
            "    LaunchedEffect(displayState.isManager, displayState.isRootAvailable, entryFacts.hidden.masking) {\n"
            "        if (!displayState.isManager && !displayState.isRootAvailable && !entryFacts.hidden.masking) {\n"
            "            showJailbreakSelection = true\n"
            "        }\n"
            "    }\n\n"
            + effect_anchor,
            1,
        )

    dead = "        // 3.22.11-bw：蓝鱼不再自带提权，越狱选择弹窗整体移除（root 由外部工具提供）。\n"
    block = (
        "    if (showJailbreakSelection) {\n"
        "        JailbreakSelectionDialog(\n"
        "            onDismiss = { showJailbreakSelection = false },\n"
        "            onActivated = {\n"
        "                showJailbreakSelection = false\n"
        "                viewModel.refresh()\n"
        "            },\n"
        "        )\n"
        "    }\n"
    )
    if block not in text:
        if dead in text:
            text = text.replace(dead, block, 1)
        else:
            raise SystemExit("missing dialog insertion point")
    home.write_text(text, encoding="utf-8")
    print("patched: self-root fallback dialog")

    diag = ROOT / DIAG
    diag_text = diag.read_text(encoding="utf-8")
    diag_text = diag_text.replace(
        "检测到 DirtyFrag 标记但 ksud 缺失；本应用不再自行 late-load，请在月虹提权助手中确认 BluefishSU Ultra 已授权，或改用修补 Boot 镜像",
        "检测到 DirtyFrag 标记但 ksud 缺失；点首页的“修复 Root”重新执行内置接管，或改用修补 Boot 镜像",
    )
    diag.write_text(diag_text, encoding="utf-8")
    print("patched: diagnostics fallback wording")


if __name__ == "__main__":
    main()
