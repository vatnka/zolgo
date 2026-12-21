package app.zolgo.android.ui

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.AddCircleOutline
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Language
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material.icons.filled.Autorenew
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.Verified
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import app.zolgo.android.AppState
import app.zolgo.android.CartLine
import app.zolgo.android.Product
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** Главный экран: поиск товаров, «Мой список», настройки поездки. */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun ListScreen(app: AppState) {
    val z = LocalZ.current
    var query by rememberSaveable { mutableStateOf("") }
    var hits by remember { mutableStateOf(listOf<Product>()) }
    var showSettings by remember { mutableStateOf(false) }
    var finding by remember { mutableStateOf(false) }
    var searchFocused by remember { mutableStateOf(false) }
    val focus = LocalFocusManager.current
    val scope = rememberCoroutineScope()

    LaunchedEffect(query, app.kosherOnly, app.region, app.info, app.updating, app.lang) {
        delay(120)
        hits = app.search(query)
    }

    Column(Modifier.fillMaxSize().background(z.bg).statusBarsPadding().imePadding()) {
        PullToRefreshBox(isRefreshing = app.updating, onRefresh = { app.refresh() }, modifier = Modifier.weight(1f)) {
            LazyColumn(
                Modifier.fillMaxSize(),
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                item { Header(app) }
                item { DataNote(app) }
                item { KosherPicker(app) }
                item {
                    OutlinedTextField(
                        value = query, onValueChange = { query = it },
                        modifier = Modifier.fillMaxWidth().onFocusChanged { searchFocused = it.isFocused },
                        placeholder = { Text(app.t("search")) },
                        leadingIcon = { Icon(Icons.Filled.Search, null) },
                        trailingIcon = {
                            if (query.isNotEmpty()) IconButton(onClick = { query = "" }) { Icon(Icons.Filled.Clear, "Clear") }
                        },
                        singleLine = true,
                        shape = RoundedCornerShape(14.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            unfocusedContainerColor = z.card, focusedContainerColor = z.card,
                            unfocusedBorderColor = Color.Transparent, focusedBorderColor = z.accent,
                        ),
                        keyboardOptions = KeyboardOptions(
                            capitalization = KeyboardCapitalization.None, autoCorrectEnabled = false, imeAction = ImeAction.Search,
                        ),
                        keyboardActions = KeyboardActions(onSearch = { focus.clearFocus() }),
                    )
                }
                if (query.isNotBlank()) {
                    if (hits.isEmpty()) {
                        item { Text(app.t("noRes"), color = z.muted) }
                    } else {
                        items(hits, key = { "hit-" + it.b }) { p ->
                            HitRow(app, p, inCart = app.cart.any { it.code == p.b }) {
                                app.add(p, query)
                                query = ""
                            }
                        }
                    }
                }
                item {
                    Text(app.t("cart"), style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold,
                        color = z.ink, modifier = Modifier.padding(top = 6.dp))
                }
                if (app.cart.isEmpty()) item {
                    ZCard {
                        Text(app.t("hintTitle"), fontWeight = FontWeight.Bold, color = z.ink)
                        HintSteps(app)
                    }
                }
                items(app.cart, key = { "cart-" + it.code }) { line -> CartRow(app, line) }
                item { SettingsButton(app) { showSettings = true } }
            }
        }
        // пока ищем с клавиатурой, кнопка не закрывает результаты
        if (!(searchFocused && WindowInsets.isImeVisible && query.isNotEmpty())) {
            Box(Modifier.fillMaxWidth().navigationBarsPadding().padding(horizontal = 16.dp, vertical = 8.dp)) {
                Button(
                    onClick = {
                        focus.clearFocus()
                        finding = true
                        scope.launch { app.find(); finding = false }
                    },
                    enabled = app.cart.isNotEmpty() && app.info != null && !finding,
                    modifier = Modifier.fillMaxWidth().height(52.dp),
                ) {
                    if (finding) {
                        CircularProgressIndicator(Modifier.size(18.dp), color = Color.White, strokeWidth = 2.dp)
                        Spacer(Modifier.width(8.dp))
                    }
                    Text(app.t("find"), fontWeight = FontWeight.Bold)
                }
            }
        }
    }
    if (showSettings) SettingsSheet(app) { showSettings = false }
    if (app.showWelcome) WelcomeSheet(app)
}

@Composable
private fun Header(app: AppState) {
    val z = LocalZ.current
    var menu by remember { mutableStateOf(false) }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Logo(44.dp)
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(app.t("title"), style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, color = z.ink)
            Text(app.t("tag"), style = MaterialTheme.typography.bodyMedium, color = z.muted)
        }
        Box {
            TextButton(onClick = { menu = true }) {
                Icon(Icons.Filled.Language, "Language", Modifier.size(18.dp))
                Spacer(Modifier.width(4.dp))
                Text(app.languages.firstOrNull { it.id == app.lang }?.n ?: app.lang)
            }
            DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                app.languages.forEach { l ->
                    DropdownMenuItem(text = { Text(l.n) }, onClick = { menu = false; app.changeLang(l.id) })
                }
            }
        }
    }
}

