"""Trusted local policy evaluation, same 100 ms input lead as rated matches."""
import argparse, importlib.util, json
from pathlib import Path
from duel import Duel
from online_player import OFFICIAL_GAIT, frame
from duel_lockstep import validate_action

def evaluate(policy,seed=42,duration=30,record=False):
    g=Duel(("optimized","optimized"),seed,duration,fixed_params=[OFFICIAL_GAIT]*2)
    def inputs():
        o=[g.observe(i) for i in range(2)]
        return [validate_action(policy(o[0])),validate_action(g.builtin(1,o[1]))]
    first=inputs();buffer={i:first for i in range(5)};frames=[]
    while not g.done():
        k=g.tick//4
        if record and g.tick%20==0:
            frames.append({"t":g.tick/200,"score":g.score.copy(),**frame(g)})
        buffer[k+5]=inputs();a=buffer.pop(k)
        for _ in range(4):
            if g.done():break
            g.step(a)
    if record:frames.append({"t":g.tick/200,"score":g.score.copy(),**frame(g)})
    return {"seed":seed,"score":g.score.copy(),"fallen":g.fallen,"duration":g.tick/200,"frames":frames}

def main():
    p=argparse.ArgumentParser();p.add_argument("--policy",required=True);p.add_argument("--seed",type=int,default=42);p.add_argument("--matches",type=int,default=1);p.add_argument("--duration",type=float,default=30);p.add_argument("--replay");a=p.parse_args()
    spec=importlib.util.spec_from_file_location("local_policy",a.policy);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    scores=[]
    for i in range(a.matches):
        result=evaluate(m.policy,a.seed+i,a.duration,record=bool(a.replay) and i==0)
        if a.replay and i==0:
            Path(a.replay).write_text(json.dumps({"live":False,"score":result["score"],"frames":result["frames"],"players":["Local policy","Built-in"],"mode":"PRACTICE"}),encoding="utf-8")
        scores.append(result["score"]);print(json.dumps({k:v for k,v in result.items() if k!="frames"}))
    print("W/D/L",sum(x>y for x,y in scores),sum(x==y for x,y in scores),sum(x<y for x,y in scores))
if __name__=="__main__":main()
