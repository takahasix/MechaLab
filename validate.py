import json, math
import numpy as np
import mujoco as mj
from creature import model_xml, ROOT, trial, init, ctrl, BASE, pose
m=mj.MjModel.from_xml_string(model_xml())
p=np.array(json.loads((ROOT/'gait.json').read_text())['params'])
angles=np.deg2rad(np.arange(0,360,45))
def vector_tests(par):
    rows=[trial(m,par,a,8,seed=s) for s in [71,137,509] for a in angles]
    for r in rows:
        r['error_deg']=float(np.rad2deg(math.atan2(abs(r['lateral']),r['forward'])))
        r['success']=not r['fallen'] and r['forward']>0.5 and r['error_deg']<45
    return dict(trials=rows,success=sum(r['success'] for r in rows),fall=sum(r['fallen'] for r in rows),N=len(rows),mean_forward=float(np.mean([r['forward'] for r in rows])),mean_error=float(np.mean([r['error_deg'] for r in rows])))
out={'baseline':vector_tests(BASE),'optimized':vector_tests(p)}
d=mj.MjData(m);init(m,d,p)
switch=[]
for angle in [0,math.pi/2,math.pi,-math.pi/2]:
    start=d.qpos[:2].copy()
    for i in range(1600):
        if i%4==0:ctrl(m,d,p,angle,d.time)
        mj.mj_step(m,d)
        if d.qpos[2]<.17 or pose(m,d)[1]<.42:break
    delta=d.qpos[:2]-start
    f=float(delta@np.array([math.cos(angle),math.sin(angle)]))
    l=float(delta@np.array([-math.sin(angle),math.cos(angle)]))
    switch.append(dict(angle_deg=math.degrees(angle),forward=f,lateral=l,fallen=bool(i<1599),error_deg=math.degrees(math.atan2(abs(l),f))))
out['continuous_switch']=switch
(ROOT/'validation.json').write_text(json.dumps(out,indent=2))
print(json.dumps({k:{x:y for x,y in v.items() if x!='trials'} if isinstance(v,dict) else v for k,v in out.items()},indent=2))

