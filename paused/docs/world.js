(async()=>{
// Portable projection of the same Three.js scene graph for devices without WebGL.
function software(T,surface){
 const g=surface.getContext('2d');let ratio=1,w,h;
 const view=new T.Matrix4(),vp=new T.Matrix4(),model=new T.Matrix4(),v=new T.Vector3();
 function render(root,cam){
 root.updateMatrixWorld();cam.updateMatrixWorld();view.copy(cam.matrixWorldInverse);
 vp.multiplyMatrices(cam.projectionMatrix,view);g.setTransform(ratio,0,0,ratio,0,0);g.clearRect(0,0,w,h);
 const list=[];
 function point(x,y,z){v.set(x,y,z).applyMatrix4(model);return [(1+v.x)*w/2,(1-v.y)*h/2,v.z]}
 function path(pts){g.beginPath();for(const p of pts)g.lineTo(p[0],p[1]);g.closePath()}
 function item(pts,fn,bias=0){
 if(pts.some(p=>p[2]>1||p[2]<-1)||pts.every(p=>p[0]<0)||pts.every(p=>p[0]>w)||pts.every(p=>p[1]<0)||pts.every(p=>p[1]>h))return;
 list.push([pts.reduce((a,p)=>a+p[2],0)/pts.length+bias,fn])
 }
 root.traverseVisible(o=>{
 if(!o.isMesh&&!o.isSprite)return;
 model.multiplyMatrices(vp,o.matrixWorld);
 const m=o.material,c='#'+m.color.getHexString(),geo=o.geometry?.type;
 if(o.isSprite||geo==='SphereGeometry'){
 const p=point(0,0,0),s=new T.Vector3().setFromMatrixScale(o.matrixWorld);
 const r=h*cam.projectionMatrix.elements[5]*s.x/(2*(-new T.Vector3().setFromMatrixPosition(o.matrixWorld).applyMatrix4(view).z));
 if(r<=0)return;
 item([p],()=>{let [x,y]=p;g.save();g.translate(x,y);g.scale(1,s.y/s.x);
 const a=o.isSprite?g.createRadialGradient(0,0,0,0,0,r*.5):g.createRadialGradient(-r*.3,-r*.45,0,0,0,r);
 a.addColorStop(0,o.isSprite?c:c);a.addColorStop(1,o.isSprite?c+'00':m.isMeshStandardMaterial?'#364775':c);g.fillStyle=a;g.beginPath();g.arc(0,0,o.isSprite?r*.5:r,0,Math.PI*2);g.fill();g.restore()},o.isSprite?-.0004:0);return}
 if(geo==='TorusGeometry'||geo==='CylinderGeometry'){
 const cfg=o.geometry.parameters,tor=geo==='TorusGeometry',r=cfg.radius||cfg.radiusTop;
 if(!tor&&cfg.height>10){
 const a=point(0,-6.5,0),b=point(0,6.5,0);
 item([a,b],()=>{g.save();g.globalAlpha=m.opacity;g.strokeStyle=c;g.shadowBlur=14;g.shadowColor=c;g.lineWidth=Math.max(2,r*h*.16);g.beginPath();g.moveTo(...a.slice(0,2));g.lineTo(...b.slice(0,2));g.stroke();g.restore()},-.001);return}
 const pts=Array.from({length:72},(_,i)=>{const a=i*Math.PI/36;return tor?point(r*Math.cos(a),r*Math.sin(a),0):point(r*Math.cos(a),cfg.height/2,r*Math.sin(a))});
 item(pts,()=>{path(pts);if(tor){g.save();g.strokeStyle=c;g.lineWidth=Math.max(1,cfg.tube*h*.13);g.globalAlpha=m.opacity;g.shadowColor=c;g.shadowBlur=5;g.stroke();g.restore()}else{g.fillStyle=c;g.fill()}},tor?0:.006);return}
 if(geo!=='BoxGeometry')return;
 const pts=Array.from({length:8},(_,k)=>point((k&1)-.5,((k>>1)&1)-.5,((k>>2)&1)-.5));
 const tex=m.map?.image;
 for(const [j,idx] of [[6,7,5,4],[3,2,0,1],[2,6,4,0],[7,3,1,5],[2,3,7,6],[4,5,1,0]].entries()){
 const q=idx.map(i=>pts[i]),[a,b,d,e]=q;
 if((b[0]-a[0])*(e[1]-a[1])-(b[1]-a[1])*(e[0]-a[0])<=0)continue;
 item(q,()=>{g.save();path(q);g.fillStyle=tex?'#151d41':c;g.fill();
 if(tex){g.clip();g.transform((b[0]-a[0])/tex.width,(b[1]-a[1])/tex.width,(e[0]-a[0])/tex.height,(e[1]-a[1])/tex.height,a[0],a[1]);g.drawImage(tex,0,0)}
 if((m.isMeshStandardMaterial||tex)&&j!==4){g.fillStyle=j===0?'#14284b33':'#080d3690';g.fill()}
 g.restore()},o.userData.depthBias||0)
 }
 });
 list.sort((a,b)=>b[0]-a[0]);for(const [,paint] of list)paint()
 }
 return {render,setPixelRatio(r){ratio=Math.min(r,1.35)},setSize(x,y){w=x;h=y;surface.width=w*ratio;surface.height=h*ratio},cpu:true}
}

const T=await import('https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js');
const surface=document.createElement('canvas');
let renderer;
if(surface.getContext('webgl2',{antialias:true,alpha:true}))renderer=new T.WebGLRenderer({canvas:surface,antialias:true,alpha:true});
else renderer=software(T,surface);

const world=new T.Scene(),office=new T.Scene(),camera=new T.PerspectiveCamera(42,1,.1,140),deskCam=new T.PerspectiveCamera(40,1,.1,100);
const tau=2*Math.PI, cube=new T.BoxGeometry(),sphere=new T.SphereGeometry(1,24,16),mats=new Map(),targets=[],towers=[],traffic=[],rings=[];
let seed=127;
const rand=()=>((seed=seed*16807%2147483647)/2147483647);
function mat(c,lit=false){
 if(typeof c==='object')return c;
 const id=c+':'+lit;if(!mats.has(id))mats.set(id,lit?new T.MeshStandardMaterial({color:c,roughness:.45,metalness:.28}):new T.MeshBasicMaterial({color:c}));
 return mats.get(id)
}
function obj(parent,g,m,x,y,z,w=1,h=1,d=1){
 const a=new T.Mesh(g,m);a.position.set(x,y,z);a.scale.set(w,h,d);parent.add(a);return a
}
function box(p,x,y,z,w,h,d,c,lit=true){return obj(p,cube,mat(c,lit),x,y,z,w,h,d)}
function ball(p,x,y,z,r,c,lit=false){return obj(p,sphere,mat(c,lit),x,y,z,r,r,r)}
function ring(p,x,y,z,r,c,width=.018){
 const a=obj(p,new T.TorusGeometry(r,width,6,96),mat(c),x,y,z);a.rotation.x=Math.PI/2;return a
}
function group(p,x,y,z){const a=new T.Group();a.position.set(x,y,z);p.add(a);return a}
function texture(w,h,paint){
 const c=document.createElement('canvas');c.width=w;c.height=h;paint(c.getContext('2d'),w,h);
 const tex=new T.CanvasTexture(c);tex.colorSpace=T.SRGBColorSpace;return tex
}
const bloom=texture(128,128,(g,w,h)=>{const a=g.createRadialGradient(64,64,0,64,64,64);a.addColorStop(0,'#fff');a.addColorStop(.24,'#ffffff60');a.addColorStop(1,'#ffffff00');g.fillStyle=a;g.fillRect(0,0,w,h)});
function glow(p,x,y,z,size,c){const a=new T.Sprite(new T.SpriteMaterial({map:bloom,color:c,transparent:true,depthWrite:false,blending:T.AdditiveBlending}));a.position.set(x,y,z);a.scale.setScalar(size);p.add(a);return a}
function light(s){s.add(new T.HemisphereLight(0xc8e8ff,0x6451ce,1.9));const sun=new T.DirectionalLight(0x84eaff,2.4);sun.position.set(6,10,5);s.add(sun);const fill=new T.DirectionalLight(0xc177ff,2);fill.position.set(-5,3,-4);s.add(fill)}
light(world);light(office);
world.fog=new T.FogExp2(0x24205c,.021);
const glass=Array.from({length:9},(_,i)=>new T.MeshBasicMaterial({map:texture(128,512,(g,w,h)=>{
 g.fillStyle=i<3?'#131637':'#111f40';g.fillRect(0,0,w,h);
 for(let y=5;y<h;y+=12)for(let x=5;x<w;x+=12){g.fillStyle=rand()<.36?['#a8c9ff','#80efff','#f6dbab','#a7a4ff'][Math.floor(rand()*4)]:'#26355b';g.fillRect(x,y,7,6)}
})}));
function skyline(p,n,r,offset=0){for(let i=0;i<n;i++){const a=i*tau/n,h=1+rand()*9,rad=r+rand()*5;
 const x=Math.cos(a)*rad,z=Math.sin(a)*rad;if(z>0&&p===office)continue;
 const b=box(p,x,offset+h/2,z,1+rand(),h,1.5,glass[i%9]);b.rotation.y=a;
 if(i%3===0)ball(p,x,offset+h,z,.06,0xff638e)
}}
skyline(world,75,20,-3);skyline(world,56,13,-5);
const grid=new T.GridHelper(80,100,0x42589a,0x293375);grid.position.y=-.42;world.add(grid);
function disc(p,r,h,y,c){return obj(p,new T.CylinderGeometry(r,r,h,96),mat(c,true),0,y,0)}
disc(world,7.3,.55,-.34,0x111835);disc(world,6.65,.12,-.04,0x1b2450);
for(const [r,c] of [[7.3,0x9775ff],[6.84,0x4ab3ff],[6.6,0x8977ff],[2.05,0x47cbe8],[1.84,0x446abb]])ring(world,0,.03,0,r,c);
for(let i=0;i<80;i++){const a=tau*i/80;const b=box(world,Math.sin(a)*7,.04,Math.cos(a)*7,.042,.04,i%5?.15:.34,i%5?0x637bcb:0xd9fdff,false);b.rotation.y=a}
for(let i=0;i<16;i++){const car=group(world,0,0,0);box(car,0,0,0,.28,.075,.09,0xb7faff,false);glow(car,0,0,0,.55,0x55cbff);traffic.push(car)}
const specs=[['Noise Band',0,-.7,5.25,0x5dffda],['VWAP',-4.1,.3,3.55,0x68cfff],['ATR Filter',4.1,.3,3.65,0xffbd76],['ORB 15',0,4.35,1.75,0xc098ff],['KI-Research',-3.3,-4,2.6,0x9888de],['KI-Risiko',3.3,-4,2.8,0x9888de],['Manager',0,-5.5,1.8,0x8199cf]];
for(const [i,[name,x,z,h,c]] of specs.entries()){
 const g=group(world,x,0,z);g.rotation.y=i%2?.24:-.18;
 const b=(y,w,ht,col,lit=true)=>box(g,0,y,0,w,ht,w,col,lit);
 b(.12,2.22,.19,0x27355b);b(.23,2.16,.045,c,false);b(.34,2,.19,0x101a37);
 b(h/2+.24,1.42,h-.36,glass[i]);b(h-.12,1.56,.09,c,false);b(h+.07,1.21,.32,0x344c70);b(h+.29,.89,.16,glass[i+1]);
 for(const u of [-1,1])for(const v of [-1,1])box(g,u*.71,h/2+.2,v*.71,.045,h-.3,.045,c,false);
 for(let y=.74;y<h-.25;y+=.65)b(y,1.47,.052,0x374b76);
 b(h+.48,.13,.55,c,false);ball(g,0,h+.78,0,.085,0xffffff);glow(g,0,h+.8,0,1.35,c);
 ring(g,0,h+.52,0,.83,c,.012);g.traverse(o=>{if(o.isMesh){o.userData.bot=name;targets.push(o)}});
 towers.push({g,name,h,c,anchor:new T.Vector3(x,h+1,z)})
}
const laser=group(world,0,6,-.7),beam=[];
for(const [r,opacity] of [[.035,1],[.09,.45],[.18,.15],[.34,.055]]){
 const m=new T.MeshBasicMaterial({transparent:true,opacity,blending:T.AdditiveBlending,depthWrite:false});beam.push(m);obj(laser,new T.CylinderGeometry(r*.55,r,13,16),m,0,6.5,0)
}
for(let j=0;j<3;j++){const m=new T.MeshBasicMaterial({transparent:true,depthWrite:false});rings.push(ring(laser,0,0,0,1,m,.025))}
const flare=glow(laser,0,0,0,3.4,0x69ffdf);
const room=document.querySelector('.room-scene');skyline(office,65,12,-3);
box(office,0,-.12,0,14,.2,9,0x172648).userData.depthBias=.006;
for(let i=-3;i<=3;i++)box(office,i*2,2,-3,.075,6,.1,0x30345a);
if(!renderer.cpu)box(office,0,.7,-3,13,.07,.1,0x6daaff,false);
box(office,0,1,0,4.8,.14,1.65,0x324868);box(office,0,.95,.83,4.8,.045,.045,0x61ffe1,false);
for(const i of [-1,1])box(office,i*2,.45,0,.16,.9,1.4,0x263957);
const panel=texture(512,256,()=>{});const monitor=new T.MeshBasicMaterial({map:panel});
for(let i=-1;i<=1;i++){const g=group(office,i*1.48,1.83,-.44+Math.abs(i)*.27);g.rotation.y=-i*.4;box(g,0,0,0,1.5,1,.1,0x101932);box(g,0,0,.065,1.4,.9,.02,monitor).userData.depthBias=-.0013;box(g,0,-.53,0,.11,.5,.1,0x303965)}
box(office,0,1.1,.53,1.42,.06,.45,0x121e32);
for(let i=-6;i<=6;i++)for(let j=-1;j<=1;j++)box(office,i*.103,1.14,.52+j*.12,.078,.018,.08,0x70b0da,false);
const robot=group(office,0,0,1.46);const white=0xe0f3ff,dark=0x172746;
box(robot,0,.65,0,1,.2,.9,dark);box(robot,0,.31,0,.14,.6,.14,dark);box(robot,0,1.04,.39,1,.85,.14,dark);
box(robot,0,1.22,0,.76,.93,.54,white);const head=group(robot,0,2,0);
const shell=ball(head,0,0,0,.55,white,true);shell.scale.y=.48;
const visor=ball(head,0,0,-.22,.45,dark,true);visor.scale.y=.32;
const hands=[];
for(const i of [-1,1]){
 ball(head,.19*i,0,-.61,.062,0x5affe3);ball(head,i*.5,0,0,.155,dark,true);ball(head,i*.59,0,0,.09,0x56ffe1);
 box(robot,i*.24,.74,-.38,.26,.28,.68,white);box(robot,i*.24,.45,-.66,.25,.57,.25,dark);
 const arm=group(robot,i*.49,1.43,0);hands.push(arm);ball(arm,0,0,0,.18,dark,true);box(arm,0,-.16,-.19,.22,.24,.49,white).rotation.x=-.64;
 ball(arm,0,-.29,-.39,.14,dark,true);box(arm,0,-.25,-.63,.19,.2,.46,white);ball(arm,0,-.23,-.87,.13,0x55dcca,true)
}
const ray=new T.Raycaster();let start=null;
canvas.addEventListener('pointerdown',e=>start=[e.clientX,e.clientY]);
canvas.addEventListener('pointerup',e=>{if(!start||Math.hypot(e.clientX-start[0],e.clientY-start[1])>6)return;const r=canvas.getBoundingClientRect();ray.setFromCamera({x:2*(e.clientX-r.left)/r.width-1,y:1-2*(e.clientY-r.top)/r.height},camera);const hit=ray.intersectObjects(targets,false)[0];if(hit)openOffice(hit.object.userData.bot)});
let last=0,mode='',oldW=0,oldH=0,screenKey='';
function animate(now){
 requestAnimationFrame(animate);if(document.hidden||now-last<(renderer.cpu?52:33))return;last=now;
 const inside=$('agent-room').open,host=inside?room:scene,w=host.clientWidth,h=host.clientHeight;if(!w||!h)return;
 if(host!==mode||oldW!==w||oldH!==h){host.prepend(surface);surface.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none';renderer.setPixelRatio(Math.min(1.6,devicePixelRatio));renderer.setSize(w,h,false);mode=host;oldW=w;oldH=h}
 const t=reduce?0:now*.001,cam=inside?deskCam:camera;cam.aspect=w/h;
 if(inside){
 const key=officeOpen+window.activeTrial?.id+replay.day?.date+Math.floor(replay.t/5)+replayPhase();
 if(key!==screenKey){const g=panel.image.getContext('2d');g.fillStyle='#06132d';g.fillRect(0,0,512,256);g.fillStyle='#69ffdc';g.font='bold 30px monospace';g.fillText(officeOpen+(isNQ()?' / NQ':' / QQQ'),20,42);
 const pts=replay.day?.points.filter(p=>p[0]<=replay.t)||[];let m=Math.max(.2,...pts.map(p=>Math.abs(p[1])));g.strokeStyle='#7affe7';g.lineWidth=4;g.beginPath();for(const p of pts)g.lineTo(20+p[0]*470/duration(),145-p[1]*86/m);g.stroke();panel.needsUpdate=true;screenKey=key}
 const active=replay.playing&&specs.slice(0,4).some(v=>v[0]===officeOpen);
 head.rotation.y=.35*Math.sin(t*1.4);head.rotation.x=.15+.05*Math.sin(t*2);hands.forEach((v,i)=>v.rotation.x=active?.075*Math.sin(13*t+i*3):0);
 deskCam.position.set((3.5+.45*Math.sin(t*.38))*Math.max(1,1/cam.aspect),2.95,4.35);deskCam.lookAt(0,1.35,.45)
 }else{
 if(orbitOn&&!reduce&&!drag)yaw=orbitBase+.31*Math.sin(t*.27);
 const angle=yaw+.52,r=Math.max(16,21/cam.aspect)/zoom;camera.position.set(r*Math.sin(angle),2+r*.46,r*Math.cos(angle));camera.lookAt(0,2,0);
 traffic.forEach((v,i)=>{const a=i*tau/16+t*(i%2?.35:-.41),rad=i%2?6.83:7.18;v.position.set(rad*Math.sin(a),.12,rad*Math.cos(a));v.rotation.y=a});
 const flash=now<replay.flashUntil,open=replayPhase()==='open';laser.visible=!!replay.day?.trade&&(open||flash);
 if(laser.visible){const c=open?(replay.day.trade.side==='CALL_SIGNAL'?0x43ffda:0xff795b):(replay.day.trade.return_pct>=0?0x91ff9a:0xff436e);beam.forEach(m=>m.color.set(c));flare.material.color.set(c);rings.forEach((a,i)=>{const k=(t*.85+i/3)%1;a.position.y=k*2.7;a.scale.setScalar(.3+k*1.5);a.material.opacity=1-k;a.material.color.set(c)})}
 camera.updateProjectionMatrix();camera.updateMatrixWorld();let used=[];
 for(const a of towers){const el=labels.get(a.name);if(!el)continue;const p=a.anchor.clone().project(camera),x=(p.x+1)*w/2,y=(1-p.y)*h/2;
 const hide=(w<650&&a.name!==selected&&a.name!=='Noise Band')||x<46||x>w-46||y<78||y>h-36||used.some(q=>Math.abs(x-q[0])<110&&Math.abs(y-q[1])<48);
 el.hidden=hide;el.style.display=hide?'none':'block';el.style.left=x+'px';el.style.top=y+'px';if(!hide)used.push([x,y])}
 }
 cam.updateProjectionMatrix();renderer.render(inside?office:world,cam);
}
animate(performance.now()+40);window.worldReady=true;scene.classList.add('rendered');room.classList.add('rendered');$('engine').textContent=(renderer.cpu?'3D · CPU':'3D · WebGL')+' · Kamera ziehen';
})().catch(err=>{console.warn(err);$('engine').textContent='Kompatibilitätsansicht'});
