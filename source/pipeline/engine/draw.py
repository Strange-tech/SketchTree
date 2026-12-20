"""Rebuild a front-view SketchTree 10 drawing from the current scene's Blender passes."""
import argparse
import json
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
    parser.add_argument("--photo",type=Path,help="Reference photograph for image-guided lighting")
    parser.add_argument("--mask",type=Path,help="Aligned foreground mask")
    parser.add_argument("--fit",type=Path,help="Fitted scene specification when available")
    parser.add_argument("--profiles",type=Path,help="SHA-256 keyed VLM lighting measurements")
    parser.add_argument("--template-light", action="store_true",
                        help="Reproduce the historical Blender diffuse pass without a photo")
    args = parser.parse_args()
    passes, out = args.passes.resolve(), args.out.resolve()
    if not passes.is_dir() or passes == out:
        parser.error("Provide an existing pass directory and a separate output directory.")
    import numpy as np
    import cv2
    cv2.setNumThreads(1)
    prior=None
    if args.template_light and any((args.photo,args.mask,args.profiles,args.fit)):
        parser.error("Choose either photo lighting or --template-light.")
    if not args.template_light:
        if args.photo is None:
            name = passes.parent.name
            # Discover only a matching tree in this export or the bundled gallery.
            for folder in (passes.parent.parent.parent/'input', Path(__file__).resolve().parents[3]/'docs/input'):
                if folder.is_dir():
                    matches = [p for p in folder.iterdir() if p.stem == name and
                               p.suffix.lower() in ('.jpg','.jpeg','.webp','.png')]
                    if len(matches) == 1:
                        args.photo = matches[0]
                        break
                    if matches:
                        parser.error('Multiple matching photos. Specify --photo.')
        if args.photo is None or not args.photo.is_file():
            parser.error('Supply --photo and an aligned mask. For legacy results use --template-light.')
        from vision_reader import read_profile
        mask=args.mask or Path(__file__).resolve().parents[1]/'masks'/(args.photo.stem+'.png')
        if not mask.is_file():parser.error('The input photo needs an aligned foreground mask.')
        projection=args.fit or passes.parent/'spec.json'
        if args.fit and not projection.is_file():
            parser.error('The requested projection file is missing.')
        prior=dict(photo=args.photo,mask=mask,fit=projection if projection.is_file() else None,
                   profile=read_profile(args.photo,args.profiles))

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
    out.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix="vector-", dir=out.parent) as scratch:
        v7, v8 = Path(scratch) / "v7", Path(scratch) / "v8"
        os.environ.update(TREE07_WORK=str(passes), TREE07_OUT=str(v7))
        import plan
        import study8
        import paint

        stage=plan.build("front", model, v7, .38,photo_prior=prior)
        study8.build("front", v8, v7, model)
        paint.compose(v7, v8, "front", model, model["shoot"], out)
        shutil.copyfile(v7 / "front-layers.npz", out / "front-layers.npz")
        shutil.copyfile(v7 / "wood-ink.json", out / "wood-ink.json")
        if prior:
            (out/'sun.json').write_text(json.dumps(stage['lighting'],indent=2,allow_nan=False),encoding='utf8')
        else:
            shutil.copyfile(passes / "sun.json", out / "sun.json")
    print(f"SketchTree 10 completed in {time.monotonic() - start:.1f}s", flush=True)


if __name__ == "__main__":
    main()
