# SketchTree Freehand

Run the same deterministic tools from Node.js and the interactive whiteboard. No npm packages, uploaded drawings, remote inference, or stored gallery meshes are needed. The input is a set of pen paths.

```sh
node cli.mjs oak output/oak 1000 left
node cli.mjs pine output/pine 500 right
node cli.mjs fork output/winter unlimited overhead bare
node cli.mjs drawing.json output/mine 1000 left
node --test ../tests/freehand.test.mjs
```

Each run writes the input paths, fitted branch and crown geometry in `tree.json`, an indexed GLB mesh with separate wood and leaf materials, an editable SVG and a layered stroke timeline in `strokes.json`.

## Input

```json
{
  "width": 600,
  "height": 660,
  "strokes": [
    {"kind":"branch", "points":[[300,600],[293,400],[316,205]]},
    {"kind":"branch", "points":[[298,365],[202,299],[145,215]]},
    {"kind":"canopy", "points":[[80,260],[115,140],[255,60],[425,105],[525,250],[380,330],[210,315],[80,260]]}
  ]
}
```

The origin is the top left. Use `auto` for geometric classification, `branch` for centerlines or `canopy` for leaf contours. When the sketch only has branch lines, auto mode grows small crowns around their tips. Choose bare to keep a winter tree. This represents one plausible interpretation of the sketch. The camera cannot observe the back of the tree.

## Roles and tools

- **Planner**. The fitter connects branches at the closest point on an existing axis. It estimates hidden depth and fills each crown outline with clusters. The stroke planner assigns an upper limit and routes neighboring parts in outline, shading and detail order.
- **Executor**. `mesh.mjs` builds real wood tubes, twig sprays and folded leaves. `project.mjs` rasterizes object IDs, first-hit depth, direct light, cast shadows and local occlusion. `ink.mjs` draws variable-width Bézier ribbons on visible surfaces. GLB and SVG use a common coordinate frame.
- **Judger**. An ink coverage estimate feeds back into the location of each new shading stroke. The planner favors visible patches with the largest remaining tone deficit and avoids already saturated areas. After drawing, `verify` checks layer boundaries, the stroke cap and each projected anchor against the visible object before export. The tool can finish below the cap. Unlimited estimates the number of useful marks from projected area and tone.

The desktop project's WatchHuman tool studies drawing procedures in YouTube demonstrations offline. The whiteboard uses the resulting drawing conventions. It runs the geometric tools locally and has no video or model service dependency. The photo gallery uses a separate Blender and vision workflow. Here the artist supplies the structure and can set the light because a contour alone does not establish illumination.

## Publish the studio

From this directory, run `node publish.mjs` to refresh the browser modules in `../../docs/freehand/`. Serve the entire `docs` folder over HTTP. A web worker builds the model, rasterizes the front maps and plans the strokes. The GLB is a static mesh of intersecting wood tubes and thin folded leaves, intended for viewing and editing. The mesh and SVG share the same front camera. Rotating the preview preserves the exported geometry.
