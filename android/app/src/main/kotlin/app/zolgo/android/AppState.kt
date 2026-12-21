package app.zolgo.android

import android.app.Application
import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.content.edit
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.launch
import kotlinx.serialization.encodeToString
import java.util.Locale

enum class Screen { Result, Go }
enum class Choice { Rec, Alt }
enum class Locate { Idle, Busy, Ok, Failed }

/** Состояние приложения (как AppState.swift в iOS). */
class AppState(application: Application) : AndroidViewModel(application) {
    private val engine = (application as ZolGoApp).engine
    private val prices = PriceUpdater(application)
    private val prefs = application.getSharedPreferences("zolgo", Context.MODE_PRIVATE)

    // тексты и справочники (из i18n.js)
    var lang by mutableStateOf("he"); private set
    var kosherOnly by mutableStateOf(prefs.getBoolean("kosherOnly", false)); private set
    var s by mutableStateOf(mapOf<String, String>()); private set
    var languages by mutableStateOf(listOf<Language>()); private set
    var cities by mutableStateOf(listOf<City>()); private set
    val isRTL: Boolean get() = languages.firstOrNull { it.id == lang }?.rtl ?: (lang == "he" || lang == "ar")

    // данные цен
    var info by mutableStateOf<DataInfo?>(null); private set
    var loadError by mutableStateOf(false); private set
    var regions by mutableStateOf(listOf<RegionInfo>()); private set
    var region by mutableStateOf<String?>(null); private set
    var updating by mutableStateOf(false); private set
    var updateFailed by mutableStateOf(false); private set
    private var indexUpdated: String? = null
    val regionName: String? get() = region?.let { id -> regions.firstOrNull { it.id == id }?.name(lang) }

    /** Дом дальше границы загруженного региона: район не охвачен, показан ближайший. */
    val outOfArea: Boolean
        get() {
            val r = regions.firstOrNull { it.id == region } ?: return false
            return PriceUpdater.dist(r, home) > r.radiusKm + 5
        }

    // список и настройки (сохраняются между запусками)
    var cart by mutableStateOf(listOf<CartLine>()); private set
    var settings by mutableStateOf(TripSettings()); private set
    var home by mutableStateOf(Coordinate(32.0853, 34.7818)); private set
    var cityId by mutableStateOf<String?>("tlv"); private set
    var locate by mutableStateOf(Locate.Idle); private set

    // результат
    var path by mutableStateOf(listOf<Screen>()); private set
    var result by mutableStateOf<SolveResult?>(null); private set
    var choice by mutableStateOf(Choice.Rec); private set
    var unavailable by mutableStateOf(setOf<String>()); private set
    /** Лист первого запуска: что умеет приложение и где вы. */
    var showWelcome by mutableStateOf(false); private set
    fun finishWelcome() { showWelcome = false; prefs.edit { putBoolean("welcomed", true) } }

    val chosenPlan: Plan? get() = if (choice == Choice.Alt) (result?.alt ?: result?.rec) else result?.rec

    init {
        viewModelScope.launch { start() }
    }

    // запуск

    private suspend fun start() {
        restore()
        languages = engine.languages()
        cities = engine.cities()
        if (!prefs.contains(K_LANG)) {
            val phone = Locale.getDefault().language.let { if (it == "iw") "he" else it }
            lang = if (languages.any { it.id == phone }) phone else "he"     // язык телефона, иначе иврит
        }
        reloadStrings()
        showWelcome = !prefs.getBoolean("welcomed", false) && cart.isEmpty()
        engine.setKosher(kosherOnly)
        // сначала то, что уже есть на телефоне (последний скачанный регион или встроенные цены), потом обновление
        val saved = prefs.getString(K_REGION, null)
        val cached = saved?.let { prices.cachedFile(it) }
        if (cached != null && cached.exists()) {
            runCatching { engine.loadPrices(cached) }.onSuccess {
                info = it; region = saved
                loadTranslations()
            }
        }
        if (info == null) {
            runCatching { engine.loadPrices() }.onSuccess { info = it }.onFailure { loadError = true }
        }
        refreshPrices()
    }

