#!/usr/bin/env python3
"""32760：给认主链路加无 root 可读的判定轨迹（不改判定逻辑）。

背景：32759 换了证书缓冲实现（ko 从 249856 变 253952，确认新代码已加载），
但应用侧 isManager 仍 false。dmesg 在无 root shell 下读不到，等于盲飞。
本版在认主链每一步把结果写到 /data/local/tmp/bw-trace.log（0644，shell 可读）：
候选扫描 / 包名 / 证书实际与期望尺寸 / 证书长度上限 / SHA 是否匹配 / 世代号 /
crown 后的 manager appid。

判定逻辑一行不改：只加记录，便于下一轮定位到底死在哪一步。
"""
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "src").resolve()

APK_SIGN = "third_party/kernelsu/applied/kernel/manager/apk_sign.c"
THRONE = "third_party/kernelsu/applied/kernel/manager/throne_tracker.c"
GRADLE = "manager/build.gradle.kts"
TRACE_H = "third_party/kernelsu/applied/kernel/manager/bw_trace.h"

failures = []

TRACE_HEADER = '''#ifndef BW_TRACE_H
#define BW_TRACE_H

#include <linux/fs.h>
#include <linux/fcntl.h>
#include <linux/kernel.h>
#include <linux/string.h>

/* 32760 诊断：把认主判定链每一步追加到 /data/local/tmp/bw-trace.log。
 * 文件 0644，shell 无需 root 即可读；判定逻辑本身不受影响。 */
static inline void bw_trace(const char *tag, const char *path, int a, int b)
{
\tstruct file *f;
\tchar buf[320];
\tint n;

\tf = filp_open("/data/local/tmp/bw-trace.log", O_WRONLY | O_CREAT | O_APPEND, 0644);
\tif (IS_ERR(f))
\t\treturn;
\tn = snprintf(buf, sizeof(buf), "[%s] %s a=%d b=%d\\n", tag, path ? path : "-", a, b);
\tif (n > 0 && n < (int)sizeof(buf))
\t\tkernel_write(f, buf, (size_t)n, &f->f_pos);
\tfilp_close(f, NULL);
}

#endif
'''


def write_new(rel, content, label):
    p = ROOT / rel
    if p.is_file() and p.read_text(encoding="utf-8") == content:
        print(f"skip: {label}（已存在）")
        return
    p.write_text(content, encoding="utf-8")
    print(f"created: {label}")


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


write_new(TRACE_H, TRACE_HEADER, "新增 bw_trace.h")

# 1) 头文件引用
patch(
    APK_SIGN,
    '#include "util.h"\n',
    '#include "util.h"\n#include "bw_trace.h"\n',
    "apk_sign: include bw_trace.h",
)
patch(
    THRONE,
    '#include "manager/manager_identity.h"\n',
    '#include "manager/manager_identity.h"\n#include "manager/bw_trace.h"\n',
    "throne: include bw_trace.h",
)

# 2) check_block：证书尺寸/上限/SHA 三处留痕
patch(
    APK_SIGN,
    '''    if (certificate_size != expected_size)
        return false;

    if (certificate_size > CERT_MAX_LENGTH) {
        pr_info("cert length overlimit\\n");
        return false;
    }
''',
    '''    bw_trace("cert_size", NULL, (int)certificate_size, (int)expected_size);
    if (certificate_size != expected_size)
        return false;

    if (certificate_size > CERT_MAX_LENGTH) {
        bw_trace("cert_overlimit", NULL, (int)certificate_size, (int)CERT_MAX_LENGTH);
        pr_info("cert length overlimit\\n");
        return false;
    }
''',
    "apk_sign: 留痕尺寸与上限",
)

patch(
    APK_SIGN,
    '''    matched = strcmp(expected_sha256, hash_str) == 0;

out_free:
''',
    '''    matched = strcmp(expected_sha256, hash_str) == 0;
    bw_trace("cert_sha", NULL, matched ? 1 : 0, 0);

out_free:
''',
    "apk_sign: 留痕 SHA 结论",
)

