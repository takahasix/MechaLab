"""Buffered lockstep for virtual flag racing. Both players own their simulation.
50Hz control, five-tick (100ms) input lead. Relay never runs physics.
"""
import argparse, heapq, json, queue, socket, subprocess, sys, threading, time
from duel_lockstep import ROOT, send, recv, validate_action, digest

DT = .02
LEAD = 5

def reader(c, out, slot=None):
    try:
        while True:
            p=recv(c)
            out.put((slot,p) if slot is not None else p)
            if p.get('type')=='result': return
    except (OSError,EOFError,ValueError):
        out.put((slot,None) if slot is not None else None)

def relay(port=0, seconds=6, delay_ms=0, ready=None, filename='buffered_replay.json', spike_ms=0):
    cfg={'robots':['optimized','baseline'],'duration':seconds,'seed':42,'control_hz':50,'lead_ticks':LEAD}
    clients=[]; observers=[]; inbox=queue.Queue(); pending={}; peers={}; due=[]; inputs=[]; frames=[]
    compared=0; pair_count=0; result={'status':'void','reason':'incomplete'}
    with socket.socket() as ls:
        ls.bind(('127.0.0.1',port));ls.listen(3);ls.settimeout(15)
        if ready: ready(ls.getsockname()[1])
        else: print('Relay port',ls.getsockname()[1],flush=True)
        try:
            for _ in range(3):
                c,_=ls.accept();c.settimeout(10);c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                role=recv(c).get('role')
                if role=='player': clients.append(c)
                elif role=='spectator': observers.append(c)
                else: c.close();raise ValueError('unknown role')
            if len(clients)!=2 or len(observers)!=1:raise ValueError('bad roles')
            for i,c in enumerate(clients):
                send(c,{'type':'start','slot':i,'config':cfg})
                threading.Thread(target=reader,args=(c,inbox,i),daemon=True).start()
            for c in observers:send(c,{'type':'start','config':cfg})
            init={}
            started=None
            while True:
                now=time.perf_counter()
                while due and due[0][0]<=now:
                    _,k,actions=heapq.heappop(due)
                    for c in clients:send(c,{'type':'actions','tick':k,'actions':actions})
                wait=max(.0001,min(5,due[0][0]-now)) if due else 5
                try:i,p=inbox.get(timeout=wait)
                except queue.Empty:
                    if due:continue
                    raise TimeoutError('no client input')
                if p is None:raise EOFError('client disconnected')
                typ=p.get('type')
                if typ=='ready':
                    if i in init or started is not None:raise ValueError('duplicate ready')
                    init[i]=validate_action(p['action'])
                    if len(init)==2:
                        a=[init[0],init[1]]
                        for k in range(LEAD):
                            inputs.append({'tick':k,'actions':a})
                        for c in clients:send(c,{'type':'go','actions':a})
                        started=time.perf_counter()
                    continue
                if started is None or typ not in ('state','input'):raise ValueError('bad message')
                k=p['tick']
                if type(k) is not int or not 0<=k<=round(seconds*200)+LEAD*4:raise ValueError('bad tick')
                if typ=='input':
                    if k<LEAD:raise ValueError('past input')
                    d=peers.setdefault(k,{})
                    if i in d:raise ValueError('duplicate input')
                    d[i]=validate_action(p['action'])
                    if len(d)==2:
                        a=[d[0],d[1]];del peers[k];pair_count+=1
                        inputs.append({'tick':k,'actions':a})
                        # Artificial transport delay on completed input pairs, not serialized sleeps.
                        extra=spike_ms if k==80 else 0
                        heapq.heappush(due,(time.perf_counter()+(delay_ms+extra)/1000,k,a))
                else:
                    d=pending.setdefault(k,{})
                    if i in d:raise ValueError('duplicate state')
                    d[i]=p
                    if len(d)!=2:continue
                    a,b=d[0],d[1];del pending[k];compared+=1
                    if any(a.get(x)!=b.get(x) for x in ('digest','score','done')):
                        result={'status':'void','reason':'simulation divergence','tick':k,'compared':compared};break
                    if 'frame' in a:
                        frames.append(a['frame'])
                        for c in observers[:]:
                            try:send(c,{'type':'frame','frame':a['frame']})
                            except OSError:c.close();observers.remove(c)
                    if a['done']:
                        result={'status':'agreed','score':a['score'],'tick':k,'compared':compared,'digest':a['digest'],
                                'wall_s':time.perf_counter()-started,'delay_ms':delay_ms,'spike_ms':spike_ms,
                                'client_stats':[a['stats'],b['stats']]};break
        except (OSError,EOFError,ValueError,KeyError,TimeoutError,TypeError) as e:
            result={'status':'void','reason':str(e),'compared':compared}
        finally:
            for c in clients+observers:
                try:send(c,{'type':'result','result':result})
                except OSError:pass
                c.close()
    (ROOT/filename).write_text(json.dumps({'config':cfg,'result':result,'inputs':sorted(inputs,key=lambda x:x['tick']),'frames':frames}))
    print('RELAY',json.dumps(result),'physics_module_loaded=',('mujoco' in sys.modules),flush=True)
    return result

