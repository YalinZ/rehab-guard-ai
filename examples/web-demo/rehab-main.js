
(function rehabApplication(){
'use strict';
try {
window.rehabBootStage='S1 \u4e3b\u7a0b\u5e8f\u5165\u53e3';
const get = id => document.getElementById(id);
const tabs = [...document.querySelectorAll('.tab')];
const checks = [...document.querySelectorAll('[data-check]')];
const devices = [...document.querySelectorAll('[data-device]')];
const initial = () => ({page:0,device:'edge',video:false,zone:false,inside:false,outside:false,scene:'ready',version:0,timer:0});
let state = initial();
const descriptions = {
  cam:['\u7f51\u7edc\u6444\u50cf\u5934 \u00b7 \u89c6\u9891\u91c7\u96c6','\u6444\u50cf\u5934\u63a5\u5165\u540c\u4e00\u90e8\u7f72\u7f51\u7edc\u3002\u652f\u6301 PoE \u65f6\uff0c\u4f7f\u7528\u517c\u5bb9\u4f9b\u7535\u8bbe\u5907\u3002'],
  router:['\u8def\u7531\u5668 \u00b7 \u5c40\u57df\u7f51\u63a5\u5165','\u5de5\u4e1a\u76d2\u4e0e\u6444\u50cf\u5934\u63a5\u5165\u90e8\u7f72\u7f51\u7edc\uff0c\u7535\u8111\u52a0\u5165\u540c\u4e00\u7f51\u7edc\u3002'],
  pc:['\u7ba1\u7406\u7535\u8111 \u00b7 \u914d\u7f6e\u4e0e\u9a8c\u6536','\u8fdb\u5165\u7ba1\u7406\u754c\u9762\uff0c\u67e5\u770b\u8bbe\u5907\u5730\u5740\u3001\u753b\u9762\u548c\u914d\u7f6e\u7ed3\u679c\u3002'],
  edge:['\u5de5\u4e1a\u76d2 \u00b7 \u672c\u5730\u5206\u6790','\u7f51\u7ebf\u63a5\u5165\u8def\u7531\u5668 LAN \u53e3\uff0c\u590d\u6838\u63a5\u53e3\u540e\u518d\u4e0a\u7535\u3002'],
  power:['\u914d\u5957\u7535\u6e90 \u00b7 \u590d\u6838\u540e\u4e0a\u7535','\u6838\u5bf9\u9002\u914d\u5668\u7535\u538b\u3001\u7535\u6d41\u80fd\u529b\u548c\u63a5\u53e3\u6781\u6027\uff0c\u4f7f\u7528\u914d\u5957\u4f9b\u7535\u3002']
};
function badge(id, complete, ready, pending){
  const node = get(id);
  node.textContent = complete ? ready : pending;
  node.className = 'status ' + (complete ? 'ok' : 'pending');
}
function refresh(){
  const hardware = checks.every(check => check.checked);
  const videoOK = state.video && get('verify-video').checked;
  badge('hardware-state',hardware,'\u5df2\u590d\u6838','\u5f85\u590d\u6838');
  get('check-all').disabled = hardware;
  badge('network-state',state.video,'\u6a21\u62df\u8fde\u901a','\u5f85\u68c0\u67e5');
  badge('video-state',state.video,'\u793a\u4f8b\u753b\u9762\u5df2\u63a5\u5165','\u5f85\u63a5\u5165');
  get('preview').hidden = !state.video;
  get('preview-empty').hidden = state.video;
  get('verify-video').disabled = !state.video;
  badge('zone-state',state.zone,'\u8bad\u7ec3\u533a\u5df2\u4fdd\u5b58','\u533a\u57df\u5f85\u4fdd\u5b58');
  get('inside').disabled = get('outside').disabled = !state.zone;
  get('save-zone').disabled = state.zone;
  badge('row-hardware',hardware,'\u6a21\u62df\u5df2\u590d\u6838','\u5f85\u590d\u6838');
  badge('row-video',videoOK,'\u6a21\u62df\u5df2\u590d\u6838','\u5f85\u590d\u6838');
  badge('row-inside',state.inside,'\u6a21\u62df\u901a\u8fc7','\u5f85\u6d4b\u8bd5');
  badge('row-outside',state.outside,'\u6a21\u62df\u901a\u8fc7','\u5f85\u6d4b\u8bd5');
  get('record-count').textContent = [hardware,videoOK,state.inside,state.outside].filter(Boolean).length + ' / 5';
  get('record-version').textContent = state.zone ? '\u9884\u8b66\u914d\u7f6e \u00b7 DEMO v' + state.version : '\u9884\u8b66\u914d\u7f6e \u00b7 \u5f85\u4fdd\u5b58';
  drawActive();
}
function show(page, focus=false){
  state.page = (page + tabs.length) % tabs.length;
  for(let i=0;i<tabs.length;i++) get('demo-step'+(i+1)).checked=i===state.page;
  tabs.forEach((tab,index) => {
    const active = index === state.page;
    tab.setAttribute('aria-selected',String(active));
    tab.tabIndex = active ? 0 : -1;
    get(tab.getAttribute('aria-controls')).hidden = !active;
  });
  if(focus) tabs[state.page].focus();
  refresh();
}
function selectDevice(key){
  state.device = key;
  devices.forEach(device => device.setAttribute('aria-pressed',String(device.dataset.device === key)));
  [get('device-title').textContent,get('device-desc').textContent] = descriptions[key];
  drawActive();
}
function setResult(title, detail, tone=''){
  get('test-message').textContent = title;
  get('test-detail').textContent = detail;
  get('test-result').className = ('result ' + tone).trim();
}
function cancelTest(){clearTimeout(state.timer);state.timer=0;}
function runInside(){
  if(!state.zone) return;
  cancelTest();state.scene='inside';state.inside=true;
  setResult('\u533a\u5185\u6d3b\u52a8 \u00b7 \u65e0\u544a\u8b66','\u4eba\u5458\u4f4d\u4e8e\u8bad\u7ec3\u533a\u5185\uff0c\u5df2\u8bb0\u5f55\u6a21\u62df\u6d4b\u8bd5\u7ed3\u679c\u3002','ok');
  refresh();
}
function runOutside(){
  if(!state.zone) return;
  cancelTest();state.scene='leaving';state.outside=false;spatial.started=performance.now();
  const duration = Number(get('delay').value);
  setResult('\u4eba\u5458\u5df2\u79bb\u5f00\u8bad\u7ec3\u533a','\u6301\u7eed ' + duration + ' \u79d2\u540e\u89e6\u53d1\u6f14\u793a\u63d0\u793a\u3002','pending');
  refresh();
  state.timer = setTimeout(() => {
    state.scene='outside';state.outside=true;state.timer=0;
    setResult('\u79bb\u6846\u9884\u8b66\u5df2\u89e6\u53d1','\u8fbe\u5230 ' + duration + ' \u79d2\u6f14\u793a\u6761\u4ef6\uff0c\u5df2\u8bb0\u5f55\u6a21\u62df\u6d4b\u8bd5\u7ed3\u679c\u3002','warn');
    refresh();
  },duration * 1000 + 650);
}
function invalidate(){
  if(!state.zone) return;
  cancelTest();state.zone=false;state.inside=false;state.outside=false;state.scene='ready';
  setResult('\u53c2\u6570\u5f85\u4fdd\u5b58','\u4fdd\u5b58\u5f53\u524d\u53c2\u6570\u540e\uff0c\u91cd\u65b0\u6d4b\u8bd5\u533a\u5185\u4e0e\u79bb\u6846\u60c5\u666f\u3002');
  refresh();
}
function resetDemo(){
  cancelTest();state=initial();
  [...checks,get('verify-video')].forEach(check=>{check.checked=false;});
  get('sensitivity').value='\u4e2d';get('delay').value='2';
  selectDevice('edge');setResult('\u7b49\u5f85\u6d4b\u8bd5','\u4fdd\u5b58\u8bad\u7ec3\u533a\u540e\uff0c\u4f9d\u6b21\u6d4b\u8bd5\u4e24\u79cd\u60c5\u666f\u3002');
  get('footer-message').textContent='\u573a\u666f\u753b\u9762\u4e3a\u793a\u610f\u56fe\uff0c\u64cd\u4f5c\u7ed3\u679c\u4ec5\u7528\u4e8e\u529f\u80fd\u6f14\u793a';
  show(0);
}
async function fullscreen(){
  try{
    if(document.fullscreenElement) await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
  }catch{
    get('footer-message').textContent='\u5f53\u524d\u7a97\u53e3\u65e0\u6cd5\u8fdb\u5165\u5168\u5c4f\uff0c\u53ef\u7528\u6d4f\u89c8\u5668 F11 \u5168\u5c4f\u3002';
  }
}
window.rehabBootStage='S2 \u7ed1\u5b9a\u64cd\u4f5c\u6309\u94ae';
tabs.forEach((tab,index)=>tab.addEventListener('click',()=>show(index)));
devices.forEach(device=>device.addEventListener('click',()=>selectDevice(device.dataset.device)));
checks.forEach(check=>check.addEventListener('change',refresh));
get('check-all').addEventListener('click',()=>{checks.forEach(check=>{check.checked=true;});refresh();});
get('connect').addEventListener('click',()=>{state.video=true;refresh();});
get('verify-video').addEventListener('change',refresh);
get('save-zone').addEventListener('click',()=>{
  state.zone=true;state.version+=1;state.scene='ready';
  setResult('\u8bad\u7ec3\u533a\u5df2\u4fdd\u5b58','\u5148\u6d4b\u8bd5\u533a\u5185\u6d3b\u52a8\uff0c\u518d\u6a21\u62df\u4eba\u5458\u79bb\u6846\u3002','ok');refresh();
});
get('inside').addEventListener('click',runInside);
get('outside').addEventListener('click',runOutside);
get('sensitivity').addEventListener('change',invalidate);
get('delay').addEventListener('change',invalidate);
get('reset').addEventListener('click',resetDemo);
get('fullscreen').addEventListener('click',fullscreen);
document.addEventListener('fullscreenchange',()=>{get('fullscreen').textContent=document.fullscreenElement?'\u9000\u51fa\u5168\u5c4f':'\u5168\u5c4f';});
document.addEventListener('keydown',event=>{
  if(event.altKey||event.ctrlKey||event.metaKey||/^(INPUT|SELECT|TEXTAREA)$/.test(event.target.tagName)) return;
  if(/^[1-5]$/.test(event.key)){event.preventDefault();show(Number(event.key)-1);}
  if(event.key.toLowerCase()==='f'){event.preventDefault();fullscreen();}
  if(tabs.includes(event.target)){
    if(event.key==='Enter'||event.key===' '){event.preventDefault();show(tabs.indexOf(event.target),true);}
    const target = {ArrowLeft:state.page-1,ArrowRight:state.page+1,Home:0,End:tabs.length-1}[event.key];
    if(target!==undefined){event.preventDefault();show(target,true);}
  }
});
function canvasContext(canvas){
  const {width,height}=canvas.getBoundingClientRect();
  if(!width||!height) return null;
  const ratio = Math.min(window.devicePixelRatio || 1,2);
  canvas.width=Math.round(width*ratio);canvas.height=Math.round(height*ratio);
  const ctx=canvas.getContext('2d');if(!ctx)return null;ctx.scale(ratio,ratio);
  return {ctx,width,height};
}
function path(ctx,points,stroke,fill,width=2){
  ctx.beginPath();points.forEach(([x,y],index)=>index?ctx.lineTo(x,y):ctx.moveTo(x,y));
  if(fill){ctx.closePath();ctx.fillStyle=fill;ctx.fill();}
  if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=width;ctx.stroke();}
}
function drawWires(){
  const surface=canvasContext(get('wires'));if(!surface) return;
  const {ctx}=surface, bounds=get('graph').getBoundingClientRect();
  const pos=Object.fromEntries(devices.map(device=>{
    const r=device.getBoundingClientRect();return [device.dataset.device,{left:r.left-bounds.left,right:r.right-bounds.left,top:r.top-bounds.top,bottom:r.bottom-bounds.top,x:r.left-bounds.left+r.width/2,y:r.top-bounds.top+r.height/2}];
  }));
  const connect=(a,b,start,end,dashed=false)=>{
    const active=state.device===a||state.device===b;
    ctx.setLineDash(dashed?[7,5]:[]);
    const mid=(start[0]+end[0])/2;
    path(ctx,[start,[mid,start[1]],[mid,end[1]],end],dashed?(active?'#ffd17e':'#ad8954'):(active?'#63ead5':'#3b7989'),null,active?3:2);
    ctx.setLineDash([]);
  };
  for(const key of ['cam','pc']) connect(key,'router',[pos[key].right,pos[key].y],[pos.router.left,pos.router.y]);
  connect('router','edge',[pos.router.right,pos.router.y],[pos.edge.left,pos.edge.y]);
  connect('edge','power',[pos.edge.x,pos.edge.bottom],[pos.power.x,pos.power.top],true);
}
function drawRoomOriginal(id,showTest){
  const surface=canvasContext(get(id));if(!surface) return;
  const {ctx,width,height}=surface;
  const gradient=ctx.createLinearGradient(0,0,0,height);gradient.addColorStop(0,'#13283e');gradient.addColorStop(1,'#081522');ctx.fillStyle=gradient;ctx.fillRect(0,0,width,height);
  const scale=Math.min(width/840,height/318);
  ctx.translate((width-840*scale)/2,(height-318*scale)/2);ctx.scale(scale,scale);
  path(ctx,[[0,180],[208,111],[674,111],[840,184],[840,318],[0,318]],'#385b71','#132b3b');
  path(ctx,[[0,0],[208,33],[208,111],[0,180]],'#315367','#152d45');
  path(ctx,[[208,33],[674,33],[674,111],[208,111]],'#385b71','#203951');
  path(ctx,[[674,33],[840,0],[840,184],[674,111]],'#315367','#172d43');
  for(let i=-5;i<=7;i++) path(ctx,[[440+i*42,111],[440+i*112,318]],'#274459',null,1);
  for(const y of [141,171,215,270,315]) path(ctx,[[0,y],[840,y]],'#244358',null,1);
  ctx.fillStyle='#0e2338';ctx.fillRect(258,49,143,40);ctx.strokeStyle='#54788e';ctx.strokeRect(258,49,143,40);
  path(ctx,[[329,49],[329,89]],'#54788e');
  ctx.fillStyle='#345971';ctx.fillRect(289,61,23,11);ctx.fillRect(347,61,23,11);
  path(ctx,[[557,53],[617,53],[617,114],[557,114],[557,53]],'#496d82','#172d41');
  path(ctx,[[602,82],[610,82]],'#9fb9c9');
  path(ctx,[[132,188],[147,144],[209,144],[221,185],[132,188]],'#708ba0','#38556d');
  path(ctx,[[132,188],[221,185],[239,200],[145,205],[132,188]],'#8ca4b5','#4a687c');
  path(ctx,[[148,202],[148,238],[158,238]],'#8ca4b5');path(ctx,[[231,201],[231,229],[238,229]],'#8ca4b5');
  path(ctx,[[548,134],[614,130],[817,249],[722,277]],null,'#72afff24');
  path(ctx,[[655,128],[692,130],[840,205],[840,237]],'#aa91cf','#aa91cf33',1);
  const saved=!showTest||state.zone;
  const alarm=showTest&&state.scene==='outside';
  const zoneColor=alarm?'#ff9995':'#63ead5';
  if(!saved) ctx.setLineDash([7,6]);
  path(ctx,[[318,135],[533,135],[640,268],[235,268],[318,135]],saved?zoneColor:'#a1b6cb',saved?(alarm?'#ff999526':'#63ead52b'):'#a1b6cb17',3);
  ctx.setLineDash([]);
  function label(message,x,y,color){
    ctx.font='bold 17px Microsoft YaHei UI, sans-serif';
    ctx.fillStyle='#0a1827';ctx.fillRect(x,y-20,ctx.measureText(message).width+20,27);
    ctx.fillStyle=color;ctx.fillText(message,x+10,y);
  }
  label(saved?'\u8bad\u7ec3\u533a':'\u8bad\u7ec3\u533a\u9884\u89c8',274,260,saved?zoneColor:'#becbd8');
  label('\u65e5\u5e38\u901a\u9053',646,246,'#9ec2ff');label('\u907f\u62cd\u8303\u56f4',697,160,'#d9c6f5');
  if(showTest){
    const x=['leaving','outside'].includes(state.scene)?704:439;
    const y=x===704?200:190;
    const color=alarm?'#ff9995':state.scene==='leaving'?'#ffd17e':'#a5f9ed';
    ctx.beginPath();ctx.ellipse(x,y+45,26,8,0,0,Math.PI*2);ctx.fillStyle='#02071095';ctx.fill();
    ctx.beginPath();ctx.arc(x,y-35,10,0,Math.PI*2);ctx.fillStyle=color;ctx.fill();ctx.lineCap='round';
    path(ctx,[[x,y-20],[x,y+12],[x-14,y+45]],color,null,5);path(ctx,[[x,y+12],[x+15,y+45]],color,null,5);
    path(ctx,[[x-22,y+4],[x,y-15],[x+23,y+6]],color,null,5);
    if(alarm) label('\u79bb\u6846\u9884\u8b66',x-44,y+79,color);
  }
}
function drawActive(){
  if(state.page===0) drawWires();
  if(state.page===1&&state.video) drawRoom('preview',false);
  if(state.page===2) drawRoom('simulation',true);
}
window.addEventListener('resize',drawActive);
// Lightweight orthographic 3D renderer. All geometry and UI work offline.
window.rehabBootStage='S3 \u521d\u59cb\u5316\u7a7a\u95f4\u573a\u666f';
const spatial = {
  views:Object.fromEntries(['preview','simulation','application-scene'].map(id=>[id,{yaw:.55,tilt:.48,zoom:1}])),
  scenario:'community',flow:0,playing:false,flowTimer:0,started:0,last:0,
  reduced:window.matchMedia('(prefers-reduced-motion: reduce)').matches
};
const scenarioContent = {
  community:{title:'\u793e\u533a\u5eb7\u590d\u5ba4',desc:'\u5728\u7ea6\u5b9a\u7684\u8bad\u7ec3\u4f4d\u7f6e\u5f00\u5c55\u8f85\u52a9\u8bad\u7ec3\uff0c\u7531\u6307\u5bfc\u4eba\u5458\u67e5\u770b\u53cd\u9988\u4e0e\u8bb0\u5f55\u3002',points:[['\u7a7a\u95f4','\u5ea7\u6905\u3001\u5668\u68b0\u4e0e\u65e5\u5e38\u901a\u9053\u5206\u5f00\u89c4\u5212'],['\u8ba1\u7b97','\u5355\u673a\u4f4d\u91c7\u96c6\uff0c\u73b0\u573a\u8bbe\u5907\u672c\u5730\u5206\u6790'],['\u54cd\u5e94','\u6307\u5bfc\u4eba\u5458\u786e\u8ba4\u5f02\u5e38\u5e76\u8c03\u6574\u4f7f\u7528\u6761\u4ef6']]},
  home:{title:'\u5c45\u5bb6\u8bad\u7ec3',desc:'\u590d\u7528\u6ee1\u8db3\u8981\u6c42\u7684\u6444\u50cf\u5934\uff0c\u5728\u56fa\u5b9a\u8bad\u7ec3\u4f4d\u7f6e\u63d0\u4f9b\u52a8\u4f5c\u53cd\u9988\u4e0e\u8bb0\u5f55\u3002',points:[['\u7a7a\u95f4','\u8986\u76d6\u5b8c\u6574\u5173\u8282\uff0c\u907f\u5f00\u5367\u5ba4\u7b49\u79c1\u5bc6\u533a\u57df'],['\u8ba1\u7b97','\u89c6\u9891\u5728\u73b0\u573a\u5904\u7406\uff0c\u51cf\u5c11\u539f\u59cb\u89c6\u9891\u6301\u7eed\u4e0a\u4f20'],['\u54cd\u5e94','\u4f7f\u7528\u8005\u6216\u5bb6\u5c5e\u67e5\u770b\u63d0\u793a\uff0c\u6309\u7ea6\u5b9a\u8054\u7cfb\u6307\u5bfc\u4eba\u5458']]},
  care:{title:'\u673a\u6784\u7167\u62a4',desc:'\u5c55\u793a\u7167\u62a4\u7a7a\u95f4\u4e2d\u7684\u533a\u57df\u5173\u6ce8\u4e0e\u4eba\u5458\u54cd\u5e94\u6784\u60f3\uff0c\u6309\u73b0\u573a\u9700\u6c42\u5f00\u5c55\u9002\u914d\u3002',points:[['\u7a7a\u95f4','\u4f11\u606f\u533a\u3001\u6d3b\u52a8\u533a\u4e0e\u62a4\u7406\u901a\u9053\u5206\u522b\u89c4\u5212'],['\u8ba1\u7b97','\u8fb9\u7f18\u7aef\u5206\u6790\u5173\u6ce8\u533a\u57df\u4e0e\u5f02\u5e38\u7ebf\u7d22'],['\u54cd\u5e94','\u503c\u73ed\u4eba\u5458\u5230\u573a\u786e\u8ba4\uff0c\u518d\u8865\u5145\u5904\u7406\u8bb0\u5f55']]}
};
const flowDescriptions = [
  '<b>\u91c7\u96c6\uff1a</b>\u6444\u50cf\u5934\u8986\u76d6\u7ea6\u5b9a\u8bad\u7ec3\u533a\uff1b\u5148\u6838\u5bf9\u65b9\u5411\u3001\u906e\u6321\u4e0e\u9690\u79c1\u8fb9\u754c\uff0c\u518d\u63d0\u4f9b\u6709\u6548\u753b\u9762\u3002',
  '<b>\u672c\u5730\u5206\u6790\uff1a</b>\u5de5\u4e1a\u76d2\u5904\u7406\u89c6\u9891\uff0c\u7ed3\u5408\u59ff\u6001\u5173\u952e\u70b9\u4e0e\u89c4\u5219\u5206\u6790\u52a8\u4f5c\u548c\u533a\u57df\u4e8b\u4ef6\uff1b\u81ea\u4e3b\u7b97\u6cd5\u8fc1\u79fb\u9700\u5b9e\u673a\u9a8c\u8bc1\u3002',
  '<b>\u53cd\u9988\u4e0e\u8bb0\u5f55\uff1a</b>\u5728\u73b0\u573a\u5c4f\u5e55\u5448\u73b0\u8f85\u52a9\u53cd\u9988\uff0c\u6309\u529f\u80fd\u5f62\u6210\u52a8\u4f5c\u8bb0\u5f55\u4e0e\u4e8b\u4ef6\u6458\u8981\uff0c\u6309\u6388\u6743\u9700\u8981\u67e5\u770b\u3002',
  '<b>\u4eba\u5de5\u54cd\u5e94\uff1a</b>\u63d0\u793a\u4ea4\u7531\u4eba\u5458\u786e\u8ba4\uff0c\u7ed3\u5408\u73b0\u573a\u60c5\u51b5\u5904\u7406\u5e76\u8865\u5145\u8bb0\u5f55\uff0c\u5f62\u6210\u53ef\u8ffd\u6eaf\u7684\u670d\u52a1\u8fc7\u7a0b\u3002'
];
function updateFlow(){
  document.querySelectorAll('[data-flow]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.flow)===spatial.flow)));
  get('flow-caption').innerHTML=flowDescriptions[spatial.flow];
  get('play-flow').textContent=spatial.playing?'\u6682\u505c\u5904\u7406\u94fe\u8def':'\u64ad\u653e\u5904\u7406\u94fe\u8def';
}
function stopFlow(){clearInterval(spatial.flowTimer);spatial.flowTimer=0;spatial.playing=false;updateFlow();}
function chooseScenario(key){
  spatial.scenario=key;
  const d=scenarioContent[key];
  get('scenario-title').textContent=d.title;get('scenario-desc').textContent=d.desc;
  get('scenario-hud').textContent=d.title+' \u00b7 \u5355\u673a\u4f4d\u90e8\u7f72\u6784\u60f3';
  const points=get('scenario-points');
  while(points.firstChild) points.removeChild(points.firstChild);
  d.points.forEach(([a,b])=>{
    const row=document.createElement('div'),title=document.createElement('b'),body=document.createElement('span');
    title.textContent=a;body.textContent=b;row.appendChild(title);row.appendChild(body);points.appendChild(row);
  });
  document.querySelectorAll('[data-scenario]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.scenario===key)));
  drawSpatial('application-scene',false,true);
}
function drawRoom(id,showTest){drawSpatial(id,showTest,false);}
function drawSpatial(id,test=false,application=false,now=performance.now()){
  const surface=canvasContext(get(id));if(!surface)return;
  const {ctx:c,width:w,height:h}=surface,v=spatial.views[id];
  const t=spatial.reduced?0:now*.001, top=v.tilt>.8;
  const unit=Math.min(w/10.8,h/7.8)*v.zoom;
  const project=([x,y,z])=>[w*.5+(x*Math.cos(v.yaw)+z*Math.sin(v.yaw))*unit,h*.61+(-x*Math.sin(v.yaw)+z*Math.cos(v.yaw))*v.tilt*unit-y*(top?.28:.95)*unit];
  const depth=([x,y,z])=>-x*Math.sin(v.yaw)+z*Math.cos(v.yaw)+y*.03;
  const faces=[],lines=[],labels=[];
  const poly=(p,fill,stroke='#2c5b74',lineWidth=1)=>faces.push({p,fill,stroke,lineWidth,d:p.reduce((a,b)=>a+depth(b),0)/p.length});
  const line=(p,color,width=2,dash=[])=>lines.push({p,color,width,dash});
  const box=(x,y,z,dx,dy,dz,col='#193b53',edge='#457b96')=>{
    const p=[[x,y,z],[x+dx,y,z],[x+dx,y,z+dz],[x,y,z+dz],[x,y+dy,z],[x+dx,y+dy,z],[x+dx,y+dy,z+dz],[x,y+dy,z+dz]];
    poly([p[0],p[1],p[5],p[4]],col,edge);poly([p[1],p[2],p[6],p[5]],col,edge);poly([p[2],p[3],p[7],p[6]],col,edge);poly([p[3],p[0],p[4],p[7]],col,edge);poly([p[4],p[5],p[6],p[7]],col==='#193b53'?'#2c526b':col,edge);
  };
  const label=(text,pos,color='#c5d9e8')=>labels.push({text,pos,color});
  const drawPoly=(p,fill,stroke,width=1)=>path(c,p.map(project),stroke,fill,width);
  const colorBg=c.createRadialGradient(w*.5,h*.55,20,w*.5,h*.5,w*.7);colorBg.addColorStop(0,'#12364e');colorBg.addColorStop(1,'#071321');c.fillStyle=colorBg;c.fillRect(0,0,w,h);
  // Subtle technical grid behind the room.
  c.strokeStyle='#21405742';c.lineWidth=1;
  for(let x=0;x<w;x+=32){c.beginPath();c.moveTo(x,0);c.lineTo(x,h);c.stroke();}
  for(let y=0;y<h;y+=32){c.beginPath();c.moveTo(0,y);c.lineTo(w,y);c.stroke();}
  drawPoly([[-4,-.22,-3],[4,-.22,-3],[4,-.22,3.2],[-4,-.22,3.2]],'#081726','#316079',2);
  drawPoly([[-4,0,-3],[4,0,-3],[4,0,3],[-4,0,3]],'#112c40','#4d819b',1.5);
  for(let x=-4;x<=4;x+=.5)drawPoly([[x,.01,-3],[x,.01,3]],null,'#38637b50');
  for(let z=-3;z<=3;z+=.5)drawPoly([[-4,.01,z],[4,.01,z]],null,'#38637b50');
  // Open walls retain visibility from every camera orbit.
  drawPoly([[-4,0,-3],[4,0,-3],[4,2.5,-3],[-4,2.5,-3]],'#24435b35','#3b627c80');
  drawPoly([[-4,0,-3],[-4,0,3],[-4,.35,3],[-4,.35,-3]],'#29496180','#4a748a');
  drawPoly([[2.15,.025,-2.9],[3.9,.025,-2.9],[3.9,.025,-.95],[2.15,.025,-.95]],'#b18ce037','#c5a1fa',1.5);
  for(let z=-2.8;z<-.95;z+=.35)drawPoly([[2.2,.035,z],[3.8,.035,z+.25]],null,'#c5a1fa60');
  drawPoly([[2.15,.02,-.8],[3.8,.02,-.8],[3.8,.02,2.85],[2.15,.02,2.85]],'#639fe229','#8cb7ff70');
  const zone=test&&state.scene==='outside'?'#ff9995':'#63ead5';
  c.setLineDash(test&&!state.zone?[6,5]:[]);
  drawPoly([[-1.45,.045,-1.2],[1.45,.045,-1.2],[1.45,.045,2.2],[-1.45,.045,2.2]],zone+'20',test&&!state.zone?'#91a9bf':zone,2);
  c.setLineDash([]);
  for(const [x,z] of [[-1.45,-1.2],[1.45,-1.2],[1.45,2.2],[-1.45,2.2]]){
    drawPoly([[x,.04,z],[x,.35,z]],null,zone,2);
    drawPoly([[x-.09,.05,z],[x+.09,.05,z]],null,zone,3);
  }
  // Camera and coverage cone share the direction control.
  const cam=[-2.8,2.6,-2.8],bearing=Number(get('camera-angle').value)*Math.PI/180;
  if(get('coverage').checked&&!application){
    const footprint=[[-1.7,0,-1.45],[1.5,0,-1.45],[1.8,0,2.4],[-1.8,0,2.4]].map(([x,y,z])=>[x+Math.sin(bearing)*(z+3)*.9,y,z]);
    footprint.forEach((p,i)=>drawPoly([cam,p,footprint[(i+1)%4]],'#65c5ff08','#6da4d539',1));
    footprint.forEach(p=>drawPoly([cam,p],null,'#8cb7ff55',1));
  }
  box(-3.05,2.47,-2.96,.48,.28,.37,'#6da9c4','#a0e9f5');box(-2.65,2.52,-2.88,.13,.16,.19,'#0a344b','#63ead5');
  box(-3.65,0,1.4,1.05,.73,.9); // equipment cabinet
  box(-3.48,.75,1.55,.7,.28,.55,application&&spatial.flow===1?'#23665f':'#163e4b','#63ead5');
  for(let i=0;i<5;i++)line([[-3.38+i*.1,1.035,1.65],[-3.38+i*.1,1.035,1.98]],'#92c9cb',1);
  box(2.45,0,-2.6,.8,.7,.45);box(2.5,.73,-2.55,.7,.52,.09,'#0b2e44','#8cb7ff');
  // Distinct room geometry for all three application scenarios.
  const kind=application?spatial.scenario:'community';
  if(kind==='home'){
    box(-3.6,0,-.7,1.3,.4,1.8,'#294258','#6a8da7');box(-3.65,.4,-.7,.3,.7,1.8,'#294258','#6a8da7');box(-3.5,.4,-.8,1.2,.5,.2);
    box(-.7,0,-2.55,1.4,.7,.45,'#1b3850','#55798d');
  }else if(kind==='care'){
    box(-3.6,0,-1.8,1.5,.47,2.45,'#244759','#648ca0');box(-3.6,.48,-1.8,1.5,.18,2.45,'#81a9b4','#b9e1e4');box(-3.4,.67,-1.65,1.1,.14,.45,'#c1dde0','#d4f2f0');
    box(-3.65,0,-1.95,1.6,1,.12);box(-3.7,0,.85,.6,.75,.5);
  }else{
    for(const x of [-3.5,-2.5]){box(x,0,-1.4,.07,1.05,.07);box(x,0,.7,.07,1.05,.07);box(x,1.05,-1.4,.07,.07,2.17,'#4b8997','#8bd1d3');}
    box(-.6,0,-2.4,.08,.55,.6);box(.52,0,-2.4,.08,.55,.6);box(-.6,.55,-2.4,1.2,.13,.6);box(-.6,.55,-2.55,1.2,.75,.12);
  }
  // Draw furniture in depth order with shaded polygon faces.
  faces.sort((a,b)=>a.d-b.d).forEach(f=>drawPoly(f.p,f.fill,f.stroke,f.lineWidth));
  lines.forEach(l=>{c.setLineDash(l.dash);drawPoly(l.p,null,l.color,l.width);});c.setLineDash([]);
  const leaving=test&&['leaving','outside'].includes(state.scene);
  const move=leaving?Math.min(1,(now-spatial.started)/650):0;
  const px=move*2.8,pz=.65+move*.9;
  const personColor=test&&state.scene==='outside'?'#ff9995':leaving?'#ffd17e':'#83f3df';
  const person=(x,z,color,walk=false)=>{
    const wave=walk?Math.sin(t*8)*.12:Math.sin(t*1.8)*.04;
    const p=[[x,1.8,z],[x,1.48,z],[x-.33,1.38,z],[x+.33,1.38,z],[x-.48,.94+wave,z],[x+.48,1.05-wave,z],[x-.4,.72+wave,z],[x+.42,.76-wave,z],[x, .85,z],[x-.2,.43,z+.05],[x+.2,.43,z-.05],[x-.22,.05,z+.1],[x+.22,.05,z-.1]];
    const ground=project([x,0,z]);c.beginPath();c.ellipse(ground[0],ground[1],unit*.36,unit*.13,0,0,Math.PI*2);c.fillStyle=color+'20';c.fill();c.strokeStyle=color+'80';c.stroke();
    const head=project(p[0]);c.beginPath();c.arc(head[0],head[1],unit*.13,0,Math.PI*2);c.fillStyle=color;c.shadowBlur=12;c.shadowColor=color;c.fill();c.shadowBlur=0;
    c.lineCap='round';
    for(const [a,b]of [[1,2],[1,3],[2,4],[4,6],[3,5],[5,7],[1,8],[8,9],[9,11],[8,10],[10,12]])drawPoly([p[a],p[b]],null,color,Math.max(2,unit*.055));
    for(const point of p.slice(1)){const s=project(point);c.beginPath();c.arc(s[0],s[1],Math.max(2,unit*.045),0,Math.PI*2);c.fillStyle='#e1fff9';c.fill();}
    // Detection bounds follow the projected body.
    const coords=p.map(project),left=Math.min(...coords.map(p=>p[0]))-8,right=Math.max(...coords.map(p=>p[0]))+8,y=Math.min(...coords.map(p=>p[1]))-12,bottom=Math.max(...coords.map(p=>p[1]))+5;
    c.strokeStyle=color+'90';c.lineWidth=1;c.setLineDash([4,4]);c.strokeRect(left,y,right-left,bottom-y);c.setLineDash([]);
  };
  person(test?px:0,test?pz:.65,personColor,leaving);
  // Animated pipeline stays within the local deployment; no invented cloud service.
  if(application){
    const nodes=[[-2.8,2.6,-2.8],[-3.12,1.12,1.8],[2.85,1.35,-2.5],[2.8,.05,2.5]],colors=['#8cb7ff','#63ead5','#8cb7ff','#ffd17e'];
    for(let i=0;i<3;i++){
      const a=nodes[i],b=nodes[i+1],active=spatial.flow===i||spatial.flow===i+1;
      drawPoly([a,b],null,active?'#63ead5b0':'#47788b60',active?2:1);
      const f=spatial.reduced?.5:(t*.38+i*.2)%1,pt=project(a.map((n,j)=>n+(b[j]-n)*f));
      c.fillStyle=active?'#b6fff4':'#6596af';c.shadowColor='#63ead5';c.shadowBlur=active?14:0;c.beginPath();c.arc(pt[0],pt[1],active?4:2.5,0,Math.PI*2);c.fill();c.shadowBlur=0;
    }
    person(2.8,2.5,spatial.flow===3?'#ffd17e':'#6a99b0');
    const ring=project(nodes[spatial.flow]);c.strokeStyle=colors[spatial.flow];c.lineWidth=2;c.beginPath();c.ellipse(ring[0],ring[1]+8,22+(Math.sin(t*3)+1)*4,10,0,0,Math.PI*2);c.stroke();
    label(['\u2460 \u6444\u50cf\u5934\u91c7\u96c6','\u2461 \u5de5\u4e1a\u76d2\u5206\u6790','\u2462 \u53cd\u9988\u4e0e\u8bb0\u5f55','\u2463 \u4eba\u5de5\u590d\u6838'][spatial.flow],nodes[spatial.flow].map((n,j)=>j===1?n+.48:n),colors[spatial.flow]);
  }else{
    label('CAM-01',[-2.8,3.05,-2.8],'#8cb7ff');label('EDGE AI',[-3.2,1.4,1.8],'#63ead5');
  }
  label(test&&!state.zone?'\u8bad\u7ec3\u533a \u00b7 \u5f85\u4fdd\u5b58':'\u8bad\u7ec3\u533a',[-.2,.08,2.55],zone);
  label('\u65e5\u5e38\u901a\u9053',[3.05,.06,.65],'#8cb7ff');label('\u907f\u62cd\u8303\u56f4',[3.1,.07,-2],'#c5a1fa');
  if(test)label(state.scene==='outside'?'\u79bb\u6846\u9884\u8b66':state.scene==='leaving'?'\u79bb\u533a\u8ba1\u65f6':'\u4eba\u5458\u8ddf\u8e2a',[px,2.2,pz],personColor);
  labels.forEach(({text,pos,color})=>{
    const p=project(pos);c.font='600 13px "Microsoft YaHei UI",sans-serif';const tw=c.measureText(text).width;
    const x=Math.max(8,Math.min(w-tw-20,p[0]-tw/2-8)),y=Math.max(65,Math.min(h-52,p[1]-11));
    c.fillStyle='#071725e8';c.fillRect(x,y,tw+16,24);c.fillStyle=color;c.fillText(text,x+8,y+17);
  });
  if(test&&state.scene==='outside'){
    c.strokeStyle='#ff999570';c.lineWidth=3;c.strokeRect(2,2,w-4,h-4);
  }
}
function updateEvent(now){
  const leaving=state.scene==='leaving',alarm=state.scene==='outside';
  const elapsed=leaving?Math.max(0,(now-spatial.started-650)/1000):0,duration=Number(get('delay').value);
  const percent=alarm?100:leaving?Math.min(100,elapsed/duration*100):0;
  get('alarm-progress').style.width=percent+'%';get('alarm-progress').style.background=alarm?'var(--red)':'var(--amber)';
  get('spatial-event').textContent=alarm?'\u79bb\u6846\u9884\u8b66\u5df2\u89e6\u53d1 \u00b7 \u7b49\u5f85\u4eba\u5458\u786e\u8ba4':leaving?(elapsed>0?'\u79bb\u533a\u6301\u7eed '+Math.min(elapsed,duration).toFixed(1)+' / '+duration+' \u79d2':'\u4eba\u5458\u5411\u901a\u9053\u79fb\u52a8\u4e2d'):'CAM-01 \u00b7 \u573a\u666f\u6a21\u62df';
  const flags=[state.zone,state.scene!=='ready',leaving||alarm,alarm];
  ['event-zone','event-person','event-time','event-alert'].forEach((id,i)=>get(id).className=flags[i]?(i===3?'alarm':'active'):'');
}
// Pointer orbit/zoom works without a WebGL or network dependency.
for(const id of Object.keys(spatial.views)){
  const el=get(id);let drag=null;
  el.addEventListener('pointerdown',e=>{drag={x:e.clientX,y:e.clientY};el.setPointerCapture(e.pointerId);});
  el.addEventListener('pointermove',e=>{if(!drag)return;const v=spatial.views[id];v.yaw=Math.max(-1.1,Math.min(1.1,v.yaw+(e.clientX-drag.x)*.005));v.tilt=Math.max(.25,Math.min(.95,v.tilt+(e.clientY-drag.y)*.003));drag={x:e.clientX,y:e.clientY};document.querySelectorAll('[data-view="'+id+'"]').forEach(b=>b.setAttribute('aria-pressed','false'));drawSpatial(id,id==='simulation',id==='application-scene');});
  el.addEventListener('pointerup',()=>drag=null);el.addEventListener('pointercancel',()=>drag=null);el.addEventListener('lostpointercapture',()=>drag=null);
  el.addEventListener('wheel',e=>{e.preventDefault();const v=spatial.views[id];v.zoom=Math.max(.75,Math.min(1.2,v.zoom-e.deltaY*.0005));drawSpatial(id,id==='simulation',id==='application-scene');},{passive:false});
}
document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>{
  const id=b.dataset.view,v=spatial.views[id];v.yaw=b.dataset.angle==='top'?0:.55;v.tilt=b.dataset.angle==='top'?.95:.48;v.zoom=1;
  document.querySelectorAll('[data-view="'+id+'"]').forEach(n=>n.setAttribute('aria-pressed',String(n.dataset.angle===(b.dataset.angle==='top'?'top':'iso'))));
  drawSpatial(id,id==='simulation',id==='application-scene');
}));
get('camera-angle').addEventListener('input',()=>{
  get('camera-value').textContent=get('camera-angle').value+'\u00b0';get('verify-video').checked=false;invalidate();refresh();
});
get('coverage').addEventListener('change',drawActive);
document.querySelectorAll('[data-scenario]').forEach(b=>b.addEventListener('click',()=>chooseScenario(b.dataset.scenario)));
document.querySelectorAll('[data-flow]').forEach(b=>b.addEventListener('click',()=>{stopFlow();spatial.flow=Number(b.dataset.flow);updateFlow();drawSpatial('application-scene',false,true);}));
get('next-flow').addEventListener('click',()=>{stopFlow();spatial.flow=(spatial.flow+1)%4;updateFlow();drawSpatial('application-scene',false,true);});
get('play-flow').addEventListener('click',()=>{
  if(spatial.playing){stopFlow();return;}spatial.playing=true;updateFlow();
  spatial.flowTimer=setInterval(()=>{spatial.flow=(spatial.flow+1)%4;updateFlow();drawSpatial('application-scene',false,true);},2400);
});
get('reset').addEventListener('click',()=>{
  stopFlow();spatial.flow=0;spatial.started=0;
  for(const v of Object.values(spatial.views))Object.assign(v,{yaw:.55,tilt:.48,zoom:1});
  document.querySelectorAll('[data-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.angle==='iso')));
  get('camera-angle').value=0;get('camera-value').textContent='0\u00b0';get('coverage').checked=true;
  chooseScenario('community');updateFlow();updateEvent(performance.now());refresh();
});
const originalShow=show;
show=function(page,focus=false){
  originalShow(page,focus);
  if(state.page!==4&&spatial.playing)stopFlow();
  if(state.page===4)drawSpatial('application-scene',false,true);
  if(state.page===2)updateEvent(performance.now());
};
window.addEventListener('resize',()=>{if(state.page===4)drawSpatial('application-scene',false,true);});
function frame(now){
  if(!document.hidden&&now-spatial.last>50){
    spatial.last=now;
    if(state.page===1&&state.video&&!spatial.reduced)drawSpatial('preview',false,false,now);
    if(state.page===2){if(!spatial.reduced||state.scene==='leaving')drawSpatial('simulation',true,false,now);updateEvent(now);}
    if(state.page===4&&!spatial.reduced)drawSpatial('application-scene',false,true,now);
  }
  requestAnimationFrame(frame);
}
window.rehabBootStage='S4 \u573a\u666f\u5185\u5bb9';
chooseScenario('community');updateFlow();
window.rehabBootStage='S5 \u521d\u6b21\u7ed8\u5236';
refresh();requestAnimationFrame(frame);
window.rehabMainReady=true;
window.rehabBootStage='S6 \u5df2\u5c31\u7eea';
get('compatibility-message').hidden=true;
} catch(error) {
  window.rehabBootFailure(error);
}
}());
