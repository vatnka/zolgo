import SwiftUI

/// Настройки поездки: где вы, радиус, тип машины, ценность времени.
struct SettingsSheet: View {
    @Environment(AppState.self) private var app
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Form {
                Section(app.t("home")) {
                    Button {
                        Task { await app.locateMe() }
                    } label: {
                        HStack {
                            Label(app.locate == .busy ? app.t("locating") : app.t("locate"), systemImage: "location.fill")
                            Spacer()
                            if app.locate == .busy { ProgressView() }
                            if app.locate == .ok { Image(systemName: "checkmark").foregroundStyle(Theme.accent) }
                        }
                    }
                    .disabled(app.locate == .busy)
                    if app.locate == .failed {
                        Text(app.t("locFail")).font(.footnote).foregroundStyle(Theme.warn)
                    }
                    Picker(app.t("city"), selection: Binding(
                        get: { app.cityId ?? "" },
                        set: { id in if let c = app.cities.first(where: { $0.id == id }) { app.pickCity(c) } })) {
                        Text("—").tag("")
                        ForEach(app.cities) { c in Text(c.name(app.lang)).tag(c.id) }
                    }
                }

                Section(app.t("radius")) {
                    Picker(app.t("radius"), selection: setting(\.radiusKm)) {
                        Text("\(app.t("r3")) · 3").tag(3.0)
                        Text("\(app.t("r7")) · 7").tag(7.0)
                        Text("\(app.t("r15")) · 15").tag(15.0)
                    }
                    .pickerStyle(.segmented)
                }

                Section(app.t("car")) {
                    Picker(app.t("car"), selection: setting(\.car)) {
                        ForEach(Car.allCases, id: \.self) { c in Text(app.t(c.rawValue)).tag(c) }
                    }
                    .pickerStyle(.segmented)
                }

                Section(app.t("time")) {
                    Picker(app.t("time"), selection: setting(\.timeValue)) {
                        Text(app.t("low")).tag(TimeValue.low)
                        Text(app.t("med")).tag(TimeValue.med)
                        Text(app.t("high")).tag(TimeValue.high)
                    }
                    .pickerStyle(.segmented)
                }

                AISettingsSection()
            }
            .navigationTitle(app.t("prof"))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button { dismiss() } label: { Image(systemName: "checkmark") }
                        .accessibilityLabel("Done")
                }
            }
        }
        .presentationDetents([.medium, .large])
        .environment(\.layoutDirection, app.isRTL ? .rightToLeft : .leftToRight)
    }

    private func setting<V>(_ kp: WritableKeyPath<TripSettings, V>) -> Binding<V> {
        Binding(get: { app.settings[keyPath: kp] },
                set: { var s = app.settings; s[keyPath: kp] = $0; app.setSettings(s) })
    }
}
