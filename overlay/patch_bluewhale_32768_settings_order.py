#!/usr/bin/env python3
"""32768 r8：设置页把「诊断日志」卡移到「卸载」卡上方。

Miuix 与 Material 两个设置页都改；只调整顺序，不改诊断卡内容/动作。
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


MIUIX_BLOCK = '''                if (!appearanceOnly && diagnosticsState != null) {
                    item(key = "root-diagnostics") {
                        RootDiagnosticsSection(
                            state = diagnosticsState,
                            onRetry = onDiagnosticsRetry,
                            onSendLog = { showSendLogDialog = true },
                            flat = LocalFlatUi.current,
                        )
                        Spacer(Modifier.height(12.dp))
                        SendLogDialog(
                            show = showSendLogDialog,
                            onDismissRequest = { showSendLogDialog = false },
                            loadingDialog = loadingDialog,
                        )
                    }
                }
'''

MIUIX_ANCHOR = '''                // 卸载 + 日志 + 关于：与 KSU 一样放在最后。
                val showNormalUninstall = modePolicy.shows(SettingsSection.KSU_UNINSTALL) &&
                    uiState.managerValid && !uiState.hiddenMasked
'''

MATERIAL_BLOCK = '''                if (diagnosticsState != null) {
                    Column(modifier = GroupPadding) {
                        RootDiagnosticsSection(
                            state = diagnosticsState,
                            onRetry = onDiagnosticsRetry,
                            onSendLog = { showBottomSheet = true },
                        )
                        Spacer(Modifier.height(12.dp))
                    }
                }
'''

MATERIAL_ANCHOR = '''                // 卸载 + 日志 + 关于：与 KSU 一样放在最后。
                val showNormalUninstall = modePolicy.shows(SettingsSection.KSU_UNINSTALL) &&
                    uiState.managerValid && !uiState.hiddenMasked
'''


def move(rel: str, block: str, anchor: str) -> None:
    p, s = read(rel)
    if block + "\n" + anchor in s:
        print(f"skip {rel}: already above uninstall")
        return
    if block not in s:
        raise SystemExit(f"FATAL: diagnostics block not found in {rel}")
    s = s.replace(block, "", 1)
    if anchor not in s:
        raise SystemExit(f"FATAL: uninstall anchor not found in {rel}")
    s = s.replace(anchor, block + "\n" + anchor, 1)
    p.write_text(s, encoding="utf-8")
    print(f"patch {rel}: diagnostics above uninstall")


move(
    "manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsMiuix.kt",
    MIUIX_BLOCK,
    MIUIX_ANCHOR,
)
move(
    "manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsMaterial.kt",
    MATERIAL_BLOCK,
    MATERIAL_ANCHOR,
)
