package app.zolgo.android.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import java.util.Locale

/** Цвета ZolGo, те же, что в iOS (Theme в ZolGoApp.swift). */
data class ZColors(val accent: Color, val ink: Color, val soft: Color, val warn: Color, val bg: Color, val card: Color, val muted: Color)

private val LightZ = ZColors(
    accent = Color(0xFF0B8A5F), ink = Color(0xFF12263A), soft = Color(0xFFE4F4EE),
    warn = Color(0xFFB45309), bg = Color(0xFFF4F7FA), card = Color.White, muted = Color(0xFF5B6B7B),
)
private val DarkZ = ZColors(
    accent = Color(0xFF3CCB97), ink = Color(0xFFE8EEF4), soft = Color(0xFF13342B),
    warn = Color(0xFFF5B15C), bg = Color(0xFF0E1722), card = Color(0xFF16222F), muted = Color(0xFF9AA8B6),
)

val LocalZ = staticCompositionLocalOf { LightZ }

@Composable
fun ZolGoTheme(content: @Composable () -> Unit) {
    val dark = isSystemInDarkTheme()
    val z = if (dark) DarkZ else LightZ
    val scheme = if (dark) {
        darkColorScheme(primary = z.accent, onPrimary = Color(0xFF0E1722), background = z.bg, surface = z.card,
            onSurface = z.ink, onBackground = z.ink, secondaryContainer = z.soft, onSecondaryContainer = z.accent,
            surfaceContainerLow = z.card, surfaceContainer = z.card, surfaceContainerHigh = z.card, onSurfaceVariant = z.muted)
    } else {
        lightColorScheme(primary = z.accent, onPrimary = Color.White, background = z.bg, surface = z.card,
            onSurface = z.ink, onBackground = z.ink, secondaryContainer = z.soft, onSecondaryContainer = z.accent,
            surfaceContainerLow = z.card, surfaceContainer = z.card, surfaceContainerHigh = z.card, onSurfaceVariant = z.muted)
    }
    MaterialTheme(colorScheme = scheme) {
        CompositionLocalProvider(LocalZ provides z, content = content)
    }
}

fun money(v: Double, digits: Int = 0): String = String.format(Locale.US, "%.${digits}f ₪", v)
fun km1(v: Double): String = String.format(Locale.US, "%.1f", v)

/** Карточка в стиле веб-версии. */
@Composable
fun ZCard(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Column(
        modifier.fillMaxWidth().background(LocalZ.current.card, RoundedCornerShape(16.dp)).padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
        content = content,
    )
}

@Composable
fun Tag(text: String) {
    val z = LocalZ.current
    Text(
        text, color = z.accent, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.labelMedium,
        modifier = Modifier.background(z.soft, RoundedCornerShape(50)).padding(horizontal = 8.dp, vertical = 3.dp),
    )
}

/** Логотип как в icon.svg: Z на тёмном фоне с зелёной точкой. */
@Composable
fun Logo(size: Dp = 40.dp) {
    Canvas(Modifier.size(size)) {
        val k = this.size.width / 64f
        drawRoundRect(Color(0xFF12263A), size = this.size, cornerRadius = CornerRadius(15 * k))
        val z = Path().apply {
            moveTo(17 * k, 19 * k); lineTo(47 * k, 19 * k); lineTo(17 * k, 45 * k); lineTo(47 * k, 45 * k)
        }
        drawPath(z, Color.White, style = Stroke(width = 6.5f * k, cap = StrokeCap.Round, join = StrokeJoin.Round))
        drawOval(Color(0xFF3CCB97), topLeft = Offset(41 * k, 39 * k), size = Size(12 * k, 12 * k))
    }
}
