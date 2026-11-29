import Foundation
import Combine

import Security
import SwiftUI

private enum TokenStore {
    static let service = "vomatix.vektor.session"
    static func read() -> String? {
        let query: [String: Any] = [kSecClass as String:kSecClassGenericPassword, kSecAttrService as String:service, kSecAttrAccount as String:"operator-session", kSecReturnData as String:true, kSecMatchLimit as String:kSecMatchLimitOne]
        var result: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &result) == errSecSuccess, let data = result as? Data else { return nil }
        return String(data: data, encoding: .utf8)
    }
    static func save(_ token: String) {
        clear()
        let query: [String: Any] = [kSecClass as String:kSecClassGenericPassword, kSecAttrService as String:service, kSecAttrAccount as String:"operator-session", kSecValueData as String:Data(token.utf8), kSecAttrAccessible as String:kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly]
        SecItemAdd(query as CFDictionary, nil)
    }
    static func clear() {
        let query: [String: Any] = [kSecClass as String:kSecClassGenericPassword, kSecAttrService as String:service, kSecAttrAccount as String:"operator-session"]
        SecItemDelete(query as CFDictionary)
    }
}

private struct ServerError: Decodable { let detail: String? }
enum APIError: LocalizedError {
    case invalidAddress, unauthorised, server(String)
    var errorDescription: String? {
        switch self { case .invalidAddress: "Проверьте адрес сервера"; case .unauthorised: "Сеанс завершён. Войдите снова"; case .server(let message): message }
    }
}

@MainActor final class AppStore: ObservableObject {
    @Published var restoringSession = TokenStore.read() != nil
    @Published var user: OperatorUser?
    @Published var workspace: Workspace?
    @Published var preferences = Preferences()
    @Published var serverURL: String = UserDefaults.standard.string(forKey: "serverURL") ?? "https://194.67.113.113"
    @Published var busy = false
    @Published var error: String?
    @Published var lastUpdated: Date?
    @Published var online = false
    @Published var details: [String: RunDetail] = [:]
    @Published var loadingRuns: Set<String> = []
    private var token: String? = TokenStore.read()
    private var pollTask: Task<Void, Never>?
    private var refreshing = false
    private var savingPreferences = false
    private var preferencesDirty = false
    private let decoder = JSONDecoder()
    private let encoder = JSONEncoder()

