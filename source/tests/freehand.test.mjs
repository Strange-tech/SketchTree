// Run with node --test source/tests/freehand.test.mjs from the project root.
import test from 'node:test';
import assert from 'node:assert/strict';
import { runAgent, verify, project, exportGLB, exportSVG } from '../freehand/agent.mjs';
import { samples } from '../freehand/samples.mjs';

function validateDrawing({ tree, field, plan, checks }, limit) {
  assert.ok(plan.draws > 0 && (!limit || plan.draws <= limit));
  assert.equal(plan.draws, plan.events.length);
  assert.equal(checks.anchors, plan.draws);
  const ids = new Set([...tree.branches, ...tree.clusters].map(s => s.id));
  assert.equal(checks.objects, ids.size);
  assert.deepEqual(plan.layers.map(l => l.id), ['outline', 'tone', 'detail']);
  let end = 0;
  for (const layer of plan.layers) {
    assert.equal(layer.start, end);
    assert.ok(layer.end >= end && layer.end <= plan.draws);
    for (const e of plan.events.slice(layer.start, layer.end)) {
      assert.equal(e.layer, layer.id);
      assert.ok(ids.has(e.owner));
      assert.ok(e.x >= 0 && e.x < field.width && e.y >= 0 && e.y < field.height);
      const at = Math.floor(e.y) * field.width + Math.floor(e.x);
      assert.equal(e.owner, field.owner[at]);
      assert.ok(Number.isFinite(field.depth[at]));
      assert.deepEqual(e.world, [e.x, field.height - e.y, field.depth[at]]);
      assert.ok(e.a > 0 && e.a <= 1);
    }
    end = layer.end;
  }
  assert.equal(end, plan.draws);
}

test('a pen edit changes the direction of the fitted wood and projected silhouette', () => {
  const input = { width: 600, height: 660, strokes: [
    { kind: 'branch', points: [[300,610], [315,430], [430,220], [480,80]] }
  ] };
  const opts = { foliage: 'bare', seed: 5, budget: 57 };
  const right = runAgent(input, opts);
  input.strokes[0].points.splice(2, 2, [170,220], [120,80]);
  const left = runAgent(input, opts);
  function lean(result) {
    const pts = result.tree.branches[0].points;
    return pts.at(-1)[0] - pts[0][0];
  }
  assert.ok(lean(left) < 0 && lean(right) > 0);
  assert.ok(left.field.owner.some((id, i) => !!id !== !!right.field.owner[i]));
  assert.notEqual(exportSVG(left.plan), exportSVG(right.plan));
  validateDrawing(left, opts.budget);
  validateDrawing(right, opts.budget);
});

test('different authored crowns produce distinct canopy geometry and a valid unlimited plan', () => {
  const oak = runAgent(samples.oak, { budget: 100, seed: 54 });
  const pine = runAgent(samples.pine, { budget: 0, seed: 54 });
  validateDrawing(oak, 100);
  validateDrawing(pine, 0);
  assert.ok(pine.tree.clusters.length && oak.tree.clusters.length);
  assert.ok(oak.mesh.woodIndexCount < oak.mesh.indices.length);
  assert.ok(oak.field.owner.some((id, i) => (id >= 10000) !== (pine.field.owner[i] >= 10000)));
  const invalid = { ...oak.plan, events: oak.plan.events.slice() };
  invalid.events[0] = { ...invalid.events[0], owner: 0 };
  assert.throws(() => verify(oak.tree, oak.field, invalid));
});

test('bare trees only expose visible woody surfaces', () => {
  const result = runAgent(samples.fork, { foliage: 'bare', budget: 100 });
  validateDrawing(result, 100);
  assert.equal(result.tree.clusters.length, 0);
  assert.equal(result.mesh.woodIndexCount, result.mesh.indices.length);
  assert.ok(result.field.owner.every(id => id >= 0 && id < 10000));
});

test('orthographic projection flips Y and retains the nearest triangle at a shared pixel', () => {
  const mesh = {
    positions: Float32Array.of(50,600,6, 150,600,6, 50,500,6, 50,600,-2, 150,600,-2, 50,500,-2),
    normals: Float32Array.from({length:18}, (_, i) => Number(i % 3 === 2)),
    colors: new Float32Array(18).fill(0.5),
    indices: Uint32Array.of(0,1,2, 3,4,5),
    owners: Int32Array.of(4,10001), woodIndexCount: 3
  };
  const f = project(mesh, { fast: true });
  assert.equal(f.owner[80 * f.width + 70], 4);
  assert.equal(f.depth[80 * f.width + 70], 6);
  assert.equal(f.owner[580 * f.width + 70], 0);
  assert.equal(f.depth[580 * f.width + 70], -Infinity);
  const back = project(mesh, { yaw: Math.PI, width: 300, height: 330, fast: true });
  assert.equal(back.owner[40 * back.width + 265], 10001);
});

