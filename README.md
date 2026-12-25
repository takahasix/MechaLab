# MechaLab — Directional walking prototype
This is a simulated quadruped in 3D, not a real robot. 12 torque-limited joints.
Run Viewer.bat to choose the target bearing with arrow keys or 1–8. R resets.
Run creature.py --train --iter 18 to optimize the ten gait parameters using differential evolution; no prerecorded trajectory or root-force movement. Physics integrated in MuJoCo, with the gait using local orientation, desired direction and joint feedback. This is locomotion only, without vision/rangefinder, robot morphology search, breakable joints, or tagging opponent.
The controller's action is joint torque, constrained to +/-18 N m.
Results.json records held-out evaluation of the final candidate. walk.mp4 is a silent simulation replay.


## Flag Run
Run FlagGame.bat to watch a 60-second autonomous flag-collection game (R restarts). Touching a flag's pole or cloth (within 1 cm of any robot geometry) awards one point and spawns a new flag 2.1-3.5 m away within the arena. The flag is a non-solid trigger, not a weapon. The controller uses simulated perfect relative bearing/range, not camera or occlusion-aware sonar yet. Existing torque-limited gait unchanged. Run `flag_game.py --test 10` for seeded evaluation and `flag_game.py --render --duration 24` for a silent replay.

## Arena / 1v1 flag sports
Arena.bat opens a local menu: top-rated live exhibition, choose any two robots, last replay, Elo ranking, or a rated headless match. Model files under models/ are validated 10-gait-parameter JSON only; no downloaded executable code. Same morphology/torque limits and centrally enforced physics/rules for both players. Each flag contact scores one point; same physics-step tie awards both. Virtual beacons give relative direction/range to flag and rival. Players can return relative heading or 12 finite torque values (clip +/-18 N m), without direct world control. Elo is provisional and local (K=32, start 1500), opponents should swap starts and share seeds for ranking.

duel_net.py --test verifies two separate client processes and a live spectator connected via TCP loopback. The host alone runs physics and score; clients receive each own observation and send an action, spectator receives snapshots. The current deadline prototype is 100 ms, with 50 Hz simulation control and slower wall-clock if the policy is slow; public Internet service, authentication, server deployment, distributed hardware matchmaking and live 3D remote spectator frontend are not implemented. The server binds only 127.0.0.1. For offline sharing use data-only JSON now and a validated ONNX format with strict compute limits later; do not execute downloaded Python. For online games provide strict per-tick deadlines and record the authoritative trajectory so spectators cannot change the match. No network exposure without explicit deployment request.


## Local physics / network relay (preferred design)
duel_lockstep.py is the replacement experimental network path: the relay uses only Python standard library, has no MuJoCo dependency and performs no physics or model inference. Each independent player process owns a full local simulation, sends its tick-specific input and the hash of the current integration state, and receives both inputs in identical order. The relay compares state hashes and scores, voids a disagreement (not proof of cheating), and streams sparse spectator frames. The observer never affects physics. Run duel_lockstep.py --test for two clients and spectator plus an injected disagreement test.

This was verified on two separate Windows processes: 20 seconds of virtual play, 1,001 exact state matches (every 20 ms, including initial/final states), score 2:0. An injected 1 cm state discrepancy was detected at 400 physics ticks and marked void. Relay had zero MuJoCo module imports. Cross-platform bitwise agreement is NOT guaranteed: use versioned engine/model/arena profiles and replay checks before rated matchmaking. Network mode is loopback only; it needs authentication, latency/step deadlines, robust reconnection, and spectator renderer before public launch. Research/AI training remains local.