    var isAuthenticated: Bool { user != nil }
    func start() async {
        guard token != nil else { restoringSession = false; return }
        await refresh()
        restoringSession = false
        if user != nil { startPolling(); await loadPreferences() }
    }
    func login(code: String, password: String) async {
        busy = true; error = nil
        defer { busy = false }
        do {
            let response: LoginResponse = try await request("/api/auth/login", method: "POST", body: LoginBody(code: code.trimmingCharacters(in: .whitespacesAndNewlines), password: password), authenticated: false)
            token = response.token; TokenStore.save(response.token); user = response.user
            await refresh(); guard token != nil, user != nil else { return }; await loadPreferences(); startPolling()
        } catch { self.error = error.localizedDescription }
    }
    func logout() async {
        pollTask?.cancel(); pollTask = nil
        if token != nil { let _: EmptyResponse? = try? await request("/api/auth/logout", method: "POST", body: EmptyBody()) }
        clearSession()
    }
    @discardableResult func setServer(_ raw: String) -> Bool {
        let address = raw.trimmingCharacters(in: .whitespacesAndNewlines).trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        guard let url = URL(string: address), url.scheme == "https", url.host != nil else { error = APIError.invalidAddress.localizedDescription; return false }
        pollTask?.cancel(); pollTask = nil; clearSession(); serverURL = address
        UserDefaults.standard.set(address, forKey: "serverURL")
        return true
    }
    private func clearSession() {
        token = nil; TokenStore.clear(); user = nil; workspace = nil; details = [:]; lastUpdated = nil; online = false; restoringSession = false
    }
    func refresh(silent: Bool = false) async {
        guard let session = token, !refreshing else { return }
        refreshing = true; defer { refreshing = false }
        do {
            let value: Workspace = try await request("/api/workspace")
            guard token == session else { return }
            workspace = value; user = value.user; lastUpdated = Date(); online = true; error = nil
        } catch APIError.unauthorised {
            guard token == session else { return }
            pollTask?.cancel(); clearSession(); error = APIError.unauthorised.localizedDescription
        } catch {
            guard token == session, !isCancellation(error) else { return }
            online = false; if !silent { self.error = error.localizedDescription }
        }
    }
    func startPolling() {
        pollTask?.cancel()
        pollTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(5))
                guard !Task.isCancelled else { return }
                if UIApplication.shared.applicationState == .active { await self?.refresh(silent: true) }
            }
        }
    }
    func loadRun(_ id: String) async {
        guard let session = token, details[id] == nil, !loadingRuns.contains(id) else { return }
        loadingRuns.insert(id); defer { loadingRuns.remove(id) }
        do {
            let detail: RunDetail = try await request("/api/runs/\(id)")
            if token == session { details[id] = detail }
        } catch { if token == session, !isCancellation(error) { self.error = error.localizedDescription } }
    }
    func acknowledge(_ episode: Episode) async {
        let parts = episode.id.split(separator: ":")
        guard parts.count == 2 else { return }
        do {
            let _: EmptyResponse = try await request("/api/episodes/\(parts[0])/\(parts[1])/acknowledge", method: "POST", body: EmptyBody())
            await refresh()
        } catch { self.error = error.localizedDescription }
    }
    func markRead(_ note: RouteNotification) async {
        do {
            let _: EmptyResponse = try await request("/api/notifications/\(note.id)/read", method: "POST", body: EmptyBody())
            await refresh()
        } catch { self.error = error.localizedDescription }
    }
    func launchRun(scenario: String, controller: String, seed: Int) async -> Bool {
        guard user?.role == "dispatcher" else { error = "Запуск доступен только диспетчеру"; return false }
        do {
            let _: JobLaunchResponse = try await request("/api/jobs", method: "POST", body: JobLaunch(scenario: scenario, controller: controller, seed: seed))
            await refresh(); return true
        } catch { self.error = error.localizedDescription; return false }
    }
    func importLogs(report: String, log: String) async -> Bool {
        guard user?.role == "dispatcher" else { error = "Импорт доступен только диспетчеру"; return false }
        do {
            let _: ImportResponse = try await request("/api/import", method: "POST", body: ImportPayload(report: report, log: log))
            await refresh(); return true
        } catch { self.error = error.localizedDescription; return false }
    }
    func createRoute(pair: RoutePair, roundTrip: Bool, assigned: String?) async {
        do {
            let body = RouteCreate(origin: pair.origin, destination: pair.destination, scenario: pair.scenario, round_trip: roundTrip, seed: 7, operator: assigned)
            let _: RouteTask = try await request("/api/routes", method: "POST", body: body)
            await refresh()
        } catch { self.error = error.localizedDescription }
    }
    func routeAction(_ route: RouteTask, _ action: String) async {
        guard ["start", "confirm-return", "cancel"].contains(action) else { return }
        do {
            let _: RouteTask = try await request("/api/routes/\(route.id)/\(action)", method: "POST", body: EmptyBody())
            await refresh()
        } catch { self.error = error.localizedDescription }
    }
    func loadPreferences() async {
        do { preferences = try await request("/api/preferences") }
        catch { self.error = error.localizedDescription }
    }
    func savePreferences() async {
        preferencesDirty = true
        guard !savingPreferences else { return }
        savingPreferences = true
        defer { savingPreferences = false }
        while preferencesDirty {
            preferencesDirty = false
            let snapshot = preferences
            do {
                let _: Preferences = try await request("/api/preferences", method: "PUT", body: snapshot)
            } catch { self.error = error.localizedDescription; return }
            if preferences != snapshot { preferencesDirty = true }
        }
    }
    func downloadURL(_ run: RunSummary, kind: String) -> URL? {
        guard ["json", "jsonl"].contains(kind), let base = URL(string: serverURL) else { return nil }
        return URL(string: "/api/runs/\(run.id)/download/\(kind)", relativeTo: base)?.absoluteURL
    }
    func exportRun(_ run: RunSummary, kind: String) async -> URL? {
        guard let remote = downloadURL(run, kind: kind), let token else { return nil }
        var request = URLRequest(url: remote); request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        do {
            let (data, response) = try await URLSession.shared.data(for: request)
            guard (response as? HTTPURLResponse)?.statusCode == 200 else { throw APIError.server("Не удалось скачать лог") }
            let local = FileManager.default.temporaryDirectory.appending(path: "vektor-\(run.id).\(kind)")
            try data.write(to: local, options: .atomic); return local
        } catch { self.error = error.localizedDescription; return nil }
    }
    private func isCancellation(_ error: Error) -> Bool {
        error is CancellationError || (error as? URLError)?.code == .cancelled
    }
    private func request<T: Decodable>(_ path: String, method: String = "GET", body: (any Encodable)? = nil, authenticated: Bool = true) async throws -> T {
        guard let base = URL(string: serverURL), base.scheme == "https", let url = URL(string: path, relativeTo: base)?.absoluteURL else { throw APIError.invalidAddress }
        if authenticated && method != "GET" && !online && path != "/api/auth/logout" { throw APIError.server("Нет связи с сервером. Дождитесь восстановления подключения.") }
        var req = URLRequest(url: url); req.httpMethod = method; req.timeoutInterval = 30
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        if authenticated, let token { req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
        if let body { req.httpBody = try encoder.encode(AnyEncodable(body)); req.setValue("application/json", forHTTPHeaderField: "Content-Type") }
        let (data, response) = try await URLSession.shared.data(for: req)
        guard let http = response as? HTTPURLResponse else { throw APIError.server("Нет ответа сервера") }
        if http.statusCode == 401 { throw APIError.unauthorised }
        guard (200...299).contains(http.statusCode) else {
            let detail = try? decoder.decode(ServerError.self, from: data).detail
            throw APIError.server(detail ?? "Ошибка сервера: \(http.statusCode)")
        }
        return try decoder.decode(T.self, from: data)
    }
}
private struct LoginBody: Encodable { let code: String; let password: String }
private struct EmptyBody: Encodable {}
private struct EmptyResponse: Decodable { let ok: Bool }
private struct AnyEncodable: Encodable {
    let encodeValue: (Encoder) throws -> Void
    init(_ value: any Encodable) { encodeValue = value.encode }
    func encode(to encoder: Encoder) throws { try encodeValue(encoder) }
}
