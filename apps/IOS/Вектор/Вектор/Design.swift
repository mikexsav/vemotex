import SwiftUI

enum VektorStyle {
    static let nav = Color(red: 0.094, green: 0.129, blue: 0.176)
    static let blue = Color(red: 0.157, green: 0.376, blue: 0.788)
    static let ink = Color(red: 0.125, green: 0.169, blue: 0.231)
    static let muted = Color(red: 0.349, green: 0.404, blue: 0.475)
    static let page = Color(red: 0.949, green: 0.957, blue: 0.969)
    static let red = Color(red: 0.702, green: 0.196, blue: 0.247)
    static let green = Color(red: 0.137, green: 0.451, blue: 0.310)
}
struct BrandMark: View {
    var width: CGFloat = 120
    var body: some View {
        Text("VeMOtex").font(.system(size: width / 5.3, weight: .bold))
            .tracking(-0.5).foregroundStyle(VektorStyle.ink)
            .accessibilityLabel("VeMOtex")
    }
}
struct Surface<Content: View>: View {
    @ViewBuilder let content: Content
    var body: some View {
        content.padding(16).frame(maxWidth: .infinity, alignment: .leading)
            .background(.white, in: RoundedRectangle(cornerRadius: 5, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 5).strokeBorder(Color.gray.opacity(0.22)))
    }
}
struct StatusPill: View {
    let title: String; let color: Color
    var body: some View {
        Text(title).font(.caption.weight(.semibold)).foregroundStyle(color)
            .padding(.horizontal, 10).padding(.vertical, 6)
            .background(color.opacity(0.1), in: RoundedRectangle(cornerRadius: 4))
    }
}
struct EmptyPanel: View {
    let icon: String; let title: String; let explanation: String
    var body: some View {
        VStack(spacing: 10) {
            Image(systemName: icon).font(.system(size: 36)).foregroundStyle(VektorStyle.blue)
            Text(title).font(.headline)
            Text(explanation).font(.subheadline).foregroundStyle(.secondary).multilineTextAlignment(.center)
        }.frame(maxWidth: .infinity).padding(32).background(.white, in: RoundedRectangle(cornerRadius: 5))
    }
}
struct PageHeader: View {
    let title: String; let user: OperatorUser?
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                BrandMark()
                Spacer()
                Label("Площадка", systemImage: "mappin.circle.fill")
                    .font(.caption.weight(.medium)).foregroundStyle(VektorStyle.ink)
                    .padding(.horizontal, 12).padding(.vertical, 9)
                    .background(VektorStyle.page, in: RoundedRectangle(cornerRadius: 4))
                Spacer()
                ZStack {
                    Circle().fill(VektorStyle.blue.opacity(0.12))
                    Text(String(user?.name.prefix(1) ?? "В")).font(.headline).foregroundStyle(VektorStyle.blue)
                }.frame(width: 36, height: 36).accessibilityLabel(user?.name ?? "Профиль")
            }
            Text(title).font(.system(size: 28, weight: .bold, design: .default)).tracking(-0.6).foregroundStyle(VektorStyle.ink)
        }.padding(.top, 8)
    }
}
struct MetricTile: View {
    let title: String; let value: String; let icon: String
    var body: some View {
        HStack(spacing: 10) {
            Image(systemName: icon).font(.title3).foregroundStyle(VektorStyle.blue).frame(width: 30)
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.caption).foregroundStyle(.secondary)
                Text(value).font(.subheadline.weight(.bold)).foregroundStyle(VektorStyle.ink)
            }
            Spacer(minLength: 0)
        }.padding(12).background(VektorStyle.page, in: RoundedRectangle(cornerRadius: 4))
    }
}
struct SectionCaption: View {
    let title: String
    var body: some View { Text(title).font(.title3.bold()).foregroundStyle(VektorStyle.ink).padding(.top, 10) }
}
