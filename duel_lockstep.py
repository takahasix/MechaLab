"""MechaLab experimental lockstep online mode. Relay has no physics engine dependency.
Localhost test only. Both independent clients simulate, relay checks agreement.
"""
import argparse, concurrent.futures, hashlib, json, math, socket, struct, subprocess, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
MAX=131072
def send(c,obj):
    b=json.dumps(obj,separators=(',',':'),allow_nan=False).encode()
    if len(b)>MAX:raise ValueError('oversized packet')
    c.sendall(struct.pack('!I',len(b))+b)
def exact(c,n):
    b=bytearray()
    while len(b)<n:
        x=c.recv(n-len(b))
        if not x:raise EOFError()
        b+=x
    return bytes(b)
def recv(c):
    n=struct.unpack('!I',exact(c,4))[0]
    if n<2 or n>MAX:raise ValueError('bad packet size')
    x=json.loads(exact(c,n))
    if not isinstance(x,dict):raise ValueError('bad packet')
    return x
def validate_action(action):
    if not isinstance(action,dict):raise ValueError('bad action')
    if set(action)=={'bearing_rad'}:
        x=float(action['bearing_rad'])
        if not math.isfinite(x):raise ValueError('bad bearing')
        return {'bearing_rad':math.atan2(math.sin(x),math.cos(x))}
    if set(action)=={'torque_nm'} and isinstance(action['torque_nm'],list) and len(action['torque_nm'])==12:
        v=[float(x) for x in action['torque_nm']]
        if not all(map(math.isfinite,v)):raise ValueError('bad torque')
        return {'torque_nm':[min(18,max(-18,x)) for x in v]}
    raise ValueError('unknown action')
def relay(port=0,seconds=30,seed=42,ready=None,filename='lockstep_replay.json',spectator=True,latency_ms=0):
    # This function and module load only standard Python; not MuJoCo and not numpy.
    clients=[];observers=[];frames=[];inputs=[];compared=0
    result={'status':'void','reason':'incomplete'}
    cfg={'robots':['optimized','baseline'],'duration':seconds,'seed':seed,'control_hz':50}
    with socket.socket() as ls:
        ls.bind(('127.0.0.1',port));ls.listen(3);ls.settimeout(15)
        port=ls.getsockname()[1]
        if ready:ready(port)
        else:print('Relay listening 127.0.0.1',port,flush=True)
        try:
            for _ in range(2+int(spectator)):
                c,_=ls.accept();c.settimeout(5);c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                h=recv(c)
                if h.get('role')=='spectator':observers.append(c)
                elif h.get('role')=='player':clients.append(c)
                else:c.close();raise ValueError('unknown role')
            if len(clients)!=2 or len(observers)!=int(spectator):raise ValueError('bad roles')
            for i,c in enumerate(clients):send(c,{'type':'start','slot':i,'config':cfg})
            for c in observers:send(c,{'type':'start','config':cfg})
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                tick=0; started=time.perf_counter()
                while tick<=round(seconds*200)+4:
                    f=[pool.submit(recv,c) for c in clients]
                    packets=[x.result(timeout=6) for x in f]
                    ticks=[p.get('tick') for p in packets]
                    if ticks[0]==ticks[1] and isinstance(ticks[0],int) and all(p.get('done') is True for p in packets) and max(0,tick-3)<=ticks[0]<=tick:
                        tick=ticks[0]
                    if any(p.get('tick')!=tick for p in packets):result={'status':'void','reason':'tick mismatch','tick':tick};break
                    if any(not isinstance(p.get('digest'),str) or len(p['digest'])!=64 for p in packets):raise ValueError('bad digest')
                    compared+=1
                    if packets[0]['digest']!=packets[1]['digest'] or packets[0].get('score')!=packets[1].get('score') or packets[0].get('done')!=packets[1].get('done'):
                        result={'status':'void','reason':'simulation divergence','tick':tick,'compared':compared};break
                    if tick%20==0 or packets[0]['done']:
                        frame=packets[0].get('frame')
                        if not isinstance(frame,dict) or frame.get('score')!=packets[0].get('score'):raise ValueError('bad spectator frame')
                        frames.append(frame)
                        for c in observers[:]:
                            try:send(c,{'type':'frame','frame':frame})
                            except OSError:observers.remove(c);c.close()
                    if packets[0]['done']:
                        result={'status':'agreed','score':packets[0]['score'],'tick':tick,'compared':compared,'digest':packets[0]['digest'],'wall_s':time.perf_counter()-started,'latency_ms':latency_ms};break
                    a=[validate_action(p['action']) for p in packets]
                    inputs.append({'tick':tick,'actions':a})
                    if latency_ms:time.sleep(latency_ms/1000)
                    for c in clients:send(c,{'type':'actions','tick':tick,'actions':a})
                    tick+=4
        except (OSError,TimeoutError,EOFError,ValueError,KeyError,TypeError) as e:
            result={'status':'void','reason':type(e).__name__,'compared':compared}
        finally:
            for c in clients+observers:
                try:send(c,{'type':'result','result':result})
                except OSError:pass
                c.close()
    (ROOT/filename).write_text(json.dumps({'config':cfg,'result':result,'inputs':inputs,'frames':frames}))
    print('RELAY',json.dumps(result),'physics_module_loaded=',('mujoco' in sys.modules),flush=True)
    return result
