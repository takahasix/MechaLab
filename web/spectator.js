import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { SSAOPass } from "three/addons/postprocessing/SSAOPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
const $=id=>document.getElementById(id);
const canvas=$("view"), scene=new THREE.Scene();
scene.background=new THREE.Color(0x121c28);
scene.fog=new THREE.Fog(0x121c28,24,48);
const camera=new THREE.PerspectiveCamera(42,16/9,.1,80);
camera.position.set(8,6.5,9);
let renderer, composer, ao, controls, useAO=true, fallback=false;
let drawFallback=null;
try {
 renderer=new THREE.WebGLRenderer({canvas,antialias:true,alpha:false,powerPreference:"high-performance"});
 renderer.setPixelRatio(Math.min(devicePixelRatio,1.5));
 renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFSoftShadowMap;
 renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=1.22;
 controls=new OrbitControls(camera,canvas);controls.enableDamping=true;controls.minDistance=2.4;controls.maxDistance=30;controls.maxPolarAngle=1.45;controls.target.set(0,.4,0);
 composer=new EffectComposer(renderer);composer.addPass(new RenderPass(scene,camera));
 ao=new SSAOPass(scene,camera,600,340,24);ao.kernelRadius=12;ao.minDistance=.003;ao.maxDistance=.10;composer.addPass(ao);composer.addPass(new OutputPass());
 $("graphics").textContent="WEBGL · SSAO · SHADOWS";
} catch(e) {
 fallback=true;console.warn("WebGL unavailable",e);
 const fresh=canvas.cloneNode();canvas.replaceWith(fresh);drawFallback=fresh.getContext("2d");
 $("graphics").textContent="2D fallback · WebGL unavailable";
}
const hemi=new THREE.HemisphereLight(0xcceaff,0x29313a,1.45);scene.add(hemi);
const sun=new THREE.DirectionalLight(0xfff2da,2.75);sun.position.set(-5,10,5);sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);
Object.assign(sun.shadow.camera,{left:-10,right:10,top:10,bottom:-10,near:.1,far:35});sun.shadow.normalBias=.025;sun.shadow.bias=-.00025;sun.shadow.radius=4;scene.add(sun);
const edge=new THREE.DirectionalLight(0x89baff,.85);edge.position.set(6,5,-7);scene.add(edge);
function mat(c,metalness=.15,roughness=.55,emissive=0){return new THREE.MeshStandardMaterial({color:c,metalness,roughness,emissive,emissiveIntensity:1});}
function mesh(geo,m,parent=scene){const v=new THREE.Mesh(geo,m);v.castShadow=true;v.receiveShadow=true;parent.add(v);return v;}
const floor=mesh(new THREE.BoxGeometry(14.4,.16,14.4),mat(0x3d4d5a,.12,.82));floor.position.y=-.09;
const grid=new THREE.GridHelper(14,14,0x344651,0x53616a);grid.position.y=.002;scene.add(grid);
const apron=mesh(new THREE.BoxGeometry(50,.1,50),mat(0x17222e,0,.95));apron.position.y=-.25;
const borderMaterial=mat(0x627482,.3,.55);
for(const sign of [-1,1]) {
 const edgeX=mesh(new THREE.BoxGeometry(.08,.04,14.2),borderMaterial);edgeX.position.set(sign*7.1,.02,0);
 const edgeZ=mesh(new THREE.BoxGeometry(14.2,.04,.08),borderMaterial);edgeZ.position.set(0,.02,sign*7.1);
}
const marker=new THREE.Group();scene.add(marker);
const pole=mesh(new THREE.CylinderGeometry(.027,.027,1,12),mat(0xffd67c,.45,.35),marker);pole.position.y=.5;
const flag=mesh(new THREE.BoxGeometry(.42,.22,.025),mat(0xffa72c,.05,.4,0x452200),marker);flag.position.set(.21,.88,0);
const ring=mesh(new THREE.TorusGeometry(.43,.018,8,64),mat(0xffb64d,.2,.45,0x663000),marker);ring.rotation.x=-Math.PI/2;ring.position.y=.015;
const base=mesh(new THREE.CylinderGeometry(.16,.20,.055,24),mat(0x554934),marker);base.position.y=.028;
const up=new THREE.Vector3(0,1,0), tmp=new THREE.Vector3(), basis=new THREE.Matrix4();
const convert=v=>new THREE.Vector3(v[0],v[2],-v[1]);
function segment(mesh,a,b){mesh.position.copy(a).add(b).multiplyScalar(.5);tmp.copy(b).sub(a);mesh.scale.y=Math.max(.001,tmp.length());mesh.quaternion.setFromUnitVectors(up,tmp.normalize());}
const unitCylinder=new THREE.CylinderGeometry(1,1,1,12), jointGeom=new THREE.SphereGeometry(1,12,10);
function sphere(radius,m){let v=mesh(jointGeom,m);v.scale.setScalar(radius);return v}
function beam(radius,m){let v=mesh(unitCylinder,m);v.scale.set(radius,1,radius);return v}
function createRobot(color,glow) {
 const alloy=mat(0x8c98a6,.75,.37), dark=mat(0x26333f,.65,.38), armor=mat(color,.4,.30), light=mat(glow,.25,.28,glow);
 const body=new THREE.Group();scene.add(body);
 let core=mesh(new RoundedBoxGeometry(.58,.17,.30,4,.045),armor,body);core.position.y=.045;
 let top=mesh(new RoundedBoxGeometry(.43,.045,.23,3,.018),alloy,body);top.position.y=.145;
 let head=mesh(new RoundedBoxGeometry(.20,.145,.205,3,.035),dark,body);head.position.set(.32,.075,0);
 let eye=mesh(new RoundedBoxGeometry(.024,.035,.15,2,.01),light,body);eye.position.set(.425,.09,0);
 for (const side of [-1,1]) {let shoulder=mesh(new RoundedBoxGeometry(.42,.07,.045,2,.012),dark,body);shoulder.position.set(0,.025,.17*side);}
 const legs=Array.from({length:4},()=>({hip:sphere(.065,armor),knee:sphere(.049,dark),foot:sphere(.055,dark),upper:beam(.045,alloy),lower:beam(.034,armor),hipLink:beam(.043,dark)}));
 return {body,legs,materials:[alloy,dark,armor,light],colors:[alloy,dark,armor,light].map(m=>[m.color.clone(),m.emissive.clone()])};
}
const robots=[createRobot(0x1ea7e7,0x66e6ff),createRobot(0xf07b37,0xffbd72)];
function pose(r,bot) {
 const p=r.map(convert);
 bot.body.position.copy(p[0]);
 const forward=p[1].clone().add(p[5]).sub(p[9]).sub(p[13]).normalize();
 const side=p[5].clone().add(p[13]).sub(p[1]).sub(p[9]).normalize();
 const vertical=side.clone().cross(forward).normalize();side.copy(forward).cross(vertical).normalize();
 if(forward.lengthSq()>0.1&&vertical.lengthSq()>0.1)bot.body.quaternion.setFromRotationMatrix(basis.makeBasis(forward,vertical,side));
 for(let k=0;k<4;k++){const j=1+4*k,l=bot.legs[k];l.hip.position.copy(p[j]);l.knee.position.copy(p[j+2]);l.foot.position.copy(p[j+3]);segment(l.hipLink,p[0],p[j]);segment(l.upper,p[j+1],p[j+2]);segment(l.lower,p[j+2],p[j+3]);}
}
let current=null,live=false,frames=[],playing=true,baseTime=0,idx=0,token=0,liveClock=0,liveTime=0,follow=true,displayFrame=null,finalScore=null,resultShown=false,finishedAt=null,matchNames=['BLUE','ORANGE'];
function lerp(a,b,t){return a+(b-a)*t}
function interpolated(t) {
 if(!frames.length)return null;
 while(idx<frames.length-1&&frames[idx+1].t<=t)idx++;
 while(idx>0&&frames[idx].t>t)idx--;
 const a=frames[idx],b=frames[Math.min(idx+1,frames.length-1)],k=b.t>a.t?Math.max(0,Math.min(1,(t-a.t)/(b.t-a.t))):0;
 return {t:lerp(a.t,b.t,k),flag:a.flag,score:a.score,robots:a.robots.map((r,i)=>r.map((v,j)=>v.map((x,l)=>lerp(x,b.robots[i][j][l],k))))};
}
function resize(){const el=$("view");const w=Math.max(1,el.clientWidth),h=Math.max(1,el.clientHeight);if(!fallback){renderer.setSize(w,h,false);composer.setSize(w,h);camera.aspect=w/h;camera.updateProjectionMatrix();}}
new ResizeObserver(resize).observe($("view"));resize();
function show(f){
 if(!f)return;displayFrame=f;$("score-blue").textContent=f.score[0];$("score-orange").textContent=f.score[1];$("clock").textContent=f.t.toFixed(1)+"s";
 if(fallback){const g=drawFallback;g.clearRect(0,0,960,540);const proj=v=>[480+(v[0]-v[1])*30,285+(v[0]+v[1])*15-v[2]*60];for(let i=0;i<2;i++){g.fillStyle=i?"#f89954":"#58c8ff";for(const v of f.robots[i]){let [x,y]=proj(v);g.beginPath();g.arc(x,y,4,0,7);g.fill();}}return;}
 f.robots.forEach((r,i)=>pose(r,robots[i]));marker.position.set(f.flag[0],0,-f.flag[1]);
 if(follow){
   const a=convert(f.robots[0][0]),b=convert(f.robots[1][0]);
   const goal=new THREE.Vector3(f.flag[0],.35,-f.flag[1]);
   const center=a.clone().add(b).add(goal).divideScalar(3);center.y=.35;
   const delta=center.clone().sub(controls.target).multiplyScalar(.045);
   controls.target.add(delta);camera.position.add(delta);
   const extent=Math.max(a.distanceTo(center),b.distanceTo(center),goal.distanceTo(center));
   const desired=Math.min(19,Math.max(4.1,extent*3.05+1.4));
   const offset=camera.position.clone().sub(controls.target);
   offset.setLength(lerp(offset.length(),desired,.035));camera.position.copy(controls.target).add(offset);
 }
}
const resetCamera=()=>{if(fallback||resultShown)return;controls.target.set(0,.35,0);camera.position.set(6,5.0,7);if(displayFrame){const p=convert(displayFrame.robots[0][0]).add(convert(displayFrame.robots[1][0])).multiplyScalar(.5);p.y=0;camera.position.add(p);controls.target.add(p);}controls.update();};
$("camera").onclick=resetCamera;if(controls)controls.addEventListener("start",()=>{follow=false;$("follow").textContent="追従 OFF"});$("follow").onclick=()=>{follow=!follow;$("follow").textContent=follow?"追従 ON":"追従 OFF"};
$("ao").onclick=()=>{if(fallback)return;useAO=!useAO;ao.enabled=useAO;$("ao").textContent=useAO?"AO ON":"AO OFF";};
$("shadows").onclick=()=>{if(fallback)return;renderer.shadowMap.enabled=!renderer.shadowMap.enabled;sun.castShadow=renderer.shadowMap.enabled;$("shadows").textContent=sun.castShadow?"影 ON":"影 OFF"};
function shade(i,factor){
 const bot=robots[i];bot.materials.forEach((m,j)=>{m.color.copy(bot.colors[j][0]).multiplyScalar(factor);m.emissive.copy(bot.colors[j][1]).multiplyScalar(factor);});
}
function clearResult(){
 resultShown=false;finishedAt=null;$("result").hidden=true;marker.visible=true;
 shade(0,1);shade(1,1);if(controls)controls.enabled=true;
}
function finishResult(){
 if(resultShown||live||!finalScore||!frames.length)return;
 resultShown=true;playing=false;
 const score=finalScore,winner=score[0]===score[1]?-1:score[0]>score[1]?0:1;
 $("score-blue").textContent=score[0];$("score-orange").textContent=score[1];
 $("result-head").textContent=winner<0?"DRAW":matchNames[winner]+" WINS";
 for(let i=0;i<2;i++){
  const el=$("result-"+i),won=winner===i;el.classList.toggle("loser",winner>=0&&!won);
  el.querySelector(".result-name").textContent=matchNames[i];
  el.querySelector(".result-outcome").textContent=winner<0?"DRAW":won?"WIN":"LOSE";
  el.querySelector(".result-score").textContent=score[i];
 }
 $("result").hidden=false;$("status").textContent=current==="local-practice"?"FINAL · PRACTICE":current?.startsWith("training-")?"TRAINING · EPISODE COMPLETE":"FINAL";$("pause").textContent="Replay";
 if(fallback)return;
 marker.visible=false;controls.enabled=false;
 // Present the actual robot model in an upright opening pose, separate from match physics.
 const neutral=frames[0];for(let i=0;i<2;i++){
  const r=neutral.robots[i],origin=r[0],dx=r[1][0]+r[5][0]-r[9][0]-r[13][0],dy=r[1][1]+r[5][1]-r[9][1]-r[13][1];
  const angle=(i===0?-.32:-Math.PI+.32)-Math.atan2(dy,dx),c=Math.cos(angle),s=Math.sin(angle);
  const center=i===0?-.78:.78;
  pose(r.map(v=>{const x=v[0]-origin[0],y=v[1]-origin[1];return [center+c*x-s*y,s*x+c*y,v[2]]}),robots[i]);
  shade(i,winner>=0&&i!==winner?.22:1);
 }
 controls.target.set(0,.29,0);
 camera.position.set(0,1.13,Math.max(2.4,2.8/camera.aspect*1.65));
 camera.lookAt(controls.target);controls.update();
}
async function refresh(){
 try {const a=await(await fetch("api/arena",{cache:"no-store"})).json();
 for(const key of ["live","past"]){const box=$(key);box.replaceChildren();if(!a[key].length)box.textContent="まだ試合がありません";a[key].forEach(m=>{const b=document.createElement("button");b.className="match";b.textContent=m.players.join(" vs ")+"  "+m.score.join(":")+(m.rating?"  Elo "+m.rating:"");b.onclick=()=>select({...m,live:key==="live"});box.append(b);});}
 const r=$("rank");r.replaceChildren();a.ranking.forEach(p=>{const tr=document.createElement("tr");[p.name,p.rating,p.games].forEach(v=>{const td=document.createElement("td");td.textContent=v;tr.append(td);});r.append(tr);});
 if(!current&&(a.live.length||a.past.length))select(a.live.length?{...a.live[0],live:true}:a.past[0]);
 }catch(e){$("status").textContent="サーバー接続待ち";}
}
async function select(m){
 clearResult();current=m.id;frames=[];idx=0;baseTime=performance.now();playing=true;live=Boolean(m.live);finalScore=null;displayFrame=null;token++;matchNames=m.players;
 $("title").textContent=m.players.join(" vs ");$("blue-name").textContent=m.players[0];$("orange-name").textContent=m.players[1];$("score-blue").textContent=0;$("score-orange").textContent=0;$("pause").textContent="Pause";
 await load(token);resetCamera();
}
async function load(t){
 if(!current)return;
 try{
  const response=await fetch("api/match/"+current,{cache:"no-store"});
  if(!response.ok)throw new Error("HTTP "+response.status);
  const a=await response.json();if(t!==token)return;
  const wasLive=live,oldTime=displayFrame?.t;live=a.live;frames=a.frames;idx=0;
  if(live){liveClock=performance.now();liveTime=Math.max(oldTime||0,(frames.at(-1)?.t||0)-.2);$("status").textContent="LIVE";}
  else{
   finalScore=a.score||frames.at(-1)?.score||null;
   // Do not rewind when a live match is archived. Finish the short buffered tail.
   baseTime=performance.now()-(wasLive?(oldTime||0)*1000:0);
   if(wasLive){playing=true;$("pause").textContent="Pause";}
   $("status").textContent="REPLAY";
  }
 }catch(e){if(t===token)$("status").textContent=live?"Waiting for final result":"Replay unavailable";}
 if(live&&t===token)setTimeout(()=>load(t),100);
}
$("local-replay").onchange=async event=>{
 const file=event.target.files?.[0];event.target.value="";if(!file)return;
 try{
  if(file.size>30_000_000)throw new Error("File exceeds 30 MB");
  const a=JSON.parse(await file.text());
  const vec=(v,n)=>Array.isArray(v)&&v.length===n&&v.every(x=>Number.isFinite(x)&&Math.abs(x)<=100);
  const points=v=>Array.isArray(v)&&v.length===2&&v.every(x=>Number.isInteger(x)&&x>=0&&x<=10000);
  if(!Array.isArray(a.frames)||!a.frames.length||a.frames.length>6000||!points(a.score)||!a.frames.every((f,i)=>Number.isFinite(f.t)&&f.t>=0&&f.t<=600&&(!i||f.t>=a.frames[i-1].t)&&points(f.score)&&vec(f.flag,2)&&Array.isArray(f.robots)&&f.robots.length===2&&f.robots.every(r=>Array.isArray(r)&&r.length===17&&r.every(v=>vec(v,3)))))throw new Error("Invalid replay format");
  token++;clearResult();current="local-practice";live=false;frames=a.frames;finalScore=a.score;idx=0;displayFrame=null;playing=true;baseTime=performance.now();
  matchNames=Array.isArray(a.players)&&a.players.length===2?a.players.map(x=>String(x).slice(0,40)):["Local policy","Opponent"];
  $("title").textContent="PRACTICE (local) — "+matchNames.join(" vs ");$("blue-name").textContent=matchNames[0];$("orange-name").textContent=matchNames[1];$("status").textContent="PRACTICE · LOCAL ONLY";$("pause").textContent="Pause";resetCamera();
 }catch(e){$("status").textContent="Local replay: "+e.message;}
};
function restart(){
 if(live)return;clearResult();idx=0;baseTime=performance.now();playing=true;displayFrame=null;resetCamera();$("pause").textContent="Pause";$("status").textContent=current==="local-practice"?"PRACTICE · LOCAL ONLY":current?.startsWith("training-")?"TRAINING · RECORDED EPISODE":"REPLAY";
}
$("pause").onclick=()=>{if(resultShown){restart();return;}playing=!playing;baseTime=performance.now()-(displayFrame?.t||0)*1000;$("pause").textContent=playing?"Pause":"Resume";};
$("restart").onclick=restart;
function animate(now){
 if(frames.length&&playing){
  const last=frames.at(-1);
  const t=live?Math.min(last.t,liveTime+(now-liveClock)/1000):(now-baseTime)/1000;
  const f=interpolated(Math.min(t,last.t));
  if(!live&&t>=last.t){
   // Apply the authoritative score before the final screen, including a point on the last tick.
   show({...last,score:finalScore||last.score});
   if(finishedAt===null)finishedAt=now;
   if(now-finishedAt>=650)finishResult();
  }else {finishedAt=null;show(f);}
 }
 if(!fallback){controls.update();try{composer.render();}catch(e){console.warn("AO fallback",e);ao.enabled=false;renderer.render(scene,camera);$("graphics").textContent="WEBGL • SHADOWS";}}
 requestAnimationFrame(animate);
}
let trainingStatus=null,trainingEpisode=null,trainingPending=false;
async function trainingRefresh(){
 try{
  const r=await fetch("api/training/status",{cache:"no-store"});if(!r.ok)return;
  const a=await r.json();trainingStatus=a;$("training-panel").hidden=false;
  $("training-state").textContent=a.state==="training"?"LIVE · "+a.phase.toUpperCase():a.state.toUpperCase();
  $("training-info").textContent=a.name+" — "+a.method;
  $("training-bar").style.width=(100*a.candidate/a.total)+"%";
  const fmt=x=>Number.isFinite(x)?x.toFixed(3):"—";
  const metrics=$("training-metrics");metrics.replaceChildren();
  for(const [label,value] of [["Candidates",a.candidate+" / "+a.total],["Simulated episodes",a.episodes],["Baseline fitness",fmt(a.baseline)],["Best fitness",fmt(a.best)]]){
   const el=document.createElement("span"),b=document.createElement("strong");b.textContent=value;el.append(label+" ",b);metrics.append(el);
  }
  if(a.holdout){const h=document.createElement("p");h.textContent="Holdout (12 new seeds) · baseline "+a.holdout.baseline.wins+"W / "+a.holdout.baseline.draws+"D / "+a.holdout.baseline.losses+"L · trained "+a.holdout.trained.wins+"W / "+a.holdout.trained.draws+"D / "+a.holdout.trained.losses+"L";metrics.append(h);}
  const c=$("training-chart");c.replaceChildren();
  if(a.history.length){
   const all=a.history.flatMap(v=>[v.reward,v.best]),lo=Math.min(...all),hi=Math.max(...all),range=Math.max(.01,hi-lo);
   for(const [key,color] of [["reward","#617c96"],["best","#61e5b5"]]){
    const path=document.createElementNS("http://www.w3.org/2000/svg","polyline");
    path.setAttribute("points",a.history.map(v=>((v.candidate-1)/Math.max(1,a.total-1)*590+5)+","+(59-(v[key]-lo)/range*54)).join(" "));
    path.setAttribute("fill","none");path.setAttribute("stroke",color);path.setAttribute("stroke-width",key==="best"?"2.5":"1.3");c.append(path);
   }
  }
  if(!current&&a.state==="training"&&a.latest_candidate)await watchTraining("latest");
  else if(current==="training-latest"&&resultShown&&a.state==="training"&&a.latest_candidate!==trainingEpisode?.candidate)await watchTraining("latest");
 }catch(e){console.warn("training feed",e);}
}
async function watchTraining(kind){
 if(trainingPending)return;trainingPending=true;
 try{
  const r=await fetch("api/training/"+kind,{cache:"no-store"});if(!r.ok)return;
  const a=await r.json();if(!a.frames?.length)return;
  token++;clearResult();current="training-"+kind;trainingEpisode=a;live=false;frames=a.frames;finalScore=a.score;idx=0;displayFrame=null;playing=true;baseTime=performance.now();matchNames=a.players;
  $("title").textContent="TRAINING · candidate "+a.candidate+" · seed "+a.seed;
  $("blue-name").textContent=matchNames[0];$("orange-name").textContent=matchNames[1];$("status").textContent="TRAINING · RECORDED EPISODE";$("pause").textContent="Pause";resetCamera();
 }catch(e){$("status").textContent="Training episode unavailable";}finally{trainingPending=false;}
}
$("training-watch").onclick=()=>watchTraining("latest");$("training-best").onclick=()=>watchTraining("best");

trainingRefresh().finally(refresh);setInterval(refresh,3000);setInterval(trainingRefresh,2000);requestAnimationFrame(animate);
