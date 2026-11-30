#!/usr/bin/env python3
"""32761：B 轨（配置认主）+ dev 变体开关。

背景：32759/32760 的 ko 根本没有 B 轨代码（`#ifdef BW_ALLOW_CONFIG_CROWN` 未定义
= 整段不编译），设备写 `/data/local/tmp/bluewhale/manager.uid` 自然不会生效。
本版把 B 轨真正编进去（仅 dev 变体），并保留 32760 的 trace。

约定（与 docs/plan/bluefishsu-v2-20261129.md §七 一致）：
- 文件：/data/local/tmp/bluewhale/manager.uid，单行十进制 uid，4–6 位，0644，无 world-write 位
- 拒绝代号 1..7；uid 与本包不符时记 config_uid_mismatch（不算 reject）
- 成功记 config_crown 并直接 crown，跳过 A 轨
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "src").resolve()
VARIANT = os.environ.get("BW_VARIANT", "release")

THRONE = "third_party/kernelsu/applied/kernel/manager/throne_tracker.c"
KBUILD = "third_party/kernelsu/applied/kernel/Kbuild"
BUILD_LKM = "third_party/kernelsu/scripts/build_lkm.sh"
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


HELPER = '''#ifdef BW_ALLOW_CONFIG_CROWN
#define BW_CFG_PATH "/data/local/tmp/bluewhale/manager.uid"

/* B 轨（dev）：读 shell 级可写的 manager.uid。拒绝代号见 docs/plan §七。 */
static int bw_read_config_uid(unsigned int *out)
{
\tstruct file *f;
\tchar buf[17];
\tssize_t n;
\tloff_t pos = 0;
\tint i, digits = 0;
\tunsigned int v = 0;

\tf = filp_open(BW_CFG_PATH, O_RDONLY, 0);
\tif (IS_ERR(f)) {
\t\tbw_trace("config_open", BW_CFG_PATH, (int)PTR_ERR(f), 0);
\t\treturn -1;
\t}
\tif (!S_ISREG(f->f_inode->i_mode)) {
\t\tbw_trace("config_reject", BW_CFG_PATH, 2, 0);
\t\tfilp_close(f, NULL);
\t\treturn -1;
\t}
\tif (f->f_inode->i_size > 16) {
\t\tbw_trace("config_reject", BW_CFG_PATH, 3, (int)f->f_inode->i_size);
\t\tfilp_close(f, NULL);
\t\treturn -1;
\t}
\tif ((f->f_inode->i_mode & 0002) != 0) {
\t\tbw_trace("config_reject", BW_CFG_PATH, 6, (int)(f->f_inode->i_mode & 0777));
\t\tfilp_close(f, NULL);
\t\treturn -1;
\t}

\tn = kernel_read(f, buf, 16, &pos);
\tfilp_close(f, NULL);
\tif (n <= 0) {
\t\tbw_trace("config_reject", BW_CFG_PATH, 4, 0);
\t\treturn -1;
\t}
\tfor (i = 0; i < n; i++) {
\t\tif (buf[i] == '\\n' || buf[i] == '\\r')
\t\t\tcontinue;
\t\tif (buf[i] < '0' || buf[i] > '9') {
\t\t\tbw_trace("config_reject", BW_CFG_PATH, 4, 0);
\t\t\treturn -1;
\t\t}
\t\tv = v * 10 + (unsigned)(buf[i] - '0');
\t\tdigits++;
\t}
\tif (digits < 4 || digits > 6 || v == 0) {
\t\tbw_trace("config_reject", BW_CFG_PATH, 5, (int)v);
\t\treturn -1;
\t}
\tbw_trace("config_parse", BW_CFG_PATH, (int)v, (int)n);
\t*out = v;
\treturn 0;
}
#endif

'''

# 1) helper 插在 crown_manager 之后
patch(
    THRONE,
    '''struct data_path {
''',
    HELPER + '''struct data_path {
''',
    "throne: 插入 B 轨读取函数",
)

# 2) 判定块插在 manager_package_uid 计算之后、need_rescan 之前
patch(
    THRONE,
    '''    if (need_rescan) {
        // If the apk path still exists, the verification result won't be changed
''',
    '''#ifdef BW_ALLOW_CONFIG_CROWN
    /* B 轨：配置认主。命中即 crown 并跳过 A 轨扫描；未命中回落 A 轨，两者都留痕。 */
    if (manager_package_uid != KSU_INVALID_APPID) {
        unsigned int cfg_uid = 0;
        if (bw_read_config_uid(&cfg_uid) == 0) {
            if ((uid_t)cfg_uid == manager_package_uid) {
                ksu_set_manager_appid((uid_t)cfg_uid);
                bw_trace("config_crown", BW_CFG_PATH, (int)cfg_uid, (int)manager_package_uid);
                cached_manager_apk_path[0] = 0;
                goto prune;
            }
            bw_trace("config_uid_mismatch", BW_CFG_PATH, (int)cfg_uid, (int)manager_package_uid);
        }
    } else {
        bw_trace("config_reject", BW_CFG_PATH, 7, 0);
    }
#endif

    if (need_rescan) {
        // If the apk path still exists, the verification result won't be changed
''',
    "throne: B 轨判定块",
)

# 3) Kbuild：宏开关
patch(
    KBUILD,
    '''ccflags-y += -DKSU_IS_PR_BUILD=$(KSU_IS_PR_BUILD)''',
    '''ccflags-y += -DKSU_IS_PR_BUILD=$(KSU_IS_PR_BUILD)

# 32761：配置认主（B 轨）只在 dev 变体编译；release 必须为 0。
ifndef BW_ALLOW_CONFIG_CROWN
BW_ALLOW_CONFIG_CROWN := 0
endif
$(info -- BlueWhale config crown: $(BW_ALLOW_CONFIG_CROWN))
ifeq ($(BW_ALLOW_CONFIG_CROWN),1)
ccflags-y += -DBW_ALLOW_CONFIG_CROWN=1
endif''',
    "Kbuild: BW_ALLOW_CONFIG_CROWN",
)

# 4) build_lkm.sh：把开关透传进 DDK 容器
patch(
    BUILD_LKM,
    '''KSU_IS_PR_BUILD="${KSU_IS_PR_BUILD:-0}"''',
    '''KSU_IS_PR_BUILD="${KSU_IS_PR_BUILD:-0}"
BW_ALLOW_CONFIG_CROWN="${BW_ALLOW_CONFIG_CROWN:-0}"''',
    "build_lkm: 读取开关",
)

patch(
    BUILD_LKM,
    '''  "KSU_VERSION_PIN=$KSU_VERSION_PIN" "KSU_MANAGER_MIN_GEN=$KSU_MANAGER_MIN_GEN" "KSU_IS_PR_BUILD=$KSU_IS_PR_BUILD"
KO=''',
    '''  "KSU_VERSION_PIN=$KSU_VERSION_PIN" "KSU_MANAGER_MIN_GEN=$KSU_MANAGER_MIN_GEN" "KSU_IS_PR_BUILD=$KSU_IS_PR_BUILD" \\
  "BW_ALLOW_CONFIG_CROWN=$BW_ALLOW_CONFIG_CROWN"
KO=''',
    "build_lkm: 透传开关",
)

# 5) 版本 bump
p = ROOT / GRADLE
if not p.is_file():
    failures.append(f"{GRADLE}: 文件不存在（版本）")
else:
    t = p.read_text(encoding="utf-8")
    m = re.search(r"versionCode\s*=\s*(\d+)", t)
    if not m:
        failures.append(f"{GRADLE}: 找不到 versionCode")
    else:
        cur = int(m.group(1))
        want_name = "3.22.22-bw-dev" if VARIANT == "dev" else "3.22.22-bw"
        if cur == 32761 and f'"{want_name}"' in t:
            print(f"skip: 版本已是 32761/{want_name}")
        elif cur == 32760:
            t = re.sub(r"versionCode\s*=\s*\d+", "versionCode = 32761", t, count=1)
            t = re.sub(r'versionName\s*=\s*"[^"]+"', f'versionName = "{want_name}"', t, count=1)
            p.write_text(t, encoding="utf-8")
            print(f"bump 32760 -> 32761/{want_name} (variant={VARIANT})")
        else:
            failures.append(f"{GRADLE}: 版本既不是 32760 也不是 32761（实际 {cur}）")

if failures:
    print("\n补丁失败：", file=sys.stderr)
    for item in failures:
        print(" - " + item, file=sys.stderr)
    sys.exit(1)
print("\nOK: 32761 B 轨命中")
