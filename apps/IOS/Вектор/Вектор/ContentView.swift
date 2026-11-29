import SwiftUI

struct ContentView: View {
    @StateObject private var store = AppStore()
    @Environment(\.scenePhase) private var scenePhase
    var body: some View {
        Group {
            if store.restoringSession { ProgressView("Подключение к VeMOtex").frame(maxWidth:.infinity,maxHeight:.infinity).background(VektorStyle.page) }
            else if store.isAuthenticated { MainTabs().environmentObject(store) }
            else { LoginView().environmentObject(store) }
        }
        .tint(VektorStyle.blue)
        .preferredColorScheme(.light)
        .task { await store.start() }
        .onChange(of: scenePhase) { _, phase in if phase == .active && store.isAuthenticated { Task { await store.refresh() } } }
        .alert("VeMOtex", isPresented: Binding(get: { store.error != nil }, set: { if !$0 { store.error = nil } })) {
            Button("Понятно", role: .cancel) { store.error = nil }
        } message: { Text(store.error ?? "") }
    }
}

private struct LoginView: View {
    @EnvironmentObject var store: AppStore
    @State private var code = ""
    @State private var password = ""
    @State private var showPassword = false
    @State private var showServer = false
    var body: some View {
        ZStack {
            VektorStyle.page.ignoresSafeArea()
            ScrollView {
                VStack(alignment:.leading,spacing:0) {
                    BrandMark(width:140).padding(.top,32)
                    Spacer(minLength:32)
                    Text("Вход").font(.system(size:34,weight:.bold,design:.default)).tracking(-0.5).foregroundStyle(VektorStyle.ink)
                    Text("Оператор автономной логистики").font(.title3).foregroundStyle(VektorStyle.muted)
                    Text("Проект Mirutex · amr-sim").font(.caption).foregroundStyle(VektorStyle.muted).padding(.vertical,24)
                    VStack(spacing:12) {
                        HStack { Image(systemName:"envelope").frame(width:25); TextField("Код сотрудника",text:$code).textContentType(.username).textInputAutocapitalization(.never).autocorrectionDisabled() }
                            .loginField()
                        HStack { Image(systemName:"lock").frame(width:25); Group { if showPassword { TextField("Пароль",text:$password) } else { SecureField("Пароль",text:$password) } }.textContentType(.password)
                            Button { showPassword.toggle() } label: { Image(systemName:showPassword ? "eye.slash" : "eye") }.accessibilityLabel(showPassword ? "Скрыть пароль" : "Показать пароль") }
                            .loginField()
                        Button { Task { await store.login(code:code,password:password) } } label: {
                            Group { if store.busy { ProgressView().tint(.white) } else { Text("Войти") } }
                                .frame(maxWidth:.infinity).frame(height:54)
                        }.buttonStyle(.borderedProminent).controlSize(.large).disabled(code.isEmpty || password.isEmpty || store.busy)
                        Button("Войти в демо-режиме") { Task { await store.login(code:"оп",password:"2026") } }
                            .frame(maxWidth:.infinity).frame(height:50)
                            .background(VektorStyle.blue.opacity(0.08),in:RoundedRectangle(cornerRadius:5))
                            .disabled(store.busy)
                    }
                    Spacer(minLength:60)
                    Button("Настроить сервер") { showServer = true }.font(.subheadline).frame(maxWidth:.infinity)
                }.padding(.horizontal,26).frame(maxWidth:520).frame(maxWidth:.infinity)
            }
        }.sheet(isPresented:$showServer) { ServerSheet().environmentObject(store) }
    }
}
private extension View {
    func loginField() -> some View {
        self.font(.body).foregroundStyle(VektorStyle.muted).padding(.horizontal,16).frame(height:56)
            .background(.white,in:RoundedRectangle(cornerRadius:5))
            .overlay(RoundedRectangle(cornerRadius:5).stroke(Color.gray.opacity(0.16)))
    }
}
private struct LoginIllustration: View {
    var body: some View {
        GeometryReader { g in
            ZStack {
                RoundedRectangle(cornerRadius:5).fill(.white)
                Path { p in p.move(to:CGPoint(x:10,y:g.size.height*0.7)); p.addCurve(to:CGPoint(x:g.size.width-10,y:g.size.height*0.3),control1:CGPoint(x:g.size.width*0.43,y:g.size.height*0.9),control2:CGPoint(x:g.size.width*0.55,y:g.size.height*0.1)) }
                    .stroke(VektorStyle.blue,style:StrokeStyle(lineWidth:4,dash:[8,7]))
                Image(systemName:"shippingbox.fill").font(.system(size:42)).foregroundStyle(VektorStyle.ink).position(x:g.size.width*0.18,y:g.size.height*0.6)
                Image(systemName:"building.2.fill").font(.system(size:57)).foregroundStyle(VektorStyle.blue.opacity(0.7)).position(x:g.size.width*0.82,y:g.size.height*0.38)
                Image(systemName:"truck.box.fill").font(.system(size:43)).foregroundStyle(VektorStyle.blue).position(x:g.size.width*0.52,y:g.size.height*0.55)
            }
        }.accessibilityHidden(true)
    }
}
private struct ServerSheet: View {
    @EnvironmentObject var store: AppStore
    @Environment(\.dismiss) var dismiss
    @State private var address = ""
    var body: some View {
        NavigationStack {
            Form {
                Section("HTTPS-адрес API") { TextField("https://example.com",text:$address).textInputAutocapitalization(.never).autocorrectionDisabled().keyboardType(.URL) }
                Section { Text("Смена сервера завершает текущий сеанс. Используйте адрес доверенного сервера VeMOtex.").font(.footnote).foregroundStyle(.secondary) }
            }.navigationTitle("Сервер").navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement:.cancellationAction) { Button("Отмена") { dismiss() } }
                    ToolbarItem(placement:.confirmationAction) { Button("Сохранить") { if store.setServer(address) { dismiss() } } }
                }
        }.onAppear { address = store.serverURL }
    }
}
private struct MainTabs: View {
    @EnvironmentObject var store: AppStore
    var body: some View {
        TabView {
            NavigationStack { HomeScreen() }.tint(VektorStyle.blue).tabItem { Label("Главная",systemImage:"house.fill") }
            NavigationStack { RunsScreen() }.tint(VektorStyle.blue).tabItem { Label("Прогоны",systemImage:"map") }
            NavigationStack { TripsScreen() }.tint(VektorStyle.blue).tabItem { Label("Рейсы",systemImage:"arrow.left.arrow.right") }
            NavigationStack { EpisodesScreen() }.tint(VektorStyle.blue).tabItem { Label("Эпизоды",systemImage:"exclamationmark.triangle") }
            NavigationStack { MoreScreen() }.tint(VektorStyle.blue).tabItem { Label("Ещё",systemImage:"ellipsis") }
        }.background(VektorStyle.page)
            .toolbarBackground(VektorStyle.nav, for: .tabBar)
            .toolbarBackground(.visible, for: .tabBar)
            .toolbarColorScheme(.dark, for: .tabBar)
            .tint(.white)
    }
}

