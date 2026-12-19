import SwiftUI

/// Рекомендация: где покупать, чистая экономия, вариант «проще: один магазин».
struct ResultScreen: View {
    @Environment(AppState.self) private var app

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                if let r = app.result, !r.empty, let rec = r.rec {
                    recCard(r, rec)
                    if let alt = r.alt { altCard(r, rec, alt) }
                } else {
                    Card {
                        Text(app.t("nostores")).bold()
                        Text(app.t("expand")).foregroundStyle(.secondary)
                    }
                }
            }
            .padding(16)
        }
        .background(Theme.bg)
        .navigationTitle(app.t("rec"))
        .navigationBarTitleDisplayMode(.inline)
        .safeAreaInset(edge: .bottom) {
            if let rec = app.result?.rec, !rec.stores.isEmpty {
                Button {
                    app.choice = .rec
                    app.path.append(.go)
                } label: {
                    Text(app.t("go")).bold().frame(maxWidth: .infinity, minHeight: 50)
                }
                .buttonStyle(.borderedProminent)
                .buttonBorderShape(.roundedRectangle(radius: 14))
                .padding(.horizontal, 16).padding(.vertical, 8)
                .background(.bar)
            }
        }
    }

    @ViewBuilder private func recCard(_ r: SolveResult, _ o: Plan) -> some View {
        if o.stores.isEmpty {
            Card {
                Text(app.t("miss")).bold()
                ForEach(o.missing, id: \.self) { Text($0).font(.subheadline) }
                Text(app.t("expand")).font(.footnote).foregroundStyle(.secondary).padding(.top, 4)
            }
        } else {
            fullRecCard(r, o)
        }
    }

    private func fullRecCard(_ r: SolveResult, _ o: Plan) -> some View {
        Card {
            Tag(text: app.t("rec"))
            if let sv = r.savings {
                Text(sv >= 1 ? Theme.money(sv) : "0")
                    .font(.system(size: 44, weight: .bold, design: .rounded))
                    .foregroundStyle(Theme.accent)
                Text(sv >= 1 ? app.t("saveSub") : app.t("none")).foregroundStyle(.secondary)
            } else {
                Text(app.t("split")).foregroundStyle(.secondary).padding(.top, 4)
            }
            Divider().padding(.vertical, 4)
            ForEach(o.stores) { st in StoreBlock(store: st, details: true) }
            Text("\(app.t("basket")) \(Theme.money(o.basket)) · \(app.t("travel")) \(Theme.money(o.travel)) · \(app.t("km", Int(o.km.rounded()))) · \(app.t("min", Int(o.min.rounded())))")
                .font(.footnote).foregroundStyle(.secondary)
            Text(app.t("est")).font(.caption).foregroundStyle(.tertiary)
            if !o.missing.isEmpty {
                Text(app.t("miss")).bold().padding(.top, 6)
                ForEach(o.missing, id: \.self) { Text($0).font(.subheadline) }
            }
        }
    }

    private func altCard(_ r: SolveResult, _ rec: Plan, _ alt: Plan) -> some View {
        Card {
            Text(app.t("simple")).bold()
            Text(r.altLacks > 0 ? app.t("lacks", r.altLacks) : app.t("more", Int((alt.total - rec.total).rounded())))
                .foregroundStyle(.secondary)
            if !alt.missing.isEmpty {
                VStack(alignment: .leading, spacing: 2) {
                    ForEach(alt.missing, id: \.self) { Label($0, systemImage: "xmark.circle").font(.subheadline).foregroundStyle(.red) }
                }
                Text(app.t("lacksNote")).font(.footnote).foregroundStyle(.secondary)
            }
            ForEach(alt.stores) { st in StoreBlock(store: st, details: true) }
            Button(app.t("choose")) {
                app.choice = .alt
                app.path.append(.go)
            }
            .buttonStyle(.bordered)
        }
    }
}

/// Магазин в рекомендации: сумма, сколько товаров, расстояние, раскрываемый список.
struct StoreBlock: View {
    @Environment(AppState.self) private var app
    let store: PlanStore
    let details: Bool
    @State private var open = false

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(alignment: .firstTextBaseline) {
                VStack(alignment: .leading, spacing: 1) {
                    Text(store.name).bold().foregroundStyle(Theme.ink)
                    if !store.subtitle.isEmpty { Text(store.subtitle).font(.caption).foregroundStyle(.secondary) }
                }
                Spacer()
                Text(Theme.money(store.sum)).bold()
            }
            Text("\(app.t("items", store.lines.count)) · \(app.t("km", String(format: "%.1f", store.km)))")
                .font(.subheadline).foregroundStyle(.secondary)
            if details {
                DisclosureGroup(app.t("det"), isExpanded: $open) {
                    ForEach(store.lines, id: \.key) { ln in
                        HStack(alignment: .top) {
                            ProductLabel(name: ln.name, translated: ln.t, icon: ln.i, img: ln.img, sim: ln.sim,
                                         detail: ln.size + (ln.qty > 1 ? " ×\(ln.qty)" : ""))
                                .font(.subheadline)
                            Spacer()
                            Text(Theme.money(ln.cost, 2)).font(.subheadline).monospacedDigit()
                        }
                        .padding(.vertical, 2)
                    }
                }
                .font(.subheadline)
            }
        }
        .padding(.vertical, 4)
    }
}
