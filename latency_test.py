import json,sys,subprocess,time
from pathlib import Path
from duel_lockstep import relay,ROOT
results=[]
for latency in [0,10,20,50,100]:
    procs=[]
    def ready(port):
        for role in ('player','player','spectator'):
            procs.append(subprocess.Popen([sys.executable,str(ROOT/'duel_lockstep.py'),'--client',str(port),'--role',role],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True))
    r=relay(0,6,latency_ms=latency,ready=ready,filename=f'lockstep_latency_{latency}.json')
    for p in procs:
        out,err=p.communicate(timeout=10)
        assert p.returncode==0,(out,err)
    assert r['status']=='agreed'
    results.append(r);print('DELAY_RESULT',json.dumps(r),flush=True)
    (ROOT/'latency_results.json').write_text(json.dumps(results,indent=2))
assert len(set(r['digest'] for r in results))==1
