"""Authenticated VPS integration check with an actual amr-sim job."""
import argparse
import json
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="VeMOtex HTTPS base URL")
    args = parser.parse_args()
    parsed = urlsplit(args.url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        parser.error("--url must be an HTTPS origin without a path or credentials")
    base = args.url.rstrip("/")

    def call(path, token="", data=None):
        raw = None if data is None else json.dumps(data).encode()
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        request = urllib.request.Request(base + "/api" + path, raw, headers)
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)

    dispatcher = call("/auth/login", data={"code": "дис", "password": "2026"})["token"]
    operator = None
    try:
        operator = call("/auth/login", data={"code": "оп", "password": "2026"})["token"]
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
        try:
            if operator:
                call("/auth/logout", operator, {})
        finally:
            call("/auth/logout", dispatcher, {})


if __name__ == "__main__":
    main()