private struct HomeScreen: View {
    @EnvironmentObject var store: AppStore
    var body: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:16) {
                PageHeader(title:"Главная",user:store.user)
                if let job = store.workspace?.jobs.first(where:{["queued","running"].contains($0.status)}) {
                    Surface { Label("Симуляция: \(job.scenario) · \(job.status == "running" ? "выполняется" : "в очереди")",systemImage:"waveform.path").font(.subheadline.weight(.medium)).foregroundStyle(VektorStyle.blue) }
                }
                if let route = store.workspace?.routes.first(where: { ["outbound_running", "return_running", "awaiting_return"].contains($0.status) }) {
                    SectionCaption(title:"Текущий маршрут")
                    RouteCard(route:route)
                    Text("Статус обновляется с сервера. Траектория появится после завершения прогона.")
                        .font(.caption).foregroundStyle(.secondary)
                }
                if let run = store.workspace?.runs.first {
                    HomeRunCard(run:run)
                    SectionCaption(title:"Последние рейсы")
                    ForEach(Array(run.trips.prefix(2))) { trip in
                        NavigationLink { TripDetailScreen(run:run,trip:trip) } label: { TripRow(trip:trip,run:run) }.buttonStyle(.plain)
                    }
                    SectionCaption(title:"Последние эпизоды")
                    let episodes = store.workspace?.episodes.filter{$0.run_id == run.id}.prefix(2) ?? []
                    if episodes.isEmpty { Surface { Text("Штрафных эпизодов в последнем прогоне нет").foregroundStyle(.secondary) } }
                    else { ForEach(Array(episodes)) { episode in EpisodeRow(episode:episode) } }
                } else {
                    EmptyPanel(icon:"map",title:"Прогонов пока нет",explanation:"После запуска сценария здесь появятся карта площадки, рейсы и эпизоды.")
                }
                if let updated = store.lastUpdated { Text("\(store.online ? "На связи" : "Нет связи") · обновлено \(updated.formatted(date:.omitted,time:.shortened))").font(.caption).foregroundStyle(store.online ? VektorStyle.green : VektorStyle.red) }
            }.padding(18).frame(maxWidth:700).frame(maxWidth:.infinity)
        }.background(VektorStyle.page).refreshable { await store.refresh() }.toolbar(.hidden,for:.navigationBar)
    }
}
private struct HomeRunCard: View {
    @EnvironmentObject var store: AppStore
    let run: RunSummary
    var body: some View {
        NavigationLink { RunDetailScreen(run:run) } label: {
            Surface {
                VStack(alignment:.leading,spacing:12) {
                    if let detail = store.details[run.id] { RunMapView(detail:detail,index:detail.ticks.count-1,preferences:store.preferences) }
                    else { MapPlaceholder(loading:store.loadingRuns.contains(run.id)) }
                    HStack {
                        VStack(alignment:.leading,spacing:4) {
                            Text(scenarioName(run.scenario)).font(.headline)
                            Text("Последний завершённый прогон · \(compactDate(run.started_at ?? run.imported_at))").font(.caption).foregroundStyle(.secondary)
                        }
                        Spacer()
                        StatusPill(title:"\(run.score.total.formatted(.number.precision(.fractionLength(1)))) / 100",color:VektorStyle.blue)
                        Image(systemName:"chevron.right").font(.caption).foregroundStyle(.secondary)
                    }
                }
            }
        }.buttonStyle(.plain).task { await store.loadRun(run.id) }
    }
}
private struct MapPlaceholder: View {
    let loading: Bool
    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius:5).fill(VektorStyle.blue.opacity(0.06))
            VStack(spacing:8) { if loading { ProgressView() } else { Image(systemName:"map").font(.largeTitle) }; Text(loading ? "Загружаем карту" : "Карта прогона").font(.caption) }.foregroundStyle(VektorStyle.blue)
        }.aspectRatio(1.25,contentMode:.fit)
    }
}

