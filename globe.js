/* Globe event layer: shared by index.html (live and demo) and replay.html.
   Needs d3 and units.js, and a base map that sets window._mapProj. */

// ══ Preview: hero globe event layer ════════════════════════════════
// Demo: preview.html?demo=<replay key>&speed=60  plays a real past tsunami,
// shifted so the quake happens as the page opens. Live: any tracked quake
// under 30 h old is shown the same way from its report.

/* Minimal base map for pages without the dashboard's station map (replay.html).
   Same projection as the dashboard so the event layer lines up. */
window.globeBaseMap=function(){
  var W=960,H=500, svg=d3.select('#pmap').attr('viewBox','0 0 '+W+' '+H).style('height','auto');
  var proj=d3.geoNaturalEarth1().rotate([150,0]).scale(160).translate([W/2,H/2]), path=d3.geoPath(proj);
  var SZ=[[[153,46],[147,43],[143,40],[141,37],[140,34],[141,31],[140,28],[142,26],[144,22],[147,18],[145,14],[142,11]],[[180,52],[172,54],[163,55],[154,54],[148,52]],[[-127,49],[-125,46],[-125,43]],[[-104,18],[-92,15],[-84,10]],[[-80,-2],[-79,-8],[-75,-15],[-70,-22],[-71,-28],[-72,-35],[-75,-43]],[[-174,-15],[-175,-20],[-177,-25],[-178,-30],[-179.5,-35]],[[157,-8],[166,-12],[168,-16],[169,-20]]];
  svg.append('rect').attr('width',W).attr('height',H).attr('fill','#040e1a');
  svg.append('path').datum(d3.geoGraticule().step([30,30])()).attr('d',path).attr('fill','none').attr('stroke','#0e2a3f').attr('stroke-width',0.4);
  svg.append('path').datum({type:'Sphere'}).attr('d',path).attr('fill','none').attr('stroke','#0e2a3f').attr('stroke-width',0.8);
  fetch('https://cdn.jsdelivr.net/npm/world-atlas@2/countries-110m.json').then(function(r){return r.json();}).then(function(world){
    svg.append('path').datum(topojson.feature(world,world.objects.countries)).attr('d',path).attr('fill','#0d2236').attr('stroke','#1e4060').attr('stroke-width',0.6);
    SZ.forEach(function(c){svg.append('path').datum({type:'LineString',coordinates:c}).attr('d',path).attr('fill','none').attr('stroke','#c0392b').attr('stroke-width',2).attr('opacity',0.55);});
    window._mapSvg=svg; window._mapProj=proj;
  }).catch(function(){window._mapSvg=svg; window._mapProj=proj;});
};
(function(){
const RULES=window.globeRules;
const Q=new URLSearchParams(location.search);
// page config: replay.html sets window.GLOBE_CFG={demo:key,historical:true,speed:300,onFrame,onPick}
const CFG=window.GLOBE_CFG||{};
const DEMO=CFG.demo||Q.get('demo'), REPORT=Q.get('report'), HIST=!!CFG.historical;
const W=960,H=500;
const BASE_RAW='https://raw.githubusercontent.com/Beastros/gps-tsunami-detection/main/';
const SPEEDS=[[1,'1×'],[10,'10×'],[60,'1 min/s'],[300,'5 min/s'],[900,'15 min/s']];
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const heroEl=document.getElementById('hero'), mapEl=document.getElementById('hero-map');
let S=null, t=0, speed=+(Q.get('speed')||CFG.speed||60), playing=true, lastTs=null, proj=null;
let BASEVB={x:0,y:0,w:960,h:500}, ZK=1, MZ=null, VB={x:0,y:0,w:960,h:500}, cells=null, baseCv=null, basePtr=0, fired=new Set(), hoverName=null;

const pad=n=>String(n).padStart(2,'0');
function hms(sec){sec=Math.max(0,Math.round(sec));return Math.floor(sec/3600)+':'+pad(Math.floor(sec%3600/60))+':'+pad(sec%60);}
function short(h){const m=Math.max(0,Math.round(h*60));return m<60?m+'m':Math.floor(m/60)+'h '+pad(m%60)+'m';}
function hm(h){const m=Math.round(h*60);return (m<0?'−':'')+Math.floor(Math.abs(m)/60)+'h '+pad(Math.abs(m)%60)+'m';}
const wall=h=>new Date(S.anchor+h*3.6e6);
const clock=h=>wall(h).toLocaleTimeString([],{hour:'numeric',minute:'2-digit',timeZoneName:'short'});
const clockS=h=>HIST?wall(h).toLocaleString([],{month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit'}):wall(h).toLocaleTimeString([],{hour:'numeric',minute:'2-digit',second:'2-digit'});
const hcol=m=>m==null?'#00e5ff':m>=1?'#ff4a4a':m>=0.3?'#ffa726':'#00e5ff';

// ── scenario loaders ────────────────────────────────────────────
async function loadDemo(key){
  const R=await (await fetch(BASE_RAW+'replays/'+key+'.json',{cache:'no-store'})).json();
  const start=+(Q.get('start')||-0.04);
  const f=R.front, bin=atob(f.minutes_u16_b64), u=new Uint16Array(bin.length/2);
  for(let i=0;i<u.length;i++) u[i]=bin.charCodeAt(2*i)|(bin.charCodeAt(2*i+1)<<8);
  const places=R.places.filter(p=>p.arrival_h!=null);
  const maxH=Math.min(24,Math.max(...places.map(p=>(p.obs_arrival_h||p.arrival_h)))+1.2);
  return {kind:'demo',key,event:R.event,places,buoys:R.buoys,alerts:R.alerts,iso:R.isochrones,
    front:{nx:f.nx,ny:f.ny,lat:f.lat,lon:f.lon,v:u,missing:f.missing},summary:R.summary,
    obs:(R.coast_obs||[]).map(o=>({lat:o[0],lon:o[1],h:o[2],kind:o[3],arr:o[4],src:o[4]!=null?'ncei':'model',name:o[5]})),
    anchor:HIST?Date.parse(R.event.quake_utc):Date.now()-start*3.6e6,t0:start,maxH,blurb:R.event.blurb};
}
async function loadLive(forceId){
  const idx=await (await fetch(BASE_RAW+'reports/index.json',{cache:'no-store'})).json();
  const now=Date.now();
  const e=forceId?(idx.events||[]).find(e=>e.usgs_id===forceId)
    :(idx.events||[]).filter(e=>e.stage&&now-new Date(e.quake_utc)<30*3.6e6).sort((a,b)=>b.quake_utc.localeCompare(a.quake_utc))[0];
  if(!e) return null;
  const r=await (await fetch(BASE_RAW+'reports/'+e.usgs_id+'.json',{cache:'no-store'})).json();
  const iso=await fetch(BASE_RAW+'reports/'+e.usgs_id+'.iso.json').then(x=>x.ok?x.json():null).catch(()=>null);
  const T=r.tracker||{}, q=new Date(r.event.quake_utc).getTime(), h=iso=>iso?(new Date(iso)-q)/3.6e6:null;
  const gp={}; for(const p of (T.gauges||{}).places||[]) gp[p.name]=p;
  const places=(T.forecast||[]).filter(p=>p.arrival_h!=null).map(p=>{const g=gp[p.name]||{};return {...p,status:g.status,obs_arrival_h:g.arrival_h??null,max_m:g.status==='arrived'?g.max_m:null,series:[]};});
  const buoys=((T.dart||{}).buoys||[]).map(b=>({...b,onset_h:h(b.onset_utc),series:[]}));
  const al=r.alerts||{}, alerts=[];
  const add=(k,title,pri)=>{if(al[k]) alerts.push({t_h:h(al[k]),title,text:'',priority:pri});};
  add('quake_alert','M'+r.event.magnitude+' '+r.event.place+': tsunami possible','high');
  add('dart_confirmed','TSUNAMI CONFIRMED: M'+r.event.magnitude+' '+r.event.place,'urgent');
  add('dart_clear','No significant tsunami: M'+r.event.magnitude+' '+r.event.place,'default');
  const maxH=Math.min(30,Math.max(...places.map(p=>p.arrival_h))+1.2);
  const sc={kind:'live',key:e.usgs_id,event:{...r.event,place:r.event.place,fault_type:r.focal,rake_deg:r.focal_rake_deg,usgs_url:'https://earthquake.usgs.gov/earthquakes/eventpage/'+e.usgs_id},places,buoys,alerts,iso,front:null,
    anchor:q,t0:(now-q)/3.6e6,maxH,stage:T.stage};
  if(forceId){const st=+(Q.get('start')||-0.04);sc.kind='demo';sc.anchor=now-st*3.6e6;sc.t0=st;}
  return sc;
}

// ── front raster (canvas) ───────────────────────────────────────
function zoomTo(){
  const pts=[S.event,...S.places,...S.buoys.filter(b=>b.status!=='no_data')].map(p=>proj([p.lon,p.lat])).filter(Boolean);
  let x0=Math.min(...pts.map(p=>p[0]))-40,x1=Math.max(...pts.map(p=>p[0]))+40,y0=Math.min(...pts.map(p=>p[1]))-40,y1=Math.max(...pts.map(p=>p[1]))+60;
  let w=x1-x0,h=y1-y0; const A=W/H;
  if(w/h<A){const nw=h*A;x0-=(nw-w)/2;w=nw;} else {const nh=w/A;y0-=(nh-h)/2;h=nh;}
  if(w>W){w=W;h=H;x0=0;y0=0;}
  x0=Math.max(0,Math.min(W-w,x0)); y0=Math.max(0,Math.min(H-h,y0));
  VB={x:x0,y:y0,w,h}; BASEVB={...VB}; ZK=1; if(MZ) MZ.reset();
  const vb=x0+' '+y0+' '+w+' '+h;
  document.getElementById('pmap').setAttribute('viewBox',vb);
  document.getElementById('hevt').setAttribute('viewBox',vb);
}
function setView(tr){
  const r=document.getElementById('pmap').getBoundingClientRect(); if(!r.width) return;
  const s=BASEVB.w/r.width;
  VB={x:BASEVB.x-tr.x/tr.k*s, y:BASEVB.y-tr.y/tr.k*s, w:BASEVB.w/tr.k, h:BASEVB.h/tr.k};
  const vb=VB.x+' '+VB.y+' '+VB.w+' '+VB.h;
  document.getElementById('pmap').setAttribute('viewBox',vb);
  document.getElementById('hevt').setAttribute('viewBox',vb);
  ZK=tr.k; mapZoom.counterScale(document.getElementById('pmap'),1/ZK);
  scaleMarks(); if(baseCv){baseCv.getContext('2d').clearRect(0,0,baseCv.width,baseCv.height);basePtr=0;}
  lastFrontT=null; if(S){layoutLabels(); if(!playing){drawFront();drawContour();updateSvg();}}
}
function scaleMarks(){
  const sc=' scale('+(1/ZK)+')';
  for(const m of RECENT) m.g.attr('transform','translate('+m.xy+')'+sc);
  if(!S) return;
  for(const p of S.places) if(p._g) p._g.attr('transform','translate('+p._xy+')'+sc);
  for(const b of S.buoys) if(b._g) b._g.attr('transform','translate('+b._xy+')'+sc);
  for(const o of S.obs||[]) if(o._g) o._g.attr('transform','translate('+o._xy+')'+sc);
  if(G.epi) G.epi.attr('transform','translate('+G.epiXY+')'+sc); if(G.epi) G.epi.raise();
}
function prepObs(){
  if(!S.obs||!S.obs.length) return;
  const F=S.front, e=S.event;
  for(const o of S.obs){
    if(o.arr!=null) continue;
    let best=null;
    if(F){
      const dl=(F.lon[F.nx-1]-F.lon[0])/(F.nx-1);
      const lo=o.lon<F.lon[0]?o.lon+360:o.lon, j0=Math.round((lo-F.lon[0])/dl);
      let i0=0; for(let i=1;i<F.ny;i++) if(Math.abs(F.lat[i]-o.lat)<Math.abs(F.lat[i0]-o.lat)) i0=i;
      // nearest ring of ocean cells around the point (coast points sit on land cells)
      for(let rad=0;rad<=4&&best==null;rad++) for(let di=-rad;di<=rad;di++) for(let dj=-rad;dj<=rad;dj++){
        if(Math.max(Math.abs(di),Math.abs(dj))!==rad) continue;
        const i=i0+di,j=j0+dj; if(i<0||j<0||i>=F.ny||j>=F.nx) continue;
        const m=F.v[i*F.nx+j]; if(m!==F.missing&&(best==null||m<best)) best=m;
      }
    }
    if(best!=null) o.arr=best/60;
    else { const R=6371, r=Math.PI/180, d=2*R*Math.asin(Math.sqrt(Math.sin((o.lat-e.lat)*r/2)**2+Math.cos(o.lat*r)*Math.cos(e.lat*r)*Math.sin((o.lon-e.lon)*r/2)**2)); o.arr=d/720; }
  }
}
const ocol=h=>h>=3?'#ff2d95':hcol(h);
function prepFront(){
  const F=S.front; if(!F) return;
  const out=[];
  for(let i=0;i<F.ny;i++) for(let j=0;j<F.nx;j++){
    const m=F.v[i*F.nx+j]; if(m===F.missing) continue;
    const p=proj([F.lon[j]>180?F.lon[j]-360:F.lon[j],F.lat[i]]); if(!p) continue;
    out.push([m,p[0],p[1]]);
  }
  out.sort((a,b)=>a[0]-b[0]);
  cells={m:Float32Array.from(out,c=>c[0]),x:Float32Array.from(out,c=>c[1]),y:Float32Array.from(out,c=>c[2])};
}
function fitRail(){
  const r=document.querySelector('.hero-rail'), m=document.getElementById('pmap');
  if(r&&m) r.style.maxHeight=innerWidth>980?Math.max(380,m.getBoundingClientRect().height)+'px':'none';
}
addEventListener('resize',fitRail); setTimeout(fitRail,300); setTimeout(fitRail,2000);
function sizeCanvas(){
  const cv=document.getElementById('hfront'), r=document.getElementById('pmap').getBoundingClientRect(), d=devicePixelRatio||1;
  cv.width=Math.round(r.width*d); cv.height=Math.round(r.height*d);
  baseCv=document.createElement('canvas'); baseCv.width=cv.width; baseCv.height=cv.height; basePtr=0;
}
function drawFront(){
  const cv=document.getElementById('hfront'), ctx=cv.getContext('2d');
  ctx.clearRect(0,0,cv.width,cv.height);
  // zoomed in, the 0.5° cells turn into blocks: the vector outline and fill carry the front instead
  if(ZK>=1.8){ if(cells&&t>=0){} G.front&&G.front.attr('fill','rgba(0,200,255,0.10)'); return; }
  if(G.front) G.front.attr('fill','rgba(0,200,255,0.05)');
  if(!cells||t<0) {basePtr=0; if(baseCv) baseCv.getContext('2d').clearRect(0,0,baseCv.width,baseCv.height); return;}
  const k=cv.width/VB.w, ox=VB.x, oy=VB.y, sz=Math.max(1.5,1.55*k), tm=t*60;
  // reached area: drawn once per cell, cumulative
  const bx=baseCv.getContext('2d');
  let hi=lower(tm+0.001);
  if(hi<basePtr){bx.clearRect(0,0,baseCv.width,baseCv.height);basePtr=0;}
  bx.fillStyle='rgba(0,110,180,0.07)';
  for(let i=basePtr;i<hi;i++) bx.fillRect((cells.x[i]-ox)*k-sz/2,(cells.y[i]-oy)*k-sz/2,sz,sz);
  basePtr=hi;
  ctx.drawImage(baseCv,0,0);
  // leading edge: last 40 min, bright
  const EDGE=22, lo=lower(tm-EDGE);
  for(let i=lo;i<hi;i++){
    const a=1-(tm-cells.m[i])/EDGE;
    ctx.fillStyle='rgba('+Math.round(20+170*a*a)+','+Math.round(180+75*a)+',255,'+(0.10+0.6*a*a).toFixed(3)+')';
    ctx.fillRect((cells.x[i]-ox)*k-sz/2,(cells.y[i]-oy)*k-sz/2,sz,sz);
  }
}
function lower(v){let a=0,b=cells.m.length;while(a<b){const c=(a+b)>>1;if(cells.m[c]<v)a=c+1;else b=c;}return a;}

// ── svg event layer ─────────────────────────────────────────────
let G={};
let FV=null, frontPath=null, lastFrontT=null;
function prepContour(){
  const F=S.front; if(!F) return;
  FV=new Float64Array(F.nx*F.ny);
  for(let i=0;i<F.ny;i++) for(let j=0;j<F.nx;j++){const m=F.v[i*F.nx+j]; FV[i*F.nx+j]=m===F.missing?-1e9:-m;}
}
function drawContour(){
  if(!FV||!G.front) return;
  if(t<=0){G.front.attr('d',null);G.frontGlow.attr('d',null);return;}
  if(lastFrontT!=null&&Math.abs(lastFrontT-t)<1/120) return;
  lastFrontT=t;
  const F=S.front, c=d3.contours().size([F.nx,F.ny]).thresholds([-t*60]).smooth(true)(FV)[0];
  const dl=(F.lon[F.nx-1]-F.lon[0])/(F.nx-1);
  // latitude rows are not evenly spaced: interpolate the row coordinate
  const latAt=y=>{const f=Math.max(0,Math.min(F.ny-1,y-0.5)),i=Math.floor(f),w=f-i;return i>=F.ny-1?F.lat[F.ny-1]:F.lat[i]*(1-w)+F.lat[i+1]*w;};
  // planar path: project each ring point directly (avoids spherical winding flips)
  let d='';
  for(const poly of c.coordinates) for(const ring of poly){
    let first=true;
    for(const [x,y] of ring){let lo=F.lon[0]+(x-0.5)*dl;if(lo>180)lo-=360;const p=proj([lo,latAt(y)]);if(!p)continue;d+=(first?'M':'L')+p[0].toFixed(1)+','+p[1].toFixed(1);first=false;}
    d+='Z';
  }
  G.front.attr('d',d); G.frontGlow.attr('d',d);
}
let FS=9;
function buildSvg(){
  FS=9*Math.max(0.62,VB.w/960)*1.12;
  const svg=d3.select('#hevt'); svg.selectAll('*').remove();
  const path=d3.geoPath(proj);
  const defs=svg.append('defs');
  const fl=defs.append('filter').attr('id','fglow').attr('x','-20%').attr('y','-20%').attr('width','140%').attr('height','140%');
  fl.append('feGaussianBlur').attr('stdDeviation',2.2);
  G.frontGlow=svg.append('path').attr('fill','none').attr('stroke','#00e5ff').attr('stroke-width',3.2).attr('opacity',.55).attr('filter','url(#fglow)');
  G.front=svg.append('path').attr('fill-rule','evenodd').attr('fill','rgba(0,200,255,0.05)').attr('stroke','#b8f6ff').attr('stroke-width',.9).attr('opacity',.95);
  G.iso=svg.append('g');
  for(const f of (S.iso&&S.iso.features)||[]){
    G.iso.append('path').datum(f).attr('d',path).attr('fill','none').attr('stroke','#ffb36b')
      .attr('stroke-width',.6).attr('opacity',.18).attr('data-h',f.properties.hours);
  }
  const e=S.event, ep=proj([e.lon,e.lat]);
  G.epiXY=ep; G.epi=svg.append('g').attr('class','epi').attr('transform','translate('+ep+')');
  G.epi.append('circle').attr('class','rip').attr('stroke','#ff4a4a').attr('stroke-width',1.5);
  G.epi.append('circle').attr('class','rip rip2').attr('stroke','#ff4a4a').attr('stroke-width',1.2);
  G.epi.append('circle').attr('r',5).attr('fill','#ff4a4a').attr('stroke','#fff').attr('stroke-width',1.2);
  G.epi.append('circle').attr('class','hot').attr('r',11).attr('fill','transparent').on('mousemove',ev=>tip(ev,epiTip)).on('mouseleave',untip)
    .on('click',()=>{const u=S.event.usgs_url||('https://earthquake.usgs.gov/earthquakes/eventpage/'+S.event.usgs_id); if(u) window.open(u,'_blank','noopener');});
  G.epi.append('text').attr('x',9).attr('y',-8).attr('fill','#ff8a8a').attr('font-size',FS*1.1).attr('font-family','JetBrains Mono,monospace').text('M'+e.magnitude);
  // buoys
  G.buoys=svg.append('g');
  for(const b of S.buoys){
    const p=proj([b.lon,b.lat]); if(!p) continue;
    const g=G.buoys.append('g').attr('transform','translate('+p+')');
    b._g=g; b._xy=p;
    g.append('circle').attr('class','b-halo').attr('r',10).attr('fill','none').attr('stroke','#ffa726').attr('stroke-width',1).attr('opacity',0);
    g.append('circle').attr('class','b-dot').attr('r',4.2).attr('fill','#040e1a').attr('stroke','#0abde3').attr('stroke-width',1.6);
    g.append('text').attr('class','b-lbl').attr('x',7).attr('y',3).attr('font-size',FS*0.95).attr('font-family','JetBrains Mono,monospace').attr('fill','#ff6b6b');
    g.append('circle').attr('class','hot').attr('r',9).attr('fill','transparent')
      .on('mousemove',ev=>tip(ev,()=>buoyTip(b))).on('mouseleave',untip).on('click',()=>CFG.onPick&&CFG.onPick('buoy',b.id));
  }
  // coastal heights measured afterwards (replays only)
  G.obs=svg.append('g');
  (S.obs||[]).forEach((o,i)=>{
    const xy=proj([o.lon,o.lat]); if(!xy) return;
    const g=G.obs.append('g').attr('transform','translate('+xy+')').style('opacity',0); o._g=g; o._xy=xy; o.id='o'+i;
    const r=1.8+Math.min(4.5,Math.sqrt(o.h)*1.3)*(FS/10), c=ocol(o.h);
    if(o.kind==='r') g.append('path').attr('d','M0,'+(-r*1.25)+'L'+(r*1.1)+','+(r*0.8)+'L'+(-r*1.1)+','+(r*0.8)+'Z').attr('fill',c).attr('fill-opacity',.75).attr('stroke','#05101c').attr('stroke-width',.5);
    else g.append('circle').attr('r',r).attr('fill','none').attr('stroke',c).attr('stroke-width',1.4);
    g.append('text').attr('class','o-lbl').attr('x',r+3).attr('y',3).attr('font-size',FS*0.9).attr('font-family','JetBrains Mono,monospace').attr('fill',c);
    g.append('circle').attr('class','hot').attr('r',Math.max(6,r+2)).attr('fill','transparent')
      .on('mousemove',ev=>tip(ev,()=>obsTip(o))).on('mouseleave',untip);
  });
  if(G.epi) G.epi.raise();
  // places
  G.places=svg.append('g');
  for(const p of S.places){
    const xy=proj([p.lon,p.lat]); if(!xy) continue; /* place marker */
    const g=G.places.append('g').attr('transform','translate('+xy+')');
    p._g=g; p._xy=xy;
    g.append('circle').attr('class','p-rip rip').attr('stroke','#00e5ff').attr('stroke-width',1.2).style('display','none');
    g.append('rect').attr('class','p-dot').attr('x',-3.6).attr('y',-3.6).attr('width',7.2).attr('height',7.2).attr('transform','rotate(45)')
      .attr('fill','#040e1a').attr('stroke','#00c8ff').attr('stroke-width',1.4);
    g.append('text').attr('class','p-cd').attr('x',8).attr('y',3.5).attr('font-size',FS).attr('font-family','JetBrains Mono,monospace').attr('fill','#9fdcff');
    g.append('circle').attr('class','hot').attr('r',10).attr('fill','transparent')
      .on('mousemove',ev=>{hoverName=p.name;tip(ev,()=>placeTip(p));}).on('mouseleave',()=>{hoverName=null;untip();}).on('click',()=>CFG.onPick&&CFG.onPick('place',p.name));
  }
}
// key labels: which places get an on-map countdown (others on hover)
function keyPlaces(){
  const want=['Hilo','Honolulu','Crescent City','San Francisco','Los Angeles','Astoria','Kodiak','Adak','Midway','Guam','Pago Pago','Sitka','Wake Island','Sand Point','Neah Bay'];
  return new Set(S.places.filter(p=>want.includes(p.name)).map(p=>p.name));
}
let KEY=new Set(), LBL=new Set();
function layoutLabels(){
  // greedy: most important first, skip anything that would overlap (viewBox units)
  const z=1/ZK, boxes=[], out=new Set();
  const inView=ll=>{const p=proj(ll);return p&&p[0]>=VB.x&&p[0]<=VB.x+VB.w&&p[1]>=VB.y&&p[1]<=VB.y+VB.h;};
  const fits=(x,y,w,h)=>!boxes.some(b=>x<b[0]+b[2]&&x+w>b[0]&&y<b[1]+b[3]&&y+h>b[1]);
  const cand=[];
  const conf=S.buoys.filter(b=>b._g&&buoyState(b)==='confirmed').sort((a,b)=>(b.amplitude_m||0)-(a.amplitude_m||0)).slice(0,3);
  for(const b of conf) cand.push({id:'b'+b.id,ll:[b.lon,b.lat],w:30,pri:3});
  for(const p of S.places){ if(!p._g) continue; const s=placeState(p);
    const txtLen=(p.name.length+8)*FS*0.6;
    const pri=s==='soon'||s==='due'?5:s==='done'&&p.max_m!=null?4+Math.min(1,p.max_m):KEY.has(p.name)?2:ZK>=1.8?1:0;
    if(pri>0) cand.push({id:p.name,ll:[p.lon,p.lat],w:txtLen,pri});
  }
  const shownObs=(S.obs||[]).filter(o=>o._g&&t>=o.arr&&inView([o.lon,o.lat])).sort((a,b)=>b.h-a.h).slice(0,Math.min(80,Math.round(4*ZK*ZK)));
  for(const o of shownObs) cand.push({id:o.id,ll:[o.lon,o.lat],w:6*FS*0.6,pri:1.5});
  cand.sort((a,b)=>b.pri-a.pri);
  // markers themselves are obstacles too
  for(const c of cand){const p=proj(c.ll); if(p) boxes.push([p[0]-4*z,p[1]-4*z,8*z,8*z]);}
  for(const c of cand){const p=proj(c.ll); if(!p) continue;
    const x=p[0]+7*z,y=p[1]-FS*0.7*z,w=c.w*z,h=FS*1.25*z;
    if(fits(x,y,w,h)){boxes.push([x,y,w,h]);out.add(c.id);}
  }
  LBL=out;
}

function placeState(p){
  const arr=p.obs_arrival_h??p.arrival_h;
  if(t>=arr && (p.max_m!=null||S.kind==='demo')) return 'done';
  if(t>=p.arrival_h) return 'due';
  if(p.arrival_h-t<=1) return 'soon';
  return 'wait';
}
function buoyState(b){ return RULES.buoyVisual(b, t); }
function updateSvg(){
  for(const o of S.obs||[]){ if(!o._g) continue; const on=t>=o.arr;
    o._g.style('opacity',on?(t-o.arr<0.15?1:0.85):0);
    o._g.select('.o-lbl').text(on&&LBL.has(o.id)?ftin(o.h):''); }
  G.epi.style('opacity',t<0?0:1);
  const cur=Math.floor(t);
  G.iso.selectAll('path').attr('opacity',function(){const h=+this.dataset.h;if(t<0)return 0;if(!S.front&&h===cur)return 0.95;return h<=t?(S.front?0.42:0.55):0.12;})
    .attr('stroke',function(){return !S.front&&+this.dataset.h===cur?'#9ff3ff':'#ffb36b';})
    .attr('stroke-width',function(){const h=+this.dataset.h;return !S.front&&h===cur?1.8:Math.abs(h-t)<0.5?1.2:0.6;});
  for(const b of S.buoys){ if(!b._g) continue;
    const s=buoyState(b), col={confirmed:'#ff4a4a',watch:'#ffa726',possible:'#ffd54f',quiet:'#00ff9d',nodata:'#3d5a72',idle:'#0abde3'}[s];
    b._g.select('.b-dot').attr('stroke',col).attr('fill',s==='confirmed'?'#ff4a4a':'#040e1a');
    b._g.select('.b-halo').attr('stroke',col).attr('opacity',s==='watch'||s==='confirmed'||s==='possible'?0.9:0).attr('class','b-halo'+(s==='watch'?' blink':''))
      .attr('r',s==='confirmed'?8+3*Math.sin(Date.now()/180):10);
    b._g.select('.b-lbl').text(s==='confirmed'&&b.amplitude_m!=null&&LBL.has('b'+b.id)?ftin(b.amplitude_m):'');
  }
  for(const p of S.places){ if(!p._g) continue;
    const s=placeState(p), c=s==='done'?hcol(p.max_m):s==='soon'||s==='due'?'#ffa726':'#00c8ff';
    p._g.select('.p-dot').attr('stroke',c).attr('fill',s==='done'?c:'#040e1a').attr('stroke-width',hoverName===p.name?2.6:1.4);
    p._g.select('.p-rip').style('display',(s==='done'&&t-(p.obs_arrival_h??p.arrival_h)<1.5)||s==='soon'||hoverName===p.name?null:'none').attr('stroke',c);
    const show=LBL.has(p.name)||hoverName===p.name;
    p._g.select('.p-cd').text(!show||t<0?'':s==='done'?p.name+(p.max_m!=null?' '+ftin(p.max_m):' ✓'):s==='due'?p.name+' due':p.name+' '+short(p.arrival_h-t))
      .attr('fill',s==='done'?c:s==='soon'?'#ffc46b':'#9fdcff').attr('opacity',s==='wait'?0.75:1);
  }
}

// ── tooltips ────────────────────────────────────────────────────
let tipFn=null, tipEv=null;
function tip(ev,fn){tipFn=fn;tipEv=ev;renderTip();}
function untip(){tipFn=null;document.getElementById('htip').style.display='none';}
function renderTip(){
  if(!tipFn) return;
  const el=document.getElementById('htip'), r=mapEl.getBoundingClientRect();
  el.innerHTML=tipFn(); el.style.display='block';
  let x=tipEv.clientX-r.left+14, y=tipEv.clientY-r.top+12;
  if(x+280>r.width) x-=300; if(y+190>r.height) y-=200;
  el.style.left=x+'px'; el.style.top=y+'px';
}
function spark(series,until,color,ref){
  const s=(series||[]).filter(d=>d[0]<=until); if(s.length<3) return '';
  const all=series, w=230,h=46, x0=all[0][0], x1=all[all.length-1][0];
  const ys=all.map(d=>d[1]), m=Math.max(0.05,...ys.map(Math.abs));
  const X=v=>(v-x0)/(x1-x0)*w, Y=v=>h/2-v/m*(h/2-3);
  const d=s.map((p,i)=>(i?'L':'M')+X(p[0]).toFixed(1)+','+Y(p[1]).toFixed(1)).join('');
  const rx=ref!=null&&ref>=x0&&ref<=x1?'<line x1="'+X(ref)+'" x2="'+X(ref)+'" y1="0" y2="'+h+'" stroke="#ffa726" stroke-dasharray="2,2" stroke-width="1"/>':'';
  return '<svg width="'+w+'" height="'+h+'"><line x1="0" x2="'+w+'" y1="'+h/2+'" y2="'+h/2+'" stroke="#1e3a5f"/>'+rx+'<path d="'+d+'" fill="none" stroke="'+color+'" stroke-width="1.3"/></svg>';
}
// rich hover cards ──────────────────────────────────────────────
const KM=(a,b)=>{const r=Math.PI/180,h=Math.sin((b.lat-a.lat)*r/2)**2+Math.cos(a.lat*r)*Math.cos(b.lat*r)*Math.sin((b.lon-a.lon)*r/2)**2;return 2*6371*Math.asin(Math.sqrt(h));};
const dist=o=>{const k=KM(S.event,o);return Math.round(k).toLocaleString()+' km ('+Math.round(k*0.6214).toLocaleString()+' mi)';};
const LL=(la,lo)=>Math.abs(la).toFixed(2)+'°'+(la>=0?'N':'S')+', '+Math.abs(lo>180?lo-360:lo).toFixed(2)+'°'+((lo>180?lo-360:lo)>=0?'E':'W');
const row=(k,v)=>v==null||v===''?'':'<div class="tr"><span>'+k+'</span><span>'+v+'</span></div>';
const at=h=>clock(h)+' · T+'+hm(h);
const level=m=>m==null?null:m>=1?'warning level (over 3 ft)':m>=0.3?'advisory level (1–3 ft)':'below advisory level';
const GROUP={hawaii:'Hawaii',west_coast:'US West Coast',alaska:'Alaska',pacific:'Pacific islands'};
let PLACES_META={};
fetch(BASE_RAW+'data/forecast_places.json').then(r=>r.json()).then(d=>{for(const p of d.places)PLACES_META[p.name]=p;}).catch(()=>{});
function firstConf(){return S.buoys.filter(b=>b.status==='confirmed'&&b.known_by_h!=null).sort((a,b)=>a.known_by_h-b.known_by_h)[0];}

function placeTip(p){
  const s=placeState(p), arr=p.obs_arrival_h??p.arrival_h, meta=PLACES_META[p.name]||{}, fc=firstConf(), km=KM(S.event,p);
  let h='<b>'+esc(p.name)+(p.state?', '+esc(p.state):'')+'</b> <span class="k">'+esc(GROUP[p.group]||'')+'</span>';
  if(s==='done') h+='<div class="cd done" style="color:'+hcol(p.max_m)+'">'+(p.max_m!=null?ftin(p.max_m):'Waves arrived')+'</div>';
  else if(s==='due') h+='<div class="cd soon">Due now</div>';
  else h+='<div class="cd'+(s==='soon'?' soon':'')+'">'+hms((p.arrival_h-t)*3600)+'</div><div class="k">until the first waves</div>';
  h+=row('Forecast first waves',at(p.arrival_h)+' <span class="k">±20 min</span>')
    +row('Distance from quake',dist(p))
    +row('Average wave speed',Math.round(km/p.arrival_h).toLocaleString()+' km/h ('+Math.round(km/p.arrival_h*0.6214).toLocaleString()+' mph)');
  if(fc&&fc.known_by_h<p.arrival_h) h+=row('Warning from buoys',hm(p.arrival_h-fc.known_by_h)+' before it');
  if(s==='done'){
    h+=row('Measured first wave',p.obs_arrival_h!=null?at(p.obs_arrival_h):'—');
    if(p.obs_arrival_h!=null) h+=row('Forecast error',(p.obs_arrival_h>=p.arrival_h?'+':'−')+Math.abs(Math.round((p.obs_arrival_h-p.arrival_h)*60))+' min');
    if(p.max_m!=null) h+=row('Largest wave so far',ftin(p.max_m)+' · '+level(p.max_m));
  }
  h+=row('Tide gauge',meta.coops_id?'NOAA '+meta.coops_id:'NOAA CO-OPS')+row('Position',LL(p.lat,p.lon));
  return h+spark(p.series,t,hcol(p.max_m),p.arrival_h)+(p.series&&p.series.length?'<div class="tf">water level minus tide · dashed line = forecast arrival</div>':'');
}
function obsTip(o){
  return '<b>'+esc(o.name||'Coast')+'</b> <span class="k">measured afterwards</span>'
    +'<div class="cd" style="color:'+ocol(o.h)+'">'+ftin(o.h)+'</div>'
    +row('Type',o.kind==='r'?'run-up on land':'tide gauge')
    +row('Means',o.kind==='r'?'how high the water reached on land':'largest wave above the tide')
    +row('Metres',o.h.toFixed(2)+' m')
    +row('Wave reached it',at(o.arr)+' <span class="k">'+(o.src==='ncei'?'':'modelled')+'</span>')
    +row('Distance from quake',dist(o))
    +row('Position',LL(o.lat,o.lon))
    +'<div class="tf">From the NOAA NCEI tsunami database, compiled after the event (field surveys, eyewitnesses, tide-gauge records). The live system did not have these.</div>';
}
function buoyTip(b){
  const s=buoyState(b);
  const head={confirmed:'<div class="cd" style="color:#ff6b6b">Confirmed · '+ftin(b.amplitude_m)+'</div>',
    watch:'<div class="cd soon">Wave passing now</div>',
    possible:'<div class="cd" style="color:#ffd54f">Possible · slow data</div>',
    quiet:'<div class="cd done">Passed quietly</div>',
    nodata:'<div class="cd" style="color:#6a9cc0;font-size:14px">No data</div>',
    idle:'<div class="cd">'+hms((b.predicted_arrival_h-t)*3600)+'</div><div class="k">until the wave reaches this buoy</div>'}[s];
  const what={confirmed:'its on-board tsunami trigger fired and the wave stands above the tide',watch:'watching for the on-board trigger',
    possible:'a slow reading crossed the line; that is not the on-board trigger, so it does not confirm a wave',
    quiet:'its window closed without the trigger firing',nodata:'no usable data from this buoy for this event',idle:'not reached yet'}[s];
  const fUS=S.places.filter(p=>['hawaii','west_coast','alaska'].includes(p.group)&&b.known_by_h!=null&&p.arrival_h>b.known_by_h).sort((x,y)=>x.arrival_h-y.arrival_h)[0];
  return '<b>DART '+esc(b.id)+'</b> <span class="k">'+esc(b.name||'')+'</span>'+head
    +row('Status',what)
    +row('Wave due',at(b.predicted_arrival_h))
    +row('Distance from quake',dist(b))
    +(s==='confirmed'?row('Open-ocean wave',ftin(b.amplitude_m)+' <span class="k">('+(b.amplitude_m*100).toFixed(0)+' cm)</span>')+row('Known at',at(b.known_by_h))+row('Data',esc(b.data_latency||'event mode'))
      +(fUS?row('Warning before',esc(fUS.name)+', '+hm(fUS.arrival_h-b.known_by_h)):''):'')
    +(b.threshold_m!=null?row('Trigger line',ftin(b.threshold_m)+' above the tide'):'')
    +row('Position',LL(b.lat,b.lon))
    +spark(b.series,t,s==='confirmed'?'#ff6b6b':'#0abde3',b.predicted_arrival_h)
    +(b.series&&b.series.length?'<div class="tf">sea-floor pressure as water height minus tide · dashed = wave due</div>':'');
}
const PAGER={green:'green: little damage expected',yellow:'yellow: some damage',orange:'orange: significant damage',red:'red: extensive damage'};
const MECH={thrust:'thrust (one side pushed up over the other; the tsunami type)',normal:'normal (crust pulled apart)','strike-slip':'strike-slip (sideways; rarely makes big tsunamis)'};
function epiTip(){
  const e=S.event, fc=firstConf(), fUS=S.places.filter(p=>['hawaii','west_coast','alaska'].includes(p.group)).sort((a,b)=>a.arrival_h-b.arrival_h)[0];
  const sent=S.alerts.filter(a=>t>=a.t_h).length, conf=S.buoys.filter(b=>buoyState(b)==='confirmed').length;
  const done=S.places.filter(p=>placeState(p)==='done'&&p.max_m!=null), maxC=done.length?done.reduce((a,b)=>b.max_m>a.max_m?b:a):null;
  const ob=(S.obs||[]).filter(o=>t>=o.arr), maxO=ob.length?ob.reduce((a,b)=>b.h>a.h?b:a):null;
  return '<b>M'+e.magnitude+(e.mag_type?' ('+esc(e.mag_type)+')':'')+' earthquake</b> <span class="k">epicentre</span>'
    +'<div class="cd" style="color:#ff6b6b;font-size:17px">'+esc(e.place)+'</div>'
    +row('Struck',new Date(S.kind==='demo'&&!HIST?S.anchor:Date.parse(e.quake_utc)).toLocaleString([],{month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'}))
    +row('Position',LL(e.lat,e.lon))
    +(e.depth_km!=null?row('Depth',Math.round(e.depth_km)+' km ('+Math.round(e.depth_km*0.6214)+' mi)'+(e.depth_km<=70?' · shallow':'')):'')
    +(e.fault_type?row('Fault motion',esc(MECH[e.fault_type]||e.fault_type)):'')
    +(e.strike_deg!=null?row('Strike / dip / rake',e.strike_deg+'° / '+e.dip_deg+'° / '+e.rake_deg+'°'):e.rake_deg!=null?row('Rake',Math.round(e.rake_deg)+'°'):'')
    +(e.moment_nm?row('Seismic moment',(+e.moment_nm).toExponential(1)+' N·m'):'')
    +(e.max_mmi!=null?row('Strongest shaking','intensity '+(+e.max_mmi).toFixed(1)+' (MMI)'):'')
    +(e.pager_alert?row('USGS PAGER',esc(PAGER[e.pager_alert]||e.pager_alert)):'')
    +(e.felt_reports?row('Felt reports',(+e.felt_reports).toLocaleString()):'')
    +'<div class="tr" style="margin-top:4px"><span>— so far —</span><span></span></div>'
    +row('Texts sent',sent+' of '+S.alerts.length)
    +row('Buoys confirmed',conf+' of '+S.buoys.filter(b=>b.status!=='no_data').length+' reporting')
    +(fc?row('First confirmation','DART '+esc(fc.id)+', T+'+hm(fc.known_by_h)):'')
    +(fUS?row('First US coast',esc(fUS.name)+', '+at(fUS.arrival_h)):'')
    +(maxC?row('Largest US/Pacific gauge',esc(maxC.name)+' '+ftin(maxC.max_m)):'')
    +(maxO?row('Largest measured afterwards',esc(maxO.name)+' '+ftin(maxO.h)):'')
    +(S.kind==='demo'&&!HIST?'<div class="tf">Demo: a real past event replayed as if tonight. Click for the USGS event page.</div>':'<div class="tf">Click for the USGS event page.</div>');
}

// ── HUD ─────────────────────────────────────────────────────────
function stage(){
  if(t<0) return ['pre','QUAKE IMMINENT · DEMO'];
  const conf=S.buoys.filter(b=>buoyState(b)==='confirmed');
  const arrived=S.places.filter(p=>placeState(p)==='done');
  if(arrived.length&&conf.length) return ['arriving','TSUNAMI · WAVES ARRIVING'];
  if(conf.length) return ['confirmed','TSUNAMI CONFIRMED'];
  // same bar as the phone stand-down: 3 buoys quiet, not one
  if(RULES.allClear(S.buoys, t)) return ['calmed','NO SIGNIFICANT TSUNAMI'];
  return ['possible','TSUNAMI POSSIBLE · WATCHING'];
}
function hudTitle(){
  const e=S.event, [k,label]=stage(), conf=S.buoys.filter(b=>buoyState(b)==='confirmed');
  const maxB=conf.length?Math.max(...conf.map(b=>b.amplitude_m||0)):null;
  const done=S.places.filter(p=>placeState(p)==='done'&&p.max_m!=null);
  const maxC=done.length?done.reduce((a,b)=>b.max_m>a.max_m?b:a):null;
  const nQuiet=S.buoys.filter(b=>RULES.quietNow(b,t)).length;
  let line=t<0?'Seismic waves have not yet left the fault.':
    conf.length?conf.length+' ocean buoy'+(conf.length>1?'s':'')+' confirmed · up to '+ftin(maxB)+' in the open ocean'+(maxC?' · coast max '+ftin(maxC.max_m)+' at '+esc(maxC.name):'')+'.':
    k==='calmed'?nQuiet+' ocean buoys passed their windows without triggering.':
    'Forecast first-wave times sent. Watching '+S.buoys.filter(b=>b.status!=='no_data').length+' deep-ocean buoys in the wave\'s path.';
  document.getElementById('hud-title').innerHTML=
    '<div class="ht-row"><span class="ht-state '+k+'">'+label+'</span>'+(S.kind==='demo'?'<span class="ht-demo">'+(HIST?'REPLAY · '+new Date(e.quake_utc).getUTCFullYear():'DEMO · REPLAY')+'</span>':'')+'</div>'
    +'<div class="ht-name">M'+e.magnitude+' · '+esc(e.place)+'</div>'
    +'<div class="ht-meta">'+(HIST?'replay of the real event · '+new Date(e.quake_utc).toLocaleDateString([],{day:'numeric',month:'short',year:'numeric'}):S.kind==='demo'?(DEMO?'real '+new Date(e.quake_utc).getUTCFullYear()+' event':'tracked event, '+new Date(e.quake_utc).toLocaleDateString([],{month:'short',day:'numeric',year:'numeric'}))+', shifted to tonight':'quake '+clock(0))+' · '+e.lat.toFixed(1)+', '+e.lon.toFixed(1)+'</div>'
    +'<div class="ht-clock"><span class="ht-t"><small>T'+(t<0?'−':'+')+'</small>'+hms(Math.abs(t)*3600)+'</span><span class="ht-wall">'+clockS(t)+(speed>1&&S.kind==='demo'?' · '+speedLabel():'')+'</span></div>'
    +'<div class="ht-line">'+line+'</div>';
}
const speedLabel=()=>(SPEEDS.find(s=>s[0]===speed)||[0,speed+'×'])[1];
function hudNext(){
  const up=S.places.filter(p=>p.arrival_h>t).sort((a,b)=>a.arrival_h-b.arrival_h);
  const done=S.places.filter(p=>placeState(p)==='done').sort((a,b)=>(b.max_m||0)-(a.max_m||0));
  let h='<div class="hn-h"><span>Next first waves</span><span>'+up.length+' to go</span></div>';
  for(const p of up.slice(0,7)){
    const soon=p.arrival_h-t<=1;
    h+='<div class="hn-row'+(soon?' soon':'')+(hoverName===p.name?' hl':'')+'" data-n="'+esc(p.name)+'"><span class="hn-ico"></span><div><div class="hn-name">'+esc(p.name)+(p.state?', '+esc(p.state):'')+'</div><div class="hn-sub">'+clock(p.arrival_h)+'</div></div><div class="hn-cd">'+hms((p.arrival_h-t)*3600)+'</div></div>';
  }
  if(done.length){
    h+='<div class="hn-sep">Measured at the coast</div>';
    for(const p of done.slice(0,5)) h+='<div class="hn-row done'+(hoverName===p.name?' hl':'')+'" data-n="'+esc(p.name)+'" style="--hc:'+hcol(p.max_m)+'"><span class="hn-ico"></span><div><div class="hn-name">'+esc(p.name)+'</div><div class="hn-sub">'+clock(p.obs_arrival_h??p.arrival_h)+'</div></div><div class="hn-cd">'+(p.max_m!=null?ftin(p.max_m):'✓')+'</div></div>';
  }
  const ob=(S.obs||[]).filter(o=>t>=o.arr);
  if(ob.length){
    const top=ob.slice().sort((a,b)=>b.h-a.h);
    const tg=top.find(o=>o.kind==='g'), ru=top.find(o=>o.kind==='r');
    h+='<div class="hn-sep">Other coasts · measured afterwards</div>';
    if(ru) h+='<div class="hn-row done" style="--hc:'+ocol(ru.h)+'"><span class="hn-ico" style="transform:none;border-radius:0;clip-path:polygon(50% 0,100% 100%,0 100%)"></span><div><div class="hn-name">'+esc(ru.name||'Run-up')+'</div><div class="hn-sub">highest run-up on land so far</div></div><div class="hn-cd">'+ftin(ru.h)+'</div></div>';
    if(tg) h+='<div class="hn-row done" style="--hc:'+ocol(tg.h)+'"><span class="hn-ico" style="border-radius:50%;transform:none"></span><div><div class="hn-name">'+esc(tg.name||'Tide gauge')+'</div><div class="hn-sub">highest tide gauge so far</div></div><div class="hn-cd">'+ftin(tg.h)+'</div></div>';
    h+='<div class="hn-sub" style="padding:4px 6px">'+ob.length+' coastal measurements reached so far, compiled afterwards by NOAA NCEI. The live system did not have these.</div>';
  }
  const el=document.getElementById('hud-next'); el.innerHTML=h;
  el.querySelectorAll('.hn-row').forEach(r=>{r.onmouseenter=()=>{hoverName=r.dataset.n;};r.onmouseleave=()=>{hoverName=null;};});
}
function ladder(){
  const conf=S.buoys.filter(b=>b.status==='confirmed'&&b.known_by_h!=null).sort((a,b)=>a.known_by_h-b.known_by_h);
  const fc=conf.find(b=>t>=b.known_by_h);
  const nextB=S.buoys.filter(b=>RULES.inPlay(b,t)).sort((a,b)=>a.predicted_arrival_h-b.predicted_arrival_h)[0];
  const nQuiet=S.buoys.filter(b=>RULES.quietNow(b,t)).length;
  const done=S.places.filter(p=>placeState(p)==='done').sort((a,b)=>(a.obs_arrival_h??a.arrival_h)-(b.obs_arrival_h??b.arrival_h));
  const firstUS=S.places.filter(p=>['hawaii','west_coast','alaska'].includes(p.group)&&p.arrival_h>t).sort((a,b)=>a.arrival_h-b.arrival_h)[0];
  const st=(cls,n,ti,d)=>'<div class="hl-step '+cls+'"><div class="n">'+n+'</div><div class="t">'+ti+'</div><div class="d">'+d+'</div></div>';
  const qa=S.alerts[0];
  let h=t<0?st('wait','1 · Earthquake','Standing by','USGS checked every minute')
    :st('done','1 · Earthquake','M'+S.event.magnitude+' at '+clock(0),qa&&t>=qa.t_h?'text sent T+'+hm(qa.t_h):qa?'text going out…':'no text on record');
  h+=t<0?st('off','2 · Ocean buoys','—','')
    :fc?st('hot','2 · Ocean buoys','Confirmed T+'+hm(fc.known_by_h),'DART '+fc.id+' · '+ftin(fc.amplitude_m)+(firstUS?' · '+hm(firstUS.arrival_h-fc.known_by_h)+' before '+esc(firstUS.name):''))
    :RULES.allClear(S.buoys,t)?st('done','2 · Ocean buoys','Nothing seen',nQuiet+' buoys passed their windows without triggering')
    :nextB?st('wait','2 · Ocean buoys','Watching',nextB.predicted_arrival_h>t?'next: DART '+nextB.id+' in '+hms((nextB.predicted_arrival_h-t)*3600):'DART '+nextB.id+' still in its arrival window')
    :st('wait','2 · Ocean buoys','No decision',nQuiet+' of '+RULES.NO_TSUNAMI_MIN+' buoys quiet — not enough to stand down');
  h+=done.length?st('hot','3 · Coast gauges','Waves at '+esc(done[0].name),done.length+' coast'+(done.length>1?'s':'')+' measured')
    :firstUS&&t>=0?st('wait','3 · Coast gauges','First US wave in '+hms((firstUS.arrival_h-t)*3600),esc(firstUS.name)+' · '+clock(firstUS.arrival_h))
    :st('off','3 · Coast gauges','—','');
  h+=st('off','4 · Ionosphere · research','After the event','Hawaii GPS rule runs when the day\'s files are complete');
  document.getElementById('hero-ladder').innerHTML=h;
}
// toasts: the texts this system sends, at the moment it would send them
function fixTimes(a){
  const us=S.places.filter(p=>['hawaii','west_coast','alaska'].includes(p.group)&&p.arrival_h>a.t_h).sort((x,y)=>x.arrival_h-y.arrival_h).slice(0,3);
  const fw='First waves: '+us.map(p=>p.name+' '+clock(p.arrival_h)).join('; ')+'.';
  return (a.text||'').replace(/\s*(at\s+)?\d{1,2}:\d{2} ?[ap]m [A-Z]{3,4}/gi,'').replace(/(First waves|If so):[^.]*\.?/,us.length?fw:'').replace(/\s+([.;,])/g,'$1').replace(/\.{2,}/g,'.');
}
function toasts(){
  for(const a of S.alerts){
    const id=a.t_h+a.title;
    if(t>=a.t_h&&t<a.t_h+3&&!fired.has(id)){
      fired.add(id);
      const el=document.createElement('div'); el.className='toast'+(a.priority==='urgent'?' urgent':'');
      el.innerHTML='<div class="tt-app"><span>🌊 TSUNAMI ALERTS · Discord</span><span>'+clock(a.t_h)+'</span></div><div class="tt-title">'+esc(toFtText(a.title))+'</div><div class="tt-body">'+esc(toFtText(S.kind==='demo'&&!HIST?fixTimes(a):a.text))+'</div>';
      el.onclick=()=>el.classList.toggle('open');
      const box=document.getElementById('hud-toasts'); box.prepend(el);
      while(box.children.length>2) box.lastChild.remove();
      setTimeout(()=>{el.classList.add('out');setTimeout(()=>el.remove(),500);},14000);
    }
  }
}
// timeline bar
function buildBar(){
  const sp=document.getElementById('hb-speed');
  sp.innerHTML=S.kind==='demo'?SPEEDS.map(s=>'<button data-s="'+s[0]+'"'+(s[0]===speed?' class="on"':'')+'>'+s[1]+'</button>').join(''):'<span class="hn-sub">live · real time</span>';
  sp.querySelectorAll('button').forEach(b=>b.onclick=()=>{speed=+b.dataset.s;sp.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b));});
  const mk=document.getElementById('hb-marks'), X=h=>(Math.max(0,h)/S.maxH*100)+'%';
  let h='';
  for(let i=1;i<S.maxH;i++) h+='<span class="tick" style="left:'+X(i)+'"></span>'+(i%2===0||S.maxH<10?'<span class="lbl" style="left:'+X(i)+'">'+i+'h</span>':'');
  for(const a of S.alerts) h+='<span style="left:'+X(a.t_h)+'" title="'+esc(toFtText(a.title))+'" data-t="'+a.t_h+'">'+(a.priority==='urgent'?'🔴':'🔔')+'</span>';
  mk.innerHTML=h;
  mk.querySelectorAll('span[data-t]').forEach(s=>s.onclick=ev=>{ev.stopPropagation();seek(+s.dataset.t-0.01);});
  const tr=document.getElementById('hb-track');
  tr.onclick=ev=>{if(S.kind!=='demo')return;const r=tr.getBoundingClientRect();seek((ev.clientX-r.left)/r.width*S.maxH);};
  document.getElementById('hb-play').onclick=togglePlay;
  if(S.kind!=='demo'){document.getElementById('hb-play').style.display='none';document.getElementById('hb-exit').style.display='none';}
  if(HIST) document.getElementById('hb-exit').style.display='none';
}
function seek(h){t=Math.max(S.t0,Math.min(S.maxH,h));fired=new Set([...fired].filter(id=>parseFloat(id)<=t));document.getElementById('hud-toasts').innerHTML='';}
function togglePlay(){playing=!playing;document.getElementById('hb-play').textContent=playing?'❚❚':'▶';lastTs=null;}
function updBar(){
  const f=(Math.max(0,t)/S.maxH*100)+'%';
  document.getElementById('hb-fill').style.width=f; document.getElementById('hb-head').style.left=f;
  document.getElementById('hb-clock').textContent='T+'+hm(Math.max(0,t))+' of '+Math.round(S.maxH)+'h';
}

// ── main loop ───────────────────────────────────────────────────
let lastHud=0;
function frame(ts){
  if(S.kind==='live') t=(Date.now()-S.anchor)/3.6e6;
  else if(playing&&lastTs!=null){t+=(ts-lastTs)/1000*speed/3600; if(t>=S.maxH){t=S.maxH;playing=false;document.getElementById('hb-play').textContent='↺';}}
  lastTs=ts;
  drawFront(); drawContour(); updateSvg(); updBar(); toasts(); renderTip();
  if(ts-lastHud>200){if(ZK>1.01)mapZoom.counterScale(document.getElementById('pmap'),1/ZK);layoutLabels();hudTitle();hudNext();ladder();lastHud=ts;if(CFG.onFrame)CFG.onFrame(t,S);}
  requestAnimationFrame(frame);
}
function calmLadder(){
  const st=(n,ti,d)=>'<div class="hl-step"><div class="n">'+n+'</div><div class="t" style="color:var(--text-hi);font-size:12.5px">'+ti+'</div><div class="d">'+d+'</div></div>';
  document.getElementById('hero-ladder').innerHTML=st('1 · Quake','Text within minutes','USGS checked every minute; first-wave times for every coast from real ocean depth')
   +st('2 · Ocean buoys','Confirm or stand down','DART buoys in the wave\'s path; 11 of 13 big tsunamis confirmed in testing, 0 false')
   +st('3 · Coast gauges','Waves as measured','NOAA tide gauges report the first waves at each coast')
   +st('4 · Ionosphere','Research only','GPS over Hawaii, scored after each event; never texted');
}
let RECENT=[];
async function recentMarkers(rep){
  const now=Date.now(), DAYS=30;
  let rows=((rep&&rep.events)||[]).filter(e=>now-Date.parse(e.quake_utc)<DAYS*864e5);
  const sb=await fetch(BASE_RAW+'reports/scoreboard.json',{cache:'no-store'}).then(r=>r.ok?r.json():null).catch(()=>null);
  const grade={}; for(const g of (sb&&sb.events)||[]) grade[g.usgs_id]=g;
  for(const e of rows) if(e.lat==null){ // older index rows: read the position from the report
    const r=await fetch(BASE_RAW+'reports/'+e.usgs_id+'.json').then(x=>x.ok?x.json():null).catch(()=>null);
    if(r){Object.assign(e,{lat:r.event.lat,lon:r.event.lon,depth_km:r.event.depth_km,fault_type:r.focal});}
  }
  rows=rows.filter(e=>e.lat!=null);
  const svg=d3.select('#hevt'); svg.selectAll('.recent').remove();
  const g0=svg.append('g').attr('class','recent');
  const VERD={no_tsunami:['no significant tsunami','#00ff9d'],confirmed:['TSUNAMI confirmed','#ff4a4a'],arriving:['TSUNAMI confirmed','#ff4a4a'],quake:['no decision (window closed)','#ffa726']};
  RECENT=rows.map(e=>{
    const xy=proj([e.lon,e.lat]); if(!xy) return null;
    const v=VERD[e.stage]||['tracked','#ffa726'], r=4+Math.max(0,(e.magnitude-6.5))*3.2;
    const g=g0.append('g').attr('transform','translate('+xy+')');
    g.append('circle').attr('r',r+5).attr('fill','none').attr('stroke',v[1]).attr('stroke-width',1).attr('opacity',.35);
    g.append('circle').attr('r',r).attr('fill',v[1]).attr('fill-opacity',.18).attr('stroke',v[1]).attr('stroke-width',1.6);
    g.append('circle').attr('r',2).attr('fill',v[1]);
    g.append('text').attr('x',r+4).attr('y',3.5).attr('font-size',9.5).attr('font-family','JetBrains Mono,monospace').attr('fill',v[1]).text('M'+e.magnitude);
    const gr=grade[e.usgs_id]||{};
    g.append('circle').attr('class','hot').attr('r',r+6).attr('fill','transparent').style('cursor','pointer')
      .on('mousemove',ev=>tip(ev,()=>{
        const ago=Math.round((now-Date.parse(e.quake_utc))/864e5);
        return '<b>M'+e.magnitude+' earthquake</b> <span class="k">tracked '+(ago<1?'today':ago+' day'+(ago>1?'s':'')+' ago')+'</span>'
          +'<div class="cd" style="color:'+v[1]+';font-size:16px">'+esc(e.place)+'</div>'
          +row('Struck',new Date(e.quake_utc).toLocaleString([],{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'}))
          +row('Position',LL(e.lat,e.lon))
          +(e.depth_km!=null?row('Depth',Math.round(e.depth_km)+' km ('+Math.round(e.depth_km*0.6214)+' mi)'):'')
          +(e.fault_type?row('Fault motion',esc(MECH[e.fault_type]||e.fault_type)):'')
          +row('Our verdict',v[0])
          +(e.buoys_confirmed?row('Buoys confirmed',e.buoys_confirmed+(e.buoy_max_m!=null?' · up to '+ftin(e.buoy_max_m):'')):'')
          +(e.gauge_max_m!=null?row('Largest US/Pacific gauge',ftin(e.gauge_max_m)):'')
          +(e.first_us_place?row('First US coast (forecast)',esc(e.first_us_place)+', +'+hm(e.first_us_arrival_h)):'')
          +(gr.official_level?row('Official highest level',esc(gr.official_level)+(gr.official_audience?' · '+esc(gr.official_audience):'')):e.official_level?row('Official highest level',esc(e.official_level)):'')
          +(gr.official_first_min!=null?row('First official message',gr.official_first_min+' min after'):'')
          +(gr.truth&&gr.truth.max_m?row('Largest wave reported',ftin(gr.truth.max_m)+(gr.truth.where?' · '+esc(gr.truth.where):'')):'')
          +(gr.grade?row('Scoreboard grade',esc(gr.grade)):'')
          +(e.backfilled?'<div class="tf">Added after the event (missed by an earlier quake filter).</div>':'')
          +'<div class="tf">Click for the full report, or ▶ replay it on the globe from the report.</div>';}))
      .on('mouseleave',untip).on('click',()=>{location.href='report.html?id='+encodeURIComponent(e.usgs_id);});
    return {g,xy};
  }).filter(Boolean);
  scaleMarks();
}
async function calm(){
  heroEl.className='hero calm';
  const idx=await fetch(BASE_RAW+'replays/index.json').then(r=>r.json()).catch(()=>({events:[]}));
  document.getElementById('demo-btns').innerHTML=(idx.events||[]).map(e=>'<a href="?demo='+e.key+'" title="'+esc(e.blurb)+'">▶ M'+e.magnitude+' '+esc(e.place.replace(/^off /,''))+' '+e.quake_utc.slice(0,4)+'</a>').join('');
  const rep=await fetch(BASE_RAW+'reports/index.json').then(r=>r.json()).catch(()=>null);
  recentMarkers(rep);
  const last=rep&&rep.events&&rep.events.filter(e=>e.stage).sort((a,b)=>b.quake_utc.localeCompare(a.quake_utc))[0];
  const rec=rep&&rep.events?rep.events.filter(e=>e.stage).sort((a,b)=>b.quake_utc.localeCompare(a.quake_utc)).slice(0,5):[];
  document.getElementById('calm-recent').innerHTML=rec.length?'<div class="hn-h"><span>Recently tracked</span><a href="scoreboard.html" style="color:var(--accent);padding:0;display:inline">scoreboard →</a></div>'+rec.map(e=>'<a href="report.html?id='+encodeURIComponent(e.usgs_id)+'"><span>M'+e.magnitude+' '+esc(e.place.replace(/^\d+ km [A-Z]+ of /,''))+'</span><span class="k">'+new Date(e.quake_utc).toLocaleDateString([],{month:'short',day:'numeric'})+' · '+({no_tsunami:'none',confirmed:'TSUNAMI',arriving:'TSUNAMI',quake:'undecided'}[e.stage]||e.stage)+'</span></a>').join(''):'';
  calmLadder();
  if(last) document.getElementById('calm-sub').innerHTML='Watching the Pacific: USGS every minute, 34 ocean buoys, 29 coasts. Last tracked: <a href="report.html?id='+encodeURIComponent(last.usgs_id)+'" style="color:var(--accent)">M'+last.magnitude+' '+esc(last.place)+'</a>, '+new Date(last.quake_utc).toLocaleDateString([],{month:'short',day:'numeric'})+'.';
}
async function start(){
  await new Promise(res=>{const w=()=>window._mapProj?res():setTimeout(w,150);w();});
  proj=window._mapProj;
  if(window.mapZoom) MZ=mapZoom.attach(mapEl,setView,16);
  try{ S=DEMO?await loadDemo(DEMO):Q.get('report')?await loadLive(Q.get('report')):await loadLive(); }catch(e){console.warn('event layer',e);S=null;}
  if(!S){calm();return;}
  heroEl.className='hero active'; t=S.t0; KEY=keyPlaces();
  zoomTo(); prepObs(); prepFront(); prepContour(); sizeCanvas(); fitRail(); buildSvg(); buildBar();
  addEventListener('resize',()=>{sizeCanvas();});
  addEventListener('keydown',ev=>{if(S.kind!=='demo'||ev.target.tagName==='INPUT')return;
    if(ev.code==='Space'){ev.preventDefault();togglePlay();} if(ev.key==='ArrowRight')seek(t+1/6); if(ev.key==='ArrowLeft')seek(t-1/6);});
  requestAnimationFrame(frame);
}
window.globeSeek=h=>{if(S)seek(h);};
start();
})();
