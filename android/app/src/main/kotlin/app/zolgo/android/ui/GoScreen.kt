package app.zolgo.android.ui

import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DirectionsCar
import androidx.compose.material.icons.filled.Map
import androidx.compose.material3.Button
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import app.zolgo.android.AppState
import app.zolgo.android.PlanStore
import kotlin.math.roundToInt

/** «Поехали»: остановки по порядку, товары в каждой, кнопка Waze, «Нет в наличии». */
@Composable
fun GoScreen(app: AppState) {
    val z = LocalZ.current
    val uri = LocalUriHandler.current
    Column(Modifier.fillMaxSize().background(z.bg)) {
        ZTopBar(app.t("go")) { app.back() }
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp).navigationBarsPadding(),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            val plan = app.chosenPlan
            if (plan != null) {
                val stops = plan.stores.sortedBy { it.km }
                stops.forEachIndexed { i, st -> StopCard(app, i + 1, st) { uri.openUri(wazeUrl(st)) } }
                if (stops.size > 1) {
                    FilledTonalButton(onClick = { uri.openUri(googleMapsUrl(stops)) }, modifier = Modifier.fillMaxWidth().height(48.dp)) {
                        Icon(Icons.Filled.Map, null)
                        Spacer(Modifier.width(8.dp))
                        Text(app.t("gm"))
                    }
                }
            }
        }
    }
}

@Composable
private fun StopCard(app: AppState, n: Int, st: PlanStore, onWaze: () -> Unit) {
    val z = LocalZ.current
    ZCard {
        Tag(app.t("stop", n))
        Text(st.name, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, color = z.ink)
        Text(
            listOf(st.subtitle, if (st.approx) app.t("approx") else "", app.t("km", km1(st.km)), app.t("min", st.min.roundToInt()))
                .filter { it.isNotEmpty() }.joinToString(" · "),
            color = z.muted, style = MaterialTheme.typography.bodyMedium,
        )
        Column {
            st.lines.forEach { ln ->
                val gone = "${st.id}|${ln.key}" in app.unavailable
                Row(Modifier.padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                    ProductLabel(
                        ln.name, ln.t, ln.i, ln.img, ln.sim, app.t("simPhoto"), Modifier.weight(1f),
                        detail = money(ln.price, 2) + if (ln.qty > 1) " ×${ln.qty}" else "", strike = gone,
                    )
                    TextButton(onClick = { app.toggleUnavailable(st.id, ln.key) }) {
                        Text(if (gone) app.t("undo") else app.t("no"), style = MaterialTheme.typography.bodySmall)
                    }
                }
                HorizontalDivider()
            }
        }
        Button(onClick = onWaze, modifier = Modifier.fillMaxWidth().height(48.dp)) {
            Icon(Icons.Filled.DirectionsCar, null)
            Spacer(Modifier.width(8.dp))
            Text(app.t("waze"))
        }
    }
}

/** Точные координаты — по ним; приблизительные — поиск по названию и адресу (как в веб-версии). */
private fun wazeUrl(st: PlanStore): String {
    val b = Uri.parse("https://waze.com/ul").buildUpon()
    if (st.approx) b.appendQueryParameter("q", listOf(st.name, st.address, st.city).filter { it.isNotEmpty() }.joinToString(" "))
    else b.appendQueryParameter("ll", "${st.lat},${st.lon}")
    return b.appendQueryParameter("navigate", "yes").build().toString()
}

private fun googleMapsUrl(stops: List<PlanStore>): String {
    val pts = stops.map { "${it.lat},${it.lon}" }
    return Uri.parse("https://www.google.com/maps/dir/").buildUpon()
        .appendQueryParameter("api", "1")
        .appendQueryParameter("travelmode", "driving")
        .appendQueryParameter("destination", pts.last())
        .appendQueryParameter("waypoints", pts.dropLast(1).joinToString("|"))
        .build().toString()
}
