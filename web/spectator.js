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
 return {body,legs};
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
let current=null,live=false,frames=[],playing=true,baseTime=0,idx=0,token=0,liveClock=0,liveTime=0,follow=true,displayFrame=null;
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
const resetCamera=()=>{if(fallback)return;controls.target.set(0,.35,0);camera.position.set(6,5.0,7);if(displayFrame){const p=convert(displayFrame.robots[0][0]).add(convert(displayFrame.robots[1][0])).multiplyScalar(.5);p.y=0;camera.position.add(p);controls.target.add(p);}controls.update();};
$("camera").onclick=resetCamera;if(controls)controls.addEventListener("start",()=>{follow=false;$("follow").textContent="追従 OFF"});$("follow").onclick=()=>{follow=!follow;$("follow").textContent=follow?"追従 ON":"追従 OFF"};
$("ao").onclick=()=>{if(fallback)return;useAO=!useAO;ao.enabled=useAO;$("ao").textContent=useAO?"AO ON":"AO OFF";};
$("shadows").onclick=()=>{if(fallback)return;renderer.shadowMap.enabled=!renderer.shadowMap.enabled;sun.castShadow=renderer.shadowMap.enabled;$("shadows").textContent=sun.castShadow?"影 ON":"影 OFF"};
async function refresh(){
 try {const a=await(await fetch("api/arena",{cache:"no-store"})).json();
 for(const key of ["live","past"]){const box=$(key);box.replaceChildren();if(!a[key].length)box.textContent="まだ試合がありません";a[key].forEach(m=>{const b=document.createElement("button");b.className="match";b.textContent=m.players.join(" vs ")+"  "+m.score.join(":")+(m.rating?"  Elo "+m.rating:"");b.onclick=()=>select(m);box.append(b);});}
 const r=$("rank");r.replaceChildren();a.ranking.forEach(p=>{const tr=document.createElement("tr");[p.name,p.rating,p.games].forEach(v=>{const td=document.createElement("td");td.textContent=v;tr.append(td);});r.append(tr);});
 if(!current&&(a.live.length||a.past.length))select(a.live[0]||a.past[0]);
 }catch(e){$("status").textContent="サーバー接続待ち";}
}
async function select(m){current=m.id;frames=[];idx=0;baseTime=performance.now();playing=true;live=false;token++;$("title").textContent=m.players.join(" vs ");$("blue-name").textContent=m.players[0];$("orange-name").textContent=m.players[1];await load(token);resetCamera();}
async function load(t){
 if(!current)return;try{const a=await(await fetch("api/match/"+current,{cache:"no-store"})).json();if(t!==token)return;
 const wasLive=live;live=a.live;frames=a.frames;idx=0;
 if(live){liveClock=performance.now();liveTime=Math.max(0,(frames.at(-1)?.t||0)-.2);$("status").textContent="LIVE";}
 else{$("status").textContent="REPLAY";baseTime=performance.now();if(wasLive)playing=true;}
 }catch(e){$("status").textContent="観戦データ取得中";}
 if(live&&t===token)setTimeout(()=>load(t),100);
}
$("pause").onclick=()=>{playing=!playing;baseTime=performance.now()-(displayFrame?.t||0)*1000;$("pause").textContent=playing?"一時停止":"再開";};
$("restart").onclick=()=>{idx=0;baseTime=performance.now();playing=true;$("pause").textContent="一時停止"};
function animate(now){
 if(frames.length&&playing){const t=live?Math.min(frames.at(-1).t,liveTime+(now-liveClock)/1000):(now-baseTime)/1000;show(interpolated(t));}
 if(!fallback){controls.update();try{composer.render();}catch(e){console.warn("AO fallback",e);ao.enabled=false;renderer.render(scene,camera);$("graphics").textContent="WEBGL · SHADOWS";}}
 requestAnimationFrame(animate);
}
refresh();setInterval(refresh,3000);requestAnimationFrame(animate);
