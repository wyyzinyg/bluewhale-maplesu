#!/usr/bin/env python3
"""BluefishSU 32739: brand close-out + root diagnostics + package defaults.

Run after patch_bluewhale_322.py (the full 32739 chain). This patch is intentionally
additive: it does not touch release/, does not sign, and does not rewrite the 32738
tree in place. Everything is expressed as anchored edits + files under overlay/32739.
"""
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "src").resolve()
HERE = Path(__file__).resolve().parent
ASSETS = HERE / "32739"
failures: list[str] = []
changed: list[str] = []

VERSION_CODE = "32739"
VERSION_NAME = "3.22.0-bw"
PREV_CODE = "32738"
PREV_NAME = "3.21.0-bw"
NEW_PKG = "com.blue.whale.mask"
OLD_PKG = "dev.maplesu.manager"


def read(rel: str) -> str | None:
    path = ROOT / rel
    if not path.is_file():
        failures.append(f"missing file: {rel}")
        return None
    return path.read_text(encoding="utf-8")


def write(rel: str, text: str) -> None:
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if rel not in changed:
        changed.append(rel)


def replace_once(rel: str, old: str, new: str, note: str, count: int = 1) -> None:
    text = read(rel)
    if text is None:
        return
    hits = text.count(old)
    if hits != count:
        failures.append(f"{rel}: {note}: expected {count}, got {hits} -> {old[:70]!r}")
        return
    write(rel, text.replace(old, new))
    print(f"patched {rel}: {note}")


def replace_all(rel: str, old: str, new: str, note: str) -> None:
    text = read(rel)
    if text is None:
        return
    hits = text.count(old)
    if hits == 0:
        failures.append(f"{rel}: {note}: no hit -> {old[:70]!r}")
        return
    write(rel, text.replace(old, new))
    print(f"patched {rel}: {note} ({hits})")


def set_string(rel: str, key: str, value: str) -> None:
    text = read(rel)
    if text is None:
        return
    pattern = re.compile(
        r'(<string\b[^>]*\bname="' + re.escape(key) + r'"[^>]*>)(.*?)(</string>)',
        re.S,
    )
    match = pattern.search(text)
    if match is None:
        failures.append(f"{rel}: missing string {key}")
        return
    if match.group(2) == value:
        return
    write(rel, text[:match.start(2)] + value + text[match.end(2):])
    print(f"set {rel}: {key}")


# ── 0. Idempotence ───────────────────────────────────────────────────────
gradle_rel = "manager/build.gradle.kts"
gradle = read(gradle_rel)
if gradle is None:
    print("fatal: no manager/build.gradle.kts", file=sys.stderr)
    sys.exit(1)
already = f"versionCode = {VERSION_CODE}" in gradle

if not already:
    replace_once(gradle_rel, f"versionCode = {PREV_CODE}", f"versionCode = {VERSION_CODE}",
                 "versionCode -> 32739")
    replace_once(gradle_rel, f'versionName = "{PREV_NAME}"', f'versionName = "{VERSION_NAME}"',
                 "versionName -> 3.22.0-bw")

# ── 1. BrandBanner enum + tokens ─────────────────────────────────────────
if not already:
    replace_once(
        "manager/src/main/java/com/maplesu/core/ui/component/maple/BrandBanner.kt",
        " *  - [MAPLE]：微缩文字，字形里印满署名，字尾一片枫叶。\n"
        " */\n"
        "enum class BrandBannerKind { ULTRA, NORMAL, MAPLE }",
        " *  - [BLUEFISH]：深海军蓝/青蓝渐变字标，字尾一条蓝鱼剪影。\n"
        " */\n"
        "enum class BrandBannerKind { ULTRA, NORMAL, BLUEFISH }",
        "BrandBannerKind.MAPLE -> BLUEFISH",
    )
    replace_once(
        "manager/src/main/java/com/maplesu/core/ui/component/maple/BrandBanner.kt",
        "    // ── 微缩文字（MapleSU）───────────────────────────────────\n"
        "    val MICRO_ROW = 3.7.dp\n"
        "    val MICRO_TEXT = 3.35.dp\n"
        "\n"
        "    /** 相邻行错开，署名不会排成竖列。 */\n"
        "    val MICRO_ROW_SHIFT = 37.3.dp\n"
        "\n"
        "    /** 字样右缘到枫叶之间、枫叶自身都按 Banner 高度取比例。 */\n"
        "    const val LEAF_SIZE_RATIO = 0.4f\n"
        "    const val LEAF_GAP_RATIO = 0.05f\n"
        "    const val LEAF_SWAY_SECONDS = 5.2f\n"
        "    const val LEAF_TILT_DEGREES = 19.5f\n"
        "    const val LEAF_SWAY_DEGREES = 4f\n"
        "    val LEAF_BOB = 1.2.dp\n",
        "    // ── 微缩文字（BluefishSU）───────────────────────────────\n"
        "    val MICRO_ROW = 3.7.dp\n"
        "    val MICRO_TEXT = 3.35.dp\n"
        "\n"
        "    /** 相邻行错开，微缩文字不会排成竖列。 */\n"
        "    val MICRO_ROW_SHIFT = 37.3.dp\n"
        "\n"
        "    /** 字样右缘到蓝鱼之间、蓝鱼自身都按 Banner 高度取比例。 */\n"
        "    const val FISH_SIZE_RATIO = 0.58f\n"
        "    const val FISH_GAP_RATIO = 0.03f\n"
        "    const val FISH_SWAY_SECONDS = 5.2f\n"
        "    const val FISH_TILT_DEGREES = 6.5f\n"
        "    const val FISH_SWAY_DEGREES = 3f\n"
        "    val FISH_BOB = 1.2.dp\n",
        "brand banner fish tokens",
    )

