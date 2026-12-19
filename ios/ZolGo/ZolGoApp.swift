import SwiftUI

@main
struct ZolGoApp: App {
    @State private var app = AppState()

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(app)
                .task { await app.start() }
        }
    }
}

struct RootView: View {
    @Environment(AppState.self) private var app

    var body: some View {
        @Bindable var app = app
        NavigationStack(path: $app.path) {
            ListScreen()
                .navigationDestination(for: Route.self) { route in
                    switch route {
                    case .result: ResultScreen()
                    case .go: GoScreen()
                    }
                }
        }
        .tint(Theme.accent)
        .environment(\.layoutDirection, app.isRTL ? .rightToLeft : .leftToRight)
        .environment(\.locale, Locale(identifier: app.lang))
    }
}

enum Theme {
    static let accent = Color(light: 0x0B8A5F, dark: 0x3CCB97)
    static let ink = Color(light: 0x12263A, dark: 0xE8EEF4)
    static let soft = Color(light: 0xE4F4EE, dark: 0x13342B)
    static let warn = Color(light: 0xB45309, dark: 0xF5B15C)
    static let bg = Color(light: 0xF4F7FA, dark: 0x0E1722)
    static let card = Color(light: 0xFFFFFF, dark: 0x16222F)

    static func money(_ v: Double, _ digits: Int = 0) -> String {
        String(format: "%.\(digits)f ₪", v)
    }
}

extension Color {
    init(light: UInt32, dark: UInt32) {
        self.init(uiColor: UIColor { tc in
            let v = tc.userInterfaceStyle == .dark ? dark : light
            return UIColor(red: CGFloat((v >> 16) & 0xFF) / 255, green: CGFloat((v >> 8) & 0xFF) / 255,
                           blue: CGFloat(v & 0xFF) / 255, alpha: 1)
        })
    }
}

/// Карточка в стиле веб-версии.
struct Card<Content: View>: View {
    @ViewBuilder var content: Content
    var body: some View {
        VStack(alignment: .leading, spacing: 8) { content }
            .padding(14)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Theme.card, in: RoundedRectangle(cornerRadius: 16))
    }
}

struct Tag: View {
    let text: String
    var body: some View {
        Text(text).font(.caption.weight(.semibold))
            .padding(.horizontal, 8).padding(.vertical, 3)
            .background(Theme.soft, in: Capsule())
            .foregroundStyle(Theme.accent)
    }
}

/// Логотип как в icon.svg: Z на тёмном фоне с зелёной точкой.
struct Logo: View {
    var size: CGFloat = 40
    var body: some View {
        Canvas { ctx, sz in
            let k = sz.width / 64
            ctx.fill(Path(roundedRect: CGRect(origin: .zero, size: sz), cornerRadius: 15 * k), with: .color(Color(red: 0.07, green: 0.15, blue: 0.23)))
            var z = Path()
            z.move(to: CGPoint(x: 17 * k, y: 19 * k)); z.addLine(to: CGPoint(x: 47 * k, y: 19 * k))
            z.addLine(to: CGPoint(x: 17 * k, y: 45 * k)); z.addLine(to: CGPoint(x: 47 * k, y: 45 * k))
            ctx.stroke(z, with: .color(.white), style: StrokeStyle(lineWidth: 6.5 * k, lineCap: .round, lineJoin: .round))
            ctx.fill(Path(ellipseIn: CGRect(x: 41 * k, y: 39 * k, width: 12 * k, height: 12 * k)), with: .color(Color(red: 0.235, green: 0.796, blue: 0.592)))
        }
        .frame(width: size, height: size)
        .environment(\.layoutDirection, .leftToRight)
        .accessibilityHidden(true)
    }
}
