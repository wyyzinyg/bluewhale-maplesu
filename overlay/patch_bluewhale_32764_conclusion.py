"""32764 / 3.22.25-bw：诊断页 D 段结论按运行态生成（修 USABLE 仍报「守护没起来」）。

现象：C 段已经是 isManager=true / SuReadiness=USABLE / sucompatEffective=true，
D 段仍输出「内核模块已进，但 SU 守护没起来（/dev/dfm6 存在，未扫到 ksud 进程）」。
根因：conclusion() 的分支只按 hasV2 + dfm6 + ksudProcess 判定，没有先看已认主与 SU 可用。

改法：把「已认主 + SU 可用」提到第一条分支；已认主但 SU 未就绪单独一条；后面保留原有断点分支。
锚点缺失直接 FATAL，不静默跳过。
"""

import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()

DIAG_KT = "manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnostics.kt"
GRADLE = "manager/build.gradle.kts"

OLD = '''private fun conclusion(snapshot: RootDiagnosticsSnapshot): String = when {
    !snapshot.hasV2 && snapshot.hasV3 ->
        "APK 只有 v3 签名，KernelSU 只认 v2，管理器不会被认主。需要用 v2 重签。"
    snapshot.dfme2 ->
        "DirtyFrag 调用 ksud late-load 失败（/dev/dfme2 存在）。"
    snapshot.hasV2 && snapshot.dfm6 && snapshot.ksudProcess != "found" ->
        "内核模块已进，但 SU 守护没起来（/dev/dfm6 存在，未扫到 ksud 进程）。"
    snapshot.hasV2 && snapshot.ksudProcess == "found" && snapshot.suReadiness != "USABLE" ->
        "ksud 进程在，但 App 仍无 root。先强制停止并重开本应用，或点「重新检测」。"
'''

NEW = '''private fun conclusion(snapshot: RootDiagnosticsSnapshot): String = when {
    // 32764：先看运行态。已认主且 SU 可用时不能再报「守护没起来」。
    snapshot.isManager && snapshot.suReadiness == "USABLE" ->
        "已认主且 SU 可用：isManager=true，SuReadiness=USABLE，ksud=${snapshot.ksudProcess}，" +
            "本应用域内 su 可直接执行；无需处理。"
    snapshot.isManager && snapshot.suReadiness != "USABLE" ->
        "已认主但 SU 未就绪（isManager=true，SuReadiness=${snapshot.suReadiness}）。先强制停止并重开本应用，或点「重新检测」。"
    !snapshot.hasV2 && snapshot.hasV3 ->
        "APK 只有 v3 签名，KernelSU 只认 v2，管理器不会被认主。需要用 v2 重签。"
    snapshot.dfme2 ->
        "DirtyFrag 调用 ksud late-load 失败（/dev/dfme2 存在）。"
    snapshot.hasV2 && snapshot.dfm6 && snapshot.ksudProcess != "found" ->
        "内核模块已进，但 SU 守护没起来（/dev/dfm6 存在，未扫到 ksud 进程）。"
    snapshot.hasV2 && snapshot.ksudProcess == "found" && snapshot.suReadiness != "USABLE" ->
        "ksud 进程在，但 App 仍无 root。先强制停止并重开本应用，或点「重新检测」。"
'''


def patch_diag() -> None:
    p = ROOT / DIAG_KT
    if not p.is_file():
        raise SystemExit("FATAL: RootDiagnostics.kt 不存在")
    t = p.read_text(encoding="utf-8")
    if "已认主且 SU 可用" in t:
        print("skip: 结论已按运行态生成")
        return
    if OLD not in t:
        raise SystemExit("FATAL: conclusion() 分支锚点漂移")
    t = t.replace(OLD, NEW, 1)
    p.write_text(t, encoding="utf-8")
    print("patched: conclusion() 先看 isManager/suReadiness")


OLD_CERT_LINE = '    appendLine("certificateSha256=${snapshot.certificateSha256}")\n'
NEW_CERT_LINE = ('    appendLine("certificateSha256=${snapshot.certificateSha256}" +\n'
                 '        if (snapshot.hasV2 && !snapshot.hasV3) "（v3 未开；v2 指纹见 identity.certSha256）" else "")\n')


def patch_cert_line() -> None:
    p = ROOT / DIAG_KT
    t = p.read_text(encoding="utf-8")
    if "v3 未开" in t:
        print("skip: 证书行已标注 v2")
        return
    if OLD_CERT_LINE not in t:
        raise SystemExit("FATAL: certificateSha256 行锚点漂移")
    t = t.replace(OLD_CERT_LINE, NEW_CERT_LINE, 1)
    p.write_text(t, encoding="utf-8")
    print("patched: A 段证书行标注 v2 指纹来源")


def bump() -> None:
    p = ROOT / GRADLE
    t = p.read_text(encoding="utf-8")
    if "versionCode = 32764" in t:
        print("skip: 已是 32764/3.22.25-bw")
        return
    if "versionCode = 32763" not in t:
        raise SystemExit("FATAL: versionCode 不是 32763")
    t = re.sub(r"versionCode\s*=\s*\d+", "versionCode = 32764", t, count=1)
    t = re.sub(r'versionName\s*=\s*"[^"]+"', 'versionName = "3.22.25-bw"', t, count=1)
    p.write_text(t, encoding="utf-8")
    print("bump 32763 -> 32764/3.22.25-bw")


if __name__ == "__main__":
    patch_diag()
    patch_cert_line()
    bump()
    print("OK: 32764 结论自洽补丁就位")
