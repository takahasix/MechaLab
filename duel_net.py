"""Localhost-only network protocol prototype for virtual sports.
Two clients provide actions; match host owns physics and scoring.
No remote code or model loading, no real robot, no public listener.
"""
import argparse,json,socket,time,subprocess,sys,concurrent.futures
from pathlib import Path
from duel import Duel, ROOT
MAX_LINE=32768

def send(sock,obj):
    payload=json.dumps(obj,allow_nan=False,separators=(',',':')).encode()+b'\n'
    if len(payload)>MAX_LINE:raise ValueError("message too large")
    sock.sendall(payload)

def read(sock,timeout=.10):
    # Bounded line read, with deadline even if a peer sends one byte at a time.
    end=time.monotonic()+timeout;buf=bytearray()
    while len(buf)<MAX_LINE:
        remaining=end-time.monotonic()
        if remaining<=0:raise TimeoutError()
        sock.settimeout(remaining);b=sock.recv(1)
        if not b:raise EOFError()
        if b==b'\n':return json.loads(buf)
        buf.extend(b)
    raise ValueError("message too large")
def exchange(sock,packet):
    send(sock,packet); response=read(sock)
    if not isinstance(response,dict) or response.get('tick')!=packet['obs']['tick']:raise ValueError("stale tick")
    action=response.get('action')
    if not isinstance(action,dict):raise ValueError("invalid action")
    return action

def host(port=8765,seconds=30,spectator=False,realtime=True,ready=None):
    g=Duel(('optimized','baseline'),42,seconds);clients=[]
    with socket.socket() as ls:
        ls.bind(('127.0.0.1',port));ls.listen(3);ls.settimeout(15)
        port=ls.getsockname()[1]
        if ready:ready(port)
        else:print("Local match host",port,flush=True)
        try:
            players=[]; observers=[]
            for _ in range(2+int(spectator)):
                c,_=ls.accept();c.settimeout(5); hello=read(c,5)
                (observers if hello.get('role')=='spectator' else players).append(c)
            clients=players+observers
            if len(players)!=2 or len(observers)!=int(spectator): raise ValueError('incorrect roles')
            for i,c in enumerate(clients):
                c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                send(c,{'type':'hello','slot':i,'role':'player' if i<2 else 'spectator','control_hz':50,'torque_limit_nm':18})
            active=[True,True];timeouts=[0,0];observer=clients[2] if spectator else None;frames=[]
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                while not g.done():
                    t=time.monotonic()
                    obs=[g.observe(i) for i in range(2)]
                    futures=[pool.submit(exchange,clients[i],{'type':'observation','obs':obs[i]}) if active[i] else None for i in range(2)]
                    actions=[{},{}]
                    for i,f in enumerate(futures):
                        if f is not None:
                            try:actions[i]=f.result(timeout=.12)
                            except (OSError,ValueError,EOFError,TimeoutError):
                                active[i]=False;timeouts[i]+=1
                    for _ in range(4):
                        if g.done():break
                        g.step(actions)
                    if g.tick%20==0 or g.done():
                        state=g.record();frames.append(state)
                        if observer:
                            try:send(observer,{'type':'state','frame':state})
                            except OSError:observer=None
                    if realtime:time.sleep(max(0,.020-(time.monotonic()-t)))
            result=g.result();result['disconnections']=timeouts
            for c in clients:
                try:send(c,{'type':'result','result':result})
                except OSError:pass
            (ROOT/'duel_net_replay.json').write_text(json.dumps({'result':result,'frames':frames}))
            print(json.dumps(result),flush=True)
            return result
        finally:
            for c in clients:c.close()
def player(port,role='player'):
    with socket.create_connection(('127.0.0.1',port),timeout=5) as c:
        c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        send(c,{'role':role});hello=read(c,5);assert hello['role']==role
        last=None
        while True:
            try:p=read(c,5)
            except TimeoutError:
                # An idle peer should disconnect, not block forever. Local prototype only.
                raise
            if p['type']=='result':return p['result']
            if role=='spectator':
                if p['type']=='state' and p['frame']['score']!=last:
                    last=p['frame']['score'];print('Spectator',p['frame']['t'],last,flush=True)
            elif p['type']=='observation':
                o=p['obs']
                # Example local AI. Replace this calculation with an inference call
                # returning either relative bearing or exactly 12 normalized-limit torques.
                action={'bearing_rad':o['flag']['bearing_rad']}
                send(c,{'tick':o['tick'],'action':action})
def test():
    import threading
    procs=[]
    def ready(port):
        for role in ('player','player','spectator'):
            procs.append(subprocess.Popen([sys.executable,__file__,'--client',str(port),'--role',role],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True))
    result=host(0,12,spectator=True,realtime=False,ready=ready)
    for p in procs:
        out,err=p.communicate(timeout=5);print('Client',p.returncode,out,err);assert p.returncode==0
    assert sum(result['score'])>0 and result['disconnections']==[0,0]
    print('NETWORK AND SPECTATOR OK')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--host',action='store_true');ap.add_argument('--client',type=int);ap.add_argument('--port',type=int,default=8765)
    ap.add_argument('--seconds',type=float,default=30);ap.add_argument('--role',choices=['player','spectator'],default='player');ap.add_argument('--spectator',action='store_true');ap.add_argument('--test',action='store_true');a=ap.parse_args()
    if a.test:test()
    elif a.host:host(a.port,a.seconds,a.spectator)
    elif a.client is not None:player(a.client,a.role)
    else:ap.print_help()

