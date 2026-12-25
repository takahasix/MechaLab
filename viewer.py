"""Keyboard demo: arrow keys or numpad-style 1-8 select world heading; R resets."""
import math, time, json
import numpy as np
import mujoco as mj
from mujoco import viewer
from creature import ROOT, model_xml, init, ctrl, BASE
p=np.array(json.loads((ROOT/'gait.json').read_text())['params']) if (ROOT/'gait.json').exists() else BASE
m=mj.MjModel.from_xml_string(model_xml()); d=mj.MjData(m);init(m,d,p)
heading=0.; reset=False
def key(k):
    global heading,reset
    lookup={262:0,265:90,263:180,264:-90,ord('1'):0,ord('2'):45,ord('3'):90,ord('4'):135,ord('5'):180,ord('6'):-135,ord('7'):-90,ord('8'):-45}
    if k in lookup:heading=math.radians(lookup[k]);print('Heading',lookup[k],flush=True)
    if k==ord('R'):reset=True
print('Arrow keys / 1-8: target direction; R: reset',flush=True)
with viewer.launch_passive(m,d,key_callback=key) as v:
    v.cam.distance=2.8;v.cam.azimuth=135;v.cam.elevation=-23
    while v.is_running():
        t=time.perf_counter()
        if reset:init(m,d,p);reset=False
        for _ in range(4):
            if _==0:ctrl(m,d,p,heading,d.time)
            mj.mj_step(m,d)
        with v.lock():
            v.cam.lookat[:]=d.qpos[:3];v.cam.lookat[2]=.25
        v.sync()
        time.sleep(max(0,.02-(time.perf_counter()-t)))

