"""SketchTree pressure pen, strict draft interchange and grayscale preview.

One stroke is a filled ribbon. Its left and right quadratic boundaries have
matching control points so a player can reveal both in the same pen movement.
"""
from __future__ import annotations

from math import floor, hypot, isfinite
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

import numpy as np
from PIL import Image


def _fmt(x):
    # JavaScript Math.round, including ties on the negative side.
    value = floor(x * 100 + 0.5)
    return str(value // 100) if value % 100 == 0 else str(value / 100)


def _pair(p):
    return f"{_fmt(p[0])} {_fmt(p[1])}"


def _side(edge):
    if len(edge) == 2:
        return _pair(edge[0]) + "L" + _pair(edge[1])
    chunks = [_pair(edge[0])]
    for i in range(1, len(edge)-1):
        p, q = edge[i], edge[i+1]
        end = q if i == len(edge)-2 else ((p[0]+q[0])/2, (p[1]+q[1])/2)
        chunks.append(f"Q{_pair(p)} {_pair(end)}")
    return "".join(chunks)


def contour(points) -> str:
    """Convert (x, y, full width) pen samples into a two-sided SVG ribbon."""
    pts = [tuple(map(float, p)) for p in points]
    if len(pts) < 2:
        raise ValueError("每笔至少需要两个位置。")
    left, right = [], []
    for i, (x, y, w) in enumerate(pts):
        if not all(map(isfinite, (x, y, w))) or w < 0:
            raise ValueError("笔迹位置和宽度须为有限值，宽度须非负。")
        a, b = pts[max(i-1, 0)], pts[min(i+1, len(pts)-1)]
        u, v, s, t = x-a[0], y-a[1], b[0]-x, b[1]-y
        m, n = hypot(u, v) or 1, hypot(s, t) or 1
        u, v = u/m + s/n, v/m + t/n
        half = 0.5*w / (hypot(u, v) or 1)
        left.append((x-v*half, y+u*half))
        right.append((x+v*half, y-u*half))
    return "M" + _side(left) + "L" + _side(right[::-1]) + "Z"


_NUM = r"-?(?:[0-9]{1,9}(?:\.[0-9]{1,12})?|\.[0-9]{1,12})"
_PAIR = _NUM + r"[\s,]+" + _NUM
_SEGMENT = re.compile(rf"(?:[ML]\s*{_PAIR}|Q\s*{_PAIR}[\s,]+{_PAIR}|Z)\s*")
_NUMBERS = re.compile(_NUM)
_SVG = "{http://www.w3.org/2000/svg}"


def _decode(d):
    commands, points, pos = [], [], 0
    while pos < len(d):
        token = _SEGMENT.match(d, pos)
        if token is None:
            raise ValueError("路径只能包含绝对 M、L、Q、Z 压感笔迹。")
        commands.append(d[pos])
        coords = _NUMBERS.findall(token.group())
        points.extend((float(x), float(y)) for x, y in zip(coords[::2], coords[1::2]))
        pos = token.end()
    seq = "".join(commands)
    n = (len(seq) - 3) // 2
    if seq != "MLLLZ" and (n < 1 or seq != "M"+"Q"*n+"L"+"Q"*n+"Z"):
        raise ValueError("每笔应为两侧成对的封闭压感路径。")
    return points


def _viewbox(v):
    v = list(map(float, v))
    if len(v) != 4 or not all(map(isfinite, v)) or min(v[2:]) <= 0:
        raise ValueError("SVG 需要包含正确的 viewBox。")
    return v


def _opacity(a):
    a = float(a)
    if not 0 <= a <= 1:
        raise ValueError("笔迹透明度应在 0 至 1 之间。")
    return a


def read_draft(path: Path) -> tuple[list[float], list[dict]]:
    """Read a flat pressure-ink draft, without executing or keeping SVG markup."""
    path = Path(path)
    if path.stat().st_size > 64 * 1024**2:
        raise ValueError("草稿文件超过 64 MiB。")
    text = path.read_text(encoding="utf-8-sig").strip()
    text = re.sub(r"^<\?xml\s+[^<>?]*\?>", "", text, count=1)
    if "<!" in text or "<?" in text:
        raise ValueError("草稿不支持文档类型、实体声明和处理指令。")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError("草稿 XML 格式不正确。") from exc
    ns = _SVG if root.tag == _SVG+"svg" else ""
    if (root.tag != ns+"svg" or set(root.attrib) - {"width", "height", "viewBox", "version", "fill"}
            or root.get("fill", "black").strip().lower() not in ("black", "#000", "#000000")):
        raise ValueError("仅支持无变换和样式的 WatchHuman 黑白 SVG 草稿。")
    box = _viewbox(root.get("viewBox", "").replace(",", " ").split())
    strokes = []
    for child in root:
        if len(child):
            raise ValueError("草稿不支持分组、嵌套元素。")
        attrs = set(child.attrib)
        if child.tag in (ns+"title", ns+"desc") and not attrs - {"id"}:
            continue
        if (child.tag == ns+"rect" and not strokes and not attrs - {"x", "y", "width", "height", "fill"}
                and child.get("fill", "").strip().lower() in ("#fff", "#ffffff", "white")):
            continue
        if (child.tag != ns+"path" or attrs - {"id", "opacity", "d", "fill", "data-stage"}
                or child.get("fill", "black").strip().lower() not in ("black", "#000", "#000000")):
            raise ValueError("只接受白底及黑色笔迹，不接受媒体、变换、脚本或其他属性。")
        d = child.get("d", "").strip()
        _decode(d)
        idx = len(strokes)
        default = 1 if idx < 10 else 2 if idx < 30 else 3 if idx < 46 else 4
        stage = int(child.get("data-stage", default))
        if not 1 <= stage <= 6:
            raise ValueError("笔迹的 data-stage 应为 1 至 6。")
        strokes.append({"d": d, "a": _opacity(child.get("opacity", 1)), "stage": stage})
    if not strokes:
        raise ValueError("草稿中没有笔迹。")
    return box, strokes


def _flatten(points, x0, y0, scale):
    def move(p):
        return ((p[0]-x0)*scale, (p[1]-y0)*scale)

    if len(points) == 4:
        return [move(p) for p in points]
    result = []
    n = len(points)//2
    for side in (points[:n], points[n:]):
        x, y = move(side[0])
        result.append((x, y))
        for k in range(1, n, 2):
            u, v = move(side[k])
            ex, ey = move(side[k+1])
            # Bisect based on quadratic midpoint deviation in output pixels.
            bend = max(abs(x-2*u+ex), abs(y-2*v+ey))
            steps = min(32, 1+int((bend / 0.35)**0.5))
            for j in range(1, steps):
                t = j/steps
                a, b, c = (1-t)**2, 2*t*(1-t), t*t
                result.append((a*x+b*u+c*ex, a*y+b*v+c*ey))
            result.append((ex, ey))
            x, y = ex, ey
    return result


def _paint(canvas, poly, opacity):
    """Integrate horizontal pixel coverage at four subrows using nonzero winding."""
    corners = np.asarray(poly, dtype=float)
    if not np.isfinite(corners).all() or np.abs(corners).max() > 1e7:
        raise ValueError("笔迹坐标超出渲染范围。")
    x0, y0 = np.maximum(np.floor(corners.min(axis=0)).astype(int), 0)
    x1, y1 = np.minimum(np.ceil(corners.max(axis=0)).astype(int), canvas.shape[::-1])
    w, h = x1-x0, y1-y0
    if w <= 0 or h <= 0:
        return
    subs = 4
    x, y = (corners - (x0, y0)).T
    row = np.clip(np.ceil(y*subs-.5).astype(int), 0, h*subs)
    prev = np.roll(row, 1)
    first, count = np.minimum(row, prev), abs(row-prev)
    if not count.any():
        return
    if count.sum() > 4_000_000:
        raise ValueError("单笔路径过于复杂。")
    idx = np.repeat(np.arange(len(row)), count)
    subrow = np.arange(len(idx)) + (first - np.cumsum(count) + count)[idx]
    t = ((subrow+.5)/subs - y[idx-1]) / (y[idx]-y[idx-1])
    cross = np.clip(x[idx-1]*(1-t)+x[idx]*t, 0, w)
    order = np.lexsort((cross, subrow))
    winding = np.cumsum(np.sign(row-prev)[idx[order]])
    changes = np.diff((winding != 0).astype(np.int8), prepend=0)
    col = cross[order].astype(int)
    frac = cross[order]-col
    iy = subrow[order]//subs
    delta = np.zeros((h, w+2), dtype=np.float32)
    np.add.at(delta, (iy, col), (1-frac)*changes)
    np.add.at(delta, (iy, col+1), frac*changes)
    cover = np.cumsum(delta[:, :w], axis=1).clip(0, subs)
    canvas[y0:y1, x0:x1] *= 1 - cover*(opacity/subs)


def rasterize(strokes, viewbox, scale=2) -> Image.Image:
    """Return a white-paper L image, keeping viewBox margins and SVG opacity."""
    x0, y0, w, h = _viewbox(viewbox)
    if not isfinite(scale) or scale <= 0 or max(w, h)*scale > 16384 or w*h*scale**2 > 32_000_000:
        raise ValueError("预览尺寸异常，请减小输出比例。")
    canvas = np.full((max(1, round(h*scale)), max(1, round(w*scale))), 255, dtype=np.float32)
    for stroke in strokes:
        poly = _flatten(_decode(stroke["d"]), x0, y0, scale)
        _paint(canvas, poly, _opacity(stroke["a"]))
    return Image.fromarray(np.rint(canvas).astype(np.uint8))


def write_svg(path: Path, strokes: list[dict], viewbox: list, title: str) -> None:
    """Write only paths and a paper background. Never copy arbitrary XML."""
    box = _viewbox(viewbox)
    x, y, w, h = box
    dims = " ".join(f"{v:g}" for v in box)
    chunks = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w*2:g}" height="{h*2:g}" viewBox="{dims}">',
        f'<title>{escape(title)}</title>',
        f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" fill="#fff"/>',
    ]
    for i, stroke in enumerate(strokes, 1):
        d = stroke["d"]
        _decode(d)
        a, stage = _opacity(stroke["a"]), int(stroke["stage"])
        if not 1 <= stage <= 6:
            raise ValueError("笔迹的 data-stage 应为 1 至 6。")
        chunks.append(f'<path id="pen{i}" data-stage="{stage}" opacity="{a}" d="{d}"/>')
    chunks.append("</svg>")
    Path(path).write_text("\n".join(chunks), encoding="utf-8", newline="\n")