private struct RunsScreen: View {
    @EnvironmentObject var store: AppStore
    @State private var search = ""
    var filtered: [RunSummary] { (store.workspace?.runs ?? []).filter{search.isEmpty || $0.scenario.localizedCaseInsensitiveContains(search) || $0.id.localizedCaseInsensitiveContains(search)} }
    var body: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:14) {
                PageHeader(title:"Прогоны",user:store.user)
                TextField("Поиск прогонов",text:$search).searchField()
                if filtered.isEmpty { EmptyPanel(icon:"map",title:"Прогоны не найдены",explanation:"Проверьте поиск или запустите сценарий на сервере.") }
                ForEach(filtered) { run in NavigationLink { RunDetailScreen(run:run) } label: { RunRow(run:run) }.buttonStyle(.plain) }
            }.padding(18).frame(maxWidth:700).frame(maxWidth:.infinity)
        }.background(VektorStyle.page).refreshable { await store.refresh() }.toolbar(.hidden,for:.navigationBar)
    }
}
private extension View {
    func searchField() -> some View { self.padding(13).background(.white,in:RoundedRectangle(cornerRadius:5)) }
}
private struct RunRow: View {
    let run: RunSummary
    var body: some View {
        Surface {
            HStack {
                VStack(alignment:.leading,spacing:6) {
                    Text("#\(run.id.prefix(6))").font(.headline)
                    Text(scenarioName(run.scenario)+" · "+run.scenario).font(.subheadline).foregroundStyle(.secondary)
                    Text("\(run.score.deliveries) доставок · \(durationText(run.duration))").font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                VStack(alignment:.trailing,spacing:6) {
                    StatusPill(title:"\(run.score.total.formatted(.number.precision(.fractionLength(1)))) балла",color:run.score.total > 0 ? VektorStyle.green : VektorStyle.red)
                    Text(compactDate(run.started_at ?? run.imported_at)).font(.caption2).foregroundStyle(.secondary)
                }
                Image(systemName:"chevron.right").font(.caption).foregroundStyle(.secondary)
            }
        }
    }
}
private struct RunDetailScreen: View {
    @EnvironmentObject var store: AppStore
    let run: RunSummary
    @State private var index = 0
    @State private var playing = false
    @State private var exportFile: URL?
    @Environment(\.scenePhase) private var scenePhase
    var detail: RunDetail? { store.details[run.id] }
    var current: Tick? { guard let detail, !detail.ticks.isEmpty else { return nil }; return detail.ticks[min(index,detail.ticks.count-1)] }
    var body: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:16) {
                HStack { Text(scenarioName(run.scenario)).font(.title.bold()); Spacer(); StatusPill(title:"\(run.score.total.formatted(.number.precision(.fractionLength(1)))) / 100",color:VektorStyle.blue) }
                Text("\(run.scenario) · #\(run.id.prefix(8)) · \(compactDate(run.started_at ?? run.imported_at))").font(.subheadline).foregroundStyle(.secondary)
                if let detail, !detail.ticks.isEmpty {
                    RunMapView(detail:detail,index:index,preferences:store.preferences)
                    HStack(spacing:12) {
                        Button { playing.toggle() } label: { Image(systemName:playing ? "pause.fill" : "play.fill").frame(width:42,height:42) }
                            .buttonStyle(.borderedProminent).clipShape(Circle()).accessibilityLabel(playing ? "Пауза" : "Воспроизвести")
                        Text(durationText(current?.t ?? 0)).font(.caption.monospacedDigit())
                        Slider(value:Binding(get:{Double(index)},set:{index=Int($0)}),in:0...Double(max(detail.ticks.count-1,1)),step:1).accessibilityLabel("Позиция воспроизведения")
                        Text(durationText(run.duration)).font(.caption.monospacedDigit())
                    }
                    HStack { Label(current.map{statusName($0.st)} ?? "—",systemImage:"location.fill"); Spacer(); Text("\((abs(current?.v ?? 0)*3.6).formatted(.number.precision(.fractionLength(1)))) км/ч") }.font(.subheadline).foregroundStyle(VektorStyle.ink)
                    if let missionID = current?.m, let mission = detail.header.missions.first(where:{$0.id == missionID}) {
                        Text("\(placeName(mission.from)) → \(placeName(mission.to))").font(.subheadline).foregroundStyle(.secondary)
                    }
                    Text("Воспроизведение сохранённого лога · карта обновляется по кадрам симуляции").font(.caption).foregroundStyle(.secondary)
                } else { MapPlaceholder(loading:store.loadingRuns.contains(run.id)) }
                HStack(spacing:8) {
                    MetricTile(title:"Длительность",value:durationText(run.duration),icon:"clock")
                    MetricTile(title:"Доставки",value:"\(run.score.deliveries)",icon:"shippingbox")
                }
                HStack(spacing:8) {
                    MetricTile(title:"Дистанция",value:"\(run.distance.formatted(.number.precision(.fractionLength(0)))) м",icon:"point.topleft.down.curvedto.point.bottomright.up")
                    MetricTile(title:"Макс. ошибка",value:run.max_pose_error.map{"\($0.formatted(.number.precision(.fractionLength(2)))) м"} ?? "нет оценки",icon:"scope")
                }
                SectionCaption(title:"Рейсы")
                ForEach(run.trips) { trip in NavigationLink { TripDetailScreen(run:run,trip:trip) } label: { TripRow(trip:trip,run:run) }.buttonStyle(.plain) }
                SectionCaption(title:"Эпизоды")
                let episodes = store.workspace?.episodes.filter{$0.run_id == run.id} ?? []
                if episodes.isEmpty { Surface { Text("Штрафных эпизодов нет").foregroundStyle(.secondary) } }
                else { ForEach(episodes) { episode in EpisodeRow(episode:episode) } }
            }.padding(18).frame(maxWidth:700).frame(maxWidth:.infinity)
        }
        .background(VektorStyle.page).navigationTitle("Прогон").navigationBarTitleDisplayMode(.inline)
        .task { await store.loadRun(run.id) }
        .task(id:playing) {
            guard playing else { return }
            while !Task.isCancelled && playing {
                try? await Task.sleep(for:.milliseconds(100))
                guard let detail, !detail.ticks.isEmpty else { playing = false; return }
                let previousTime = detail.ticks[min(index, detail.ticks.count-1)].t
                let nextIndex = min(index+max(1,store.preferences.speed),detail.ticks.count-1)
                let nextTime = detail.ticks[nextIndex].t
                if store.preferences.pause_critical,
                   let event = (store.workspace?.episodes ?? []).first(where: { $0.run_id == run.id && ($0.cost ?? 0) <= -2 && $0.t_start > previousTime && $0.t_start <= nextTime }) {
                    index = detail.ticks.firstIndex(where: { $0.t >= event.t_start }) ?? nextIndex
                    playing = false
                } else {
                    index = nextIndex
                    if index >= detail.ticks.count-1 { playing = false }
                }
            }
        }
        .onDisappear { playing = false }
        .onChange(of:scenePhase) { _, phase in if phase != .active { playing = false } }
        .toolbar {
            ToolbarItem(placement:.topBarTrailing) {
                Menu("Экспорт",systemImage:"square.and.arrow.up") {
                    Button("Отчёт JSON") { Task { exportFile = await store.exportRun(run,kind:"json") } }
                    Button("Лог JSONL") { Task { exportFile = await store.exportRun(run,kind:"jsonl") } }
                }
            }
        }
        .sheet(item:Binding(get:{exportFile.map{ShareItem(url:$0)}},set:{exportFile=$0?.url})) { item in
            NavigationStack { ShareLink(item:item.url) { Label("Поделиться файлом",systemImage:"square.and.arrow.up") }.padding().navigationTitle("Экспорт").toolbar { Button("Готово") { exportFile = nil } } }
                .presentationDetents([.medium])
        }
    }
}
private struct ShareItem: Identifiable { let url: URL; var id: URL { url } }
private func statusName(_ id:String) -> String { ["moving":"Движение","waiting":"Остановка","lost":"Потеря ориентации","arrived":"Прибытие","estop":"Аварийный стоп"][id] ?? id }

