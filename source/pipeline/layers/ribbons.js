function partialStroke(d,f){
 const n=d.match(/-?[\d.]+/g).map(Number),linear=!d.includes("Q")
 let L=[],R=[]
 if(linear){
   L=[n.slice(0,2),n.slice(2,4)]
   R=[n.slice(6,8),n.slice(4,6)]
   L.splice(1,0,mix(L[0],L[1],.5)); R.splice(1,0,mix(R[0],R[1],.5))
 }else{
   for(let j=0;j<n.length/2;j+=2)L.push([n[j],n[j+1]])
   for(let j=n.length-2;j>=n.length/2;j-=2)R.push([n[j],n[j+1]])
 }
 function mix(a,b,t){return [a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t]}
 function q(p,i,t){return mix(mix(p[i],p[i+1],t),mix(p[i+1],p[i+2],t),t)}
 function c(i,t){return mix(q(L,i,t),q(R,i,t),.5)}
 function quad(a,b){return 'Q'+a+' '+b}
 let table=[0],p=c(0,0)
 for(let i=0;i<L.length-2;i+=2)for(let j=1;j<=6;j++){
   let b=c(i,j/6)
   table.push(table[table.length-1]+Math.hypot(b[0]-p[0],b[1]-p[1]));p=b
 }
 let target=Math.min(1,Math.max(0,f))*table[table.length-1],k=0
 while(k<table.length-2&&table[k+1]<target)k++
 let i=Math.floor(k/6)*2,t=(k%6+(target-table[k])/(table[k+1]-table[k]||1))/6
 let str='M'+L[0]
 for(let j=0;j<i;j+=2)str+=quad(L[j+1],L[j+2])
 str+=quad(mix(L[i],L[i+1],t),q(L,i,t))+'L'+q(R,i,t)+quad(mix(R[i],R[i+1],t),R[i])
 for(let j=i-2;j>=0;j-=2)str+=quad(R[j+1],R[j])
 return {d:str+'Z',pos:c(i,t)}
}



function erasePlan(d){
 // Partition target strokes by their exact sets of erasers. Each cropped
 // transparent buffer receives only the masks assigned to those strokes.
 const ids=new Map(),sets=new Map(),lookup=new Map(),byErase=(d.erasures||[]).map(()=>[]);
 for (const [k,e] of (d.erasures||[]).entries()) {
  e.path=new Path2D(e.d);
  for (const n of e.targets){if(!ids.has(n))ids.set(n,[]);ids.get(n).push(k)}
 }
 for (const [i,keys] of ids){
  const sig=keys.join(',');
  if(!sets.has(sig)){
   const g={i:sets.size,x:600,y:660,x1:0,y1:0};
   sets.set(sig,g);
   for(const k of keys)byErase[k].push(g.i);
  }
  lookup.set(i,sets.get(sig));
 }
 for (const r of d.after){
  const g=lookup.get(r[5]);if(!g)continue;
  const v=r[6].match(/-?[\d.]+/g).map(Number);
  for(let j=0;j<v.length;j+=2){
   g.x=Math.min(g.x,Math.floor(v[j])-1);g.y=Math.min(g.y,Math.floor(v[j+1])-1);
   g.x1=Math.max(g.x1,Math.ceil(v[j])+1);g.y1=Math.max(g.y1,Math.ceil(v[j+1])+1);
  }
 }
 return {lookup,sets:[...sets.values()],byErase}
}
