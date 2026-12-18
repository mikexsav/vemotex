"""VeMOtex: authenticated workspace backed exclusively by actual amr-sim artifacts."""
from __future__ import annotations
import hashlib
import hmac
import json
import math
import os
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response, Depends
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from engineering_runner import PROFILES

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
DATABASE = Path(os.environ.get("VECTOR_DATABASE", ROOT / "vector.db"))
ARTIFACTS = Path(os.environ.get("VEMOTEX_ARTIFACTS_DIR", ROOT / "artifacts")).resolve()
SIMULATOR = Path(os.environ.get("AMRSIM_ROOT", BASE / "simulator"))
CONTROL = Path(os.environ.get("VEMOTEX_CONTROLLER_DIR", BASE)).resolve()
SESSION_SECONDS = 12 * 3600
GUEST_LOGIN_ENABLED = os.environ.get("VEMOTEX_GUEST_LOGIN") == "1"
GUEST_CODE = "guest"
DEFAULT_PREFS = dict(route=True, estimate=True, pedestrians=True, zones=True, labels=True, speed=10, step=5, pause_critical=True)
SCENARIOS = ["01_clear", "02_gnss_shadow", "03_fog_snow", "04_busy_yard"]
RUN_LOCK = threading.Lock()
ROUTE_STATES = {"draft", "outbound_running", "awaiting_return", "return_running", "completed", "failed", "cancelled"}

def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

@contextmanager
def db():
    conn = sqlite3.connect(DATABASE, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def audit(conn, actor, action, details):
    conn.execute("INSERT INTO audit(actor,action,details,created_at) VALUES(?,?,?,?)", (actor, action, details, stamp()))

def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 260000).hex()

def finite(v):
    return isinstance(v, (float, int)) and math.isfinite(v)

def parse_artifacts(report_text, log_text):
    def invalid_constant(value):
        raise ValueError("Недопустимое число: " + value)
    try:
        report = json.loads(report_text, parse_constant=invalid_constant)
        records = [json.loads(line, parse_constant=invalid_constant) for line in log_text.splitlines() if line.strip()]
        header = records[0]
        if header.get("type") != "header" or not header.get("map"):
            raise ValueError("В логе отсутствует карта")
        for key in ("scenario", "seed", "package_hash", "scenario_sha", "cheat"):
            if header.get(key) != report.get(key):
                raise ValueError("Отчёт и лог не совпадают: " + key)
        ticks = [r for r in records if r.get("type") == "tick"]
        if not ticks or not isinstance(report.get("score", {}).get("blocks"), dict):
            raise ValueError("Отсутствуют такты или оценка")
        previous = -1
        for t in ticks:
            if any(not finite(t.get(k)) for k in ("t", "x", "y", "v", "w", "th")) or t["t"] <= previous:
                raise ValueError("Некорректные координаты или порядок тактов")
            if t.get("pe") is not None and (len(t["pe"]) != 3 or not all(finite(v) for v in t["pe"])):
                raise ValueError("Некорректная оценка позы")
            previous = t["t"]
        if report.get("ticks") != len(ticks):
            raise ValueError("Число тактов в отчёте и логе не совпадает")
        return report, header, ticks
    except (KeyError, TypeError, IndexError, AttributeError, json.JSONDecodeError) as exc:
        raise ValueError("Некорректная пара JSON/JSONL amr-sim") from exc

def summarise(report, header, ticks):
    def metrics(part):
        distance = sum(math.hypot(b["x"]-a["x"], b["y"]-a["y"]) for a,b in zip(part, part[1:]))
        errors = [math.hypot(t["x"]-t["pe"][0], t["y"]-t["pe"][1]) for t in part if t.get("pe")]
        return dict(distance=round(distance,2), mean_speed=round(sum(abs(t["v"]) for t in part)/max(1,len(part)),3),
                    max_speed=round(max((abs(t["v"]) for t in part), default=0),3),
                    max_pose_error=round(max(errors),3) if errors else None)
    events = []
    old_status = None
    for t in ticks:
        if t.get("st") != old_status or t.get("nt","").startswith("LOCALIZATION_ACQUIRED:"):
            events.append(dict(t=t["t"], type=t.get("st","unknown"), note=t.get("nt") or "", mission=t.get("m"), x=t["x"], y=t["y"]))
            if t.get("nt","").startswith("LOCALIZATION_ACQUIRED:"):
                events[-1].update(type="localized",x=t["pe"][0],y=t["pe"][1],pose_est=t["pe"])
            old_status = t.get("st")
    trips = []
    for mission in report.get("missions", []):
        part = [t for t in ticks if t.get("m") == mission.get("id")]
        trips.append({**mission, **metrics(part), "stops": sum(1 for e in events if e["mission"]==mission.get("id") and e["type"] in {"waiting","lost","estop"})})
    return dict(scenario=header["scenario"], seed=header["seed"], controller=report.get("controller"),
                package_hash=header["package_hash"], cheat=bool(header.get("cheat")), counted=report["counted"],
                score=report["score"], duration=ticks[-1]["t"], ticks=len(ticks), trips=trips, events=events,
                bounds=header["map"]["bounds"], terrain_hash=hashlib.sha256(json.dumps(header["map"],sort_keys=True).encode()).hexdigest()[:12],
                end_reason=report.get("end_reason"), wall_time_s=report.get("wall_time_s"),
                test_profile=report.get("test_profile"),engineering_metrics=report.get("engineering_metrics"), **metrics(ticks))

