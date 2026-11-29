#!/usr/bin/env python3
"""32759：把认主证书长度上限从 1024 提到 2048。

现场证据（dmesg，模块 32650 / 包名 com.blue.whale.mask）：
    Searching manager com.blue.whale.mask...
    cert length overlimit
    Found manager base.apk ... manager gen: -1

`apk_sign.c` 里 `#define CERT_MAX_LENGTH 1024`，而我们的发布证书 DER 是
1355 字节，`certificate_size != expected_size` 已经通过（说明 EXPECTED_SIZE
=1355 传对了），随后死在 `certificate_size > CERT_MAX_LENGTH`，于是
`ksu_manager_apk_gen()` 恒返回 -1，管理器永不被认主。

证书是我们自己的，不能为了迁就代码改小；上限 1355 也远小于内核栈预算，
因此把上限提到 2048，并加一条编译期自检：上限必须容得下 EXPECTED_SIZE。
"""
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "src").resolve()

APK_SIGN = "third_party/kernelsu/applied/kernel/manager/apk_sign.c"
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

patch(
    APK_SIGN,
    '''#define CERT_MAX_LENGTH 1024''',
    '''/* 32759：发布证书 DER 为 1355 字节，原上限 1024 会把认主判死。
 * 2048 足够容纳 2048 位 RSA 证书，也在内核栈预算内。 */
#define CERT_MAX_LENGTH 2048
#if CERT_MAX_LENGTH < 1400
#error "CERT_MAX_LENGTH too small for BlueWhale release cert (1355 bytes)"
#endif''',
    "apk_sign: cert cap 1024 -> 2048",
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
        if current == 32759:
            print("skip: 版本已是 32759/3.22.20-bw")
        elif current == 32758:
            t = re.sub(r"versionCode\s*=\s*\d+", "versionCode = 32759", t, count=1)
            t = re.sub(r'versionName\s*=\s*"[^"]+"', 'versionName = "3.22.20-bw"', t, count=1)
            p.write_text(t, encoding="utf-8")
            print("bump 32758/3.22.19-bw -> 32759/3.22.20-bw")
        else:
            failures.append(f"{GRADLE}: 版本既不是 32758 也不是 32759（实际 {current}）")

if failures:
    print("\n补丁失败：", file=sys.stderr)
    for item in failures:
        print(" - " + item, file=sys.stderr)
    sys.exit(1)
print("\nOK: 32759 证书长度上限修复命中")
