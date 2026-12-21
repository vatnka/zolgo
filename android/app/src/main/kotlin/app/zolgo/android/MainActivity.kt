package app.zolgo.android

import android.app.Application
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.unit.LayoutDirection
import androidx.lifecycle.viewmodel.compose.viewModel
import app.zolgo.android.ui.GoScreen
import app.zolgo.android.ui.ListScreen
import app.zolgo.android.ui.ResultScreen
import app.zolgo.android.ui.ZolGoTheme

class ZolGoApp : Application() {
    /** Один движок на всё приложение: WebView с ценами живёт, пока живёт процесс. */
    val engine by lazy { Engine(this) }
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            ZolGoTheme { Root(viewModel()) }
        }
    }
}

@Composable
fun Root(app: AppState) {
    CompositionLocalProvider(LocalLayoutDirection provides if (app.isRTL) LayoutDirection.Rtl else LayoutDirection.Ltr) {
        when (app.path.lastOrNull()) {
            null -> ListScreen(app)
            Screen.Result -> ResultScreen(app)
            Screen.Go -> GoScreen(app)
        }
        BackHandler(enabled = app.path.isNotEmpty()) { app.back() }
    }
}