private struct TripRecord: Identifiable { let run: RunSummary; let trip: Trip; var id: String { run.id+":"+trip.id } }
private struct TripsScreen: View {
    @EnvironmentObject var store: AppStore
    @State private var filter = 0
    var records: [TripRecord] {
        let all = (store.workspace?.runs ?? []).flatMap{ run in run.trips.map{TripRecord(run:run,trip:$0)} }
        return all.filter{filter == 0 || (filter == 1 && $0.trip.delivered) || (filter == 2 && !$0.trip.delivered)}
    }
    var body: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:14) {
                PageHeader(title:"Рейсы",user:store.user)
                Picker("Фильтр рейсов",selection:$filter) { Text("Все").tag(0); Text("Доставлено").tag(1); Text("Остальные").tag(2) }.pickerStyle(.segmented)
                if records.isEmpty { EmptyPanel(icon:"shippingbox",title:"Рейсов нет",explanation:"Рейсы появятся после завершения прогона.") }
                ForEach(records) { item in NavigationLink { TripDetailScreen(run:item.run,trip:item.trip) } label: { TripRow(trip:item.trip,run:item.run) }.buttonStyle(.plain) }
            }.padding(18).frame(maxWidth:700).frame(maxWidth:.infinity)
        }.background(VektorStyle.page).refreshable { await store.refresh() }.toolbar(.hidden,for:.navigationBar)
    }
}
private struct TripRow: View {
    let trip: Trip; let run: RunSummary
    var body: some View {
        Surface {
            HStack(spacing:12) {
                Image(systemName:trip.delivered ? "checkmark.circle.fill" : "truck.box").font(.title2).foregroundStyle(trip.delivered ? VektorStyle.green : VektorStyle.blue)
                VStack(alignment:.leading,spacing:4) {
                    Text("\(placeName(trip.from)) → \(placeName(trip.to))").font(.subheadline.weight(.semibold)).foregroundStyle(VektorStyle.ink)
                    Text("\(scenarioName(run.scenario)) · \(trip.id) · \(durationText((trip.t_end ?? 0)-(trip.t_start ?? 0)))").font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                Image(systemName:"chevron.right").font(.caption).foregroundStyle(.secondary)
            }
        }
    }
}
private struct TripDetailScreen: View {
    @EnvironmentObject var store: AppStore
    let run: RunSummary; let trip: Trip
    var index: Int {
        guard let ticks=store.details[run.id]?.ticks else { return 0 }
        return ticks.firstIndex(where:{$0.t >= (trip.t_end ?? trip.t_start ?? 0)}) ?? max(0,ticks.count-1)
    }
    var body: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:14) {
                Text("\(placeName(trip.from)) → \(placeName(trip.to))").font(.title.bold())
                StatusPill(title:trip.delivered ? "Доставлено" : "Не доставлено",color:trip.delivered ? VektorStyle.green : VektorStyle.red)
                if let detail=store.details[run.id] { RunMapView(detail:detail,index:index,preferences:store.preferences) }
                else { MapPlaceholder(loading:store.loadingRuns.contains(run.id)) }
                HStack(spacing:8) {
                    MetricTile(title:"Средняя скорость",value:"\((trip.mean_speed*3.6).formatted(.number.precision(.fractionLength(1)))) км/ч",icon:"speedometer")
                    MetricTile(title:"Макс. скорость",value:"\((trip.max_speed*3.6).formatted(.number.precision(.fractionLength(1)))) км/ч",icon:"gauge.high")
                }
                HStack(spacing:8) {
                    MetricTile(title:"Дистанция",value:"\(trip.distance.formatted(.number.precision(.fractionLength(0)))) м",icon:"point.topleft.down.curvedto.point.bottomright.up")
                    MetricTile(title:"Остановки",value:"\(trip.stops)",icon:"pause.circle")
                }
                if let reason=trip.reason, !trip.delivered { Text("Причина: \(reason)").font(.subheadline).foregroundStyle(VektorStyle.red) }
                Text("Данные сохранённого прогона \(run.scenario)").font(.caption).foregroundStyle(.secondary)
            }.padding(18).frame(maxWidth:700).frame(maxWidth:.infinity)
        }.background(VektorStyle.page).navigationTitle("Рейс \(trip.id)").navigationBarTitleDisplayMode(.inline).task { await store.loadRun(run.id) }
    }
}

