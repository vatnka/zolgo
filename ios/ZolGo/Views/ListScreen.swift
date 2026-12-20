import SwiftUI

/// Главный экран: поиск товаров, «Мой список», настройки поездки.
struct ListScreen: View {
    @Environment(AppState.self) private var app
    @State private var query = ""
    @State private var hits: [Product] = []
    @State private var showSettings = false
    @State private var finding = false
    @FocusState private var searchFocused: Bool

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                header
                dataNote
                kosherPicker
                searchField
                if !query.trimmingCharacters(in: .whitespaces).isEmpty { results }
                Text(app.t("cart")).font(.title3.bold()).padding(.top, 6)
                if app.cart.isEmpty {
                    Text(app.t("cartEmpty")).foregroundStyle(.secondary)
                }
                ForEach(app.cart) { line in CartRow(line: line) }
                settingsButton
            }
            .padding(16)
        }
        .scrollDismissesKeyboard(.interactively)
        .refreshable { await app.refreshPrices() }
        .background(Theme.bg)
        .toolbar(.hidden, for: .navigationBar)
        .safeAreaInset(edge: .bottom) {
            // пока ищем с клавиатурой, кнопка не закрывает результаты (на раскрытом Duo экран низкий)
            if !searchFocused || query.isEmpty { findBar }
        }
        .sheet(isPresented: $showSettings) { SettingsSheet() }
        .task(id: "\(query)|\(app.kosherOnly)|\(app.region ?? "")|\(app.info?.updated ?? "")|\(app.info?.nItems ?? 0)|\(app.updating)") {
            try? await Task.sleep(for: .milliseconds(120))
            guard !Task.isCancelled else { return }
            hits = await app.search(query)
        }
    }

    /// Какие сети учитывать: все или только кашерные. На виду, над поиском.
    private var kosherPicker: some View {
        @Bindable var app = app
        return Picker(app.t("chainsPick"), selection: $app.kosherOnly) {
            Text(app.t("chainsAll")).tag(false)
            Text(app.t("chainsKosher")).tag(true)
        }
        .pickerStyle(.segmented)
        .accessibilityLabel(app.t("chainsPick"))
    }

    private var header: some View {
        @Bindable var app = app
        return HStack(spacing: 12) {
            Logo(size: 44)
            VStack(alignment: .leading, spacing: 2) {
                Text(app.t("title")).font(.title2.bold()).foregroundStyle(Theme.ink)
                Text(app.t("tag")).font(.subheadline).foregroundStyle(.secondary)
            }
            Spacer()
            Menu {
                Picker("Language", selection: $app.lang) {
                    ForEach(app.languages) { l in Text(l.n).tag(l.id) }
                }
            } label: {
                Label(app.languages.first { $0.id == app.lang }?.n ?? app.lang, systemImage: "globe")
                    .font(.subheadline)
            }
            .accessibilityLabel("Language")
        }
    }

    @ViewBuilder private var dataNote: some View {
        if let info = app.info {
            HStack(alignment: .top, spacing: 6) {
                if app.updating { ProgressView().controlSize(.mini) }
                Text([app.regionName, info.demo ? app.t("demo") : app.t("real", info.updated)].compactMap { $0 }.joined(separator: " · "))
                    .font(.footnote)
                    .foregroundStyle(info.demo ? Theme.warn : .secondary)
            }
            if app.outOfArea, let name = app.regionName {
                Text(app.t("far", name)).font(.footnote).foregroundStyle(Theme.warn)
            }
        } else if app.updating {
            ProgressView()
        } else if app.loadError {
            Text("No price data").font(.footnote).foregroundStyle(Theme.warn)
        }
    }

    private var searchField: some View {
        HStack {
            Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
            TextField(app.t("search"), text: $query)
                .focused($searchFocused)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .submitLabel(.search)
            if !query.isEmpty {
                Button { query = "" } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(.secondary) }
                    .accessibilityLabel("Clear")
            }
        }
        .padding(12)
        .zgGlassField()
        .overlay(RoundedRectangle(cornerRadius: 14).stroke(searchFocused ? Theme.accent : .clear, lineWidth: 2))
    }

    @ViewBuilder private var results: some View {
        if hits.isEmpty {
            Text(app.t("noRes")).foregroundStyle(.secondary)
        } else {
            VStack(spacing: 8) {
                ForEach(hits) { p in
                    let inCart = app.cart.contains { $0.code == p.b }
                    Button {
                        app.add(p, query: query)
                        query = ""
                    } label: {
                        HStack {
                            ProductLabel(name: p.n, translated: p.t, icon: p.i, img: p.img, sim: p.sim,
                                         detail: [p.q, p.min > 0 ? Theme.money(p.min, 2) : ""].filter { !$0.isEmpty }.joined(separator: " · "))
                            Spacer()
                            Image(systemName: inCart ? "checkmark.circle.fill" : "plus.circle")
                                .foregroundStyle(Theme.accent)
                        }
                        .padding(12)
                        .background(Theme.card, in: RoundedRectangle(cornerRadius: 12))
                    }
                    .buttonStyle(.plain)
                    .disabled(inCart)
                }
            }
        }
    }

    private var settingsButton: some View {
        Button { showSettings = true } label: {
            HStack {
                Image(systemName: "slider.horizontal.3")
                VStack(alignment: .leading, spacing: 2) {
                    Text(app.t("prof")).foregroundStyle(Theme.ink)
                    Text(settingsSummary).font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                Image(systemName: app.isRTL ? "chevron.left" : "chevron.right").foregroundStyle(.tertiary)
            }
            .padding(14)
            .background(Theme.card, in: RoundedRectangle(cornerRadius: 14))
        }
        .buttonStyle(.plain)
        .padding(.top, 8)
    }

    private var settingsSummary: String {
        let place = app.cityId.flatMap { id in app.cities.first { $0.id == id }?.name(app.lang) } ?? app.t("locate")
        let car = app.t(app.settings.car.rawValue)
        return "\(place) · \(app.t("km", Int(app.settings.radiusKm))) · \(car)"
    }

    private var findBar: some View {
        Button {
            searchFocused = false
            finding = true
            Task { await app.find(); finding = false }
        } label: {
            HStack {
                if finding { ProgressView().tint(.white) }
                Text(app.t("find")).bold()
            }
            .frame(maxWidth: .infinity, minHeight: 50)
        }
        .zgPrimaryButton()
        .disabled(app.cart.isEmpty || app.info == nil || finding)
        .zgBottomBar()
    }
}

/// Строка списка покупок: количество, «любой бренд / именно этот», удалить.
struct CartRow: View {
    @Environment(AppState.self) private var app
    let line: CartLine

    var body: some View {
        Card {
            HStack(alignment: .top) {
                ProductLabel(name: line.name, translated: line.tr, icon: line.icon, img: line.img, sim: line.sim, detail: line.size)
                Spacer()
                Button(role: .destructive) { app.remove(line) } label: { Image(systemName: "xmark") }
                    .buttonStyle(.borderless)
                    .accessibilityLabel("Remove")
            }
            HStack {
                Stepper(value: Binding(get: { line.qty }, set: { app.setQty(line, $0) }), in: 1...20) {
                    Text("×\(line.qty)").monospacedDigit()
                }
                .fixedSize()
                Spacer()
                Button(app.t(line.anyBrand ? "any" : "exact")) { app.toggleBrand(line) }
                    .zgButton()
                    .controlSize(.small)
            }
        }
    }
}
