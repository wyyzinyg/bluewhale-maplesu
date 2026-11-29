#!/usr/bin/env python3
"""32759：认主证书长度上限修复（改为动态分配）。

现场证据（dmesg，模块 32650 / 包名 com.blue.whale.mask）：
    Searching manager com.blue.whale.mask...
    cert length overlimit
    Found manager base.apk ... manager gen: -1

`apk_sign.c` 里 `#define CERT_MAX_LENGTH 1024`，而发布证书 DER 是 1355 字节。
`certificate_size != expected_size` 已经通过（EXPECTED_SIZE=1355 传对了），
随后死在 `certificate_size > CERT_MAX_LENGTH`，`ksu_manager_apk_gen()` 恒 -1。

直接把上限调大不行：栈上 `char cert[CERT_MAX_LENGTH]` 会顶到
`-Wframe-larger-than=2048`（实测 2240 超限编译失败）。
改为 kvmalloc 动态分配证书缓冲，栈上不再放大数组；上限只做合理性保护。
"""
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "src").resolve()

APK_SIGN = "third_party/kernelsu/applied/kernel/manager/apk_sign.c"
GRADLE = "manager/build.gradle.kts"

failures = []

OLD = '''#define CERT_MAX_LENGTH 1024
    if (certificate_size != expected_size)
        return false;

    if (certificate_size > CERT_MAX_LENGTH) {
        pr_info("cert length overlimit\\n");
        return false;
    }

    char cert[CERT_MAX_LENGTH];
    if (!read_exact(fp, cert, certificate_size, pos, certificates_end))
        return false;

    unsigned char digest[SHA256_DIGEST_SIZE];
    if (ksu_sha256(cert, certificate_size, digest)) {
        pr_info("sha256 error\\n");
        return false;
    }

    char hash_str[SHA256_DIGEST_SIZE * 2 + 1];
    hash_str[SHA256_DIGEST_SIZE * 2] = '\\0';

    bin2hex(hash_str, digest, SHA256_DIGEST_SIZE);
    pr_info("sha256: %s, expected: %s\\n", hash_str, expected_sha256);
    return strcmp(expected_sha256, hash_str) == 0;
'''

NEW = '''/* 32759：发布证书 DER 为 1355 字节。原实现用栈上 char cert[1024]：
 * 既装不下证书，又受 -Wframe-larger-than=2048 约束（放大到 2048 会超栈）。
 * 改为 kvmalloc 动态分配，上限仅作合理性保护。 */
#define CERT_MAX_LENGTH 4096
#if CERT_MAX_LENGTH < 1400
#error "CERT_MAX_LENGTH too small for BlueWhale release cert (1355 bytes)"
#endif
    if (certificate_size != expected_size)
        return false;

    if (certificate_size > CERT_MAX_LENGTH) {
        pr_info("cert length overlimit\\n");
        return false;
    }

    char *cert = kvmalloc(certificate_size, GFP_KERNEL);
    if (!cert) {
        pr_info("cert alloc failed\\n");
        return false;
    }

    bool matched = false;
    unsigned char digest[SHA256_DIGEST_SIZE];
    char hash_str[SHA256_DIGEST_SIZE * 2 + 1];

    if (!read_exact(fp, cert, certificate_size, pos, certificates_end))
        goto out_free;

    if (ksu_sha256(cert, certificate_size, digest)) {
        pr_info("sha256 error\\n");
        goto out_free;
    }

    hash_str[SHA256_DIGEST_SIZE * 2] = '\\0';
    bin2hex(hash_str, digest, SHA256_DIGEST_SIZE);
    pr_info("sha256: %s, expected: %s\\n", hash_str, expected_sha256);
    matched = strcmp(expected_sha256, hash_str) == 0;

out_free:
    kvfree(cert);
    return matched;
'''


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


patch(APK_SIGN, OLD, NEW, "apk_sign: 证书缓冲改动态分配")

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
print("\nOK: 32759 证书长度修复命中")
