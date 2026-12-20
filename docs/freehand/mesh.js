/**
 * Build a view-independent, indexed tree from tapered axes and crown envelopes.
 * The envelopes only place growing tips. Every visible blade is attached to
 * a curved shoot, and every shoot to a scaffold connected to the given wood.
 * Units match the input skeleton. Y points up, +Z faces the drawing camera.
 */
const {sin, cos, sqrt, PI} = Math;
const TAU = PI * 2;
const UP = [0, 1, 0];
const add = (a, b, s = 1) => [a[0]+s*b[0], a[1]+s*b[1], a[2]+s*b[2]];
const sub = (a, b) => add(a, b, -1);
const mul = (a, s) => [a[0]*s, a[1]*s, a[2]*s];
const lerp = (a, b, t) => add(a, sub(b, a), t);
const dot = (a, b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const cross = (a, b) => [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]];
const norm = a => sqrt(dot(a, a));
const unit = a => mul(a, 1 / (norm(a) || 1));
const clamp = x => Math.min(1, Math.max(0, x));
const lateral = a => unit(cross(Math.abs(a[1]) < .96 ? UP : [1,0,0], a));
const spin = (a, b, t) => add(mul(a, cos(t)), b, sin(t));

// Each object owns its random stream so editing one branch leaves its neighbors intact.
function random(seed, id) {
  let x = (seed ^ Math.imul(id, 0x9e3779b1)) >>> 0;
  return () => {
    x = (x + 0x6d2b79f5) >>> 0;
    let a = Math.imul(x ^ x >>> 15, 1 | x);
    a ^= a + Math.imul(a ^ a >>> 7, 61 | a);
    return ((a ^ a >>> 14) >>> 0) / 4294967296;
  };
}

function nearest(points, p) {
  let best = points[0], d = Infinity;
  for (let i = 1; i < points.length; ++i) {
    const a = points[i-1], b = points[i], v = sub(b, a);
    const t = clamp(dot(sub(p, a), v) / (dot(v, v) || 1));
    const q = add(a, v, t), h = sub(p, q);
    if (dot(h, h) < d) {
      d = dot(h, h);
      best = [...q, a[3] + t * (b[3] - a[3])];
    }
  }
  return best;
}

class Geometry {
  p = [];
  c = [];
  ix = [];
  ids = [];
  owner = 0;
  vertex(p, color, value = 1) {
    this.p.push(p[0], p[1], p[2]);
    for (let i=0; i<3; ++i) this.c.push(clamp(color[i]*value/255));
    return this.p.length / 3 - 1;
  }
  face(a, b, c) {
    this.ix.push(a, b, c);
    this.ids.push(this.owner);
  }

  // Parallel-transported rings avoid texture twists on nearly vertical axes.
  tube(path, sides, color, phase, rough) {
    const pts = [];
    for (const p of path) {
      if (!pts.length || norm(sub(pts.at(-1), p)) > .0001) pts.push(p);
    }
    if (pts.length < 2) return;
    let side, prev, tangent, distance = 0;
    for (let i=0; i<pts.length; ++i) {
      const p=pts[i], a=pts[i-1], b=pts[i+1];
      if (a) distance += norm(sub(p, a));
      const before=a && unit(sub(p,a)), after=b && unit(sub(b,p));
      let dir = a && b ? unit(add(before, after)) : before || after;
      if (norm(dir) < .1) dir = after;
      if (!side) side = lateral(dir);
      else {
        const axis = cross(tangent, dir), d = 1+dot(tangent, dir);
        const pivot = cross(axis, side);
        if (d > 1e-6) side = add(add(side,pivot),cross(axis,pivot),1/d);
        side = unit(add(side,dir,-dot(side,dir)));
      }
      tangent = dir;
      const ortho = cross(dir, side), start = this.p.length/3;
      for (let j=0; j<sides; ++j) {
        const t=TAU*j/sides, h=t+phase+.055*sin(distance*.046);
        const flute=.54*sin(3*h+distance*.018)+.29*sin(5*h)+.17*cos(7*h-distance*.033);
        const v=add(p, spin(side,ortho,t), p[3]*(1+rough*flute));
        this.vertex(v, color, .98+rough*(1.42*flute+.65*cos(8*h))+.035*sin(distance*.12+phase));
      }
      const cap = !i || !b ? this.vertex(p, color, .92) : -1;
      for (let j=0; j<sides; ++j) {
        const k=(j+1)%sides;
        if (i) {
          this.face(prev+j, prev+k, start+k);
          this.face(prev+j, start+k, start+j);
        } else this.face(cap, start+k, start+j);
        if (!b) this.face(cap, start+j, start+k);
      }
      prev=start;
    }
  }

