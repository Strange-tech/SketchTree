"""Evaluate crown tones against photographs without reading the lighting estimator.

Requires the original photos, foreground masks, front-camera object IDs, and
the two sets of rendered previews and stroke records. Each side is measured
on the same original projection. This is a tonal agreement check: reflectance
and exposure can also affect photographic luminance.
"""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import cv2
import numpy as np


CAPS = ("100", "500", "1000", "unlimited")
NX, NY = 8, 6
FOLIAGE = 500   # first original Blender spray index
MIN_AREA = 0.05


def read_image(path, flags=cv2.IMREAD_UNCHANGED):
    raw = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), flags)
    if raw is None:
        raise ValueError(f"Cannot decode {path}")
    return raw


def luma(path):
    """Perceptual Y' from the native BGR image, composited on white."""
    a = read_image(path).astype(np.float32) / 255.0
    if a.ndim == 2:
        return a
    y = a[..., 0]*0.0722 + a[..., 1]*0.7152 + a[..., 2]*0.2126
    return 1 - a[..., 3]*(1-y) if a.shape[2] == 4 else y


def bounds(binary):
    return cv2.boundingRect(binary.astype(np.uint8))


def project_photo(photo, foreground, meta, landmarks, ids, camera, span):
    """Fit metadata maps source x/y to model X/Z. Project through the front camera."""
    h, w = ids.shape
    if foreground.shape != photo.shape:
        raise ValueError("Image / mask shape mismatch")
    if meta:
        p = meta["projector"]
        s = float(p["s"])
        world = np.array([[s, 0., -s*p["cx"]], [0., 0., 0.],
                          [0., -s, 3. + s*p["cy"]], [0., 0., 1.]])
        M = np.diag([h/span, -h/span]) @ camera[:2] @ world
        M[:, 2] += [w/2-.5, h/2-.5]
        transform = "fit_and_camera"
    else:
        # The original template predates the fitted cameras.
        x0, y0, sw, sh = bounds(foreground)
        u0, v0, tw, th = bounds(ids > 0)
        sx, sy = tw/sw, th/sh
        M = np.array([[sx, 0., u0-x0*sx+(sx-1)/2],
                      [0., sy, v0-y0*sy+(sy-1)/2]])
        transform = "silhouette_bounds"
    valid = foreground.astype(np.uint8)
    if landmarks:
        for trace in [landmarks["leader"], *landmarks["branches"]]:
            for a,b in zip(trace,trace[1:]):
                cv2.line(valid, tuple(np.int32(a[:2])), tuple(np.int32(b[:2])),
                         0, int(1.32*max(a[2],b[2])+2))
    # Erosion and a support threshold avoid including interpolated sky.
    valid = cv2.erode(valid, np.ones((3,3),np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0)
    def warp(a):
        return cv2.warpAffine(np.float32(a), M, (w,h), flags=cv2.INTER_LINEAR)
    coverage = warp(valid)
    darkness = warp((1-photo)*valid) / np.maximum(coverage, .01)
    return darkness, coverage > .995, transform


def corr(a,b,weights):
    a = a - np.average(a,weights=weights)
    b = b - np.average(b,weights=weights)
    den = np.sqrt(np.dot(a*a,weights) * np.dot(b*b,weights))
    return float(np.clip(np.dot(a*b,weights)/den, -1., 1.)) if den>1e-9 else None


def sides(left,right):
    l,r = float(left),float(right)
    return {"left":l,"right":r,"right_minus_left":r-l,
            "relative":(r-l)/(l+r) if l+r>1e-9 else None}


class Projection:
    def __init__(self, root, name, photo_file, landmarks):
        folder = root/"results-v10"/name
        with np.load(folder/"front-layers.npz") as packed:
            obj = packed["object_id"]
            camera,span = packed["camera"],float(packed["span"].item())
        self.size = obj.shape
        spec = folder/"spec.json"
        meta = json.loads(spec.read_bytes()) if spec.is_file() else None
        fg = read_image(root/"pipeline"/"masks"/(name+".png"), cv2.IMREAD_GRAYSCALE)>140
        dark, valid, model = project_photo(luma(photo_file),fg,meta,landmarks,obj,camera,span)
        self.transform = model

        foliage = obj >= FOLIAGE
        x0,y0,width,height = bounds(foliage)
        self.mid = x0 + width / 2.
        halves = np.arange(self.size[1])+.5 >= self.mid
        self.counts = np.bincount(obj[foliage]-FOLIAGE)
        rhs = obj[foliage & halves[None,:]]-FOLIAGE
        self.ratio = np.bincount(rhs, minlength=len(self.counts)) / np.maximum(self.counts,1)
        self.areas = [int(foliage[:,~halves].sum()),int(foliage[:,halves].sum())]
        # Visible foliage only. Remove a one-pixel band around model voids
        # and wood, including the original template's trunk.
        leaf_core = cv2.erode(foliage.astype(np.uint8),np.ones((3,3),np.uint8)).astype(bool)
        self.y,self.x = np.nonzero(valid & leaf_core)
        self.right = self.x+.5 >= self.mid
        self.primary = dark[self.y,self.x]
        self.bin = ((self.y-y0)*NY//height)*NX + (self.x-x0)*NX//width
        mass = np.bincount(self.bin,minlength=NX*NY)
        self.good = mass >= MIN_AREA*width*height/(NX*NY)
        self.weights = mass[self.good]
        if self.good.sum()<4 or min(self.right.sum(),(~self.right).sum())<100:
            raise ValueError(f"{name}: insufficient projected overlap")
        self.patches = self.means(self.primary)
        self.photo = self.side_stats(self.primary)

    def means(self,a):
        return np.bincount(self.bin,weights=a,minlength=NX*NY)[self.good]/self.weights

    def side_stats(self,a):
        return sides(a[~self.right].mean(dtype=np.float64),a[self.right].mean(dtype=np.float64))

    def strokes(self,folder,cap):
        data_file = folder/cap/"front.json"
        if data_file.is_file():
            with data_file.open(encoding="utf-8-sig") as f:
                doc = json.load(f)
        else:
            with gzip.open(folder/"3d"/("ink-"+cap+".bin"),"rt",encoding="utf8") as f:
                doc = json.load(f)
        box = doc["viewBox"]
        if isinstance(box,str):
            box = box.split()
        x_mid = float(box[0])+float(box[2])*self.mid/self.size[1]
        left=right=0
        expected=0.0
        unassigned=0
        for e in doc["events"]:
            if e["kind"]!="draw" or e["cluster"] is None:
                continue
            k = int(e["cluster"])
            if e["xy"][0] >= x_mid:
                right+=1
            else:
                left+=1
            if 0<=k<len(self.ratio) and self.counts[k]:
                expected += self.ratio[k]
            else:
                expected += self.areas[1]/sum(self.areas)
                unassigned+=1
        dens = sides(left*10000/self.areas[0],right*10000/self.areas[1])
        return {"left":left,"right":right,"per_10k_leaf_pixels":dens,
                "expected_right_at_fixed_cluster_totals":expected,
                "right_minus_mesh_expectation":right-expected,
                "cluster_area_unavailable":unassigned}

    def evaluate(self,folder,cap):
        ink = 1-luma(folder/cap/"preview.png")
        if ink.shape != self.size:
            raise ValueError(f"Unexpected preview dimensions in {folder/cap}")
        vals = ink[self.y,self.x]
        metric = corr(self.patches,self.means(vals),self.weights)
        measured = self.side_stats(vals)
        return {"patch_correlation":metric, "ink_darkness":measured,
                "strokes":self.strokes(folder,cap)}


def mean(a):
    present = [f for f in a if f is not None]
    return float(np.mean(present)) if present else None


def summarize(rows):
    summary = {"images":len(rows),"mean_photo_side_delta":mean(r["photo"]["right_minus_left"] for r in rows)}
    for label in ("before","after"):
        clips = [r[label] for r in rows]
        source = [r["photo"]["right_minus_left"] for r in rows]
        ink = [r["ink_darkness"]["right_minus_left"] for r in clips]
        density = [r["strokes"]["per_10k_leaf_pixels"]["relative"] for r in clips]
        aligned = [p*s>0 for p,s in zip(source,ink) if abs(p)>=.025]
        summary[label] = {
            "mean_patch_correlation":mean(r["patch_correlation"] for r in clips),
            "scorable_images":sum(r["patch_correlation"] is not None for r in clips),
            "mean_ink_side_delta":mean(ink),
            "right_darker":sum(y>0 for y in ink),
            "right_higher_stroke_density":sum(v is not None and v>0 for v in density),
            "mean_relative_stroke_density_delta":mean(density),
            "side_match_when_photo_delta_at_least_0.025":{"matches":sum(aligned),"samples":len(aligned)},
            "between_image_side_correlation":corr(np.array(source),np.array(ink),np.ones(len(rows)))
        }
    summary["patch_correlation_improved"]=sum(
        b is not None and a is not None and a>b for b,a in
        ((r["before"]["patch_correlation"],r["after"]["patch_correlation"]) for r in rows))
    return summary


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--desktop",type=Path,required=True,help="Original desktop export including masks and projections")
    ap.add_argument("--root",type=Path,required=True,help="New export containing results-v12.5/")
    ap.add_argument("--out",type=Path,required=True,help="Output JSON file")
    ap.add_argument("--only",nargs="+",help="Photo stems")
    ap.add_argument("--budgets",nargs="+",choices=CAPS,default=list(CAPS))
    args=ap.parse_args()
    cv2.setNumThreads(1)
    photos = {f.stem:f for f in sorted((args.desktop/"input").iterdir()) if f.suffix.lower() in (".jpg",".jpeg",".png")}
    names = args.only or list(photos)
    if not names or set(names)-set(photos):
        ap.error("No valid reference selected")
    landmarks=json.loads((args.desktop/"pipeline/landmarks.json").read_bytes())
    report = {"method":{
        "grid":[NX,NY],
        "darkness":"One minus Rec.709 luma on sRGB channels, in [0,1]. Observed tone includes albedo and exposure.",
        "sampling":"Match projected foreground and visible model foliage after erosion and excluding traced wood. Compare cell means weighted by common pixels. Ignore cells below 5% support.",
        "sides":"Split the projected foliage bounds at the horizontal midpoint. Positive right_minus_left means the right side is darker or more densely marked. Relative difference divides by the sum of both means.",
        "strokes":"Count crown draw anchors once. Normalize by the full visible projected foliage area on each side. The mesh expectation fixes total marks per cluster and assigns them in proportion to the cluster's projected side shares.",
        "summary":"Equal image weights. Directional agreement omits photos with less than 0.025 absolute luma difference. All correlations are Pearson r. Null when a variable is constant."
    },"items":[],"summary":{}}
    for name in names:
        g=Projection(args.desktop,name,photos[name],landmarks.get(name))
        for cap in args.budgets:
            left=args.desktop/"results-v12.5"/name
            right=args.root/"results-v12.5"/name
            old=g.evaluate(left,cap)
            new=old if left.resolve()==right.resolve() else g.evaluate(right,cap)
            report["items"].append({"id":name,"budget":cap,"photo":g.photo,"projection":g.transform,
                "valid_patches":int(g.good.sum()),"core_pixels":int(g.x.size),
                "visible_leaf_pixels":g.areas,"before":old,"after":new})
        print("Checked",name,flush=True)
    for cap in args.budgets:
        summary=report["summary"][cap]=summarize([r for r in report["items"] if r["budget"]==cap])
        print(cap,[(side,summary[side]["mean_patch_correlation"],summary[side]["right_darker"]) for side in ("before","after")])
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
