"""VECTOR controller: robust map-constrained localisation.
Navigation/perception is adapted from the supplied amr-sim baseline (navigation.py).
Only map, configuration, initial pose and sensor observations are used.
"""
import math
import numpy as np
from navigation import Controller as Navigation, wrap, inside
from relocalization import GlobalSearch

class Controller(Navigation):
    def __init__(self, map_, config, initial_pose):
        known = initial_pose is not None and len(initial_pose)==3 and all(v is not None and math.isfinite(v) for v in initial_pose)
        super().__init__(map_, config, initial_pose if known else [0.,0.,0.])
        self.map = map_
        self.located = known
        self.searcher = None
        self.candidate = None
        self.confirmations = 0
        self.search_ticks = 0
        self.bad_sensor_time = 0.
        self.recovery_event = None
        self.recovery_prior = False
        self.scale = 1.0
        self.motion_window = []
        self.last_observable = False
        self.last_fit = 0.0

    def localize(self, obs):
        od = obs["odom"]
        old = np.array([self.x, self.y])
        old_heading = self.th
        c, s = math.cos(self.oth), math.sin(self.oth)
        self.ox += c * od["dx"] - s * od["dy"]
        self.oy += s * od["dx"] + c * od["dy"]
        self.oth = wrap(self.oth + od["dtheta"])
        c, s = math.cos(self.th), math.sin(self.th)
        self.x += self.scale * (c * od["dx"] - s * od["dy"])
        self.y += self.scale * (s * od["dx"] + c * od["dy"])
        self.th = wrap(self.th + od["dtheta"])
        self.th = wrap(self.th + .015 * wrap(obs["imu"]["heading"] - self.th))
        self.v_odom = od["dx"] * self.scale / self.dt
        self.unc = min(3.0, self.unc + .008 * abs(od["dx"]))
        ranges = np.asarray(obs["lidar"]["ranges"], dtype=float)
        valid = np.isfinite(ranges) & (ranges > .5) & (ranges < 20)
        indices = np.flatnonzero(valid)[::3]
        observable = False
        if len(indices) >= 12:
            local = np.column_stack((ranges[indices] * self.cos_rel[indices], ranges[indices] * self.sin_rel[indices]))
            segments = self.near_segs(21)
            if len(segments):
                a, edge = segments[:, :2], segments[:, 2:] - segments[:, :2]
                length2 = np.maximum((edge * edge).sum(axis=1), 1e-9)
                normals = np.column_stack((-edge[:, 1], edge[:, 0])) / np.sqrt(length2)[:, None]
                for iteration in range(4):
                    c, s = math.cos(self.th), math.sin(self.th)
                    rotated = local @ np.array([[c, s], [-s, c]])
                    world = rotated + [self.x, self.y]
                    delta = world[:, None, :] - a
                    u = np.clip((delta * edge).sum(axis=2) / length2, 0, 1)
                    nearest = a + u[:, :, None] * edge
                    distances = ((world[:, None, :] - nearest) ** 2).sum(axis=2)
                    match = distances.argmin(axis=1)
                    mask = distances[np.arange(len(local)), match] < .65 ** 2
                    if mask.sum() < 10:
                        break
                    n = normals[match[mask]]
                    residual = (n * (world[mask] - nearest[np.arange(len(local))[mask], match[mask]])).sum(axis=1)
                    jac = np.column_stack((n, -n[:, 0] * rotated[mask, 1] + n[:, 1] * rotated[mask, 0]))
                    weights = np.minimum(1., .08 / np.maximum(np.abs(residual), .001))
                    hessian = jac.T @ (weights[:, None] * jac)
                    update = np.linalg.solve(hessian + np.diag([.4, .4, 12.]), -(jac.T @ (weights * residual)))
                    update[:2] = np.clip(update[:2], -.2, .2)
                    update[2] = np.clip(update[2], -.025, .025)
                    self.x += float(update[0]); self.y += float(update[1]); self.th = wrap(self.th + float(update[2]))
                    eig = np.linalg.eigvalsh(hessian[:2, :2])
                    observable = eig[0] > 2 and eig[0] / max(eig[1], 1) > .025
                    self.last_fit = float(np.median(np.abs(residual)))
                    if observable and self.last_fit < .12:
                        self.unc = max(.03, self.unc * .65)
                    if np.linalg.norm(update) < .001:
                        break
        # Learn wheel scale only when both translation axes are constrained by walls.
        travelled = (self.x - old[0]) * math.cos(old_heading) + (self.y - old[1]) * math.sin(old_heading)
        if observable and self.last_observable and abs(od["dx"]) > .05 and abs(od["dtheta"]) < .02:
            self.motion_window.append((float(travelled), od["dx"]))
            self.motion_window = self.motion_window[-100:]
            if len(self.motion_window) >= 20:
                ratio = sum(p[0] for p in self.motion_window) / sum(p[1] for p in self.motion_window)
                if .88 < ratio < 1.12:
                    self.scale = .96 * self.scale + .04 * ratio
        self.last_observable = observable
        # Reject GNSS jumps; map-constrained estimates take precedence.
        gnss = obs["gnss"]
        if gnss["valid"] and not observable:
            dx, dy = gnss["x"] - self.x, gnss["y"] - self.y
            if math.hypot(dx, dy) < 1.2:
                self.x += .008 * dx; self.y += .008 * dy
                self.unc = min(self.unc, .4)

    def step(self, obs):
        ranges=np.asarray(obs["lidar"]["ranges"],dtype=float)
        disabled=obs["lidar"].get("disabled_beams",[])
        coverage=1.-len(disabled)/len(ranges)
        if not self.located:
            return self.search_position(obs,ranges)
        # NaN is a valid "no return within range" observation in amr-sim.
        # Only an explicitly disabled field of view is evidence of sensor failure.
        blind=coverage<.15
        self.bad_sensor_time = self.bad_sensor_time+self.dt if blind and not obs["gnss"]["valid"] else 0.
        if self.bad_sensor_time>=.5 or self.unc>.9:
            self.recovery_prior = self.bad_sensor_time>=.5 and self.unc<.5
            self.located=False
            self.search_ticks=0;self.confirmations=0;self.candidate=None
            self.arrived=False
            return self.search_position(obs,ranges)
        result = super().step(obs)
        if blind:
            result.update(v=0.,w=0.,status="moving" if abs(self.v_odom)>.02 else "lost",note="SENSOR_BLIND: insufficient lidar coverage; braking")
        elif coverage<.8:
            result["v"]=min(result["v"],.25)
            result["note"]="LIDAR_DEGRADED: incomplete field of view"
        if self.unc > .9:
            result["v"] = 0.
            result["w"] = 0.
            # Normal braking may take time; report lost after measured motion stops.
            result["status"] = "lost" if abs(self.v_odom) < .02 else "moving"
            result["note"] = "localisation uncertain; stopping for relocalisation"
        return result

    def search_position(self,obs,ranges):
        self.search_ticks+=1
        self.v_odom=obs["odom"]["dx"]/self.dt
        if self.recovery_prior:
            # Preserve bounded odometry during a short sensor outage. It is
            # a previous estimate, never simulator truth or a mission point.
            self.localize(obs)
        # NaN is officially "no return", not a health flag. Explicit failed
        # beams from an engineering sensor-health adapter remain unknown.
        seen=np.isfinite(ranges)
        disabled=obs["lidar"].get("disabled_beams",[])
        if len(disabled)>.65*len(ranges):
            self.confirmations=0
            return dict(v=0.,w=0.,status="moving" if abs(self.v_odom)>.02 else "lost",pose_est=None,note="LOCALIZATION_SEARCH: blind sensors; stopped")
        if self.recovery_prior and self.unc<.5:
            self.confirmations+=1
            if self.confirmations>=10:
                self.located=True;self.bad_sensor_time=0.;self.recovery_prior=False
                self.mission=None;self.arrived=False
                return dict(v=0.,w=0.,status="waiting",pose_est=[self.x,self.y,self.th],note="LOCALIZATION_ACQUIRED: restored lidar with bounded odometry prior")
            return dict(v=0.,w=0.,status="lost",pose_est=None,note="LOCALIZATION_SEARCH: validating restored sensor observations")
        if self.searcher is None:self.searcher=GlobalSearch(self.map,self.segs)
        if self.search_ticks%10==1:
            fit=self.searcher.solve(ranges,obs["imu"]["heading"])
            if fit:
                p,quality,gap=fit
                self.confirmations=self.confirmations+1 if self.candidate is not None and np.linalg.norm(p[:2]-self.candidate[:2])<.5 else 1
                self.candidate=p
                if self.confirmations>=4:
                    self.x,self.y,self.th=map(float,p)
                    self.unc=.08;self.bad_sensor_time=0.;self.located=True
                    self.mission=None;self.arrived=False
                    self.motion_window=[];self.last_observable=False
                    return dict(v=0.,w=0.,status="moving" if abs(self.v_odom)>.02 else "waiting",pose_est=list(map(float,p)),note="LOCALIZATION_ACQUIRED: lidar/map; residual=%.3f; margin=%.3f"%(quality,gap))
            else:self.confirmations=0;self.candidate=None
        # First rotate to collect different views. Crawl only with repeated,
        # consistent hypotheses and a fully observed forward braking envelope.
        front=np.r_[0:46,315:360]
        forward_clear=bool(not set(front).intersection(disabled) and np.all(np.isnan(ranges[front])|(ranges[front]>2.2)))
        crawl=False
        if self.candidate is not None and self.confirmations>=2 and forward_clear:
            x,y,th=self.candidate
            ahead=(float(x+.6*math.cos(th)),float(y+.6*math.sin(th)))
            crawl=any(all(inside(ahead[0]+dx,ahead[1]+dy,poly) for dx,dy in [(0,0),(.95,0),(-.95,0),(0,.95),(0,-.95)]) for poly in self.map["drivable"])
        # Rotation is footprint-preserving for this circular simulated platform.
        nearby=bool(np.any(seen&(ranges<1.35)))
        v=.12 if crawl and not nearby else 0.
        w=.18 if not nearby else 0.
        return dict(v=v,w=w,status="moving" if v or w or abs(self.v_odom)>.02 else "lost",
                    pose_est=None,note="LOCALIZATION_SEARCH: "+("cautious scan motion" if v else "rotating scan" if w else "obstacle; stopped"))
