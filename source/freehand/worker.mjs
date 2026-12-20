// Worker state stays private to the active page. No drawing data leaves the device.
import {runAgent,project,exportGLB,lights} from './agent.mjs';
let mesh,illumination;
self.onmessage=({data})=>{
  const {id,op}=data;
  try{
    if(op==='build'){
      const {input,options}=data;
      const result=runAgent(input,options,stage=>postMessage({id,op:'stage',stage}));
      const {tree,field,checks,plan}=result;
      mesh=result.mesh;
      illumination=lights[options.light];
      const {width,height,rgba,owner,depth,shade}=field;
      const heightMap=new Uint8ClampedArray(rgba.length).fill(255);
      const lightMap=new Uint8ClampedArray(rgba.length).fill(255);
      let lo=Infinity,hi=-Infinity;
      for(let i=0;i<owner.length;i++)if(owner[i]){lo=Math.min(lo,depth[i]);hi=Math.max(hi,depth[i])}
      for(let i=0;i<owner.length;i++)if(owner[i]){
        const t=(depth[i]-lo)/Math.max(1e-7,hi-lo),s=246-199*shade[i];
        const j=i*4;
        heightMap[j]=32+202*t;
        heightMap[j+1]=66+149*t;
        heightMap[j+2]=89+52*t;
        lightMap[j]=lightMap[j+1]=lightMap[j+2]=s;
      }
      const meta={...tree.source,clusters:tree.clusters.length,triangles:mesh.indices.length/3,anchors:checks.anchors};
      const glb=exportGLB(mesh);
      postMessage({id,op:'built',meta,glb,plan,width,height,rgba,lightMap,heightMap},
        [glb.buffer,rgba.buffer,lightMap.buffer,heightMap.buffer]);
    }else if(op==='turn'&&mesh){
      const {yaw,pitch,fast,view}=data;
      const {rgba,width,height}=project(mesh,{yaw,pitch,light:illumination,fast,
        zoom:1-.105*Math.abs(Math.sin(pitch)),width:fast?380:790,height:fast?418:869});
      postMessage({op:'turned',id,view,rgba,width,height},[rgba.buffer]);
    }
  }catch(err){postMessage({op:'error',id,message:err.message||'Could not build the tree.'})}
};
