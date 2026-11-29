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


# ---- 32764-2 文案统一（八页范围内中文口径） ----

ZH = "manager/src/main/res/values-zh-rCN/strings.xml"
EN = "manager/src/main/res/values/strings.xml"

ZH_MAP = {
    "jailbreak_mode": "临时 root 模式",
    "home_jailbreak": "临时 root 模式",
    "jailbreak_timeout": "临时 root 激活失败，请查看日志",
    "jailbreak_reboot_warning": "当前是临时 root 模式，重启后会失去 root，开机后需要重新激活。确定重启？",
    "settings_sucompat": "经典 su 兼容",
    "settings_sucompat_summary": "让应用通过 /system/bin/su 取得 root（只对新启动的进程生效）",
    "settings_adb_root_summary": "以 root 身份运行 ADB",
    "module_runtime_late_completed": "本次开机的延后脚本已执行完",
    "module_runtime_late_pending": "延后脚本待执行 · 解锁后运行",
    "home_can_install_summary": "已有 root：点这里安装内核，装完重启",
    "home_manager_not_recognized": "尚未被内核识别，点此查看处理办法",
    "home_no_root_entry_summary": "开始准备临时 root 环境",
    "home_working_version": "当前版本 %s",
}

EN_MAP = {
    "jailbreak_mode": "Temporary root",
    "home_jailbreak": "Temporary root",
    "jailbreak_timeout": "Temporary root activation failed. Check the log.",
    "jailbreak_reboot_warning": "Temporary root is active. Rebooting removes root; activate again after boot. Reboot now?",
    "settings_sucompat": "Classic su support",
    "settings_sucompat_summary": "Let apps gain root through /system/bin/su (new processes only)",
    "settings_adb_root_summary": "Run ADB as root",
    "module_runtime_late_completed": "Boot script finished for this session",
    "module_runtime_late_pending": "Boot script pending · runs after unlock",
    "home_can_install_summary": "Root is ready: tap to install the kernel, then reboot",
    "home_manager_not_recognized": "Not recognized by the kernel yet. Tap for options",
    "home_no_root_entry_summary": "Prepare the temporary root environment",
    "home_working_version": "Current version %s",
}

FLASH_ZH = ("当前是临时 root 模式。在未解锁 Bootloader 的设备上刷写分区会破坏 "
            "Android 验证启动，可能导致设备无法开机。请先解锁 Bootloader 再操作。")
FLASH_EN = ("Temporary root is active. Flashing partitions on a locked bootloader breaks "
            "verified boot and may make the device unbootable. Unlock the bootloader first.")


def _rewrite(path, mapping, flash):
    p = ROOT / path
    if not p.is_file():
        print("skip: %s 不存在" % path)
        return
    text = p.read_text(encoding="utf-8")
    changed = 0
    for key, val in mapping.items():
        pat = re.compile(r'(<string name="%s">)(.*?)(</string>)' % re.escape(key), re.S)
        new, n = pat.subn(lambda m: m.group(1) + val + m.group(3), text, count=1)
        if n:
            text = new
            changed += 1
    pat = re.compile(r'(<string name="jailbreak_flash_warning">)(.*?)(</string>)', re.S)
    new, n = pat.subn(lambda m: m.group(1) + flash + m.group(3), text, count=1)
    if n:
        text = new
        changed += 1
    p.write_text(text, encoding="utf-8")
    print("copy: %s 改 %d 条" % (path, changed))


SELF_CHECK = (
    '    appendLine("bw_trace=" + runCatching {\n'
    '        val f = File("/data/local/tmp/bw-trace.log")\n'
    '        if (f.exists()) "exists size=${f.length()}" else "missing"\n'
    '    }.getOrDefault("error"))\n'
    '    appendLine("config_uid_file=" + runCatching {\n'
    '        val f = File("/data/local/tmp/bluewhale/manager.uid")\n'
    '        if (f.exists()) "exists size=${f.length()}" else "missing"\n'
    '    }.getOrDefault("error"))\n'
)


