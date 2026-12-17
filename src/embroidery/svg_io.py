"""Pure-stdlib SVG path parser, Bezier flattener, and thread-color clustering."""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

Point = tuple[float, float]
RGB = tuple[int, int, int]
_TOK_RE = re.compile(r"[MmLlHhVvCcSsQqTtZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_NUM_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)")
_NAMED = {"black": (0, 0, 0), "white": (255, 255, 255), "red": (200, 30, 30),
          "green": (40, 140, 60), "blue": (30, 70, 190), "none": None}


@dataclass(frozen=True)
class SvgShape:
    """Flattened vector shape extracted from an SVG path element."""
    index: int
    color_id: int
    rgb: RGB
    polygons: tuple[tuple[Point, ...], ...]
    fill_rule: str


@dataclass(frozen=True)
class SvgDocument:
    """Parsed SVG canvas with quantized thread palette."""
    width: float
    height: float
    palette: tuple[RGB, ...]
    shapes: tuple[SvgShape, ...]


def _parse_style(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in text.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def parse_color(raw: str | None) -> RGB | None:
    """Parse hex, rgb(), or basic named SVG color into an RGB triple."""
    if not raw:
        return None
    val = raw.strip().lower()
    if val in _NAMED:
        return _NAMED[val]
    if val.startswith("#"):
        hx = val[1:]
        if len(hx) == 3:
            hx = "".join(c * 2 for c in hx)
        if len(hx) == 6:
            return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16))
    if val.startswith("rgb("):
        nums = [int(float(m)) for m in _NUM_RE.findall(val)[:3]]
        if len(nums) == 3:
            return (max(0, min(255, nums[0])), max(0, min(255, nums[1])),
                    max(0, min(255, nums[2])))
    return None


def _flat_cubic(p0: Point, p1: Point, p2: Point, p3: Point, tol: float) -> list[Point]:
    chord = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
    ctrl = (math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            + math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            + math.hypot(p3[0] - p2[0], p3[1] - p2[1]))
    steps = max(1, min(48, int(math.ceil(math.sqrt(max(0.0, ctrl - chord) / tol) * 1.4))))
    if chord < tol:
        return [p3]
    out: list[Point] = []
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1.0 - t
        a, b, c, d = mt * mt * mt, 3.0 * mt * mt * t, 3.0 * mt * t * t, t * t * t
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def _flat_quad(p0: Point, p1: Point, p2: Point, tol: float) -> list[Point]:
    c1 = (p0[0] + 2.0 * (p1[0] - p0[0]) / 3.0, p0[1] + 2.0 * (p1[1] - p0[1]) / 3.0)
    c2 = (p2[0] + 2.0 * (p1[0] - p2[0]) / 3.0, p2[1] + 2.0 * (p1[1] - p2[1]) / 3.0)
    return _flat_cubic(p0, c1, c2, p2, tol)


def _step_curve(cmd: str, nums: list[float], cur: Point, prev_c: Point | None,
                prev_q: Point | None, tol: float) -> tuple[list[Point], Point, Point | None,
                                                           Point | None]:
    rel = cmd.islower()
    ox, oy = cur if rel else (0.0, 0.0)
    up = cmd.upper()
    if up == "C":
        p1, p2, p3 = (ox + nums[0], oy + nums[1]), (ox + nums[2], oy + nums[3]), (
            ox + nums[4], oy + nums[5])
        return _flat_cubic(cur, p1, p2, p3, tol), p3, p2, None
    if up == "S":
        p1 = (2 * cur[0] - prev_c[0], 2 * cur[1] - prev_c[1]) if prev_c else cur
        p2, p3 = (ox + nums[0], oy + nums[1]), (ox + nums[2], oy + nums[3])
        return _flat_cubic(cur, p1, p2, p3, tol), p3, p2, None
    if up == "Q":
        p1, p2 = (ox + nums[0], oy + nums[1]), (ox + nums[2], oy + nums[3])
        return _flat_quad(cur, p1, p2, tol), p2, None, p1
    p1 = (2 * cur[0] - prev_q[0], 2 * cur[1] - prev_q[1]) if prev_q else cur
    p2 = (ox + nums[0], oy + nums[1])
    return _flat_quad(cur, p1, p2, tol), p2, None, p1


def _read_args(tokens: list[str], idx: int, count: int) -> tuple[list[float], int]:
    return [float(tokens[idx + k]) for k in range(count)], idx + count


