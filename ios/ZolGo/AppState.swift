import Foundation
import Observation
import Security
import SwiftUI

enum Route: Hashable { case result, go }
enum Choice { case rec, alt }
enum LocateState { case idle, busy, ok, failed }

@Observable
@MainActor
final class AppState {
    // тексты и справочники (из i18n.js)
    var lang: String = "he" { didSet { if oldValue != lang { Task { await reloadStrings(); await loadTranslations() } } } }
    /// Только кашерные сети (выбор на главном экране). Сохраняется; при смене старая рекомендация сбрасывается.
    var kosherOnly = UserDefaults.standard.bool(forKey: "kosherOnly") {
        didSet {
            guard oldValue != kosherOnly else { return }
            UserDefaults.standard.set(kosherOnly, forKey: "kosherOnly")
            result = nil
            Task { await Engine.shared.setKosher(kosherOnly) }
        }
    }
    private(set) var s: [String: String] = [:]
    private(set) var languages: [Language] = []
    private(set) var cities: [City] = []
    var isRTL: Bool { languages.first { $0.id == lang }?.rtl ?? (lang == "he" || lang == "ar") }

    // данные цен: регион, загруженный в движок, и обновление с GitHub Pages
    private(set) var info: DataInfo?
    private(set) var loadError = false
    private(set) var regions: [RegionInfo] = []
    private(set) var region: String?
    private(set) var updating = false
    private(set) var updateFailed = false
    private var indexUpdated: String?
    var regionName: String? { region.flatMap { id in regions.first { $0.id == id }?.name(lang) } }
    /// Дом дальше границы загруженного региона: район не охвачен, показан ближайший.
    var outOfArea: Bool {
        guard let id = region, let r = regions.first(where: { $0.id == id }) else { return false }
        return PriceUpdater.dist(r, home) > r.radiusKm + 5
    }

    // список и настройки (сохраняются между запусками)
    var cart: [CartLine] = []
    var settings = TripSettings()
    var home = Coordinate(lat: 32.0853, lon: 34.7818)
    var cityId: String? = "tlv"
    var locate: LocateState = .idle

    // результат
    var path: [Route] = []
    private(set) var result: SolveResult?
    var choice: Choice = .rec
    var unavailable: Set<String> = []
    var chosenPlan: Plan? { choice == .alt ? (result?.alt ?? result?.rec) : result?.rec }

    /// Лист первого запуска: что умеет приложение и где вы.
    var showWelcome = false
    func finishWelcome() { showWelcome = false; UserDefaults.standard.set(true, forKey: "welcomed") }

    private let location = LocationService()

    // MARK: запуск

    func start() async {
        restore()
        let engine = Engine.shared
        languages = await engine.languages()
        cities = await engine.cities()
        if UserDefaults.standard.string(forKey: Keys.lang) == nil {
            let phone = String((Locale.preferredLanguages.first ?? "he").prefix(2))
            lang = languages.contains { $0.id == phone } ? phone : "he"   // язык телефона, иначе иврит
        }
        await reloadStrings()
        showWelcome = !UserDefaults.standard.bool(forKey: "welcomed") && cart.isEmpty
        await engine.setKosher(kosherOnly)
        // сначала то, что уже есть на телефоне (последний скачанный регион или встроенные цены), потом обновление
        let saved = UserDefaults.standard.string(forKey: Keys.region)
        let cached = saved.map(PriceUpdater.cachedFile)
        if let cached, FileManager.default.fileExists(atPath: cached.path), let i = try? await engine.loadPrices(from: cached) {
            info = i; region = saved
            await loadTranslations()      // из кэша, без сети
        } else {
            do { info = try await engine.loadPrices() } catch { loadError = true }
        }
        await refreshPrices()
    }

