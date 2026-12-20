// A drawing is an ordered list of pen polylines, in screen coordinates.
// Each branch owns a tapered 3D centreline. Only depth is unconstrained by the sketch.
const clamp=(n,a,b)=>Math.max(a,Math.min(b,n));
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
const mix=(a,b,t)=>a.map((v,i)=>v+(b[i]-v)*t);
function bounds(p){
  let l=Infinity,r=-Infinity,b=Infinity,t=-Infinity;
  for(const [x,y] of p){l=Math.min(l,x); r=Math.max(r,x); b=Math.min(b,y); t=Math.max(t,y)}
  return {l,r,b,t,w:r-l,h:t-b,cx:(r+l)/2,cy:(b+t)/2};
}
function sample(p,step){
  let out=[p[0]],carry=0;
  for(let j=1;j<p.length;j++){
    let a=p[j-1],b=p[j],d=dist(a,b);
    while(d+carry>=step&&d>1e-6){let q=mix(a,b,(step-carry)/d);out.push(q);d=dist(q,b);a=q;carry=0}
    carry+=d;
  }
  if(out.length===1||dist(out.at(-1),p.at(-1))>step*.3)out.push(p.at(-1));
  else out[out.length-1]=p.at(-1);
  return out;
}
function closest(q,a,b,dims=2){
  let dot=0,den=0;
  for(let i=0;i<dims;i++){dot+=(q[i]-a[i])*(b[i]-a[i]);den+=(b[i]-a[i])**2}
  const u=clamp(dot/Math.max(1e-8,den),0,1);
  const p=mix(a,b,u);
  let d=0;for(let i=0;i<dims;i++)d+=(q[i]-p[i])**2;
  return {p,dist:Math.sqrt(d)};
}
function crownStroke(p){
  const {w,h}=bounds(p),span=Math.max(w,h);
  if(Math.min(w,h)<10||w/h<.22||h/w<.12)return false;
  let area=0,length=0;
  for(let i=0;i<p.length;i++){
    const a=p[i],b=p[(i+1)%p.length];
    area+=a[0]*b[1]-b[0]*a[1];if(i+1<p.length)length+=dist(a,b);
  }
  const gap=dist(p[0],p.at(-1));
  return (gap<span*.49&&length>1.45*span&&Math.abs(area)>.35*w*h)
    || length>3.65*span || (length>2.25*span && Math.abs(area)>.72*w*h && gap<1.07*span);
}
function nearest(q,branches,dims=2){
  let best={dist:Infinity};
  for(const {id,points:p} of branches)for(let i=1;i<p.length;i++){
    const c=closest(q,p[i-1],p[i],dims);
    if(c.dist<best.dist)best={...c,id};
  }
  return best;
}
function parse(input){
  const {width=600,height=660,strokes}=input||{};
  if(!Array.isArray(strokes)||!strokes.length)throw Error('Draw a trunk or a crown first.');
  if(strokes.length>256||!(width>0&&height>0&&Number.isFinite(width+height)))throw Error('Use up to 256 strokes on a finite canvas.');
  let total=0,hash=2166136261;
  const marks=[];
  for(const s of strokes){
    const points=Array.isArray(s)?s:s.points;
    if(!Array.isArray(points)||(total+=points.length)>60000)throw Error('Too many input points. Simplify a few strokes.');
    const p=[];
    for(const a of points){
      if(!Array.isArray(a)||!Number.isFinite(a[0])||!Number.isFinite(a[1]))throw Error('Invalid pen coordinates.');
      const pt=[clamp(a[0]/width,0,1)*600,660-clamp(a[1]/height,0,1)*660];
      if(!p.length||dist(pt,p.at(-1))>1.15)p.push(pt);
    }
    if(p.length<2)continue;
    const b=bounds(p);
    if(Math.hypot(b.w,b.h)<5)continue;
    const canopy=s.kind==='canopy'||(s.kind!=='branch'&&crownStroke(p));
    const arclength=p.slice(1).reduce((s,v,j)=>s+dist(v,p[j]),0);
    const q=sample(p,Math.max(2,Math.max(b.w,b.h)/130,arclength/720));
    for(const [x,y] of q)hash=Math.imul(hash^(Math.round(x)+1024*Math.round(y)),16777619);
    marks.push({p:q,canopy});
  }
  if(!marks.length)throw Error('Draw a longer line for the trunk or a loop for the crown.');
  return {marks,seed:hash>>>0};
}
export function fitTree(input,{foliage='auto',seed}={}){
  const data=parse(input);
  let state=seed=(seed??data.seed)>>>0;
  const rand=()=>((state=(Math.imul(state,1664525)+1013904223)>>>0)/4294967296);
  const noise=()=>rand()*2-1;
  const {marks}=data;
  let paths=marks.filter(m=>!m.canopy).map(m=>m.p);
  const crowns=marks.filter(m=>m.canopy).map(m=>m.p);
  if(!paths.length){
    const m=bounds(crowns.flat()),base=m.b-Math.max(m.h*.45,m.w*.24,40);
    paths.push([[m.cx,base],[m.cx-.035*m.w,m.b],[m.cx,m.cy]]);
  }
  const leafy=foliage!=='bare';
  const all=bounds([...paths,...(leafy?crowns:[])].flat());
  const infer=leafy&&crowns.length===0;
  const scale=Math.min((infer?430:535)/Math.max(1,all.w),(infer?475:575)/Math.max(1,all.h));
  const tx=300-all.cx*scale,ty=330-all.cy*scale-(infer?32:0);
  for(const p of [...paths,...crowns])for(const q of p){q[0]=tx+q[0]*scale;q[1]=ty+q[1]*scale}
  const branches=[],clusters=[];
  function branch(points,parent=0){
    const id=branches.length+1;
    branches.push({id,parent,points});return id;
  }
  const base=paths.reduce((a,b)=>bounds(a).b<=bounds(b).b?a:b);
  paths.splice(paths.indexOf(base),1);
  if(base[0][1]>base.at(-1)[1])base.reverse();
  const rootR=clamp(6+all.h*scale*.014+Math.sqrt(paths.length)*.65,7,20);
  function trace(line,link){
    const length2d=line.slice(1).reduce((s,q,i)=>s+dist(q,line[i]),0);
    const p=sample(line,Math.max(10,length2d/160));
    // Preserve the drawn path and avoid transferring pointer jitter to tube normals.
    const smooth=p.map((v,i)=>i&&i+1<p.length?mix(v,mix(p[i-1],p[i+1],.5),.49):v);
    if(link){
      if(dist(smooth[0],link.p)>10)smooth.unshift(link.p.slice(0,2));
      else smooth[0]=link.p.slice(0,2);
    }
    let length=0;const lengths=smooth.map((q,i)=>length+=i?dist(q,smooth[i-1]):0);
    if(length<2)return;
    const r=link?Math.min(link.p[3]*.78,Math.max(1.7,Math.sqrt(length)*.57)):rootR;
    const z0=link?link.p[2]:0;
    const rise=link?noise()*Math.min(97,.47*length):noise()*Math.min(24,.1*length);
    const bend=noise()*Math.min(15,.11*length);
    const out=smooth.map(([x,y],i)=>{
      const f=lengths[i]/length;
      const rad=r*(1-.88*f)**.86*(i===0&&!link?1.23:1+.026*noise());
      return [x,y,z0+rise*f+bend*Math.sin(Math.PI*f),Math.max(.65,rad)];
    });
    branch(out,link?.id);
  }
  trace(base,null);
  if(!branches.length)throw Error('Try a longer trunk stroke.');
  // Grow the nearest connected stroke first, independent of drawing direction.
  // Cache the best join for each pending line so each pair is tested only once.
  const pending=paths.map(p=>({p,join:{dist:Infinity},reverse:false}));
  let scanned=0;
  while(pending.length){
    const fresh=branches.slice(scanned);scanned=branches.length;
    if(!fresh.length)scanned=0;
    for(const v of pending){
      for(const rev of [false,true]){
        const match=nearest(v.p[rev?v.p.length-1:0],fresh);
        if(match.dist<v.join.dist){v.join=match;v.reverse=rev}
      }
    }
    pending.sort((a,b)=>a.join.dist-b.join.dist);
    const v=pending.shift();trace(v.reverse?v.p.reverse():v.p,v.join);
  }
  const authored=branches.length;
  // Open strokes alone define the main tree. In auto mode infer small terminal crowns.
  if(infer){
    const tips=branches.map(b=>b.points.at(-1)).filter(q=>q[1]>branches[0].points[0][1]+12);
    for(const [x,y] of tips.slice(0,32)){
      const r=clamp(154/Math.sqrt(Math.max(1,tips.length))**.8,35,143);
      crowns.push(Array.from({length:17},(_,i)=>{
        const a=i*Math.PI/8;return [clamp(x+Math.cos(a)*r,15,585),clamp(y+Math.sin(a)*r*.82,46,644)];
      }));
    }
  }
  if(leafy){
    const boxes=crowns.map(bounds),area=boxes.reduce((s,b)=>s+b.w*b.h,0);
    function sprout(x,y,z,rx,ry,rz){
      const joint=nearest([x,y,z],branches,3);
      let parent=joint.id;
      if(joint.dist>8){
        const [a,b,c,w]=joint.p;
        const rad=clamp(Math.min(w*.73,Math.sqrt(joint.dist)*.29),.48,4.7);
        const mid=[a*.48+x*.52+noise()*Math.min(8,joint.dist*.12),b*.44+y*.56-3,c*.5+z*.5,rad*.64];
        parent=branch([[a,b,c,rad],mid,[x,y,z,.44]],joint.id);
      }
      clusters.push({id:10000+clusters.length,branch:parent,x,y,z,rx,ry,rz});
    }
    // Fill each freehand crown separately. Pack near and far sprays into a real volume.
    const drafts=[];
    for(let c=0;c<crowns.length;c++){
      const p=crowns[c],box=boxes[c],{w,h,cx,cy,l,b}=box;
      if(Math.min(w,h)<2)continue;
      const count=clamp(Math.round((area>0?w*h/area:1)*60),1,60);
      const step=Math.sqrt(w*h/count);
      const nx=clamp(Math.round(w/step),1,14),ny=clamp(Math.round(h/step),1,14);
      const group=[];
      const back=[];
      for(let j=0;j<ny;j++){
        // Scan the drawn contour at this height. A narrow tip must taper
        // in the side view too. Separate spans preserve forks and openings.
        const y0=b+(j+.5)*h/ny, cuts=[];
        for(let k=0;k<p.length;k++){
          const a=p[k],d=p[(k+1)%p.length];
          if((a[1]>y0)!==(d[1]>y0))cuts.push(a[0]+(y0-a[1])*(d[0]-a[0])/(d[1]-a[1]));
        }
        cuts.sort((a,b)=>a-b);
        for(let k=0;k+1<cuts.length;k+=2){
          const span=cuts[k+1]-cuts[k];
          if(span<2)continue;
          const n=Math.max(1,Math.round(span/(w/nx)));
          for(let i=0;i<n;i++){
            const x=cuts[k]+(i+.5+noise()*.12)*span/n,y=y0+noise()*.13*h/ny;
            const rx=clamp(span/n*(.78+noise()*.11),5,80),ry=clamp(h/ny*(.76+noise()*.11),6,77);
            const rz=clamp((rx+ry)*.53,7,74);
            const q=2*(x-cuts[k])/span-1;
            const depth=Math.min(.34*span,150)*Math.sqrt(Math.max(.12,1-q*q));
            group.push([x,y,depth>rz*.85?(.4+rand()*.38)*depth:noise()*.28*rz,rx,ry,rz]);
            if(depth>rz*.85)back.push([x+noise()*rx*.36,y+noise()*ry*.29,-(.41+rand()*.42)*depth,rx*.93,ry,rz]);
            if(depth>rz*1.5&&rand()<.66)back.push([x+noise()*rx*.26,y,noise()*.19*depth,rx*.9,ry*.92,rz]);
          }
        }
      }
      group.push(...back);
      if(!group.length)group.push([cx,cy,noise()*19,w*.48,h*.48,Math.min(w,h)*.45]);
      drafts.push(group);
    }
    // Round robin keeps separate hand-drawn crowns represented even at the mobile limit.
    for(let j=0;clusters.length<112;j++){
      let found=false;
      for(const group of drafts){
        const q=group[j];if(!q)continue;found=true;
        sprout(...q);if(clusters.length>=112)break;
      }
      if(!found)break;
    }
  }
  return {seed,branches,clusters,source:{branches:authored,crowns:leafy?crowns.length:0,inferredCrowns:infer,transform:[scale,tx,ty]}};
}
