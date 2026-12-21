package app.zolgo.android.ui

import android.Manifest
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.LocationOn
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import app.zolgo.android.AppState
import app.zolgo.android.Locate
import app.zolgo.android.hasLocationPermission

/** Первый запуск: что умеет приложение и где вы — определить место или выбрать город. */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun WelcomeSheet(app: AppState) {
    val z = LocalZ.current
    val ctx = LocalContext.current
    val perm = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { res ->
        if (res.values.any { it }) app.locateMe() else app.locateFailed()
    }
    // место определилось — лист больше не нужен
    LaunchedEffect(app.locate) { if (app.locate == Locate.Ok) app.finishWelcome() }
    ModalBottomSheet(onDismissRequest = { app.finishWelcome() }, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = z.bg) {
        CompositionLocalProvider(LocalLayoutDirection provides if (app.isRTL) LayoutDirection.Rtl else LayoutDirection.Ltr) {
            Column(
                Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 20.dp).padding(bottom = 16.dp).navigationBarsPadding(),
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Logo(52.dp)
                    Spacer(Modifier.width(12.dp))
                    Column {
                        Text(app.t("title"), style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold, color = z.ink)
                        Text(app.t("tag"), color = z.muted)
                    }
                }
                Text(app.t("hintTitle"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold, color = z.ink)
                HintSteps(app)
                Text(app.t("home"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold, color = z.ink, modifier = Modifier.padding(top = 8.dp))
                FilledTonalButton(
                    onClick = {
                        if (hasLocationPermission(ctx)) app.locateMe()
                        else perm.launch(arrayOf(Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION))
                    },
                    enabled = app.locate != Locate.Busy,
                    modifier = Modifier.fillMaxWidth().height(48.dp),
                ) {
                    Icon(Icons.Filled.LocationOn, null, Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text(if (app.locate == Locate.Busy) app.t("locating") else app.t("locate"))
                    if (app.locate == Locate.Busy) {
                        Spacer(Modifier.width(8.dp))
                        CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp)
                    }
                }
                if (app.locate == Locate.Failed) Text(app.t("locFail"), style = MaterialTheme.typography.bodySmall, color = z.warn)
                Text(app.t("city"), color = z.muted)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    app.cities.forEach { c ->
                        val on = app.cityId == c.id
                        OutlinedButton(
                            onClick = { app.pickCity(c); app.finishWelcome() },
                            colors = if (on) ButtonDefaults.outlinedButtonColors(containerColor = z.soft, contentColor = z.accent)
                            else ButtonDefaults.outlinedButtonColors(contentColor = z.ink),
                        ) { Text(c.name(app.lang)) }
                    }
                }
                Button(onClick = { app.finishWelcome() }, modifier = Modifier.fillMaxWidth().height(52.dp).padding(top = 4.dp)) {
                    Text(app.t("start"), fontWeight = FontWeight.Bold)
                }
            }
        }
    }
}
