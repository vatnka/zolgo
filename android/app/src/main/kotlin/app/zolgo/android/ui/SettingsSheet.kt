package app.zolgo.android.ui

import android.Manifest
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.LocationOn
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import app.zolgo.android.AppState
import app.zolgo.android.Car
import app.zolgo.android.Locate
import app.zolgo.android.hasLocationPermission

/** Настройки поездки: где вы, радиус, тип машины, ценность времени. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsSheet(app: AppState, onClose: () -> Unit) {
    val z = LocalZ.current
    val ctx = LocalContext.current
    val perm = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { res ->
        if (res.values.any { it }) app.locateMe() else app.locateFailed()
    }
    ModalBottomSheet(onDismissRequest = onClose, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = z.bg) {
        // у листа своё окно: направление текста передаём явно
        CompositionLocalProvider(LocalLayoutDirection provides if (app.isRTL) LayoutDirection.Rtl else LayoutDirection.Ltr) {
            Column(
                Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 16.dp).navigationBarsPadding(),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Text(app.t("prof"), style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, color = z.ink)

                Section(app.t("home"))
                FilledTonalButton(
                    onClick = {
                        if (hasLocationPermission(ctx)) app.locateMe()
                        else perm.launch(arrayOf(Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION))
                    },
                    enabled = app.locate != Locate.Busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Icon(Icons.Filled.LocationOn, null, Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text(if (app.locate == Locate.Busy) app.t("locating") else app.t("locate"), Modifier.weight(1f))
                    if (app.locate == Locate.Busy) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
                    if (app.locate == Locate.Ok) Icon(Icons.Filled.Check, null, tint = z.accent)
                }
                if (app.locate == Locate.Failed) Text(app.t("locFail"), style = MaterialTheme.typography.bodySmall, color = z.warn)
                CityPicker(app)

                Section(app.t("radius"))
                Segments(
                    listOf(3.0 to "${app.t("r3")} · 3", 7.0 to "${app.t("r7")} · 7", 15.0 to "${app.t("r15")} · 15"),
                    app.settings.radiusKm,
                ) { app.changeSettings(app.settings.copy(radiusKm = it)) }

                Section(app.t("car"))
                Segments(Car.entries.map { it to app.t(it.name) }, app.settings.car) { app.changeSettings(app.settings.copy(car = it)) }

                Section(app.t("time"))
                Segments(listOf(0 to app.t("low"), 1 to app.t("med"), 2 to app.t("high")), app.settings.timeValue) {
                    app.changeSettings(app.settings.copy(timeValue = it))
                }
            }
        }
    }
}

@Composable
private fun Section(title: String) {
    Text(title, style = MaterialTheme.typography.labelLarge, color = LocalZ.current.muted, modifier = Modifier.padding(top = 8.dp))
}

@Composable
private fun <T> Segments(options: List<Pair<T, String>>, selected: T, onPick: (T) -> Unit) {
    SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
        options.forEachIndexed { i, (v, label) ->
            SegmentedButton(selected = v == selected, onClick = { onPick(v) }, shape = SegmentedButtonDefaults.itemShape(i, options.size)) {
                Text(label, maxLines = 1)
            }
        }
    }
}

@Composable
private fun CityPicker(app: AppState) {
    var open by remember { mutableStateOf(false) }
    val current = app.cityId?.let { id -> app.cities.firstOrNull { it.id == id }?.name(app.lang) } ?: "—"
    Box {
        OutlinedButton(onClick = { open = true }, modifier = Modifier.fillMaxWidth()) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("${app.t("city")}: $current", Modifier.weight(1f))
                Icon(Icons.Filled.ArrowDropDown, null)
            }
        }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }, modifier = Modifier.heightIn(max = 420.dp)) {
            app.cities.forEach { c ->
                DropdownMenuItem(text = { Text(c.name(app.lang)) }, onClick = { open = false; app.pickCity(c) })
            }
        }
    }
}
