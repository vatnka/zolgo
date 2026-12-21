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
                    Card {
                        Text(app.t("hintTitle")).bold().foregroundStyle(Theme.ink)
                        HintSteps()
                    }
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
        .background { WelcomeHost() }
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

/// Строка списка покупок в одну строку: товар, «любой бренд / именно этот» под названием, количество справа
/// (на «1» минус превращается в корзину — удалить).
struct CartRow: View {
    @Environment(AppState.self) private var app
    let line: CartLine

    var body: some View {
        HStack(alignment: .center, spacing: 8) {
            VStack(alignment: .leading, spacing: 6) {
                ProductLabel(name: line.name, translated: line.tr, icon: line.icon, img: line.img, sim: line.sim, detail: line.size)
                Button { app.toggleBrand(line) } label: {
                    Label(app.t(line.anyBrand ? "any" : "exact"), systemImage: line.anyBrand ? "arrow.triangle.2.circlepath" : "checkmark.seal")
                        .font(.caption.weight(.semibold))
                        .padding(.horizontal, 8).padding(.vertical, 4)
                        .background(Theme.soft, in: Capsule())
                        .foregroundStyle(Theme.accent)
                }
                .buttonStyle(.plain)
                .padding(.leading, 54)
            }
            Spacer(minLength: 4)
            QtyControl(qty: line.qty,
                       minus: { line.qty <= 1 ? app.remove(line) : app.setQty(line, line.qty - 1) },
                       plus: { app.setQty(line, line.qty + 1) })
        }
        .padding(12)
        .background(Theme.card, in: RoundedRectangle(cornerRadius: 14))
    }
}

/// «− 2 +» в капсуле; на 1 вместо минуса — корзина.
struct QtyControl: View {
    let qty: Int
    let minus: () -> Void
    let plus: () -> Void

    var body: some View {
        HStack(spacing: 2) {
            Button(action: minus) {
                Image(systemName: qty <= 1 ? "trash" : "minus").frame(width: 32, height: 32)
            }
            .foregroundStyle(qty <= 1 ? Color.red : Theme.ink)
            .accessibilityLabel(qty <= 1 ? "Remove" : "−")
            Text("\(qty)").font(.body.weight(.semibold)).monospacedDigit().frame(minWidth: 18)
            Button(action: plus) { Image(systemName: "plus").frame(width: 32, height: 32) }
                .foregroundStyle(Theme.ink)
                .disabled(qty >= 20)
                .accessibilityLabel("+")
        }
        .buttonStyle(.borderless)
        .padding(.horizontal, 4)
        .background(Theme.bg, in: Capsule())
    }
}

/// Три шага «как это работает» (пустой список и первый запуск).
struct HintSteps: View {
    @Environment(AppState.self) private var app
    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            step(1, app.t("hint1"))
            step(2, app.t("hint2", app.t("find")))
            step(3, app.t("hint3"))
        }
    }
    private func step(_ n: Int, _ text: String) -> some View {
        HStack(spacing: 10) {
            Text("\(n)").font(.subheadline.bold()).foregroundStyle(.white)
                .frame(width: 26, height: 26).background(Theme.accent, in: Circle())
            Text(text).foregroundStyle(Theme.ink)
        }
    }
}

/// Держит лист первого запуска (отдельный view, чтобы не спорить с листом настроек).
private struct WelcomeHost: View {
    @Environment(AppState.self) private var app
    var body: some View {
        @Bindable var app = app
        Color.clear.sheet(isPresented: $app.showWelcome, onDismiss: { app.finishWelcome() }) { WelcomeSheet() }
    }
}

/// Первый запуск: что умеет приложение и где вы — определить место или выбрать город.
struct WelcomeSheet: View {
    @Environment(AppState.self) private var app
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                HStack(spacing: 12) {
                    Logo(size: 52)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(app.t("title")).font(.title.bold()).foregroundStyle(Theme.ink)
                        Text(app.t("tag")).foregroundStyle(.secondary)
                    }
                }
                Text(app.t("hintTitle")).font(.headline).padding(.top, 4)
                HintSteps()
                Text(app.t("home")).font(.headline).padding(.top, 8)
                Button {
                    Task { await app.locateMe(); if app.locate == .ok { dismiss() } }
                } label: {
                    HStack {
                        Label(app.locate == .busy ? app.t("locating") : app.t("locate"), systemImage: "location.fill")
                        if app.locate == .busy { ProgressView() }
                    }
                    .frame(maxWidth: .infinity, minHeight: 44)
                }
                .zgButton()
                .disabled(app.locate == .busy)
                if app.locate == .failed {
                    Text(app.t("locFail")).font(.footnote).foregroundStyle(Theme.warn)
                }
                Text(app.t("city")).font(.subheadline).foregroundStyle(.secondary)
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 120), spacing: 8)], spacing: 8) {
                    ForEach(app.cities) { c in
                        Button { app.pickCity(c); dismiss() } label: {
                            Text(c.name(app.lang)).lineLimit(1).minimumScaleFactor(0.8).frame(maxWidth: .infinity, minHeight: 36)
                        }
                        .zgButton()
                        .tint(app.cityId == c.id ? Theme.accent : Theme.ink)
                    }
                }
                Button { dismiss() } label: {
                    Text(app.t("start")).bold().frame(maxWidth: .infinity, minHeight: 50)
                }
                .zgPrimaryButton()
                .padding(.top, 8)
            }
            .padding(20)
        }
        .background(Theme.bg)
        .environment(\.layoutDirection, app.isRTL ? .rightToLeft : .leftToRight)
    }
}
