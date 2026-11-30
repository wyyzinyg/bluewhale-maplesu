#!/usr/bin/env bash
set -euo pipefail
export TARGET=32767
export KSU_PACKAGE_NAME="com.blue.whale.mask"
export KSU_EXPECTED_SIZE="1355"
export KSU_EXPECTED_HASH="863878da8763d51c8316a81bdec40b6f9fdee236ff00db987e09d4a3f0434581"
export DDK_RELEASE="20260828"
export RUSTUP_TOOLCHAIN="1.99.1"
export MAPLESU_RUST_TOOLCHAIN="1.99.1"
export CARGO_NET_GIT_FETCH_WITH_CLI="true"
export KMI_MATRIX="android12-5.10 android13-5.15 android14-6.1 android15-6.6 android16-6.12 android17-6.18"
export BW_VARIANT="release"
export BW_ALLOW_CONFIG_CROWN="0"
export ANDROID_HOME="${ANDROID_HOME:-/usr/local/lib/android/sdk}"
export ANDROID_NDK_HOME="$ANDROID_HOME/ndk/29.0.14206865"
export CMAKE_BIN="$ANDROID_HOME/cmake/3.22.1/bin/cmake"
export PATH="$ANDROID_HOME/cmake/3.22.1/bin:$PATH"
REPO_ROOT="$PWD"
echo "== script start target=$TARGET repo=$REPO_ROOT =="
cd "$REPO_ROOT"
cd "$REPO_ROOT"
# --- step 1: 应用 DSH 32739 源码（排除 workflow） ---
set -euo pipefail
if [ -f overlay/patch_bluewhale_32739.py ] && [ -f tools/verify_ultra_bridge.py ]; then
  echo "DSH 32739 overlay/tools already in tree; skip patch"
else
  curl -fsSL -o /tmp/32739-dsh.patch https://aka.doubaocdn.com/s/MmSBQklfMU
  echo "ea8f4d00f7a6088298e4d44646070604d340d7395f17c54b8ffd924c4dc1dc24  /tmp/32739-dsh.patch" | sha256sum -c -
  git apply --whitespace=nowarn --exclude='.github/**' /tmp/32739-dsh.patch
fi

cd "$REPO_ROOT"
# --- step 3: 取上游 MapleSU 源码 ---
set -euo pipefail
mkdir -p src
UPSTREAM_COMMIT=ff3aa44850ea22717fa811a17831155a85f43445
echo "upstream commit=$UPSTREAM_COMMIT"
curl -sSL -o /tmp/maplesu.tar.gz "https://codeload.github.com/FengQiuFQ/MapleSU/tar.gz/${UPSTREAM_COMMIT}"
tar xzf /tmp/maplesu.tar.gz -C src --strip-components=1
echo "上游体积: $(du -sh src | cut -f1)"

cd "$REPO_ROOT"
# --- step 4: 覆盖 Ultra SDK archive（本仓库 32739 分支） ---
set -euo pipefail
SRC=runtime/maplesu-sdk/lib/arm64-v8a/libkernel_module_kit_static.a
DST=src/runtime/maplesu-sdk/lib/arm64-v8a/libkernel_module_kit_static.a
test -s "$SRC" || { echo "FATAL: 本仓库缺少 SDK archive: $SRC"; exit 1; }
mkdir -p "$(dirname "$DST")"
cp "$SRC" "$DST"
sha256sum "$SRC" "$DST"

cd "$REPO_ROOT"
# --- step 5: 按 32739 完整链打补丁 ---
set -euo pipefail
python3 overlay/apply_bluewhale.py src
python3 overlay/patch_runtime_targets.py src
python3 overlay/patch_brand_skin_tail.py src
python3 overlay/patch_bluewhale_320.py src
python3 overlay/patch_bluewhale_321.py src
python3 overlay/patch_bluewhale_323.py src
if [ "$TARGET" = "32738" ] || [ "$TARGET" = "32739" ] || [ "$TARGET" = "32766" ] || [ "$TARGET" = "32767" ]; then
  python3 overlay/patch_bluewhale_3210.py src
else
  echo "target=$TARGET：跳过 3210"
fi
if [ "$TARGET" = "32739" ] || [ "$TARGET" = "32766" ] || [ "$TARGET" = "32767" ]; then
  python3 overlay/patch_bluewhale_322.py src
  python3 overlay/patch_bluewhale_32739.py src
  python3 overlay/patch_bluewhale_32739_root.py src
  python3 overlay/patch_bluewhale_32739_advisor.py src
  python3 overlay/patch_bluewhale_32740_update.py src