@Composable
private fun DataNote(app: AppState) {
    val z = LocalZ.current
    val info = app.info
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        when {
            info != null -> {
                val text = listOfNotNull(app.regionName, if (info.demo) app.t("demo") else app.t("real", info.updated)).joinToString(" · ")
                Text(text, style = MaterialTheme.typography.bodySmall, color = if (info.demo) z.warn else z.muted)
                val name = app.regionName
                if (app.outOfArea && name != null) Text(app.t("far", name), style = MaterialTheme.typography.bodySmall, color = z.warn)
            }
            app.updating -> CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp)
            app.loadError -> Text("No price data", style = MaterialTheme.typography.bodySmall, color = z.warn)
        }
    }
}

/** Какие сети учитывать: все или только кашерные. На виду, над поиском. */
@Composable
private fun KosherPicker(app: AppState) {
    SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
        SegmentedButton(selected = !app.kosherOnly, onClick = { app.changeKosher(false) },
            shape = SegmentedButtonDefaults.itemShape(0, 2)) { Text(app.t("chainsAll")) }
        SegmentedButton(selected = app.kosherOnly, onClick = { app.changeKosher(true) },
            shape = SegmentedButtonDefaults.itemShape(1, 2)) { Text(app.t("chainsKosher")) }
    }
}

@Composable
private fun HitRow(app: AppState, p: Product, inCart: Boolean, onAdd: () -> Unit) {
    val z = LocalZ.current
    Row(
        Modifier.fillMaxWidth().background(z.card, RoundedCornerShape(12.dp))
            .clickable(enabled = !inCart, onClick = onAdd).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        ProductLabel(
            p.n, p.t, p.i, p.img, p.sim, app.t("simPhoto"), Modifier.weight(1f),
            detail = listOf(p.q, if (p.min > 0) money(p.min, 2) else "").filter { it.isNotEmpty() }.joinToString(" · "),
        )
        Icon(if (inCart) Icons.Filled.CheckCircle else Icons.Filled.AddCircleOutline, null, tint = z.accent)
    }
}

/** Строка списка покупок в одну строку: товар, «любой бренд / именно этот» под названием, количество справа
 *  (на «1» минус превращается в корзину — удалить). */
@Composable
private fun CartRow(app: AppState, line: CartLine) {
    val z = LocalZ.current
    Row(
        Modifier.fillMaxWidth().background(z.card, RoundedCornerShape(14.dp)).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            ProductLabel(line.name, line.tr, line.icon, line.img, line.sim, app.t("simPhoto"), detail = line.size)
            Row(
                Modifier.padding(start = 54.dp).background(z.soft, RoundedCornerShape(50)).clickable { app.toggleBrand(line) }
                    .padding(horizontal = 10.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(if (line.anyBrand) Icons.Filled.Autorenew else Icons.Filled.Verified, null, tint = z.accent, modifier = Modifier.size(14.dp))
                Spacer(Modifier.width(4.dp))
                Text(app.t(if (line.anyBrand) "any" else "exact"), color = z.accent, style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold)
            }
        }
        Spacer(Modifier.width(4.dp))
        QtyControl(
            line.qty,
            minus = { if (line.qty <= 1) app.remove(line) else app.setQty(line, line.qty - 1) },
            plus = { app.setQty(line, line.qty + 1) },
        )
    }
}

/** «− 2 +» в капсуле; на 1 вместо минуса — корзина. */
@Composable
private fun QtyControl(qty: Int, minus: () -> Unit, plus: () -> Unit) {
    val z = LocalZ.current
    Row(Modifier.background(z.bg, RoundedCornerShape(50)), verticalAlignment = Alignment.CenterVertically) {
        IconButton(onClick = minus, modifier = Modifier.size(40.dp)) {
            if (qty <= 1) Icon(Icons.Filled.DeleteOutline, "Remove", tint = Color(0xFFD32F2F))
            else Icon(Icons.Filled.Remove, "−", tint = z.ink)
        }
        Text("$qty", color = z.ink, fontWeight = FontWeight.SemiBold)
        IconButton(onClick = plus, enabled = qty < 20, modifier = Modifier.size(40.dp)) { Icon(Icons.Filled.Add, "+", tint = z.ink) }
    }
}

/** Три шага «как это работает» (пустой список и первый запуск). */
@Composable
fun HintSteps(app: AppState) {
    val z = LocalZ.current
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        listOf(app.t("hint1"), app.t("hint2", app.t("find")), app.t("hint3")).forEachIndexed { i, text ->
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Box(Modifier.size(26.dp).background(z.accent, RoundedCornerShape(50)), contentAlignment = Alignment.Center) {
                    Text("${i + 1}", color = Color.White, fontWeight = FontWeight.Bold, style = MaterialTheme.typography.labelLarge)
                }
                Text(text, color = z.ink)
            }
        }
    }
}

@Composable
private fun SettingsButton(app: AppState, onClick: () -> Unit) {
    val z = LocalZ.current
    val place = app.cityId?.let { id -> app.cities.firstOrNull { it.id == id }?.name(app.lang) } ?: app.t("locate")
    val summary = "$place · ${app.t("km", app.settings.radiusKm.toInt())} · ${app.t(app.settings.car.name)}"
    Row(
        Modifier.padding(top = 8.dp).fillMaxWidth().background(z.card, RoundedCornerShape(14.dp)).clickable(onClick = onClick).padding(14.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Icon(Icons.Filled.Tune, null, tint = z.accent)
        Column(Modifier.weight(1f)) {
            Text(app.t("prof"), color = z.ink)
            Text(summary, style = MaterialTheme.typography.bodySmall, color = z.muted)
        }
        Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = z.muted)
    }
}
