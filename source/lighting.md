# Photo-guided shading

The original 15 Blender scenes inherited one upper-left sun from the template. Its diffuse passes repeatedly placed more ink on the right. SketchTree now estimates the broad lighting of each photographed crown before it allocates any strokes. All four budgets use the same estimate.

![Three photographs alongside the earlier sketch, the estimated lighting and the revised sketch](lighting-comparison.png)

## From light to ink

1. **Read the picture.** [Codex vision](pipeline/engine/vision_reader.py) estimates the apparent direction toward the light, backlighting, contrast, confidence and a four-row, five-column map of shadow strength across the crown. Image coordinates increase rightward and downward. The model considers visible leaves and ignores gaps, ground and sky.
2. **Register the observations.** [The light estimator](pipeline/engine/photo_light.py) aligns the foreground mask and CIELAB lightness with the drawing camera. It uses the fitted projector for fourteen trees and matches silhouette bounds for the original template. Normalized filtering prevents the sky from leaking through thin leaves. The measured lightness refines the coarse vision grid where coverage is reliable.
3. **Model the surface.** The camera transforms the estimated direction into a 3D key light. Low confidence reduces its sideways influence. Backlighting puts the light behind the tree. The model view shows this dominant light. The **Light** view additionally includes the spatial measurements from the photograph. Surface normals vary the tone within leaf groups, and depth discontinuities control contact shadows.
4. **Draw.** Broad tone, local variation and surface orientation guide stroke placement, pressure and density. The geometry, camera, branch erasure logic and V12.5 outline → shading → details order stay fixed. The timeline, 3D replay, gallery clips and downloadable SVG use the same recorded strokes for each budget.

## Inspect or refresh a lighting estimate

Run these commands from `source/`. The first example works offline with the checked-in [profiles](pipeline/lighting_profiles.json). The original and metadata-stripped versions of the first photograph have separate hashes and the same readings.

```sh
python pipeline/engine/vision_reader.py ../docs/input/tree_4.jpeg --out outputs/profiles.json
python -m unittest discover -s tests -p test_photo_light.py
```

**New photographs and refreshes.** A cache miss or `--refresh` sends the photo to Codex through the local, signed-in Codex CLI. Install Pillow and use an image-capable CLI configuration. The reader validates the response and fails if inference fails. An image with the same filename and different bytes receives a fresh reading. To keep a reading for repeated use, save it and pass the file to the renderer. Visitors to the static gallery never invoke the model.

```sh
python pipeline/engine/vision_reader.py PHOTO.jpg --out outputs/profiles.json
python pipeline/engine/draw.py --passes PASSES --out outputs/drawing --photo PHOTO.jpg --mask MASK.png --fit spec.json --profiles outputs/profiles.json
```

Drawing requires the [Blender passes, aligned mask and fitted geometry](README.md). Omit `--fit` for a neighboring `spec.json` or silhouette registration. By default the renderer also looks for a photo matching the tree folder under the export's `input/` or the repository's `docs/input/`. Pass `--template-light` alone with the passes and output paths to reproduce the historical diffuse lighting.

## Check against the input photographs

[Measurements](lighting-measurements.json) compare the original gallery with the new results using [a separate evaluator](publish/check_photo.py). It samples only overlapping photo foreground and projected foliage, excluding traced branches and uncertain boundaries. The spatial score is the mean across images of the coverage-weighted Pearson correlation between photo darkness and ink darkness over an 8 × 6 grid. Side agreement compares the darker half of the crown. It excludes four photos with an absolute left–right difference below 0.025 on a 0–1 luma scale.

| Strokes | Darker on right, before → after | Side agreement, before → after | Mean spatial correlation, before → after |
| --- | --- | --- | --- |
| 100 | 15 → 6 of 15 | 4 → 11 of 11 | 0.104 → 0.802 |
| 500 | 15 → 7 of 15 | 4 → 11 of 11 | 0.092 → 0.887 |
| 1,000 | 15 → 7 of 15 | 4 → 11 of 11 | 0.098 → 0.895 |
| Unlimited | 15 → 7 of 15 | 4 → 11 of 11 | 0.084 → 0.910 |

These are checks on the 15 input photographs. They measure how closely the sketches follow visible tones. Leaf color and exposure also affect tone, and a single view cannot uniquely determine physical illumination. The results do not measure generalization to unseen trees.

## Rebuild an existing gallery

Use a complete desktop archive for `ARCHIVE`, a separate staging directory for `BUILD`, and a copy of the published site for `SITE`. The archive includes the intermediate geometry and passes omitted from the public repository. Use the Python dependencies in `requirements.txt`, Blender 5.2, Playwright with Chromium, Node.js and FFmpeg.

```sh
python publish/relight.py --desktop ARCHIVE --root BUILD
python publish/finish.py --desktop ARCHIVE --root BUILD
blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python publish/relight_model.py -- --desktop ARCHIVE --root BUILD --out BUILD/models
node publish/render_previews.cjs BUILD/web
python publish/check_photo.py --desktop ARCHIVE --root BUILD --out BUILD/measurements.json
python publish/install_lighting.py --root BUILD --models BUILD/models --docs SITE
```

Each gallery preview plays once per tree and stroke count during a page visit. A card pauses off screen and resumes where it stopped. After 246 drawing frames and 48 hold frames at 30 fps, the full-resolution finished image stays visible. Visitors who prefer reduced motion see the finished image until they choose Play. The V12 and V12.5 comparison films are exported separately using `pipeline/layers/demo.cjs`.
