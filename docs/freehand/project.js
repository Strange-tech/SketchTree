// Orthographic CPU renderer shared by browser and Node. All camera rotations
// are in radians, and the light points toward the source in world coordinates.
const saturate = x => x < 0 ? 0 : x > 1 ? 1 : x;

// Vertices use pixel coordinates, but depth stays in the mesh's world units.
// Both passes include back faces: a leaf can be a single sheet of triangles.
// Only the visible pass keeps barycentrics for deferred material evaluation.
function raster(xyz, mesh, w, h, depth, face, uBuffer, vBuffer) {
  const {indices, owners} = mesh;
  for (let i = 0, t = 0; i < indices.length; i += 3, t++) {
    if (!owners[t]) continue;
    const a = indices[i] * 3, b = indices[i + 1] * 3, c = indices[i + 2] * 3;
    const ax = xyz[a], ay = xyz[a+1], az = xyz[a+2];
    const bx = xyz[b], by = xyz[b+1], cx = xyz[c], cy = xyz[c+1];
    const x0 = Math.max(0, Math.ceil(Math.min(ax, bx, cx) - 0.5));
    const x1 = Math.min(w-1, Math.floor(Math.max(ax, bx, cx) - 0.5));
    if (x1 < x0) continue;
    const y0 = Math.max(0, Math.ceil(Math.min(ay, by, cy) - 0.5));
    const y1 = Math.min(h-1, Math.floor(Math.max(ay, by, cy) - 0.5));
    if (y1 < y0) continue;
    const dx = bx-ax, dy = by-ay, ex = cx-ax, ey = cy-ay;
    const det = dx*ey - dy*ex;
    if (Math.abs(det) < 1e-10) continue;
    const ux = ey/det, uy = -ex/det, vx = -dy/det, vy = dx/det;
    const dz = xyz[b+2]-az, ez = xyz[c+2]-az;
    let u0 = (x0 + 0.5-ax)*ux + (y0 + 0.5-ay)*uy;
    let v0 = (x0 + 0.5-ax)*vx + (y0 + 0.5-ay)*vy;
    for (let y = y0; y <= y1; y++, u0 += uy, v0 += vy) {
      let u = u0, v = v0;
      for (let p = y*w+x0, end = y*w+x1; p <= end; p++, u += ux, v += vx) {
        if (u < -1e-7 || v < -1e-7 || u+v > 1.0000001) continue;
        const z = az + dz*u + ez*v;
        if (z <= depth[p]) continue;
        depth[p] = z;
        if (face) {
          face[p] = i;
          uBuffer[p] = u;
          vBuffer[p] = v;
        }
      }
    }
  }
}

// The light camera fits the entire tree, including out-of-frame occluders.
function shadowMap(mesh, lx, ly, lz, size) {
  const pos = mesh.positions;
  const xyz = new Float32Array(pos.length);
  const h = Math.sqrt(lx*lx+lz*lz);
  const rx = h > 1e-6 ? lz/h : 1, rz = h > 1e-6 ? -lx/h : 0;
  const sx = ly*rz, sy = lz*rx-lx*rz, sz = -ly*rx;
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (let k = 0; k < pos.length; k += 3) {
    const x = pos[k]-300, y = pos[k+1]-330, z = pos[k+2];
    const u = rx*x+rz*z, v = sx*x+sy*y+sz*z;
    xyz[k] = u; xyz[k+1] = v; xyz[k+2] = lx*x+ly*y+lz*z;
    x0 = Math.min(x0, u); x1 = Math.max(x1, u);
    y0 = Math.min(y0, v); y1 = Math.max(y1, v);
  }
  const scale = (size-8)/Math.max(1, x1-x0, y1-y0);
  for (let k = 0; k < xyz.length; k += 3) {
    xyz[k] = (xyz[k]-x0)*scale+4;
    xyz[k+1] = (xyz[k+1]-y0)*scale+4;
  }
  const zbuf = new Float32Array(size*size).fill(-Infinity);
  raster(xyz, mesh, size, size, zbuf);
  return {xyz, zbuf, size, texel: 1/scale};
}

