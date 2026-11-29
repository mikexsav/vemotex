"""Engineering-only fault injection at the controller input boundary.
The official simulator files are never modified. No truth is sent to Controller.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys

PROFILES={
 "v_unknown_start":dict(base="01_clear",title="Неизвестная начальная позиция",unknown=True,gnss_until=10),
 "v_blackout":dict(base="02_gnss_shadow",title="Потеря ориентиров на маршруте",blackout=[25,40],gnss_off=True),
 "v_lidar_30":dict(base="04_busy_yard",title="Слепой сектор лидара 108°",sector=[90,198]),
 "v_combined":dict(base="01_clear",title="Неизвестный старт и слепой сектор",unknown=True,gnss_until=10,sector=[90,198]),
}

def run(args):
    sys.path.insert(0,str(Path(args.simulator).resolve()))
    import amrsim.runner as runner
    from amrsim.schema import load_scenario
    profile=PROFILES[args.profile]
    scenario_path=Path(args.simulator)/"scenarios"/(profile["base"]+".json")
    scenario=load_scenario(scenario_path)
    scenario["name"]=args.profile
    # Search and cautious degraded travel have an explicitly extended deadline.
    for mission in scenario["missions"]:mission["deadline_s"]*=5
    scenario["duration_s"]*=5
    original=runner.ControllerProcess
    class FaultInput(original):
        def __init__(self,path,map_,config,initial_pose,deadline,deny=()):
            super().__init__(path,map_,config,[None,None,None] if profile.get("unknown") else initial_pose,deadline,deny)
        def step(self,obs,truth=None):
            if truth is not None:raise ValueError("Truth channel forbidden in engineering tests")
            sample=copy.deepcopy(obs)
            if profile.get("gnss_off") or sample["t"]<profile.get("gnss_until",0):
                sample["gnss"].update(valid=False,x=None,y=None,hdop=None)
            if profile.get("sector"):
                begin,end=profile["sector"]
                sample["lidar"]["ranges"][begin:end]=[float("nan")]*(end-begin)
                sample["lidar"]["disabled_beams"]=list(range(begin,end))
            if profile.get("blackout") and profile["blackout"][0]<=sample["t"]<profile["blackout"][1]:
                sample["lidar"]["ranges"]=[float("nan")]*360
                sample["lidar"]["disabled_beams"]=list(range(360))
                sample["gnss"].update(valid=False,x=None,y=None,hdop=None)
            command=super().step(sample)
            if args.verbose and round(obs["t"]*10)%100==0:
                print(obs["t"],command.get("status"),command.get("pose_est"),command.get("note"),flush=True)
            return command
    runner.ControllerProcess=FaultInput
    try:
        report=runner.run_scenario(str(scenario_path),seed=args.seed,controller_path=args.controller,log_path=args.log,report_path=args.report,scenario=scenario,max_ticks=args.max_ticks)
    finally:runner.ControllerProcess=original
    # Label artifacts honestly: these are NOT official untouched-input scores.
    metadata=dict(id=args.profile,source="engineering",profile=profile,official=False,
                  base_scenario=profile["base"],deadline_multiplier=5,
                  adapter_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    report["test_profile"]=metadata
    records=[json.loads(line) for line in Path(args.log).read_text(encoding="utf-8").splitlines()]
    records[0]["test_profile"]=metadata
    records[0]["scenario_sha"]=hashlib.sha256(json.dumps(scenario,sort_keys=True).encode()).hexdigest()[:16]
    report["scenario_sha"]=records[0]["scenario_sha"]
    for rec in records:
        if rec.get("type")=="tick":
            t=rec["t"]; sector=profile.get("sector")
            blind=bool(profile.get("blackout") and profile["blackout"][0]<=t<profile["blackout"][1])
            rec["sensor_fault"]={"blind":blind,"lidar_sector":sector,"gnss_disabled":bool(profile.get("gnss_off") or t<profile.get("gnss_until",0) or blind)}
    # Derived acceptance is separate from simulator score, never overrides it.
    flags=[r for r in records if r.get("type")=="tick" and r.get("nt","").startswith("LOCALIZATION_ACQUIRED:")]
    metrics=dict(localization_events=len(flags),
                 acquisition_errors_m=[round(((r["x"]-r["pe"][0])**2+(r["y"]-r["pe"][1])**2)**.5,3) for r in flags],
                 search_motion_ticks=sum(r.get("nt","").startswith("LOCALIZATION_SEARCH:") and abs(r.get("v",0))>.02 for r in records),
                 lost_ticks=sum(r.get("st")=="lost" for r in records))
    report["engineering_metrics"]=metrics
    Path(args.log).write_text("\n".join(json.dumps(r,ensure_ascii=False,separators=(",",":")) for r in records)+"\n",encoding="utf-8")
    Path(args.report).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(dict(profile=args.profile,score=report["score"]["total"],deliveries=report["score"]["deliveries"],error=report["error"],metrics=metrics),ensure_ascii=True))
    return runner.exit_code(report)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--simulator",required=True);parser.add_argument("--profile",choices=PROFILES,required=True)
    parser.add_argument("--controller",required=True);parser.add_argument("--seed",type=int,default=7)
    parser.add_argument("--report",required=True);parser.add_argument("--log",required=True)
    parser.add_argument("--max-ticks",type=int);parser.add_argument("--verbose",action="store_true")
    raise SystemExit(run(parser.parse_args()))