# ── 2. BrandBannerArt: Bluefish palette + Canvas fish; no maple leaf ────
art_rel = "manager/src/main/java/com/maplesu/core/ui/component/maple/BrandBannerArt.kt"
if not already:
    art = read(art_rel)
    if art is None:
        pass
    else:
        art = art.replace("import com.maplesu.core.ui.component.mapleLeafPath\n", "")
        art = art.replace(
            "import android.graphics.Paint\nimport android.graphics.PorterDuff",
            "import android.graphics.Paint\nimport android.graphics.Path\n"
            "import android.graphics.PorterDuff",
        )
        art = art.replace(
            "import android.graphics.Rect\nimport android.graphics.Shader",
            "import android.graphics.Rect\nimport android.graphics.RectF\nimport android.graphics.Shader",
        )
        art = art.replace(
            "    BrandBannerKind.MAPLE -> MapleBannerArt(width, height, pxPerDp, mapleBannerPalette(dark), soft)",
            "    BrandBannerKind.BLUEFISH -> BluefishBannerArt(width, height, pxPerDp, bluefishBannerPalette(dark), soft)",
        )
        palette_start = art.find("/** 枫叶色与 Snowfall 同源")
        glyph_start = art.find("// ── 字形")
        if palette_start < 0 or glyph_start < 0:
            failures.append("BrandBannerArt: palette anchors missing")
        else:
            palette = '''/** 深海军蓝/青蓝渐变只用于这张 Banner，不进入用户主题。 */
@Immutable
private data class BluefishBannerPalette(
    val stops: List<Color>,
    val sheen: Color,
    val bodyAlpha: Float,
    val bloomAlpha: Float,
)

private val BluefishDark = BluefishBannerPalette(
    stops = listOf(Color(0xFF071426), Color(0xFF0B3152), Color(0xFF08748F), Color(0xFF00B8D4)),
    sheen = Color(0xFFB8F6FF),
    bodyAlpha = 0.92f,
    bloomAlpha = 0.30f,
)

private val BluefishLight = BluefishBannerPalette(
    stops = listOf(Color(0xFF08243F), Color(0xFF0B4A6B), Color(0xFF067F9A), Color(0xFF009EBA)),
    sheen = Color(0xFFE6FFFF),
    bodyAlpha = 0.90f,
    bloomAlpha = 0.14f,
)

private fun bluefishBannerPalette(dark: Boolean) = if (dark) BluefishDark else BluefishLight

'''
            art = art[:palette_start] + palette + art[glyph_start:]
        art = art.replace(
            'private const val CREDIT_RIBBON = "MapleAutumn · 小酒 · 晚风 · FinaSU · KernelSU · 7kimisu · KernelPatch · "\n',
            "",
        )
        tail_start = art.find("// ── 微缩文字（MapleSU）")
        if tail_start < 0:
            failures.append("BrandBannerArt: maple tail anchor missing")
        else:
            tail = '''// ── 微缩文字 + 蓝鱼剪影（BluefishSU）────────────────────────────

/**
 * 字标实心、一眼能读；字形里印满 BluefishSU 与上游技术署名，凑近能读到。
 * 蓝鱼是 Canvas Path 画的，不引入新图片依赖。
 */
private class BluefishBannerArt(
    private val width: Int,
    private val height: Int,
    private val pxPerDp: Float,
    palette: BluefishBannerPalette,
    soft: Boolean,
) : BrandBannerArt {
    private val word: Bitmap
    private val fish: Bitmap
    private val glow: Bitmap?
    private val glowAlpha = palette.bloomAlpha
    private val fishHalf: Float
    private val fishX: Float
    private val fishY: Float

    private val glowPaint = Paint(Paint.FILTER_BITMAP_FLAG)
    private val fishPaint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private val sheenHalf = BrandBannerTokens.SHEEN_HALF_WIDTH.value * pxPerDp
    private val sheenPaint = Paint().apply {
        val sheen = palette.sheen.toArgb()
        shader = LinearGradient(
            -sheenHalf, 0f, sheenHalf, 0f,
            intArrayOf(withAlpha(sheen, 0f), withAlpha(sheen, 0.95f), withAlpha(sheen, 0f)),
            null,
            Shader.TileMode.CLAMP,
        )
        xfermode = PorterDuffXfermode(PorterDuff.Mode.SRC_ATOP)
    }

    init {
        val w = width.toFloat()
        val h = height.toFloat()
        val fishSize = h * BrandBannerTokens.FISH_SIZE_RATIO
        val fishGap = h * BrandBannerTokens.FISH_GAP_RATIO
        val fishInk = fishSize * 0.78f
        val placed = placeWord(
            "BluefishSU", HEAVY,
            w * 0.94f - fishInk - fishGap, h * 0.78f,
            w - fishInk - fishGap, h,
        )
        val gradient = LinearGradient(
            0f, 0f, w, 0f,
            IntArray(palette.stops.size) { palette.stops[it].toArgb() },
            null,
            Shader.TileMode.CLAMP,
        )

        word = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(word)
        placed.draw(canvas, Paint(placed.paint).apply {
            shader = gradient
            alpha = (palette.bodyAlpha * 255f).roundToInt()
        })
        val sheet = microprintSheet(gradient)
        placed.draw(canvas, Paint(placed.paint).apply {
            shader = BitmapShader(sheet, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP)
        })
        sheet.recycle()

        fish = bakeFish(fishSize, palette)
        fishHalf = fish.width / 2f
        fishX = placed.right + fishGap + fishInk * 0.55f
        fishY = h * 0.46f
        glow = if (soft) bakeGlow(placed, width, height, pxPerDp, gradient, 0xFFFFFFFF.toInt()) else null
    }

    private fun microprintSheet(gradient: Shader): Bitmap {
        val sheet = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(sheet)
        val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            shader = gradient
            typeface = Typeface.create(Typeface.MONOSPACE, 600, false)
            textSize = BrandBannerTokens.MICRO_TEXT.value * pxPerDp
            isSubpixelText = true
        }
        val ribbon = CREDIT_RIBBON
        val ribbonWidth = paint.measureText(ribbon)
        val rowHeight = BrandBannerTokens.MICRO_ROW.value * pxPerDp
        val rowShift = BrandBannerTokens.MICRO_ROW_SHIFT.value * pxPerDp
        var row = 0
        var baseline = -paint.ascent()
        while (baseline - paint.textSize < height) {
            var x = -((row * rowShift) % ribbonWidth)
            while (x < width) {
                canvas.drawText(ribbon, x, baseline, paint)
                x += ribbonWidth
            }
            row += 1
            baseline += rowHeight
        }
        return sheet
    }

    private fun bakeFish(size: Float, palette: BluefishBannerPalette): Bitmap {
        val side = ceil(size * 1.25f).toInt().coerceAtLeast(1)
        val sprite = Bitmap.createBitmap(side, side, Bitmap.Config.ARGB_8888)
        val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            shader = LinearGradient(
                8f, 20f, 96f, 84f,
                palette.stops[1].toArgb(), palette.stops[3].toArgb(),
                Shader.TileMode.CLAMP,
            )
        }
        Canvas(sprite).apply {
            translate(side / 2f, side / 2f)
            scale(size / FISH_UNITS, size / FISH_UNITS)
            translate(-FISH_UNITS / 2f, -FISH_UNITS / 2f)

            val body = Path().apply {
                fillType = Path.FillType.EVEN_ODD
                moveTo(5f, 50f)
                cubicTo(19f, 28f, 48f, 23f, 67f, 38f)
                cubicTo(73f, 43f, 78f, 44f, 84f, 44f)
                lineTo(98f, 25f)
                lineTo(92f, 50f)
                lineTo(98f, 75f)
                lineTo(84f, 56f)
                cubicTo(78f, 56f, 73f, 57f, 67f, 62f)
                cubicTo(48f, 77f, 19f, 72f, 5f, 50f)
                close()
                addOval(RectF(20f, 41f, 27f, 48f))
            }
            drawPath(body, paint)

            val fin = Path().apply {
                moveTo(41f, 64f)
                quadTo(50f, 86f, 63f, 67f)
                close()
            }
            paint.shader = LinearGradient(
                38f, 64f, 64f, 82f,
                palette.stops[2].toArgb(), palette.stops[0].toArgb(),
                Shader.TileMode.CLAMP,
            )
            drawPath(fin, paint)

            paint.shader = null
            paint.style = Paint.Style.STROKE
            paint.strokeWidth = 2.1f
            paint.strokeCap = Paint.Cap.ROUND
            paint.color = withAlpha(palette.sheen.toArgb(), 0.7f)
            val gill = Path().apply {
                moveTo(29f, 38f)
                cubicTo(35f, 45f, 35f, 55f, 29f, 62f)
            }
            drawPath(gill, paint)
        }
        return sprite
    }

    override fun draw(canvas: Canvas, time: Float, reveal: Float) {
        if (reveal <= 0f) return
        val w = width.toFloat()
        val h = height.toFloat()
        val settled = reveal >= 1f
        val crest = UltraBrandTokens.SWEEP_CREST.value * pxPerDp
        val front = if (settled) {
            w
        } else {
            UltraIntroTimeline.front(reveal, -crest, w + crest + UltraBrandTokens.SWEEP_SETTLE.value * pxPerDp)
        }

        val clip = canvas.save()
        if (!settled) canvas.clipRect(0f, 0f, max(front, 0f), h)

        if (glow != null) {
            glowPaint.alpha = (glowAlpha * 255f).roundToInt()
            canvas.drawBitmap(glow, 0f, 0f, glowPaint)
        }

        val layer = canvas.saveLayer(0f, 0f, w, h, null)
        canvas.drawBitmap(word, 0f, 0f, null)
        val sheenX = if (settled) {
            val travel = w + BrandBannerTokens.SHEEN_REST.value * pxPerDp
            (time * BrandBannerTokens.SHEEN_SPEED.value * pxPerDp) % travel - sheenHalf
        } else {
            front - crest
        }
        canvas.translate(sheenX, 0f)
        canvas.drawRect(-sheenHalf, 0f, sheenHalf, h, sheenPaint)
        canvas.restoreToCount(layer)

        val sway = sin(2f * PI.toFloat() * time / BrandBannerTokens.FISH_SWAY_SECONDS)
        canvas.save()
        canvas.translate(fishX, fishY + BrandBannerTokens.FISH_BOB.value * pxPerDp * sway)
        canvas.rotate(BrandBannerTokens.FISH_TILT_DEGREES + BrandBannerTokens.FISH_SWAY_DEGREES * sway)
        canvas.drawBitmap(fish, -fishHalf, -fishHalf, fishPaint)
        canvas.restoreToCount(clip)
    }

    private companion object {
        /** [bakeFish] 的设计网格边长。 */
        const val FISH_UNITS = 100f
    }
}

/** 微缩文字内容：只保留 BluefishSU 与上游技术署名，不出现 MapleSU / MapleAutumn。 */
private const val CREDIT_RIBBON = "BluefishSU · KernelSU · 7kimisu · KernelPatch · GPL-3.0 · "
'''
            art = art[:tail_start] + tail
        write(art_rel, art)
        print(f"patched {art_rel}: Bluefish Canvas banner")

