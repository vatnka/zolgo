import Foundation

/// Адрес, где GitHub Actions публикует цены (GitHub Pages).
/// Вида https://<имя-пользователя>.github.io/<репозиторий>/ — заполнить после создания репозитория.
/// Пока nil, приложение работает на ценах, встроенных при сборке.
enum PriceConfig {
    static let published: URL? = URL(string: "https://vatnka.github.io/zolgo/")
    /// Для проверки можно подменить адрес: defaults write app.zolgo.ios priceBaseURL http://localhost:8001/
    static var baseURL: URL? {
        if let s = UserDefaults.standard.string(forKey: "priceBaseURL"), let u = URL(string: s) { return u }
        return published
    }
}

struct RegionInfo: Codable, Hashable, Identifiable {
    let id: String
    let n: [String: String]
    let lat: Double
    let lon: Double
    let radiusKm: Double
    let file: String
    let stores: Int
    let items: Int
    let tr: [String: TrFile]?      // переводы названий: язык -> файл
    let img: TrFile?               // фото товаров
    func name(_ lang: String) -> String { n[lang] ?? n["en"] ?? id }
}

struct TrFile: Codable, Hashable {
    let file: String
    let n: Int
    let bytes: Int?
    /// Метка версии файла: меняется, когда файл пересобран с другим содержимым (перевод догнал, фото добавились).
    func stamp(_ updated: String) -> String { "\(updated)|\(n)|\(bytes ?? 0)" }
}

struct PriceIndex: Codable {
    let version: Int
    let updated: String
    let regions: [RegionInfo]
}

/// Скачивает оглавление и файл нужного региона, хранит их в Documents/regions/.
struct PriceUpdater {
    private static var dir: URL {
        FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0].appendingPathComponent("regions", isDirectory: true)
    }
    static func cachedFile(_ region: String) -> URL { dir.appendingPathComponent(region + ".json") }
    static func cachedTr(_ region: String, _ lang: String) -> URL { dir.appendingPathComponent("\(region).\(lang).json") }
    static func cachedImg(_ region: String) -> URL { dir.appendingPathComponent("\(region).img.json") }

    /// Скачивает файл переводов региона в кэш.
    static func downloadTr(_ tr: TrFile, region: String, lang: String, base: URL) async throws -> URL {
        let (data, resp) = try await session.data(from: base.appendingPathComponent(tr.file))
        try check(resp)
        _ = try JSONSerialization.jsonObject(with: data)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let url = lang == "img" ? cachedImg(region) : cachedTr(region, lang)
        try data.write(to: url, options: .atomic)
        return url
    }

    /// Регион для точки: выбранный город с тем же id, иначе ближайший центр региона.
    static func region(for home: Coordinate, cityId: String?, in regions: [RegionInfo]) -> RegionInfo? {
        if let id = cityId, let r = regions.first(where: { $0.id == id }) { return r }
        return regions.min { dist($0, home) - $0.radiusKm < dist($1, home) - $1.radiusKm }
    }

    static func dist(_ r: RegionInfo, _ c: Coordinate) -> Double {
        let t = Double.pi / 180, dLat = (c.lat - r.lat) * t, dLon = (c.lon - r.lon) * t
        let x = sin(dLat / 2) * sin(dLat / 2) + cos(r.lat * t) * cos(c.lat * t) * sin(dLon / 2) * sin(dLon / 2)
        return 2 * 6371 * asin(sqrt(x))
    }

    static func fetchIndex(_ base: URL) async throws -> PriceIndex {
        let (data, resp) = try await session.data(from: base.appendingPathComponent("index.json"))
        try check(resp)
        return try JSONDecoder().decode(PriceIndex.self, from: data)
    }

    /// Скачивает файл региона и атомарно кладёт в кэш. Возвращает путь к нему.
    static func download(_ region: RegionInfo, base: URL) async throws -> URL {
        let (data, resp) = try await session.data(from: base.appendingPathComponent(region.file))
        try check(resp)
        _ = try JSONSerialization.jsonObject(with: data)        // битый файл в кэш не кладём
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let url = cachedFile(region.id)
        try data.write(to: url, options: .atomic)
        return url
    }

    private static let session: URLSession = {
        let c = URLSessionConfiguration.default
        c.requestCachePolicy = .reloadRevalidatingCacheData      // GitHub Pages отдаёт ETag: неизменённое не качаем заново
        c.timeoutIntervalForRequest = 30
        return URLSession(configuration: c)
    }()

    private static func check(_ resp: URLResponse) throws {
        if let h = resp as? HTTPURLResponse, !(200..<300).contains(h.statusCode) { throw URLError(.badServerResponse) }
    }
}
