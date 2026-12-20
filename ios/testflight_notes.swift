#!/usr/bin/env swift
// ZolGo: вписывает «Что тестировать» в сборку TestFlight через App Store Connect API.
//
//   swift ios/testflight_notes.swift            # последняя сборка
//   swift ios/testflight_notes.swift 6          # сборка 6
//
// Текст берётся из ios/testflight/whats_new.<язык>.txt (ru, he, en ...): по файлу на язык.
// Ключ: ~/.appstoreconnect/private_keys/AuthKey_<KeyID>.p8, настройки (не секретные) в ~/.appstoreconnect/zolgo.json:
//   {"issuerId": "…", "keyId": "…"}
// Сборка появляется в API через несколько минут после загрузки — скрипт ждёт её до 30 минут.
import CryptoKit
import Foundation

let bundleId = "app.zolgo.ios"
let home = FileManager.default.homeDirectoryForCurrentUser
let here = URL(fileURLWithPath: CommandLine.arguments[0]).deletingLastPathComponent()

func die(_ s: String) -> Never { FileHandle.standardError.write((s + "\n").data(using: .utf8)!); exit(1) }

struct Conf: Decodable { let issuerId: String; let keyId: String }
guard let cdata = try? Data(contentsOf: home.appendingPathComponent(".appstoreconnect/zolgo.json")),
      let conf = try? JSONDecoder().decode(Conf.self, from: cdata) else { die("нет ~/.appstoreconnect/zolgo.json с issuerId и keyId") }
let keyURL = home.appendingPathComponent(".appstoreconnect/private_keys/AuthKey_\(conf.keyId).p8")
guard let pem = try? String(contentsOf: keyURL, encoding: .utf8),
      let key = try? P256.Signing.PrivateKey(pemRepresentation: pem) else { die("не могу прочитать ключ \(keyURL.path)") }

func b64url(_ d: Data) -> String {
    d.base64EncodedString().replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
}
func token() -> String {
    let now = Int(Date().timeIntervalSince1970)
    let h = try! JSONSerialization.data(withJSONObject: ["alg": "ES256", "kid": conf.keyId, "typ": "JWT"])
    let p = try! JSONSerialization.data(withJSONObject: ["iss": conf.issuerId, "iat": now, "exp": now + 1200, "aud": "appstoreconnect-v1"])
    let msg = b64url(h) + "." + b64url(p)
    let sig = try! key.signature(for: Data(msg.utf8)).rawRepresentation
    return msg + "." + b64url(sig)
}

func api(_ method: String, _ path: String, _ body: [String: Any]? = nil) -> [String: Any] {
    var req = URLRequest(url: URL(string: "https://api.appstoreconnect.apple.com" + path)!)
    req.httpMethod = method
    req.setValue("Bearer " + token(), forHTTPHeaderField: "Authorization")
    if let body {
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try! JSONSerialization.data(withJSONObject: body)
    }
    var out: (Data?, URLResponse?, Error?)
    let sem = DispatchSemaphore(value: 0)
    URLSession.shared.dataTask(with: req) { out = ($0, $1, $2); sem.signal() }.resume()
    sem.wait()
    let code = (out.1 as? HTTPURLResponse)?.statusCode ?? 0
    let text = out.0.flatMap { String(data: $0, encoding: .utf8) } ?? "\(out.2.map { "\($0)" } ?? "")"
    guard (200..<300).contains(code) else { die("App Store Connect: \(method) \(path) -> \(code)\n\(text.prefix(600))") }
    guard let d = out.0, !d.isEmpty else { return [:] }
    return (try? JSONSerialization.jsonObject(with: d)) as? [String: Any] ?? [:]
}
func items(_ r: [String: Any]) -> [[String: Any]] { r["data"] as? [[String: Any]] ?? [] }
func attr(_ x: [String: Any], _ k: String) -> String? { (x["attributes"] as? [String: Any])?[k] as? String }

// тексты по языкам
let dir = here.appendingPathComponent("testflight")
var notes: [String: String] = [:]
for f in (try? FileManager.default.contentsOfDirectory(atPath: dir.path)) ?? [] where f.hasPrefix("whats_new.") && f.hasSuffix(".txt") {
    let lang = String(f.dropFirst("whats_new.".count).dropLast(".txt".count))
    if let t = try? String(contentsOf: dir.appendingPathComponent(f), encoding: .utf8) {
        notes[lang] = t.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
guard !notes.isEmpty else { die("нет файлов \(dir.path)/whats_new.<язык>.txt") }

guard let app = items(api("GET", "/v1/apps?filter[bundleId]=\(bundleId)")).first, let appId = app["id"] as? String else { die("приложение \(bundleId) не найдено") }
let wanted = CommandLine.arguments.dropFirst().first
var build: [String: Any]? = nil
for i in 0..<60 {
    var q = "/v1/builds?filter[app]=\(appId)&sort=-uploadedDate&limit=1"
    if let wanted { q += "&filter[version]=\(wanted)" }
    build = items(api("GET", q)).first
    if let b = build, attr(b, "processingState") != "PROCESSING" { break }
    if i == 0 { print("жду, пока Apple обработает сборку…") }
    Thread.sleep(forTimeInterval: 30)
}
guard let build, let buildId = build["id"] as? String else { die("сборка \(wanted ?? "") не найдена") }
print("сборка \(attr(build, "version") ?? "?") (\(attr(build, "processingState") ?? "?"))")

var done = Set<String>()
for loc in items(api("GET", "/v1/builds/\(buildId)/betaBuildLocalizations")) {
    guard let id = loc["id"] as? String, let locale = attr(loc, "locale") else { continue }
    let lang = String(locale.prefix(2))
    guard let text = notes[locale] ?? notes[lang] else { continue }
    _ = api("PATCH", "/v1/betaBuildLocalizations/\(id)",
            ["data": ["type": "betaBuildLocalizations", "id": id, "attributes": ["whatsNew": text]]])
    done.insert(lang); print("  \(locale): вписано")
}
for (lang, text) in notes.sorted(by: { $0.key < $1.key }) where !done.contains(String(lang.prefix(2))) {
    _ = api("POST", "/v1/betaBuildLocalizations",
            ["data": ["type": "betaBuildLocalizations", "attributes": ["locale": lang, "whatsNew": text],
                      "relationships": ["build": ["data": ["type": "builds", "id": buildId]]]]])
    print("  \(lang): добавлено")
}
print("Готово.")