    /** Скачивает свежие цены региона, если на сервере новее или регион сменился. Без сети — остаётся на старых. */
    suspend fun refreshPrices() {
        if (updating) return
        updating = true; updateFailed = false
        try {
            val index = prices.fetchIndex()
            regions = index.regions
            indexUpdated = index.updated
            val reg = PriceUpdater.region(home, cityId, index.regions) ?: return
            val stampKey = K_STAMP + reg.id
            val cached = prices.cachedFile(reg.id)
            val fresh = prefs.getString(stampKey, null) == index.updated && cached.exists()
            if (fresh && region == reg.id) { loadTranslations(); return }
            val file = if (fresh) cached else prices.download(reg)
            info = engine.loadPrices(file)
            region = reg.id; loadError = false
            prefs.edit { putString(stampKey, index.updated); putString(K_REGION, reg.id) }
            result = null
            loadTranslations()
        } catch (e: Exception) {
            updateFailed = true
        } finally {
            updating = false
        }
    }

    fun refresh() {
        viewModelScope.launch { refreshPrices() }
    }

    /** Переводы названий для текущего региона и языка: скачивает, если на сервере новее, иначе из кэша. */
    private suspend fun loadTranslations() {
        loadImages()
        val id = region
        if (id == null) {
            engine.loadTranslations(null)
            refreshCartTitles()
            return
        }
        // на иврите переводить нечего, но значки ИИ лежат в файлах переводов — берём их из английского
        val trLang = if (lang == "he") "en" else lang
        val file = prices.cachedTr(id, trLang)
        val key = "$K_TR$id.$trLang"
        val upd = indexUpdated
        val tr = regions.firstOrNull { it.id == id }?.tr?.get(trLang)
        if (upd != null && tr != null && (prefs.getString(key, null) != tr.stamp(upd) || !file.exists())) {
            runCatching { prices.downloadTr(tr, id, trLang) }.onSuccess { prefs.edit { putString(key, tr.stamp(upd)) } }
        }
        runCatching { engine.loadTranslations(if (file.exists()) file else null, iconsOnly = lang == "he") }
        refreshCartTitles()
    }

    /** Фото товаров региона: скачивает, если на сервере новее, иначе из кэша. */
    private suspend fun loadImages() {
        val id = region ?: run { runCatching { engine.loadImages(null) }; return }
        val file = prices.cachedImg(id)
        val key = "$K_TR$id.img"
        val upd = indexUpdated
        val img = regions.firstOrNull { it.id == id }?.img
        if (upd != null && img != null && (prefs.getString(key, null) != img.stamp(upd) || !file.exists())) {
            runCatching { prices.downloadTr(img, id, "img") }.onSuccess { prefs.edit { putString(key, img.stamp(upd)) } }
        }
        runCatching { engine.loadImages(if (file.exists()) file else null) }
    }

    /** Названия, значки и фото в списке покупок — на текущем языке. */
    private suspend fun refreshCartTitles() {
        cart = cart.map { line ->
            val p = engine.product(line.code)
            when {
                p != null -> line.copy(tr = p.t, icon = p.i, img = p.img, sim = p.sim, size = p.q)
                lang == "he" -> line.copy(tr = null)
                else -> line
            }
        }
        save()
    }

    private suspend fun reloadStrings() {
        s = engine.strings(lang)
        save()
    }

    /** Текст интерфейса по ключу из i18n.js; {n} и {d} заменяются на значение. */
    fun t(key: String, value: Any? = null): String {
        var x = s[key] ?: key
        if (value != null) x = x.replace("{n}", value.toString()).replace("{d}", value.toString())
        return x
    }

    fun changeLang(l: String) {
        if (l == lang) return
        lang = l
        save()
        viewModelScope.launch { reloadStrings(); loadTranslations() }
    }