// Filter nine comparisons with a small tent kernel. Interpolate between
// texels rather than snapping the receiver to a shadow-map pixel.
function shadowAt(map, a, b, c, w, u, v, incidence) {
  const {xyz, zbuf, size, texel} = map;
  const x = xyz[a]*w + xyz[b]*u + xyz[c]*v - 0.5;
  const y = xyz[a+1]*w + xyz[b+1]*u + xyz[c+1]*v - 0.5;
  const z = xyz[a+2]*w + xyz[b+2]*u + xyz[c+2]*v;
  const ix = Math.round(x), iy = Math.round(y);
  const cutoff = z + texel*(0.75 + 2.2*(1-incidence));
  let shade = 0, total = 0;
  for (let j = iy-1; j <= iy+1; j++) {
    const wy = 1.5-Math.abs(j-y);
    for (let i = ix-1; i <= ix+1; i++) {
      const weight = wy*(1.5-Math.abs(i-x));
      if (zbuf[j*size+i] > cutoff) shade += weight;
      total += weight;
    }
  }
  return shade/total;
}

// Two rings of samples in screen space. Test the receiving hemisphere so a
// sloping flat surface never occludes itself. Only nearby geometry contributes.
function ambientAt(zbuf, p, x, y, w, h, nx, ny, nz, taps) {
  let amount = 0;
  for (let k = 0; k < taps.length; k += 5) {
    const i = x+taps[k], j = y+taps[k+1];
    if (i < 0 || i >= w || j < 0 || j >= h) continue;
    const dz = zbuf[j*w+i]-zbuf[p];
    if (dz <= 0 || dz >= 82) continue;
    const dx = taps[k+2], dy = taps[k+3];
    const dot = (nx*dx+ny*dy+nz*dz)/Math.sqrt(dx*dx+dy*dy+dz*dz);
    amount += Math.max(0, dot-0.12) * (1-dz/82) * taps[k+4];
  }
  return saturate(amount);
}

/**
 * Rasterize one tree. Viewport (600,660) looks along -Z. At the default pose,
 * (X,Y,Z) projects directly to (X,660-Y) and Z. Orbit about (300,330,0)
 * with yaw around Y followed by pitch around X. Positive Z is nearer.
 * Returned buffers are top-down, row-major, and indexed by y*width+x.
 * shade stores the illumination deficit, independent of the material color.
 */
