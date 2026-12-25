"""MechaLab: non-combat flag collection game; simulated 3D physics."""
import argparse, json, math, time
import numpy as np
import mujoco as mj
from creature import ROOT, BASE, model_xml, init, ctrl, pose

FLAG_XML = '''<body name="flag" mocap="true" pos="3 0 0">
<geom name="flag_pole" type="capsule" fromto="0 0 .08 0 0 .85" size=".065" rgba=".95 .9 .25 1" contype="0" conaffinity="0"/>
<geom name="flag_cloth" type="box" pos=".18 0 .73" size=".175 .014 .13" rgba="1 .37 .15 1" contype="0" conaffinity="0"/>
<geom type="cylinder" pos="0 0 .012" size=".35 .012" rgba=".95 .75 .12 .55" contype="0" conaffinity="0"/>
</body>'''

class Game:
    def __init__(self, seed=123, duration=60):
        self.m=mj.MjModel.from_xml_string(model_xml().replace('</worldbody>', FLAG_XML+'</worldbody>'))
        self.d=mj.MjData(self.m)
        self.p=np.asarray(json.loads((ROOT/'gait.json').read_text())['params']) if (ROOT/'gait.json').exists() else BASE
        self.duration=duration; self.pole=mj.mj_name2id(self.m,mj.mjtObj.mjOBJ_GEOM,"flag_pole")
        self.cloth=mj.mj_name2id(self.m,mj.mjtObj.mjOBJ_GEOM,"flag_cloth")
        self.robot_geoms=[g for g in range(self.m.ngeom) if 0<self.m.geom_bodyid[g]<self.m.geom_bodyid[self.pole]]
        self.reset(seed)
    def reset(self,seed):
        self.rng=np.random.default_rng(seed)
        init(self.m,self.d,self.p)
        self.d.qvel[:]=self.rng.normal(0,.003,self.m.nv)
        self.score=0;self.events=[];self.trail=[];self.fallen=False;self.stepnum=0
        self.spawn()
    def spawn(self):
        pos=self.d.qpos[:2]
        for _ in range(100):
            theta=self.rng.uniform(-math.pi,math.pi); radius=self.rng.uniform(2.1,3.5)
            goal=pos+radius*np.array([math.cos(theta),math.sin(theta)])
            if np.max(np.abs(goal))<6.5:break
        else:
            goal=-pos*.4
        self.goal=goal.copy()
        self.d.mocap_pos[0]=[*goal,0]
        mj.mj_forward(self.m,self.d)
    def bearing(self):
        # Simulated perfect beacon supplies relative angle and range.
        delta=self.goal-self.d.qpos[:2]; yaw,_=pose(self.m,self.d)
        angle=math.atan2(delta[1],delta[0])
        return math.atan2(math.sin(angle-yaw),math.cos(angle-yaw)),float(np.linalg.norm(delta))
    def touched(self):
        # Flag is a non-solid scoring object; geometry proximity <= 1 cm is touch.
        if np.linalg.norm(self.goal-self.d.qpos[:2])>1.0:return False
        return any(mj.mj_geomDistance(self.m,self.d,g,f,.1,None)<=.01 for g in self.robot_geoms for f in (self.pole,self.cloth))
    def step(self):
        if self.fallen or self.d.time>=self.duration:return False
        if self.stepnum%4==0:
            bearing,_=self.bearing(); yaw,_=pose(self.m,self.d)
            ctrl(self.m,self.d,self.p,yaw+bearing,self.d.time)
        mj.mj_step(self.m,self.d);self.stepnum+=1
        if self.stepnum%4==0:
            if self.touched():
                self.score+=1
                self.events.append({'score':self.score,'time':round(self.d.time,3),'flag':self.goal.tolist(),'position':self.d.qpos[:2].tolist()})
                self.spawn()
            self.fallen=bool(self.d.qpos[2]<.17 or pose(self.m,self.d)[1]<.42 or not np.isfinite(self.d.qpos).all())
        return not self.fallen and self.d.time<self.duration
    def result(self):
        return dict(score=self.score,time=round(self.d.time,3),fallen=self.fallen,events=self.events)

