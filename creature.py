import argparse, json, math, time
from pathlib import Path
import numpy as np
import mujoco as mj
from scipy.optimize import differential_evolution

ROOT=Path(__file__).resolve().parent
L1=L2=.24
LEGS=[('FL',.26,.15,1,0),('FR',.26,-.15,-1,.5),('RL',-.26,.15,1,.5),('RR',-.26,-.15,-1,0)]
def model_xml():
    parts=[]; acts=[]
    for name,x,y,side,phase in LEGS:
        color="0.16 0.63 0.82 1" if side==1 else "0.9 0.51 0.16 1"
        parts.append(f'''<body name="{name}_hip" pos="{x} {y} 0">
          <joint name="{name}_abd" axis="1 0 0" range="-60 60"/>
          <geom type="sphere" size=".055" mass=".12" rgba="{color}"/>
          <body name="{name}_thigh">
            <joint name="{name}_pitch" axis="0 1 0" range="-115 115"/>
            <geom type="capsule" fromto="0 0 0 0 0 -{L1}" size=".035" mass=".42" rgba="{color}"/>
            <body name="{name}_shin" pos="0 0 -{L1}">
              <joint name="{name}_knee" axis="0 1 0" range="0 150"/>
              <geom type="capsule" fromto="0 0 0 0 0 -{L2}" size=".027" mass=".25" rgba=".67 .72 .78 1"/>
              <geom name="{name}_foot" type="sphere" pos="0 0 -{L2}" size=".045" mass=".1" rgba=".17 .21 .24 1"/>
            </body>
          </body>
        </body>''')
        for j in ['abd','pitch','knee']:
            acts.append(f'<motor name="{name}_{j}_motor" joint="{name}_{j}" gear="1" ctrllimited="true" ctrlrange="-18 18"/>')
    return f'''<mujoco model="Meka quadruped">
    <compiler angle="degree"/>
    <option timestep=".005" gravity="0 0 -9.81" integrator="implicitfast" iterations="30"/>
    <default><joint damping=".3" armature=".012" limited="true"/><geom friction="1.2 .015 .001" condim="3" solref=".008 1"/></default>
    <visual><global offwidth="960" offheight="540"/><quality shadowsize="2048"/><map znear=".01"/><headlight ambient=".3 .3 .3" diffuse=".7 .7 .7"/></visual>
    <asset><texture name="grid" type="2d" builtin="checker" rgb1=".20 .23 .27" rgb2=".30 .34 .39" width="128" height="128"/><material name="ground" texture="grid" texrepeat="60 60" reflectance=".02"/></asset>
    <worldbody><light pos="2 -3 5" dir="-.2 .3 -1" diffuse=".85 .85 .85" castshadow="true"/>
    <geom name="floor" type="plane" size="30 30 .1" material="ground"/>
    <body name="robot" pos="0 0 .44"><freejoint/>
     <geom name="torso" type="box" size=".29 .15 .075" mass="3.5" rgba=".55 .61 .68 1"/>
     <geom name="head" type="box" pos=".31 0 .055" size=".095 .095 .065" mass=".35" rgba=".19 .51 .67 1"/>
     <geom name="eye" type="box" pos=".408 0 .06" size=".008 .07 .018" mass=".01" rgba=".35 .9 1 1"/>
     {''.join(parts)}
    </body></worldbody><actuator>{''.join(acts)}</actuator></mujoco>'''

def ik(x,y,z):
    a=math.atan2(y,-z)
    r=math.hypot(y,z)
    reach=math.hypot(x,r)
    if reach>.475: x*=.475/reach;r*=.475/reach
    k=math.acos(np.clip((x*x+r*r-L1*L1-L2*L2)/(2*L1*L2),-.99,.999))
    h=math.atan2(-x,r)-math.atan2(L2*math.sin(k),L1+L2*math.cos(k))
    return np.array([a,h,k])

