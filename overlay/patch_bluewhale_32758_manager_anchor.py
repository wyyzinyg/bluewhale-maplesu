#!/usr/bin/env python3
"""32758：修管理器认主宏名不匹配（EXPECTED_SIZE vs EXPECTED_SIZE2）。

根因：`manager/apk_sign.c` 的认主函数在证书校验通过后走
`#ifdef EXPECTED_SIZE2` 分支；而 `kernel/Kbuild` 只注入了
`-DEXPECTED_SIZE` / `-DEXPECTED_HASH`，宏 `EXPECTED_SIZE2` 永远未定义，
于是固定 `return -1` —— 管理器永远不被认主，所有「仅管理器」的
ioctl/超调用返回 EPERM，首页永远「未安装」。

本补丁只做一件事：在 Kbuild 里把同一对常量再以 `EXPECTED_SIZE2` /
`EXPECTED_HASH2` 名字注入，让证书闸门真正生效。不改逻辑、不改签名、
不动任何 root 链行为，单变量，便于验证。
"""
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "src").resolve()

KBUILD = "third_party/kernelsu/applied/kernel/Kbuild"
GRADLE = "manager/build.gradle.kts"

failures = []

def patch(rel, old, new, label):
    p = ROOT / rel
    if not p.is_file():
        failures.append(f"{rel}: 文件不存在（{label}）")
        return
    t = p.read_text(encoding="utf-8")
    if new in t:
        print(f"skip: {label}（已应用）")
        return
    if old not in t:
        failures.append(f"{rel}: 锚点未命中（{label}）")
        return
    p.write_text(t.replace(old, new, 1), encoding="utf-8")
    print(f"patched: {label}")

# ── 认主闸门：补 EXPECTED_SIZE2 / EXPECTED_HASH2 ──────────────────────────
patch(
    KBUILD,
    '''ccflags-y += -DEXPECTED_SIZE=$(KSU_EXPECTED_SIZE)
ccflags-y += -DEXPECTED_HASH=\\"$(KSU_EXPECTED_HASH)\\"
''',
    '''ccflags-y += -DEXPECTED_SIZE=$(KSU_EXPECTED_SIZE)
ccflags-y += -DEXPECTED_HASH=\\"$(KSU_EXPECTED_HASH)\\"
# 32758：apk_sign.c 的认主函数判据是 EXPECTED_SIZE2/EXPECTED_HASH2，
# 只注入 EXPECTED_SIZE/HASH 会让它走 #else 分支固定 return -1。
# 同一对常量，两个名字都给，认主闸门才真正生效。
ccflags-y += -DEXPECTED_SIZE2=$(KSU_EXPECTED_SIZE)
ccflags-y += -DEXPECTED_HASH2=\\"$(KSU_EXPECTED_HASH)\\"
$(info -- KernelSU manager v2 signature anchor: $(KSU_EXPECTED_SIZE) / $(KSU_EXPECTED_HASH))
''',
    "kbuild: EXPECTED_SIZE2/HASH2",
)

p = ROOT / GRADLE
if not p.is_file():
    failures.append(f"{GRADLE}: 文件不存在（版本）")
else:
    t = p.read_text(encoding="utf-8")
    code = re.search(r"versionCode\s*=\s*(\d+)", t)
    if not code:
        failures.append(f"{GRADLE}: 找不到 versionCode")
    else:
        current = int(code.group(1))
        if current == 32758:
            print("skip: 版本已是 32758/3.22.19-bw")
        elif current == 32757:
            t = re.sub(r"versionCode\s*=\s*\d+", "versionCode = 32758", t, count=1)
            t = re.sub(r'versionName\s*=\s*"[^"]+"', 'versionName = "3.22.19-bw"', t, count=1)
            p.write_text(t, encoding="utf-8")
            print("bump 32757/3.22.18-bw -> 32758/3.22.19-bw")
        else:
            failures.append(f"{GRADLE}: 版本既不是 32757 也不是 32758（实际 {current}）")

if failures:
    print("\n补丁失败：", file=sys.stderr)
    for item in failures:
        print(" - " + item, file=sys.stderr)
    sys.exit(1)
print("\nOK: 32758 认主锚点修复命中")