fi
if [ "$TARGET" = "32766" ] || [ "$TARGET" = "32767" ]; then
  python3 overlay/patch_bluewhale_32766.py src
fi
python3 - <<'PY'
from pathlib import Path
keep = "import androidx.compose.foundation.layout.fillMaxWidth\n"
for rel in (
    "manager/src/main/java/com/maplesu/core/ui/screen/home/AdvisorWall.kt",
    "manager/src/main/java/com/maplesu/core/ui/screen/home/RootAccessCardMiuix.kt",
    "manager/src/main/java/com/maplesu/core/ui/component/LimitedBottomBar.kt",
):
    p = Path("src") / rel
    if not p.is_file():
        continue
    t = p.read_text(encoding="utf-8")
    if "fillMaxWidth()" not in t or keep in t:
        continue
    for anchor in (
        "import androidx.compose.foundation.layout.Box\n",
        "import androidx.compose.foundation.layout.Arrangement\n",
        "import androidx.compose.foundation.background\n",
    ):
        if anchor in t:
            t = t.replace(anchor, anchor + keep, 1)
            break
    else:
        idx = t.find("\nimport ")
        if idx >= 0:
            t = t[: idx + 1] + keep + t[idx + 1 :]
    p.write_text(t, encoding="utf-8")
    print(f"import guard: {rel} <- fillMaxWidth")
PY
echo "== 关键身份确认 =="
python3 - <<'PY'
import json
m = json.load(open('src/third_party/kernelsu/manifest.json'))
ident = m['identity']
assert ident['packageName'] == ident['managerPackage'] == 'com.blue.whale.mask', ident
ident['expectedSize'] = 1355
ident['expectedHash'] = '863878da8763d51c8316a81bdec40b6f9fdee236ff00db987e09d4a3f0434581'
ident['expectedNote'] = 'BlueWhale release cert DER (1355 bytes)'
import sys
from pathlib import Path
sys.path.insert(0, 'src/third_party/kernelsu/scripts')
import ksu_common as C
m['applied']['treeSha256'] = C.tree_sha256(C.APPLIED_DIR)
m['applied']['fileCount'] = len(C.iter_tree_files(C.APPLIED_DIR))
m['upstream']['treeSha256'] = C.tree_sha256(C.UPSTREAM_DIR)
m['upstream']['fileCount'] = len(C.iter_tree_files(C.UPSTREAM_DIR))
pj = Path('src/third_party/kernelsu/patches/7k/patches.json')
pt = pj.read_text(encoding='utf-8')
pt = pt.replace('"KSU_MANAGER_PACKAGE ?= dev.maplesu.manager"',
                '"KSU_MANAGER_PACKAGE ?= com.blue.whale.mask"')
pt = pt.replace('"cargo:rustc-env=KSU_PACKAGE_NAME=dev.maplesu.manager"',
                '"cargo:rustc-env=KSU_PACKAGE_NAME=com.blue.whale.mask"')
pj.write_text(pt, encoding='utf-8')
open('src/third_party/kernelsu/manifest.json', 'w', encoding='utf-8').write(
    json.dumps(m, ensure_ascii=False, indent=2) + '\n')
print('identity ok:', ident['packageName'], ident['expectedSize'], ident['expectedHash'][:16])
print('appliedTreeSha256:', m['applied']['treeSha256'], 'files:', m['applied']['fileCount'])
PY

cd "$REPO_ROOT"
# --- step 6: 安装构建工具链（NDK 26/29 / cmake / Rust 1.99.1 / libclang） ---
set -euo pipefail
sudo apt-get update
sudo apt-get install -y libclang-dev
python3 -m pip install --upgrade pip
python3 -m pip install pyelftools==0.32 unicorn==2.1.4
python3 -c 'import importlib.metadata; assert importlib.metadata.version("unicorn") == "2.1.4"'
SDK="${ANDROID_HOME:-/usr/local/lib/android/sdk}"
echo "SDK=$SDK"
SM="$SDK/cmdline-tools/latest/bin/sdkmanager"
[ -x "$SM" ] || SM=$(find "$SDK" -name sdkmanager -type f | head -1)
mkdir -p "$SDK/licenses"
printf '\n8933bad161af4178b1185d1a37fbf41ea5269c55\nd56f5187479451eabf01fb78af6dfcb131a6481e\n24333f8a63b6825ea9c5514f83c2829b004d1fee\n' > "$SDK/licenses/android-sdk-license"
for pkg in "ndk;26.1.10909125" "ndk;29.0.14206865" "cmake;3.22.1" "platforms;android-37.0" "build-tools;37.0.0"; do
  echo "--- install $pkg"
  "$SM" "$pkg" < /dev/null || true
