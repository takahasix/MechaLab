"""Public flag-sport training demonstration. All simulation runs locally.
Publishes only bounded episode snapshots and numeric progress, not model/code.
"""
import argparse, json, math, os, random, time
from pathlib import Path
from duel import Duel
from online_player import OFFICIAL_GAIT, frame
from duel_lockstep import validate_action

ROOT=Path(__file__).resolve().parent
DEFAULT=[0.,0.,0.,0.]
BOUNDS=[(-1.1,1.1),(-1.0,1.0),(-1.0,1.0),(-.5,.5)]

def policy_for(p):
    def policy(o):
        a=o["flag"]["bearing_rad"];d=o["flag"]["distance_m"]
        # Learned steering correction for the virtual flag sport.
        vx,vy,_=o["body_velocity"]
        a+=p[0]*math.sin(a)+p[1]*math.tanh(vy)+p[2]*math.sin(a)*math.exp(-d)+p[3]*math.tanh(vx)*math.sin(a)
        return {"bearing_rad":math.atan2(math.sin(a),math.cos(a))}
    return policy

def episode(p,seed,duration,record=False):
    g=Duel(("optimized","optimized"),seed,duration,fixed_params=[OFFICIAL_GAIT]*2)
    policy=policy_for(p);frames=[];acc=0.;count=0
    def actions():
        o=[g.observe(i) for i in range(2)]
        return [validate_action(policy(o[0])),validate_action(g.builtin(1,o[1]))]
    first=actions();buf={i:first for i in range(5)}
    while not g.done():
        k=g.tick//4
        if record and g.tick%20==0:frames.append({"t":g.tick/200,"score":g.score.copy(),**frame(g)})
        acc+=min(15.,g.observe(0)["flag"]["distance_m"]);count+=1
        buf[k+5]=actions();a=buf.pop(k)
        for _ in range(4):
            if g.done():break
            g.step(a)
    if record:frames.append({"t":g.tick/200,"score":g.score.copy(),**frame(g)})
    score=g.score.copy()
    reward=score[0]-score[1]+.10*score[0]-.03*acc/max(1,count)-.3*int(g.fallen[0])
    return {"seed":seed,"score":score,"frames":frames,"reward":reward,"fallen":g.fallen,"duration":g.tick/200}

def write_atomic(path,data):
    tmp=path.with_suffix(".tmp")
    text=json.dumps(data,allow_nan=False,separators=(",",":"))
    tmp.write_text(text,encoding="utf-8")
    for i in range(12):
        try:os.replace(tmp,path);return
        except PermissionError:time.sleep(.05*(i+1))
    raise RuntimeError("Could not publish training snapshot")

def run(args):
    out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    rng=random.Random(args.seed);started=time.time()
    status={"id":"local-demo","name":"Steering evolution","method":"Evolutionary search · 4 parameters","state":"training","candidate":0,"total":args.candidates,"episodes":0,"best":None,"baseline":None,"history":[],"started":started,"updated":started,"phase":"training","holdout":None}
    best=DEFAULT[:];best_reward=float("-inf");pool=[]
    seeds=[42,43,44]
    def publish():
        status["updated"]=time.time()
        write_atomic(out/"training_status.json",status)
    def snapshot(r,c,best=False):
        v={"live":False,"players":["Training robot","Built-in"],"score":r["score"],"frames":r["frames"],"mode":"TRAINING","candidate":c,"seed":r["seed"],"reward":r["reward"],"episode_id":f"{int(started)}-{c}-{r['seed']}"}
        write_atomic(out/("training_best.json" if best else "training_preview.json"),v)
    publish()
    try:
        for n in range(1,args.candidates+1):
            if n==1:p=DEFAULT[:]
            elif n<9 or rng.random()<.22:p=[rng.uniform(a,b) for a,b in BOUNDS]
            else:
                parent=rng.choice(pool)[1]
                scale=.40*(1-n/args.candidates)+.06
                p=[max(a,min(b,x+rng.gauss(0,scale*(b-a)))) for x,(a,b) in zip(parent,BOUNDS)]
            rs=[]
            for k,seed in enumerate(seeds):
                r=episode(p,seed,args.duration,record=k==0)
                rs.append(r);status["episodes"]+=1
                if k==0:
                    snapshot(r,n);status["latest_candidate"]=n;publish()
            reward=sum(r["reward"] for r in rs)/len(rs)
            pool=sorted(pool+[(reward,p)],key=lambda x:x[0],reverse=True)[:8]
            if n==1:status["baseline"]=reward
            if reward>best_reward:
                best_reward=reward;best=p[:];status["best"]=reward;status["best_candidate"]=n;snapshot(rs[0],n,best=True)
                write_atomic(out/"training_policy.json",{"params":best,"training_reward":best_reward})
            status["candidate"]=n;status["recent_score"]=rs[0]["score"];status["latest_reward"]=reward
            status["history"].append({"candidate":n,"reward":reward,"best":best_reward})
            publish()
            print(f"TRAIN {n}/{args.candidates} episodes {status['episodes']} fitness {reward:.4f} best {best_reward:.4f}",flush=True)
        status["phase"]="holdout";publish()
        result={}
        for label,p in [("baseline",DEFAULT),("trained",best)]:
            rows=[]
            for seed in range(100,112):
                r=episode(p,seed,args.duration,record=(label=="trained" and seed==100));rows.append(r)
                if label=="trained" and seed==100:snapshot(r,args.candidates+1)
            result[label]={"matches":len(rows),"wins":sum(r["score"][0]>r["score"][1] for r in rows),"draws":sum(r["score"][0]==r["score"][1] for r in rows),"losses":sum(r["score"][0]<r["score"][1] for r in rows),"points":[sum(r["score"][i] for r in rows) for i in range(2)],"mean_reward":sum(r["reward"] for r in rows)/len(rows)}
        status["holdout"]=result;status["state"]="complete";publish()
        print("HOLDOUT",json.dumps(result),flush=True)
    except BaseException:
        status["state"]="stopped";publish();raise

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--candidates",type=int,default=120);p.add_argument("--duration",type=int,default=16);p.add_argument("--seed",type=int,default=20261225);p.add_argument("--out",default=str(ROOT/"server_data"));args=p.parse_args()
    if not 2<=args.candidates<=300 or not 5<=args.duration<=30:raise SystemExit("invalid bounds")
    run(args)
