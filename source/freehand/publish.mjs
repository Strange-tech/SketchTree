// Refresh the GitHub Pages copy from this project without exposing CLI/test files.
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const source=new URL('./',import.meta.url);
const dest=process.argv[2]?pathToFileURL(resolve(process.argv[2])+'/'):new URL('../../docs/freehand/',source);
const names=['agent.mjs','fit.mjs','mesh.mjs','project.mjs','ink.mjs','samples.mjs','worker.mjs','studio.mjs','index.html','studio.css'];
await mkdir(dest,{recursive:true});
// Some static servers advertise .mjs as text/plain, which browsers reject.
await Promise.all(names.map(async name=>{
  const data=await readFile(new URL(name,source),'utf8');
  await writeFile(new URL(name.replace('.mjs','.js'),dest),data.replaceAll('.mjs','.js').trimEnd()+'\n');
}));
