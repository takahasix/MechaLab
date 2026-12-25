"""MechaLab virtual flag race. Trusted local policies; no external code execution."""
import argparse, copy, json, math, time
from pathlib import Path
from types import SimpleNamespace
import xml.etree.ElementTree as ET
import numpy as np
import mujoco as mj
from creature import ROOT, BASE, model_xml, ctrl, ik, LEGS, pose
from flag_game import FLAG_XML

COLORS=['Blue','Orange']
REGISTRY={'optimized':{'name':'Swift','params':None},'baseline':{'name':'Classic','params':BASE.tolist()}}
# Model exchange is data-only: JSON gait parameters, never downloaded Python.
# Files under models/ must satisfy the same ten-dimensional parameter bounds.
from creature import BOUNDS
for path in sorted((ROOT/'models').glob('*.json')):
    try:
        spec=json.loads(path.read_text()); v=np.asarray(spec['params'],float)
        if v.shape!=(10,) or not np.isfinite(v).all() or any(not lo<=x<=hi for x,(lo,hi) in zip(v,BOUNDS)):continue
        if path.stem not in REGISTRY:REGISTRY[path.stem]={'name':str(spec.get('name',path.stem))[:24],'params':v.tolist()}
    except (OSError,ValueError,KeyError,TypeError):pass
def params(name):
    p=REGISTRY[name]['params']
    return np.asarray(p if p is not None else json.loads((ROOT/'gait.json').read_text())['params'])
def arena_xml():
    r=ET.fromstring(model_xml()); w=r.find('worldbody'); a=r.find('actuator'); robot=w.find("body[@name='robot']")
    a0=list(a); w.remove(robot)
    for e in a0:a.remove(e)
    for i,c in enumerate(['.12 .64 .92 1','.96 .42 .12 1']):
        bot=copy.deepcopy(robot)
        for e in bot.iter():
            if 'name' in e.attrib:e.set('name',f'r{i}_'+e.get('name'))
            if e.tag=='geom' and e.get('rgba')!='.67 .72 .78 1':e.set('rgba',c)
        w.append(bot)
        for e in a0:
            motor=copy.deepcopy(e);motor.set('name',f'r{i}_'+e.get('name'));motor.set('joint',f'r{i}_'+e.get('joint'));a.append(motor)
    w.append(ET.fromstring(FLAG_XML))
    # Visible arena border, no physical wall; boundary defined by game rules.
    for x,y,sx,sy in [(7,0,.035,7),(-7,0,.035,7),(0,7,7,.035),(0,-7,7,.035)]:
        ET.SubElement(w,'geom',type='box',pos=f'{x} {y} .015',size=f'{sx} {sy} .015',rgba='.5 .57 .63 1',contype='0',conaffinity='0')
    return ET.tostring(r,encoding='unicode')

