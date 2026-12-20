"""Rebuild a front-view SketchTree 10 drawing from the current scene's Blender passes."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time

sys.dont_write_bytecode = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--passes", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    passes, out = args.passes.resolve(), args.out.resolve()
    if not passes.is_dir() or passes == out:
        parser.error("Provide an existing pass directory and a separate output directory.")
    import numpy as np

    start = time.monotonic()
    with np.load(passes / "structure.npz") as parts, np.load(passes / "stalks.npz") as stems:
        model = dict(parts)
        model.update(stems)
    ids = model["ids"]
    if not (np.all(ids[:-1] <= ids[1:]) and np.array_equal(np.unique(ids), np.arange(500, 637))):
        raise ValueError("Expected ordered leaf object IDs 500 through 636.")
    if model["blades"].shape != (len(ids), 11, 3) or model["shoot"].shape != ids.shape:
        raise ValueError("Missing folded leaf geometry or shoot indices.")
    if np.max(np.linalg.norm(model["stalks"][:, 1] - model["blades"][:, 0], axis=-1)) > 1e-5:
        raise ValueError("Leaf stalks and blades do not belong to the same scene.")
    with tempfile.TemporaryDirectory(prefix="vector-", dir=passes.parent) as scratch:
        v7, v8 = Path(scratch) / "v7", Path(scratch) / "v8"
        os.environ.update(TREE07_WORK=str(passes), TREE07_OUT=str(v7))
        import plan
        import study8
        import paint

        plan.build("front", model, v7, .38)
        study8.build("front", v8, v7, model)
        paint.compose(v7, v8, "front", model, model["shoot"], out)
        shutil.copyfile(v7 / "front-layers.npz", out / "front-layers.npz")
        shutil.copyfile(v7 / "wood-ink.json", out / "wood-ink.json")
        shutil.copyfile(passes / "sun.json", out / "sun.json")
    print(f"SketchTree 10 completed in {time.monotonic() - start:.1f}s", flush=True)


if __name__ == "__main__":
    main()