def parse_path_d(d: str, tol: float = 0.25) -> list[tuple[Point, ...]]:
    """Convert an SVG path 'd' attribute into a list of closed polylines."""
    tokens = _TOK_RE.findall(d)
    polys: list[tuple[Point, ...]] = []
    ring: list[Point] = []
    cur = start = (0.0, 0.0)
    prev_c = prev_q = None
    cmd, i, n = "", 0, len(tokens)
    arity = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2}
    while i < n:
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
            if cmd in "Zz":
                if len(ring) >= 3:
                    polys.append(tuple(ring))
                ring, cur, prev_c, prev_q = [], start, None, None
            continue
        up = cmd.upper()
        nums, i = _read_args(tokens, i, arity[up])
        rel = cmd.islower()
        if up == "M":
            if len(ring) >= 3:
                polys.append(tuple(ring))
            cur = (cur[0] + nums[0], cur[1] + nums[1]) if rel else (nums[0], nums[1])
            start, ring, prev_c, prev_q = cur, [cur], None, None
            cmd = "l" if rel else "L"
        elif up in ("L", "H", "V"):
            nx = (cur[0] + nums[0] if rel else nums[0]) if up in ("L", "H") else cur[0]
            ny = (cur[1] + nums[-1] if rel else nums[-1]) if up in ("L", "V") else cur[1]
            cur, prev_c, prev_q = (nx, ny), None, None
            ring.append(cur)
        else:
            pts, cur, prev_c, prev_q = _step_curve(cmd, nums, cur, prev_c, prev_q, tol)
            ring.extend(pts)
    if len(ring) >= 3:
        polys.append(tuple(ring))
    return polys


def _dim(raw: str | None, fallback: float) -> float:
    if not raw:
        return fallback
    m = _NUM_RE.search(raw)
    return float(m.group(0)) if m else fallback


def _canvas_box(root: ET.Element) -> tuple[float, float, float, float]:
    vb = root.attrib.get("viewBox", "").strip()
    if vb:
        vals = [float(x) for x in _NUM_RE.findall(vb)]
        if len(vals) == 4 and vals[2] > 0 and vals[3] > 0:
            return vals[0], vals[1], vals[2], vals[3]
    return 0.0, 0.0, _dim(root.attrib.get("width"), 512.0), _dim(root.attrib.get("height"), 512.0)


def _cluster_colors(raw_colors: list[RGB], dist_thresh: float) -> tuple[tuple[RGB, ...], list[int]]:
    buckets: list[list[RGB]] = []
    mapping: list[int] = []
    t2 = dist_thresh * dist_thresh
    for rgb in raw_colors:
        best_i, best_d = -1, t2 + 1.0
        for bi, members in enumerate(buckets):
            mr = sum(c[0] for c in members) / len(members)
            mg = sum(c[1] for c in members) / len(members)
            mb = sum(c[2] for c in members) / len(members)
            d2 = (rgb[0] - mr) ** 2 + (rgb[1] - mg) ** 2 + (rgb[2] - mb) ** 2
            if d2 <= t2 and d2 < best_d:
                best_i, best_d = bi, d2
        if best_i < 0:
            best_i = len(buckets)
            buckets.append([])
        buckets[best_i].append(rgb)
        mapping.append(best_i)
    palette = tuple((round(sum(c[0] for c in m) / len(m)),
                     round(sum(c[1] for c in m) / len(m)),
                     round(sum(c[2] for c in m) / len(m))) for m in buckets)
    return palette, mapping


def _shift_polys(polys: list[tuple[Point, ...]], ox: float, oy: float) -> tuple[tuple[Point, ...],
                                                                                ...]:
    if ox == 0.0 and oy == 0.0:
        return tuple(polys)
    return tuple(tuple((x - ox, y - oy) for x, y in ring) for ring in polys)


def load_svg(svg_text: str, color_tol: float = 28.0, flat_tol: float = 0.25) -> SvgDocument:
    """Parse SVG text into flattened shapes with quantized thread colors."""
    root = ET.fromstring(svg_text)
    ox, oy, width, height = _canvas_box(root)
    root_rule = _parse_style(root.attrib.get("style", "")).get("fill-rule", "evenodd")
    raw_items: list[tuple[RGB, tuple[tuple[Point, ...], ...], str]] = []
    for elem in root.iter():
        if not elem.tag.endswith("path"):
            continue
        style = _parse_style(elem.attrib.get("style", ""))
        opacity = float(style.get("opacity", elem.attrib.get("opacity", "1")) or "1")
        if opacity < 0.08:
            continue
        rgb = parse_color(style.get("fill", elem.attrib.get("fill")))
        d = elem.attrib.get("d", "")
        if rgb is None or not d:
            continue
        polys = parse_path_d(d, tol=flat_tol)
        if not polys:
            continue
        rule = style.get("fill-rule", elem.attrib.get("fill-rule", root_rule))
        raw_items.append((rgb, _shift_polys(polys, ox, oy), rule))
    palette, ids = _cluster_colors([it[0] for it in raw_items], color_tol)
    shapes = tuple(SvgShape(i, ids[i], palette[ids[i]], it[1], it[2])
                   for i, it in enumerate(raw_items))
    return SvgDocument(width=width, height=height, palette=palette, shapes=shapes)