# ── 3. Call sites use BLUEFISH ──────────────────────────────────────────
if not already:
    replace_all(
        "manager/src/main/java/com/maplesu/core/ui/screen/about/AboutScreen.kt",
        "kind = BrandBannerKind.MAPLE,", "kind = BrandBannerKind.BLUEFISH,",
        "about advisor banner -> BLUEFISH",
    )
    replace_once(
        "manager/src/main/java/com/maplesu/core/ui/component/T3Dialogs.kt",
        "kind = BrandBannerKind.MAPLE,", "kind = BrandBannerKind.BLUEFISH,",
        "T3 banner -> BLUEFISH",
    )
    replace_once(
        "manager/src/main/java/com/maplesu/core/ui/component/T3Dialogs.kt",
        "// Share About MapleSU's artwork, theme treatment and compact-window sizing.",
        "// Share About BluefishSU's artwork, theme treatment and compact-window sizing.",
        "T3 comment brand",
    )

# ── 4. Visible brand text. Keys stay unchanged; only values change. ──────
if not already:
    res = ROOT / "manager/src/main/res"
    for xml in sorted(res.glob("values*/*.xml")):
        text = xml.read_text(encoding="utf-8")
        new = (text.replace("蓝色大肥鱼", "BluefishSU")
                   .replace("蓝鱼", "BluefishSU")
                   .replace("藍魚", "BluefishSU")
                   .replace("BlueWhale", "BluefishSU"))
        if new != text:
            xml.write_text(new, encoding="utf-8")
            print(f"brand sweep: {xml.relative_to(ROOT)}")

    set_string("manager/src/main/res/values/maplesu_strings.xml", "app_name", "BluefishSU")
    set_string("manager/src/main/res/values/maplesu_about.xml", "about_maple_title", "About BluefishSU")
    set_string("manager/src/main/res/values/maplesu_about.xml", "about_view_advisors",
               "View BluefishSU user advisors")
    set_string("manager/src/main/res/values/maplesu_about.xml", "about_maple_overview",
               "Overview: BluefishSU is an Android root manager built on MapleSU; upstream credits and the GPL-3.0 license are kept.")
    set_string("manager/src/main/res/values/maplesu_about.xml", "about_maple_developers",
               "Maintained by the BluefishSU team · Upstream: MapleSU (MapleAutumn)")
    set_string("manager/src/main/res/values-zh-rCN/maplesu_about.xml", "about_maple_title", "关于 BluefishSU")
    set_string("manager/src/main/res/values-zh-rCN/maplesu_about.xml", "about_view_advisors",
               "查看 BluefishSU 用户顾问名单")
    set_string("manager/src/main/res/values-zh-rCN/maplesu_about.xml", "about_maple_overview",
               "简介：BluefishSU 是基于 MapleSU 二次开发的 Android Root 管理器，保留上游署名与 GPL-3.0 许可。")
    set_string("manager/src/main/res/values-zh-rCN/maplesu_about.xml", "about_maple_developers",
               "维护：BluefishSU 团队 · 上游：MapleSU（MapleAutumn）")
    set_string("manager/src/main/res/values/maplesu_advisors.xml", "advisors_title",
               "BluefishSU User Advisor Program")
    set_string("manager/src/main/res/values-zh-rCN/maplesu_advisors.xml", "advisors_title",
               "BluefishSU 用户顾问计划")

