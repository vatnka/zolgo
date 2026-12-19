import SwiftUI

/// «Поехали»: остановки по порядку, товары в каждой, кнопка Waze, «Нет в наличии».
struct GoScreen: View {
    @Environment(AppState.self) private var app
    @Environment(\.openURL) private var openURL

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                if let plan = app.chosenPlan {
                    let stops = plan.stores.sorted { $0.km < $1.km }
                    ForEach(Array(stops.enumerated()), id: \.element.id) { n, st in stopCard(n + 1, st) }
                    if stops.count > 1 {
                        Button {
                            if let u = googleMapsURL(stops) { openURL(u) }
                        } label: {
                            Label(app.t("gm"), systemImage: "map").frame(maxWidth: .infinity, minHeight: 44)
                        }
                        .buttonStyle(.bordered)
                    }
                }
            }
            .padding(16)
        }
        .background(Theme.bg)
        .navigationTitle(app.t("go"))
        .navigationBarTitleDisplayMode(.inline)
    }

    private func stopCard(_ n: Int, _ st: PlanStore) -> some View {
        Card {
            Tag(text: app.t("stop", n))
            Text(st.name).font(.title3.bold()).foregroundStyle(Theme.ink)
            Text([st.subtitle, st.approx ? app.t("approx") : "", app.t("km", String(format: "%.1f", st.km)), app.t("min", Int(st.min.rounded()))]
                .filter { !$0.isEmpty }.joined(separator: " · "))
                .font(.subheadline).foregroundStyle(.secondary)
            VStack(spacing: 0) {
                ForEach(st.lines, id: \.key) { ln in
                    let gone = app.unavailable.contains(st.id + "|" + ln.key)
                    HStack {
                        ProductLabel(name: ln.name, translated: ln.t, icon: ln.i, img: ln.img, sim: ln.sim,
                                     detail: Theme.money(ln.price, 2) + (ln.qty > 1 ? " ×\(ln.qty)" : ""), strike: gone)
                        Spacer()
                        Button(gone ? app.t("undo") : app.t("no")) {
                            Task { await app.toggleUnavailable(storeId: st.id, key: ln.key) }
                        }
                        .font(.footnote)
                        .buttonStyle(.borderless)
                    }
                    .padding(.vertical, 6)
                    Divider()
                }
            }
            Button {
                if let u = wazeURL(st) { openURL(u) }
            } label: {
                Label(app.t("waze"), systemImage: "car.fill").frame(maxWidth: .infinity, minHeight: 44)
            }
            .buttonStyle(.borderedProminent)
        }
    }

    /// Точные координаты — по ним; приблизительные — поиск по названию и адресу (как в веб-версии).
    private func wazeURL(_ st: PlanStore) -> URL? {
        var c = URLComponents(string: "https://waze.com/ul")!
        if st.approx {
            c.queryItems = [.init(name: "q", value: [st.name, st.address, st.city].filter { !$0.isEmpty }.joined(separator: " ")),
                            .init(name: "navigate", value: "yes")]
        } else {
            c.queryItems = [.init(name: "ll", value: "\(st.lat),\(st.lon)"), .init(name: "navigate", value: "yes")]
        }
        return c.url
    }

    private func googleMapsURL(_ stops: [PlanStore]) -> URL? {
        let pts = stops.map { "\($0.lat),\($0.lon)" }
        var c = URLComponents(string: "https://www.google.com/maps/dir/")!
        c.queryItems = [.init(name: "api", value: "1"), .init(name: "travelmode", value: "driving"),
                        .init(name: "destination", value: pts.last), .init(name: "waypoints", value: pts.dropLast().joined(separator: "|"))]
        return c.url
    }
}