    /// Скачивает свежие цены региона, если на сервере новее или регион сменился. Без сети — тихо остаётся на старых.
    func refreshPrices() async {
        guard let base = PriceConfig.baseURL, !updating else { return }
        updating = true; updateFailed = false
        defer { updating = false }
        do {
            let index = try await PriceUpdater.fetchIndex(base)
            regions = index.regions
            indexUpdated = index.updated
            guard let reg = PriceUpdater.region(for: home, cityId: cityId, in: index.regions) else { return }
            let d = UserDefaults.standard
            let stampKey = Keys.stamp + reg.id
            let cached = PriceUpdater.cachedFile(reg.id)
            let fresh = d.string(forKey: stampKey) == index.updated && FileManager.default.fileExists(atPath: cached.path)
            if fresh && region == reg.id { await loadTranslations(); return }
            let file = fresh ? cached : try await PriceUpdater.download(reg, base: base)
            info = try await Engine.shared.loadPrices(from: file)
            region = reg.id; loadError = false
            d.set(index.updated, forKey: stampKey)
            d.set(reg.id, forKey: Keys.region)
            result = nil
            await loadTranslations()
        } catch {
            updateFailed = true
        }
    }

    /// Переводы названий для текущего региона и языка: скачивает, если на сервере новее, иначе берёт из кэша.
    func loadTranslations() async {
        let engine = Engine.shared
        await loadImages()
        guard let id = region else {
            await engine.loadTranslations(nil)
            await refreshCartTitles()
            return
        }
        // на иврите переводить нечего, но значки ИИ лежат в файлах переводов — берём их из английского
        let trLang = lang == "he" ? "en" : lang
        let file = PriceUpdater.cachedTr(id, trLang)
        let key = Keys.trStamp + id + "." + trLang
        let d = UserDefaults.standard
        if let base = PriceConfig.baseURL, let upd = indexUpdated,
           let tr = regions.first(where: { $0.id == id })?.tr?[trLang],
           d.string(forKey: key) != tr.stamp(upd) || !FileManager.default.fileExists(atPath: file.path),
           (try? await PriceUpdater.downloadTr(tr, region: id, lang: trLang, base: base)) != nil {
            d.set(tr.stamp(upd), forKey: key)
        }
        await engine.loadTranslations(FileManager.default.fileExists(atPath: file.path) ? file : nil, iconsOnly: lang == "he")
        await refreshCartTitles()
    }

    /// Фото товаров региона: скачивает, если на сервере новее, иначе из кэша.
    private func loadImages() async {
        guard let id = region else { await Engine.shared.loadImages(nil); return }
        let file = PriceUpdater.cachedImg(id)
        let key = Keys.trStamp + id + ".img", d = UserDefaults.standard
        if let base = PriceConfig.baseURL, let upd = indexUpdated,
           let img = regions.first(where: { $0.id == id })?.img,
           d.string(forKey: key) != img.stamp(upd) || !FileManager.default.fileExists(atPath: file.path),
           (try? await PriceUpdater.downloadTr(img, region: id, lang: "img", base: base)) != nil {
            d.set(img.stamp(upd), forKey: key)
        }
        await Engine.shared.loadImages(FileManager.default.fileExists(atPath: file.path) ? file : nil)
    }

    /// Названия, значки и фото в списке покупок — на текущем языке.
    private func refreshCartTitles() async {
        for i in cart.indices {
            if let p = await Engine.shared.product(cart[i].code) {
                cart[i].tr = p.t; cart[i].icon = p.i; cart[i].img = p.img; cart[i].sim = p.sim; cart[i].size = p.q
            } else if lang == "he" {
                cart[i].tr = nil
            }
        }
        save()
    }

    private func reloadStrings() async {
        s = await Engine.shared.strings(lang)
        save()
    }

    /// Текст интерфейса по ключу из i18n.js; {n} и {d} заменяются на значение.
    func t(_ key: String, _ value: CustomStringConvertible? = nil) -> String {
        var x = s[key] ?? key
        if let v = value { x = x.replacingOccurrences(of: "{n}", with: v.description).replacingOccurrences(of: "{d}", with: v.description) }
        return x
    }