class Duel:
    def __init__(self, names=('optimized','baseline'),seed=42,duration=60,fixed_params=None):
        self.m=mj.MjModel.from_xml_string(arena_xml());self.d=mj.MjData(self.m)
        self.names=names;self.pg=[params(n) for n in names] if fixed_params is None else [np.array(v,dtype=float) for v in fixed_params]; self.seed=seed;self.duration=duration
        self.body=[mj.mj_name2id(self.m,mj.mjtObj.mjOBJ_BODY,f'r{i}_robot') for i in range(2)]
        self.pole=mj.mj_name2id(self.m,mj.mjtObj.mjOBJ_GEOM,'flag_pole');self.cloth=mj.mj_name2id(self.m,mj.mjtObj.mjOBJ_GEOM,'flag_cloth')
        self.geoms=[[g for g in range(self.m.ngeom) if self.m.body_rootid[self.m.geom_bodyid[g]]==self.body[i]] for i in range(2)]
        assert all(self.geoms)
        self.reset()
    def part(self,i):
        # Adapter for existing gait: view into each robot's local freejoint, joints and actuators.
        return SimpleNamespace(qpos=self.d.qpos[19*i:19*(i+1)],qvel=self.d.qvel[18*i:18*(i+1)],ctrl=self.d.ctrl[12*i:12*(i+1)],xmat=np.stack([self.d.xmat[0],self.d.xmat[self.body[i]]]))
    def reset(self):
        mj.mj_resetData(self.m,self.d);self.rng=np.random.default_rng(self.seed)
        self.score=[0,0];self.fallen=[False,False];self.events=[];self.tick=0;self.frames=[];self.prev_goal=None
        for i in range(2):
            p=self.pg[i];d=self.part(i);d.qpos[:3]=[(-1 if i==0 else 1)*2.4,0,p[0]+.045]
            d.qpos[3:7]=[1,0,0,0] if i==0 else [0,0,0,1]
            d.qpos[7:]=np.concatenate([ik(0,side*p[1],-p[0]) for _,x,y,side,phase in LEGS])
        self.d.qvel[:]=self.rng.normal(0,.003,self.m.nv);mj.mj_forward(self.m,self.d)
        self.spawn(first=True)
    def spawn(self,first=False):
        if first:goal=np.array([0.,self.rng.choice([-1,1])*2.4])
        else:
            for _ in range(200):
                goal=self.rng.uniform(-5.7,5.7,2)
                if all(np.linalg.norm(goal-self.part(i).qpos[:2])>2.0 for i in range(2)) and np.linalg.norm(goal-self.goal)>2:break
        self.goal=goal;self.d.mocap_pos[0]=[*goal,0];mj.mj_forward(self.m,self.d)
    def observe(self,i):
        d=self.part(i); yaw,up=pose(self.m,d)
        def beacon(pos):
            delta=pos-d.qpos[:2];t=math.atan2(delta[1],delta[0])-yaw
            return {'bearing_rad':math.atan2(math.sin(t),math.cos(t)),'distance_m':float(np.linalg.norm(delta))}
        return {'tick':self.tick,'time_s':float(self.d.time),'flag':beacon(self.goal),'rival':beacon(self.part(1-i).qpos[:2]),'rival_active':not self.fallen[1-i], 'score':self.score[i],'rival_score':self.score[1-i],
                'upright':float(up),'height_m':float(d.qpos[2]),'body_velocity':(d.xmat[1].reshape(3,3).T@d.qvel[:3]).tolist(),'joint_position':d.qpos[7:].tolist(),'joint_velocity':d.qvel[6:].tolist()}
    def builtin(self,i,obs):
        return {'bearing_rad':obs['flag']['bearing_rad']}
    def apply(self,i,action):
        d=self.part(i)
        if self.fallen[i]:d.ctrl[:]=0;return
        # Direct torque interface for a local learned policy; bounds enforced by match host.
        try:
            if 'torque_nm' in action:
                v=np.asarray(action['torque_nm'],float)
                if v.shape!=(12,) or not np.isfinite(v).all():raise ValueError()
                d.ctrl[:]=np.clip(v,-18,18)
            else:
                b=float(action['bearing_rad'])
                if not math.isfinite(b):raise ValueError()
                yaw,_=pose(self.m,d)
                ctrl(self.m,d,self.pg[i],yaw+math.atan2(math.sin(b),math.cos(b)),self.d.time)
        except (KeyError,TypeError,ValueError,OverflowError):
            d.ctrl[:]=0
    def touch(self,i):
        if self.fallen[i] or np.linalg.norm(self.goal-self.part(i).qpos[:2])>1.0:return False
        return any(mj.mj_geomDistance(self.m,self.d,g,f,.1,None)<=.01 for g in self.geoms[i] for f in (self.pole,self.cloth))
    def step(self,actions=None):
        if self.done():return False
        if self.tick%4==0:
            observations=[self.observe(i) for i in range(2)]
            for i in range(2):self.apply(i,actions[i] if actions is not None else self.builtin(i,observations[i]))
        mj.mj_step(self.m,self.d);self.tick+=1
        # Score on physics steps, equal simultaneous touches each receive one point.
        for i in range(2):
            d=self.part(i)
            if not self.fallen[i]:
                self.fallen[i]=bool(d.qpos[2]<.17 or pose(self.m,d)[1]<.42 or np.max(np.abs(d.qpos[:2]))>7 or not np.isfinite(d.qpos).all())
        hits=[i for i in range(2) if self.touch(i)]
        if hits:
            for i in hits:self.score[i]+=1
            self.events.append({'time_s':round(self.d.time,3),'scorers':hits,'score':self.score.copy(),'flag':self.goal.tolist()})
            self.spawn()
        return not self.done()
    def done(self):return all(self.fallen) or self.tick>=round(self.duration/self.m.opt.timestep)
    def result(self):
        return {'robots':list(self.names),'seed':self.seed,'duration_s':round(self.d.time,3),'score':self.score,'fallen':self.fallen,'events':self.events,
                'winner':None if self.score[0]==self.score[1] else self.names[int(self.score[1]>self.score[0])]}
    def record(self):return {'t':self.d.time,'qpos':self.d.qpos.tolist(),'flag':self.goal.tolist(),'score':self.score.copy(),'fallen':self.fallen.copy()}

RATINGS=ROOT/'duel_ratings.json'
def ratings():
    r=json.loads(RATINGS.read_text()) if RATINGS.exists() else {}
    return {n:r.get(n,{'elo':1500.0,'games':0}) for n in REGISTRY}
