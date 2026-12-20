import Foundation
import JavaScriptCore

/// Общая логика ZolGo (engine.js + i18n.js из веб-версии), выполняемая в JavaScriptCore.
/// Все обращения идут через один actor, поэтому JSContext никогда не используется из двух потоков сразу.
actor Engine {
    static let shared = Engine()

    private let ctx: JSContext
    private let bridge: JSValue
    private let decoder = JSONDecoder()
    private let encoder = JSONEncoder()

    private init() {
        ctx = JSContext()!
        ctx.exceptionHandler = { _, exc in
            print("ZolGo JS error:", exc?.toString() ?? "?")
        }
        ctx.evaluateScript("var window = this;")
        for name in ["i18n", "categories", "engine", "bridge"] {
            guard let url = Bundle.main.url(forResource: name, withExtension: "js"),
                  let src = try? String(contentsOf: url, encoding: .utf8) else {
                fatalError("В приложении нет \(name).js: запустите ios/sync_web.sh")
            }
            ctx.evaluateScript(src, withSourceURL: url)
        }
        bridge = ctx.objectForKeyedSubscript("ZB")
    }

    private func call(_ fn: String, _ args: [Any] = []) -> String {
        bridge.invokeMethod(fn, withArguments: args)?.toString() ?? "null"
    }
    private func decode<T: Decodable>(_ type: T.Type, _ json: String) throws -> T {
        try decoder.decode(T.self, from: Data(json.utf8))
    }

    // MARK: данные

    /// Загружает цены из файла (скачанный регион); без файла — встроенные при сборке (ios/sync_web.sh).
    func loadPrices(from file: URL? = nil) throws -> DataInfo {
        let url = file ?? Bundle.main.url(forResource: "prices", withExtension: "json")
        guard let url, let text = try? String(contentsOf: url, encoding: .utf8), !text.isEmpty else { throw EngineError.noData }
        return try decode(DataInfo.self, call("load", [text]))
    }

    /// Только кашерные сети: поиск, минимальная цена и рекомендация — по их магазинам.
    func setKosher(_ on: Bool) { _ = call("setKosher", [on]) }

    /// Переводы названий региона на язык интерфейса; nil — показывать как есть (иврит).
    /// iconsOnly: из файла берутся только значки (для интерфейса на иврите).
    func loadTranslations(_ file: URL?, iconsOnly: Bool = false) {
        let text = file.flatMap { try? String(contentsOf: $0, encoding: .utf8) } ?? ""
        _ = call("loadTr", [text, iconsOnly])
    }

    /// Фото товаров региона (штрихкод -> адрес фото); nil — без фото, только значки.
    func loadImages(_ file: URL?) {
        let text = file.flatMap { try? String(contentsOf: $0, encoding: .utf8) } ?? ""
        _ = call("loadImg", [text])
    }

    // MARK: поиск и расчёт

    func search(_ q: String, limit: Int = 30) -> [Product] {
        (try? decode([Product].self, call("search", [q, limit]))) ?? []
    }

    func product(_ code: String) -> Product? {
        try? decode(Product?.self, call("item", [code]))
    }

    func solve(cart: [CartLine], home: Coordinate, settings: TripSettings, unavailable: Set<String>) throws -> SolveResult {
        struct Args: Encodable {
            struct Line: Encodable { let b: String; let n: String; let mode: String; let qty: Int; let query: String }
            struct Sett: Encodable { let radiusKm: Double; let car: String; let ti: Int }
            let cart: [Line]; let home: Coordinate; let settings: Sett; let un: [String]
        }
        let args = Args(cart: cart.map { .init(b: $0.code, n: $0.name, mode: $0.anyBrand ? "any" : "exact", qty: $0.qty, query: $0.query) },
                        home: home,
                        settings: .init(radiusKm: settings.radiusKm, car: settings.car.rawValue, ti: settings.timeValue.rawValue),
                        un: Array(unavailable))
        let json = String(decoding: try encoder.encode(args), as: UTF8.self)
        return try decode(SolveResult.self, call("solve", [json]))
    }

    // MARK: тексты

    func strings(_ lang: String) -> [String: String] {
        (try? decode([String: String].self, call("strings", [lang]))) ?? [:]
    }
    func languages() -> [Language] { (try? decode([Language].self, call("langs"))) ?? [] }
    func cities() -> [City] { (try? decode([City].self, call("cities"))) ?? [] }
}

enum EngineError: Error { case noData }