test('switching light alters shading and ink but keeps mesh and depth registered', () => {
  const opts = { budget: 200, seed: 35 };
  const left = runAgent(samples.oak, { ...opts, light: 'left' });
  const right = runAgent(samples.oak, { ...opts, light: 'right' });
  assert.deepEqual(left.mesh.positions, right.mesh.positions);
  assert.deepEqual(left.field.owner, right.field.owner);
  assert.deepEqual(left.field.depth, right.field.depth);
  let delta = 0, visible = 0;
  for (let i = 0; i < left.field.owner.length; i++) {
    if (!left.field.owner[i]) continue;
    delta += Math.abs(left.field.shade[i] - right.field.shade[i]);
    visible++;
  }
  assert.ok(delta / visible > 0.01, 'light must affect an appreciable area');
  assert.notEqual(exportSVG(left.plan), exportSVG(right.plan));
});

test('the GLB payload covers the exact triangle index ranges and SVG paths preserve order', () => {
  const { mesh, plan } = runAgent(samples.oak, { budget: 100, seed: 54 });
  const bytes = exportGLB(mesh);
  const buf = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const word = offset => buf.getUint32(offset, true);
  assert.equal(word(0), 0x46546c67);
  assert.equal(word(4), 2);
  assert.equal(word(8), bytes.byteLength);
  assert.equal(word(16), 0x4e4f534a);
  const bin = 20 + word(12);
  assert.equal(bin % 4, 0);
  const doc = JSON.parse(new TextDecoder().decode(bytes.subarray(20, bin)));
  assert.equal(doc.asset.version, '2.0');
  assert.equal(word(bin + 4), 0x004e4942);
  assert.equal(word(bin), bytes.byteLength - bin - 8);
  assert.equal(doc.buffers[0].byteLength, word(bin));
  for (const view of doc.bufferViews) assert.ok((view.byteOffset || 0) + view.byteLength <= word(bin));
  const primitives = doc.meshes.flatMap(m => m.primitives);
  let offset = 0;
  for (const primitive of primitives) {
    assert.equal(doc.accessors[primitive.attributes.POSITION].count, mesh.positions.length / 3);
    const accessor = doc.accessors[primitive.indices];
    assert.equal(accessor.count % 3, 0);
    assert.equal(accessor.componentType, 5125);
    const pos = bin + 8 + (doc.bufferViews[accessor.bufferView].byteOffset || 0) + (accessor.byteOffset || 0);
    for (let j = 0; j < accessor.count; j++) assert.equal(word(pos + j * 4), mesh.indices[offset++]);
  }
  assert.equal(offset, mesh.indices.length);
  const svg = exportSVG(plan);
  assert.match(svg, /^<svg\b[^>]*viewBox="0 0 600 660"[^>]*>/);
  assert.match(svg, /<\/svg>\s*$/);
  assert.doesNotMatch(svg, /NaN|Infinity/);
  const paths = [...svg.matchAll(/<path\b[^>]*\sd="([^"]+)"[^>]*\/>/g)];
  assert.equal(paths.length, plan.draws);
  paths.forEach(([tag, d], i) => {
    const e = plan.events[i];
    assert.equal(d, e.d);
    assert.ok(tag.includes('data-owner="' + e.owner + '"'));
    assert.ok(tag.includes('data-layer="' + e.layer + '"'));
  });
});

test('invalid outlines, coordinates, budgets and settings fail before a drawing is returned', () => {
  for (const input of [
    {strokes: []},
    {strokes: [{kind:'branch', points:[[0,0],[0,0]]}]},
    {strokes: [{kind:'branch', points:[[0,0],[NaN,43]]}]},
    { ...samples.oak, width: -1 }
  ]) assert.throws(() => runAgent(input));
  for (const opts of [
    {budget:-1}, {budget:1.5}, {budget:20001}, {light:'unknown'}, {foliage:'unknown'}
  ]) assert.throws(() => runAgent(samples.oak, opts));
});