# ── 5. Diagnostics engine/UI/resources ─────────────────────────────────
diag_kt = "manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnostics.kt"
diag_ui = "manager/src/main/java/com/maplesu/core/ui/screen/home/RootDiagnosticsUi.kt"
for name, rel in (("RootDiagnostics.kt", diag_kt), ("RootDiagnosticsUi.kt", diag_ui)):
    source = ASSETS / name
    if not source.is_file():
        failures.append(f"missing overlay asset: {source}")
        continue
    target = ROOT / rel
    if not target.is_file():
        write(rel, source.read_text(encoding="utf-8"))
        print(f"added {rel}")
for name, rel in (
    ("root_diagnostics.xml", "manager/src/main/res/values/root_diagnostics.xml"),
    ("root_diagnostics-zh-rCN.xml", "manager/src/main/res/values-zh-rCN/root_diagnostics.xml"),
):
    source = ASSETS / name
    if not source.is_file():
        failures.append(f"missing overlay asset: {source}")
        continue
    target = ROOT / rel
    if not target.is_file():
        write(rel, source.read_text(encoding="utf-8"))
        print(f"added {rel}")

# Insert compact home rows.
if not already:
    replace_once(
        "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeMiuix.kt",
        "                        ) }\n"
        "                        // 「发现 Ultra 环境更新」：紧贴状态卡下方，写法与交互同 KSU 的管理器更新卡。",
        "                        ) }\n"
        "                        // 3.22.0：状态卡下方的紧凑 Root 诊断入口，双皮肤一致；无 root 也可用。\n"
        "                        Column(modifier = sideInset) {\n"
        "                            RootDiagnosticsSection(\n"
        "                                state = state,\n"
        "                                onRetry = actions.onEnvironmentRetry,\n"
        "                                flat = flatHome,\n"
        "                            )\n"
        "                        }\n"
        "                        // 「发现 Ultra 环境更新」：紧贴状态卡下方，写法与交互同 KSU 的管理器更新卡。",
        "insert Miuix Root diagnostics entry",
    )
    replace_once(
        "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeMaterial.kt",
        "            ThemeHomeStatus(state, actions) { MaterialStatusCard(\n"
        "                state = state,\n"
        "                actions = actions,\n"
        "                ultraVersionLabel = ultraEnvironment?.let { ultraEnvironmentLabel(it.version) },\n"
        "            ) }\n"
        "            // 「发现 Ultra 环境更新」：紧贴状态卡下方，写法与交互同 KSU 的管理器更新卡。",
        "            ThemeHomeStatus(state, actions) { MaterialStatusCard(\n"
        "                state = state,\n"
        "                actions = actions,\n"
        "                ultraVersionLabel = ultraEnvironment?.let { ultraEnvironmentLabel(it.version) },\n"
        "            ) }\n"
        "            // 3.22.0：状态卡下方的紧凑 Root 诊断入口，双皮肤一致；无 root 也可用。\n"
        "            RootDiagnosticsSection(\n"
        "                state = state,\n"
        "                onRetry = actions.onEnvironmentRetry,\n"
        "            )\n"
        "            // 「发现 Ultra 环境更新」：紧贴状态卡下方，写法与交互同 KSU 的管理器更新卡。",
        "insert Material Root diagnostics entry",
    )