def digest(g):
    import mujoco as mj
    import numpy as np
    spec=mj.mjtState.mjSTATE_INTEGRATION
    state=np.empty(mj.mj_stateSize(g.m,spec),dtype=np.float64)
    mj.mj_getState(g.m,g.d,state,spec)
    h=hashlib.sha256()
    h.update(state.astype('<f8',copy=False).tobytes())
    h.update(json.dumps({'tick':g.tick,'score':g.score,'fallen':g.fallen,'goal':g.goal.tolist(),'rng':g.rng.bit_generator.state},sort_keys=True,separators=(',',':')).encode())
    return h.hexdigest()
def client(port,role='player',inject=False):
    with socket.create_connection(('127.0.0.1',port),timeout=10) as c:
        c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1);send(c,{'role':role});cfg=recv(c)
        if role=='spectator':
            last=None
            while True:
                p=recv(c)
                if p['type']=='result':print('SPECTATOR',p['result'],flush=True);return
                fr=p['frame']
                if fr['score']!=last:last=fr['score'];print('LIVE SCORE',last,flush=True)
        from duel import Duel
        cfg0=cfg['config'];slot=cfg['slot'];g=Duel(tuple(cfg0['robots']),cfg0['seed'],cfg0['duration'])
        while True:
            o=g.observe(slot); action={'bearing_rad':o['flag']['bearing_rad']}
            if inject and g.tick==400:g.d.qpos[0]+=.01
            packet={'tick':g.tick,'digest':digest(g),'score':g.score.copy(),'done':g.done(),'action':action}
            if g.tick%20==0 or g.done():packet['frame']=g.record()
            send(c,packet);p=recv(c)
            if p['type']=='result':print('CLIENT',slot,p['result'],flush=True);return
            if p['type']!='actions' or p['tick']!=g.tick:raise ValueError('unexpected relay packet')
            for _ in range(4):
                if g.done():break
                g.step(p['actions'])
def test():
    for bad in (False,True):
        procs=[]
        def ready(port):
            for i,role in enumerate(('player','player','spectator')):
                args=[sys.executable,__file__,'--client',str(port),'--role',role]
                if bad and i==1:args+=['--inject']
                procs.append(subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True))
        result=relay(0,20,ready=ready,filename='lockstep_mismatch.json' if bad else 'lockstep_replay.json')
        for p in procs:
            out,err=p.communicate(timeout=10);print(out,err);assert p.returncode==0
        assert result['status']==('void' if bad else 'agreed')
        if not bad:assert sum(result['score'])>0
        else:assert result['reason']=='simulation divergence'
    print('LOCKSTEP TESTS PASSED')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--test',action='store_true');p.add_argument('--host',action='store_true');p.add_argument('--port',type=int,default=8766);p.add_argument('--seconds',type=int,default=30);p.add_argument('--client',type=int);p.add_argument('--role',choices=('player','spectator'),default='player');p.add_argument('--inject',action='store_true');a=p.parse_args()
    if a.test:test()
    elif a.host:relay(a.port,a.seconds)
    elif a.client is not None:client(a.client,a.role,a.inject)
    else:p.print_help()

