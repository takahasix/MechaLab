"""Public beta relay. No simulation or untrusted executable code on the server."""
import asyncio, hashlib, json, math, os, random, re, secrets, sqlite3, time
from pathlib import Path
from aiohttp import web
from duel_lockstep import validate_action
ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ.get("MECHALAB_DATA",str(ROOT/"server_data")))
DATA.mkdir(exist_ok=True)
DB=sqlite3.connect(DATA/"arena.sqlite3")
DB.execute("CREATE TABLE IF NOT EXISTS players(id TEXT PRIMARY KEY,name TEXT,rating REAL DEFAULT 1500,games INT DEFAULT 0)")
DB.execute("CREATE TABLE IF NOT EXISTS matches(id TEXT PRIMARY KEY,stamp REAL,players TEXT,score TEXT,rating REAL,frames TEXT)")
DB.commit()
WAIT=[]; LIVE={}; CONNECTIONS=set(); MAX_MATCHES=8; MAX_FRAMES=310
PROTOCOL="mujoco-4.2.0-buffered-v1"
def safe_name(s):
    if not isinstance(s,str) or not re.fullmatch(r"[\w .-]{1,24}",s):raise ValueError("invalid display name")
    return s
def number(x,limit=100):
    return type(x) in (int,float) and math.isfinite(x) and abs(x)<=limit
def frame_ok(f):
    return isinstance(f,dict) and isinstance(f.get("robots"),list) and len(f["robots"])==2 and all(isinstance(r,list) and len(r)==17 and all(isinstance(v,list) and len(v)==3 and all(number(x) for x in v) for v in r) for r in f["robots"]) and isinstance(f.get("flag"),list) and len(f["flag"])==2 and all(number(x) for x in f["flag"])
async def msg(ws,obj):await ws.send_json(obj, dumps=lambda x:json.dumps(x,allow_nan=False,separators=(",",":")))
class Match:
    def __init__(self,peers):
        self.id=secrets.token_hex(8);self.peers=peers;self.seed=random.randint(1,2**31-1);self.pairs={};self.states={};self.ready={};self.frames=[];self.final=False;self.ticks=[-1,-1];self.inputs=[4,4];self.created=time.time();self.score=[0,0]
    async def both(self,obj):
        await asyncio.gather(*(msg(p["ws"],obj) for p in self.peers))
    async def finish(self,score=None,reason="disconnect"):
        if self.final:return
        self.final=True
        if score is not None:
            ids=[p["id"] for p in self.peers];names=[p["name"] for p in self.peers]
            with DB:
                for i,n in zip(ids,names):DB.execute("INSERT OR IGNORE INTO players(id,name) VALUES (?,?)",(i,n))
                ratings=[DB.execute("SELECT rating FROM players WHERE id=?",(i,)).fetchone()[0] for i in ids]
                e=1/(1+10**((ratings[1]-ratings[0])/400));a=.5 if score[0]==score[1] else float(score[0]>score[1]);d=24*(a-e)
                for i,n,x in zip(ids,names,[d,-d]):DB.execute("UPDATE players SET name=?,rating=rating+?,games=games+1 WHERE id=?",(n,x,i))
                DB.execute("INSERT INTO matches VALUES(?,?,?,?,?,?)",(self.id,time.time(),json.dumps(names),json.dumps(score),max(ratings),json.dumps(self.frames)))
                DB.execute("DELETE FROM matches WHERE id IN (SELECT id FROM matches ORDER BY stamp DESC LIMIT -1 OFFSET 200)")
            reason="agreed"
        LIVE.pop(self.id,None)
        await asyncio.gather(*(msg(p["ws"],{"type":"result","status":reason,"score":score}) for p in self.peers),return_exceptions=True)
    async def process(self,i,p):
        if self.final:return
        t=p.get("type")
        if t=="ready":
            if i in self.ready:raise ValueError("duplicate ready")
            self.ready[i]=validate_action(p["action"])
            if len(self.ready)==2:await self.both({"type":"go","actions":[self.ready[0],self.ready[1]]})
            return
        k=p.get("tick")
        if type(k)!=int or len(self.ready)!=2:raise ValueError("bad tick")
        if t=="input":
            if k!=self.inputs[i]+1 or k>1504 or k>min(self.ticks)//4+12:raise ValueError("input out of range")
            self.inputs[i]=k;d=self.pairs.setdefault(k,{})
            d[i]=validate_action(p["action"])
            if len(d)==2:
                del self.pairs[k];await self.both({"type":"actions","tick":k,"actions":[d[0],d[1]]})
        elif t=="state":
            if not (0<=k<=6000 and self.ticks[i]<k<=self.ticks[i]+5 and k<=max(0,self.ticks[1-i])+48):raise ValueError("state out of range")
            score=p.get("score");done=p.get("done");h=p.get("digest")
            if not isinstance(score,list) or len(score)!=2 or not all(type(x)==int and 0<=x<=1500 for x in score) or type(done)!=bool or not isinstance(h,str) or not re.fullmatch("[0-9a-f]{64}",h):raise ValueError("invalid state")
            if k==6000 and not done:raise ValueError("match duration exceeded")
            self.ticks[i]=k;d=self.states.setdefault(k,{});d[i]=(h,score,done,p.get("frame"))
            if len(d)==2:
                del self.states[k]
                if d[0][:3]!=d[1][:3] or any(b<a for a,b in zip(self.score,score)):
                    await self.finish(reason="divergence");return
                self.score=score
                if k%20==0 or done:
                    f=d[0][3]
                    if not frame_ok(f) or f!=d[1][3]:await self.finish(reason="frame disagreement");return
                    entry={"t":k/200,"score":score,"robots":f["robots"],"flag":f["flag"]}
                    if len(self.frames)<MAX_FRAMES:self.frames.append(entry)
                    elif done:self.frames[-1]=entry
                if done:await self.finish(score)
        else:raise ValueError("unknown packet")
