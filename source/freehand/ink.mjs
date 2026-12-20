/**
 * Screen-space pen planner for a first-hit rendering of a freehand tree.
 * A stroke is one closed variable-width ribbon. No disconnected subpaths or
 * raster images are used in the exported drawing.
 */
const PI = Math.PI;
const clamp = (x, lo = 0, hi = 1) => Math.max(lo, Math.min(x, hi));
const dist = (a,b) => Math.hypot(a[0]-b[0], a[1]-b[1]);
const unit = (x,y) => { const n=Math.hypot(x,y)||1; return [x/n,y/n]; };
const fmt = x => String(Math.round(x*100)/100);
const end = p => p[p.length-1];
function randomGenerator(seed){
  let u = seed >>> 0;
  return () => {
    u = (u + 0x6d2b79f5) >>> 0;
    let v = Math.imul(u ^ (u >>> 15), 1 | u);
    v ^= v + Math.imul(v ^ (v >>> 7), 61 | v);
    return ((v ^ (v >>> 14)) >>> 0) / 4294967296;
  };
}

// Walk quadratic arcs through successive midpoints on each edge. On a sharp
// turn the bevel follows local pressure instead of extending a miter spike.
function ribbon(points) {
  const left=[], right=[];
  const xy=([x,y])=>fmt(x)+' '+fmt(y);
  const mid=(a,b)=>[(a[0]+b[0])*.5,(a[1]+b[1])*.5];
  for(let i=0; i<points.length; i++) {
    const [x,y,w]=points[i], p=points[Math.max(0,i-1)], q=points[Math.min(points.length-1,i+1)];
    const [tx,ty]=unit(q[0]-p[0],q[1]-p[1]);
    const pressure=.5*w*(.065+.935*Math.max(0,Math.sin(PI*i/(points.length-1)))**.46);
    left.push([x-ty*pressure,y+tx*pressure]);
    right.push([x+ty*pressure,y-tx*pressure]);
  }
  function edge(p){
    let d=xy(p[0]);
    for(let j=1;j<p.length-1;j++){
      d+='Q'+xy(p[j])+' '+xy(j===p.length-2?end(p):mid(p[j],p[j+1]));
    }
    return d;
  }
  return 'M'+edge(left)+'L'+edge(right.reverse())+'Z';
}

// Follow only true silhouette edges and discontinuities in *visible* depth.
// Each edge has solid material on its right. A fused fork has no seam.
function chains(group,field) {
  const {width:W,height:H,owner,depth}=field;
  const edges=[],starts=new Map(),incoming=new Set(),stride=W+1;
  const id=group.id,leaf=group.leaf;
  function add(a,b,i,j){
    const other=j<0?0:owner[j];
    if(other===id)return;
    const outside=!other;
    if(!outside){
      if(!leaf) {
        if(other>=10000 || group.relatives.has(other) || depth[i]-depth[j]<2)return;
      } else if(other>=10000 && depth[i]-depth[j]<1.1)return;
    }
    let k=a*2+(outside?1:0),l=b*2+(outside?1:0);
    const e={start:k,next:l,i,outside,seen:false};
    if(!starts.has(k))starts.set(k,[]);
    starts.get(k).push(e);
    edges.push(e);incoming.add(l);
  }
  for(const i of group.pixels){
    const y=Math.floor(i/W),x=i-y*W,a=y*stride+x;
    add(a,a+1,i,y?i-W:-1);
    add(a+1,a+1+stride,i,x+1<W?i+1:-1);
    add(a+1+stride,a+stride,i,y+1<H?i+W:-1);
    add(a+stride,a,i,x?i-1:-1);
  }
  const lines=[];
  function trace(e) {
    const outside=e.outside, line=[];
    while(e && !e.seen){
      e.seen=true;
      if(e.i!==end(line))line.push(e.i);
      e=starts.get(e.next)?.find(item=>!item.seen);
    }
    if(line.length>=(leaf?4:3))lines.push({line,outside});
  }
  for(const e of edges)if(!incoming.has(e.start))trace(e);
  for(const e of edges)if(!e.seen)trace(e);
  return lines;
}