def patch_self_check() -> None:
    p = ROOT / DIAG_KT
    t = p.read_text(encoding="utf-8")
    if 'appendLine("bw_trace=' in t:
        print("skip: 诊断已含 bw_trace 自查行")
        return
    marker = '        appendLine("identity.badge=" + dev.maplesu.manager.identity.IdentityLines.badge(identity))\n'
    if marker not in t:
        raise SystemExit("FATAL: identity.badge 锚点漂移")
    t = t.replace(marker, marker + SELF_CHECK, 1)
    p.write_text(t, encoding="utf-8")
    print("patched: 诊断追加 bw_trace / config_uid_file 自查行")


def copy_pass() -> None:
    _rewrite(ZH, ZH_MAP, FLASH_ZH)
    _rewrite(EN, EN_MAP, FLASH_EN)





# ---- 32764-3 Shizuku 状态实时化（断连即显示未连接/需重新授权） ----

SCREEN = "manager/src/main/java/dev/maplesu/manager/capability/CapabilityCenterScreen.kt"
CAP_ZH = "manager/src/main/res/values-zh-rCN/maplesu_capability.xml"
CAP_EN = "manager/src/main/res/values/maplesu_capability.xml"

BODY_ANCHOR = "private fun CapabilityBody(ui: CapabilityCenterUi, viewModel: CapabilityCenterViewModel) {\n"
BODY_PATCH = BODY_ANCHOR + """    // 32764：进页即探活并每 3 秒复检，Shizuku 断连后不再显示旧的「已授权」
    androidx.compose.runtime.LaunchedEffect(Unit) {
        while (true) {
            viewModel.refresh()
            kotlinx.coroutines.delay(3_000)
        }
    }
"""

PERM_OLD = "            stringResource(if (ui.granted) R.string.capability_ready else R.string.capability_denied),\n"
PERM_NEW = ("            stringResource(\n"
            "                when {\n"
            "                    !ui.running -> R.string.capability_permission_offline\n"
            "                    ui.granted -> R.string.capability_ready\n"
            "                    else -> R.string.capability_denied\n"
            "                },\n"
            "            ),\n")

CAP_ZH_MAP = {
    "capability_title": "Shizuku 通道",
    "capability_entry_summary": "用 Shizuku 的 shell 权限查看设备与应用，不需要 root",
    "capability_off": "未连接",
    "capability_permission_offline": "服务未连接，需要重新授权",
}
CAP_EN_MAP = {
    "capability_title": "Shizuku channel",
    "capability_entry_summary": "Read devices and apps with Shizuku shell access; no root needed",
    "capability_off": "Not connected",
    "capability_permission_offline": "Service not connected; re-grant permission",
}


def _cap_rewrite(path, mapping):
    p = ROOT / path
    if not p.is_file():
        print("skip: %s 不存在" % path)
        return
    t = p.read_text(encoding="utf-8")
    for key, val in mapping.items():
        if 'name="%s"' % key in t:
            t = re.sub(r'(<string name="%s">)(.*?)(</string>)' % re.escape(key),
                       lambda m: m.group(1) + val + m.group(3), t, count=1, flags=re.S)
        else:
            t = t.replace("</resources>", '    <string name="%s">%s</string>\n</resources>' % (key, val), 1)
    p.write_text(t, encoding="utf-8")
    print("capability copy: %s" % path)


def patch_shizuku_live() -> None:
    p = ROOT / SCREEN
    if not p.is_file():
        raise SystemExit("FATAL: CapabilityCenterScreen.kt 不存在")
    t = p.read_text(encoding="utf-8")
    if "capability_permission_offline" in t:
        print("skip: 能力页已实时化")
        return
    if BODY_ANCHOR not in t:
        raise SystemExit("FATAL: CapabilityBody 锚点漂移")
    t = t.replace(BODY_ANCHOR, BODY_PATCH, 1)
    if PERM_OLD not in t:
        raise SystemExit("FATAL: 权限状态行锚点漂移")
    t = t.replace(PERM_OLD, PERM_NEW, 1)
    p.write_text(t, encoding="utf-8")
    print("patched: Shizuku 探活每 3 秒 + 断连显示未连接/需重新授权")
    _cap_rewrite(CAP_ZH, CAP_ZH_MAP)
    _cap_rewrite(CAP_EN, CAP_EN_MAP)


if __name__ == "__main__":
    patch_diag()
    patch_cert_line()
    patch_self_check()
    copy_pass()
    patch_shizuku_live()
    bump()
    print("OK: 32764 结论自洽 + 文案统一 + 诊断自查行 + Shizuku 实时化 就位")