export function project(mesh, {
  yaw=0, pitch=0, light=[-0.58,0.76,0.53], width=600, height=660, zoom=1,
  fast=false, shadows=!fast, ao=!fast, shadowSize=0
} = {}) {
  if (!Number.isInteger(width) || !Number.isInteger(height) || width<1 || height<1 ||
      !Number.isFinite(zoom) || zoom<=0) throw new RangeError('Invalid viewport or zoom');
  const {positions, normals, colors, owners, indices} = mesh;
  const count = width*height;
  const owner = new Int32Array(count);
  const depth = new Float32Array(count).fill(-Infinity);
  const shade = new Float32Array(count);
  const rgba = new Uint8ClampedArray(count*4).fill(255);
  const output = {width,height,owner,depth,shade,rgba};
  if (!indices.length || !positions.length) return output;
  const sy=Math.sin(yaw), cy=Math.cos(yaw), sp=Math.sin(pitch), cp=Math.cos(pitch);
  const px=zoom*width/600, py=zoom*height/660;
  // Camera axes in world space.
  const vx=-sy*cp, vy=sp, vz=cy*cp;
  const screen = new Float32Array(positions.length);
  for (let k=0; k<positions.length; k+=3) {
    const x=positions[k]-300, y=positions[k+1]-330, z=positions[k+2];
    const rotatedZ=cy*z-sy*x;
    screen[k] = width*0.5 + (cy*x+sy*z)*px;
    screen[k+1] = height*0.5 - (cp*y-sp*rotatedZ)*py;
    screen[k+2] = sp*y+cp*rotatedZ;
  }
  const face=new Int32Array(count).fill(-1);
  const uBuf=new Float32Array(count), vBuf=new Float32Array(count);
  raster(screen, mesh, width, height, depth, face, uBuf, vBuf);
  const mag=Math.hypot(light[0],light[1],light[2]);
  const lx=mag>1e-8?light[0]/mag:0, ly=mag>1e-8?light[1]/mag:1, lz=mag>1e-8?light[2]/mag:0;
  const size=Math.max(64,Math.min(2048,Math.round(shadowSize || Math.max(512,Math.max(width,height)*1.55))));
  const map=shadows ? shadowMap(mesh,lx,ly,lz,size) : null;
  const taps=[];
  if (ao) for (let j=0; j<12; j++) {
    const radius=j<6?3.25:12.5, angle=(j+(j<6?0:0.5))*Math.PI/3;
    const dx=Math.round(Math.cos(angle)*Math.max(1,radius*px));
    const dy=Math.round(Math.sin(angle)*Math.max(1,radius*py));
    taps.push(dx,dy,dx/px,-dy/py,j<6?0.105:0.085);
  }
  for (let y=0, p=0; y<height; y++) for(let x=0; x<width; x++,p++) {
    const i=face[p];
    if(i<0) continue;
    const id=owners[i/3], leaf=id>=10000;
    owner[p]=id;
    const a=indices[i]*3, b=indices[i+1]*3, c=indices[i+2]*3;
    const u=uBuf[p], v=vBuf[p], w=1-u-v;
    let nx=normals[a]*w+normals[b]*u+normals[c]*v;
    let ny=normals[a+1]*w+normals[b+1]*u+normals[c+1]*v;
    let nz=normals[a+2]*w+normals[b+2]*u+normals[c+2]*v;
    let len=nx*nx+ny*ny+nz*nz;
    if(len<1e-12) {
      const abx=positions[b]-positions[a], aby=positions[b+1]-positions[a+1], abz=positions[b+2]-positions[a+2];
      const acx=positions[c]-positions[a], acy=positions[c+1]-positions[a+1], acz=positions[c+2]-positions[a+2];
      nx=aby*acz-abz*acy; ny=abz*acx-abx*acz; nz=abx*acy-aby*acx;
      len=nx*nx+ny*ny+nz*nz;
    }
    // Flip back-facing leaf normals, with weaker transmitted light on the reverse.
    const inv=(nx*vx+ny*vy+nz*vz<0?-1:1)/Math.sqrt(Math.max(1e-18,len));
    nx*=inv; ny*=inv; nz*=inv;
    const cosLight=nx*lx+ny*ly+nz*lz;
    const diffuse=leaf ? 0.11+0.89*Math.max(cosLight,-0.49*cosLight) : Math.max(0,cosLight);
    const blocked=map&&diffuse>0 ? shadowAt(map,a,b,c,w,u,v,Math.min(1,Math.abs(cosLight))) : 0;
    const occlusion=ao ? ambientAt(depth,p,x,y,width,height,
      cy*nx+sy*nz, sy*sp*nx+cp*ny-cy*sp*nz, vx*nx+vy*ny+vz*nz, taps) : 0;
    const ambient=(0.245 + 0.095*ny)*(1-0.65*occlusion);
    const direct=diffuse*(1-blocked*(leaf?0.80:0.90))*(1-0.28*occlusion);
    const intensity=ambient+0.74*direct;
    shade[p]=saturate(1-intensity);
    const offset=p*4;
    // The source colors are sRGB. A square-root transfer approximates
    // linear-light shading, with warm sunlight and cooler ambient skylight.
    const gain=255*Math.sqrt(intensity);
    const r=colors[a]*w+colors[b]*u+colors[c]*v;
    const g=colors[a+1]*w+colors[b+1]*u+colors[c+1]*v;
    const blue=colors[a+2]*w+colors[b+2]*u+colors[c+2]*v;
    rgba[offset]=r*gain*(0.955+0.058*direct);
    rgba[offset+1]=g*gain;
    rgba[offset+2]=blue*gain*(1.055-0.12*direct);
  }
  return output;
}