    fun changeKosher(on: Boolean) {
        if (on == kosherOnly) return
        kosherOnly = on
        prefs.edit { putBoolean("kosherOnly", on) }
        result = null
        viewModelScope.launch { engine.setKosher(on) }
    }

    // список

    suspend fun search(q: String): List<Product> {
        val qq = q.trim()
        return if (qq.isEmpty()) emptyList() else engine.search(qq)
    }

    fun add(p: Product, query: String) {
        if (cart.any { it.code == p.b }) return
        cart = cart + CartLine(p.b, p.n, p.q, query, tr = p.t, icon = p.i, img = p.img, sim = p.sim)
        save()
    }

    fun remove(line: CartLine) { cart = cart.filter { it.code != line.code }; save() }
    fun setQty(line: CartLine, qty: Int) = update(line) { it.copy(qty = qty.coerceIn(1, 20)) }
    fun toggleBrand(line: CartLine) = update(line) { it.copy(anyBrand = !it.anyBrand) }
    private fun update(line: CartLine, f: (CartLine) -> CartLine) {
        cart = cart.map { if (it.code == line.code) f(it) else it }
        save()
    }

    fun changeSettings(new: TripSettings) { settings = new; save() }

    fun pickCity(c: City) {
        home = Coordinate(c.lat, c.lon); cityId = c.id; locate = Locate.Idle; save()
        refresh()
    }

    fun locateMe() {
        viewModelScope.launch {
            locate = Locate.Busy
            val c = currentLocation(getApplication())
            if (c != null) {
                home = Coordinate(c.latitude, c.longitude)
                cityId = null; locate = Locate.Ok; save()
                refreshPrices()
            } else {
                locate = Locate.Failed
            }
        }
    }

    fun locateFailed() { locate = Locate.Failed }

    // расчёт и переходы

    suspend fun find() {
        unavailable = emptySet(); choice = Choice.Rec
        solve()
        path = listOf(Screen.Result)
    }

    private suspend fun solve() {
        result = runCatching { engine.solve(cart, home, settings, unavailable) }.getOrNull()
    }

    /** «Нет в наличии» / «Вернуть»: пересчитать без этой позиции в этом магазине. */
    fun toggleUnavailable(storeId: String, key: String) {
        val k = "$storeId|$key"
        unavailable = if (k in unavailable) unavailable - k else unavailable + k
        choice = Choice.Rec
        viewModelScope.launch {
            solve()
            path = listOf(Screen.Result)     // как в iOS: показываем пересчитанную рекомендацию
        }
    }

    fun go(c: Choice) {
        choice = c
        path = path + Screen.Go
    }

    fun back() {
        path = path.dropLast(1)
    }

    // сохранение

    private fun save() {
        prefs.edit {
            putString(K_LANG, lang)
            putString("cart", J.encodeToString(cart))
            putString("settings", J.encodeToString(settings))
            putString("home", J.encodeToString(home))
            if (cityId != null) putString("cityId", cityId) else remove("cityId")
        }
    }

    private fun restore() {
        prefs.getString(K_LANG, null)?.let { lang = it }
        prefs.getString("cart", null)?.let { x -> runCatching { J.decodeFromString<List<CartLine>>(x) }.onSuccess { cart = it } }
        prefs.getString("settings", null)?.let { x -> runCatching { J.decodeFromString<TripSettings>(x) }.onSuccess { settings = it } }
        prefs.getString("home", null)?.let { x -> runCatching { J.decodeFromString<Coordinate>(x) }.onSuccess { home = it } }
        if (prefs.contains("cityId") || prefs.contains("home")) cityId = prefs.getString("cityId", null)
    }

    private companion object {
        const val K_LANG = "lang"
        const val K_REGION = "priceRegion"
        const val K_STAMP = "priceUpdated."
        const val K_TR = "trUpdated."
    }
}