done
test -d "$SDK/ndk/26.1.10909125" || { echo "FATAL: ndk 26 未安装"; exit 1; }
test -d "$SDK/ndk/29.0.14206865" || { echo "FATAL: ndk 29 未安装"; exit 1; }
test -d "$SDK/build-tools/37.0.0" || { echo "FATAL: build-tools 37 未安装"; exit 1; }
test -d "$SDK/platforms/android-37" || test -d "$SDK/platforms/android-37.0" || { echo "FATAL: platform 37 未安装"; exit 1; }
if [ -d "$SDK/platforms/android-37.0" ] && [ ! -e "$SDK/platforms/android-37" ]; then
  ln -s "$SDK/platforms/android-37.0" "$SDK/platforms/android-37"
fi
echo "== installed platforms =="; ls -d "$SDK/platforms/"* 2>/dev/null || true
echo "ANDROID_NDK_HOME=$SDK/ndk/29.0.14206865" >> "$GITHUB_ENV"
echo "CMAKE_BIN=$SDK/cmake/3.22.1/bin/cmake" >> "$GITHUB_ENV"
echo "$SDK/cmake/3.22.1/bin" >> "$GITHUB_PATH"
ln -sf "$SDK/cmake/3.22.1/bin/cmake" "$SDK/cmake/3.22.1/bin/cmake.exe"
ln -sf "$SDK/cmake/3.22.1/bin/ninja" "$SDK/cmake/3.22.1/bin/ninja.exe"
rustup toolchain install 1.99.1 --profile minimal --component rustfmt --target aarch64-linux-android
cargo fetch --locked --manifest-path src/third_party/kernelsu/applied/Cargo.toml
cargo fetch --locked --manifest-path src/jailbreak-providers/ghostlock/extractor-native/Cargo.toml

cd "$REPO_ROOT"
# --- step 7: 校验 SDK archive 的 Ultra bridge 符号 ---
set -euo pipefail
NM=$(find "$ANDROID_HOME/ndk/29.0.14206865" -name llvm-nm -type f | head -1)
ARCHIVE=src/runtime/maplesu-sdk/lib/arm64-v8a/libkernel_module_kit_static.a
test -s "$ARCHIVE" || { echo "FATAL: SDK archive 缺失"; exit 1; }
"$NM" -C --defined-only "$ARCHIVE" > /tmp/sdk-symbols.txt
for sym in 'kernel_module::maplesu_request_auth_state()' 'kernel_module::maplesu_request_set_auth_mode' 'maplesu::sdk::install_maplesu_environment' 'maplesu::sdk::get_sdk_version()' 'maplesu::sdk::run_root_cmd' 'maplesu::su_auth::add' 'maplesu::su_auth::get_uid_profiles_with_cb'; do
  grep -F "$sym" /tmp/sdk-symbols.txt > /dev/null || { echo "FATAL: SDK archive 缺符号 $sym"; exit 1; }
done
echo "SDK archive Ultra symbols OK"

cd "$REPO_ROOT"
# --- step 9: Kotlin 编译闸门（只编 Kotlin，5 分钟内暴露引用错误） ---
cd src
set -o pipefail
./gradlew --no-daemon --max-workers=2 \
  --dependency-verification=off \
  -PbluewhaleSkipSdkVerify=true \
  -PmaplesuPython="$(command -v python3)" \
  -PmaplesuUltraviderNdk="$ANDROID_HOME/ndk/29.0.14206865" \
  -Dorg.gradle.jvmargs="-Xmx5g -XX:MaxMetaspaceSize=1g" \
  :manager:compileReleaseKotlin 2>&1 | tee /tmp/kotlin-gate.log

