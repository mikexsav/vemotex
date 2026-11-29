import Foundation

struct OperatorUser: Codable { let code: String; let name: String; let role: String }
struct LoginResponse: Codable { let token: String; let user: OperatorUser }
struct Workspace: Codable {
    let runs: [RunSummary]
    let jobs: [Job]
    let episodes: [Episode]
    let employees: [OperatorUser]
    let test_catalog: [TestScenario]
    let routes: [RouteTask]
    let notifications: [RouteNotification]
    let route_pairs: [RoutePair]
    let simulator_available: Bool
    let user: OperatorUser
}
struct Score: Codable { let total: Double; let deliveries: Int; let episodes: [ScoreEpisode]; let blocks: [String: Double] }
struct ScoreEpisode: Codable { let type: String; let block: String?; let t_start: Double; let t_end: Double?; let x: Double?; let y: Double?; let cost: Double? }
struct RunSummary: Codable, Identifiable {
    let id: String; let family: String; let scenario: String; let imported_at: String; let started_at: String?; let actor: String
    let score: Score; let duration: Double; let trips: [Trip]; let distance: Double; let mean_speed: Double; let max_speed: Double; let max_pose_error: Double?; let ticks: Int; let end_reason: String?
}
struct Trip: Codable, Identifiable {
    let id: String; let from: String; let to: String; let delivered: Bool; let reason: String?
    let t_start: Double?; let t_end: Double?; let distance: Double; let mean_speed: Double; let max_speed: Double; let max_pose_error: Double?; let stops: Int
}
struct Episode: Codable, Identifiable {
    let id: String; let run_id: String; let scenario: String; let family: String
    let type: String; let block: String?; let t_start: Double; let t_end: Double?; let x: Double?; let y: Double?; let cost: Double?; let confirmation: Confirmation?
}
struct Confirmation: Codable { let actor: String; let created_at: String }
struct Job: Codable, Identifiable { let id: String; let scenario: String; let status: String; let seed: Int; let run_id: String?; let error: String? }
struct RouteTask: Codable, Identifiable {
    let id: String; let origin: String; let destination: String; let round_trip: Int; let scenario: String; let seed: Int; let `operator`: String; let status: String; let created_at: String
    let outbound_run: String?; let return_run: String?; let error: String?
}
struct RouteNotification: Codable, Identifiable { let id: Int; let route_id: String?; let kind: String; let message: String; let created_at: String; let read_at: String? }
struct TestScenario: Codable, Identifiable { let id: String; let title: String; let source: String; let description: String }
struct JobLaunch: Encodable { let scenario: String; let controller: String; let seed: Int }
struct JobLaunchResponse: Decodable { let job_id: String }
struct ImportPayload: Encodable { let report: String; let log: String }
struct ImportResponse: Decodable { let run_id: String }
struct RoutePair: Codable, Hashable { let origin: String; let destination: String; let scenario: String }
struct RunDetail: Codable { let header: LogHeader; let ticks: [Tick] }
struct LogHeader: Codable { let map: SiteMap; let points: [String: MapPoint]; let missions: [Mission]; let dt: Double }
struct SiteMap: Codable { let bounds: [Double]; let drivable: [[[Double]]]; let buildings: [Building]; let zones: [Zone] }
struct Building: Codable { let id: String; let polygon: [[Double]] }
struct Zone: Codable { let type: String; let polygon: [[Double]] }
struct MapPoint: Codable { let x: Double; let y: Double }
struct Mission: Codable { let id: String; let from: String; let to: String }
struct Tick: Codable { let t: Double; let x: Double; let y: Double; let th: Double; let v: Double; let st: String; let pe: [Double]?; let m: String?; let peds: [[Double]]?; let nt: String? }
struct Preferences: Codable, Equatable {
    var route = true; var estimate = true; var pedestrians = true; var zones = true; var labels = true
    var speed = 10; var step = 5; var pause_critical = true
}
struct RouteCreate: Codable { let origin: String; let destination: String; let scenario: String; let round_trip: Bool; let seed: Int; let `operator`: String? }

func scenarioName(_ id: String) -> String {
    ["01_clear":"Ясная погода", "02_gnss_shadow":"Тень ГНСС", "03_fog_snow":"Туман и снег", "04_busy_yard":"Оживлённый двор", "v_unknown_start":"Неизвестная начальная позиция", "v_blackout":"Потеря ориентиров", "v_lidar_30":"Слепой сектор лидара", "v_combined":"Неизвестный старт и слепой сектор"][id] ?? id
}
func placeName(_ id: String) -> String {
    ["warehouse":"Склад", "shop_a":"Цех А", "shop_b":"Цех Б", "charger":"Зарядка"][id] ?? id
}
func routeStatus(_ id: String) -> String {
    ["draft":"Черновик", "outbound_running":"Выполняется", "awaiting_return":"Ожидает возврата", "return_running":"Возвращается", "completed":"Завершён", "failed":"Ошибка", "cancelled":"Отменён"][id] ?? id
}
func episodeName(_ id: String) -> String {
    ["pose_error":"Ошибка локализации", "gnss_loss":"Потеря GNSS", "collision":"Столкновение", "near_miss":"Опасное сближение", "speed_limit":"Превышение скорости", "forbidden":"Запретная зона", "pedestrian":"Пешеход рядом", "person_close_pass":"Опасное сближение с человеком", "estop":"Аварийная остановка"][id] ?? id.replacingOccurrences(of: "_", with: " ").capitalized
}
func durationText(_ seconds: Double) -> String {
    let n = max(0, Int(seconds)); return String(format: "%02d:%02d", n/60, n%60)
}
func compactDate(_ raw: String?) -> String {
    guard let raw, !raw.isEmpty else { return "—" }
    let formatter = ISO8601DateFormatter()
    formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
    let date = formatter.date(from: raw) ?? ISO8601DateFormatter().date(from: raw)
    guard let date else { return raw.prefix(16).replacingOccurrences(of: "T", with: " ") }
    return date.formatted(.dateTime.day().month(.abbreviated).hour().minute().locale(Locale(identifier: "ru_RU")))
}