# Red card copy: append one actionable line to the environment-failure strings.
if not already:
    red = " 外部工具提权完成后，先强制停止并重开本应用，或点「重新检测」。"
    red_en = " After an external tool finishes elevation, force-stop and reopen this app, or tap Re-check."
    for rel, hint in (
        ("manager/src/main/res/values-zh-rCN/home_environment_check.xml", red),
        ("manager/src/main/res/values-zh-rCN/maplesu_litehidden.xml", red),
        ("manager/src/main/res/values/home_environment_check.xml", red_en),
        ("manager/src/main/res/values/maplesu_litehidden.xml", red_en),
    ):
        text = read(rel)
        if text is None:
            continue
        new = text
        for key in ("home_environment_check_timeout_summary",
                    "home_environment_check_failed_summary",
                    "home_environment_check_unconfirmed_summary",
                    "home_lite_root_failure"):
            pattern = re.compile(
                r'(<string\b[^>]*\bname="' + key + r'"[^>]*>)(.*?)(</string>)', re.S)
            def add_hint(match: re.Match[str]) -> str:
                body = match.group(2)
                if "重新检测" in body or "Re-check." in body:
                    return match.group(0)
                return match.group(1) + body + hint + match.group(3)
            new = pattern.sub(add_hint, new)
        if new != text:
            write(rel, new)
            print(f"red-card hint: {rel}")

