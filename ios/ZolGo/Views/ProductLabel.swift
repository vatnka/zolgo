import SwiftUI

/// Название товара: значок категории, перевод на языке интерфейса и, мелко, оригинал на иврите (чтобы сверить с полкой).
struct ProductLabel: View {
    let name: String          // как в прайсе сети (иврит)
    let translated: String?
    let icon: String?
    var img: String? = nil
    var sim: Bool? = nil
    var detail: String = ""   // размер, цена и т. п.
    var strike = false

    var body: some View {
        HStack(alignment: .top, spacing: 10) {
            ProductThumb(icon: icon, img: img, sim: sim ?? false)
            VStack(alignment: .leading, spacing: 1) {
                if let t = translated, !t.isEmpty {
                    Text(t).foregroundStyle(Theme.ink).strikethrough(strike).multilineTextAlignment(.leading)
                    Text(name).font(.caption).foregroundStyle(.secondary).strikethrough(strike)
                        .environment(\.layoutDirection, .rightToLeft)
                } else {
                    Text(name).foregroundStyle(Theme.ink).strikethrough(strike).multilineTextAlignment(.leading)
                }
                if !detail.isEmpty {
                    Text(detail).font(.caption).foregroundStyle(.secondary)
                }
            }
        }
    }
}

/// Фото товара (своё или похожее, с пометкой «≈»), пока грузится или если фото нет — значок категории.
struct ProductThumb: View {
    let icon: String?
    let img: String?
    let sim: Bool
    @State private var big = false

    var body: some View {
        ZStack(alignment: .bottomTrailing) {
            if let s = img, let url = URL(string: s) {
                AsyncImage(url: url, transaction: Transaction(animation: .easeIn(duration: 0.15))) { phase in
                    if let image = phase.image {
                        image.resizable().scaledToFit().padding(2)
                    } else {
                        emoji
                    }
                }
                .opacity(sim ? 0.75 : 1)
                .onTapGesture { big = true }
                if sim {
                    Text("≈").font(.caption2.bold()).foregroundStyle(.white)
                        .frame(width: 14, height: 14).background(.gray, in: Circle())
                        .offset(x: 3, y: 3)
                }
            } else {
                emoji
            }
        }
        .frame(width: 44, height: 44)
        .background(Color.white, in: RoundedRectangle(cornerRadius: 8))
        .overlay(RoundedRectangle(cornerRadius: 8).stroke(Theme.accent.opacity(0.12)))
        .accessibilityHidden(true)
        .sheet(isPresented: $big) { PhotoSheet(img: img, sim: sim) }
    }

    private var emoji: some View { Text(icon ?? "🛒").font(.title2) }
}

/// Фото крупно (нажатие на миниатюру), с подписью «похожий товар» и источником.
struct PhotoSheet: View {
    @Environment(AppState.self) private var app
    let img: String?
    let sim: Bool

    var body: some View {
        VStack(spacing: 12) {
            if let s = img, let url = URL(string: s.replacingOccurrences(of: ".200.jpg", with: ".400.jpg")) {
                AsyncImage(url: url) { $0.resizable().scaledToFit() } placeholder: { ProgressView() }
                    .frame(maxHeight: 360)
            }
            if sim { Text(app.t("simPhoto")).font(.subheadline).foregroundStyle(.secondary).multilineTextAlignment(.center) }
            Text("Open Food Facts · CC BY-SA").font(.caption2).foregroundStyle(.tertiary)
        }
        .padding(24)
        .presentationDetents([.medium])
    }
}
