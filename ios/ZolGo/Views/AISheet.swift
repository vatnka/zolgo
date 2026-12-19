import SwiftUI

/// «Список с ИИ»: человек пишет, что ему нужно, ИИ предлагает товары, найденные в магазинах можно отметить и добавить.
struct AISheet: View {
    @Environment(AppState.self) private var app
    @Environment(\.dismiss) private var dismiss
    @State private var text = ""
    @State private var busy = false
    @State private var error: String?
    @State private var list: [AIProposal] = []
    @FocusState private var focused: Bool

    private var picked: Int { list.filter(\.pick).count }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField(app.t("aiHint"), text: $text, axis: .vertical)
                        .lineLimit(2...5)
                        .focused($focused)
                    Button {
                        Task { await ask() }
                    } label: {
                        HStack {
                            Label(app.t("aiGo"), systemImage: "sparkles")
                            Spacer()
                            if busy { ProgressView() }
                        }
                    }
                    .disabled(busy || text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                    if let error {
                        Text(error).font(.footnote).foregroundStyle(Theme.warn)
                    }
                } footer: {
                    Text("\(app.t("aiSec")): \(app.ai.kind == .apple ? app.t("aiApple") : app.ai.kind.title)")
                }

                if !list.isEmpty {
                    Section {
                        ForEach($list) { $x in
                            if let p = x.product {
                                Toggle(isOn: $x.pick) {
                                    ProductLabel(name: p.n, translated: p.t ?? x.item.name, icon: p.i, img: p.img, sim: p.sim,
                                                 detail: [x.item.qty.map { $0 > 1 ? "×\($0)" : "" } ?? "", p.q,
                                                          p.min > 0 ? Theme.money(p.min, 2) : ""].filter { !$0.isEmpty }.joined(separator: " · "))
                                }
                            } else {
                                HStack {
                                    Text(x.item.name ?? x.item.q).foregroundStyle(.secondary)
                                    Spacer()
                                    Text(app.t("aiNotFound")).font(.caption).foregroundStyle(.tertiary)
                                }
                            }
                        }
                    }
                }
            }
            .navigationTitle(app.t("aiBtn"))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }.accessibilityLabel("Close")
                }
            }
            .safeAreaInset(edge: .bottom) {
                if picked > 0 {
                    Button {
                        app.addAI(list); dismiss()
                    } label: {
                        Text(app.t("aiAdd", picked)).bold().frame(maxWidth: .infinity, minHeight: 50)
                    }
                    .buttonStyle(.borderedProminent)
                    .buttonBorderShape(.roundedRectangle(radius: 14))
                    .padding(.horizontal, 16).padding(.vertical, 8)
                    .background(.bar)
                }
            }
            .onAppear { focused = true }
        }
        .environment(\.layoutDirection, app.isRTL ? .rightToLeft : .leftToRight)
    }

    private func ask() async {
        focused = false; busy = true; error = nil
        defer { busy = false }
        do {
            list = try await app.aiSuggest(text)
            if list.isEmpty { error = app.t("noRes") }
        } catch {
            self.error = app.aiMessage(error)
        }
    }
}

/// Раздел настроек «ИИ»: провайдер, ключ (в связке ключей), модель и адрес, проверка.
struct AISettingsSection: View {
    @Environment(AppState.self) private var app
    @State private var key = ""
    @State private var test: String?
    @State private var testing = false

    var body: some View {
        @Bindable var app = app
        Section {
            Picker(app.t("aiProv"), selection: Binding(get: { app.ai.kind }, set: { k in
                app.ai = AIConfig(kind: k); key = KeyStore.get(k); test = nil
            })) {
                ForEach(AIKind.allCases.filter { $0 != .apple || AIAssistant.appleAvailable || app.ai.kind == .apple }) { k in Text(k == .apple ? app.t("aiApple") : k == .custom ? app.t("aiCustom") : k.title).tag(k) }
            }
            if app.ai.kind == .apple && !AIAssistant.appleAvailable {
                Text(app.t("aiAppleNo")).font(.footnote).foregroundStyle(Theme.warn)
            }
            if app.ai.kind.needsKey {
                SecureField(app.t("aiKey"), text: $key)
                    .textInputAutocapitalization(.never).autocorrectionDisabled()
                    .onChange(of: key) { _, v in KeyStore.set(app.ai.kind, v); test = nil }
                TextField(app.t("aiModel"), text: $app.ai.model, prompt: Text(app.ai.kind.defaultModel.isEmpty ? app.t("aiModel") : app.ai.kind.defaultModel))
                    .textInputAutocapitalization(.never).autocorrectionDisabled()
                if app.ai.kind == .openai || app.ai.kind == .custom {
                    TextField(app.t("aiUrl"), text: $app.ai.url, prompt: Text(app.ai.kind.defaultURL.isEmpty ? "https://…/v1" : app.ai.kind.defaultURL))
                        .textInputAutocapitalization(.never).autocorrectionDisabled().keyboardType(.URL)
                }
            }
            Button {
                Task {
                    testing = true; defer { testing = false }
                    do { _ = try await AIAssistant.suggest("milk", lang: app.lang, config: app.ai); test = "✓ " + app.t("aiOk") }
                    catch { test = app.aiMessage(error) }
                }
            } label: {
                HStack { Text(app.t("aiTest")); Spacer(); if testing { ProgressView() } }
            }
            .disabled(testing)
            if let test { Text(test).font(.footnote).foregroundStyle(test.hasPrefix("✓") ? Theme.accent : Theme.warn) }
        } header: {
            Text(app.t("aiSec"))
        } footer: {
            if app.ai.kind.needsKey { Text(app.t("aiKeyNote")) }
        }
        .onAppear { key = KeyStore.get(app.ai.kind) }
    }
}