# ── 6. Record real Root probes in the 50-event ring buffer ──────────────
if not already:
    replace_once(
        "manager/src/main/java/com/maplesu/core/ui/viewmodel/HomeViewModel.kt",
        "import com.maplesu.core.ui.screen.home.HomeUiState\n",
        "import com.maplesu.core.ui.screen.home.HomeUiState\n"
        "import com.maplesu.core.ui.screen.home.RootDiagnosticEvents\n",
        "HomeViewModel: import diagnostics events",
    )
    replace_once(
        "manager/src/main/java/com/maplesu/core/ui/viewmodel/HomeViewModel.kt",
        "    ): HomeUiState = coroutineScope {\n"
        "        refreshInformation()\n",
        "    ): HomeUiState = coroutineScope {\n"
        "        RootDiagnosticEvents.record(\n"
        "            \"environment\", \"start\",\n"
        "            \"rootProbeSettled=$rootProbeSettled modeSettled=$modeSettled\",\n"
        "        )\n"
        "        refreshInformation()\n",
        "HomeViewModel: record root probe start",
    )
    replace_once(
        "manager/src/main/java/com/maplesu/core/ui/viewmodel/HomeViewModel.kt",
        "        publishState(state, owner)\n",
        "        RootDiagnosticEvents.record(\n"
        "            \"environment\", \"result\",\n"
        "            \"checking=${state.environmentChecking} failure=${state.environmentFailure} \" +\n"
        "                \"readiness=${state.rootReadiness}\",\n"
        "        )\n"
        "        publishState(state, owner)\n",
        "HomeViewModel: record root probe result",
    )