## Buffered local lockstep (100 ms input lead)
The preferred experimental online protocol is now duel_buffered.py. Both clients run the full physics locally and independently. On every control tick k (50 Hz), each client computes its own action for k+5, using only observations at k. The first five inputs are initialized from both initial observations. The relay pairs and forwards inputs asynchronously; a completed pair need not be acknowledged before the next action is submitted. Each client advances only when both inputs for the current tick are available, otherwise it pauses the simulation and does not invent or extrapolate an opponent's input. State digests are compared asynchronously, and any disagreement voids the match. The relay does not import the physics engine. Latency is an explicit trade-off: decisions take effect 100 ms later in simulation time. Both players have the same lead time.
Run BufferedTest.bat for the loopback test with fixed artificial delays and one transient delay spike, plus a state divergence test. For manual loopback, run duel_buffered.py --host in a terminal, then connect two separate --client 8767 processes and one --client 8767 --role spectator process. The client currently runs the local built-in policy; the protocol also supports 12 direct joint torque values. These are simulated transport delays, not WAN measurements. Public matchmaking, live remote 3D rendering, cross-machine bitwise reproducibility, authentication, and anti-cheat are not yet verified.

## Public arena beta
Website: https://takahasix.ooguy.com/mechalab/
The browser shows live 3D-projected joint positions, scores, rankings and top-rated archived matches. Server runs public_server.py on loopback behind HTTPS; only fixed API endpoints and the packaged client are served. It matches two players automatically, relays 50 Hz inputs with 100 ms lookahead, compares state digests, and stores agreed results and spectator frames in SQLite. No server physics or third-party executable upload. Elo is provisional and assumes honest clients; matching hashes do not prove fair play. Fixed shared robot/engine version; custom morphology is future work. A local player identity is a random token stored on the client; public name and rating are not verified real identities.
Run online_player.py --name YourName (or MechaLab.exe in the Windows release). For a locally authored Python controller, use --policy my_policy.py; define policy(observation) returning {"torque_nm": [12 finite values]} or {"bearing_rad": radians}. Do not load untrusted policies. For development, use --url http://127.0.0.1:8768/ and --headless. test_public.py exercises two actual clients, live frames, final results and replay storage using an isolated database. Install dependencies with requirements.txt. Public server code is separately runnable without MuJoCo; it only imports the standard-library wire protocol and aiohttp.

## Browser graphics
The spectator uses Three.js/WebGL with PBR materials, hemisphere and directional lighting, shadow maps, screen-space ambient occlusion (SSAO), and interpolation of the sampled joint coordinates. Orbit/zoom, auto-follow, AO and shadow toggles run entirely in the browser. The display geometry is a stylized rendering of recorded joint positions, not a second physics simulation. Rebuild the single self-contained page: cd web; npm ci; node build.cjs. Three.js license: web/THREE-LICENSE.txt.


## Join with your coding AI

Give the AI this repository and ask it to read [AGENTS.md](AGENTS.md), improve a policy locally, then enter a match. You do not need to host a public service. Run these commands in a Python 3.13 environment:

```sh
git clone https://github.com/takahasix/MechaLab.git
cd MechaLab
python -m pip install -r requirements.txt
python practice_policy.py --policy example_policy.py --matches 5 --replay practice.json
python online_player.py --name MyRobot --policy example_policy.py --headless
```

The practice command uses the same simulator, starting configuration, 100 ms input lead and control limits as online play. It evaluates locally against the built-in controller. Open the arena page and choose **Open local replay** to watch practice.json without uploading it. The public relay archives only agreed rated matches. Training progress and live practice broadcasting are not yet implemented; the proposed opt-in spectator telemetry is separate from rated results.

**Important:** do not modify official arena physics, starting state or protocol when entering a rated match. The online gait defaults are pinned independently of your local training file. Your own learned policy can return 12 joint torques; train on your own machine. The relay never runs your Python or model.


## Public training demonstration
Run `python train_public.py --candidates 200 --duration 24` on the host PC to evolve four steering parameters against the built-in robot. This uses the same simulated flag sport and 100 ms input lead as practice; each candidate is evaluated on three fixed training seeds, and the chosen parameters and the unmodified baseline are independently tested on 12 unseen seeds each. The score-difference-based fitness includes small progress and fall terms. This is local evolutionary optimization, not a neural-RL demonstration.

By default the trainer writes bounded JSON snapshots atomically into server_data. The read-only public API serves status, latest sampled episode and best sampled episode; no external code upload or server-run policy. The browser polls actual progress and displays recorded episodes at real-time speed, distinct from live ranked matches. It does not count training toward Elo. Private data, weights and logs are not published. For a private run specify `--out <another-local-folder>`. User-hosted telemetry upload is not yet implemented.