patch(
    APK_SIGN,
    '''    if (!read_exact(fp, cert, certificate_size, pos, certificates_end))
        goto out_free;

    if (ksu_sha256(cert, certificate_size, digest)) {
        pr_info("sha256 error\\n");
        goto out_free;
    }
''',
    '''    if (!read_exact(fp, cert, certificate_size, pos, certificates_end)) {
        bw_trace("cert_read_fail", NULL, -1, 0);
        goto out_free;
    }

    if (ksu_sha256(cert, certificate_size, digest)) {
        bw_trace("cert_sha_calc_fail", NULL, -2, 0);
        pr_info("sha256 error\\n");
        goto out_free;
    }
''',
    "apk_sign: 留痕读取/计算失败",
)

# 3) ksu_manager_apk_gen：包名、v2 结论、世代号
patch(
    APK_SIGN,
    '''    if (strncmp(pkg, KSU_MANAGER_PACKAGE, sizeof(KSU_MANAGER_PACKAGE))) {
        return -1;
    }
#endif
    if (!check_v2_signature(path, EXPECTED_SIZE, EXPECTED_HASH)) {
#ifdef EXPECTED_SIZE2
        if (!check_v2_signature(path, EXPECTED_SIZE2, EXPECTED_HASH2))
            return -1;
#else
        return -1;
#endif
    }

    return ksu_read_manager_gen(path);
''',
    '''    if (strncmp(pkg, KSU_MANAGER_PACKAGE, sizeof(KSU_MANAGER_PACKAGE))) {
        bw_trace("pkg_mismatch", path, 0, 0);
        return -1;
    }
#endif
    if (!check_v2_signature(path, EXPECTED_SIZE, EXPECTED_HASH)) {
#ifdef EXPECTED_SIZE2
        if (!check_v2_signature(path, EXPECTED_SIZE2, EXPECTED_HASH2)) {
            bw_trace("v2_second_fail", path, -1, 0);
            return -1;
        }
#else
        bw_trace("v2_first_fail", path, -1, 0);
        return -1;
#endif
    }

    {
        int gen = ksu_read_manager_gen(path);
        bw_trace("gen", path, gen, KSU_MANAGER_MIN_GEN);
        return gen;
    }
''',
    "apk_sign: 留痕包名/v2/世代",
)

# 4a) throne_tracker 入口：确认这一轮到底有没有扫描
patch(
    THRONE,
    '''        pr_info("Searching manager " KSU_PACKAGE_NAME "...\\n");''',
    '''        bw_trace("search_start", NULL, 0, 0);
        pr_info("Searching manager " KSU_PACKAGE_NAME "...\\n");''',
    "throne: 留痕扫描入口",
)

# 4) throne_tracker：候选与 crown 结果
patch(
    THRONE,
    '''            int manager_gen = ksu_manager_apk_gen(candidate_path);
''',
    '''            bw_trace("candidate", candidate_path, 0, 0);
            int manager_gen = ksu_manager_apk_gen(candidate_path);
            bw_trace("candidate_gen", candidate_path, manager_gen, KSU_MANAGER_MIN_GEN);
''',
    "throne: 留痕候选世代",
)

patch(
    THRONE,
    '''            crown_manager(candidate_path, uid_data);
''',
    '''            crown_manager(candidate_path, uid_data);
            bw_trace("crowned", candidate_path, (int)ksu_get_manager_appid(), 0);
''',
    "throne: 留痕 crown 结果",
)

# 5) 版本 bump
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
        if current == 32760:
            print("skip: 版本已是 32760/3.22.21-bw")
        elif current == 32759:
            t = re.sub(r"versionCode\s*=\s*\d+", "versionCode = 32760", t, count=1)
            t = re.sub(r'versionName\s*=\s*"[^"]+"', 'versionName = "3.22.21-bw"', t, count=1)
            p.write_text(t, encoding="utf-8")
            print("bump 32759/3.22.20-bw -> 32760/3.22.21-bw")
        else:
            failures.append(f"{GRADLE}: 版本既不是 32759 也不是 32760（实际 {current}）")

if failures:
    print("\n补丁失败：", file=sys.stderr)
    for item in failures:
        print(" - " + item, file=sys.stderr)
    sys.exit(1)
print("\nOK: 32760 认主轨迹留痕命中")
