"""Authenticated real VPS integration check. No mocked simulator or data."""
import json,time,urllib.request,urllib.error
BASE="https://194.67.113.113"
def call(path,token="",data=None):
    raw=None if data is None else json.dumps(data).encode()
    req=urllib.request.Request(BASE+"/api"+path,raw,{"Content-Type":"application/json",**({"Authorization":"Bearer "+token} if token else {})})
    with urllib.request.urlopen(req,timeout=30) as response:
        return json.load(response)
dispatcher=call("/auth/login",data={"code":"дис","password":"2026"})["token"]
operator=call("/auth/login",data={"code":"оп","password":"2026"})["token"]
try:
    initial=call("/workspace",operator)
    assert initial["simulator_available"]
    job=call("/jobs",dispatcher,{"scenario":"02_gnss_shadow","controller":"vector","seed":42})["job_id"]
    print("Real simulation started",job,flush=True)
    for _ in range(120):
        state=call("/workspace",operator)
        current=next(j for j in state["jobs"] if j["id"]==job)
        if current["status"] not in {"running","queued"}:break
        time.sleep(2)
    print("Job:",json.dumps(current,ensure_ascii=True),flush=True)
    assert current["status"]=="completed",current.get("error")
    run=next(r for r in state["runs"] if r["id"]==current["run_id"])
    detail=call("/runs/"+run["id"],operator)
    assert len(detail["ticks"])==run["ticks"]
    assert run["score"]["deliveries"]==len(run["trips"])
    assert call("/workspace",dispatcher)["runs"]==state["runs"]
    print("PASS: shared database, real job, report/log agree; score",run["score"]["total"],flush=True)
    for path,data in [("/jobs",{"scenario":"01_clear"}),("/audit",None)]:
        try:call(path,operator,data);raise AssertionError("Operator access was not denied")
        except urllib.error.HTTPError as error:assert error.code==403
    print("PASS: operator cannot launch or access audit",flush=True)
finally:
    call("/auth/logout",dispatcher,{})
    call("/auth/logout",operator,{})
