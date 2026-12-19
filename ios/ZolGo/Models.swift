import Foundation

struct Coordinate: Codable, Hashable {
    var lat: Double
    var lon: Double
}

struct DataInfo: Codable {
    let demo: Bool
    let updated: String
    let chains: [String]
    let nItems: Int
    let nStores: Int
}

/// Товар из поиска (q — размер упаковки, min — самая низкая цена среди магазинов).
struct Product: Codable, Hashable, Identifiable {
    let b: String
    let n: String
    let q: String
    let min: Double
    let t: String?      // название на языке интерфейса (если уже переведено)
    let i: String?      // значок категории
    let img: String?    // фото (Open Food Facts)
    let sim: Bool?      // фото похожего товара, а не этого
    var id: String { b }
}

struct CartLine: Codable, Hashable, Identifiable {
    var code: String
    var name: String
    var size: String
    var query: String
    var anyBrand: Bool = true
    var qty: Int = 1
    var tr: String? = nil
    var icon: String? = nil
    var img: String? = nil
    var sim: Bool? = nil
    var aiName: String? = nil   // название от ИИ — пока у товара нет перевода
    var aiLang: String? = nil
    var id: String { code }
}

enum Car: String, Codable, CaseIterable { case petrol, hybrid, ev }
enum TimeValue: Int, Codable, CaseIterable { case low = 0, med = 1, high = 2 }

struct TripSettings: Codable, Hashable {
    var radiusKm: Double = 7
    var car: Car = .petrol
    var timeValue: TimeValue = .med
}

// MARK: результат расчёта (то, что отдаёт bridge.js)

struct PlanLine: Codable, Hashable {
    let key: String
    let name: String
    let t: String?
    let i: String?
    let img: String?
    let sim: Bool?
    let size: String
    let price: Double
    let qty: Int
    let cost: Double
}

struct PlanStore: Codable, Hashable, Identifiable {
    let id: String
    let name: String
    let chain: String
    let city: String
    let address: String
    let lat: Double
    let lon: Double
    let approx: Bool
    let km: Double
    let min: Double
    let sum: Double
    let lines: [PlanLine]

    /// Подпись под названием: сеть и город (город не повторяем, если он уже в названии).
    var subtitle: String {
        [chain, name.contains(city) ? "" : city].filter { !$0.isEmpty }.joined(separator: " · ")
    }
}

struct Plan: Codable, Hashable {
    let basket: Double
    let travel: Double
    let km: Double
    let min: Double
    let total: Double
    let missing: [String]
    let stores: [PlanStore]
}

struct SolveResult: Codable {
    let empty: Bool
    let rec: Plan?
    let alt: Plan?
    let savings: Double?
    let altLacks: Int
}

struct Language: Codable, Hashable, Identifiable {
    let id: String
    let n: String
    let rtl: Bool
}

struct City: Codable, Hashable, Identifiable {
    let id: String
    let lat: Double
    let lon: Double
    let n: [String: String]
    func name(_ lang: String) -> String { n[lang] ?? n["en"] ?? id }
}

/// Предложение ИИ: что он назвал, какой товар нашёлся в магазинах, отмечен ли для добавления.
struct AIProposal: Identifiable, Hashable {
    let id = UUID()
    let item: AIItem
    let product: Product?
    var pick: Bool
}