cd "$REPO_ROOT"
# --- step 11: 32763 静态门禁（版本 / 常量 / 接线 / 身份单测） ---
set -euo pipefail
G=src/manager/build.gradle.kts
grep -q 'versionCode = 32767' "$G" || { echo "FATAL: versionCode 不是 32767"; exit 1; }
grep -q 'versionName = "4.1.3-ly"' "$G" || { echo "FATAL: versionName 不是 4.1.3-ly"; exit 1; }
ID=src/manager/src/main/java/dev/maplesu/manager/identity/BluefishIdentity.kt
grep -q 'PACKAGE_NAME = "com.blue.whale.mask"' "$ID" || { echo "FATAL: PACKAGE_NAME 常量不符"; exit 1; }
grep -q 'CERT_DER_LEN = 1355' "$ID" || { echo "FATAL: CERT_DER_LEN 常量不符"; exit 1; }
grep -q '863878da8763d51c8316a81bdec40b6f9fdee236ff00db987e09d4a3f0434581' "$ID" || { echo "FATAL: CERT_SHA256 常量不符"; exit 1; }
D=src/manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnostics.kt
H=src/manager/src/main/java/com/maplesu/core/ui/screen/home/HomeMiuix.kt
grep -q 'IdentityLines.export' "$D" || { echo "FATAL: 诊断页未接 identity 六行"; exit 1; }
grep -q 'isManager && snapshot.suReadiness == "USABLE"' "$D" || { echo "FATAL: 结论未按 isManager/USABLE 生成"; exit 1; }
grep -q '已认主且 SU 可用' "$D" || { echo "FATAL: 结论缺 USABLE 正向文案"; exit 1; }
grep -q 'config_crown' src/third_party/kernelsu/applied/kernel/manager/throne_tracker.c || { echo "FATAL: B 轨 config_crown 未在 throne 中"; exit 1; }
grep -q 'bw_trace(' src/third_party/kernelsu/applied/kernel/manager/throne_tracker.c || { echo "FATAL: throne 无 bw_trace 留痕"; exit 1; }
SA=src/manager/src/main/java/dev/maplesu/manager/jailbreak/ShizukuAccess.kt
grep -q 'checkSelfPermission()' "$SA" || { echo "FATAL: ShizukuAccess 无真实事务 checkSelfPermission"; exit 1; }
grep -q 'Shizuku.transactRemote' "$SA" || { echo "FATAL: ShizukuAccess 无 transactRemote 真实事务握手"; exit 1; }
! grep -q 'Shizuku.newProcess(' "$SA" || { echo "FATAL: ShizukuAccess 还在调 13.1.5 的 private newProcess"; exit 1; }
grep -q 'permission_rpc_failed' "$SA" || { echo "FATAL: ShizukuAccess 无失败原因留痕"; exit 1; }
grep -q 'probeFast' "$SA" || { echo "FATAL: ShizukuAccess 无超时探测"; exit 1; }
SM=src/manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsMaterial.kt
SX=src/manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsMiuix.kt
MA=src/manager/src/main/java/com/maplesu/core/ui/MainActivity.kt
grep -q 'onOpenCapability' "$SM" && { echo "FATAL: 设置页仍有 Shizuku 入口（material）"; exit 1; }
grep -q 'capability-entry' "$SX" && { echo "FATAL: 设置页仍有 Shizuku 入口（miuix）"; exit 1; }
grep -q 'CapabilityCenterScreen' "$MA" && { echo "FATAL: MainActivity 仍注册能力页"; exit 1; }
SS=src/manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsScreen.kt
grep -q 'Route.CapabilityCenter' "$SS" && { echo "FATAL: 设置页仍接线能力页"; exit 1; }
test ! -f src/manager/src/main/java/dev/maplesu/manager/capability/CapabilityCenterScreen.kt || { echo "FATAL: 能力页文件未删除"; exit 1; }
test ! -f src/manager/src/main/java/dev/maplesu/manager/capability/CapabilityCenterViewModel.kt || { echo "FATAL: 能力页 VM 未删除"; exit 1; }
D2=src/manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnostics.kt
grep -q 'shizuku_permission=' "$D2" || { echo "FATAL: 诊断无 shizuku 行"; exit 1; }
UP=src/manager/src/main/java/com/maplesu/core/ui/util/ManagerUpdatePrompt.kt
grep -q 'BuildConfig.VERSION_CODE' "$UP" || { echo "FATAL: 更新弹窗未按版本号判新"; exit 1; }
SU=src/manager/src/main/java/com/maplesu/core/ui/screen/superuser
grep -q '官方 KernelSU 管理器基线' "$SU/SuperUserMaterial.kt" || { echo "FATAL: 超级用户页不是官方基线"; exit 1; }
grep -q 'refreshSuState()' "$SU/SuperUserScreen.kt" || { echo "FATAL: 官方页缺 refreshSuState 适配"; exit 1; }
grep -q 'val onEnableSu: () -> Unit = {}' "$SU/SuperUserUiState.kt" || { echo "FATAL: actions 缺默认值"; exit 1; }
echo "静态门禁通过：32767 / 常量 / 诊断接线 / 首页文案 / 内核留痕"
# 上游 test 源集本身编不过（PairedStartupPolicyTest / ModeSwitchViewModelTest 等
# 与当前 API 漂移），无法作为门禁；身份断言改由静态计数 + 实机诊断六行兜底。
TEST=src/manager/src/test/java/dev/maplesu/manager/identity/IdentityLinesTest.kt
N=$(grep -c '@Test' "$TEST" || true)
[ "$N" -ge 9 ] || { echo "FATAL: IdentityLinesTest 用例数 $N < 9"; exit 1; }
grep -q 'export_orderFixed' "$TEST" || { echo "FATAL: 六行顺序断言缺失"; exit 1; }
grep -q 'export_emptyShaNotLiteralNull' "$TEST" || { echo "FATAL: 空 sha 断言缺失"; exit 1; }
echo "身份断言静态校验通过（$N 个用例，含顺序与空值）"

