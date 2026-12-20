import {fitTree} from './fit.mjs';
import {buildMesh,exportGLB} from './mesh.mjs';
import {project} from './project.mjs';
import {planInk,exportSVG} from './ink.mjs';
export {fitTree,buildMesh,exportGLB,project,planInk,exportSVG};
export const lights={left:[-.66,.72,.46],overhead:[0,.9,.48],right:[.66,.72,.46]};
// Frame the complete geometry once, including tips extending beyond the user's outline.
// The exported GLB, depth buffer and pen planner all use this same coordinate system.
function frame(tree,mesh){
  const p=mesh.positions,lo=[Infinity,Infinity,Infinity],hi=lo.map(v=>-v);
  for(let i=0;i<p.length;i++){
    const k=i%3;
    lo[k]=Math.min(lo[k],p[i]); hi[k]=Math.max(hi[k],p[i]);
  }
  const mid=lo.map((v,k)=>(v+hi[k])/2);
  const s=Math.min(550/(hi[0]-lo[0]),598/(hi[1]-lo[1]),515/(hi[2]-lo[2]));
  if(!Number.isFinite(s)||s<=0)throw Error('Could not fit this drawing. Please try longer branches.');
  const offset=[300,330,0].map((v,k)=>v-s*mid[k]);
  for(let j=0;j<p.length;j++)p[j]=s*p[j]+offset[j%3];
  for(const b of tree.branches)for(const q of b.points){
    for(let j=0;j<3;j++)q[j]=s*q[j]+offset[j];
    q[3]*=s;
  }
  for(const c of tree.clusters){
    c.x=c.x*s+offset[0]; c.y=c.y*s+offset[1]; c.z=c.z*s+offset[2];
    c.rx*=s; c.ry*=s; c.rz*=s;
  }
  const [a,b,c]=tree.source.transform;
  tree.source.transform=[a*s,b*s+offset[0],c*s+offset[1]];
}
// Map a folded leaf's fine-scale lighting into broader, readable canopy masses.
// Blend surface orientation and depth with the actual cast-shadow field. The
// chosen world light controls the bright side of both the crown and each spray.
function crownTone(tree,field,light){
  if(!tree.clusters.length)return;
  const {owner,depth,shade,width:w,height:h}=field;
  const near=tree.clusters;
  const x0=Math.min(...near.map(c=>c.x-c.rx)),x1=Math.max(...near.map(c=>c.x+c.rx));
  const y0=Math.min(...near.map(c=>c.y-c.ry)),y1=Math.max(...near.map(c=>c.y+c.ry));
  const z0=Math.min(...near.map(c=>c.z-c.rz)),z1=Math.max(...near.map(c=>c.z+c.rz));
  const [lx,ly,lz]=light.map(v=>v/Math.hypot(...light));
  for(let i=0;i<owner.length;i++){
    if(owner[i]<10000)continue;
    const c=near[owner[i]-10000],x=i%w+.5,y=h-Math.floor(i/w)-.5,z=depth[i];
    const nx=(x-c.x)/c.rx,ny=(y-c.y)/c.ry,nz=(z-c.z)/c.rz;
    const incident=(nx*lx+ny*ly+nz*lz)/Math.max(.3,Math.hypot(nx,ny,nz));
    const broad=lx*((x-x0)/(x1-x0)-.5)+ly*((y-y0)/(y1-y0)-.5)+lz*((z-z0)/(z1-z0)-.5);
    shade[i]=Math.max(.035,Math.min(.97,.53*shade[i]+.25-.29*incident-.41*broad));
  }
}
export function verify(tree,field,plan){
  const objects=new Set([...tree.branches,...tree.clusters].map(item=>item.id));
  if(!plan.events.length||plan.draws!==plan.events.length||plan.budget&&plan.draws>plan.budget)
    throw Error('No valid drawing within the stroke limit.');
  let start=0;
  for(const id of ['outline','tone','detail']){
    const layer=plan.layers.find(e=>e.id===id);
    if(!layer||layer.start!==start||layer.end<start)throw Error('Invalid layer order.');
    for(const e of plan.events.slice(start,layer.end)){
      const k=Math.floor(e.y)*field.width+Math.floor(e.x);
      if(!objects.has(e.owner)||e.owner!==field.owner[k]||!Number.isFinite(field.depth[k]))
        throw Error('Stroke anchor missed its visible surface.');
      if(e.layer!==id||!(e.a>0&&e.a<=1)||!/^M[0-9Q. L-]+Z$/.test(e.d))
        throw Error('Invalid vector stroke.');
      // Retain the shared first-hit position, in the mesh coordinate system.
      e.world=[e.x,field.height-e.y,field.depth[k]];
    }
    start=layer.end;
  }
  if(start!==plan.draws)throw Error('Unassigned strokes.');
  return {anchors:start,objects:objects.size};
}
export function runAgent(input,opts={},onStage=()=>{}){
  const {budget=1000,light='left',foliage=input?.foliage??'auto'}=opts;
  if(!Object.hasOwn(lights,light)||!['auto','bare'].includes(foliage))throw Error('Choose a supported light and foliage setting.');
  if(!Number.isInteger(budget)||budget<0||budget>20000)throw Error('Use a stroke limit of 1 to 20,000, or 0 for unlimited.');
  onStage('fit');
  const tree=fitTree(input,{foliage,seed:opts.seed});
  onStage('mesh');
  const mesh=buildMesh(tree);
  frame(tree,mesh);
  onStage('light');
  const field=project(mesh,{light:lights[light]});
  crownTone(tree,field,lights[light]);
  onStage('plan');
  const plan=planInk(tree,field,{budget});
  onStage('verify');
  const checks=verify(tree,field,plan);
  return {tree,mesh,field,plan,checks};
}