# ── 7. Old package defaults/paths ──────────────────────────────────────
if not already:
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/jailbreak/IrImages.kt",
        'const val HELPER_PATH = "/data/user/0/dev.maplesu.manager/bs"',
        f'const val HELPER_PATH = "/data/user/0/{NEW_PKG}/bs"',
        "IrImages.HELPER_PATH",
    )
    replace_once(
        "client/src/main/java/dev/maplesu/client/CooperativeSuClient.kt",
        " * <p>Defaults match MapleSU. An integrator normally leaves them alone; they exist\n"
        " * so the values are explicit rather than scattered string literals.\n",
        " * <p>Defaults match BluefishSU. An integrator normally leaves them alone; they exist\n"
        " * so the values are explicit rather than scattered string literals.\n",
        "CooperativeSuClient doc brand",
    )
    replace_once(
        "client/src/main/java/dev/maplesu/client/CooperativeSuClient.kt",
        '    val packageName: String = "dev.maplesu.manager",\n'
        '    val serviceClass: String = "dev.maplesu.manager.runtime.NativeSuBrokerService",\n'
        '    val action: String = "dev.maplesu.manager.action.NATIVE_SU_PEEK",',
        f'    val packageName: String = "{NEW_PKG}",\n'
        '    val serviceClass: String = "dev.maplesu.manager.runtime.NativeSuBrokerService",\n'
        f'    val action: String = "{NEW_PKG}.action.NATIVE_SU_PEEK",',
        "CooperativeSuClient defaults",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/runtime/NativeSuDiscovery.java",
        '        Intent intent = new Intent("dev.maplesu.manager.action.NATIVE_SU_PEEK")\n'
        '            .setComponent(new ComponentName("dev.maplesu.manager", "dev.maplesu.manager.runtime.NativeSuBrokerService"));',
        f'        Intent intent = new Intent("{NEW_PKG}.action.NATIVE_SU_PEEK")\n'
        f'            .setComponent(new ComponentName("{NEW_PKG}", "dev.maplesu.manager.runtime.NativeSuBrokerService"));',
        "NativeSuDiscovery package/action",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/runtime/NativeSuBrokerService.kt",
        'const val PEEK_ACTION = "dev.maplesu.manager.action.NATIVE_SU_PEEK"',
        f'const val PEEK_ACTION = "{NEW_PKG}.action.NATIVE_SU_PEEK"',
        "NativeSuBrokerService PEEK_ACTION",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/runtime/NativeSuBootstrapReceiver.kt",
        'const val ACTION = "dev.maplesu.manager.action.NATIVE_SU_BIND"',
        f'const val ACTION = "{NEW_PKG}.action.NATIVE_SU_BIND"',
        "NativeSuBootstrapReceiver ACTION",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/runtime/NativeSuDirectoryProvider.kt",
        'const val AUTHORITY = "dev.maplesu.manager.root_directory"',
        f'const val AUTHORITY = "{NEW_PKG}.root_directory"',
        "NativeSuDirectoryProvider AUTHORITY",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/runtime/authorization/SuperuserControl.kt",
        'android.net.Uri.parse("content://dev.maplesu.manager.root_directory")',
        f'android.net.Uri.parse("content://{NEW_PKG}.root_directory")',
        "SuperuserControl root_directory URI",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/runtime/RootRequestClient.kt",
        'fun connect(context: Context, managerPackage: String = "dev.maplesu.manager"): RootRequestClient {',
        f'fun connect(context: Context, managerPackage: String = "{NEW_PKG}"): RootRequestClient {{',
        "RootRequestClient default package",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/liteweb/daemon/DaemonManagerUninstall.kt",
        'const val PACKAGE = "dev.maplesu.manager"',
        f'const val PACKAGE = "{NEW_PKG}"',
        "DaemonManagerUninstall PACKAGE",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/liteweb/daemon/DaemonNormalSuperuserPort.kt",
        'private val protected = setOf("dev.maplesu.manager")',
        f'private val protected = setOf("{NEW_PKG}")',
        "DaemonNormalSuperuserPort protected",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/liteweb/daemon/DaemonSuperuserPort.kt",
        'private val managerPackage: String = "dev.maplesu.manager",',
        f'private val managerPackage: String = "{NEW_PKG}",',
        "DaemonSuperuserPort default",
    )
    replace_all(
        "manager/src/main/java/dev/maplesu/manager/liteweb/daemon/UltraSdkSuAuthRevoke.kt",
        'private val managerPackage: String = "dev.maplesu.manager",',
        f'private val managerPackage: String = "{NEW_PKG}",',
        "UltraSdkSuAuthRevoke defaults",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/recovery/RecoveryRestoreService.kt",
        'private val packageName: String = "dev.maplesu.manager",',
        f'private val packageName: String = "{NEW_PKG}",',
        "RecoveryRestoreService default",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/workmode/migration/MigrationPaths.kt",
        'const val SELF_PACKAGE = "dev.maplesu.manager"',
        f'const val SELF_PACKAGE = "{NEW_PKG}"',
        "MigrationPaths.SELF_PACKAGE",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/workmode/superuser/IdentityRules.kt",
        'const val MANAGER_PACKAGE = "dev.maplesu.manager"',
        f'const val MANAGER_PACKAGE = "{NEW_PKG}"',
        "IdentityRules.MANAGER_PACKAGE",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/workmode/service/ModeSwitchRootLaunch.kt",
        'const val PACKAGE = "dev.maplesu.manager"',
        f'const val PACKAGE = "{NEW_PKG}"',
        "ModeSwitchRootLaunch.PACKAGE",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/litehidden/ProductionHiddenModeBackend.kt",
        'private val managerPackage: String = "dev.maplesu.manager",',
        f'private val managerPackage: String = "{NEW_PKG}",',
        "ProductionHiddenModeBackend default",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/litehidden/HiddenHostPolicy.kt",
        'val SELF_PACKAGES: Set<String> = setOf("dev.maplesu.manager")',
        f'val SELF_PACKAGES: Set<String> = setOf("{NEW_PKG}")',
        "HiddenHostPolicy self packages",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/runtime/authorization/UltraAllowlistMirror.kt",
        'private val protectedPackages: Set<String> = setOf("dev.maplesu.manager", "android", "com.android.shell"),',
        f'private val protectedPackages: Set<String> = setOf("{NEW_PKG}", "android", "com.android.shell"),',
        "UltraAllowlistMirror protected package",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/runtime/ultra/UltraReinstallPolicy.kt",
        'require(packageName == "dev.maplesu.manager" && userId >= 0)',
        f'require(packageName == "{NEW_PKG}" && userId >= 0)',
        "UltraReinstallPolicy package",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/recovery/HiddenModeBackends.kt",
        'root("pm uninstall -k dev.maplesu.manager")',
        f'root("pm uninstall -k {NEW_PKG}")',
        "HiddenModeBackends uninstall package",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/liteweb/daemon/LiteWebDaemonMain.kt",
        "\"pm path 'dev.maplesu.manager' && \" +",
        f"\"pm path '{NEW_PKG}' && \" +",
        "LiteWebDaemonMain pm path",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/liteweb/daemon/LiteWebDaemonMain.kt",
        'RuntimeRecoveryCommandRunner.run("pm list packages --user 0 \'dev.maplesu.manager\'")',
        f'RuntimeRecoveryCommandRunner.run("pm list packages --user 0 \'{NEW_PKG}\'")',
        "LiteWebDaemonMain pm list",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/liteweb/daemon/LiteWebDaemonMain.kt",
        'packages.output.lineSequence().any { it.trim() == "package:dev.maplesu.manager" }',
        f'packages.output.lineSequence().any {{ it.trim() == "package:{NEW_PKG}" }}',
        "LiteWebDaemonMain package match",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/jailbreak/JailbreakStatus.kt",
        'command.contains("dev.maplesu.manager")',
        f'command.contains("{NEW_PKG}")',
        "JailbreakStatus command package",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/litehidden/ParasiteScripts.kt",
        "/data/app/*/dev.maplesu.manager-*/base.apk",
        f"/data/app/*/{NEW_PKG}-*/base.apk",
        "ParasiteScripts base.apk glob",
    )
    replace_once(
        "manager/src/main/java/dev/maplesu/manager/liteweb/RecoveryWebUiControl.kt",
        "/data/app/*/dev.maplesu.manager-*/base.apk",
        f"/data/app/*/{NEW_PKG}-*/base.apk",
        "RecoveryWebUiControl base.apk glob",
    )
    for old, note in (
        ("pm path 'dev.maplesu.manager' 2>&1", "UltraBugreport pm path"),
        ("pm list packages -U --user 0 'dev.maplesu.manager' 2>&1", "UltraBugreport pm list"),
        ("LAUNCHER 'dev.maplesu.manager' 2>&1", "UltraBugreport resolve-activity"),
    ):
        replace_once(
            "manager/src/main/java/dev/maplesu/manager/runtime/ultra/UltraBugreportDiagnostics.kt",
            old, old.replace(OLD_PKG, NEW_PKG), note,
        )
    replace_once(
        "consumer/src/main/AndroidManifest.xml",
        f'<package android:name="{OLD_PKG}" />',
        f'<package android:name="{NEW_PKG}" />',
        "consumer package query",
    )

