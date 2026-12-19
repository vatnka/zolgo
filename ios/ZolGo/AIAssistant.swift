import Foundation
import Security
#if canImport(FoundationModels)
import FoundationModels
#endif

/// Какой ИИ составляет список: встроенный в iPhone (Apple) или любой по своему ключу.
enum AIKind: String, Codable, CaseIterable, Identifiable {
    case apple, gemini, claude, openai, custom
    var id: String { rawValue }
    var needsKey: Bool { self != .apple }
    var title: String {
        switch self {
        case .apple: "Apple"
        case .gemini: "Gemini"
        case .claude: "Claude"
        case .openai: "OpenAI (GPT)"
        case .custom: "OpenAI API"
        }
    }
    /// Адрес по умолчанию (OpenAI-совместимый /chat/completions); у Claude свой API.
    var defaultURL: String {
        switch self {
        case .gemini: "https://generativelanguage.googleapis.com/v1beta/openai"
        case .openai: "https://api.openai.com/v1"
        case .claude: "https://api.anthropic.com/v1"
        default: ""
        }
    }
    var defaultModel: String {
        switch self {
        case .gemini: "gemini-3.8-flash"
        case .claude: "claude-opus-5-5"
        default: ""
        }
    }
}

struct AIConfig: Codable, Equatable {
    // Apple Intelligence есть не во всех странах (в Израиле нет) — тогда по умолчанию Gemini
    var kind: AIKind = AIAssistant.appleAvailable ? .apple : .gemini
    var model: String = ""
    var url: String = ""
    var modelOrDefault: String { model.trimmingCharacters(in: .whitespaces).isEmpty ? kind.defaultModel : model.trimmingCharacters(in: .whitespaces) }
    var urlOrDefault: String {
        let u = url.trimmingCharacters(in: .whitespaces)
        return (u.isEmpty ? kind.defaultURL : u).trimmingCharacters(in: CharacterSet(charactersIn: "/"))
    }
}

/// Что ИИ предложил купить: поисковое слово на иврите (как пишут в магазинах), название для человека, количество.
struct AIItem: Codable, Hashable {
    let q: String
    let name: String?
    let qty: Int?
}

enum AIError: LocalizedError {
    case appleUnavailable, noKey, noModel, bad(String)
    var errorDescription: String? {
        switch self {
        case .appleUnavailable: "aiAppleNo"
        case .noKey: "aiNoKey"
        case .noModel: "aiNoModel"
        case .bad(let s): s
        }
    }
}

/// Ключи API — только в связке ключей этого телефона (не в настройках и не в резервной копии на другие устройства).
enum KeyStore {
    private static func query(_ kind: AIKind) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: "app.zolgo.ai",
         kSecAttrAccount as String: kind.rawValue]
    }
    static func get(_ kind: AIKind) -> String {
        var q = query(kind)
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        var out: AnyObject?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess, let d = out as? Data else { return "" }
        return String(data: d, encoding: .utf8) ?? ""
    }
    static func set(_ kind: AIKind, _ value: String) {
        SecItemDelete(query(kind) as CFDictionary)
        let v = value.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !v.isEmpty else { return }
        var q = query(kind)
        q[kSecValueData as String] = Data(v.utf8)
        q[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        SecItemAdd(q as CFDictionary, nil)
    }
}

enum AIAssistant {
    static func instructions(lang: String) -> String {
        """
        You help people in Israel build a supermarket shopping list. The user writes in any language: \
        a dish, an occasion, a list, or a vague wish. Reply with JSON only, no other text:
        {"items":[{"q":"...","name":"...","qty":1}]}
        - q: the product as it is named on Israeli supermarket shelves, in Hebrew, 1–3 words, \
        no brand unless the user named one (examples: "חלב 3%", "תפוח אדמה", "שמנת חמוצה", "בצל", "פסטה").
        - name: the same product in the language with code "\(lang)".
        - qty: how many packages or units to buy (1 if unsure).
        Only foods and household goods. At most 25 items. Skip things people already have at home \
        (salt, water) unless asked.
        """
    }

