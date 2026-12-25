import subprocess,sys
from duel import REGISTRY,ratings
def run(*args):subprocess.run([sys.executable,'duel.py',*args],check=True)
def choose(label):
    keys=list(REGISTRY)
    while True:
        for i,k in enumerate(keys,1):print(f'{i}. {REGISTRY[k]["name"]} ({k})')
        raw=input(label+' [number]: ').strip()
        if raw.isdigit() and 1<=int(raw)<=len(keys):return keys[int(raw)-1]
while True:
    print('\nMECHALAB ARENA\n1: Watch top ranked\n2: Select two robots\n3: Replay last recorded match\n4: Rankings\n5: Run rated match (headless)\n0: Exit')
    c=input('> ').strip()
    if c=='0':break
    if c=='1':run('--top','--view')
    elif c=='2':run('--blue',choose('Blue'),'--orange',choose('Orange'),'--view')
    elif c=='3':run('--replay')
    elif c=='4':run('--leaderboard')
    elif c=='5':run('--blue',choose('Blue'),'--orange',choose('Orange'),'--rated')