    // MARK: список

    func search(_ q: String) async -> [Product] {
        let q = q.trimmingCharacters(in: .whitespaces)
        guard !q.isEmpty else { return [] }
        return await Engine.shared.search(q)
    }

    func add(_ p: Product, query: String) {
        guard !cart.contains(where: { $0.code == p.b }) else { return }
        cart.append(CartLine(code: p.b, name: p.n, size: p.q, query: query, tr: p.t, icon: p.i, img: p.img, sim: p.sim))
        save()
    }
    func remove(_ line: CartLine) { cart.removeAll { $0.code == line.code }; save() }
    func setQty(_ line: CartLine, _ qty: Int) { update(line) { $0.qty = min(20, max(1, qty)) } }
    func toggleBrand(_ line: CartLine) { update(line) { $0.anyBrand.toggle() } }
    private func update(_ line: CartLine, _ f: (inout CartLine) -> Void) {
        guard let i = cart.firstIndex(where: { $0.code == line.code }) else { return }
        f(&cart[i]); save()
    }

    func setSettings(_ new: TripSettings) { settings = new; save() }

    func pickCity(_ c: City) {
        home = Coordinate(lat: c.lat, lon: c.lon); cityId = c.id; locate = .idle; save()
        Task { await refreshPrices() }
    }

    func locateMe() async {
        locate = .busy
        if let c = await location.current() {
            home = Coordinate(lat: c.coordinate.latitude, lon: c.coordinate.longitude)
            cityId = nil; locate = .ok; save()
            await refreshPrices()
        } else {
            locate = .failed
        }
    }

    // MARK: расчёт

    func find() async {
        unavailable = []; choice = .rec
        await solve()
        path = [.result]
    }

    func solve() async {
        result = try? await Engine.shared.solve(cart: cart, home: home, settings: settings, unavailable: unavailable)
    }

    /// «Нет в наличии» / «Вернуть»: пересчитать без этой позиции в этом магазине.
    func toggleUnavailable(storeId: String, key: String) async {
        let k = storeId + "|" + key
        if unavailable.contains(k) { unavailable.remove(k) } else { unavailable.insert(k) }
        choice = .rec
        await solve()
        path = [.result]
    }

    // MARK: сохранение

    private enum Keys {
        static let lang = "lang", cart = "cart", settings = "settings", home = "home", city = "cityId"
        static let region = "priceRegion", stamp = "priceUpdated.", trStamp = "trUpdated."
    }

    private func save() {
        let d = UserDefaults.standard, e = JSONEncoder()
        d.set(lang, forKey: Keys.lang)
        d.set(try? e.encode(cart), forKey: Keys.cart)
        d.set(try? e.encode(settings), forKey: Keys.settings)
        d.set(try? e.encode(home), forKey: Keys.home)
        d.set(cityId, forKey: Keys.city)
    }

    private func restore() {
        let d = UserDefaults.standard, dec = JSONDecoder()
        // ИИ из приложения убран: стираем его старые настройки и ключи, если они остались
        if d.object(forKey: "aiConfig") != nil {
            d.removeObject(forKey: "aiConfig")
            SecItemDelete([kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: "app.zolgo.ai"] as CFDictionary)
        }
        if let l = d.string(forKey: Keys.lang) { lang = l }
        if let x = d.data(forKey: Keys.cart), let v = try? dec.decode([CartLine].self, from: x) { cart = v }
        if let x = d.data(forKey: Keys.settings), let v = try? dec.decode(TripSettings.self, from: x) { settings = v }
        if let x = d.data(forKey: Keys.home), let v = try? dec.decode(Coordinate.self, from: x) { home = v }
        if d.object(forKey: Keys.city) != nil || d.data(forKey: Keys.home) != nil { cityId = d.string(forKey: Keys.city) }
    }
}
