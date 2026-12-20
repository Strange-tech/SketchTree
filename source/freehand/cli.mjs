#!/usr/bin/env node
import fs from 'node:fs/promises';
import path from 'node:path';
import {samples} from './samples.mjs';
import {runAgent,exportGLB,exportSVG} from './agent.mjs';
const [input,out,limit='1000',light='left',foliage]=process.argv.slice(2);
if(!input||!out||input==='--help'){
  console.log('node cli.mjs <drawing.json|oak|pine|fork> <output directory> [100|500|1000|unlimited] [left|right|overhead] [auto|bare]');
  process.exit(input==='--help'?0:1);
}
const sketch=Object.hasOwn(samples,input)?samples[input]:JSON.parse(await fs.readFile(input,'utf8'));
const result=runAgent(sketch,{budget:limit==='unlimited'?0:Number(limit),light,foliage});
const {tree,mesh,plan,checks}=result;
await fs.mkdir(out,{recursive:true});
const artifacts={'tree.glb':exportGLB(mesh),'sketch.svg':exportSVG(plan),'strokes.json':JSON.stringify(plan),
  'tree.json':JSON.stringify(tree),'input.json':JSON.stringify(sketch)};
await Promise.all(Object.entries(artifacts).map(([file,bytes])=>fs.writeFile(path.join(out,file),bytes)));
console.log({branches:tree.branches.length,clusters:tree.clusters.length,triangles:mesh.indices.length/3,checks,layers:plan.layers.map(l=>l.end),feedback:plan.feedback});