  // Smooth normals computed from the actual bent surfaces. Leaf backs are
  // rendered double-sided instead of duplicating all the triangles.
  finish(woodIndexCount) {
    const positions = new Float32Array(this.p);
    const normals = new Float32Array(this.p.length);
    const indices = new Uint32Array(this.ix);
    for (let f=0; f<indices.length; f+=3) {
      const a=3*indices[f], b=3*indices[f+1], c=3*indices[f+2], p=positions;
      const x=p[b]-p[a], y=p[b+1]-p[a+1], z=p[b+2]-p[a+2];
      const u=p[c]-p[a], v=p[c+1]-p[a+1], w=p[c+2]-p[a+2];
      const nx=y*w-z*v, ny=z*u-x*w, nz=x*v-y*u;
      // Equal facet weights keep a long internode from dominating a short
      // collar or cap shared at the same ring.
      const inv=1/(sqrt(nx*nx+ny*ny+nz*nz)||1);
      for (let j=f; j<f+3; ++j) {
        const k=indices[j]*3;
        normals[k]+=nx*inv; normals[k+1]+=ny*inv; normals[k+2]+=nz*inv;
      }
    }
    for (let i=0; i<normals.length; i+=3) {
      const l=Math.hypot(normals[i],normals[i+1],normals[i+2]);
      if (!l) normals[i+1]=1;
      else { normals[i]/=l; normals[i+1]/=l; normals[i+2]/=l; }
    }
    return {positions, normals, colors: new Float32Array(this.c), indices,
      owners: new Int32Array(this.ids), woodIndexCount};
  }
}

function sidesFor(radius) {
  return radius>7 ? 16 : radius>3 ? 11 : radius>1.2 ? 7 : 5;
}

// Leave room for foliage when users supply many densely sampled polylines.
// Retain both endpoints on every axis and reconnect its children below.
function simplifyWood(branches, budget) {
  let base=0, detail=0;
  const plans=branches.map(({points})=>{
    const r=points[0][3], cost=2*sidesFor(r);
    let rings=1;
    for (let j=1; j<points.length; ++j) {
      rings+=Math.max(1,Math.ceil(norm(sub(points[j],points[j-1]))/(r>3 ? 14 : 26)));
    }
    base+=3*cost;
    detail+=Math.max(0,rings-2)*cost;
    return rings;
  });
  if (base+detail<=budget) return branches;
  const fraction=Math.max(0,budget-base)/Math.max(1,detail);
  return branches.map((b,i)=>{
    const p=b.points, n=Math.min(p.length,2+Math.floor((plans[i]-2)*fraction));
    const points=Array.from({length:n},(_,j)=>p[Math.round(j*(p.length-1)/(n-1))]);
    return {...b,points,compact:true};
  });
}

function branchMesh(g, branch, parent, rng) {
  const pts = branch.points;
  if (pts.length < 2) return;
  const path=[], r=pts[0][3], start=parent && nearest(parent.points, pts[0]);
  // Bury the proximal cut inside the parent and swell the exposed collar.
  const gap=start ? norm(sub(start,pts[0])) : 0;
  if (start && gap > start[3]) {
    path.push([...start.slice(0,3), Math.min(start[3]*.68, r*.84)]);
  }
  let distance=0;
  for (let i=0; i<pts.length; ++i) {
    const p=pts[i], a=pts[i-1] || p, step=norm(sub(p,a));
    const count=branch.compact ? 1 : Math.max(1,Math.ceil(step/(r>3 ? 14 : 26)));
    for (let j=1; j<=count; ++j) {
      const t=j/count, base=a[3]+(p[3]-a[3])*t;
      const d=distance+step*t;
      const collar=parent ? .16*Math.exp(-d/(r*1.65)) : .075*Math.exp(-d/(r*1.7));
      const radius=!i && start && !path.length ? Math.min(start[3]*.81,base*(1+collar)) : base*(1+collar);
      const point=!i && start && !path.length ? start.slice(0,3) : lerp(a,p,t);
      path.push([...point, radius]);
    }
    distance+=step;
  }
  g.tube(path, sidesFor(r), lerp([80,63,51],[133,115,91],.32+rng()*.46), TAU*rng(), .115);
}

