"""Check one vector replay and optionally compare each archived file byte for byte."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


ARCHIVED = [
    "front.svg", "front.json", "front-structure.svg", "front-mass.svg", "front-form.svg",
    "front-light.png", "front-depth.png", "front-ids.png", "front-value.png",
]


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(folder, reference=None):
    result = {}
    for name in ARCHIVED:
        path = folder / name
        require(path.stat().st_size > 0, f"Empty output {path}")
        if reference or name in ("front.svg", "front.json"):
            result[name] = sha(path)
            if reference:
                require(result[name] == sha(reference / name), f"Reference mismatch in {name}")
    doc = json.loads((folder / "front.json").read_text(encoding="utf-8"))
    events, groups = doc["events"], doc["groups"]
    require(doc["version"] == 10 and doc["view"] == "front", "Not a SketchTree 10 front replay")
    require(0 < doc["structure"] < doc["mass"] <= len(events), "Invalid stage boundaries")
    require(len({g["cluster"] for g in groups}) == len(groups) == doc["clusters"], "Invalid groups")
    require(all(e["cluster"] is None for e in events[:doc["structure"]]), "Early leaf details")
    require(all(e.get("phase") == "mass" for e in events[doc["structure"]:doc["mass"]]), "Mixed mass phase")
    cursor, erasures = doc["mass"], 0
    for group in groups:
        require(cursor == group["start"] < group["end"], "Gap in group sequence")
        marks = events[cursor:group["end"]]
        cursor = group["end"]
        require(all(e["cluster"] == group["cluster"] for e in marks), "Mixed spray ownership")
        for i, e in enumerate(marks):
            if i >= group["erased"]:
                require(e["kind"] == "draw", "Unexpected late erasure")
                continue
            require(e["kind"] == "erase" and e["targets"], "Invalid eraser")
            for index in e["targets"]:
                require(0 <= index < doc["structure"] and events[index]["mesh"] == e["behind"],
                        f"Invalid eraser target {index}")
            erasures += 1
    require(cursor == len(events) == doc["draws"] + erasures and erasures == doc["erases"],
            "Incomplete replay")
    world = np.array([e["world"] for e in events])
    camera = np.array(doc["camera"])
    scale = 660 / doc["span"]
    projected = (world @ camera[:2, :3].T + camera[:2, 3]) * [scale, -scale] + [300, 330]
    error = float(np.abs(projected - np.array([e["xy"] for e in events])).max())
    require(error < .01, "3D anchors do not reproject to the recorded stroke positions")
    return {"draws": doc["draws"], "erases": erasures, "clusters": len(groups),
            "max_anchor_error": error, "sha256": result, "matched_files": len(result) if reference else 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.out, args.reference), indent=2))