def init(m,d,p):
    mj.mj_resetData(m,d)
    height=p[0]; spread=p[1]
    d.qpos[:3]=[0,0,height+.045]
    d.qpos[3:7]=[1,0,0,0]
    d.qpos[7:]=np.concatenate([ik(0,side*spread,-height) for _,x,y,side,phase in LEGS])
    mj.mj_forward(m,d)

def pose(m,d):
    R=d.xmat[1].reshape(3,3)
    yaw=math.atan2(R[1,0],R[0,0])
    return yaw,R[2,2]

def ctrl(m,d,p,angle,t):
    height,spread,freq,stride,lift,stance,kp,kd,turn,xygain=p
    yaw,up=pose(m,d)
    error=math.atan2(math.sin(angle-yaw),math.cos(angle-yaw))
    # Direction input is a simulated bearing. No body teleportation or applied root force.
    speed=math.cos(error)
    vx=speed*stride
    vy=xygain*math.sin(error)*stride
    omega=np.clip(turn*error,-1.1,1.1)*stride
    out=[]
    for name,x,y,side,phase in LEGS:
        u=(t*freq+phase)%1
        dx=vx-omega*(y+side*spread)
        dy=vy+omega*x
        if u<stance:
            q=.5-u/stance; z=-height
        else:
            f=(u-stance)/(1-stance); q=-.5+f
            # smooth clearance, zero at both endpoints
            z=-height+lift*math.sin(math.pi*f)
        out.extend(ik(dx*q,side*spread+dy*q,z))
    d.ctrl[:]=np.clip(kp*(np.asarray(out)-d.qpos[7:])-kd*d.qvel[6:],-18,18)

def trial(m,p,angle,seconds=5,seed=0,record=None):
    d=mj.MjData(m);init(m,d,p)
    rng=np.random.default_rng(seed)
    d.qvel[:]=rng.normal(0,.003,m.nv)
    dt=m.opt.timestep; n=round(seconds/dt); target=np.array([math.cos(angle),math.sin(angle)])
    start=d.qpos[:2].copy(); min_z=10.; min_up=1.; energy=0.; fallen=False
    for i in range(n):
        if i%4==0:ctrl(m,d,p,angle,i*dt)
        mj.mj_step(m,d)
        energy+=float(np.abs(d.ctrl*d.qvel[6:]).sum())*dt
        min_z=min(min_z,float(d.qpos[2]));min_up=min(min_up,pose(m,d)[1])
        if record and i%10==0:record(m,d,i*dt,angle)
        if d.qpos[2]<.17 or pose(m,d)[1]<.42 or not np.isfinite(d.qpos).all():
            fallen=True;break
    disp=d.qpos[:2]-start
    forward=float(disp@target); lateral=float(disp@np.array([-target[1],target[0]]))
    return dict(angle_deg=float(np.rad2deg(angle)),forward=forward,lateral=lateral,x=float(disp[0]),y=float(disp[1]),fallen=fallen,seconds=(i+1)*dt,energy_j=energy,min_z=min_z,min_up=min_up,
                score=forward-.85*abs(lateral)-5*float(fallen)-.0001*energy)

