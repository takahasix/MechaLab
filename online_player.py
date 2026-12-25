"""MechaLab online player. User policy runs on this computer, not the relay."""
import argparse, asyncio, importlib.util, json, os, queue, secrets, sys, threading, time
from pathlib import Path
from aiohttp import ClientSession, ClientTimeout
from duel import Duel
from duel_lockstep import digest,validate_action
import mujoco as mj
PROTOCOL="mujoco-4.2.0-buffered-v1"
DEFAULT="https://takahasix.ooguy.com/mechalab/"
# Pinned protocol defaults. Local gait.json training must not change rated physics.
OFFICIAL_GAIT=[0.30091534011488186, 0.12061806752345942, 2.82758465163717, 0.38514499915186756, 0.14877684831322716, 0.5598678096516485, 45.01727958256103, 1.187293642782001, 1.4534501973864735, 0.8297509209871038]
def frame(g):
    bots=[]
    for i in range(2):
        r=[g.d.xpos[g.body[i]].tolist()]
        for leg in ("FL","FR","RL","RR"):
            for part in ("hip","thigh","shin"):
                j=mj.mj_name2id(g.m,mj.mjtObj.mjOBJ_BODY,f"r{i}_{leg}_{part}");r.append(g.d.xpos[j].tolist())
            j=mj.mj_name2id(g.m,mj.mjtObj.mjOBJ_GEOM,f"r{i}_{leg}_foot");r.append(g.d.geom_xpos[j].tolist())
        bots.append(r)
    return {"robots":bots,"flag":g.goal.tolist()}
def local_identity(name):
    root=Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"MechaLab";root.mkdir(exist_ok=True)
    f=root/"identity.json"
    if f.exists(): d=json.loads(f.read_text())
    else:d={"token":secrets.token_hex(32)}
    d["name"]=name;f.write_text(json.dumps(d));return d["token"]
async def player(url,name,token,policy=None,view=False):
    async with ClientSession(timeout=ClientTimeout(total=None,sock_connect=15)) as s:
        async with s.ws_connect(url.rstrip("/")+"/play",max_msg_size=32768,heartbeat=15) as w:
            await w.send_json({"protocol":PROTOCOL,"name":name,"token":token})
            p=await w.receive_json(timeout=120);print("Waiting for opponent...",flush=True)
            p=await w.receive_json(timeout=120)
            if p["type"]!="start":raise RuntimeError(p)
            slot=p["slot"];g=Duel(("optimized","optimized"),p["seed"],p["duration"],fixed_params=[OFFICIAL_GAIT,OFFICIAL_GAIT])
            def act():
                o=g.observe(slot)
                return validate_action(policy(o) if policy else g.builtin(slot,o))
            await w.send_json({"type":"ready","action":act()})
            p=await w.receive_json(timeout=30)
            if p["type"]!="go":raise RuntimeError(p)
            print("MATCH",p.get("id",""),"slot",slot,flush=True)
            buf={k:p["actions"] for k in range(5)};inbox=asyncio.Queue()
            async def read():
                async for m in w:
                    if m.type.name=="TEXT":await inbox.put(json.loads(m.data))
                await inbox.put({"type":"closed"})
            task=asyncio.create_task(read());next_at=time.perf_counter();last=None;viewer=None
            if view:
                from mujoco import viewer as vmod
                viewer=vmod.launch_passive(g.m,g.d);viewer.cam.distance=9;viewer.cam.azimuth=135;viewer.cam.elevation=-50
            def accept(p):
                if p["type"]=="result":return p
                if p["type"]=="closed":return {"status":"disconnected"}
                if p["type"]=="actions":buf[p["tick"]]=p["actions"]
            try:
                while True:
                    k=g.tick//4;done=g.done()
                    state={"type":"state","tick":g.tick,"digest":digest(g),"score":g.score.copy(),"done":done}
                    if g.tick%20==0 or done:state["frame"]=frame(g)
                    await w.send_json(state)
                    if done:
                        while True:
                            r=accept(await asyncio.wait_for(inbox.get(),15))
                            if r:print(r,flush=True);return r
                    await w.send_json({"type":"input","tick":k+5,"action":act()})
                    await asyncio.sleep(max(0,next_at-time.perf_counter()))
                    while not inbox.empty():
                        r=accept(inbox.get_nowait())
                        if r:return r
                    while k not in buf:
                        r=accept(await asyncio.wait_for(inbox.get(),15))
                        if r:return r
                    before=time.perf_counter();a=buf.pop(k)
                    for _ in range(4):
                        if g.done():break
                        g.step(a)
                    if g.score!=last:print("SCORE",g.score,flush=True);last=g.score.copy()
                    if viewer is not None:
                        if not viewer.is_running():return {"status":"closed"}
                        viewer.sync()
                    next_at=max(next_at+.02,before+.02)
            finally:
                task.cancel()
                if viewer:viewer.close()
def main():
    p=argparse.ArgumentParser();p.add_argument("--url",default=DEFAULT);p.add_argument("--name");p.add_argument("--headless",action="store_true");p.add_argument("--policy",help="locally written Python file defining policy(observation)");p.add_argument("--ephemeral",action="store_true");a=p.parse_args()
    name=a.name or input("Player name: ").strip();token=secrets.token_hex(32) if a.ephemeral else local_identity(name);policy=None
    if a.policy:
        spec=importlib.util.spec_from_file_location("local_policy",a.policy);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);policy=mod.policy
    r=asyncio.run(player(a.url,name,token,policy,not a.headless));print("MATCH RESULT",r,flush=True)
    if r.get("status")!="agreed":sys.exit(2)
if __name__=="__main__":main()