def draw_frame(game,renderer,camera,cv2):
    m,d=game.m,game.d
    camera.lookat[:]=[*(d.qpos[:2]*.7+game.goal*.3),.28]
    renderer.update_scene(d,camera=camera)
    frame=cv2.cvtColor(renderer.render().copy(),cv2.COLOR_RGB2BGR)
    cv2.rectangle(frame,(0,0),(960,72),(24,30,36),-1)
    _,dist=game.bearing()
    cv2.putText(frame,"FLAG RUN",(18,30),cv2.FONT_HERSHEY_SIMPLEX,.8,(240,240,240),2,cv2.LINE_AA)
    cv2.putText(frame,f"SCORE {game.score:02d}    TIME {max(0,game.duration-d.time):04.1f}s   FLAG {dist:.2f}m",(18,58),cv2.FONT_HERSHEY_SIMPLEX,.65,(75,220,250),2,cv2.LINE_AA)
    cv2.rectangle(frame,(768,82),(950,264),(24,30,36),-1)
    def pix(x):return (int(859+12*x[0]),int(173-12*x[1]))
    game.trail.append(d.qpos[:2].copy())
    if len(game.trail)>1:cv2.polylines(frame,[np.array([pix(v) for v in game.trail],np.int32)],False,(230,170,90),1,cv2.LINE_AA)
    cv2.circle(frame,pix(game.goal),6,(30,220,250),-1);cv2.circle(frame,pix(d.qpos[:2]),4,(240,220,160),-1)
    return frame

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--seed',type=int,default=123);ap.add_argument('--duration',type=float,default=60);ap.add_argument('--test',type=int,default=0);ap.add_argument('--render',action='store_true');ap.add_argument('--view',action='store_true');a=ap.parse_args()
    if a.test:
        results=[]
        for seed in range(a.seed,a.seed+a.test):
            g=Game(seed,a.duration)
            while g.step():pass
            r=g.result();r['seed']=seed;results.append(r);print(seed,r['score'],r['time'],r['fallen'],flush=True)
        (ROOT/'flag_results.json').write_text(json.dumps(results,indent=2))
        return
    g=Game(a.seed,a.duration)
    if a.view:
        from mujoco import viewer
        reset=[False]
        def key(k):
            if k==ord('R'):reset[0]=True
        with viewer.launch_passive(g.m,g.d,key_callback=key) as v:
            v.cam.distance=5.;v.cam.azimuth=135;v.cam.elevation=-40
            last=-1
            while v.is_running():
                start=time.perf_counter()
                if reset[0]:g.reset(a.seed);reset[0]=False;last=-1
                if g.d.time<g.duration and not g.fallen:
                    for _ in range(4):g.step()
                if g.score!=last: print(f'Score {g.score} | {g.d.time:.2f}s',flush=True);last=g.score
                with v.lock():v.cam.lookat[:]=[*(g.d.qpos[:2]*.7+g.goal*.3),.28]
                v.sync();time.sleep(max(0,.02-(time.perf_counter()-start)))
        return
    if a.render:
        import cv2
        renderer=mj.Renderer(g.m,height=540,width=960)
        camera=mj.MjvCamera();camera.type=mj.mjtCamera.mjCAMERA_FREE;camera.distance=5.;camera.azimuth=135;camera.elevation=-40
        writer=cv2.VideoWriter(str(ROOT/'flag_run_raw.mp4'),cv2.VideoWriter_fourcc(*'mp4v'),20,(960,540));assert writer.isOpened()
        while g.step():
            if g.stepnum%10==0:writer.write(draw_frame(g,renderer,camera,cv2))
        writer.write(draw_frame(g,renderer,camera,cv2));writer.release();renderer.close()
    else:
        while g.step():pass
    print(json.dumps(g.result()),flush=True)

if __name__=='__main__':main()
