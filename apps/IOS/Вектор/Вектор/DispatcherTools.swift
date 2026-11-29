import SwiftUI
import UniformTypeIdentifiers

struct LaunchRunSheet: View {
    @EnvironmentObject var store: AppStore
    @Environment(\.dismiss) private var dismiss
    @State private var selected = ""
    @State private var controller = "vector"
    @State private var seed = 7
    @State private var submitting = false
    private var catalog: [TestScenario] { store.workspace?.test_catalog ?? [] }
    private var isEngineering: Bool { catalog.first(where: { $0.id == selected })?.source == "engineering" }
    var body: some View {
        NavigationStack {
            Form {
                Section("Сценарий") {
                    Picker("Тест", selection:$selected) {
                        ForEach(catalog) { item in Text(item.title).tag(item.id) }
                    }
                    if let item = catalog.first(where: { $0.id == selected }) {
                        Text(item.description).font(.footnote).foregroundStyle(.secondary)
                    }
                }
                Section("Параметры") {
                    Picker("Контроллер",selection:$controller) {
                        Text("VeMOtex").tag("vector")
                        if !isEngineering { Text("Базовый").tag("baseline") }
                    }
                    Stepper("Seed: \(seed)",value:$seed,in:0...100_000)
                }
                Section {
                    Text("Сервер запустит пакетную симуляцию. Карта и отчёт появятся после завершения задания.")
                        .font(.footnote).foregroundStyle(.secondary)
                }
            }
            .navigationTitle("Запуск прогона").navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement:.cancellationAction) { Button("Отмена") { dismiss() } }
                ToolbarItem(placement:.confirmationAction) {
                    Button("Запустить") {
                        submitting = true
                        Task {
                            let ok = await store.launchRun(scenario:selected,controller:controller,seed:seed)
                            submitting = false
                            if ok { dismiss() }
                        }
                    }.disabled(!store.online || selected.isEmpty || submitting || store.workspace?.simulator_available != true || store.workspace?.jobs.contains(where: { ["queued", "running"].contains($0.status) }) == true)
                }
            }
        }
        .onAppear { if selected.isEmpty { selected = catalog.first?.id ?? "" } }
        .onChange(of:selected) { _,_ in if isEngineering { controller = "vector" } }
    }
}

struct ImportLogsSheet: View {
    @EnvironmentObject var store: AppStore
    @Environment(\.dismiss) private var dismiss
    @State private var report: String?
    @State private var log: String?
    @State private var reportName = "Выбрать отчёт JSON"
    @State private var logName = "Выбрать лог JSONL"
    @State private var pickingReport = false
    @State private var pickingLog = false
    @State private var submitting = false
    @State private var fileError: String?
    var body: some View {
        NavigationStack {
            Form {
                Section("Файлы прогона") {
                    Button(reportName) { pickingReport = true }
                    Button(logName) { pickingLog = true }
                }
                Section {
                    Text("Выберите пару файлов одного прогона, созданных симулятором: отчёт .json и журнал .jsonl. Сервер проверит их содержимое перед импортом.")
                        .font(.footnote).foregroundStyle(.secondary)
                }
                if let fileError { Section { Text(fileError).foregroundStyle(VektorStyle.red) } }
            }
            .navigationTitle("Импорт").navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement:.cancellationAction) { Button("Отмена") { dismiss() } }
                ToolbarItem(placement:.confirmationAction) {
                    Button("Импортировать") {
                        guard let report, let log else { return }
                        submitting = true
                        Task {
                            let ok = await store.importLogs(report:report,log:log)
                            submitting = false
                            if ok { dismiss() }
                        }
                    }.disabled(!store.online || report == nil || log == nil || submitting)
                }
            }
        }
        .fileImporter(isPresented:$pickingReport,allowedContentTypes:[.json,.plainText]) { result in
            do {
                let url = try result.get(); guard url.pathExtension.lowercased() == "json" else { throw ImportFileError.wrongExtension }
                report = try readFile(url); reportName = url.lastPathComponent; fileError = nil
            } catch { fileError = error.localizedDescription }
        }
        .fileImporter(isPresented:$pickingLog,allowedContentTypes:[.plainText,.data]) { result in
            do {
                let url = try result.get(); guard url.pathExtension.lowercased() == "jsonl" else { throw ImportFileError.wrongExtension }
                log = try readFile(url); logName = url.lastPathComponent; fileError = nil
            } catch { fileError = error.localizedDescription }
        }
    }
    private func readFile(_ url: URL) throws -> String {
        let access = url.startAccessingSecurityScopedResource()
        defer { if access { url.stopAccessingSecurityScopedResource() } }
        return try String(contentsOf:url,encoding:.utf8)
    }
}
private enum ImportFileError: LocalizedError {
    case wrongExtension
    var errorDescription: String? { "Выберите файл указанного формата" }
}
