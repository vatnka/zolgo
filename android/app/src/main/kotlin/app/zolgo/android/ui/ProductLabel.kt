package app.zolgo.android.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import coil3.compose.AsyncImage

/** Название товара: значок/фото, перевод на языке интерфейса и, мелко, оригинал на иврите (чтобы сверить с полкой). */
@Composable
fun ProductLabel(
    name: String,
    translated: String?,
    icon: String?,
    img: String?,
    sim: Boolean?,
    simText: String,
    modifier: Modifier = Modifier,
    detail: String = "",
    strike: Boolean = false,
) {
    val z = LocalZ.current
    val deco = if (strike) TextDecoration.LineThrough else null
    Row(modifier, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        ProductThumb(icon, img, sim == true, simText)
        Column(verticalArrangement = Arrangement.spacedBy(1.dp)) {
            if (!translated.isNullOrEmpty()) {
                Text(translated, color = z.ink, textDecoration = deco)
                Text(name, color = z.muted, style = MaterialTheme.typography.bodySmall, textDecoration = deco)
            } else {
                Text(name, color = z.ink, textDecoration = deco)
            }
            // размер на иврите («175 מיליליטר») иначе развернул бы всю строку справа налево: направление — как у интерфейса
            if (detail.isNotEmpty()) Text(isolate(detail, uiDirection()), color = z.muted, style = MaterialTheme.typography.bodySmall.copy(textDirection = uiDirection()))
        }
    }
}

/** Фото товара (своё или похожее, с пометкой «≈»); пока грузится или если фото нет — значок категории. */
@Composable
fun ProductThumb(icon: String?, img: String?, sim: Boolean, simText: String) {
    val z = LocalZ.current
    var loaded by remember(img) { mutableStateOf(false) }
    var big by remember { mutableStateOf(false) }
    Box(
        Modifier.size(44.dp)
            .background(Color.White, RoundedCornerShape(8.dp))
            .border(1.dp, z.accent.copy(alpha = 0.12f), RoundedCornerShape(8.dp))
            .then(if (img != null) Modifier.clickable { big = true } else Modifier),
        contentAlignment = Alignment.Center,
    ) {
        if (!loaded) Text(icon ?: "🛒", fontSize = 22.sp)
        if (img != null) {
            AsyncImage(
                model = img, contentDescription = null, contentScale = ContentScale.Fit,
                onSuccess = { loaded = true },
                modifier = Modifier.fillMaxSize().padding(2.dp).alpha(if (sim) 0.75f else 1f),
            )
            if (sim && loaded) {
                Box(
                    Modifier.align(Alignment.BottomEnd).offset(3.dp, 3.dp).size(14.dp).background(Color.Gray, CircleShape),
                    contentAlignment = Alignment.Center,
                ) { Text("≈", color = Color.White, fontSize = 10.sp, fontWeight = FontWeight.Bold) }
            }
        }
    }
    if (big && img != null) {
        Dialog(onDismissRequest = { big = false }) {
            Column(
                Modifier.fillMaxWidth().background(z.card, RoundedCornerShape(20.dp)).clickable { big = false }.padding(24.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                var bigLoaded by remember { mutableStateOf(false) }
                Box(Modifier.fillMaxWidth().heightIn(min = 120.dp, max = 360.dp), contentAlignment = Alignment.Center) {
                    if (!bigLoaded) CircularProgressIndicator()
                    AsyncImage(
                        model = img.replace(".200.jpg", ".400.jpg"), contentDescription = null,
                        contentScale = ContentScale.Fit, onSuccess = { bigLoaded = true },
                        modifier = Modifier.fillMaxWidth().heightIn(max = 360.dp),
                    )
                }
                if (sim) Text(simText, color = z.muted, textAlign = TextAlign.Center)
                Text("Open Food Facts · CC BY-SA", color = z.muted, style = MaterialTheme.typography.labelSmall)
            }
        }
    }
}

/** Направление текста по языку интерфейса (а не по первой букве строки). */
@Composable
fun uiDirection(): TextDirection = if (LocalLayoutDirection.current == LayoutDirection.Rtl) TextDirection.Rtl else TextDirection.Ltr

/** Каждую часть строки «размер · цена» изолируем (LRI/RLI … PDI): иначе «1 ליטר · 7.35 ₪» склеивается в «1 7.35 · ליטר ₪». */
fun isolate(detail: String, dir: TextDirection): String {
    val open = if (dir == TextDirection.Rtl) "\u2067" else "\u2066"
    return detail.split(" · ").joinToString(" · ") { open + it + "\u2069" }
}
