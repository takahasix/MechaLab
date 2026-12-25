import asyncio, json, os, subprocess, sys, tempfile
from aiohttp import ClientSession, web
async def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["MECHALAB_DATA"]=tmp
        import public_server
        runner=web.AppRunner(public_server.app(),access_log=None)
        await runner.setup();site=web.TCPSite(runner,"127.0.0.1",0);await site.start()
        port=site._server.sockets[0].getsockname()[1]
        players=[]
        try:
            async with ClientSession() as s:
                url=f"http://127.0.0.1:{port}/"
                for name in ["BetaBlue","BetaOrange"]:
                    players.append(subprocess.Popen([sys.executable,"online_player.py","--url",url,"--name",name,"--headless","--ephemeral"]))
                await asyncio.sleep(5)
                a=await(await s.get(url+"api/arena")).json();print("LIVE",a,flush=True);assert len(a["live"])==1
                sample=await(await s.get(url+"api/match/"+a["live"][0]["id"])).json();assert sample["live"] and sample["frames"]
                assert len(sample["frames"][0]["robots"][0])==17
                while any(p.poll() is None for p in players):await asyncio.sleep(1)
                assert all(p.returncode==0 for p in players)
                a=await(await s.get(url+"api/arena")).json();assert len(a["past"])==1 and len(a["ranking"])==2;print("FINISHED",a,flush=True)
                replay=await(await s.get(url+"api/match/"+a["past"][0]["id"])).json();assert not replay["live"] and len(replay["frames"])>1;assert replay["score"]==a["past"][0]["score"]==replay["frames"][-1]["score"];print("REPLAY",len(replay["frames"]),flush=True)
        finally:
            for p in players:
                if p.poll() is None:p.terminate()
            await runner.cleanup();public_server.DB.close()
asyncio.run(main())