def register_run(report_text, log_text, family, actor, started_at=None, run_id=None):
    report, header, ticks = parse_artifacts(report_text, log_text)
    digest = hashlib.sha256(log_text.encode()).hexdigest()
    with db() as conn:
        existing = conn.execute("SELECT id FROM runs WHERE digest=?", (digest,)).fetchone()
        if existing:
            return existing["id"]
        rid = run_id or uuid4().hex
        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        (ARTIFACTS / (rid+".json")).write_text(report_text, encoding="utf-8")
        (ARTIFACTS / (rid+".jsonl")).write_text(log_text, encoding="utf-8")
        info = summarise(report, header, ticks)
        conn.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?)", (rid,digest,family,stamp(),started_at,actor,json.dumps(info,ensure_ascii=False)))
        audit(conn,actor,"Прогон сохранён", header["scenario"]+" · seed "+str(header["seed"]))
        return rid

def initialise():
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    with db() as conn:
        conn.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS employees(code TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, salt TEXT NOT NULL, password_hash TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, employee TEXT NOT NULL REFERENCES employees(code), expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS login_attempts(client TEXT NOT NULL, attempted REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,digest TEXT UNIQUE NOT NULL,family TEXT NOT NULL,imported_at TEXT NOT NULL,started_at TEXT,actor TEXT NOT NULL,summary TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,scenario TEXT NOT NULL,controller TEXT NOT NULL,seed INTEGER NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL,started_at TEXT,finished_at TEXT,run_id TEXT,actor TEXT NOT NULL,error TEXT);
        CREATE TABLE IF NOT EXISTS confirmations(episode TEXT PRIMARY KEY,actor TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS preferences(employee TEXT PRIMARY KEY REFERENCES employees(code),data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,actor TEXT NOT NULL,action TEXT NOT NULL,details TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS route_tasks(id TEXT PRIMARY KEY,origin TEXT NOT NULL,destination TEXT NOT NULL,round_trip INTEGER NOT NULL CHECK(round_trip IN (0,1)),scenario TEXT NOT NULL,seed INTEGER NOT NULL,operator TEXT NOT NULL REFERENCES employees(code),created_by TEXT NOT NULL REFERENCES employees(code),status TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,outbound_run TEXT,return_run TEXT,error TEXT,confirmed_by TEXT,confirmed_at TEXT);
        CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY AUTOINCREMENT,employee TEXT NOT NULL REFERENCES employees(code),route_id TEXT REFERENCES route_tasks(id),kind TEXT NOT NULL,message TEXT NOT NULL,created_at TEXT NOT NULL,read_at TEXT);
        """)
        for code,name,role in [("дис","Диспетчер","dispatcher"),("оп","Оператор","operator")]:
            if not conn.execute("SELECT 1 FROM employees WHERE code=?",(code,)).fetchone():
                salt=secrets.token_hex(16)
                conn.execute("INSERT INTO employees VALUES(?,?,?,?,?)",(code,name,role,salt,password_hash("2026",salt)))
        conn.execute("UPDATE jobs SET status='failed',error='Сервер перезапущен во время выполнения',finished_at=? WHERE status IN ('queued','running')",(stamp(),))
    for family in ("baseline","vector"):
        for path in sorted((BASE/"test-results"/family).glob("*.json")):
            log = path.with_suffix(".jsonl")
            if log.is_file():
                register_run(path.read_text(encoding="utf-8"),log.read_text(encoding="utf-8"),family,"импорт")
    for folder,family,names in [("recovery-regression","vector",SCENARIOS),("engineering","engineering",PROFILES)]:
        for name in names:
            path=BASE/"test-results"/folder/(name+".json")
            log=path.with_suffix(".jsonl")
            if path.is_file() and log.is_file():
                register_run(path.read_text(encoding="utf-8"),log.read_text(encoding="utf-8"),family,"импорт испытаний")

@asynccontextmanager
async def lifespan(app):
    initialise()
    yield

app = FastAPI(title="VeMOtex", version="4.0", lifespan=lifespan, docs_url=None, redoc_url=None)

@app.middleware("http")
async def headers(request: Request, call_next):
    if request.headers.get("content-length","0").isdigit() and int(request.headers.get("content-length","0")) > 40_000_000:
        return Response("Слишком большой запрос",status_code=413)
    if request.method not in {"GET","HEAD","OPTIONS"}:
        origin=request.headers.get("origin")
        if origin and origin.rstrip("/") not in {str(request.base_url).rstrip("/"),"https://"+request.headers.get("host",""),"http://"+request.headers.get("host","")}:
            return Response("Недопустимый источник запроса",status_code=403)
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="same-origin"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"]="no-store"
    return response

def session_token(request: Request):
    authorization = request.headers.get("authorization", "")
    return authorization.removeprefix("Bearer ").strip() or request.cookies.get("vector_session", "")

def user(request: Request):
    token = session_token(request)
    with db() as conn:
        employee=conn.execute("SELECT e.code,e.name,e.role FROM sessions s JOIN employees e ON e.code=s.employee WHERE s.token_hash=? AND s.expires>?",(hashlib.sha256(token.encode()).hexdigest(),time.time())).fetchone()
    if not employee or (employee["code"] == GUEST_CODE and not GUEST_LOGIN_ENABLED):
        raise HTTPException(401,"Войдите по коду сотрудника")
    return dict(employee)

def dispatcher(employee=Depends(user)):
    if employee["role"]!="dispatcher":
        raise HTTPException(403,"Запуск доступен диспетчеру")
    return employee

class Login(BaseModel):
    code: str = Field(min_length=1,max_length=60)
    password: str = Field(min_length=1,max_length=200)

@app.get("/api/health")
def health():
    return {"status":"ok","version":"4.0"}

@app.get("/api/auth/options")
def auth_options():
    return {"guest": GUEST_LOGIN_ENABLED}

def create_session(conn, employee, request: Request, response: Response):
    token = secrets.token_urlsafe(40)
    conn.execute("DELETE FROM sessions WHERE expires<?", (time.time(),))
    conn.execute(
        "INSERT INTO sessions VALUES(?,?,?)",
        (hashlib.sha256(token.encode()).hexdigest(), employee["code"], time.time() + SESSION_SECONDS),
    )
    audit(conn, employee["code"], "Вход в систему", employee["role"])
    response.set_cookie(
        "vector_session", token, max_age=SESSION_SECONDS, httponly=True,
        samesite="strict", secure=request.url.scheme == "https",
    )
    return {"token": token, "user": {key: employee[key] for key in ("code", "name", "role")}}

@app.post("/api/auth/login")
def login(data: Login, request: Request, response: Response):
    client=(request.client.host if request.client else "unknown")+":"+data.code.strip().lower()
    with db() as conn:
        conn.execute("DELETE FROM login_attempts WHERE attempted<?",(time.time()-60,))
        attempts=conn.execute("SELECT COUNT(*) FROM login_attempts WHERE client=?",(client,)).fetchone()[0]
        if attempts>=8:
            raise HTTPException(429,"Слишком много попыток. Повторите через минуту")
        employee=conn.execute("SELECT * FROM employees WHERE code=?",(data.code.strip().lower(),)).fetchone()
        if not employee or not hmac.compare_digest(employee["password_hash"],password_hash(data.password,employee["salt"])):
            conn.execute("INSERT INTO login_attempts VALUES(?,?)",(client,time.time()))
            conn.commit()
            raise HTTPException(401,"Неверный код сотрудника или пароль")
        return create_session(conn, employee, request, response)

@app.post("/api/auth/guest")
def guest_login(request: Request, response: Response):
    if not GUEST_LOGIN_ENABLED:
        raise HTTPException(404, "Гостевой вход отключён")
    with db() as conn:
        employee = conn.execute("SELECT * FROM employees WHERE code=?", (GUEST_CODE,)).fetchone()
        if employee is None:
            salt = secrets.token_hex(16)
            conn.execute(
                "INSERT OR IGNORE INTO employees VALUES(?,?,?,?,?)",
                (GUEST_CODE, "Гость", "dispatcher", salt, password_hash(secrets.token_urlsafe(32), salt)),
            )
            employee = conn.execute("SELECT * FROM employees WHERE code=?", (GUEST_CODE,)).fetchone()
        return create_session(conn, employee, request, response)

@app.get("/api/auth/me")
def me(employee=Depends(user)):
    return employee

@app.post("/api/auth/logout")
def logout(request:Request,response:Response,employee=Depends(user)):
    token = session_token(request)
    with db() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash=?",(hashlib.sha256(token.encode()).hexdigest(),))
    response.delete_cookie("vector_session")
    return {"ok":True}

def list_runs():
    with db() as conn:
        records=conn.execute("SELECT * FROM runs ORDER BY COALESCE(started_at,imported_at) DESC,id DESC").fetchall()
    return [{**json.loads(r["summary"]),**{k:r[k] for k in ("id","family","imported_at","started_at","actor")}} for r in records]

def episode_list(runs):
    with db() as conn:
        accepted={r["episode"]:dict(r) for r in conn.execute("SELECT * FROM confirmations")}
    result=[]
    for run in runs:
        for index,ep in enumerate(run["score"].get("episodes",[])):
            key=run["id"]+":"+str(index)
            result.append({**ep,"id":key,"run_id":run["id"],"scenario":run["scenario"],"family":run["family"],"confirmation":accepted.get(key)})
    return result

def route_pairs():
    """Only pairs whose reference path is present in an unmodified supplied scenario."""
    pairs = []
    for scenario in SCENARIOS:
        path = SIMULATOR / "scenarios" / (scenario + ".json")
        if not path.is_file():
            continue
        source = json.loads(path.read_text(encoding="utf-8"))
        for mission in source.get("missions", []):
            pair = dict(origin=mission["from"], destination=mission["to"], scenario=scenario)
            if pair not in pairs:
                pairs.append(pair)
    return pairs

def notify_route(conn, route, kind, message, recipients=None):
    recipients = recipients or [route["operator"]]
    for code in set(recipients):
        conn.execute("INSERT INTO notifications(employee,route_id,kind,message,created_at) VALUES(?,?,?,?,?)",
                     (code, route["id"], kind, message, stamp()))

def route_row(rid):
    with db() as conn:
        row = conn.execute("SELECT * FROM route_tasks WHERE id=?", (rid,)).fetchone()
    if not row:
        raise HTTPException(404, "Маршрут не найден")
    return dict(row)

def route_access(route, employee):
    if employee["role"] != "dispatcher" and route["operator"] != employee["code"]:
        raise HTTPException(403, "Маршрут назначен другому оператору")

class RouteCreate(BaseModel):
    origin: Literal["warehouse", "shop_a", "shop_b", "charger"]
    destination: Literal["warehouse", "shop_a", "shop_b", "charger"]
    round_trip: bool = False
    scenario: Literal["01_clear", "02_gnss_shadow", "03_fog_snow", "04_busy_yard"]
    seed: int = Field(default=7, ge=0, le=2147483647)
    operator: str | None = None

@app.post("/api/routes", status_code=201)
def create_route(data: RouteCreate, employee=Depends(user)):
    if data.origin == data.destination:
        raise HTTPException(422, "Начало и пункт назначения совпадают")
    pair = (data.origin, data.destination, data.scenario)
    if pair not in {(p["origin"], p["destination"], p["scenario"]) for p in route_pairs()}:
        raise HTTPException(422, "Для этой пары нет эталонного пути в выбранном сценарии")
    if data.round_trip and (data.destination, data.origin, data.scenario) not in {(p["origin"], p["destination"], p["scenario"]) for p in route_pairs()}:
        raise HTTPException(422, "Для обратного плеча нет пути в выбранном сценарии")
    assigned = data.operator or employee["code"]
    if data.operator is None and employee["role"] == "dispatcher":
        with db() as conn:
            first_operator = conn.execute("SELECT code FROM employees WHERE role='operator' ORDER BY code LIMIT 1").fetchone()
        assigned = first_operator["code"] if first_operator else ""
    if employee["role"] != "dispatcher" and assigned != employee["code"]:
        raise HTTPException(403, "Оператор может назначать маршрут только себе")
    rid = uuid4().hex
    now = stamp()
    with db() as conn:
        target = conn.execute("SELECT code FROM employees WHERE code=? AND role='operator'", (assigned,)).fetchone()
        if not target:
            raise HTTPException(422, "Выберите существующего оператора")
        conn.execute("INSERT INTO route_tasks(id,origin,destination,round_trip,scenario,seed,operator,created_by,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                     (rid, data.origin, data.destination, int(data.round_trip), data.scenario, data.seed, assigned, employee["code"], "draft", now, now))
        route = dict(conn.execute("SELECT * FROM route_tasks WHERE id=?", (rid,)).fetchone())
        notify_route(conn, route, "assignment", "Вам назначен маршрут " + data.origin + " → " + data.destination)
        audit(conn, employee["code"], "Маршрут создан", rid)
    return route

class Reassign(BaseModel):
    operator: str

@app.post("/api/routes/{rid}/reassign")
def reassign_route(rid: str, data: Reassign, employee=Depends(dispatcher)):
    with db() as conn:
        route = conn.execute("SELECT * FROM route_tasks WHERE id=?", (rid,)).fetchone()
        if not route:
            raise HTTPException(404, "Маршрут не найден")
        if route["status"] in {"completed", "cancelled"}:
            raise HTTPException(409, "Завершённый маршрут нельзя переназначить")
        target = conn.execute("SELECT code FROM employees WHERE code=? AND role='operator'", (data.operator,)).fetchone()
        if not target:
            raise HTTPException(422, "Оператор не найден")
        previous = route["operator"]
        if previous != data.operator:
            conn.execute("UPDATE route_tasks SET operator=?,updated_at=? WHERE id=?", (data.operator, stamp(), rid))
            updated = dict(conn.execute("SELECT * FROM route_tasks WHERE id=?", (rid,)).fetchone())
            notify_route(conn, updated, "assignment", "Вам передан маршрут " + updated["origin"] + " → " + updated["destination"])
            notify_route(conn, updated, "assignment", "Маршрут передан оператору " + data.operator, [previous])
            audit(conn, employee["code"], "Оператор маршрута изменён", rid + ": " + previous + " → " + data.operator)
    return route_row(rid)

@app.post("/api/notifications/{nid}/read")
def read_notification(nid: int, employee=Depends(user)):
    with db() as conn:
        if not conn.execute("SELECT 1 FROM notifications WHERE id=? AND employee=?", (nid, employee["code"])).fetchone():
            raise HTTPException(404, "Уведомление не найдено")
        conn.execute("UPDATE notifications SET read_at=COALESCE(read_at,?) WHERE id=?", (stamp(), nid))
    return {"ok": True}

@app.get("/api/notifications")
def list_notifications(employee=Depends(user)):
    with db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM notifications WHERE employee=? ORDER BY id DESC LIMIT 100", (employee["code"],))]

@app.get("/api/workspace")
def workspace(employee=Depends(user)):
    runs=list_runs()
    with db() as conn:
        jobs=[dict(r) for r in conn.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT 100")]
        employees=[dict(r) for r in conn.execute("SELECT code,name,role FROM employees ORDER BY code")]
        routes=[dict(r) for r in conn.execute("SELECT * FROM route_tasks ORDER BY created_at DESC")]
        notifications=[dict(r) for r in conn.execute("SELECT * FROM notifications WHERE employee=? ORDER BY id DESC LIMIT 100",(employee["code"],))]
    official_titles=["Ясная погода","Тень ГНСС","Туман и снег","Оживлённый двор"]
    catalog=[dict(id=s,title=title,source="organizer",description="Оригинальный сценарий организаторов, без изменения входов.") for s,title in zip(SCENARIOS,official_titles)]
    for key,p in PROFILES.items():
        descriptions={
            "v_unknown_start":"Начальная поза скрыта от контроллера, ГНСС отключён первые 10 с. Поиск по лидару и карте.",
            "v_blackout":"На 25–40 с пропадают все лучи лидара; ГНСС отключён. Остановка и восстановление.",
            "v_lidar_30":"Недоступны 108 из 360 лучей (90–198°): боковой и задний сектор. Обзор 70%.",
            "v_combined":"Начальная поза неизвестна, ГНСС отключён первые 10 с, слепой сектор лидара 108°."}
        catalog.append(dict(id=key,title=p["title"],source="engineering",description=descriptions[key]+" Дедлайны ×5; оценка неофициальная."))
    return dict(runs=runs,jobs=jobs,episodes=episode_list(runs),scenarios=SCENARIOS,test_catalog=catalog,
                employees=employees,routes=routes,notifications=notifications,route_pairs=route_pairs(),
                simulator_available=(SIMULATOR/"amrsim"/"__main__.py").exists(),
                user=employee)

def saved_run(rid):
    with db() as conn:
        row=conn.execute("SELECT * FROM runs WHERE id=?",(rid,)).fetchone()
    if not row:
        raise HTTPException(404,"Прогон не найден")
    return row

@app.get("/api/runs/{rid}")
def detail(rid:str,employee=Depends(user)):
    saved_run(rid)
    report,header,ticks=parse_artifacts((ARTIFACTS/(rid+".json")).read_text(encoding="utf-8"),(ARTIFACTS/(rid+".jsonl")).read_text(encoding="utf-8"))
    return dict(report=report,header=header,ticks=ticks)

@app.get("/api/runs/{rid}/download/{kind}")
def download(rid:str,kind:Literal["json","jsonl"],employee=Depends(user)):
    saved_run(rid)
    return FileResponse(ARTIFACTS/(rid+"."+kind),filename=rid+"."+kind)

class ImportRun(BaseModel):
    report: str = Field(max_length=5_000_000)
    log: str = Field(max_length=30_000_000)

@app.post("/api/import")
def import_run(data:ImportRun,employee=Depends(dispatcher)):
    try:
        rid=register_run(data.report,data.log,"import",employee["code"])
        return {"run_id":rid}
    except ValueError as exc:
        raise HTTPException(422,str(exc))

@app.post("/api/episodes/{rid}/{index}/acknowledge")
def acknowledge(rid:str,index:int,employee=Depends(user)):
    run=saved_run(rid)
    episodes=json.loads(run["summary"])["score"].get("episodes",[])
    if not 0<=index<len(episodes):
        raise HTTPException(404,"Эпизод не найден")
    key=rid+":"+str(index)
    with db() as conn:
        cursor=conn.execute("INSERT OR IGNORE INTO confirmations VALUES(?,?,?)",(key,employee["code"],stamp()))
        if cursor.rowcount:
            audit(conn,employee["code"],"Эпизод принят",key+" · "+episodes[index]["type"])
    return {"ok":True}

class Launch(BaseModel):
    scenario: Literal["01_clear","02_gnss_shadow","03_fog_snow","04_busy_yard","v_unknown_start","v_blackout","v_lidar_30","v_combined"]
    controller: Literal["vector","baseline"] = "vector"
    seed: int = Field(default=7,ge=0,le=2147483647)

def execute_job(jid,data,actor):
    started=stamp()
    with db() as conn:
        conn.execute("UPDATE jobs SET status='running',started_at=? WHERE id=?",(started,jid))
    report_path=ARTIFACTS/(jid+".pending.json")
    log_path=ARTIFACTS/(jid+".pending.jsonl")
    try:
        controller=CONTROL/"controller.py" if data.controller=="vector" else SIMULATOR/"baseline"/"controller.py"
        check=subprocess.run([sys.executable,"-m","amrsim","check",str(controller.parent)],cwd=SIMULATOR,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=60)
        if check.returncode:
            raise RuntimeError("Проверка контроллера не пройдена: "+check.stdout[-1500:])
        if data.scenario in PROFILES:
            command=[sys.executable,str(ROOT/"engineering_runner.py"),"--simulator",str(SIMULATOR),"--profile",data.scenario,"--controller",str(controller),"--seed",str(data.seed),"--report",str(report_path),"--log",str(log_path)]
        else:
            command=[sys.executable,"-m","amrsim","run","scenarios/"+data.scenario+".json","--controller",str(controller),"--seed",str(data.seed),"--report",str(report_path),"--log",str(log_path)]
        result=subprocess.run(command,cwd=SIMULATOR,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=620)
        if not report_path.exists() or not log_path.exists():
            raise RuntimeError((result.stderr or result.stdout or "Симулятор не создал отчёт")[-1800:])
        rid=register_run(report_path.read_text(encoding="utf-8"),log_path.read_text(encoding="utf-8"),"engineering" if data.scenario in PROFILES else data.controller,actor,started_at=started)
        with db() as conn:
            conn.execute("UPDATE jobs SET status=?,finished_at=?,run_id=?,error=? WHERE id=?",("completed" if result.returncode==0 else "failed",stamp(),rid,None if result.returncode==0 else result.stdout[-1500:],jid))
    except Exception as exc:
        with db() as conn:
            conn.execute("UPDATE jobs SET status='failed',finished_at=?,error=? WHERE id=?",(stamp(),str(exc)[:2000],jid))
    finally:
        RUN_LOCK.release()

def execute_route_leg(rid: str, leg: str, actor: str):
    """Run one generated mission through the unchanged amr-sim executable."""
    scenario_path = ARTIFACTS / (rid + "-" + leg + ".scenario.json")
    report_path = ARTIFACTS / (rid + "-" + leg + ".pending.json")
    log_path = ARTIFACTS / (rid + "-" + leg + ".pending.jsonl")
    try:
        route = route_row(rid)
        origin, destination = (route["origin"], route["destination"]) if leg == "outbound" else (route["destination"], route["origin"])
        template = json.loads((SIMULATOR / "scenarios" / (route["scenario"] + ".json")).read_text(encoding="utf-8"))
        mission = next(m for m in template["missions"] if m["from"] == origin and m["to"] == destination)
        point = template["map"]["points"][origin]
        template["name"] = "vector_route_" + rid[:12] + "_" + leg
        template["description"] = "VeMOtex: пользовательский маршрут; неофициальный сценарий"
        template["start"] = {"x": point["x"], "y": point["y"], "theta": point["heading"]}
        template["missions"] = [mission]
        template["duration_s"] = max(float(mission["deadline_s"]) + 20, 30)
        scenario_path.write_text(json.dumps(template, ensure_ascii=False), encoding="utf-8")
        controller = CONTROL / "controller.py"
        check = subprocess.run([sys.executable, "-m", "amrsim", "check", str(CONTROL)], cwd=SIMULATOR,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        if check.returncode:
            raise RuntimeError("Проверка контроллера не пройдена: " + check.stdout[-1000:])
        result = subprocess.run([sys.executable, "-m", "amrsim", "run", str(scenario_path), "--controller", str(controller),
                                 "--seed", str(route["seed"]), "--report", str(report_path), "--log", str(log_path)],
                                cwd=SIMULATOR, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=620)
        if not report_path.exists() or not log_path.exists():
            raise RuntimeError((result.stderr or result.stdout or "Симулятор не создал отчёт")[-1000:])
        report_text = report_path.read_text(encoding="utf-8")
        log_text = log_path.read_text(encoding="utf-8")
        run_id = register_run(report_text, log_text, "route", actor, started_at=route["updated_at"])
        report, header, ticks = parse_artifacts(report_text, log_text)
        delivered = bool(report.get("missions") and report["missions"][0].get("delivered"))
        status = ("awaiting_return" if route["round_trip"] else "completed") if delivered and result.returncode == 0 else "failed"
        if leg == "return" and status == "awaiting_return":
            status = "completed"
        summary = summarise(report, header, ticks)
        with db() as conn:
            conn.execute("UPDATE route_tasks SET status=?,updated_at=?,{}=?,error=? WHERE id=?".format("outbound_run" if leg == "outbound" else "return_run"),
                         (status, stamp(), run_id, None if status != "failed" else "Перевозка не выполнена; см. отчёт прогона", rid))
            updated = dict(conn.execute("SELECT * FROM route_tasks WHERE id=?", (rid,)).fetchone())
            for event in summary["events"]:
                if event["type"] in {"lost", "estop"}:
                    notify_route(conn, updated, "intervention", "Прогон: " + event["type"] + " в " + str(round(event["t"], 1)) + " с. " + (event["note"] or "Проверьте остановку"))
            if status == "failed":
                notify_route(conn, updated, "intervention", "Маршрут не завершён: требуется разбор результата")
            elif status == "awaiting_return":
                notify_route(conn, updated, "confirmation", "Плечо до пункта назначения завершено. Подтвердите отправку обратно")
            else:
                notify_route(conn, updated, "completed", "Маршрут завершён по отчёту симулятора")
            audit(conn, actor, "Плечо маршрута завершено", rid + " · " + leg + " · " + status)
    except Exception as exc:
        with db() as conn:
            conn.execute("UPDATE route_tasks SET status='failed',error=?,updated_at=? WHERE id=?", (str(exc)[:1000], stamp(), rid))
            updated = dict(conn.execute("SELECT * FROM route_tasks WHERE id=?", (rid,)).fetchone())
            notify_route(conn, updated, "intervention", "Ошибка запуска маршрута: " + str(exc)[:300])
            audit(conn, actor, "Ошибка маршрута", rid + " · " + str(exc)[:300])
    finally:
        RUN_LOCK.release()

def begin_route_leg(rid: str, leg: str, employee):
    if not (SIMULATOR / "amrsim" / "__main__.py").exists():
        raise HTTPException(503, "Симулятор не установлен на сервере")
    if not RUN_LOCK.acquire(blocking=False):
        raise HTTPException(409, "Выполняется другой прогон")
    try:
        with db() as conn:
            route = conn.execute("SELECT * FROM route_tasks WHERE id=?", (rid,)).fetchone()
            if not route:
                raise HTTPException(404, "Маршрут не найден")
            route_access(route, employee)
            expected = "draft" if leg == "outbound" else "awaiting_return"
            if route["status"] != expected:
                raise HTTPException(409, "Текущее состояние маршрута не позволяет запуск")
            state = "outbound_running" if leg == "outbound" else "return_running"
            now = stamp()
            conn.execute("UPDATE route_tasks SET status=?,updated_at=?,confirmed_by=?,confirmed_at=? WHERE id=?",
                         (state, now, employee["code"] if leg == "return" else None, now if leg == "return" else None, rid))
            audit(conn, employee["code"], "Плечо маршрута запущено", rid + " · " + leg)
        threading.Thread(target=execute_route_leg, args=(rid, leg, employee["code"]), daemon=True).start()
    except Exception:
        RUN_LOCK.release()
        raise
    return route_row(rid)

@app.post("/api/routes/{rid}/start", status_code=202)
def start_route(rid: str, employee=Depends(user)):
    return begin_route_leg(rid, "outbound", employee)

@app.post("/api/routes/{rid}/confirm-return", status_code=202)
def confirm_return(rid: str, employee=Depends(user)):
    return begin_route_leg(rid, "return", employee)

@app.post("/api/routes/{rid}/cancel")
def cancel_route(rid: str, employee=Depends(user)):
    with db() as conn:
        route = conn.execute("SELECT * FROM route_tasks WHERE id=?", (rid,)).fetchone()
        if not route:
            raise HTTPException(404, "Маршрут не найден")
        route_access(route, employee)
        if route["status"] not in {"draft", "awaiting_return"}:
            raise HTTPException(409, "Нельзя отменить выполняющееся или завершённое плечо")
        conn.execute("UPDATE route_tasks SET status='cancelled',updated_at=? WHERE id=?", (stamp(), rid))
        audit(conn, employee["code"], "Маршрут отменён", rid)
    return route_row(rid)

@app.post("/api/jobs",status_code=202)
def launch(data:Launch,employee=Depends(dispatcher)):
    if data.scenario in PROFILES and data.controller!="vector":
        raise HTTPException(422,"Инженерные тесты предназначены для контроллера VeMOtex")
    if not (SIMULATOR/"amrsim"/"__main__.py").exists():
        raise HTTPException(503,"Симулятор не установлен на сервере")
    if not RUN_LOCK.acquire(blocking=False):
        raise HTTPException(409,"Уже выполняется прогон. Дождитесь результата")
    jid=uuid4().hex
    try:
        with db() as conn:
            conn.execute("INSERT INTO jobs(id,scenario,controller,seed,status,created_at,actor) VALUES(?,?,?,?,?,?,?)",(jid,data.scenario,data.controller,data.seed,"queued",stamp(),employee["code"]))
            audit(conn,employee["code"],"Запуск симулятора",data.scenario+" · "+data.controller+" · seed "+str(data.seed))
        threading.Thread(target=execute_job,args=(jid,data,employee["code"]),daemon=True).start()
    except Exception:
        RUN_LOCK.release()
        raise
    return {"job_id":jid}

@app.get("/api/preferences")
def preferences(employee=Depends(user)):
    with db() as conn:
        row=conn.execute("SELECT data FROM preferences WHERE employee=?",(employee["code"],)).fetchone()
    return {**DEFAULT_PREFS,**(json.loads(row["data"]) if row else {})}

class Preferences(BaseModel):
    route:bool=True
    estimate:bool=True
    pedestrians:bool=True
    zones:bool=True
    labels:bool=True
    speed:Literal[1,5,10,25]=10
    step:int=Field(default=5,ge=1,le=60)
    pause_critical:bool=True

@app.put("/api/preferences")
def save_preferences(data:Preferences,employee=Depends(user)):
    with db() as conn:
        conn.execute("INSERT INTO preferences VALUES(?,?) ON CONFLICT(employee) DO UPDATE SET data=excluded.data",(employee["code"],data.model_dump_json()))
    return data

@app.get("/api/audit")
def history(employee=Depends(dispatcher)):
    with db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 200")]

app.mount("/",StaticFiles(directory=BASE/"apps"/"web",html=True),name="web")
