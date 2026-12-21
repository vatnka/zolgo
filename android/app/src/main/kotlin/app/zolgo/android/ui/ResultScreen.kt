package app.zolgo.android.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Cancel
import androidx.compose.material.icons.filled.ArrowCircleDown
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material3.Button
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.zolgo.android.AppState
import app.zolgo.android.Choice
import app.zolgo.android.Plan
import app.zolgo.android.PlanStore
import app.zolgo.android.SolveResult
import kotlin.math.roundToInt

/** Верхняя панель с кнопкой «назад» для экранов рекомендации и «Поехали». */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ZTopBar(title: String, onBack: () -> Unit) {
    val z = LocalZ.current
    CenterAlignedTopAppBar(
        title = { Text(title, fontWeight = FontWeight.SemiBold) },
        navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") } },
        colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = z.bg, titleContentColor = z.ink),
    )
}

/** Рекомендация: где покупать, чистая экономия, вариант «проще: один магазин». */
@Composable
fun ResultScreen(app: AppState) {
    val z = LocalZ.current
    val r = app.result
    Column(Modifier.fillMaxSize().background(z.bg)) {
        ZTopBar(app.t("rec")) { app.back() }
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            val rec = r?.rec
            if (r != null && !r.empty && rec != null) {
                RecCard(app, r, rec)
                r.alt?.let { AltCard(app, r, rec, it) }
            } else {
                ZCard {
                    Text(app.t("nostores"), fontWeight = FontWeight.Bold, color = z.ink)
                    Text(app.t("expand"), color = z.muted)
                }
            }
        }
        if (!r?.rec?.stores.isNullOrEmpty()) {
            Box(Modifier.fillMaxWidth().navigationBarsPadding().padding(horizontal = 16.dp, vertical = 8.dp)) {
                Button(onClick = { app.go(Choice.Rec) }, modifier = Modifier.fillMaxWidth().height(52.dp)) {
                    Text(app.t("go"), fontWeight = FontWeight.Bold)
                }
            }
        }
    }
}

@Composable
private fun RecCard(app: AppState, r: SolveResult, o: Plan) {
    val z = LocalZ.current
    if (o.stores.isEmpty()) {
        ZCard {
            Text(app.t("miss"), fontWeight = FontWeight.Bold, color = z.ink)
            o.missing.forEach { Text(it, color = z.ink) }
            Text(app.t("expand"), style = MaterialTheme.typography.bodySmall, color = z.muted, modifier = Modifier.padding(top = 4.dp))
        }
        return
    }
    // сверху — сколько стоит корзина и что это даёт; ниже — магазины и товары
    ZCard {
        Tag(app.t("rec"))
        Text(app.t("basket"), color = z.muted, modifier = Modifier.padding(top = 2.dp))
        Text(money(o.basket), fontSize = 40.sp, fontWeight = FontWeight.Bold, color = z.ink)
        Text(
            "+ ${app.t("travel")} ${money(o.travel)} · " +
                "${app.t("km", o.km.roundToInt())} · ${app.t("min", o.min.roundToInt())}",
            style = MaterialTheme.typography.bodySmall, color = z.muted,
        )
        val sv = r.savings
        if (sv != null) {
            if (sv >= 1) {
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 2.dp)) {
                    Icon(Icons.Filled.ArrowCircleDown, null, tint = z.accent)
                    Text(" ${app.t("save")}: ${money(sv)}", color = z.accent, fontWeight = FontWeight.Bold, style = MaterialTheme.typography.titleMedium)
                }
                Text(app.t("saveSub"), style = MaterialTheme.typography.bodySmall, color = z.muted)
            } else {
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 2.dp)) {
                    Icon(Icons.Filled.CheckCircle, null, tint = z.accent)
                    Text(" ${app.t("none")}", color = z.accent, fontWeight = FontWeight.SemiBold)
                }
            }
        } else {
            Text(app.t("split"), color = z.muted, modifier = Modifier.padding(top = 4.dp))
        }
        HorizontalDivider(Modifier.padding(vertical = 4.dp))
        o.stores.forEach { StoreBlock(app, it) }
        Text(app.t("est"), style = MaterialTheme.typography.labelSmall, color = z.muted.copy(alpha = 0.7f))
        if (o.missing.isNotEmpty()) {
            Text(app.t("miss"), fontWeight = FontWeight.Bold, color = z.ink, modifier = Modifier.padding(top = 6.dp))
            o.missing.forEach { Text(it, color = z.ink) }
        }
    }
}

@Composable
private fun AltCard(app: AppState, r: SolveResult, rec: Plan, alt: Plan) {
    val z = LocalZ.current
    ZCard {
        Text(app.t("simple"), fontWeight = FontWeight.Bold, color = z.ink)
        Text(if (r.altLacks > 0) app.t("lacks", r.altLacks) else app.t("more", (alt.total - rec.total).roundToInt()), color = z.muted)
        if (alt.missing.isNotEmpty()) {
            alt.missing.forEach { m ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Filled.Cancel, null, tint = Color(0xFFD32F2F), modifier = Modifier.padding(end = 4.dp))
                    Text(m, color = Color(0xFFD32F2F))
                }
            }
            Text(app.t("lacksNote"), style = MaterialTheme.typography.bodySmall, color = z.muted)
        }
        alt.stores.forEach { StoreBlock(app, it) }
        FilledTonalButton(onClick = { app.go(Choice.Alt) }) { Text(app.t("choose")) }
    }
}

/** Магазин в рекомендации: сумма, сколько товаров, расстояние, раскрываемый список. */
@Composable
private fun StoreBlock(app: AppState, store: PlanStore) {
    val z = LocalZ.current
    var open by rememberSaveable(store.id) { mutableStateOf(false) }
    Column(Modifier.padding(vertical = 4.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Row {
            Column(Modifier.weight(1f)) {
                Text(store.name, fontWeight = FontWeight.Bold, color = z.ink)
                if (store.subtitle.isNotEmpty()) Text(store.subtitle, style = MaterialTheme.typography.bodySmall, color = z.muted)
            }
            Text(money(store.sum), fontWeight = FontWeight.Bold, color = z.ink)
        }
        Text("${app.t("items", store.lines.size)} · ${app.t("km", km1(store.km))}", color = z.muted, style = MaterialTheme.typography.bodyMedium)
        Row(Modifier.clickable { open = !open }.padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(app.t("det"), color = z.accent, style = MaterialTheme.typography.bodyMedium)
            Icon(if (open) Icons.Filled.ExpandLess else Icons.Filled.ExpandMore, null, tint = z.accent)
        }
        if (open) {
            store.lines.forEach { ln ->
                Row(Modifier.padding(vertical = 2.dp)) {
                    ProductLabel(
                        ln.name, ln.t, ln.i, ln.img, ln.sim, app.t("simPhoto"), Modifier.weight(1f),
                        detail = ln.size + if (ln.qty > 1) " ×${ln.qty}" else "",
                    )
                    Text(money(ln.cost, 2), color = z.ink, style = MaterialTheme.typography.bodyMedium)
                }
            }
        }
    }
}