def client(port,role='player',inject=False):
    with socket.create_connection(('127.0.0.1',port),timeout=15) as c:
        c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        send(c,{'role':role});start=recv(c)
        if role=='spectator':
            while True:
                p=recv(c)
                if p['type']=='result':print('SPECTATOR',p['result']['status']);return
        from duel import Duel
        cfg=start['config'];slot=start['slot'];g=Duel(tuple(cfg['robots']),cfg['seed'],cfg['duration'])
        def action():return g.builtin(slot,g.observe(slot))
        send(c,{'type':'ready','action':action()})
        go=recv(c)
        if go['type']!='go':raise ValueError('start failed')
        buf={k:go['actions'] for k in range(LEAD)}
        inbox=queue.Queue();threading.Thread(target=reader,args=(c,inbox),daemon=True).start()
        deadline=time.perf_counter();stalls=[]
        def accept(p):
            if p is None:raise EOFError('relay disconnected')
            if p['type']=='result':
                print('CLIENT',slot,p['result']['status'],flush=True);return False
            if p['type']!='actions':raise ValueError('bad relay packet')
            buf[p['tick']]=p['actions'];return True
        try:
            while True:
                k=g.tick//4
                if inject and g.tick==400:g.d.qpos[0]+=.01
                state={'type':'state','tick':g.tick,'digest':digest(g),'score':g.score.copy(),'done':g.done()}
                if g.tick%20==0 or g.done():state['frame']=g.record()
                if g.done():state['stats']={'stall_count':len(stalls),'stall_s':sum(stalls),'max_stall_s':max(stalls,default=0)}
                send(c,state)
                if g.done():
                    while accept(inbox.get(timeout=15)):pass
                    return
                # Freeze the observation now, reserve the action for 100ms later.
                send(c,{'type':'input','tick':k+LEAD,'action':action()})
                time.sleep(max(0,deadline-time.perf_counter()))
                while not inbox.empty():
                    if not accept(inbox.get_nowait()):return
                before=time.perf_counter();waited=k not in buf
                while k not in buf:
                    if not accept(inbox.get(timeout=15)):return
                if waited:stalls.append(time.perf_counter()-before)
                a=buf.pop(k)
                for _ in range(4):
                    if g.done():break
                    g.step(a)
                # No catch-up: a missed deadline pauses simulation instead of racing.
                deadline=max(deadline+DT,before+DT if not waited else time.perf_counter()+DT)
        except (ConnectionResetError,BrokenPipeError,EOFError):
            # Divergence causes relay to close; already-issued result may be in reader queue.
            return

def test():
    results=[]
    for delay,spike,bad in [(0,0,False),(50,0,False),(80,0,False),(150,0,False),(20,180,False),(0,0,True)]:
        procs=[]
        def ready(port):
            for i,role in enumerate(('player','player','spectator')):
                args=[sys.executable,__file__,'--client',str(port),'--role',role]
                if bad and i==1:args+=['--inject']
                procs.append(subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True))
        r=relay(0,6,delay,ready,f'buffered_{delay}_{spike}_{int(bad)}.json',spike)
        for p in procs:
            out,err=p.communicate(timeout=20);print(out,err);assert p.returncode==0
        assert r['status']==('void' if bad else 'agreed'),r
        if not bad: assert r['compared']==301,r
        else:assert r['reason']=='simulation divergence',r
        results.append(r)
    assert len({r['digest'] for r in results if r['status']=='agreed'})==1
    (ROOT/'buffered_results.json').write_text(json.dumps(results,indent=2))
    print('BUFFERED TESTS PASSED')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--host',action='store_true');p.add_argument('--port',type=int,default=8767)
    p.add_argument('--seconds',type=int,default=30);p.add_argument('--delay-ms',type=float,default=0)
    p.add_argument('--spike-ms',type=float,default=0);p.add_argument('--client',type=int)
    p.add_argument('--role',choices=('player','spectator'),default='player');p.add_argument('--inject',action='store_true');p.add_argument('--test',action='store_true')
    a=p.parse_args()
    if a.test:test()
    elif a.host:relay(a.port,a.seconds,a.delay_ms,spike_ms=a.spike_ms)
    elif a.client is not None:client(a.client,a.role,a.inject)
    else:p.print_help()