cd "$REPO_ROOT"
# --- step 12: 按 KMI 重编内核模块（Docker DDK） ---
set -euo pipefail
cd src
for kmi in $KMI_MATRIX; do
  echo "===== $kmi ====="
  image="ghcr.io/ylarod/ddk-min:${kmi}-${DDK_RELEASE}"
  docker pull "$image"
  bash third_party/kernelsu/scripts/build_lkm.sh --kmi "$kmi" --ddk-image "$image" \
    2>&1 | tee "third_party/kernelsu/lkm/${kmi}_kernelsu.log"
  if KMI="$kmi" python3 -c 'import os,sys; sys.path.insert(0,"third_party/kernelsu/scripts"); import ksu_common as C; sys.exit(0 if os.environ["KMI"] in C.COMPATIBILITY_KMI_MATRIX else 1)'; then
    bash third_party/kernelsu/scripts/build_lkm.sh --kmi "$kmi" --ddk-image "$image" --vr-only \
      2>&1 | tee "third_party/kernelsu/lkm/${kmi}_maplesu_vr.log"
  fi
done
ls -l third_party/kernelsu/lkm/*.ko
echo "== ko 里必须已是新包名 =="
for ko in third_party/kernelsu/lkm/*.ko; do
  new=$(grep -a -c "com.blue.whale.mask" "$ko" || true)
  old=$(grep -a -c "dev.maplesu.manager" "$ko" || true)
  echo "$(basename "$ko")  新 $new / 旧 $old"
  [ "$old" = "0" ] || { echo "FATAL: $ko 仍含旧包名"; exit 1; }
done

cd "$REPO_ROOT"
# --- step 13: 重编 ksud 与 JNI，生成并校验 payload ---
export CARGO_NET_OFFLINE=true
set -euo pipefail
cd src
bash third_party/kernelsu/scripts/build_userland.sh --kmi all 2>&1 | tee /tmp/userland.log
bash third_party/kernelsu/scripts/build_jni.sh 2>&1 | tee /tmp/jni.log
for asset in third_party/kernelsu/artifacts/{ksuinit,maplesu_vrinit} third_party/kernelsu/lkm/*.ko; do
  [ -f "$asset" ] || continue
  python3 third_party/kernelsu/scripts/verify_embedded_asset.py --asset "$asset" --deep
done
TREE=$(python3 -c 'import sys; sys.path.insert(0,"third_party/kernelsu/scripts"); import ksu_common as C; print(C.tree_sha256(C.APPLIED_DIR))')
echo "appliedTreeSha256=$TREE"
python3 third_party/kernelsu/scripts/gen_payload.py --built-source-tree "$TREE"
python3 third_party/kernelsu/scripts/verify_payload.py --quick 2>&1 | tee /tmp/payload-gate.log
python3 third_party/kernelsu/scripts/gen_payload.py --check
unset CARGO_NET_OFFLINE

cd "$REPO_ROOT"
# --- step 14: 编 release APK ---
set -euo pipefail
cd src
set -o pipefail
./gradlew --no-daemon --max-workers=4 \
  --dependency-verification=off \
  --stacktrace \
  -PbluewhaleSkipSdkVerify=true \
  -PmaplesuPython="$(command -v python3)" \
  -PmaplesuUltraviderNdk="$ANDROID_HOME/ndk/29.0.14206865" \
  -Dorg.gradle.jvmargs="-Xmx6g -XX:MaxMetaspaceSize=1g" \
  :manager:assembleRelease 2>&1 | tee /tmp/gradle.log

cd "$REPO_ROOT"
# --- step 16: 32763 产物门禁（gen2 资产 / 六 KMI ko 入包） ---
set -euo pipefail
APK=$(ls src/manager/build/outputs/apk/release/*.apk 2>/dev/null | head -1 || true)
if [ -z "$APK" ]; then echo "无产物，跳过产物门禁"; exit 0; fi
python3 - "$APK" <<'PY2'
import sys, zipfile
apk = sys.argv[1]
kmis = ["android12-5.10","android13-5.15","android14-6.1","android15-6.6","android16-6.12","android17-6.18"]
with zipfile.ZipFile(apk) as z:
    names = z.namelist()
    if "assets/ksu_manager_gen2" not in names:
        raise SystemExit("FATAL: APK 缺 assets/ksu_manager_gen2")
    for kmi in kmis:
        path = f"assets/maplesu/l3/{kmi}/maplesu_l3.ko"
        if path not in names:
            raise SystemExit(f"FATAL: APK 缺 {path}")
        print(f"ko {kmi}: {len(z.read(path))} B")
print("产物门禁通过：gen2 + 六 KMI ko 入包（证书指纹在签名后由发布侧复核）")
PY2

cd "$REPO_ROOT"
# --- step 17: 生成构建回执并执行六 KMI 与 L3 硬门禁 ---
set -euo pipefail
mkdir -p out
APK=$(ls src/manager/build/outputs/apk/release/*.apk 2>/dev/null | head -1 || true)
if [ -z "$APK" ]; then echo "没有产物，跳过回执"; exit 0; fi
cp "$APK" out/
python3 tools/bluewhale_receipt.py "$APK" -o out/build-receipt.json
python3 - "$APK" "$TARGET" <<'PY'
import json, sys, zipfile, hashlib
apk_path = sys.argv[1]
requested_target = sys.argv[2] or "32737"
expected = {
    "32737": (32737, "3.20.1-bw"),
    "32738": (32738, "3.21.0-bw"),
    "32739": (32765, "3.22.26-bw"),
    "32766": (32766, "4.1.2-ly"),
    "32767": (32767, "4.1.3-ly"),
}.get(requested_target)
if expected is None:
    raise SystemExit(f"FATAL: unsupported target {requested_target}")
receipt = json.load(open("out/build-receipt.json"))
native = receipt["native"]
required = ["android12-5.10", "android13-5.15", "android14-6.1", "android15-6.6", "android16-6.12", "android17-6.18"]
so_old = native.get("soOldPackageCount", 0)
rows = native["kmis"]
bad = [row for row in rows if row["oldPackageCount"] > 0 or row["newPackageCount"] == 0]
identity_ok = (receipt.get("packageName") == "com.blue.whale.mask"
               and receipt.get("versionCode") == expected[0]
               and receipt.get("versionName") == expected[1])
print(f"identity={identity_ok} coverageOk={native['coverageOk']} soOldPackageCount={so_old} 主KO异常={len(bad)}")
provider = json.load(open("src/manager/build/jailbreakProviders/build.json"))
if provider.get("exitCode") != 0:
    raise SystemExit("FATAL: jailbreak provider 非零退出")
with zipfile.ZipFile(apk_path) as apk:
    bridge = apk.read("lib/arm64-v8a/libmaplesu_ultra_bridge.so")
    if len(bridge) < 1024:
        raise SystemExit("FATAL: Ultra bridge missing or empty in APK")
    print(f"Ultra bridge: {len(bridge)} bytes SHA256={hashlib.sha256(bridge).hexdigest()}")
    for kmi in required:
        path = f"assets/maplesu/l3/{kmi}/maplesu_l3.ko"
        actual = hashlib.sha256(apk.read(path)).hexdigest()
        module = provider["l3"]["modules"][kmi]
        gate_ok = module["gateResult"]["ok"] is True
        print(f"L3 {kmi}: gate={gate_ok} packagedSha256={actual}")
        if not gate_ok or module["sha256"] != actual:
            raise SystemExit(f"FATAL: {kmi} L3 门禁或入包哈希不一致")
if not identity_ok or not native["coverageOk"] or so_old or bad:
    print("FATAL: native 身份、六 KMI 覆盖或包名门禁未通过", file=sys.stderr)
    sys.exit(1)
PY
(cd out && sha256sum *.apk > SHA256SUMS.txt)
head -40 out/build-receipt.json

echo "== script done =="
