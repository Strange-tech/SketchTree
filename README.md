# SketchTree

[Open the gallery](https://strange-tech.github.io/SketchTree/) · [Watch a drawing](https://strange-tech.github.io/SketchTree/?tree=tree&budget=1000#order) · [Compare stroke order](https://strange-tech.github.io/SketchTree/compare-12.5.html)

SketchTree turns a single photograph of a tree into a layered pen sketch. A 3D tree model guides which branches remain visible, how the foliage overlaps, and where to place shadows. The drawing is made of individual pressure-varying vector strokes.

## Explore the project

The gallery contains **15 trees** at **four stroke settings** — 100, 500, 1,000 and unlimited. Select **All counts** on any tree to compare the four drawings. Choose **Replay** to see where a stroke belongs on the 3D model, or **SVG** to open its vector drawing.

| Photograph | 100 strokes | 1,000 strokes |
|:---:|:---:|:---:|
| ![Original tree photograph](docs/input/tree.jpg) | ![A 100-stroke drawing](docs/results-v12.5/tree/100/preview.png) | ![A 1,000-stroke drawing](docs/results-v12.5/tree/1000/preview.png) |

## How the drawing unfolds

1. **Outline.** Draw the trunk and branches, then trace the crown. In the unlimited version, foliage can erase specifically targeted parts of the branches.
2. **Shading.** Use the model's illumination and depth to establish the large shadow shapes.
3. **Details.** Add leaf folds, hatching and small accents. Within each layer the pen follows neighboring leaf clusters as seen through the drawing camera.

**V12.5** orders the same strokes as V12 in three passes. The synchronized comparison shows how the silhouette develops earlier, at the cost of additional pen travel. The 3D model is an interpretation of one photograph. Hidden geometry is inferred.

## Run the gallery locally

From the repository root, serve the static site over HTTP with Python 3.

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory docs
```

Open [localhost:8000](http://localhost:8000/) in a recent browser with WebGL and gzip decompression support. The browser loads compressed stroke and geometry data on demand.

The [source guide](source/README.md) describes the drawing pipeline, the available inputs and the steps for reproducing stroke order. The public site includes the finished examples and interactive data. Local working directories and historical build caches are omitted.

