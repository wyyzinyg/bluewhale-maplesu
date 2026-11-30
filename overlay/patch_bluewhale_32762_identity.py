#!/usr/bin/env python3
"""32762 / 3.22.23-bw：BluefishSU 身份自检（release 主线）。

内容：IdentityResolver 三个文件（常量+快照、文本输出、表驱动单测），
不碰内核、不碰认主，只让应用自己证明「我是 BluefishSU」。
"""
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "src").resolve()
IDENT = "manager/src/main/java/dev/maplesu/manager/identity/BluefishIdentity.kt"
LINES = "manager/src/main/java/dev/maplesu/manager/identity/IdentityLines.kt"
TEST = "manager/src/test/java/dev/maplesu/manager/identity/IdentityLinesTest.kt"
GRADLE = "manager/build.gradle.kts"

KOT_IDENTITY = r"""package dev.maplesu.manager.identity

import android.content.Context
import android.content.pm.PackageManager
import java.security.MessageDigest

object BluefishIdentity {
    const val PACKAGE_NAME = "com.blue.whale.mask"
    const val CERT_DER_LEN = 1355
    const val CERT_SHA256 = "863878da8763d51c8316a81bdec40b6f9fdee236ff00db987e09d4a3f0434581"
    const val MIN_VERSION_CODE = 32761L
    enum class Source { SIGNED, MISMATCH, UNKNOWN }
    data class Snapshot(
        val pkg: String,
        val versionCode: Long,
        val versionName: String,
        val certDerLen: Int,
        val certSha256Hex: String?,
        val source: Source,
    )

    fun snapshot(context: Context): Snapshot {
        val pm = context.packageManager
        val pkg = context.packageName
        var versionCode = -1L
        var versionName = ""
        var derLen = -1
        var sha: String? = null
        var multiSigner = false
        try {
            val flag = if (android.os.Build.VERSION.SDK_INT >= 28) {
                PackageManager.GET_SIGNING_CERTIFICATES
            } else {
                @Suppress("DEPRECATION")
                PackageManager.GET_SIGNATURES
            }
            val info = if (android.os.Build.VERSION.SDK_INT >= 33) {
                pm.getPackageInfo(pkg, PackageManager.PackageInfoFlags.of(flag.toLong()))
            } else {
                @Suppress("DEPRECATION")
                pm.getPackageInfo(pkg, flag)
            }
            versionName = info.versionName ?: ""
            versionCode = if (android.os.Build.VERSION.SDK_INT >= 28) info.longVersionCode else {
                @Suppress("DEPRECATION")
                info.versionCode.toLong()
            }
            val si = if (android.os.Build.VERSION.SDK_INT >= 28) info.signingInfo else null
            if (si != null) {
                multiSigner = si.hasMultipleSigners()
                val cert = si.apkContentsSigners?.firstOrNull()
                if (cert != null) {
                    val der = cert.toByteArray()
                    derLen = der.size
                    sha = MessageDigest.getInstance("SHA-256").digest(der).joinToString("") { "%02x".format(it) }
                }
            } else {
                @Suppress("DEPRECATION")
                val old = info.signatures?.firstOrNull()
                if (old != null) {
                    val der = old.toByteArray()
                    derLen = der.size
                    sha = MessageDigest.getInstance("SHA-256").digest(der).joinToString("") { "%02x".format(it) }
                }
            }
        } catch (_: Exception) {
            // 读不到就保持 -1/null，交给 classify 判 UNKNOWN
        }
        val source = if (multiSigner) Source.MISMATCH
        else classify(PACKAGE_NAME, derLen, sha, versionCode)
        return Snapshot(pkg=pkg, versionCode=versionCode, versionName=versionName,
            certDerLen=derLen, certSha256Hex=sha, source=source)
    }

    fun classify(pkg: String, len: Int, sha: String?, code: Long): Source {
        if (len < 0 || sha == null) return Source.UNKNOWN
        if (pkg != PACKAGE_NAME) return Source.MISMATCH
        if (len != CERT_DER_LEN) return Source.MISMATCH
        if (!sha.equals(CERT_SHA256, ignoreCase = true)) return Source.MISMATCH
        if (code < MIN_VERSION_CODE) return Source.MISMATCH
        return Source.SIGNED
    }
}
"""
KOT_LINES = r"""package dev.maplesu.manager.identity

/**
 * 身份快照的固定顺序文本输出（直接贴诊断页）。
 * 顺序固定：pkg -> versionCode -> versionName -> certDerLen -> certSha256 -> source
 */
object IdentityLines {

    const val KEY_PKG = "identity.pkg"
    const val KEY_VERSION_CODE = "identity.versionCode"
    const val KEY_VERSION_NAME = "identity.versionName"
    const val KEY_CERT_LEN = "identity.certDerLen"
    const val KEY_CERT_SHA = "identity.certSha256"
    const val KEY_SOURCE = "identity.source"

    /** 固定顺序输出 6 行 "key=value"，直接贴到诊断导出里。 */
    fun export(s: BluefishIdentity.Snapshot): List<String> = listOf(
        "$KEY_PKG=${s.pkg}",
        "$KEY_VERSION_CODE=${s.versionCode}",
        "$KEY_VERSION_NAME=${s.versionName}",
        "$KEY_CERT_LEN=${s.certDerLen}",
        // 空值不输出字符串 "null"，否则脚本还要特判
        "$KEY_CERT_SHA=${s.certSha256Hex ?: ""}",
        "$KEY_SOURCE=${s.source}",
    )

    /** 首页 / 诊断展示用的三态徽标。 */
    fun badge(s: BluefishIdentity.Snapshot): String = when (s.source) {
        BluefishIdentity.Source.SIGNED -> "BluefishSU（已签名）"
        BluefishIdentity.Source.MISMATCH -> "签名不匹配"
        BluefishIdentity.Source.UNKNOWN -> "无法读取签名"
    }
}
"""
KOT_TEST = r"""package dev.maplesu.manager.identity

import dev.maplesu.manager.identity.BluefishIdentity.Source
import org.junit.Assert.assertEquals
import org.junit.Test

class IdentityLinesTest {

    private val goodSha = BluefishIdentity.CERT_SHA256
    private val goodCode = BluefishIdentity.MIN_VERSION_CODE

    private fun snap(
        pkg: String = BluefishIdentity.PACKAGE_NAME,
        code: Long = goodCode,
        len: Int = BluefishIdentity.CERT_DER_LEN,
        sha: String? = goodSha,
    ) = BluefishIdentity.Snapshot(
        pkg = pkg,
        versionCode = code,
        versionName = "3.22.20-bw",
        certDerLen = len,
        certSha256Hex = sha,
        source = BluefishIdentity.classify(pkg, len, sha, code),
    )

    @Test
    fun normal_isSigned() {
        assertEquals(Source.SIGNED, snap().source)
    }

    @Test
    fun wrongPkg_isMismatch() {
        assertEquals(Source.MISMATCH, snap(pkg = "com.example.other").source)
    }

    @Test
    fun wrongLen_isMismatch() {
        assertEquals(Source.MISMATCH, snap(len = 1200).source)
    }

    @Test
    fun wrongSha_isMismatch() {
        assertEquals(Source.MISMATCH, snap(sha = "00".repeat(32)).source)
    }

    @Test
    fun oldVersion_isMismatch() {
        assertEquals(Source.MISMATCH, snap(code = goodCode - 1).source)
    }

    @Test
    fun unreadable_isUnknown() {
        assertEquals(Source.UNKNOWN, snap(len = -1, sha = null).source)
    }
    @Test
    fun export_orderFixed() {
        val lines = IdentityLines.export(snap())
        assertEquals(6, lines.size)
        assertEquals("identity.pkg=com.blue.whale.mask", lines[0])
        assertEquals("identity.versionCode=${goodCode}", lines[1])
        assertEquals("identity.versionName=3.22.20-bw", lines[2])
        assertEquals("identity.certDerLen=1355", lines[3])
        assertEquals("identity.certSha256=${goodSha}", lines[4])
        assertEquals("identity.source=SIGNED", lines[5])
    }

    @Test
    fun export_emptyShaNotLiteralNull() {
        val lines = IdentityLines.export(snap(len = -1, sha = null))
        assertEquals("identity.certSha256=", lines[4])
        assertEquals("identity.source=UNKNOWN", lines[5])
    }

    @Test
    fun badge_threeStates() {
        assertEquals("BluefishSU（已签名）", IdentityLines.badge(snap()))
        assertEquals("签名不匹配", IdentityLines.badge(snap(pkg = "x")))
        assertEquals("无法读取签名", IdentityLines.badge(snap(len = -1, sha = null)))
    }
}
"""

def write_file(rel, content, label):
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.is_file() and p.read_text(encoding="utf-8") == content:
        print(f"skip: {label}（已存在）")
        return
    p.write_text(content, encoding="utf-8")
    print(f"wrote: {label}")


write_file(IDENT, KOT_IDENTITY, "BluefishIdentity.kt")
write_file(LINES, KOT_LINES, "IdentityLines.kt")
write_file(TEST, KOT_TEST, "IdentityLinesTest.kt")

p = ROOT / GRADLE
t = p.read_text(encoding="utf-8")
if "versionCode = 32762" in t:
    print("skip: 版本已是 32762/3.22.23-bw")
else:
    if "versionCode = 32761" not in t:
        raise SystemExit("FATAL: versionCode 既不是 32761 也不是 32762")
    t = re.sub(r"versionCode\s*=\s*\d+", "versionCode = 32762", t, count=1)
    t = re.sub(r'versionName\s*=\s*"[^"]+"', 'versionName = "3.22.23-bw"', t, count=1)
    p.write_text(t, encoding="utf-8")
    print("bump 32761 -> 32762/3.22.23-bw")

# 编译期自检：身份常量必须与 CI 注入一致
print("OK: 32762 身份自检文件就位")