def update_elo(g):
    if g.names[0]==g.names[1]:return
    r=ratings(); a,b=[r[n] for n in g.names]
    exp=1/(1+10**((b['elo']-a['elo'])/400)); actual=.5 if g.score[0]==g.score[1] else float(g.score[0]>g.score[1])
    delta=32*(actual-exp);a['elo']+=delta;b['elo']-=delta;a['games']+=1;b['games']+=1
    RATINGS.write_text(json.dumps(r,indent=2))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--blue',choices=REGISTRY,default='optimized');ap.add_argument('--orange',choices=REGISTRY,default='baseline')
    ap.add_argument('--seed',type=int,default=42);ap.add_argument('--duration',type=float,default=60);ap.add_argument('--matches',type=int,default=1);ap.add_argument('--rated',action='store_true');ap.add_argument('--leaderboard',action='store_true');ap.add_argument('--top',action='store_true');ap.add_argument('--render',action='store_true');ap.add_argument('--view',action='store_true');ap.add_argument('--replay',action='store_true');a=ap.parse_args()
    if a.leaderboard:
        print(json.dumps(sorted(ratings().items(),key=lambda x:x[1]['elo'],reverse=True),indent=2));return
    if a.top:a.blue,a.orange=[n for n,_ in sorted(ratings().items(),key=lambda x:x[1]['elo'],reverse=True)[:2]]
    if a.replay:
        from mujoco import viewer
        data=json.loads((ROOT/'duel_last_replay.json').read_text());r=data['result'];g=Duel(tuple(r['robots']),r['seed'],r['duration_s'])
        with viewer.launch_passive(g.m,g.d) as v:
            v.cam.distance=9;v.cam.azimuth=135;v.cam.elevation=-50
            last=None
            for frame in data['frames']:
                if not v.is_running():break
                t=time.perf_counter();g.d.qpos[:]=frame['qpos'];g.d.mocap_pos[0]=[*frame['flag'],0];mj.mj_forward(g.m,g.d)
                if frame['score']!=last:print(frame['t'],frame['score'],flush=True);last=frame['score']
                with v.lock():v.cam.lookat[:]=[*(.4*g.part(0).qpos[:2]+.4*g.part(1).qpos[:2]+.2*np.array(frame['flag'])),.2]
                v.sync();time.sleep(max(0,.05-(time.perf_counter()-t)))
        return
    if a.view:
        from mujoco import viewer
        g=Duel((a.blue,a.orange),a.seed,a.duration)
        with viewer.launch_passive(g.m,g.d) as v:
            v.cam.distance=9;v.cam.azimuth=135;v.cam.elevation=-50
            last=None
            while v.is_running():
                t=time.perf_counter()
                for _ in range(4):
                    if g.done():break
                    g.step()
                if g.score!=last: print('BLUE',g.names[0],g.score[0],'ORANGE',g.names[1],g.score[1],flush=True);last=g.score.copy()
                with v.lock():v.cam.lookat[:]=[*(.4*g.part(0).qpos[:2]+.4*g.part(1).qpos[:2]+.2*g.goal),.2]
                v.sync();time.sleep(max(0,.02-(time.perf_counter()-t)))
        return
    results=[]
    for k in range(a.matches):
        names=(a.blue,a.orange) if k%2==0 else (a.orange,a.blue);g=Duel(names,a.seed+k//2,a.duration)
        if a.render:
            import cv2
            ren=mj.Renderer(g.m,height=540,width=960);cam=mj.MjvCamera();cam.type=mj.mjtCamera.mjCAMERA_FREE;cam.azimuth=135;cam.elevation=-48;cam.distance=10
            writer=cv2.VideoWriter(str(ROOT/'duel_raw.mp4'),cv2.VideoWriter_fourcc(*'mp4v'),20,(960,540));assert writer.isOpened()
        while not g.done():
            g.step()
            if g.tick%10==0:
                g.frames.append(g.record())
                if a.render:
                    cam.lookat[:]=[*(.4*g.part(0).qpos[:2]+.4*g.part(1).qpos[:2]+.2*g.goal),.2]
                    ren.update_scene(g.d,camera=cam);fr=cv2.cvtColor(ren.render().copy(),cv2.COLOR_RGB2BGR)
                    cv2.rectangle(fr,(0,0),(960,60),(24,30,36),-1)
                    cv2.putText(fr,f'BLUE {REGISTRY[names[0]]["name"]}  {g.score[0]}',(18,35),cv2.FONT_HERSHEY_SIMPLEX,.75,(255,200,70),2,cv2.LINE_AA)
                    cv2.putText(fr,f'{max(0,g.duration-g.d.time):04.1f}s',(418,35),cv2.FONT_HERSHEY_SIMPLEX,.75,(235,235,235),2,cv2.LINE_AA)
                    cv2.putText(fr,f'{g.score[1]}  {REGISTRY[names[1]]["name"]} ORANGE',(650,35),cv2.FONT_HERSHEY_SIMPLEX,.75,(70,160,255),2,cv2.LINE_AA)
                    writer.write(fr)
        if a.render:writer.release();ren.close()
        if a.rated:update_elo(g)
        r=g.result();results.append(r);print(r['robots'],r['score'],r['fallen'],flush=True)
        (ROOT/'duel_last_replay.json').write_text(json.dumps({'result':r,'frames':g.frames}))
    (ROOT/'duel_results.json').write_text(json.dumps(results,indent=2))

if __name__=='__main__':main()