BASE=np.array([.38,.10,1.7,.20,.08,.64,65,2.5,1.0,.5])
BOUNDS=[(.30,.43),(.06,.16),(.9,3.0),(.12,.40),(.04,.15),(.55,.78),(35,105),(1,5),(.4,2.2),(.0,1.0)]
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--train',action='store_true');ap.add_argument('--iter',type=int,default=12);ap.add_argument('--render',action='store_true');ap.add_argument('--view',action='store_true');a=ap.parse_args()
    (ROOT/'creature.xml').write_text(model_xml(),encoding='utf-8')
    m=mj.MjModel.from_xml_string(model_xml())
    print('MODEL nq',m.nq,'nv',m.nv,'motors',m.nu,'mass',sum(m.body_mass),flush=True)
    f=ROOT/'gait.json';p=BASE
    if f.is_file(): p=np.array(json.loads(f.read_text())['params'])
    if a.train:
        angles=np.deg2rad([0,45,-45,90,-90,180]);count=0;best=-1e9
        def loss(v):
            nonlocal count,best
            count+=1
            rr=[trial(m,v,ang,4,seed=42) for ang in angles]
            score=np.mean([x['score'] for x in rr])
            if score>best:
                best=score;f.write_text(json.dumps(dict(params=list(v),score=float(score),evaluations=count)),encoding='utf-8')
                print('BEST',count,round(score,3),'dist',[round(x['forward'],2) for x in rr],'falls',sum(x['fallen'] for x in rr),flush=True)
            return -score
        loss(p)
        result=differential_evolution(loss,BOUNDS,maxiter=a.iter,popsize=5,seed=20261225,polish=False,x0=p,workers=1,updating='immediate')
        p=np.array(json.loads(f.read_text())['params'])
    tests=[trial(m,p,ang,8,seed=71) for ang in np.deg2rad([0,45,90,135,180,-90])]
    (ROOT/'results.json').write_text(json.dumps(dict(params=list(p),tests=tests),indent=2),encoding='utf-8')
    print(json.dumps(tests),flush=True)
    if a.render:
        import cv2
        renderer=mj.Renderer(m,height=540,width=960)
        camera=mj.MjvCamera();camera.type=mj.mjtCamera.mjCAMERA_FREE;camera.distance=2.3;camera.azimuth=135;camera.elevation=-28
        writer=cv2.VideoWriter(str(ROOT/'walk.mp4'),cv2.VideoWriter_fourcc(*'mp4v'),20,(960,540))
        assert writer.isOpened()
        for angle in np.deg2rad([0,90,180]):
            path=[]
            def record(m,d,t,angle):
                camera.lookat[:]=d.qpos[:3]; camera.lookat[2]=.28
                renderer.update_scene(d,camera=camera);frame=renderer.render().copy();frame=cv2.cvtColor(frame,cv2.COLOR_RGB2BGR)
                cv2.putText(frame,f'WALK TEST  |  target bearing {np.rad2deg(angle):.0f} deg  |  {t:.1f}s',(25,38),cv2.FONT_HERSHEY_SIMPLEX,.7,(245,245,245),2,cv2.LINE_AA)
                cv2.putText(frame,f'Position: ({d.qpos[0]:+.2f}, {d.qpos[1]:+.2f}) m   12 torque-limited joints',(25,515),cv2.FONT_HERSHEY_SIMPLEX,.62,(240,240,240),1,cv2.LINE_AA)
                path.append(d.qpos[:2].copy())
                cv2.rectangle(frame,(755,75),(940,260),(24,32,42),-1)
                cx,cy=847,167; scale=11.0
                cv2.arrowedLine(frame,(cx,cy),(int(cx+75*math.cos(angle)), int(cy-75*math.sin(angle))),(100,220,250),2,cv2.LINE_AA,tipLength=.15)
                pts=np.array([[int(cx+scale*v[0]),int(cy-scale*v[1])] for v in path],np.int32)
                if len(pts)>1:cv2.polylines(frame,[pts],False,(255,200,110),2,cv2.LINE_AA)
                cv2.circle(frame,tuple(pts[-1]),4,(255,200,110),-1)
                cv2.putText(frame,"TARGET / PATH",(767,95),cv2.FONT_HERSHEY_SIMPLEX,.43,(240,240,240),1,cv2.LINE_AA)
                writer.write(frame)
            trial(m,p,angle,7,seed=71,record=record)
        writer.release();renderer.close()
    if a.view:
        import mujoco.viewer
        d=mj.MjData(m);init(m,d,p)
        with mujoco.viewer.launch_passive(m,d) as view:
            start=time.time()
            while view.is_running():
                ang=(int((time.time()-start)//10)%4)*math.pi/2
                ctrl(m,d,p,ang,d.time)
                mj.mj_step(m,d);view.cam.lookat[:]=d.qpos[:3];view.sync();time.sleep(m.opt.timestep)
if __name__=='__main__':main()



