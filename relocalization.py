"""Map-only global localisation. No truth, scenario id, mission origin or seed."""
import math
import numpy as np
from navigation import inside, wrap

class GlobalSearch:
    def __init__(self, map_, segments):
        self.map = map_
        self.segments = segments
        points = set()
        for poly in map_["drivable"]:
            a = np.asarray(poly)
            for x in np.arange(math.floor(a[:,0].min()), math.ceil(a[:,0].max())+1, 1.0):
                for y in np.arange(math.floor(a[:,1].min()), math.ceil(a[:,1].max())+1, 1.0):
                    if inside(float(x),float(y),poly):
                        points.add((float(x),float(y)))
        self.grid = np.asarray(sorted(points))
        self.a = segments[:,:2]
        self.edge = segments[:,2:]-self.a
        self.l2 = np.maximum((self.edge*self.edge).sum(axis=1),1e-9)
        self.normals = np.column_stack((-self.edge[:,1],self.edge[:,0]))/np.sqrt(self.l2)[:,None]

    def distances(self, world):
        delta=world[...,None,:]-self.a
        u=np.clip((delta*self.edge).sum(axis=-1)/self.l2,0,1)
        closest=self.a+u[...,None]*self.edge
        d2=((world[...,None,:]-closest)**2).sum(axis=-1)
        match=d2.argmin(axis=-1)
        return np.sqrt(d2.min(axis=-1)), match, closest

    def solve(self, ranges, heading):
        valid=np.flatnonzero(np.isfinite(ranges)&(ranges>.5)&(ranges<19.8))
        if len(valid)<24:return None
        indices=valid[::max(1,len(valid)//48)]
        angles=np.radians(indices)+heading
        local=np.column_stack((ranges[indices]*np.cos(angles),ranges[indices]*np.sin(angles)))
        scores=[]
        for start in range(0,len(self.grid),128):
            part=self.grid[start:start+128]
            d,_,_=self.distances(part[:,None,:]+local[None,:,:])
            scores.extend(np.mean(np.minimum(d,1.5),axis=1))
        order=np.argsort(scores)
        seeds=[]
        for i in order:
            p=self.grid[i]
            if all(np.linalg.norm(p-q)>2 for q in seeds):seeds.append(p)
            if len(seeds)==12:break
        fits=[]
        for seed in seeds:
            p=seed.copy();th=heading
            for _ in range(10):
                angles=np.radians(indices)+th
                rotated=np.column_stack((ranges[indices]*np.cos(angles),ranges[indices]*np.sin(angles)))
                world=rotated+p
                d,match,nearest=self.distances(world)
                mask=d<1.5
                if mask.sum()<16:break
                n=self.normals[match[mask]]
                residual=(n*(world[mask]-nearest[np.arange(len(world))[mask],match[mask]])).sum(axis=1)
                jac=np.column_stack((n,-n[:,0]*rotated[mask,1]+n[:,1]*rotated[mask,0]))
                weights=np.minimum(1,.12/np.maximum(abs(residual),.001))
                h=jac.T@(weights[:,None]*jac)
                step=np.linalg.solve(h+np.diag([.02,.02,2.]),-jac.T@(weights*residual))
                p+=np.clip(step[:2],-.8,.8);th=wrap(th+float(np.clip(step[2],-.06,.06)))
            d,_,_=self.distances(rotated+p)
            quality=float(np.mean(np.minimum(d,1.5)))
            if any(inside(float(p[0]),float(p[1]),poly) for poly in self.map["drivable"]):
                if all(np.linalg.norm(p-q[1][:2])>1 for q in fits):
                    fits.append((quality,np.array([p[0],p[1],th]),float(np.mean(d<.25))))
        fits.sort(key=lambda f:f[0])
        if not fits:return None
        best=fits[0];gap=fits[1][0]-best[0] if len(fits)>1 else 1.
        if best[0]<.22 and best[2]>.72 and gap>.10:return best[1],best[0],gap
        return None