private struct EpisodesScreen: View {
    @EnvironmentObject var store: AppStore
    @State private var filter = 0
    var items: [Episode] { (store.workspace?.episodes ?? []).filter{filter == 0 || (filter == 1 && $0.confirmation == nil) || (filter == 2 && $0.confirmation != nil)} }
    var body: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:14) {
                PageHeader(title:"Эпизоды",user:store.user)
                Picker("Фильтр эпизодов",selection:$filter) { Text("Все").tag(0); Text("Не приняты").tag(1); Text("Приняты").tag(2) }.pickerStyle(.segmented)
                if items.isEmpty { EmptyPanel(icon:"checkmark.shield",title:"Эпизодов нет",explanation:"Штрафные события из отчётов появятся здесь.") }
                ForEach(items) { episode in EpisodeRow(episode:episode) }
            }.padding(18).frame(maxWidth:700).frame(maxWidth:.infinity)
        }.background(VektorStyle.page).refreshable { await store.refresh() }.toolbar(.hidden,for:.navigationBar)
    }
}
private struct EpisodeRow: View {
    @EnvironmentObject var store: AppStore
    let episode: Episode
    @State private var expanded = false
    var body: some View {
        Surface {
            VStack(alignment:.leading,spacing:12) {
                Button { withAnimation(.snappy) { expanded.toggle() } } label: {
                    HStack(spacing:12) {
                        Image(systemName:"exclamationmark.triangle.fill").font(.title2).foregroundStyle(VektorStyle.red)
                        VStack(alignment:.leading,spacing:4) {
                            Text(episodeName(episode.type)).font(.subheadline.weight(.semibold)).foregroundStyle(VektorStyle.ink)
                            Text("\(scenarioName(episode.scenario)) · \(durationText(episode.t_start))").font(.caption).foregroundStyle(.secondary)
                        }
                        Spacer()
                        StatusPill(title:episode.confirmation == nil ? "Не принят" : "Принят",color:episode.confirmation == nil ? VektorStyle.red : VektorStyle.green)
                        Image(systemName:expanded ? "chevron.up" : "chevron.down").font(.caption).foregroundStyle(.secondary)
                    }
                }.buttonStyle(.plain)
                if expanded {
                    Divider()
                    if let detail=store.details[episode.run_id] {
                        let index=detail.ticks.firstIndex(where:{$0.t >= episode.t_start}) ?? 0
                        RunMapView(detail:detail,index:index,preferences:store.preferences)
                    } else { MapPlaceholder(loading:store.loadingRuns.contains(episode.run_id)) }
                    HStack {
                        Text("Время: \(durationText(episode.t_start))–\(durationText(episode.t_end ?? episode.t_start))")
                        Spacer()
                        if let cost=episode.cost { Text("Штраф: \(cost.formatted(.number.precision(.fractionLength(1))))") }
                    }.font(.caption).foregroundStyle(.secondary)
                    if let accepted=episode.confirmation { Text("Принял: \(accepted.actor) · \(compactDate(accepted.created_at))").font(.caption).foregroundStyle(VektorStyle.green) }
                    else { Button("Принять эпизод") { Task { await store.acknowledge(episode) } }.buttonStyle(.borderedProminent).disabled(!store.online) }
                }
            }
        }.task(id:expanded) { if expanded { await store.loadRun(episode.run_id) } }
    }
}
private struct MoreScreen: View {
    @EnvironmentObject var store: AppStore
    @State private var showCreate = false
    @State private var showServer = false
    @State private var showLaunch = false
    @State private var showImport = false
    var body: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:16) {
                PageHeader(title:"Ещё",user:store.user)
                SectionCaption(title:"Быстрые действия")
                Surface {
                    VStack(spacing:0) {
                        Button { showCreate=true } label: { ActionRow(icon:"plus.circle",title:"Создать маршрут") }.disabled(!store.online || (store.workspace?.route_pairs.isEmpty ?? true))
                        if store.user?.role == "dispatcher" {
                            Divider()
                            Button { showLaunch=true } label: { ActionRow(icon:"play.circle",title:"Запустить прогон") }
                            Divider()
                            Button { showImport=true } label: { ActionRow(icon:"square.and.arrow.down",title:"Импортировать логи") }
                        }
                        Divider()
                        if let run=store.workspace?.runs.first { NavigationLink { RunDetailScreen(run:run) } label: { ActionRow(icon:"play.rectangle",title:"Открыть последний прогон") } }
                        else { ActionRow(icon:"play.rectangle",title:"Прогонов пока нет").foregroundStyle(.secondary) }
                        Divider()
                        Button { Task { await store.refresh() } } label: { ActionRow(icon:"arrow.clockwise",title:"Обновить данные") }
                    }.buttonStyle(.plain)
                }
                SectionCaption(title:"Маршруты")
                if (store.workspace?.routes ?? []).isEmpty { EmptyPanel(icon:"point.topleft.down.curvedto.point.bottomright.up",title:"Маршрутов пока нет",explanation:"Создайте маршрут из доступных пар площадки.") }
                else { ForEach(store.workspace?.routes ?? []) { route in RouteCard(route:route) } }
                SectionCaption(title:"Уведомления")
                if (store.workspace?.notifications ?? []).isEmpty { Surface { Text("Новых уведомлений нет").foregroundStyle(.secondary) } }
                else {
                    ForEach(Array((store.workspace?.notifications ?? []).prefix(10))) { note in
                        Button { Task { await store.markRead(note) } } label: {
                            Surface {
                                HStack(alignment:.top,spacing:10) {
                                    Image(systemName:note.read_at == nil ? "bell.badge.fill" : "bell").foregroundStyle(VektorStyle.blue)
                                    VStack(alignment:.leading,spacing:4) {
                                        Text(note.message).font(.subheadline).foregroundStyle(VektorStyle.ink)
                                        Text(compactDate(note.created_at)).font(.caption).foregroundStyle(.secondary)
                                    }; Spacer()
                                }
                            }
                        }.buttonStyle(.plain)
                    }
                }
                SectionCaption(title:"Настройки карты")
                Surface {
                    VStack(spacing:0) {
                        SettingsToggle(title:"Маршрут",icon:"point.topleft.down.curvedto.point.bottomright.up",value:$store.preferences.route)
                        SettingsToggle(title:"Оценка позиции",icon:"location",value:$store.preferences.estimate)
                        SettingsToggle(title:"Пешеходы",icon:"figure.walk",value:$store.preferences.pedestrians)
                        SettingsToggle(title:"Зоны",icon:"exclamationmark.triangle",value:$store.preferences.zones)
                        SettingsToggle(title:"Подписи",icon:"textformat",value:$store.preferences.labels)
                    }
                }
                SectionCaption(title:"Воспроизведение")
                Surface {
                    VStack(alignment:.leading,spacing:12) {
                        Picker("Скорость",selection:$store.preferences.speed) { Text("1×").tag(1); Text("5×").tag(5); Text("10×").tag(10); Text("25×").tag(25) }.pickerStyle(.segmented)
                        Toggle("Пауза на критических событиях",isOn:$store.preferences.pause_critical).font(.subheadline)
                    }
                }
                SectionCaption(title:"Профиль")
                Surface {
                    VStack(alignment:.leading,spacing:12) {
                        HStack { Image(systemName:"person.crop.circle.fill").font(.largeTitle).foregroundStyle(VektorStyle.blue); VStack(alignment:.leading) { Text(store.user?.name ?? "Сотрудник").font(.headline); Text("\(store.user?.code ?? "") · \(store.user?.role == "dispatcher" ? "Диспетчер" : "Оператор")").font(.caption).foregroundStyle(.secondary) } }
                        Divider()
                        Button("Адрес сервера") { showServer=true }
                        Button("Выйти",role:.destructive) { Task { await store.logout() } }
                    }
                }
            }.padding(18).frame(maxWidth:700).frame(maxWidth:.infinity)
        }.background(VektorStyle.page).refreshable { await store.refresh() }.toolbar(.hidden,for:.navigationBar)
            .sheet(isPresented:$showCreate) { CreateRouteSheet().environmentObject(store) }
            .sheet(isPresented:$showLaunch) { LaunchRunSheet().environmentObject(store) }
            .sheet(isPresented:$showImport) { ImportLogsSheet().environmentObject(store) }
            .sheet(isPresented:$showServer) { ServerSheet().environmentObject(store) }
            .onChange(of:store.preferences.route) { _,_ in savePrefs() }
            .onChange(of:store.preferences.estimate) { _,_ in savePrefs() }
            .onChange(of:store.preferences.pedestrians) { _,_ in savePrefs() }
            .onChange(of:store.preferences.zones) { _,_ in savePrefs() }
            .onChange(of:store.preferences.labels) { _,_ in savePrefs() }
            .onChange(of:store.preferences.speed) { _,_ in savePrefs() }
            .onChange(of:store.preferences.pause_critical) { _,_ in savePrefs() }
    }
    private func savePrefs() { Task { await store.savePreferences() } }
}
private struct ActionRow: View {
    let icon:String; let title:String
    var body: some View { HStack(spacing:14) { Image(systemName:icon).font(.title3).frame(width:28).foregroundStyle(VektorStyle.ink); Text(title).font(.subheadline).foregroundStyle(VektorStyle.ink); Spacer(); Image(systemName:"chevron.right").font(.caption).foregroundStyle(.secondary) }.frame(minHeight:48) }
}
private struct SettingsToggle: View {
    let title:String; let icon:String; @Binding var value:Bool
    var body: some View { Toggle(isOn:$value) { Label(title,systemImage:icon).font(.subheadline).foregroundStyle(VektorStyle.ink) }.tint(VektorStyle.blue).padding(.vertical,5) }
}
private struct RouteCard: View {
    @EnvironmentObject var store:AppStore
    let route:RouteTask
    @State private var confirmAction:String?
    var permitted:Bool { store.user?.role == "dispatcher" || route.operator == store.user?.code }
    var body: some View {
        Surface {
            VStack(alignment:.leading,spacing:9) {
                HStack { Text("\(placeName(route.origin)) → \(placeName(route.destination))").font(.headline); Spacer(); StatusPill(title:routeStatus(route.status),color:route.status == "failed" ? VektorStyle.red : VektorStyle.blue) }
                Text("#\(route.id.prefix(6)) · \(route.scenario) · оператор \(route.operator)").font(.caption).foregroundStyle(.secondary)
                if route.round_trip == 1 { Text("С обратным плечом").font(.caption).foregroundStyle(.secondary) }
                if let error=route.error { Text(error).font(.caption).foregroundStyle(VektorStyle.red) }
                HStack(spacing:10) {
                    if permitted && route.status == "draft" { Button("Запустить") { confirmAction="start" }.buttonStyle(.borderedProminent).disabled(!store.online || store.workspace?.simulator_available != true) }
                    if permitted && route.status == "awaiting_return" { Button("Подтвердить возврат") { confirmAction="confirm-return" }.buttonStyle(.borderedProminent).disabled(!store.online || store.workspace?.simulator_available != true) }
                    if permitted && ["draft","awaiting_return"].contains(route.status) { Button("Отменить",role:.destructive) { confirmAction="cancel" }.buttonStyle(.bordered).disabled(!store.online) }
                }
                if let id=route.outbound_run, let run=store.workspace?.runs.first(where:{$0.id == id}) { NavigationLink("Открыть прямой прогон") { RunDetailScreen(run:run) }.font(.subheadline) }
                if let id=route.return_run, let run=store.workspace?.runs.first(where:{$0.id == id}) { NavigationLink("Открыть обратный прогон") { RunDetailScreen(run:run) }.font(.subheadline) }
            }
        }.confirmationDialog("Действие с маршрутом",isPresented:Binding(get:{confirmAction != nil},set:{if !$0 {confirmAction=nil}}),titleVisibility:.visible) {
            if let action=confirmAction {
                Button(action == "start" ? "Запустить маршрут" : action == "cancel" ? "Отменить маршрут" : "Отправить обратно",role:action == "cancel" ? .destructive : nil) {
                    confirmAction=nil; Task { await store.routeAction(route,action) }
                }
            }
        } message: { Text("Действие изменит состояние маршрута на сервере.") }
    }
}
private struct CreateRouteSheet: View {
    @EnvironmentObject var store:AppStore
    @Environment(\.dismiss) var dismiss
    @State private var pairIndex=0
    @State private var roundTrip=false
    @State private var employee=""
    var pairs:[RoutePair] { store.workspace?.route_pairs ?? [] }
    var eligibleRoundTrip:Bool {
        guard pairs.indices.contains(pairIndex) else { return false }
        let p=pairs[pairIndex]; return pairs.contains(where:{$0.origin == p.destination && $0.destination == p.origin && $0.scenario == p.scenario})
    }
    var operators:[OperatorUser] { (store.workspace?.employees ?? []).filter{$0.role == "operator"} }
    var body: some View {
        NavigationStack {
            Form {
                Section("Доступный путь") {
                    if pairs.isEmpty { Text("Сервер не предоставляет доступных пар").foregroundStyle(.secondary) }
                    else { Picker("Маршрут",selection:$pairIndex) { ForEach(pairs.indices,id:\.self) { i in Text("\(placeName(pairs[i].origin)) → \(placeName(pairs[i].destination)) · \(pairs[i].scenario)").tag(i) } } }
                    Toggle("Обратный путь",isOn:$roundTrip).disabled(!eligibleRoundTrip)
                    if !eligibleRoundTrip { Text("Для выбранного сценария обратный путь недоступен").font(.caption).foregroundStyle(.secondary) }
                }
                if store.user?.role == "dispatcher" {
                    Section("Оператор") { Picker("Назначить",selection:$employee) { ForEach(operators,id:\.code) { op in Text(op.name).tag(op.code) } } }
                }
                Section { Text("Маршрут создаётся как черновик. Запуск производится отдельным действием.").font(.footnote).foregroundStyle(.secondary) }
            }.navigationTitle("Новый маршрут").navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement:.cancellationAction) { Button("Отмена") { dismiss() } }
                    ToolbarItem(placement:.confirmationAction) { Button("Создать") { guard pairs.indices.contains(pairIndex) else {return}; let pair=pairs[pairIndex]; Task { await store.createRoute(pair:pair,roundTrip:roundTrip,assigned:store.user?.role == "dispatcher" ? employee : nil); dismiss() } }.disabled(!store.online || pairs.isEmpty || (store.user?.role == "dispatcher" && employee.isEmpty)) }
                }
        }.onAppear { employee=operators.first?.code ?? "" }
            .onChange(of:pairIndex) { _,_ in if !eligibleRoundTrip { roundTrip=false } }
    }
}
