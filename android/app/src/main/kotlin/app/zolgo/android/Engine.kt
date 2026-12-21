package app.zolgo.android

import android.annotation.SuppressLint
import android.content.Context
import android.os.Handler
import android.os.Looper
import android.util.Log
import android.webkit.ConsoleMessage
import android.webkit.JavascriptInterface
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import androidx.webkit.WebViewAssetLoader
import androidx.webkit.WebViewClientCompat
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import java.io.File
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicInteger

class EngineError(msg: String) : Exception(msg)

/**
 * Общая логика ZolGo (engine.js, i18n.js, categories.js и bridge.js — те же файлы, что в iOS),
 * выполняемая в скрытом WebView. Большие файлы (цены, переводы) WebView читает сам с диска через
 * WebViewAssetLoader, а в Kotlin возвращаются только небольшие JSON-строки.
 */
class Engine(private val app: Context) {
    private lateinit var web: WebView
    private val ready = CompletableDeferred<Unit>()
    private val pending = ConcurrentHashMap<Int, CompletableDeferred<String>>()
    private val ids = AtomicInteger()

    init {
        Handler(Looper.getMainLooper()).post { create() }
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun create() {
        val loader = WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(app))
            .addPathHandler("/files/", WebViewAssetLoader.InternalStoragePathHandler(app, app.filesDir))
            .build()
        web = WebView(app).apply {
            settings.javaScriptEnabled = true
            settings.allowFileAccess = false
            settings.allowContentAccess = false
            addJavascriptInterface(Reply(), "ZA")
            webViewClient = object : WebViewClientCompat() {
                override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? =
                    loader.shouldInterceptRequest(request.url)

                override fun onPageFinished(view: WebView, url: String) {
                    ready.complete(Unit)
                }
            }
            webChromeClient = object : WebChromeClient() {
                override fun onConsoleMessage(m: ConsoleMessage): Boolean {
                    Log.d("ZolGoJS", "${m.message()} (${m.sourceId()}:${m.lineNumber()})")
                    return true
                }
            }
            loadUrl("$ORIGIN/assets/web/engine.html")
        }
    }

    private inner class Reply {
        @JavascriptInterface
        fun done(id: Int, s: String) {
            pending.remove(id)?.complete(s)
        }

        @JavascriptInterface
        fun fail(id: Int, s: String) {
            Log.e("ZolGoJS", s)
            pending.remove(id)?.completeExceptionally(EngineError(s))
        }
    }

    /** Выполняет выражение JS (можно Promise) и возвращает его значение строкой. */
    private suspend fun call(expr: String): String {
        ready.await()
        val id = ids.incrementAndGet()
        val d = CompletableDeferred<String>()
        pending[id] = d
        withContext(Dispatchers.Main) {
            web.evaluateJavascript(
                "(async function(){try{var r=await ($expr);ZA.done($id,r==null?'null':String(r))}" +
                    "catch(e){ZA.fail($id,String(e&&e.stack||e))}})()", null
            )
        }
        return d.await()
    }

    private fun lit(s: String) = J.encodeToString(s)

    /** Текст файла внутри WebView: из files/ приложения, из assets/ или пустая строка. */
    private fun textOf(file: File?): String = when (file) {
        null -> "Promise.resolve('')"
        else -> fetchText("/files/" + file.relativeTo(app.filesDir).path)
    }

    private fun fetchText(path: String) =
        "fetch(${lit(path)}).then(function(r){if(!r.ok)throw new Error('HTTP '+r.status+' '+${lit(path)});return r.text()})"

    // данные

    /** Загружает цены из файла (скачанный регион); без файла — встроенные при сборке (android/sync_web.sh). */
    suspend fun loadPrices(file: File? = null): DataInfo {
        val src = if (file != null) textOf(file) else fetchText("/assets/web/prices.json")
        return J.decodeFromString(call("$src.then(function(t){if(!t)throw new Error('empty');return ZB.load(t)})"))
    }

    /** Только кашерные сети: поиск, минимальная цена и рекомендация — по их магазинам. */
    suspend fun setKosher(on: Boolean) {
        call("ZB.setKosher($on)")
    }

    /** Переводы названий региона; null — показывать как есть (иврит). iconsOnly — только значки ИИ. */
    suspend fun loadTranslations(file: File?, iconsOnly: Boolean = false) {
        call("${textOf(file)}.then(function(t){return ZB.loadTr(t,$iconsOnly)})")
    }

    /** Фото товаров региона (штрихкод -> адрес фото); null — без фото, только значки. */
    suspend fun loadImages(file: File?) {
        call("${textOf(file)}.then(function(t){return ZB.loadImg(t)})")
    }

    // поиск и расчёт

    suspend fun search(q: String, limit: Int = 30): List<Product> =
        runCatching { J.decodeFromString<List<Product>>(call("ZB.search(${lit(q)},$limit)")) }.getOrDefault(emptyList())

    suspend fun product(code: String): Product? =
        runCatching { J.decodeFromString<Product?>(call("ZB.item(${lit(code)})")) }.getOrNull()

    @Serializable
    private data class SolveArgs(val cart: List<Line>, val home: Coordinate, val settings: Sett, val un: List<String>) {
        @Serializable
        data class Line(val b: String, val n: String, val mode: String, val qty: Int, val query: String)

        @Serializable
        data class Sett(val radiusKm: Double, val car: String, val ti: Int)
    }

    suspend fun solve(cart: List<CartLine>, home: Coordinate, settings: TripSettings, unavailable: Set<String>): SolveResult {
        val args = SolveArgs(
            cart = cart.map { SolveArgs.Line(it.code, it.name, if (it.anyBrand) "any" else "exact", it.qty, it.query) },
            home = home,
            settings = SolveArgs.Sett(settings.radiusKm, settings.car.name, settings.timeValue),
            un = unavailable.toList(),
        )
        return J.decodeFromString(call("ZB.solve(${lit(J.encodeToString(args))})"))
    }

    // тексты

    suspend fun strings(lang: String): Map<String, String> =
        runCatching { J.decodeFromString<Map<String, String>>(call("ZB.strings(${lit(lang)})")) }.getOrDefault(emptyMap())

    suspend fun languages(): List<Language> =
        runCatching { J.decodeFromString<List<Language>>(call("ZB.langs()")) }.getOrDefault(emptyList())

    suspend fun cities(): List<City> =
        runCatching { J.decodeFromString<List<City>>(call("ZB.cities()")) }.getOrDefault(emptyList())

    companion object {
        const val ORIGIN = "https://appassets.androidplatform.net"
    }
}