# ── 8. late_load: keep handover, but bring the existing manager forward ──
if not already:
    replace_once(
        "third_party/kernelsu/applied/userspace/ksud/src/late_load.rs",
        '    if package_name == defs::DEFAULT_PACKAGE_NAME {\n'
        '        info!("MapleSU handover owns manager lifecycle; leaving the caller running");\n'
        '        return Ok(());\n'
        '    }\n',
        '    if package_name == defs::DEFAULT_PACKAGE_NAME {\n'
        '        // 32739: keep the MapleSU handover branch intact, but a late-load that\n'
        '        // returns to this package must not leave the user outside the manager.\n'
        '        // Do not force-stop: the shared handover may still be publishing its\n'
        '        // receipt. A plain am start is enough to bring the existing UI forward;\n'
        '        // the ON_RESUME recheck then refreshes the root state.\n'
        '        info!("MapleSU handover owns manager lifecycle; bringing the manager forward without force-stop");\n'
        '        let _ = Command::new("am")\n'
        '            .args([\n'
        '                "start",\n'
        '                "-n",\n'
        '                &format!("{package_name}/com.maplesu.core.ui.MainActivity"),\n'
        '            ])\n'
        '            .status();\n'
        '        return Ok(());\n'
        '    }\n',
        "late_load handover: am start without force-stop",
    )

# ── 9. Verification ─────────────────────────────────────────────────────
checks = {
    "manager/build.gradle.kts": [f"versionCode = {VERSION_CODE}", f'versionName = "{VERSION_NAME}"'],
    "manager/src/main/java/com/maplesu/core/ui/component/maple/BrandBanner.kt":
        ["BrandBannerKind { ULTRA, NORMAL, BLUEFISH }", "FISH_SIZE_RATIO"],
    "manager/src/main/java/com/maplesu/core/ui/component/maple/BrandBannerArt.kt":
        ["BluefishBannerArt", "BluefishSU", "mapleLeafPath"],
    "manager/src/main/java/com/maplesu/core/ui/screen/about/AboutScreen.kt":
        ["BrandBannerKind.BLUEFISH"],
    "manager/src/main/java/com/maplesu/core/ui/component/T3Dialogs.kt":
        ["BrandBannerKind.BLUEFISH"],
    "manager/src/main/res/values/maplesu_strings.xml": ["<string name=\"app_name\" translatable=\"false\">BluefishSU</string>"],
    "manager/src/main/res/values-zh-rCN/maplesu_about.xml":
        ["上游：MapleSU（MapleAutumn）", "关于 BluefishSU"],
    "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeMiuix.kt":
        ["RootDiagnosticsSection("],
    "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeMaterial.kt":
        ["RootDiagnosticsSection("],
    "manager/src/main/java/dev/maplesu/manager/jailbreak/IrImages.kt":
        [f'/data/user/0/{NEW_PKG}/bs'],
    "client/src/main/java/dev/maplesu/client/CooperativeSuClient.kt":
        [f'packageName: String = "{NEW_PKG}"'],
    diag_kt: ["apkSigningV2", "0x7109871a", "BluefishSU-diagnostics-"],
    diag_ui: ["RootDiagnosticsSheet", "Lifecycle.Event.ON_RESUME"],
    "third_party/kernelsu/applied/userspace/ksud/src/late_load.rs":
        ["bringing the manager forward without force-stop"],
}
for rel, needles in checks.items():
    path = ROOT / rel
    if not path.is_file():
        failures.append(f"verify missing: {rel}")
        continue
    text = path.read_text(encoding="utf-8")
    for needle in needles:
        present = needle in text
        if rel.endswith("BrandBannerArt.kt") and needle == "mapleLeafPath":
            present = not present
        if not present:
            failures.append(f"verify {rel}: missing {needle!r}")

brand_art = ROOT / "manager/src/main/java/com/maplesu/core/ui/component/maple/BrandBannerArt.kt"
if brand_art.is_file():
    text = brand_art.read_text(encoding="utf-8")
    if "mapleLeafPath" in text or "MapleBannerArt" in text:
        failures.append("BrandBannerArt still contains Maple leaf/class")
    if "placeWord(\"MapleSU\"" in text:
        failures.append("BrandBannerArt still draws MapleSU word")
    if 'CREDIT_RIBBON = "MapleAutumn' in text:
        failures.append("BrandBannerArt still prints MapleAutumn microtext")

if failures:
    print("\n32739 patch failed:", file=sys.stderr)
    for item in failures:
        print(" - " + item, file=sys.stderr)
    sys.exit(1)

if already:
    print("32739 already applied; verified files only.")
else:
    print(f"32739 applied: {len(changed)} changed files.")
    for rel in changed[:30]:
        print("  · " + rel)