// A pointed lamina with two asymmetric cross sections, a raised central
// rib and a drooping tip. Each half has independent width and fold.
function blade(g, base, dir, length, color, rng) {
  const a=lateral(dir), side=spin(a, cross(dir,a), (rng()-.5)*1.85);
  const up=cross(dir,side), width=length*(.157+.089*rng());
  const arch=length*(.065+rng()*.12), twist=(rng()-.5)*.7;
  const fold=width*(.18+.32*rng()), k=g.vertex(base,color,.66);
  for (let i=0; i<2; ++i) {
    const t=i ? .69 : .31, w=width*(i ? .79 : 1);
    const mid=add(add(base,dir,t*length),up,arch*(i ? .81 : .93));
    const axis=spin(side,up,twist*(t-.5));
    g.vertex(add(add(mid,axis,-w),up,-fold),color,i ? 1.01 : .84);
    g.vertex(mid,color,i ? 1.12 : 1.04);
    g.vertex(add(add(mid,axis,w*(.85+.3*rng())),up,-fold*.77),color,i ? .96 : .79);
  }
  g.vertex(add(add(base,dir,length),up,-.38*arch),color,1.07);
  g.face(k,k+1,k+2); g.face(k,k+2,k+3);
  for (let i=k+1; i<=k+2; ++i) {
    g.face(i,i+3,i+4); g.face(i,i+4,i+1);
  }
  g.face(k+4,k+7,k+5); g.face(k+5,k+7,k+6);
}

function foliage(g, c, parent, count, rng, tips) {
  const center=[c.x,c.y,c.z], radii=[c.rx,c.ry,c.rz];
  const radius=Math.cbrt(c.rx*c.ry*c.rz);
  const place=(d,r) => center.map((x,i)=>x+d[i]*r*radii[i]);
  const joint=parent ? nearest(parent.points,center) : center;
  const wood=[103,86,52], young=[105,110,49], width=radius*.025;
  const heart=add(center,UP,-.12*c.ry);
  const stem=add(lerp(joint,heart,.5),UP,-.06*norm(sub(heart,joint)));
  g.tube([[...joint.slice(0,3),width],[...stem,width*.81],[...heart,width*.7]],4,wood,0,0);
  const phase=TAU*rng(), hue=rng(), scaffold=[];
  const sphere=(i,n,offset) => {
    const y=(2*(i+.17+.66*rng())/n-1), r=sqrt(1-y*y);
    const t=offset+i*2.39996323+.53*(rng()-.5);
    return [r*cos(t),y,r*sin(t)];
  };
  const leaders=Math.ceil(count/3.7);
  for (let j=0; j<leaders; ++j) {
    const d=sphere(j,leaders,phase), p=place(d,.37+.12*rng());
    g.tube([[...heart,width*.65],[...p,width*.37]],3,wood,phase,0);
    scaffold.push({d,p});
  }
  for (let j=0; j<count; ++j) {
    const d=sphere(j,count,phase+1.4);
    let best=scaffold[0];
    for (const s of scaffold) if (dot(d,s.d)>dot(d,best.d)) best=s;
    const a=lerp(heart,best.p,.52+.48*rng()), tip=place(d,.68+.21*rng());
    const middle=add(lerp(a,tip,.5),UP,-(.02+.09*rng())*radius);
    g.tube([[...a,width*.37],[...middle,width*.28],[...tip,width*.1]],3,young,phase,0);
    const axis=unit(sub(tip,a)), left=lateral(axis), right=cross(axis,left);
    const start=TAU*rng(), freshness=.34*hue+.27*rng()+.16*d[1]+.16;
    const green=lerp([50,99,45],[145,181,58],clamp(freshness));
    const length=radius*(.35+.12*rng())*Math.pow(22/count,.27);
    for (let i=0; i<8; ++i) {
      const t=(i+.55+.42*rng())/8;
      const root=t<.5 ? lerp(a,middle,t*2) : lerp(middle,tip,t*2-1);
      const fan=spin(left,right,start+i*2.4+.61*rng());
      const dir=unit(add(add(fan,axis,.22+.66*t+.38*rng()), UP, .08+.46*rng()));
      const size=length*(.73+.45*rng())*(1-.26*t*t*t);
      const color=mul(green,.83+.22*rng()+.13*t);
      // Store the stream state as a separate seed so all woody triangles
      // stay in one contiguous index range, even inside foliage volumes.
      tips.push([g.owner, root, dir, size, color, (rng()*4294967296)>>>0]);
    }
  }
}