async def play(req):
    if len(CONNECTIONS)>=24 or len(WAIT)>=16 or len(LIVE)>=MAX_MATCHES:return web.Response(status=503,text="Arena busy")
    ws=web.WebSocketResponse(max_msg_size=8192,heartbeat=15);await ws.prepare(req);CONNECTIONS.add(ws)
    peer=None
    try:
        p=await ws.receive_json(timeout=10)
        if p.get("protocol")!=PROTOCOL:raise ValueError("update required")
        name=safe_name(p.get("name"));token=p.get("token")
        if not isinstance(token,str) or not re.fullmatch("[0-9a-f]{64}",token):raise ValueError("invalid player token")
        pid=hashlib.sha256(token.encode()).hexdigest()
        if any(x["id"]==pid for x in WAIT) or any(x["id"]==pid for m in LIVE.values() for x in m.peers):raise ValueError("already connected")
        peer={"ws":ws,"id":pid,"name":name,"match":None}
        WAIT.append(peer);await msg(ws,{"type":"waiting"})
        if len(WAIT)>=2 and len(LIVE)<MAX_MATCHES:
            pair=WAIT[:2];del WAIT[:2];m=Match(pair);LIVE[m.id]=m
            for i,x in enumerate(pair):
                x["match"]=m;x["slot"]=i
                await msg(x["ws"],{"type":"start","slot":i,"seed":m.seed,"duration":30,"id":m.id})
        while not ws.closed:
            p=await ws.receive_json(timeout=120 if peer["match"] is None else 15)
            if peer["match"] and time.time()-peer["match"].created>120:raise ValueError("match timeout")
            if peer["match"] is None:raise ValueError("not matched")
            await peer["match"].process(peer["slot"],p)
            if peer["match"].final:break
    except (ValueError,KeyError,TypeError,asyncio.TimeoutError,ConnectionError,web.HTTPException):
        pass
    finally:
        if peer in WAIT:WAIT.remove(peer)
        if peer and peer["match"]:await peer["match"].finish()
        CONNECTIONS.discard(ws);await ws.close()
    return ws
async def listing(req):
    ranked=[{"name":n,"rating":round(r),"games":g} for n,r,g in DB.execute("SELECT name,rating,games FROM players ORDER BY rating DESC LIMIT 100")]
    past=[{"id":i,"players":json.loads(p),"score":json.loads(s),"rating":round(r),"stamp":t} for i,t,p,s,r in DB.execute("SELECT id,stamp,players,score,rating FROM matches ORDER BY rating DESC,stamp DESC LIMIT 30")]
    live=[{"id":m.id,"players":[p["name"] for p in m.peers],"score":m.score} for m in LIVE.values()]
    return web.json_response({"live":live,"past":past,"ranking":ranked})
async def replay(req):
    i=req.match_info["id"]
    if not re.fullmatch("[0-9a-f]{16}",i):raise web.HTTPNotFound()
    if i in LIVE:
        m=LIVE[i];return web.json_response({"live":True,"frames":m.frames[-10:],"score":m.score})
    row=DB.execute("SELECT frames,score FROM matches WHERE id=?",(i,)).fetchone()
    if not row:raise web.HTTPNotFound()
    return web.json_response({"live":False,"frames":json.loads(row[0]),"score":json.loads(row[1])})
async def training(req):
    # Read-only, fixed file names. No arbitrary file access or public code execution.
    name={"status":"training_status.json","latest":"training_preview.json","best":"training_best.json"}.get(req.match_info["kind"])
    if name is None:raise web.HTTPNotFound()
    f=DATA/name
    try:
        if f.stat().st_size>4_000_000:raise web.HTTPRequestEntityTooLarge(max_size=4_000_000,actual_size=f.stat().st_size)
        value=json.loads(f.read_text(encoding="utf-8"))
        if name=="training_status.json" and value.get("state")=="training" and time.time()-value.get("updated",0)>90:value["state"]="stale"
        return web.json_response(value,headers={"Cache-Control":"no-store"})
    except (OSError,ValueError):raise web.HTTPNotFound()
async def index(req):return web.FileResponse(ROOT/"public"/"index.html")
async def download(req):
    f=ROOT/"public"/"MechaLab-windows.zip"
    if not f.is_file():raise web.HTTPNotFound()
    return web.FileResponse(f,headers={"Content-Disposition":"attachment; filename=MechaLab-windows.zip"})
def app():
    a=web.Application(client_max_size=8192);a.router.add_get("/",index);a.router.add_get("/play",play);a.router.add_get("/api/arena",listing);a.router.add_get("/api/training/{kind}",training);a.router.add_get("/api/match/{id}",replay);a.router.add_get("/download",download);return a
if __name__=="__main__":web.run_app(app(),host="127.0.0.1",port=int(os.environ.get("MECHALAB_PORT","8767")),access_log=None)
