const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=(v,n=1)=>Number.isFinite(v)?Number(v).toFixed(n):'—';
const elapsed=v=>Math.floor((v||0)/60)+':'+String(Math.floor((v||0)%60)).padStart(2,'0');
const kmh=v=>fmt(Math.abs(Number(v))*3.6,1)+' км/ч';
const date=v=>v?new Date(v).toLocaleString('ru-RU',{day:'2-digit',month:'2-digit',year:'2-digit',hour:'2-digit',minute:'2-digit'}):'—';
const scenarios={'01_clear':'Ясная погода','02_gnss_shadow':'Тень ГНСС','03_fog_snow':'Туман и снег','04_busy_yard':'Оживлённый двор'};
const places={warehouse:'Склад',shop_a:'Цех А',shop_b:'Цех Б',charger:'Зарядная станция'};
const labels={localized:'Положение определено',moving:'Движение',waiting:'Остановка',lost:'Потеря ориентации',estop:'Аварийная остановка',arrived:'Прибытие',queued:'В очереди',running:'Выполняется',completed:'Завершён',failed:'Ошибка',delivered:'Доставлено',off_target:'Вне точки доставки',timeout:'Истёк дедлайн',not_picked_up:'Груз не забран',not_finished:'Не завершён',pose_error:'Ошибка оценки позы',person_near_fast:'Скорость рядом с человеком',person_fast:'Скорость рядом с человеком',person_close_pass:'Опасное сближение',out_of_drivable:'Выезд за проезд',forbidden_zone:'Запрещённая зона',overspeed:'Превышение скорости',collision:'Столкновение',person_contact_moving:'Контакт с пешеходом',status_mismatch:'Несогласованный статус',object_contact:'Контакт с препятствием',estop_no_object:'Необоснованный E-STOP'};
const family=f=>({vector:'VeMOtex',baseline:'Базовый',import:'Импорт',engineering:'VeMOtex · инженерный тест'}[f]||f);
const badge=(status,text)=>'<span class="badge '+esc(status)+'">'+esc(text||labels[status]||status)+'</span>';
const empty=t=>'<div class="empty">'+esc(t)+'</div>';
const route=m=>(places[m.from]||m.from||'—')+' → '+(places[m.to]||m.to||'—');
const defaults={route:true,estimate:true,pedestrians:true,zones:true,labels:true,speed:10,step:5,pause_critical:true};
const S={user:null,runs:[],jobs:[],episodes:[],trips:[],routes:[],notifications:[],employees:[],route_pairs:[],prefs:{...defaults},view:'home',run:null,selected:null,index:0,playing:false,online:false,objects:true,mapViews:{'home-map':{x:0,y:0,w:1000,h:680},'replay-map':{x:0,y:0,w:1000,h:680}},loading:false};
let toastTimer,frame=0,pollTimer,runRequest=0;
function setPending(element,pending){element.dataset.pending=String(pending);element.setAttribute('aria-busy',String(pending));element.disabled=pending;}
function toast(t){$('#toast').textContent=t;$('#toast').classList.remove('hidden');clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('#toast').classList.add('hidden'),5000);}
async function api(path,options={}){if(S.user&&!S.online&&options.method&&options.method!=='GET'&&path!=='/auth/logout')throw Error('Нет связи с сервером. Дождитесь восстановления подключения.');const response=await fetch('/api'+path,{...options,headers:{'Content-Type':'application/json',...options.headers},credentials:'same-origin',signal:AbortSignal.timeout(30000)});if(!response.ok){const result=await response.json().catch(()=>({}));if(response.status===401&&path!='/auth/login')showLogin();throw Error(typeof result.detail==='string'?result.detail:'Ошибка запроса: '+response.status);}return response.json();}
function showLogin(){setMenu(false);runRequest++;S.snapshot=null;S.run=null;S.selected=null;S.runs=[];S.jobs=[];S.trips=[];S.episodes=[];S.routes=[];S.notifications=[];S.online=false;S.user=null;S.playing=false;clearInterval(pollTimer);$('#app').classList.add('hidden');$('#login-screen').classList.remove('hidden');$('#login-password').value='';}
async function enter(user){S.user=user;$('#workspace-loading').classList.remove('hidden');$('#connection-error').classList.add('hidden');$('#login-screen').classList.add('hidden');$('#app').classList.remove('hidden');$('#profile-label').textContent=user.name+' · '+user.code;$('.avatar').textContent=user.role==='dispatcher'?'ДС':'ОП';$$('.dispatcher-only').forEach(el=>el.classList.toggle('hidden',user.role!=='dispatcher'));S.prefs=await api('/preferences');$('#speed').value=String(S.prefs.speed);populateSettings();syncMapControls();changeView('home');await refresh();$('#workspace-loading').classList.add('hidden');clearInterval(pollTimer);pollTimer=setInterval(refresh,4000);}
async function signIn(path, body) {
 const submit = $('#login-form [type="submit"]');
 const guest = $('#login-guest');
 if (submit.disabled) return;
 submit.disabled = guest.disabled = true;
 const message = $('#login-error');
 message.textContent = '';
 try {
  const session = await api(path, {method:'POST', body});
  $('#login-password').value = '';
  await enter(session.user);
 } catch (error) {
  message.textContent = error.message;
 } finally {
  submit.disabled = guest.disabled = false;
 }
}
$('#login-form').onsubmit = event => {
 event.preventDefault();
 signIn('/auth/login', JSON.stringify({
  code: $('#login-code').value.trim(),
  password: $('#login-password').value,
 }));
};
$('#login-guest').onclick = () => signIn('/auth/guest');
$('#show-password').onclick=()=>{const visible=$('#login-password').type==='password';$('#login-password').type=visible?'text':'password';$('#show-password').setAttribute('aria-label',visible?'Скрыть пароль':'Показать пароль');$('#show-password').setAttribute('aria-pressed',String(visible));};
$('#logout').onclick=async()=>{try{await api('/auth/logout',{method:'POST'});}finally{showLogin();}};
$('#profile-button').onclick=()=>changeView('settings');
function setOnline(value){
 S.online=value;const connection=$('#connection');connection.classList.toggle('offline',!value);connection.textContent=value?'Сервер подключён':'Нет связи';connection.title=value?'Данные синхронизируются каждые 4 секунды':'Последние полученные данные могут быть устаревшими';$('#connection-error').classList.toggle('hidden',value);updateActions();renderOperationState();
}
function updateActions(){
 const active=S.jobs.some(j=>['queued','running'].includes(j.status)),dispatcher=S.user?.role==='dispatcher';
 $('#launch-submit').disabled=!S.online||!dispatcher||!S.simulator_available||active;
 $('#import-files').disabled=!S.online||!dispatcher;
 $('#route-form button[type="submit"]').disabled=$('#route-form').dataset.pending==='true'||!S.online||!S.route_pairs.length;$('#route-form-state').textContent=!S.online?'Для создания задачи требуется соединение с сервером.':!S.route_pairs.length?'Нет доступных пар точек. Установите amr-sim и задайте AMRSIM_ROOT.':'';
 $$('[data-test],[data-route-start],[data-route-return]').forEach(el=>el.disabled=el.dataset.pending==='true'||!S.online||!S.simulator_available||active||(el.hasAttribute('data-test')&&!dispatcher));
 $$('[data-route-cancel],[data-route-operator],[data-ack],[data-notification-read],#settings-form button[type="submit"]').forEach(el=>el.disabled=el.dataset.pending==='true'||!S.online);
 $('#home-open').disabled=!S.selected;
 $('#dropzone').setAttribute('aria-disabled',String($('#import-files').disabled));
 $('#launch-error').textContent=!S.online?'Для запуска требуется соединение с сервером.':!dispatcher?'Запуск и импорт доступны диспетчеру.':!S.simulator_available?'Симулятор на сервере недоступен. Укажите AMRSIM_ROOT.':active?'Выполняется прогон. Дождитесь завершения.':'';
}
function renderOperationState(){
 const active=S.jobs.filter(j=>['queued','running'].includes(j.status));
 $('#operation-state').textContent=!S.online?'Нет соединения с сервером':active.length?'Выполняется серверное задание':S.simulator_available?'Симулятор готов к запуску':'Симулятор недоступен';
 $('#operation-note').textContent=!S.online?'Действия с сервером недоступны. Повторное подключение выполняется автоматически.':active.length?active.map(j=>(scenarios[j.scenario]||j.scenario)+' · seed '+j.seed+' · '+(labels[j.status]||j.status)).join('; '):S.simulator_available?'Выберите маршрут или задайте параметры прогона. Координаты появятся после завершения.':'Просмотр сохранённых результатов доступен. Для новых заданий нужен пакет amr-sim.';
}
function setMenu(open){
 const sidebar=$('#sidebar'),wasOpen=sidebar.classList.contains('is-open');sidebar.classList.toggle('is-open',open);$('#nav-backdrop').classList.toggle('hidden',!open);$('#menu-toggle').setAttribute('aria-expanded',String(open));document.body.style.overflow=open?'hidden':'';
 if(open)sidebar.querySelector('button[data-view]').focus();else if(wasOpen)$('#menu-toggle').focus();
}
$('#menu-toggle').onclick=()=>setMenu(!$('#sidebar').classList.contains('is-open'));
$('#nav-backdrop').onclick=()=>{setMenu(false);$('#menu-toggle').focus();};
document.addEventListener('keydown',e=>{
 if(!$('#sidebar').classList.contains('is-open'))return;
 if(e.key==='Escape'){setMenu(false);$('#menu-toggle').focus();}
 if(e.key==='Tab'){const items=[...$('#sidebar').querySelectorAll('a,button')],first=items[0],last=items.at(-1);if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}}
});
window.addEventListener('resize',()=>{if(window.innerWidth>800)setMenu(false);});
$('#dropzone').addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();if(!$('#import-files').disabled)$('#import-files').click();}});
function accessibleTables(){
 $$('tr[data-run],tr[data-trip],tr[data-episode]').forEach(el=>{el.tabIndex=0;el.setAttribute('aria-label','Открыть: '+el.innerText.replace(/\s+/g,' ').trim());});
 $$('.table-scroll').forEach(el=>{el.tabIndex=0;el.setAttribute('role','region');el.setAttribute('aria-label','Таблица результатов, доступна горизонтальная прокрутка');});
}
document.addEventListener('keydown',e=>{if(e.target.matches('tr[data-run],tr[data-trip],tr[data-episode]')&&(e.key==='Enter'||e.key===' ')){e.preventDefault();e.target.click();}});
async function refresh(){if(!S.user||S.loading)return;S.loading=true;try{const data=await api('/workspace'),signature=JSON.stringify(data),changed=signature!==S.snapshot||!S.online;S.snapshot=signature;Object.assign(S,data);S.trips=S.runs.flatMap(r=>r.trips.map(t=>({...t,run_id:r.id,scenario:r.scenario,family:r.family,key:r.id+':'+t.id})));setOnline(true);if(changed)renderWorkspace();if(!S.run&&S.runs.length){const r=S.runs.find(r=>r.family==='vector')||S.runs[0];await loadRun(r.id,false);}}catch(e){if(S.user)setOnline(false);}finally{S.loading=false;}}
const viewInfo={routes:['Активные маршруты','Задачи диспетчера и оператора · пользовательские испытания'],tests:['Тестовые прогоны','Официальные сценарии и инженерные испытания отказов'],home:['Главная','Оперативный обзор результатов симуляции'],runs:['Прогоны','Просмотр и анализ результатов симуляций'],detail:['Прогоны','Просмотр и анализ результатов симуляций'],trips:['Рейсы','Журнал перевозок по данным отчётов симулятора'],episodes:['Эпизоды','Журнал нарушений и подтверждений сотрудников'],launch:['Запуск','Новый прогон и загрузка результатов'],settings:['Настройки','Отображение, воспроизведение и профиль сотрудника']};
function changeView(v){setMenu(false);const previousView=S.view;S.view=v;S.playing=false;setPlayState();$$('.view').forEach(el=>el.classList.toggle('hidden',el.id!==v));$$('nav button').forEach(b=>b.classList.toggle('active',b.dataset.view===(v==='detail'?'runs':v)));if(previousView!==v){const view=$('#'+v);view.classList.remove('view-enter');void view.offsetWidth;view.classList.add('view-enter');}$$('#sidebar nav [data-view]').forEach(button=>{if(button.dataset.view===(v==='detail'?'runs':v))button.setAttribute('aria-current','page');else button.removeAttribute('aria-current');});$('#page-title').textContent=viewInfo[v][0];$('#page-subtitle').textContent=viewInfo[v][1];if(v==='settings'&&S.user?.role==='dispatcher')loadAudit();window.scrollTo({top:0,behavior:'instant'});}
function icon(name){return '<svg class="ui-icon" aria-hidden="true"><use href="/icons.svg#'+name+'"></use></svg>';}
function setPlayState(){const button=$('#play');button.innerHTML=icon(S.playing?'pause':'play');button.setAttribute('aria-label',S.playing?'Пауза':'Воспроизвести');}
function metric(symbol,title,value,note,color=''){const names={'▦':'dashboard','▶':'play','↔':'route','△':'episodes','▤':'trips','✓':'check','↗':'route','◷':'runs'};return '<article class="metric"><span class="metric-icon '+color+'">'+icon(names[symbol]||symbol)+'</span><div><div class="metric-label">'+title+'</div><div class="metric-value">'+value+'</div><small>'+note+'</small></div></article>';}
function renderWorkspace(){syncMapControls();const completed=S.trips.filter(t=>t.delivered).length,active=S.jobs.filter(j=>['queued','running'].includes(j.status)).length;$('#home-metrics').innerHTML=metric('▦','Сохранено прогонов',S.runs.length,'Отчёты и логи amr-sim')+metric('▶','Активных прогонов',active,'Фактически выполняются на сервере')+metric('↔','Доставлено рейсов',completed,'Из '+S.trips.length+' миссий','green')+metric('△','Штрафных эпизодов',S.episodes.length,'По отчётам симулятора','red');$('#episode-badge').textContent=S.episodes.filter(e=>!e.confirmation).length||'';
$('#recent-runs').innerHTML=runTable(S.runs.slice(0,5),true);renderRuns();renderTrips();renderEpisodes();renderJobs();renderTests();renderRoutes();
if(!$('#launch-scenario').options.length)$('#launch-scenario').innerHTML=SCENARIO_OPTIONS;$('#launch-submit').disabled=S.user.role!=='dispatcher'||!S.simulator_available||active>0||!S.online;$('#import-files').disabled=S.user.role!=='dispatcher';
$('#launch-error').textContent=S.user.role!=='dispatcher'?'Запуск и импорт доступны диспетчеру.':!S.simulator_available?'Симулятор на сервере недоступен.':active?'Выполняется прогон. Дождитесь завершения.':'';
$('#data-caption').textContent=S.runs.length+' прогонов · источник: amr-sim JSONL + JSON';if(S.run)renderHome();else{$('#home-map').innerHTML='<text x="500" y="340" text-anchor="middle" fill="#596779" font-size="22">Нет сохранённого лога для карты</text>';$('#recent-events').innerHTML=empty('Выберите сохранённый прогон для просмотра событий');}updateActions();accessibleTables();}
const SCENARIO_OPTIONS=Object.entries(scenarios).map(([key,value])=>'<option value="'+key+'">'+key+' · '+value+'</option>').join('');
function renderTests(){
 const active=S.jobs.some(j=>['running','queued'].includes(j.status));
 for(const source of ['organizer','engineering']){
  const list=(S.test_catalog||[]).filter(t=>t.source===source);
  $('#'+(source==='organizer'?'official':'engineering')+'-tests').innerHTML=list.map(t=>{
   const runs=S.runs.filter(r=>r.scenario===t.id&&r.family!=='baseline'),r=runs[0],job=S.jobs.find(j=>j.scenario===t.id);
   return '<section class="panel test-card"><span class="test-source">'+(source==='organizer'?'ОРГАНИЗАТОРЫ':'VeMOtex · ИНЖЕНЕРНЫЙ')+'</span><h2>'+esc(t.title)+'</h2><code>'+esc(t.id)+'</code><p>'+esc(t.description)+'</p>'+(r?'<div class="test-result"><strong>'+fmt(r.score.total,2)+' / 100</strong><span>'+r.score.deliveries+' из '+r.trips.length+' доставок · seed '+r.seed+'</span></div><p class="muted">Флажков локализации: '+r.events.filter(e=>e.type==='localized').length+' · сохранён '+date(r.imported_at)+' · версия '+esc(r.controller?.sha256||'—')+'</p><p>'+badge(r.score.fatal||r.score.episodes.length||r.score.deliveries<r.trips.length?'warning':'completed',r.score.fatal?'Наезд — сценарий обнулён':r.score.episodes.length?'Нарушений: '+r.score.episodes.length:r.score.deliveries<r.trips.length?'Не все доставки выполнены':'Доставки выполнены, штрафных эпизодов нет')+'</p>':'<p class="empty">Результатов ещё нет</p>')+(job?'<p>'+badge(job.status)+'</p>':'')+'<div class="test-actions"><button class="button primary" data-test="'+esc(t.id)+'" '+(!S.online||active||S.user.role!=='dispatcher'||!S.simulator_available?'disabled':'')+'>▶ Запустить тест</button>'+(r?'<button class="button secondary" data-open-run="'+r.id+'">Открыть результат</button>':'')+'</div></section>';
  }).join('');
 }
}
const routeState={draft:'Ожидает запуска',outbound_running:'Плечо туда выполняется',awaiting_return:'Ожидает подтверждения возврата',return_running:'Возврат выполняется',completed:'Завершён',failed:'Ошибка',cancelled:'Отменён'};
function routeOptions(){
 const pairs=S.route_pairs||[];
 const origin=$('#route-origin'),destination=$('#route-destination'),scenario=$('#route-scenario');
 const former=[origin.value,destination.value,scenario.value,$('#route-operator').value];
 const uniq=values=>[...new Set(values)];
 origin.innerHTML=uniq(pairs.map(p=>p.origin)).map(k=>'<option value="'+esc(k)+'">'+esc(places[k]||k)+'</option>').join('');
 if(former[0]&&[...origin.options].some(o=>o.value===former[0]))origin.value=former[0];
 const from=pairs.filter(p=>p.origin===origin.value);
 destination.innerHTML=uniq(from.map(p=>p.destination)).map(k=>'<option value="'+esc(k)+'">'+esc(places[k]||k)+'</option>').join('');
 if(former[1]&&[...destination.options].some(o=>o.value===former[1]))destination.value=former[1];
 scenario.innerHTML=uniq(from.filter(p=>p.destination===destination.value).map(p=>p.scenario)).map(k=>'<option value="'+esc(k)+'">'+esc(scenarios[k]||k)+'</option>').join('');
 if(former[2]&&[...scenario.options].some(o=>o.value===former[2]))scenario.value=former[2];
 const reverse=pairs.some(p=>p.origin===destination.value&&p.destination===origin.value&&p.scenario===scenario.value);
 $('#route-return').disabled=!reverse;if(!reverse)$('#route-return').checked=false;
 $('#route-operator').innerHTML=(S.employees||[]).filter(e=>e.role==='operator').map(e=>'<option value="'+esc(e.code)+'">'+esc(e.name)+' · '+esc(e.code)+'</option>').join('');
 if(former[3]&&[...$('#route-operator').options].some(option=>option.value===former[3]))$('#route-operator').value=former[3];
}
function renderRoutes(){
 const routeForm=$('#route-form');
 if(!routeForm.contains(document.activeElement))routeOptions();
 const allowed=r=>S.user.role==='dispatcher'||r.operator===S.user.code;
 $('#route-list').innerHTML=S.routes.length?S.routes.map(r=>{
  const can=allowed(r),state=routeState[r.status]||r.status;
  const actions=(can&&r.status==='draft'?'<button class="button primary" data-route-start="'+r.id+'">▶ Запустить</button>':'')+
   (can&&r.status==='awaiting_return'?'<button class="button primary" data-route-return="'+r.id+'">Подтвердить отправку обратно</button>':'')+
   (can&&['draft','awaiting_return'].includes(r.status)?'<button class="button secondary" data-route-cancel="'+r.id+'">Отменить</button>':'')+
   (r.outbound_run?'<button class="button secondary" data-open-run="'+r.outbound_run+'">Прогон туда</button>':'')+
   (r.return_run?'<button class="button secondary" data-open-run="'+r.return_run+'">Прогон обратно</button>':'');
  const staff=S.employees.filter(e=>e.role==='operator');
  const assignment=S.user.role==='dispatcher'&&!['completed','cancelled'].includes(r.status)?'<label class="route-assignment">Оператор <select data-route-operator="'+r.id+'">'+staff.map(e=>'<option value="'+esc(e.code)+'" '+(e.code===r.operator?'selected':'')+'>'+esc(e.name)+' · '+esc(e.code)+'</option>').join('')+'</select></label>':'';
  return '<article class="route-card"><div><span class="test-source">ПОЛЬЗОВАТЕЛЬСКИЙ МАРШРУТ · #'+r.id.slice(0,6)+'</span><h2>'+esc(places[r.origin]||r.origin)+' → '+esc(places[r.destination]||r.destination)+(r.round_trip?' → '+esc(places[r.origin]||r.origin):'')+'</h2><p>'+esc(scenarios[r.scenario]||r.scenario)+' · seed '+r.seed+' · оператор '+esc(r.operator)+' · '+date(r.created_at)+'</p>'+(r.error?'<p class="route-error">'+esc(r.error)+'</p>':'')+'</div><div class="route-side">'+badge(r.status==='failed'?'failed':r.status==='completed'?'completed':r.status==='awaiting_return'?'warning':'running',state)+assignment+'<div class="route-actions">'+actions+'</div></div></article>';
 }).join(''):empty('Задач маршрута пока нет');
 $('#route-notifications').innerHTML=S.notifications.length?S.notifications.slice(0,25).map(n=>'<div class="route-notice '+(n.read_at?'read':'')+'"><span>'+date(n.created_at)+' · '+esc(n.kind)+'</span><p>'+esc(n.message)+'</p>'+(!n.read_at?'<button class="link-button" data-notification-read="'+n.id+'">Прочитано</button>':'')+'</div>').join(''):empty('Уведомлений нет');
}
$('#route-origin').onchange=routeOptions;$('#route-destination').onchange=routeOptions;$('#route-scenario').onchange=routeOptions;
$('#route-form').onsubmit=async e=>{e.preventDefault();const button=e.submitter;if(e.target.dataset.pending==='true')return;e.target.dataset.pending='true';setPending(button,true);try{await api('/routes',{method:'POST',body:JSON.stringify({origin:$('#route-origin').value,destination:$('#route-destination').value,scenario:$('#route-scenario').value,round_trip:$('#route-return').checked,seed:Number($('#route-seed').value),operator:S.user.role==='dispatcher'?$('#route-operator').value:S.user.code})});toast('Маршрут создан. Запустите первое плечо из списка задач.');await refresh();}catch(error){toast(error.message);}finally{e.target.dataset.pending='false';setPending(button,false);updateActions();}};
$('#refresh-routes').onclick=refresh;
document.addEventListener('change',async e=>{const el=e.target;if(!el.matches('[data-route-operator]'))return;try{await api('/routes/'+el.dataset.routeOperator+'/reassign',{method:'POST',body:JSON.stringify({operator:el.value})});toast('Оператор маршрута изменён');await refresh();}catch(error){toast(error.message);await refresh();}});
document.addEventListener('click',async event=>{
 const button=event.target.closest('[data-route-start],[data-route-return],[data-route-cancel],[data-notification-read]');
 if(!button||button.disabled||button.dataset.pending==='true')return;
 if(button.dataset.routeReturn&&!confirm('Подтвердить отправку тележки обратно?'))return;
 if(button.dataset.routeCancel&&!confirm('Отменить маршрут?'))return;
 setPending(button,true);
 try{
  if(button.dataset.routeStart)await api('/routes/'+button.dataset.routeStart+'/start',{method:'POST'});
  if(button.dataset.routeReturn)await api('/routes/'+button.dataset.routeReturn+'/confirm-return',{method:'POST'});
  if(button.dataset.routeCancel)await api('/routes/'+button.dataset.routeCancel+'/cancel',{method:'POST'});
  if(button.dataset.notificationRead)await api('/notifications/'+button.dataset.notificationRead+'/read',{method:'POST'});
  await refresh();
 }catch(error){toast(error.message);}
 finally{setPending(button,false);updateActions();}
});
document.addEventListener('click',async event=>{
 const button=event.target.closest('[data-test]');if(!button)return;
 const seed=Number($('#test-seed').value);
 if(!Number.isInteger(seed)||seed<0||seed>2147483647){toast('Введите целый seed от 0 до 2147483647');return;}
 button.disabled=true;
 try{await api('/jobs',{method:'POST',body:JSON.stringify({scenario:button.dataset.test,controller:'vector',seed})});toast('Тест запущен. Выполняется реальный прогон.');await refresh();}
 catch(error){toast(error.message);button.disabled=false;updateActions();}
});
function runTable(runs,compact=false){return runs.length?'<div class="table-scroll"><table class="'+(compact?'compact':'')+'"><thead><tr><th>Прогон</th><th>Сценарий / контроллер</th><th>Статус</th><th>Seed</th><th>Длительность</th>'+(compact?'':'<th>Score</th><th>Сохранён в БД</th>')+'</tr></thead><tbody>'+runs.map(r=>'<tr data-run="'+r.id+'"><td>#'+r.id.slice(0,6)+'</td><td>'+esc(scenarios[r.scenario]||r.scenario)+'<small>'+family(r.family)+'</small></td><td>'+badge(r.counted?'completed':'failed',r.counted?'Засчитан':'Не засчитан')+'</td><td>'+r.seed+'</td><td>'+elapsed(r.duration)+'</td>'+(compact?'':'<td>'+fmt(r.score.total,2)+'</td><td>'+date(r.imported_at)+'</td>')+'</tr>').join('')+'</tbody></table></div>':empty('Прогонов пока нет. Запустите симулятор или загрузите JSON + JSONL.');}
function renderRuns(){const q=$('#run-search').value.toLowerCase(),f=$('#controller-filter').value;const filtered=S.runs.filter(r=>(f==='all'||r.family===f)&&[r.scenario,scenarios[r.scenario],r.seed,r.id].join(' ').toLowerCase().includes(q));$('#runs-table').innerHTML=filtered.length||!S.runs.length?runTable(filtered):empty('Нет прогонов по выбранным условиям');}
function renderTrips(){const ok=S.trips.filter(t=>t.delivered).length;$('#trip-metrics').innerHTML=metric('▤','Всего рейсов',S.trips.length,'Миссии из сохранённых прогонов')+metric('✓','Доставлено',ok,'Подтверждено симулятором','green')+metric('△','Не доставлено',S.trips.length-ok,'С причиной в отчёте','red')+metric('↗','Общий пробег',fmt(S.trips.reduce((sum,t)=>sum+t.distance,0)/1000,2)+' км','Сумма фактических траекторий');const q=$('#trip-search').value.toLowerCase(),f=$('#trip-filter').value;const items=S.trips.filter(t=>(f==='all'||(f==='delivered'?t.delivered:!t.delivered))&&[route(t),t.scenario,t.id].join(' ').toLowerCase().includes(q));$('#trips-table').innerHTML=items.length?'<div class="table-scroll"><table><thead><tr><th>Рейс</th><th>Маршрут</th><th>Сценарий</th><th>Время</th><th>Статус</th><th>Ошибка позы</th></tr></thead><tbody>'+items.map(t=>'<tr data-trip="'+esc(t.key)+'"><td>'+esc(t.id)+'<small>#'+t.run_id.slice(0,6)+'</small></td><td>'+esc(route(t))+'</td><td>'+esc(t.scenario)+'<small>'+family(t.family)+'</small></td><td>'+elapsed(t.t_end-t.t_start)+'</td><td>'+badge(t.delivered?'delivered':'failed',labels[t.reason]||t.reason)+'</td><td>'+fmt(t.max_pose_error,2)+' м</td></tr>').join('')+'</tbody></table></div>':empty('Нет рейсов по выбранным условиям');}
function rows(pairs){return pairs.map(([key,value])=>'<div class="detail-row"><span>'+esc(key)+'</span><b>'+esc(value)+'</b></div>').join('');}
function showTrip(key){const t=S.trips.find(t=>t.key===key);if(!t)return;$('#trip-inspector').innerHTML='<h2>Рейс '+esc(t.id)+'</h2>'+badge(t.delivered?'delivered':'failed',labels[t.reason]||t.reason)+rows([['Прогон','#'+t.run_id.slice(0,6)],['Контроллер',family(t.family)],['Маршрут',route(t)],['Старт, время модели',elapsed(t.t_start)],['Финиш, время модели',elapsed(t.t_end)],['Пройдено',fmt(t.distance)+' м'],['Средняя скорость',kmh(t.mean_speed)],['Макс. скорость',kmh(t.max_speed)],['Макс. ошибка позы',fmt(t.max_pose_error,2)+' м'],['Остановок',t.stops]])+'<button class="button primary wide" data-open-run="'+t.run_id+'" data-at="'+t.t_start+'">▶ Открыть в просмотре</button>';$$('[data-trip]').forEach(el=>el.classList.toggle('selected',el.dataset.trip===key));}
function renderEpisodes(){const accepted=S.episodes.filter(e=>e.confirmation).length;$('#episode-metrics').innerHTML=metric('▤','Всего эпизодов',S.episodes.length,'Штрафные эпизоды из отчётов')+metric('△','Не приняты',S.episodes.length-accepted,'Ожидают сотрудника','red')+metric('✓','Приняты',accepted,'Сохранено в общей БД','green')+metric('◷','Суммарное время',elapsed(S.episodes.reduce((sum,e)=>sum+e.t_end-e.t_start,0)),'Длительность эпизодов');const q=$('#episode-search').value.toLowerCase(),f=$('#episode-filter').value;const episodes=S.episodes.filter(e=>(f==='all'||(f==='open'?!e.confirmation:!!e.confirmation))&&[e.type,labels[e.type],e.scenario].join(' ').toLowerCase().includes(q));$('#episodes-table').innerHTML=episodes.length?'<div class="table-scroll"><table><thead><tr><th>Время модели</th><th>Прогон</th><th>Тип</th><th>Штраф</th><th>Статус</th></tr></thead><tbody>'+episodes.map(e=>'<tr data-episode="'+e.id+'"><td>'+elapsed(e.t_start)+'</td><td>#'+e.run_id.slice(0,6)+'<small>'+esc(e.scenario)+'</small></td><td>'+esc(labels[e.type]||e.type)+'</td><td>'+e.cost+'</td><td>'+badge(e.confirmation?'completed':'warning',e.confirmation?'Принят':'Не принят')+'</td></tr>').join('')+'</tbody></table></div>':empty('Штрафных эпизодов по выбранным условиям нет');}
function showEpisode(id){const e=S.episodes.find(e=>e.id===id);if(!e)return;$('#episode-inspector').innerHTML='<h2>'+esc(labels[e.type]||e.type)+'</h2>'+badge(e.confirmation?'completed':'critical',e.confirmation?'Принят':'Требует разбора')+rows([['Сценарий',e.scenario],['Контроллер',family(e.family)],['Начало',elapsed(e.t_start)],['Окончание',elapsed(e.t_end)],['Длительность',elapsed(e.t_end-e.t_start)],['Координаты',fmt(e.x)+', '+fmt(e.y)+' м'],['Штраф',e.cost+' балл.'],['Подтвердил',e.confirmation?.actor||'—']])+'<button class="button primary wide" data-open-run="'+e.run_id+'" data-at="'+e.t_start+'">▶ Открыть в просмотре</button>'+(!e.confirmation?'<button class="button secondary wide" data-ack="'+e.id+'">Принять эпизод в работу</button>':'');$$('[data-episode]').forEach(el=>el.classList.toggle('selected',el.dataset.episode===id));}
function renderJobs(){$('#jobs-list').innerHTML=S.jobs.length?S.jobs.slice(0,12).map(j=>'<div class="job"><div><strong>'+esc(j.scenario)+'</strong><small>'+family(j.controller)+' · seed '+j.seed+' · '+date(j.created_at)+'</small></div>'+(j.run_id?'<button class="link-button" data-open-run="'+j.run_id+'">'+badge(j.status)+'</button>':badge(j.status))+'</div>'+(j.error?'<p class="job-error">'+esc(j.error)+'</p>':'')).join(''):empty('Запусков с сервера ещё не было');}
$('#launch-form').onsubmit=async e=>{e.preventDefault();const button=e.submitter;button.disabled=true;try{await api('/jobs',{method:'POST',body:JSON.stringify({scenario:$('#launch-scenario').value,controller:$('#launch-controller').value,seed:Number($('#launch-seed').value)})});toast('Симулятор запущен. Результат появится после завершения.');await refresh();}catch(error){$('#launch-error').textContent=error.message;button.disabled=false;updateActions();}};
$('#import-files').onchange=async e=>{const files=[...e.target.files],log=files.find(f=>f.name.endsWith('.jsonl')),report=files.find(f=>f.name.endsWith('.json'));try{if(!log||!report)throw Error('Выберите отчёт JSON и лог JSONL одного прогона');if(log.size>30e6||report.size>5e6)throw Error('Превышен допустимый размер файлов');$('#import-status').textContent='Проверка и сохранение…';const r=await api('/import',{method:'POST',body:JSON.stringify({report:await report.text(),log:await log.text()})});$('#import-status').textContent='Файлы сохранены в общей базе';await refresh();await loadRun(r.run_id,true);}catch(error){$('#import-status').textContent=error.message;}e.target.value='';};
const fullMapView=()=>({x:0,y:0,w:1000,h:680});
function applyMapView(id){const v=S.mapViews[id],svg=$('#'+id);svg.setAttribute('viewBox',[v.x,v.y,v.w,v.h].join(' '));const label=$('[data-zoom-level="'+id+'"]');if(label)label.textContent=Math.round(100000/v.w)+'%';}
function zoomMap(id,factor,anchor){const svg=$('#'+id),old=S.mapViews[id];if(factor==='reset'){S.mapViews[id]=fullMapView();applyMapView(id);return;}const nextW=Math.max(1000/8,Math.min(1000,old.w/factor)),nextH=nextW*.68;if(Math.abs(nextW-old.w)<.001)return;const px=anchor?.x??old.x+old.w/2,py=anchor?.y??old.y+old.h/2,fx=(px-old.x)/old.w,fy=(py-old.y)/old.h;S.mapViews[id]={x:Math.max(0,Math.min(1000-nextW,px-fx*nextW)),y:Math.max(0,Math.min(680-nextH,py-fy*nextH)),w:nextW,h:nextH};applyMapView(id);}
for(const id of ['home-map','replay-map']){
 const svg=$('#'+id),pointers=new Map();let gesture=null;
 const local=(x,y)=>{const point=svg.createSVGPoint();point.x=x;point.y=y;return point.matrixTransform(svg.getScreenCTM().inverse());};
 const remember=()=>{const items=[...pointers.values()];gesture=items.length===1?{point:local(items[0].x,items[0].y),view:{...S.mapViews[id]}}:items.length===2?{distance:Math.hypot(items[0].x-items[1].x,items[0].y-items[1].y),view:{...S.mapViews[id]},anchor:local((items[0].x+items[1].x)/2,(items[0].y+items[1].y)/2)}:null;};
 svg.addEventListener('wheel',event=>{event.preventDefault();const p=local(event.clientX,event.clientY);zoomMap(id,Math.exp(-event.deltaY*.0015),p);},{passive:false});
 svg.addEventListener('pointerdown',event=>{if(event.button!==0)return;svg.setPointerCapture(event.pointerId);pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});remember();svg.classList.add('is-dragging');});
 svg.addEventListener('pointermove',event=>{if(!pointers.has(event.pointerId)||!gesture)return;pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});if(pointers.size===2){const items=[...pointers.values()];S.mapViews[id]={...gesture.view};applyMapView(id);zoomMap(id,Math.hypot(items[0].x-items[1].x,items[0].y-items[1].y)/Math.max(1,gesture.distance),gesture.anchor);return;}const p=local(event.clientX,event.clientY),v=S.mapViews[id];v.x=Math.max(0,Math.min(1000-v.w,v.x+gesture.point.x-p.x));v.y=Math.max(0,Math.min(680-v.h,v.y+gesture.point.y-p.y));applyMapView(id);});
 const release=event=>{pointers.delete(event.pointerId);remember();if(!pointers.size)svg.classList.remove('is-dragging');};
 svg.addEventListener('pointerup',release);svg.addEventListener('pointercancel',release);svg.addEventListener('lostpointercapture',release);
}
function syncMapControls(){
 $$('[data-layer]').forEach(button=>{const key=button.dataset.layer,active=key==='objects'?S.objects:S.prefs[key];button.classList.toggle('active',!!active);button.setAttribute('aria-pressed',String(!!active));});
 const select=$('#map-run');select.innerHTML=S.runs.length?S.runs.map(r=>'<option value="'+esc(r.id)+'">'+esc(scenarios[r.scenario]||r.scenario)+' · #'+r.id.slice(0,6)+' · seed '+r.seed+'</option>').join(''):'<option value="">Нет сохранённых прогонов</option>';select.value=S.selected?.id||S.runs[0]?.id||'';select.disabled=!S.runs.length;
}
$('#map-run').onchange=e=>{if(e.target.value)loadRun(e.target.value,false);};
async function loadRun(id,open=true,at=0){const request=++runRequest;$('#workspace-loading').textContent='Загрузка карты и лога…';$('#workspace-loading').classList.remove('hidden');try{const run=await api('/runs/'+id);if(request!==runRequest)return;S.run=run;S.selected=S.runs.find(r=>r.id===id);if(!S.selected)return;S.index=Math.max(0,run.ticks.findIndex(t=>t.t>=at));S.playing=false;S.mapViews['home-map']=fullMapView();S.mapViews['replay-map']=fullMapView();applyMapView('home-map');applyMapView('replay-map');setPlayState();prepareReplay();renderHome();if(open)changeView('detail');accessibleTables();updateActions();}catch(error){toast(error.message);}finally{if(request===runRequest)$('#workspace-loading').classList.add('hidden');}}
function renderHome(){syncMapControls();const r=S.selected;if(!r)return;$('#home-map').innerHTML=drawMap(S.run,S.run.ticks.length-1,'home-');const trips=r.trips;$('#home-inspector').innerHTML='<h2>Площадка amr-sim</h2><p class="muted">Геометрия из лога выбранного прогона</p><div class="section-label">Последний выбранный прогон</div>'+rows([['Прогон','#'+r.id.slice(0,6)],['Сценарий',r.scenario],['Контроллер',family(r.family)],['Seed',r.seed],['Миссий',trips.length],['Доставлено',trips.filter(t=>t.delivered).length]])+'<div class="section-label">Результат</div><div class="inspector-score">'+fmt(r.score.total,2)+' <small>/ 100</small></div>'+rows([['Время модели',elapsed(r.duration)],['Пройдено',fmt(r.distance)+' м'],['Макс. ошибка позы',fmt(r.max_pose_error,2)+' м']])+'<button class="button primary wide" data-open-run="'+r.id+'">▶ Открыть прогон</button>';$('#recent-events').innerHTML=eventsTable(r.events.slice(-5),true);}
function eventsTable(events,compact=false){return events.length?'<div class="table-scroll"><table class="'+(compact?'compact':'')+'"><thead><tr><th>Время модели</th><th>Состояние</th><th>Причина из лога</th></tr></thead><tbody>'+events.map(e=>'<tr><td><button class="link-button" data-seek="'+e.t+'">'+elapsed(e.t)+'</button></td><td>'+badge(['lost','estop','collision'].includes(e.type)?'critical':['waiting','pose_error'].includes(e.type)?'warning':'neutral',labels[e.type]||e.type)+'</td><td>'+esc(e.note||'—')+'</td></tr>').join('')+'</tbody></table></div>':empty('Событий нет');}
function mapBounds(run){
 if(run.mapBounds)return run.mapBounds;
 const map=run.header.map,vertices=[...map.drivable.flat(),...map.buildings.flatMap(b=>b.polygon),...map.zones.flatMap(z=>z.polygon),...run.ticks.map(t=>[t.x,t.y])];
 if(!vertices.length)return map.bounds;
 let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity;
 for(const [x,y] of vertices){minX=Math.min(minX,x);minY=Math.min(minY,y);maxX=Math.max(maxX,x);maxY=Math.max(maxY,y);}
 return run.mapBounds=[minX-8,minY-8,maxX+8,maxY+8];
}
function xy(x,y){const b=S.run?mapBounds(S.run):[0,0,250,200];const scale=Math.min(900/(b[2]-b[0]),560/(b[3]-b[1]));return [(1000-(b[2]-b[0])*scale)/2+(Number(x)-b[0])*scale,(680+(b[3]-b[1])*scale)/2-(Number(y)-b[1])*scale];}
function poly(p){return p.map(q=>xy(q[0],q[1]).join(',')).join(' ');}
function drawBase(header,prefix){const map=header.map;
 let s='<defs><pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".8" fill="#d1d8c9"/></pattern><pattern id="forbidden" width="8" height="8" patternTransform="rotate(35)" patternUnits="userSpaceOnUse"><rect width="8" height="8" fill="#f3dfdb" fill-opacity=".65"/><path d="M0 0V8" stroke="#c8877d" stroke-width="1"/></pattern><pattern id="speed" width="8" height="8" patternTransform="rotate(35)" patternUnits="userSpaceOnUse"><rect width="8" height="8" fill="#f3e9cf" fill-opacity=".65"/><path d="M0 0V8" stroke="#bba164" stroke-width=".7"/></pattern></defs><rect width="1000" height="680" fill="#f2f4ee"/><rect width="1000" height="680" fill="url(#grid)"/>';
 s+=map.drivable.map(p=>'<polygon points="'+poly(p)+'" fill="#fff" stroke="#dce2d4" stroke-width="1.5"/>').join('');
 if(S.objects)for(const b of map.buildings)s+='<polygon class="map-building" points="'+poly(b.polygon)+'" fill="#d9dfd2" stroke="#bcc6b2" stroke-width="1.3"><title>'+esc(b.id)+'</title></polygon>';
 if(S.prefs.zones)for(const z of map.zones){const color={gnss_shadow:'#a7c2d333',speed_limit:'url(#speed)',forbidden:'url(#forbidden)',people_area:'#a9c6a522'}[z.type]||'none',stroke={gnss_shadow:'#7296ae',speed_limit:'#b09a61',forbidden:'#ba7f77',people_area:'#8bab85'}[z.type]||'#b6c5ca';s+='<polygon points="'+poly(z.polygon)+'" fill="'+color+'" stroke="'+stroke+'" stroke-dasharray="5 5" stroke-width="1.2"><title>'+esc({gnss_shadow:'Тень ГНСС',speed_limit:'Ограничение скорости',forbidden:'Запрещённая зона',people_area:'Пешеходная зона'}[z.type]||z.type)+'</title></polygon>';}
 if(S.objects)for(const patch of header.map_patches||[])s+='<polygon points="'+poly(patch.polygon||[])+'" fill="'+(patch.op==='add'?'#c6ad91':'#f2f4ee')+'" stroke="#a28a6c" stroke-dasharray="3 3"/>';
 if(S.prefs.labels&&S.objects){const known={N1:'N1',T:'T',S:'S'};for(const b of map.buildings.filter(b=>known[b.id])){const x=b.polygon.reduce((a,p)=>a+p[0],0)/b.polygon.length,y=b.polygon.reduce((a,p)=>a+p[1],0)/b.polygon.length,q=xy(x,y);s+='<text x="'+q[0]+'" y="'+q[1]+'" text-anchor="middle" dominant-baseline="middle" fill="#617055" font-size="16" font-weight="600" letter-spacing="1.3">'+known[b.id]+'</text>';}}
 return s.replaceAll('url(#','url(#'+prefix).replaceAll('id="','id="'+prefix);
}
function drawMap(run,index,prefix='replay-'){
 index=Math.max(0,Math.min(index,run.ticks.length-1));const tick=run.ticks[index];if(!tick)return '';let s=drawBase(run.header,prefix);
 const path=run.ticks.filter((_,i)=>i<=index&&(i%5===0||i===index)).map(t=>xy(t.x,t.y).join(',')).join(' ');
 if(S.prefs.route){const future=run.ticks.filter((_,i)=>i%5===0||i===run.ticks.length-1).map(t=>xy(t.x,t.y).join(',')).join(' ');s+='<polyline points="'+future+'" fill="none" stroke="#b3c5a6" stroke-width="2" stroke-dasharray="3 6" stroke-linecap="round"/><polyline points="'+path+'" fill="none" stroke="white" stroke-width="7" stroke-linejoin="round" stroke-linecap="round"/><polyline points="'+path+'" fill="none" stroke="#27745f" stroke-width="3.3" stroke-linejoin="round" stroke-linecap="round"/>';}
 if(S.prefs.estimate)s+='<polyline points="'+run.ticks.filter((t,i)=>i<=index&&(i%5===0||i===index)&&t.pe).map(t=>xy(t.pe[0],t.pe[1]).join(',')).join(' ')+'" fill="none" stroke="#b07b38" stroke-width="1.8" stroke-dasharray="5 4" opacity=".85"/>';
 const points=run.header.map.points||run.header.points||{};
 const mission=(run.header.missions||[]).find(m=>m.id===tick.m);
 const occupiedLabels=[];
 for(const [key,p] of Object.entries(points)){const q=xy(p.x,p.y),target=mission?.to===key;const title=places[key]||key;
  const labelWidth=title.length*15,labelHeight=30;
  const candidates=[{x:q[0]+13,y:q[1]-14},{x:q[0]+13,y:q[1]+32},{x:q[0]-labelWidth-13,y:q[1]-14},{x:q[0]-labelWidth-13,y:q[1]+32}];
  const label=candidates.find(candidate=>candidate.x>=8&&candidate.x+labelWidth<=992&&!occupiedLabels.some(box=>candidate.x<box.x+box.width&&candidate.x+labelWidth>box.x&&candidate.y-labelHeight<box.y&&candidate.y>box.y-labelHeight))||candidates[0];
  occupiedLabels.push({...label,width:labelWidth});
  s+='<g><title>'+esc(title)+(target?' · назначение текущей миссии':'')+'</title>'+(target?'<circle cx="'+q[0]+'" cy="'+q[1]+'" r="18" fill="#27745f" opacity=".10"/>':'')+'<circle cx="'+q[0]+'" cy="'+q[1]+'" r="7" fill="'+(target?'#27745f':'white')+'" stroke="#27745f" stroke-width="2"/><circle cx="'+q[0]+'" cy="'+q[1]+'" r="2" fill="'+(target?'white':'#27745f')+'"/>'+(S.prefs.labels?'<text class="map-point-label" x="'+label.x+'" y="'+label.y+'" fill="#3c5333" stroke="#f7f9f3" stroke-width="4" paint-order="stroke" font-size="17" font-weight="600">'+esc(title)+'</text>':'')+'</g>';
 }
 if(S.prefs.pedestrians)for(const p of tick.peds||[]){const q=xy(p[0],p[1]);s+='<circle cx="'+q[0]+'" cy="'+q[1]+'" r="4" fill="#b36f64" stroke="white" stroke-width="1.5"><title>Пешеход</title></circle>';}
 for(const event of (S.selected?.events||[]).filter(e=>e.type==='localized'&&e.t<=tick.t)){const f=xy(event.x,event.y);s+='<g><title>Положение определено: '+elapsed(event.t)+'; '+fmt(event.x,2)+', '+fmt(event.y,2)+' м</title><path d="M'+f[0]+' '+f[1]+'v-22h14l-4 6 4 6h-14" fill="#638955" stroke="#3f6935" stroke-width="1.6"/></g>';}
 const q=xy(tick.x,tick.y),fault=tick.sensor_fault;
 if(fault?.lidar_sector){const p=[q];for(let a=fault.lidar_sector[0];a<=fault.lidar_sector[1];a+=3)p.push(xy(tick.x+20*Math.cos(tick.th+a*Math.PI/180),tick.y+20*Math.sin(tick.th+a*Math.PI/180)));s+='<polygon points="'+p.map(v=>v.join(',')).join(' ')+'" fill="#bb786b33" stroke="#bb786b" stroke-dasharray="4 3"><title>Слепой сектор лидара</title></polygon>';}
 const previous=run.ticks[Math.max(0,index-1)],braking=Math.abs(tick.v)<.03||Math.abs(tick.v)<Math.abs(previous.v)-.015||tick.st==='estop';
 const footprint=Math.abs(xy(tick.x+.9,tick.y)[0]-q[0]);
 s+='<circle cx="'+q[0]+'" cy="'+q[1]+'" r="'+footprint+'" fill="#27745f18" stroke="#27745f" stroke-width="1"><title>Физическая модель: круг радиусом 0,9 м</title></circle>';
 if(S.prefs.estimate&&tick.pe){const e=xy(tick.pe[0],tick.pe[1]);s+='<circle cx="'+e[0]+'" cy="'+e[1]+'" r="5" fill="white" stroke="#b07b38" stroke-width="2"><title>Оценка положения</title></circle>';}
 s+='<circle cx="'+q[0]+'" cy="'+q[1]+'" r="22" fill="#27745f" opacity=".09"/><g transform="translate('+q[0]+' '+q[1]+') rotate('+(-tick.th*180/Math.PI)+')"><title>Платформа · '+esc(labels[tick.st]||tick.st)+' · условный значок</title><rect x="-13" y="-9" width="26" height="18" rx="6" fill="#202226" stroke="#fff" stroke-width="2"/><path d="M2 -4 L7 0 L2 4" fill="none" stroke="#d6e9b5" stroke-width="2" stroke-linecap="round"/><path d="M-8 -4V4" stroke="'+(braking?'#da8a7e':'#d6e9b5')+'" stroke-width="2" stroke-linecap="round"/>'+(Math.abs(tick.w)>.12?'<circle cx="8" cy="'+(tick.w>0?-6:6)+'" r="2" fill="#ddb475"/>':'')+'</g>';
 return s;
}
function prepareReplay(){const r=S.selected;$('#detail-title').textContent='Прогон #'+r.id.slice(0,6);$('#detail-status').innerHTML=badge(r.counted?'completed':'failed',r.counted?'Засчитан':'Не засчитан');$('#detail-route').textContent=(scenarios[r.scenario]||r.scenario)+' · '+family(r.family)+' · seed '+r.seed;$('#download-report').href='/api/runs/'+r.id+'/download/json';$('#download-log').href='/api/runs/'+r.id+'/download/jsonl';$('#timeline').max=S.run.ticks.length-1;$('#total-score').textContent=fmt(r.score.total,2)+' / 100';const names={delivery:'Доставки',efficiency:'Эффективность',safety:'Безопасность',rules:'Правила движения',pose:'Оценка позы',collisions:'Столкновения'},max={delivery:40,efficiency:15,safety:25,rules:10,pose:10,collisions:0};$('#score-blocks').innerHTML=Object.entries(r.score.blocks).map(([key,value])=>'<div class="score-line"><span>'+esc(names[key]||key)+'</span><div class="score-bar"><i style="width:'+Math.max(0,Math.min(100,value/(max[key]||1)*100))+'%"></i></div><b>'+fmt(value)+'</b></div>').join('')+(r.score.deliveries===0?'<p class="empty">Без доставок блоки безопасности, правил и позы не засчитываются.</p>':'');$('#detail-events').innerHTML=eventsTable(r.events);$('#detail-penalties').innerHTML=r.score.episodes.length?eventsTable(r.score.episodes.map(e=>({t:e.t_start,type:e.type,note:e.cost+' балл.'}))):empty('Штрафных эпизодов нет');$('#timeline-markers').innerHTML=r.score.episodes.map(e=>'<i class="timeline-marker" style="left:'+(e.t_start/Math.max(1,r.duration)*100)+'%"></i>').join('');drawChart();renderTick();}
function renderTick(){if(!S.run)return;const t=S.run.ticks[Math.floor(S.index)],r=S.selected;if(!t)return;$('#timeline').value=Math.floor(S.index);$('#replay-time').textContent=elapsed(t.t)+' / '+elapsed(r.duration);$('#tick-note').textContent=(labels[t.st]||t.st)+(t.nt?' · '+t.nt:'')+' · время модели '+elapsed(t.t);$('#replay-map').innerHTML=drawMap(S.run,Math.floor(S.index));const error=t.pe?Math.hypot(t.x-t.pe[0],t.y-t.pe[1]):null;$('#run-inspector').innerHTML='<h2>Информация о прогоне</h2>'+rows([['Статус',r.counted?'Засчитан':'Не засчитан'],['Сценарий',r.scenario],['Контроллер',family(r.family)],['Seed',r.seed],['Время запуска',r.started_at?date(r.started_at):'В исходном логе не указано'],['Сохранён в БД',date(r.imported_at)],['Длительность',elapsed(r.duration)],['Пройдено',fmt(r.distance)+' м'],['Макс. ошибка позы',fmt(r.max_pose_error,2)+' м'],['Штрафных эпизодов',r.score.episodes.length]])+'<div class="section-label">В выбранный момент</div>'+rows([['Миссия',t.m||'—'],['Статус',labels[t.st]||t.st],['Скорость',kmh(t.v)],['Поворот',fmt(t.w,2)+' рад/с'],['Ошибка позы',error===null?'Нет оценки':fmt(error,2)+' м'],['До человека',t.hum===null||t.hum===undefined?'Нет значения':fmt(t.hum)+' м']]);}
function drawChart(){const ticks=S.run.ticks,dt=S.selected.duration;const samples=ticks.filter((_,i)=>i%Math.max(1,Math.floor(ticks.length/300))===0);const values=samples.map(t=>({t:t.t,v:Math.abs(t.v)*3.6,e:t.pe?Math.hypot(t.x-t.pe[0],t.y-t.pe[1]):null}));const ymax=Math.max(5.4,...values.map(t=>Math.max(t.v,t.e||0)));let s='<rect width="800" height="210" fill="#fbfdff"/>';for(let i=0;i<5;i++){const y=160-i*32;s+='<path d="M40 '+y+'H770" stroke="#e7eef8"/><text x="30" y="'+(y+3)+'" text-anchor="end" fill="#596779" font-size="9">'+fmt(ymax*i/4)+'</text>';}for(let i=0;i<=5;i++)s+='<text x="'+(40+i*146)+'" y="183" text-anchor="middle" fill="#596779" font-size="9">'+elapsed(dt*i/5)+'</text>';for(const [key,color] of [['v','#27745f'],['e','#b07b38']]){s+='<polyline points="'+values.filter(t=>t[key]!==null).map(t=>(40+t.t/Math.max(1,dt)*730)+','+(160-t[key]/ymax*128)).join(' ')+'" fill="none" stroke="'+color+'" stroke-width="1.6"/>';}$('#chart').innerHTML=s;}
$('#play').onclick=()=>{if(!S.run)return;if(S.index>=S.run.ticks.length-1)S.index=0;S.playing=!S.playing;setPlayState();};
function seek(t){S.index=Math.max(0,S.run.ticks.findIndex(x=>x.t>=Math.max(0,Math.min(t,S.selected.duration))));S.playing=false;setPlayState();renderTick();}
$('#timeline').oninput=e=>{S.index=Number(e.target.value);renderTick();};$('#rewind').onclick=()=>S.run&&seek(S.run.ticks[Math.floor(S.index)].t-S.prefs.step);$('#forward').onclick=()=>S.run&&seek(S.run.ticks[Math.floor(S.index)].t+S.prefs.step);
function animate(now){if(S.playing&&S.run){const previous=S.run.ticks[Math.floor(S.index)].t;S.index=Math.min(S.run.ticks.length-1,S.index+Math.min(.25,(now-frame)/1000)*Number($('#speed').value)/(S.run.header.dt||.1));const current=S.run.ticks[Math.floor(S.index)].t;if(S.prefs.pause_critical){const ep=S.selected.score.episodes.find(e=>e.t_start>previous&&e.t_start<=current);if(ep){seek(ep.t_start);toast('Штрафной эпизод: '+(labels[ep.type]||ep.type));}}if(S.index>=S.run.ticks.length-1){S.playing=false;setPlayState();}renderTick();}frame=now;requestAnimationFrame(animate);}requestAnimationFrame(animate);
function populateSettings(){const nameMap={route:'Истинная траектория',estimate:'Оценка положения',pedestrians:'Пешеходы',zones:'Зоны карты',labels:'Подписи зданий'};$('#layer-settings').innerHTML=Object.entries(nameMap).map(([key,name])=>'<label class="toggle-row">'+name+'<input type="checkbox" name="'+key+'" '+(S.prefs[key]?'checked':'')+'></label>').join('');for(const key of ['speed','step'])$('#settings-form [name="'+key+'"]').value=String(S.prefs[key]);$('#settings-form [name="pause_critical"]').checked=S.prefs.pause_critical;$('#settings-profile').innerHTML=rows([['Сотрудник',S.user.name],['Код',S.user.code],['Роль',S.user.role==='dispatcher'?'Диспетчер':'Оператор'],['Источник данных','amr-sim JSONL + JSON']]);}
$('#settings-form').onsubmit=async e=>{e.preventDefault();const form=e.target,button=form.querySelector('button[type="submit"]'),prefs={};if(button.dataset.pending==='true')return;setPending(button,true);for(const key of Object.keys(defaults)){const input=form.elements[key];prefs[key]=input.type==='checkbox'?input.checked:Number(input.value);}try{S.prefs=await api('/preferences',{method:'PUT',body:JSON.stringify(prefs)});$('#speed').value=S.prefs.speed;if(S.run){renderHome();renderTick();}toast('Настройки сохранены для сотрудника '+S.user.code);}catch(error){toast(error.message);}finally{setPending(button,false);updateActions();}};
$('#reset-settings').onclick=()=>{S.prefs={...defaults};populateSettings();toast('Настройки сброшены в форме. Нажмите «Сохранить изменения».');};
async function loadAudit(){try{const items=await api('/audit');$('#audit-list').innerHTML=items.map(a=>'<div class="audit-row"><span>'+date(a.created_at)+'</span><strong>'+esc(a.actor)+' · '+esc(a.action)+'</strong><small>'+esc(a.details)+'</small></div>').join('')||empty('Действий пока нет');}catch(error){toast(error.message);}}
$('#refresh-audit').onclick=loadAudit;
function csv(filename,rows){const cell=v=>'"'+String(v??'').replace(/^[=+@-]/,"'").replaceAll('"','""')+'"';const blob=new Blob(['\uFEFF'+rows.map(row=>row.map(cell).join(';')).join('\r\n')],{type:'text/csv;charset=utf-8'});const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
$('#export-trips').onclick=()=>csv('vektor-trips.csv',[['Прогон','Миссия','Сценарий','Маршрут','Доставлено','Причина','Расстояние м','Макс ошибка м'],...S.trips.map(t=>[t.run_id,t.id,t.scenario,route(t),t.delivered,t.reason,t.distance,t.max_pose_error])]);
$('#export-episodes').onclick=()=>csv('vektor-episodes.csv',[['Прогон','Тип','Начало с','Конец с','Штраф','Подтвердил'],...S.episodes.map(e=>[e.run_id,e.type,e.t_start,e.t_end,e.cost,e.confirmation?.actor||''])]);
document.addEventListener('click',async e=>{const el=e.target.closest('button,tr[data-run],tr[data-trip],tr[data-episode],a[data-view]');if(!el)return;try{if(el.dataset.view)changeView(el.dataset.view);if(el.dataset.run)await loadRun(el.dataset.run);if(el.dataset.openRun)await loadRun(el.dataset.openRun,true,Number(el.dataset.at||0));if(el.dataset.trip)showTrip(el.dataset.trip);if(el.dataset.episode)showEpisode(el.dataset.episode);if(el.dataset.ack){const [rid,index]=el.dataset.ack.split(':');await api('/episodes/'+rid+'/'+index+'/acknowledge',{method:'POST'});await refresh();showEpisode(el.dataset.ack);toast('Эпизод принят сотрудником '+S.user.code);}if(el.dataset.seek){if(S.view==='home')changeView('detail');seek(Number(el.dataset.seek));}if(el.dataset.detailTab){for(const key of ['chart','events','penalties'])$('#detail-'+key).classList.toggle('hidden',key!==el.dataset.detailTab);$$('[data-detail-tab]').forEach(b=>b.classList.toggle('active',b===el));}if(el.dataset.layer){const key=el.dataset.layer;if(key==='objects')S.objects=!S.objects;else S.prefs[key]=!S.prefs[key];syncMapControls();if(S.run){renderHome();renderTick();}}if(el.dataset.zoom)zoomMap(el.dataset.zoomTarget||'home-map',el.dataset.zoom==='reset'?'reset':el.dataset.zoom==='in'?1.4:1/1.4);if(el.dataset.fullscreen)await $('#'+el.dataset.fullscreen).requestFullscreen();}catch(error){toast(error.message);}});
$('#home-open').onclick=()=>S.selected&&loadRun(S.selected.id);$('#similar-run').onclick=()=>{changeView('launch');$('#launch-scenario').value=S.selected.scenario;$('#launch-controller').value=S.selected.family==='baseline'?'baseline':'vector';$('#launch-seed').value=S.selected.seed;};
$('#refresh').onclick=refresh;for(const id of ['run-search','controller-filter'])$('#'+id).addEventListener(id.includes('search')?'input':'change',renderRuns);for(const id of ['trip-search','trip-filter'])$('#'+id).addEventListener(id.includes('search')?'input':'change',renderTrips);for(const id of ['episode-search','episode-filter'])$('#'+id).addEventListener(id.includes('search')?'input':'change',renderEpisodes);
api('/auth/me').then(enter).catch(showLogin);
api('/auth/options').then(options => {
 for (const id of ['#login-guest', '#guest-note']) $(id).classList.toggle('hidden', !options.guest);
}).catch(() => {});

// Search results and freshly opened inspectors retain keyboard access and offline state.
document.addEventListener('input',()=>accessibleTables());
document.addEventListener('click',e=>{if(S.user&&e.target.closest('[data-episode],[data-trip]'))updateActions();});
