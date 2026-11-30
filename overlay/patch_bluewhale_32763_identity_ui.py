"""32763 / 3.22.24-bw：身份自检接进 UI（诊断报告六行 + 首页徽标）。

32762 只写了 BluefishIdentity / IdentityLines / IdentityLinesTest 三个文件，没人调用，
所以那一版装机后看不到 identity.*。这一版补上唯一缺的一块：

  1. formatRootDiagnosticsReport 增加可选 Context，在 A 段 apkPath 之后追加
     identity.pkg / versionCode / versionName / certDerLen / certSha256 / source 六行
     与 identity.badge 一行；调用点（RootDiagnosticsUi.kt 的 deliver 函数）传 context。
  2. 首页状态卡版本行后面拼 " · " + 三态徽标，值来自同一个快照。

硬失败：锚点找不到直接 SystemExit，不静默跳过——宁可构建红，也不出一版缺徽标的包。
"""

import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()

GRADLE = "manager/build.gradle.kts"
DIAG_KT = "manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnostics.kt"
DIAG_UI = "manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnosticsUi.kt"
HOME = "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeMiuix.kt"

# ---- 1. 诊断报告：签名 + 六行 + 徽标 ----

SIG_OLD = ("internal fun formatRootDiagnosticsReport(snapshot: RootDiagnosticsSnapshot): String = buildString {")
SIG_NEW = ("internal fun formatRootDiagnosticsReport(snapshot: RootDiagnosticsSnapshot, "
           "context: Context? = null): String = buildString {")

APKPATH_ANCHOR = '    appendLine("apkPath=${snapshot.apkPath}")\n'
IDENTITY_LINES = '''    appendLine("apkPath=${snapshot.apkPath}")
    if (context != null) {
        // 32763：身份自检（A 轨签名 / 包名 / 版本号）；B 轨配置认主看内核 bw-trace.log
        val identity = dev.maplesu.manager.identity.BluefishIdentity.snapshot(context)
        dev.maplesu.manager.identity.IdentityLines.export(identity).forEach { appendLine(it) }
        appendLine("identity.badge=" + dev.maplesu.manager.identity.IdentityLines.badge(identity))
    }
'''

CALL_OLD = "    val report = formatRootDiagnosticsReport(snapshot)\n"
CALL_NEW = "    val report = formatRootDiagnosticsReport(snapshot, context)\n"

# ---- 2. 首页版本行追加徽标 ----

HOME_OLD = ("ultraVersionLabel ?: stringResource(R.string.maplesu_backend_version, "
            "state.kernelUAPIVersion ?: 1)")
HOME_NEW = ("((" + HOME_OLD + ") + \" · \" + "
            "dev.maplesu.manager.identity.IdentityLines.badge("
            "dev.maplesu.manager.identity.BluefishIdentity.snapshot("
            "androidx.compose.ui.platform.LocalContext.current)))")


def _read(rel: str) -> str:
    p = ROOT / rel
    if not p.is_file():
        raise SystemExit("FATAL: %s 不存在（前置补丁未跑）" % rel)
    return p.read_text(encoding="utf-8")


def _write(rel: str, text: str) -> None:
    (ROOT / rel).write_text(text, encoding="utf-8")


def patch_diag_kt() -> None:
    t = _read(DIAG_KT)
    if "identity.certSha256" in t or "IdentityLines.export" in t:
        print("skip: 诊断报告已含 identity 六行")
        return
    if SIG_OLD not in t:
        raise SystemExit("FATAL: formatRootDiagnosticsReport 签名锚点漂移")
    if APKPATH_ANCHOR not in t:
        raise SystemExit("FATAL: apkPath 行锚点漂移")
    t = t.replace(SIG_OLD, SIG_NEW, 1)
    t = t.replace(APKPATH_ANCHOR, IDENTITY_LINES, 1)
    if "import android.content.Context" not in t:
        t = t.replace("package com.maplesu.core.ui.screen.home\n",
                      "package com.maplesu.core.ui.screen.home\n\nimport android.content.Context\n", 1)
    _write(DIAG_KT, t)
    print("patched: RootDiagnostics.kt identity 六行 + 徽标")


def patch_diag_ui() -> None:
    t = _read(DIAG_UI)
    if CALL_NEW in t:
        print("skip: deliver 调用点已传 context")
        return
    if CALL_OLD not in t:
        raise SystemExit("FATAL: deliver 调用点锚点漂移")
    t = t.replace(CALL_OLD, CALL_NEW, 1)
    _write(DIAG_UI, t)
    print("patched: RootDiagnosticsUi.kt deliver 传 context")


def patch_home() -> None:
    t = _read(HOME)
    if "IdentityLines.badge" in t:
        print("skip: 首页已带身份徽标")
        return
    if HOME_OLD not in t:
        # 32748/32749 可能重排了这一行：退一步找 home_working_version 所在的 stringResource 块
        m = re.search(r'text = stringResource\(\s*\n?\s*R\.string\.home_working_version,', t)
        if not m:
            raise SystemExit("FATAL: 首页版本行锚点找不到（home_working_version 不在）")
        raise SystemExit("FATAL: 首页版本行表达式漂移，需按新结构改锚点")
    t = t.replace(HOME_OLD, HOME_NEW, 1)
    _write(HOME, t)
    print("patched: 首页版本行拼接身份徽标")


def bump_version() -> None:
    p = ROOT / GRADLE
    t = p.read_text(encoding="utf-8")
    if "versionCode = 32763" in t:
        print("skip: 版本已是 32763/3.22.24-bw")
        return
    if "versionCode = 32762" not in t:
        raise SystemExit("FATAL: versionCode 既不是 32762 也不是 32763")
    t = re.sub(r"versionCode\s*=\s*\d+", "versionCode = 32763", t, count=1)
    t = re.sub(r'versionName\s*=\s*"[^"]+"', 'versionName = "3.22.24-bw"', t, count=1)
    p.write_text(t, encoding="utf-8")
    print("bump 32762 -> 32763/3.22.24-bw")


if __name__ == "__main__":
    patch_diag_kt()
    patch_diag_ui()
    patch_home()
    bump_version()
    print("OK: 32763 身份 UI 接线就位（诊断六行 + 首页徽标）")
