# SketchTree 12.5 source

This directory contains the tree fitting, Blender processing, pressure-ink renderer, stroke scheduler, replay and gallery code. The interactive site is served from [../docs](../docs).

## Reproduce a drawing order

Run these commands from this directory in a clean Python 3.11 or 3.12 environment. The scheduling example needs only NumPy, Numba and Pillow. It uses the local checkout of the public replay files.

```sh
python -m pip install numpy numba Pillow
python reproduce.py --tree tree --budget 100 --out outputs/tree-100
python reproduce.py --tree tree --budget 1000 --out outputs/tree-1000
python -m unittest discover -s tests
```

The first run compiles Numba kernels. For `tree` at 100 strokes, the three cumulative layer endpoints are 45, 81 and 100. The output contains an SVG and an event record. Omit `--out` for a check that only prints metrics. Use `--help` for all scene identifiers and budgets, including `unlimited`.

Each public 3D replay stores the original stroke indices and any direction changes. The example restores the preceding order, removes layer assignments, recovers the pressure ribbon directions and erasure targets, and runs the 12.5 scheduler again. It checks each stroke and projected anchor and compares the resulting event sequence to the published one. `--strict` requires the exact same schedule. Different numerical environments may choose different equal-cost paths.

The example starts with **existing stroke geometry**. It measures scheduling reproducibility. It does not infer geometry from an arbitrary new photograph. The 600 × 660 camera-space centers in `pipeline/centroids.json` are computed from each Blender object-ID pass and stored so the public example can run without the full-resolution auxiliary passes.

## From a reference image to stroke geometry

The first tree uses the original template. The other fourteen trees use curated masks and hand-marked branch landmarks to adapt that geometry. Depth is inferred from a single view. The supplied inputs are specific to these gallery examples.

| Stage | Code and inputs |
| --- | --- |
| Camera fit | `pipeline/fit.py` uses `landmarks.json`, `masks/` and a matching reference photo. |
| Geometry and passes | `pipeline/build.py` runs inside Blender with `pipeline/source.blend`. The template retains the original 322-mesh structure. `unionwood.py` and `scene.py` reconstruct a continuous woody surface and bake front and wood passes. |
| [Photo lighting](lighting.md) | `pipeline/engine/vision_reader.py` reads per-image Codex vision profiles. `photo_light.py` combines those observations with masked photo lightness and 3D surface normals. |
| Vector rendering | `pipeline/engine/draw.py` uses those tones, depth, IDs, blades and stems to draw black pressure ribbons and targeted erasure masks. |
| Stroke budgets | `pipeline/budget/generate.py` selects strokes for a specified maximum. |
| Projected routing | `pipeline/local/` groups strokes by projected leaf cluster. `pipeline/layers/order_layers.py` assigns outline, shading and detail passes. Each pass visits a cluster at most once. |
| Validation | `pipeline/layers/audit.py` checks geometry, direction, camera projection, cluster visits, masks and rendering. `tests/` includes pressure-ink and scheduling checks. |

For geometry work, install `requirements.txt` in a separate virtual environment. The original render scripts use Blender 5.2 and Cycles. The reference photographs are in the site's `../docs/input` directory. This example produces a fitted scene specification. It assumes the reference photo is the same resolution as its mask.

```sh
python -m pip install -r requirements.txt
python -c "from pathlib import Path as P; from pipeline.fit import fit; d=P('outputs/fit'); d.mkdir(parents=True,exist_ok=True); fit(P('pipeline'),'tree_2',P('../docs/input/tree_2.jpeg'),d/'spec.json')"
```

For a prepared set of V10 passes, run the renderer and the budget selector separately. The gallery photos have cached vision profiles. A new photo without a matching profile is sent to Codex by the signed-in CLI. See [lighting and evaluation](lighting.md) for details.

```sh
python pipeline/engine/draw.py --passes results-v10/tree/passes --out results-v10/tree --photo ../docs/input/tree.jpg --mask pipeline/masks/tree.png
python pipeline/budget/generate.py --base results-v10/tree --out results-v11/tree --max-strokes 100
python pipeline/local/order.py --base results-v10/tree --previous results-v11/tree --out results-v12/tree --budgets 100
```

The complete desktop batch and verification commands expect the uncompressed experimental directory layout, including `results-v10` geometry and camera passes, `results-v12/manifest.json`, prior stroke records, the original viewer baselines and `references/Tree-01`. These multi-gigabyte archives are omitted from this checkout. The online viewer uses a different compressed asset layout. `batch.py`, `verify.py`, `serve.py` and `gallery.py` target the desktop layout. Rendering the browser previews also requires Node.js, Playwright and Chromium. Exporting the demo videos uses FFmpeg.

The Blender template has had local file-browser history removed. The public source also uses local Python and Node dependencies instead of bundled platform-specific libraries.

## Repack an existing desktop export for GitHub Pages

The public gallery is ready to serve from `docs/`. To export an existing desktop project, run these commands from `source/`. Replace `DESKTOP_PROJECT` with the directory containing the original HTML players, inputs and intermediate results. Choose an empty output directory. This preserves the existing lighting. To change it, follow the [relighting workflow](lighting.md).

```sh
python publish/pack_3d.py --root DESKTOP_PROJECT --out public-site
python publish/pack_gallery.py --root DESKTOP_PROJECT --out public-site
node publish/render_previews.cjs public-site
```

Both viewers share the same compressed mesh. Each stroke record serves the gallery, the drawing player and the SVG exporter. The comparison can restore the preceding order from the saved indices and reversed-stroke markers.