export function planInk(tree,field,{budget=1000}={}) {
  const {width:W,height:H,owner,shade,depth}=field;
  if(!Number.isSafeInteger(budget)||budget<0)throw new Error('Invalid stroke budget');
  if(W!==600||H!==660||[owner,shade,depth].some(a=>a.length!==W*H))
    throw new Error('Expected a 600 × 660 first-hit field');
  const rand=randomGenerator(tree.seed), U=(a,b)=>a+(b-a)*rand();
  const xy=i=>[i%W+.5, Math.floor(i/W)+.5];
  const at=(x,y)=>x>=0&&y>=0&&x<W&&y<H?(y|0)*W+(x|0):-1;
  const groups=new Map(), events=[], layers=[];
  const target=new Float32Array(W*H), used=new Float32Array(W*H);
  function add(obj,leaf) {
    groups.set(obj.id,{id:obj.id,model:obj,leaf,pixels:[],mass:0,x:0,y:0,
      relatives:new Set(),queue:[]});
  }
  for(const b of tree.branches)add(b,false);
  for(const c of tree.clusters)add(c,true);
  for(const b of tree.branches){
    groups.get(b.id).relatives.add(b.parent);
    groups.get(b.parent)?.relatives.add(b.id);
  }
  let area=0,wood=0,weight=0;
  for(let i=0;i<owner.length;i++) {
    const g=groups.get(owner[i]);
    if(!g||!Number.isFinite(depth[i])||!Number.isFinite(shade[i]))continue;
    const x=i%W,y=(i/W)|0;
    g.pixels.push(i);g.x+=x+.5;g.y+=y+.5;
    // Additional darks occur behind a nearer object, never on the sky.
    let contact=0;
    if(g.leaf){
      for(const j of [x>3?i-4:-1,x<W-4?i+4:-1,i-4*W,i+4*W])
        if(owner[j]>=10000&&owner[j]!==g.id)contact=Math.max(contact,clamp((depth[j]-depth[i]-1)/15));
    }
    const s=clamp(shade[i]);
    target[i]=clamp(g.leaf?.018+.52*s**1.6+.13*contact:.07+.57*s**1.35);
    area++;wood+=!g.leaf;weight+=target[i];
  }
  const visible=[...groups.values()].filter(g=>g.pixels.length);
  for(const g of visible){g.x/=g.pixels.length;g.y/=g.pixels.length}
  const count=budget||Math.max(12,Math.round(weight/6.4+area/95));
  const economy=clamp(Math.sqrt(Math.max(1,area)/(count*114)),.54,2.9);
  const bare=wood===area;
  const outlineMax=Math.min(count,Math.max(1,Math.round(count*(
    bare?.32:count<=130?.43:count<=550?.26:count<=1100?.20:.14))));
  const cursor=[300,H];
  let estimates=0, painted=0;

  // Local feedback approximates fractional pen coverage by depositing line
  // width × opacity along the path. Kernel support is restricted to the same
  // visible surface, so a foreground mark cannot satisfy a rear shadow.
  function deposit(g,points,a) {
    const radius=g.leaf?clamp(5.8*economy,3.5,12):3.6;
    for(let j=1;j<points.length;j++){
      const p=points[j-1],q=points[j],length=dist(p,q);
      const steps=Math.max(1,Math.ceil(length/(radius*.72)));
      const mass=.5*(q[2]+p[2])*a*length/steps;
      const alpha=mass*2/(PI*radius**2);
      for(let h=0;h<steps;h++){
        const t=(h+.5)/steps,x=p[0]+(q[0]-p[0])*t,y=p[1]+(q[1]-p[1])*t;
        for(let k=Math.max(0,Math.floor(y-radius));k<=Math.min(H-1,y+radius);k++){
          const dy=(k+.5-y)**2;
          for(let m=Math.max(0,Math.floor(x-radius));m<=Math.min(W-1,x+radius);m++){
            const i=k*W+m;
            if(owner[i]!==g.id)continue;
            const r2=((m+.5-x)**2+dy)/(radius*radius);
            if(r2<1)used[i]=Math.min(1,used[i]+alpha*(1-r2));
          }
        }
      }
    }
  }
  function issue(layer,g,mark) {
    const {points,pixel}=mark;
    if(events.length>=count||owner[pixel]!==g.id||points.length<3)return;
    if(dist(cursor,end(points))<dist(cursor,points[0]))points.reverse();
    const [x,y]=xy(pixel),a=Math.round(1000*clamp(mark.a,.045,.98))/1000;
    events.push({layer,d:ribbon(points),a,owner:g.id,x,y});
    cursor[0]=end(points)[0];cursor[1]=end(points)[1];
    deposit(g,points,a);painted++;
  }
  function stage(id,fn){
    const start=events.length;fn();
    layers.push({id,start,end:events.length,drawStart:start,drawEnd:events.length});
  }
  function nearest(list,point) {
    let index=0,score=Infinity;
    for(let j=0;j<list.length;j++){
      const next=point(list[j]);
      if(next<score){score=next;index=j}
    }
    return list.splice(index,1)[0];
  }
  // Cluster packet selection is based on the current pen position in the
  // drawing. Finish this packet before switching to another projected owner.
  function travel(active,draw){
    while(active.length){
      const g=nearest(active,g=>dist(cursor,[g.x,g.y]));
      draw(g);
    }
  }
  function branchAxis(g,x,y) {
    const q=g.model.points;
    let best=Infinity,axis=[0,-1,1];
    for(let i=1;i<q.length;i++){
      const [a,b,,r]=q[i-1], [u,v,,s]=q[i];
      const dx=u-a,dy=b-v,X=x-a,Y=y-(H-b);
      const l2=dx*dx+dy*dy;
      if(l2<.01)continue;
      const t=clamp((X*dx+Y*dy)/l2),err=(X-dx*t)**2+(Y-dy*t)**2;
      if(err<best){axis=[...unit(dx,dy),Math.max(.35,r+t*(s-r))];best=err}
    }
    return axis;
  }

  // At the silhouette scale a spray of blades reads as one broken mass.
  // A summed-area filter lets the pen span small gaps in foliage, while the
  // unfiltered field still decides anchor ownership and wood visibility.
  const cover=new Float32Array(W*H), foliageShade=new Float32Array(W*H);
  function crown(){
    const stride=W+1, radius=clamp(Math.round(4.8*economy),4,9);
    const area=new Int32Array(stride*(H+1)), tone=new Float32Array(area.length);
    const pixels=[],mask=new Uint16Array(W*H);
    for(let y=0;y<H;y++){
      let n=0,s=0;
      for(let x=0;x<W;x++){
        const i=y*W+x,j=(y+1)*stride+x+1;
        if(owner[i]>=10000){n++;s+=shade[i]}
        area[j]=n+area[j-stride];tone[j]=s+tone[j-stride];
      }
    }
    for(let y=0;y<H;y++)for(let x=0;x<W;x++){
      const i=y*W+x;
      const l=Math.max(0,x-radius),r=Math.min(W,x+radius+1);
      const t=Math.max(0,y-radius)*stride,b=Math.min(H,y+radius+1)*stride;
      const sum=a=>a[b+r]-a[b+l]-a[t+r]+a[t+l];
      const n=sum(area);
      cover[i]=n/(2*radius+1)**2;
      foliageShade[i]=n?clamp(sum(tone)/n):0;
      if(cover[i]>.32){mask[i]=10000;pixels.push(i)}
    }
    return chains({id:10000,leaf:true,pixels},{width:W,height:H,owner:mask,depth});
  }
  function nearestHit(i) {
    if(owner[i]>=10000)return i;
    const x=i%W,y=(i/W)|0;
    for(let d=1;d<11;d++){
      for(let m=-d;m<=d;m++)for(const [dx,dy] of [[m,-d],[m,d],[-d,m],[d,m]]){
        const j=at(x+dx,y+dy);
        if(owner[j]>=10000)return j;
      }
    }
  }

  function edgeMark(g,line,outside,anchor){
    const p=[],step=g.leaf?U(1.7,2.6)*Math.sqrt(economy):1;
    let s=0;
    for(let i=0;i<line.length-1;) {
      const j=Math.min(line.length-1,i+Math.max(1,Math.round(step*U(.65,1.42))));
      const [x,y]=xy(line[i]), [u,v]=xy(line[j]);
      const [tx,ty]=unit(u-x,v-y);
      const dark=g.leaf?foliageShade[line[i]]:clamp(shade[line[i]]);
      s+=dark;
      if(g.leaf){
        // Irregular leaf fingers projecting from the visible edge. Width drops
        // sharply at the return, leaving open white cuts between clusters.
        const w=(.23+dark*1.28)*economy**.85*U(.42,1.84);
        const length=dist([x,y],[u,v]);
        const tip=U(.2,1.1)*(outside?4.3:3.4)*Math.sqrt(economy);
        const reach=rand()<.19?-tip*.55:tip;
        const offset=U(-.25,.81)*length;
        p.push([x,y,w*.65],
               [x+tx*offset*.54+ty*reach*.8,y+ty*offset*.54-tx*reach*.8,w*1.25],
               [x+tx*offset+ty*reach,y+ty*offset-tx*reach,.05],
               [u-ty*tip*.25,v+tx*tip*.25,w*U(.16,.85)]);
      } else {
        // Trace the visible union, never two complete tubes at a fork.
        const width=(.66+dark*.81)*U(.81,1.24);
        p.push([x+U(-.13,.13),y+U(-.13,.13),width]);
      }
      if(j===line.length-1)p.push([u,v,.16]);
      i=j;
    }
    const mean=s/Math.max(1,g.leaf?(p.length-1)/4:p.length-1);
    return {pixel:anchor,points:p,a:g.leaf?.36+.66*mean:.64+.28*mean};
  }

  stage('outline',()=>{
    const candidates=[];
    function split(line,outside,step,factor,merged=false){
      const pieces=Math.max(1,Math.round(line.length/step));
      for(let j=0;j<pieces;j++){
        const a=Math.floor(j*line.length/pieces),b=Math.floor((j+1)*line.length/pieces);
        const section=line.slice(a,b);
        const anchor=section[section.length>>1];
        const q=merged?nearestHit(anchor):anchor;
        if(q==null)continue;
        const g=groups.get(owner[q]);if(!g)continue;
        const rank=section.length*factor*(g.leaf?1:g.model.parent?1.4:2.5)*
          (.75+.46*shade[q])*U(.88,1.07);
        candidates.push({rank,g,section,outside,anchor:q});
      }
    }
    if(!bare){
      const paths=crown().filter(q=>q.line.length>Math.max(11,12*economy));
      const perimeter=paths.reduce((sum,q)=>sum+q.line.length,0);
      const cut=clamp(perimeter/(outlineMax*.74),19,270);
      for(const q of paths)split(q.line,true,cut,4,true);
    }
    for(const g of visible) {
      for(const {line,outside} of chains(g,field)){
        if(!g.leaf)split(line,outside,clamp(5400/outlineMax,42,260),outside?3:1);
        else if(line.length>7)split(line,false,31,.64);
      }
    }
    candidates.sort((a,b)=>b.rank-a.rank);
    for(const {g,section,outside,anchor} of candidates.slice(0,outlineMax)){
      const mark=edgeMark(g,section,outside,anchor);
      if(mark.points.length>2)g.queue.push(mark);
    }
    for(const leafy of [false,true])travel(visible.filter(g=>g.leaf===leafy&&g.queue.length),g=>{
      while(g.queue.length)issue('outline',g,nearest(g.queue,m=>Math.min(dist(cursor,m.points[0]),dist(cursor,end(m.points)))));
    });
  });

  // Clip a gesture to one contiguous run on the owner's projected surface.
  // A one-pixel foreground twig or leaf must break a stroke behind it.
  function allowed(g,a,b) {
    const n=Math.max(1,Math.ceil(dist(a,b)*1.6));
    for(let i=1;i<=n;i++){
      const k=at(a[0]+(b[0]-a[0])*i/n,a[1]+(b[1]-a[1])*i/n);
      if(owner[k]!==g.id)return false;
    }
    return true;
  }
  function grain(g,pixel,broad){
    const [x,y]=xy(pixel),dark=clamp(shade[pixel]);
    const [tx,ty,r]=branchAxis(g,x,y);
    const length=U(.72,1.46)*(broad?Math.min(60,10+r*5):Math.min(24,4+r*1.35));
    const width=Math.min(r*.65,(broad?2.8:1.08)*U(.56,1.34)*(.46+.96*dark));
    const phase=U(0,PI*2),tilt=U(-.14,.14);
    function side(sign){
      const pts=[];let prev=[x,y];
      for(let l=.95;l<length;++l){
        const k=sign*l;
        const grain=Math.min(1,r*.25)*(.34*(Math.sin(k*.36+phase)-Math.sin(phase))+U(-.14,.14));
        const d=grain+tilt*k;
        const q=[x+tx*k-ty*d,y+ty*k+tx*d,width*U(.59,1.3)];
        if(!allowed(g,prev,q))break;
        pts.push(q);prev=q;
      }
      return pts;
    }
    const points=side(-1).reverse().concat([[x,y,width]],side(1));
    if(points.length<4)return;
    return {pixel,points,a:(broad?.26:.47)+.42*dark};
  }
  function foliage(g,pixel,broad){
    const [x,y]=xy(pixel), model=g.model;
    const dark=clamp(.56*shade[pixel]+.44*foliageShade[pixel]),r=clamp(Math.sqrt(model.rx*model.ry),5,65);
    // A sweep turns around the local foliation and bends back in short
    // tapered arcs. A sprig and a shadow scumble have different cadences.
    const radial=clamp((x-model.x)/Math.max(2,model.rx),-1,1);
    const angle=radial*.47+(broad?U(-.66,.66):U(-1.27,1.27));
    const tx=Math.cos(angle),ty=Math.sin(angle);
    const span=Math.min(r*.8,(broad?17:6.8)*economy)*U(.64,1.25);
    const height=Math.min(.37*r,(broad?5.6:3.2)*Math.sqrt(economy))*U(.58,1.23);
    const base=(broad?2.03:1.17)*economy**.49*(.13+dark**1.5*1.95)*U(.55,1.43);
    function fits(q){
      const k=at(q[0],q[1]);
      if(k<0||cover[k]<.25||(owner[k]>0&&owner[k]<10000))return false;
      if(owner[k]>=10000 && owner[k]!==g.id && Math.abs(depth[k]-depth[pixel])>r*.8)return false;
      return Math.hypot((q[0]-x)/model.rx,(q[1]-y)/model.ry)<.95;
    }
    const bow=U(-.45,.45),lean=U(-.78,.78);
    const pace=U(.78,1.3)*(broad?2.32:1.78)*Math.sqrt(economy);
    function side(sign){
      const pts=[];let prev=[x,y],s=sign;
      for(let t=pace*.55;t<=span+pace*.35;t+=pace*U(.55,1.4)){
        const d=sign*t;
        const h=height*U(.14,1.32)*(.5+.5*clamp(1-t/span))*s;
        const f=bow*d*d/span;
        const u=tx*d-ty*f,v=ty*d+tx*f;
        const q=[x+u+h*(-ty+tx*lean),y+v+h*(tx+ty*lean),base*.06];
        if(!fits(q)){
          q[0]=x+u;q[1]=y+v;
          if(!fits(q))break;
        }
        const dx=q[0]-prev[0], dy=q[1]-prev[1],k=U(-.31,.31);
        let belly=[prev[0]+.43*dx-k*dy,prev[1]+.43*dy+k*dx,base*U(.61,1.57)];
        if(!fits(belly))
          belly=[prev[0]+.43*dx,prev[1]+.43*dy,base];
        pts.push(belly,[.09*prev[0]+.91*q[0],.09*prev[1]+.91*q[1],base*.16],q);
        prev=q;if(rand()<.69)s=-s;
      }
      return pts;
    }
    const points=side(-1).reverse().concat([[x,y,base*.65]],side(1));
    if(points.length<4)return;
    return {pixel,points,a:clamp((broad?.27:.45)+dark*.55)*U(.78,1.06)};
  }

  function shadePass(layer,quota) {
    if(quota<=0)return;
    const broad=layer==='tone';
    const groupsToDraw=[];
    for(const g of visible){
      g.mass=0;g.n=0;
      for(const i of g.pixels)g.mass+=Math.max(0,target[i]-used[i]);
      if(g.mass>.08)groupsToDraw.push(g);
    }
    // A diminishing-return apportionment keeps the most poorly matched
    // tonal masses at the head of the queue, even under very small caps.
    for(let j=0;j<quota;j++){
      let best=null,score=0;
      for(const g of groupsToDraw){
        const value=g.mass**.87*(g.leaf?1:count<160?3.2:1.6)/(g.n+.64);
        if(value>score){score=value;best=g}
      }
      if(!best)break;
      best.n++;
    }
    travel(groupsToDraw.filter(g=>g.n>0),g=>{
      for(let j=0;j<g.n;j++){
        let mark=null;
        for(let attempt=0;attempt<5&&!mark;attempt++){
          let pick=-1,score=0;
          for(let i=0;i<26;i++){
            const k=g.pixels[(rand()*g.pixels.length)|0];
            const gap=target[k]-used[k];
            if(gap<=.005)continue;
            const near=1/(1+dist(xy(k),cursor)/26);
            const s=gap*(.49+.78*near)*U(.75,1.28);
            if(s>score){score=s;pick=k}
          }
          estimates++;
          if(pick<0)break;
          mark=g.leaf?foliage(g,pick,broad):grain(g,pick,broad);
          if(!mark)used[pick]=1;
        }
        if(!mark)break;
        issue(layer,g,mark);
      }
    });
  }
  if(!events.length&&visible.length){
    const g=visible.reduce((a,b)=>a.pixels.length>b.pixels.length?a:b);
    const pixel=g.pixels[g.pixels.length>>1],[x,y]=xy(pixel);
    issue('outline',g,{pixel,points:[[x-.34,y+.25,.09],[x,y,.78],[x+.34,y-.25,.09]],a:.8});
    layers[0].end=layers[0].drawEnd=events.length;
  }
  stage('tone',()=>shadePass('tone',Math.round((count-events.length)*.43)));
  stage('detail',()=>shadePass('detail',count-events.length));
  return {events,layers,draws:events.length,budget,width:W,height:H,feedback:{estimates,painted}};
}

export function exportSVG(plan) {
  const paths=plan.events.map(e=>'<path data-layer="'+e.layer+'" data-owner="'+e.owner+
    '" data-world="'+(e.world?.map(n=>n.toFixed(4)).join(' ')??'')+'" opacity="'+e.a+'" d="'+e.d+'"/>');
  return '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1320" viewBox="0 0 600 660" fill="black">\n'+
    '<title>SketchTree · Freehand tree</title>\n'+paths.join('\n')+'\n</svg>';
}
