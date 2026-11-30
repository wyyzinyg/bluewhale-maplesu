package com.maplesu.core.ui.component

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.unit.dp
import com.maplesu.core.ui.theme.isInDarkTheme

private val FaceDarkTop = Color(0xFF08101F)
private val FaceDarkBottom = Color(0xFF102A4C)
private val FaceLightTop = Color(0xFFF2F9FF)
private val FaceLightBottom = Color(0xFFD9E9FA)

/**
 * BluefishSU Ultra 自家模块卡面。
 *
 * 只用矢量绘制：深海纵向渐变、下三分之一青蓝流线、4% 鱼鳞点阵、左上角鱼形标记。
 * 浅色主题自动换成低饱和浅底，保证卡内文字仍按主题色可读。
 */
@Composable
fun Modifier.bluefishModuleFace(): Modifier {
    val dark = isInDarkTheme()
    val top = if (dark) FaceDarkTop else FaceLightTop
    val bottom = if (dark) FaceDarkBottom else FaceLightBottom
    val accent = if (dark) Color(0xFF35E0FF) else Color(0xFF0E7490)
    val dot = if (dark) Color(0xFF7CDDF5) else Color(0xFF4C8FB8)
    return clip(RoundedCornerShape(18.dp)).drawBehind {
        drawRect(Brush.verticalGradient(listOf(top, bottom)))
        val w = size.width
        val h = size.height
        // 下三分之一的青蓝流线，三条不同幅度，避免规则条纹感。
        val baseY = h * 0.72f
        for (i in 0..2) {
            val y = baseY + i * 9.dp.toPx()
            val path = Path().apply {
                moveTo(-12.dp.toPx(), y)
                cubicTo(
                    w * 0.28f, y - (8f + i * 3f).dp.toPx(),
                    w * 0.62f, y + (10f + i * 4f).dp.toPx(),
                    w + 12.dp.toPx(), y - 4.dp.toPx(),
                )
            }
            drawPath(path, color = accent.copy(alpha = 0.10f + i * 0.035f), style = androidx.compose.ui.graphics.drawscope.Stroke(width = 1.25.dp.toPx()))
        }
        // 4% 鱼鳞点阵：只铺右下区域，不压标题。
        val step = 11.dp.toPx()
        val cell = 1.3.dp.toPx()
        var y = h * 0.38f
        while (y < h) {
            var x = w * 0.46f
            while (x < w) {
                drawCircle(dot.copy(alpha = 0.16f), radius = cell, center = Offset(x, y))
                x += step
            }
            y += step
        }
        // 左上角鱼形标记，低对比，作为卡面水印而不是主图标。
        val s = 15.dp.toPx()
        val ox = 15.dp.toPx()
        val oy = 14.dp.toPx()
        val fish = Path().apply {
            moveTo(ox, oy + s * 0.42f)
            cubicTo(ox + s * 0.30f, oy, ox + s * 0.72f, oy - s * 0.12f, ox + s, oy + s * 0.18f)
            cubicTo(ox + s * 0.72f, oy + s * 0.30f, ox + s * 0.52f, oy + s * 0.54f, ox + s * 0.32f, oy + s * 0.58f)
            cubicTo(ox + s * 0.18f, oy + s * 0.72f, ox + s * 0.08f, oy + s * 0.62f, ox, oy + s * 0.42f)
            close()
        }
        drawPath(fish, color = accent.copy(alpha = 0.22f))
        drawCircle(Color.White.copy(alpha = if (dark) 0.55f else 0.25f), radius = 1.2.dp.toPx(), center = Offset(ox + s * 0.26f, oy + s * 0.38f))
    }
}
