// Viewer for the baked, Y-up Blender export. No DOM dependencies outside canvas.
globalThis.createTreeModel = async function createTreeModel(canvas, base64Gzip, onPick, onAngle, session) {
  'use strict';
  const gl = canvas.getContext('webgl2', {
    alpha: false, antialias: false, preserveDrawingBuffer: true
  });
  if (!gl) throw new Error('WebGL 2 is required to display the model.');
  if (typeof DecompressionStream === 'undefined') throw new Error('This browser does not support gzip decompression.');

  // Preserve the GLB mesh identity across all its different material batches.
  const objects = new Map(), ids = [null];
  const low = [Infinity,Infinity,Infinity], high = low.map(n => -n);
  async function load(text) {
    const encoded = atob(text), compressed = new Uint8Array(encoded.length);
    for (let i = 0; i < encoded.length; i++) compressed[i] = encoded.charCodeAt(i);
    const stream = new Blob([compressed]).stream().pipeThrough(new DecompressionStream('gzip'));
    const raw = await new Response(stream).arrayBuffer();
    const header = new DataView(raw), length = header.getUint32(12, true);
    if (header.getUint32(0, true) !== 0x46546c67 || header.getUint32(4, true) !== 2)
      throw new Error('The tree model must use GLB 2.0.');
    const doc = JSON.parse(new TextDecoder().decode(new Uint8Array(raw, 20, length)));
    const data = new Uint8Array(raw, 28 + length);
    function upload(target) {
      const buffer = gl.createBuffer();
      gl.bindBuffer(target, buffer);
      gl.bufferData(target, data, gl.STATIC_DRAW);
      return buffer;
    }
    const vertices = upload(gl.ARRAY_BUFFER), indices = upload(gl.ELEMENT_ARRAY_BUFFER);
    function accessor(index) {
      const a = doc.accessors[index], v = doc.bufferViews[a.bufferView];
      return {type: a.componentType, count: a.count, stride: v.byteStride || 0,
              offset: (v.byteOffset || 0) + (a.byteOffset || 0)};
    }
    const nodes = new Map(doc.nodes?.filter(n=>n.mesh!=null).map(n=>[n.mesh, n.name]));
    for (const [i, mesh] of doc.meshes.entries()) {
      const name = nodes.get(i) || mesh.name;
      const obj = {id: ids.length, name, parts: []};
      objects.set(name, obj);
      ids.push(obj);
      for (const primitive of mesh.primitives) {
        const vao = gl.createVertexArray();
        gl.bindVertexArray(vao);
        gl.bindBuffer(gl.ARRAY_BUFFER, vertices);
        const pos = accessor(primitive.attributes.POSITION);
        const box = doc.accessors[primitive.attributes.POSITION];
        for (let j=0;j<3;j++) {
          low[j] = Math.min(low[j],box.min[j]);
          high[j] = Math.max(high[j],box.max[j]);
        }
        const normal = accessor(primitive.attributes.NORMAL);
        for (const [slot, a] of [[0, pos], [1, normal]]) {
          gl.enableVertexAttribArray(slot);
          gl.vertexAttribPointer(slot, 3, a.type, false, a.stride, a.offset);
        }
        const index = primitive.indices == null ? null : accessor(primitive.indices);
        if (index) gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, indices);
        const mat = doc.materials?.[primitive.material];
        const leaf = name.startsWith('Spray.') || mat?.name?.startsWith('Leaf');
        const color = mat?.pbrMetallicRoughness?.baseColorFactor?.slice(0,3)
          || (leaf ? [.15,.34,.042] : [.20,.12,.069]);
        obj.parts.push({vao, index, count: pos.count, leaf: !!leaf, color});
      }
    }
    gl.bindVertexArray(null);
  }
  await load(base64Gzip);
  base64Gzip = null;
  // Fit the shadow map and depth buffer even when the tree is off centre.
  const origin = low.map((v,i)=>(v+high[i])/2);
  const invRadius = 1.94 / Math.hypot(...high.map((v,i)=>v-low[i]));
  const scale = invRadius.toFixed(10);
  const basis = session.camera.slice(0,3).map(r=>[r[0],r[2],-r[1]]);
  const offset = basis.map((r,i)=>session.camera[i][3]+r.reduce((s,v,k)=>s+v*origin[k],0));
  const unit = session.span/660;

  function program(vs, fs, names) {
    const p = gl.createProgram();
    for (const [type, code] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, '#version 300 es\nprecision highp float;\n' + code);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
      gl.deleteShader(s);
    }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const uniforms = {program: p};
    for (const name of names.split(' ')) uniforms[name] = gl.getUniformLocation(p, name);
    return uniforms;
  }

  const geometry = `
    layout(location=0) in vec3 p;
    layout(location=1) in vec3 n;
    uniform mat3 sun;
    const vec3 origin = vec3(${origin.map(n=>n.toFixed(10)).join(',')});
    const vec3 fit = vec3(${scale},${scale},-${scale});
  `;
  const depth = program(geometry + `
    void main(){
      gl_Position=vec4((sun*(p-origin))*fit,1);
    }`, 'void main(){}', 'sun');
  const object = program(geometry + `
    out vec3 N, shadeUV;
    uniform mat3 eye;
    uniform vec3 scale;
    uniform vec2 shift;
    void main(){
      vec3 q=p-origin;
      gl_Position=vec4((eye*q)*scale+vec3(shift,0),1);
      shadeUV=(sun*q)*fit*.5+.5;
      N=n;
    }`, `
    in vec3 N, shadeUV;
    layout(location=0) out vec4 color;
    layout(location=1) out vec4 identifier;
    uniform highp sampler2DShadow shadow;
    uniform mat3 sun;
    uniform vec3 pigment;
    uniform float leaf;
    uniform vec2 number;
    uniform int accent;
    void main(){
      identifier=vec4(number,0,1);
      vec3 normal=normalize(N)*(gl_FrontFacing?1.:-1.);
      float diff=(sun*normal).z;
      if(accent==3){
        // g.color is sRGB. Preserve the ID colour and enough shading for folded leaves.
        color=vec4(mix(pigment*.65, min(vec3(1),pigment*1.04+.12), .40+.60*diff),1);
        return;
      }
      if(accent!=0){
        vec3 dark=accent==1?vec3(.77,.18,.015):vec3(.29,.11,.035);
        vec3 lit=accent==1?vec3(1.,.60,.08):vec3(.55,.25,.07);
        color=vec4(mix(dark,lit,clamp(.20+.80*diff,0.,1.)),1);
        return;
      }
      float visibility=0.;
      for(int i=-1;i<=1;i++)for(int j=-1;j<=1;j++)
        visibility+=texture(shadow,shadeUV+vec3(vec2(i,j)/2048.,-.00052));
      float indirect=.27+.10*normal.y;
      float direct=max(0.,diff)+leaf*.30*max(0.,-diff);
      vec3 v=pigment*(vec3(.84,.91,1.)*indirect+vec3(1.,.945,.86)*1.60*direct*visibility/9.);
      color=vec4(pow(max(v,vec3(0)),vec3(.45455)),1);
    }`, 'sun eye scale shift shadow number pigment leaf accent');

  // Compositing keeps hidden highlighted pieces legible without altering the
  // frontmost object IDs used for picking. No full-tree redraw for new marks.
  const composite = program(`
    void main(){
      vec2 pos=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);
      gl_Position=vec4(pos,0,1);
    }`, `
    uniform sampler2D tree, treeID, selected, selectedID;
    uniform bool focused, isolate;
    out vec4 result;
    void main(){
      ivec2 uv=ivec2(gl_FragCoord.xy);
      vec3 base=texelFetch(tree,uv,0).rgb;
      if(!focused){result=vec4(base,1);return;}
      vec4 mark=texelFetch(selected,uv,0);
      if(isolate){result=vec4(mix(vec3(1),mark.rgb,mark.a),1);return;}
      float luminance=dot(base,vec3(.2126,.7152,.0722));
      base=mix(mix(base,vec3(luminance),.32),vec3(1),.68);
      if(mark.a>.5){
        bool exposed=all(equal(texelFetch(treeID,uv,0).rg,texelFetch(selectedID,uv,0).rg));
        base=mix(base,mark.rgb,exposed?1.:.19);
      }
      result=vec4(base,1);
    }`, 'tree treeID selected selectedID focused isolate');

  const W = canvas.width, H = canvas.height;
  const shadowSize = 2048;
  gl.disable(gl.DITHER);
  gl.enable(gl.DEPTH_TEST);
  function texture(isShadow) {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    const filter = isShadow ? gl.LINEAR : gl.NEAREST;
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    if (isShadow) {
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, shadowSize, shadowSize);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_FUNC, gl.LEQUAL);
    } else {
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, W, H);
    }
    return tex;
  }
  function target(isShadow) {
    const fbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    const color = texture(isShadow);
    let id = null;
    if (isShadow) {
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, color, 0);
      gl.drawBuffers([gl.NONE]);
      gl.readBuffer(gl.NONE);
    } else {
      id = texture(false);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, color, 0);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT1, gl.TEXTURE_2D, id, 0);
      gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
      const z = gl.createRenderbuffer();
      gl.bindRenderbuffer(gl.RENDERBUFFER, z);
      gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, W, H);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, z);
    }
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE)
      throw new Error('Could not initialize the 3D view buffer.');
    return {fbo, color, id};
  }
  const shadow = target(true), scene = target(false), overlay = target(false);
  function matrix(x, y, z) {
    const l = Math.hypot(x, z), d = Math.hypot(x, y, z);
    if (!l) return new Float32Array([1,0,0,0,0,Math.sign(y),0,-Math.sign(y),0]);
    return new Float32Array([z/l, -x*y/(d*l), x/d, 0, l/d, y/d, -x/l, -y*z/(d*l), z/d]);
  }
  const [sx,sy,sz] = session.lighting?.toward_sun_xyz || [-8,-3.1,5.4];
  const light = matrix(sx,sz,-sy);
  for (const p of [depth, object]) {
    gl.useProgram(p.program);
    gl.uniformMatrix3fv(p.sun, false, light);
  }
  gl.useProgram(object.program);
  gl.uniform1i(object.shadow, 0);
  gl.useProgram(composite.program);
  const read = [scene.color, scene.id, overlay.color, overlay.id];
  for (const [i, key] of ['tree', 'treeID', 'selected', 'selectedID'].entries()) {
    gl.uniform1i(composite[key], i+1);
    gl.activeTexture(gl.TEXTURE1+i);
    gl.bindTexture(gl.TEXTURE_2D, read[i]);
  }
  gl.activeTexture(gl.TEXTURE0);
  gl.bindTexture(gl.TEXTURE_2D, shadow.color);
  let primary = null, secondary = null, wood = false, isolate = false;
  let palette = null;
  let yaw = 0, tilt = 0, dx = 0, dy = 0;
  let center = [300,330], distance = -offset[2];
  let eye = matrix(0,0,1);
  let halfWidth = 440*unit, halfHeight = 330*unit;
  let shadowDirty = true, viewDirty = true, markDirty = true, frame = 0;
  const visible = o => o && (!wood || o.parts.some(part => !part.leaf));
  const focused = () => Boolean(visible(primary) || visible(secondary));
  function draw(o, accent) {
    if (!o) return;
    if (accent===0 && palette?.has(o.name)) {
      accent=3;
      gl.uniform3fv(object.pigment, palette.get(o.name));
    }
    if (accent >= 0) {
      gl.uniform2f(object.number, (o.id & 255)/255, (o.id >> 8)/255);
      gl.uniform1i(object.accent, accent);
    }
    for (const part of o.parts) {
      if (wood && part.leaf) continue;
      gl.bindVertexArray(part.vao);
      if (accent === 0) {
        gl.uniform3fv(object.pigment, part.color);
        gl.uniform1f(object.leaf, part.leaf ? 1 : 0);
      }
      const index = part.index;
      if (index) gl.drawElements(gl.TRIANGLES, index.count, index.type, index.offset);
      else gl.drawArrays(gl.TRIANGLES, 0, part.count);
    }
  }
  const blank = new Float32Array([0,0,0,0]), white = new Float32Array([1,1,1,1]);
  function begin(pass) {
    gl.bindFramebuffer(gl.FRAMEBUFFER, pass.fbo);
    gl.clearBufferfv(gl.COLOR, 0, pass === scene ? white : blank);
    gl.clearBufferfv(gl.COLOR, 1, blank);
    gl.clear(gl.DEPTH_BUFFER_BIT);
  }
  function render() {
    frame = 0;
    gl.enable(gl.DEPTH_TEST);
    if (shadowDirty) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, shadow.fbo);
      gl.viewport(0, 0, shadowSize, shadowSize);
      gl.useProgram(depth.program);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      for (const obj of objects.values()) draw(obj, -1);
      shadowDirty = false;
    }
    gl.viewport(0, 0, W, H);
    gl.useProgram(object.program);
    if (viewDirty) {
      gl.uniformMatrix3fv(object.eye, false, eye);
      gl.uniform3f(object.scale, 1/halfWidth, 1/halfHeight, -invRadius);
      gl.uniform2f(object.shift, dx, dy);
      begin(scene);
      for (const obj of objects.values()) draw(obj, 0);
      viewDirty = false;
      markDirty = true;
    }
    if (markDirty && focused()) {
      begin(overlay);
      draw(primary, isolate ? 0 : 1);
      draw(secondary, isolate ? 0 : 2);
    }
    markDirty = false;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.disable(gl.DEPTH_TEST);
    gl.useProgram(composite.program);
    gl.uniform1i(composite.focused, focused());
    gl.uniform1i(composite.isolate, isolate);
    gl.bindVertexArray(null);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function request() {
    if (!frame) frame = requestAnimationFrame(render);
  }
  function pick(x, y) {
    if (frame) { cancelAnimationFrame(frame); render(); }
    const rect = canvas.getBoundingClientRect();
    const col = Math.floor((x-rect.left)*W/rect.width);
    const row = H-1-Math.floor((y-rect.top)*H/rect.height);
    if (col<0 || col>=W || row<0 || row>=H) return;
    const pixel = new Uint8Array(4);
    const pass = isolate && focused() ? overlay : scene;
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, pass.fbo);
    gl.readBuffer(gl.COLOR_ATTACHMENT1);
    gl.readPixels(col, row, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, null);
    const hit = ids[pixel[0] | pixel[1]<<8];
    onPick?.(hit?.name);
  }
  function focus(name, behind = null, leafIndex = null) {
    // A Spray is selected as a complete object even when one blade is specified.
    const a = objects.get(name) || null;
    const b = behind !== name ? objects.get(behind) || null : null;
    if (a === primary && b === secondary) return;
    primary = a;
    secondary = b;
    markDirty = true;
    request();
  }
  function setWood(flag) {
    if (wood === !!flag) return;
    wood = !!flag;
    shadowDirty = viewDirty = true;
    request();
  }
  function setIsolate(flag) {
    if (isolate === !!flag) return;
    isolate = !!flag;
    markDirty = true;
    request();
  }
  const wrap = a => (a%360+360)%360;
  const limit = t => Math.max(-89.5, Math.min(89.5, t));
  // Same coordinate transform as the shader, accepting Blender XYZ.
  function project([x,y,z]) {
    const q = [x,z,-y].map((v,i)=>v-origin[i]);
    const u = eye[0]*q[0] + eye[3]*q[1] + eye[6]*q[2];
    const v = eye[1]*q[0] + eye[4]*q[1] + eye[7]*q[2];
    return [(1 + dx + u/halfWidth)/2, (1 - dy - v/halfHeight)/2];
  }
  function camera() {
    const a = yaw*Math.PI/180, b = tilt*Math.PI/180;
    // Compose the orbit with the recorded world-to-camera orientation.
    // The pivot lives on the paper's optical axis at the selected group depth.
    const orbit = matrix(Math.sin(a)*Math.cos(b), Math.sin(b), Math.cos(a)*Math.cos(b));
    for (let i=0; i<3; i++) for (let j=0; j<3; j++) {
      eye[3*j+i] = orbit[i]*basis[0][j]+orbit[i+3]*basis[1][j]+orbit[i+6]*basis[2][j];
    }
    const x = (center[0]-300)*unit-offset[0], y = (330-center[1])*unit-offset[1];
    const z = -distance-offset[2];
    dx=-(orbit[0]*x+orbit[3]*y+orbit[6]*z)/halfWidth;
    dy=-(orbit[1]*x+orbit[4]*y+orbit[7]*z)/halfHeight;
    viewDirty = true;
    request();
    onAngle?.(yaw, tilt);
  }
  function reset() {
    yaw = 0; tilt = 0;
    camera();
  }
  function setFrame(x, y, w, h, depth) {
    center=[x,y]; halfWidth=w*unit/2; halfHeight=h*unit/2;
    distance=Number.isFinite(depth) ? depth : -offset[2];
    camera();
  }
  function setColors(map) {
    if (map===palette) return;
    palette=map; viewDirty=markDirty=true;
    request();
  }
  let grip = null;
  canvas.style.touchAction = 'none';
  if (canvas.tabIndex < 0) canvas.tabIndex = 0;
  canvas.addEventListener('pointerdown', e => {
    if (!e.isPrimary || e.button !== 0 || e.shiftKey) return;
    canvas.setPointerCapture(e.pointerId);
    grip = {id:e.pointerId, x:e.clientX, y:e.clientY, yaw, tilt, dx, dy,
            pan:e.shiftKey, moved:false};
  });
  canvas.addEventListener('pointermove', e => {
    if (!grip || grip.id !== e.pointerId) return;
    const x = e.clientX-grip.x, y = e.clientY-grip.y;
    if (!grip.moved && x*x+y*y<16) return;
    grip.moved = true;
    yaw = wrap(grip.yaw-185*x/canvas.clientWidth);
    tilt = limit(grip.tilt+148*y/canvas.clientHeight);
    camera();
  });
  canvas.addEventListener('pointerup', e => {
    if (!grip || grip.id !== e.pointerId) return;
    const click = !grip.moved && Math.hypot(e.clientX-grip.x,e.clientY-grip.y)<4;
    grip = null;
    if (click) pick(e.clientX, e.clientY);
  });
  for (const event of ['lostpointercapture','pointercancel'])
    canvas.addEventListener(event, e => {if (grip && grip.id === e.pointerId) grip = null;});
  canvas.addEventListener('keydown', e => {
    if (!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Home'].includes(e.key)) return;
    e.preventDefault();
    if (e.key === 'Home') { reset(); return; }
    yaw = wrap(yaw+(e.key==='ArrowLeft'?-10:e.key==='ArrowRight'?10:0));
    tilt = limit(tilt+(e.key==='ArrowDown'?-10:e.key==='ArrowUp'?10:0));
    camera();
  });
  camera();
  return {focus, project, reset, setWood, setIsolate, setFrame, setColors, clear: () => focus(null)};
};