    static var appleAvailable: Bool {
        #if canImport(FoundationModels)
        if #available(iOS 26.0, *) {
            if case .available = SystemLanguageModel.default.availability { return true }
        }
        #endif
        return false
    }

    static func suggest(_ text: String, lang: String, config: AIConfig) async throws -> [AIItem] {
        let sys = instructions(lang: lang)
        let raw: String
        switch config.kind {
        case .apple: raw = try await apple(sys, text)
        case .claude: raw = try await claude(sys, text, config)
        default: raw = try await openAI(sys, text, config)
        }
        return try parse(raw)
    }

    static func parse(_ raw: String) throws -> [AIItem] {
        struct Out: Decodable { let items: [AIItem] }
        guard let a = raw.firstIndex(of: "{"), let b = raw.lastIndex(of: "}"), a < b,
              let out = try? JSONDecoder().decode(Out.self, from: Data(raw[a...b].utf8)) else {
            throw AIError.bad(String(raw.prefix(160)))
        }
        return out.items.filter { !$0.q.trimmingCharacters(in: .whitespaces).isEmpty }.prefix(25).map { $0 }
    }

    // MARK: Apple (на самом телефоне)

    private static func apple(_ sys: String, _ text: String) async throws -> String {
        #if canImport(FoundationModels)
        if #available(iOS 26.0, *), appleAvailable {
            let session = LanguageModelSession(instructions: sys)
            return try await session.respond(to: text).content
        }
        #endif
        throw AIError.appleUnavailable
    }

    // MARK: по ключу

    private static func key(_ config: AIConfig) throws -> String {
        let k = KeyStore.get(config.kind)
        if k.isEmpty && !config.urlOrDefault.contains("localhost") { throw AIError.noKey }
        return k
    }

    private static func post(_ url: String, _ headers: [String: String], _ body: [String: Any]) async throws -> (Int, [String: Any]) {
        guard let u = URL(string: url) else { throw AIError.bad("URL") }
        var req = URLRequest(url: u, timeoutInterval: 90)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "content-type")
        headers.forEach { req.setValue($0.value, forHTTPHeaderField: $0.key) }
        req.httpBody = try JSONSerialization.data(withJSONObject: body)
        let (data, resp) = try await URLSession.shared.data(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? 0
        let json = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] ?? [:]
        if code >= 400, code != 400 || json.isEmpty {
            let msg = ((json["error"] as? [String: Any])?["message"] as? String) ?? String(data: data.prefix(200), encoding: .utf8) ?? ""
            throw AIError.bad("HTTP \(code) \(msg)")
        }
        return (code, json)
    }

    /// Любой OpenAI-совместимый сервис: GPT, Gemini, Mistral, OpenRouter, Ollama…
    private static func openAI(_ sys: String, _ text: String, _ c: AIConfig) async throws -> String {
        let model = c.modelOrDefault
        guard !model.isEmpty, !c.urlOrDefault.isEmpty else { throw AIError.noModel }
        let k = try key(c)
        var body: [String: Any] = ["model": model,
                                   "messages": [["role": "system", "content": sys], ["role": "user", "content": text]],
                                   "response_format": ["type": "json_object"]]
        let h = k.isEmpty ? [:] : ["Authorization": "Bearer \(k)"]
        var (code, json) = try await post(c.urlOrDefault + "/chat/completions", h, body)
        if code == 400 {                                   // не все сервисы знают response_format
            body.removeValue(forKey: "response_format")
            (code, json) = try await post(c.urlOrDefault + "/chat/completions", h, body)
            if code == 400 { throw AIError.bad("HTTP 400 " + (((json["error"] as? [String: Any])?["message"] as? String) ?? "")) }
        }
        let msg = ((json["choices"] as? [[String: Any]])?.first?["message"] as? [String: Any])?["content"] as? String
        guard let msg else { throw AIError.bad("empty") }
        return msg
    }

    /// Claude: Messages API, ответ строго по JSON-схеме.
    private static func claude(_ sys: String, _ text: String, _ c: AIConfig) async throws -> String {
        let k = try key(c)
        let item: [String: Any] = ["type": "object", "additionalProperties": false, "required": ["q", "name", "qty"],
                                   "properties": ["q": ["type": "string"], "name": ["type": "string"], "qty": ["type": "integer"]]]
        let schema: [String: Any] = ["type": "object", "additionalProperties": false, "required": ["items"],
                                     "properties": ["items": ["type": "array", "items": item]]]
        let body: [String: Any] = ["model": c.modelOrDefault, "max_tokens": 4000, "system": sys,
                                   "messages": [["role": "user", "content": text]],
                                   "output_config": ["effort": "low", "format": ["type": "json_schema", "schema": schema]],
                                   "fallbacks": "default"]
        let (code, json) = try await post(c.urlOrDefault + "/messages",
                                          ["x-api-key": k, "anthropic-version": "2023-06-01",
                                           "anthropic-beta": "server-side-fallback-2026-07-01"], body)
        if code == 400 { throw AIError.bad("HTTP 400 " + (((json["error"] as? [String: Any])?["message"] as? String) ?? "")) }
        if json["stop_reason"] as? String == "refusal" { throw AIError.bad("refusal") }
        let texts = (json["content"] as? [[String: Any]] ?? []).filter { $0["type"] as? String == "text" }.compactMap { $0["text"] as? String }
        guard !texts.isEmpty else { throw AIError.bad("empty") }
        return texts.joined()
    }
}