export function buildMesh(tree) {
  const axes=simplifyWood(tree.branches,tree.clusters.length ? 48000 : 110000);
  const g=new Geometry(), branches=new Map(axes.map(b=>[b.id,b])), tips=[];
  for (const b of axes) {
    g.owner=b.id;
    branchMesh(g,b,branches.get(b.parent),random(tree.seed,b.id));
  }
  // 64 blade triangles, 18 shoot triangles and a share of the scaffold
  // per spray. Distribute a fixed total across differently sized clusters.
  const weights=tree.clusters.map(c=>Math.pow(c.rx*c.ry*c.rz,.21));
  const total=weights.reduce((s,x)=>s+x,0);
  const quota=Math.max(0,(115000-g.ids.length-24*weights.length)/86-5*weights.length);
  tree.clusters.forEach((c,i)=>{
    g.owner=c.id;
    const count=Math.min(36,5+Math.round(quota*weights[i]/total));
    foliage(g,c,branches.get(c.branch),count,random(tree.seed,c.id),tips);
  });
  const woodIndexCount=g.ix.length;
  for (const [id,root,dir,size,color,seed] of tips) {
    g.owner=id;
    blade(g,root,dir,size,color,random(seed,id));
  }
  return g.finish(woodIndexCount);
}

/** GLB 2.0 with independent rough bark and double-sided foliage materials. */
export function exportGLB(mesh) {
  const {positions,normals,colors,indices,woodIndexCount}=mesh;
  if (!positions.length || !indices.length) throw new Error('The tree has no geometry.');
  const min=[Infinity,Infinity,Infinity], max=[-Infinity,-Infinity,-Infinity];
  for (let i=0; i<positions.length; ++i) {
    const k=i%3;
    min[k]=Math.min(min[k],positions[i]);
    max[k]=Math.max(max[k],positions[i]);
  }
  // COLOR_0 in glTF is linear. The public mesh API uses sRGB.
  const linear=colors.map(x => x<=.04045 ? x/12.92 : ((x+.055)/1.055)**2.4);
  const arrays=[positions,normals,linear,indices];
  let byteLength=0;
  const bufferViews=arrays.map((a,i)=>{
    const v={buffer:0,byteOffset:byteLength,byteLength:a.byteLength,target:i===3 ? 34963 : 34962};
    byteLength+=a.byteLength;
    return v;
  });
  const accessors=arrays.slice(0,3).map((a,i)=>({
    bufferView:i,componentType:5126,type:'VEC3',count:a.length/3
  }));
  Object.assign(accessors[0],{min,max});
  const primitives=[], materials=[];
  for (const [start,end,leaf] of [[0,woodIndexCount,false],[woodIndexCount,indices.length,true]]) {
    if (end<=start) continue;
    primitives.push({attributes:{POSITION:0,NORMAL:1,COLOR_0:2},indices:accessors.length,material:materials.length});
    accessors.push({bufferView:3,byteOffset:start*4,componentType:5125,type:'SCALAR',count:end-start});
    materials.push({name:leaf?'Leaves':'Wood',doubleSided:leaf,
      pbrMetallicRoughness:{metallicFactor:0,roughnessFactor:leaf ? .82 : .97}});
  }
  const doc={asset:{version:'2.0',generator:'SketchTree'},scene:0,scenes:[{nodes:[0]}],
    nodes:[{mesh:0,name:'SketchTree'}],meshes:[{primitives}],materials,
    buffers:[{byteLength}],bufferViews,accessors};
  const json=new TextEncoder().encode(JSON.stringify(doc)), size=(json.length+3)&~3;
  const bytes=new Uint8Array(28+size+byteLength), header=new DataView(bytes.buffer);
  const uint=(offset,value)=>header.setUint32(offset,value,true);
  uint(0,0x46546c67); uint(4,2); uint(8,bytes.length);
  uint(12,size); uint(16,0x4e4f534a);
  bytes.fill(32,20,20+size); bytes.set(json,20);
  uint(20+size,byteLength); uint(24+size,0x004e4942);
  arrays.forEach((a,i)=>bytes.set(new Uint8Array(a.buffer,a.byteOffset,a.byteLength),28+size+bufferViews[i].byteOffset));
  return bytes;
}
