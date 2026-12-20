import SwiftUI

/// «Стекло» (Liquid Glass) на iOS 26 и новее; на старых системах — прежний плотный вид.
/// По правилам Apple стеклом делаем слой управления (кнопки, поиск, нижняя панель), а не содержимое:
/// карточки с товарами и ценами остаются плотными, чтобы текст читался.
extension View {
    /// Главная кнопка внизу экрана («Найти, где дешевле», «Поехали»).
    @ViewBuilder func zgPrimaryButton() -> some View {
        if #available(iOS 26, *) {
            self.buttonStyle(.glassProminent).buttonBorderShape(.capsule)
        } else {
            self.buttonStyle(.borderedProminent).buttonBorderShape(.roundedRectangle(radius: 14))
        }
    }

    /// Обычная кнопка (выбрать вариант, открыть в навигаторе и т. п.).
    @ViewBuilder func zgButton() -> some View {
        if #available(iOS 26, *) {
            self.buttonStyle(.glass)
        } else {
            self.buttonStyle(.bordered)
        }
    }

    /// Фон нижней панели с кнопкой: на стекле кнопка «плавает» над содержимым, своя подложка не нужна.
    @ViewBuilder func zgBottomBar() -> some View {
        if #available(iOS 26, *) {
            self.padding(.horizontal, 16).padding(.vertical, 8)
        } else {
            self.padding(.horizontal, 16).padding(.vertical, 8).background(.bar)
        }
    }

    /// Поле поиска и похожие элементы управления.
    @ViewBuilder func zgGlassField(cornerRadius: CGFloat = 14) -> some View {
        if #available(iOS 26, *) {
            self.glassEffect(.regular.interactive(), in: RoundedRectangle(cornerRadius: cornerRadius))
        } else {
            self.background(Theme.card, in: RoundedRectangle(cornerRadius: cornerRadius))
        }
    }
}
