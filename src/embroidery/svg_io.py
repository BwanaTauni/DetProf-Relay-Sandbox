"""SVG parser (transforms, arcs, Beziers), flattener, paint order, strokes and fill rules.

W49: one painted SVG object = one paint item. `polygons` holds the flat rings of the item:
the closed subpaths of a fill, or the centre line of a stroke. A stroke is always a paint
item of its own, so the Z-order of a fill and its outline is kept. The fill rule defaults
to `nonzero` as the SVG specification says; `fill-rule="evenodd"` switches to parity.
World transform: the canvas origin moves to (0, 0) (+X right, +Y down); the artwork is
centred in the canvas afterwards (FIT_MARGIN, regions.fit_document).
"""
from __future__ import annotations
import math, re, xml.etree.ElementTree as ET
from dataclasses import dataclass
from src.embroidery.svg_colors import SVG_NAMED_COLORS
FIT_MARGIN = 0.125      # W12: поле холста; центрирование — regions.fit_document
THIN_STROKE_PX = 1.0    # W49: обводка тоньше порога — тонкий штрих
FILL_RULE_DEFAULT = "nonzero"
FILL_RULE_NONZERO, FILL_RULE_EVENODD = "nonzero", "evenodd"
Point = tuple[float, float]; RGB = tuple[int, int, int]
Matrix = tuple[float, float, float, float, float, float]
Ring = tuple[Point, ...]; Rings = tuple[Ring, ...]
PaintItem = tuple[RGB, Rings, str, bool, bool, float]
_ID: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
_TOK_RE = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_NUM_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_TF_RE = re.compile(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)")
_SKIP = ("defs", "clipPath", "mask", "symbol", "style", "title", "desc")
_SHAPES = ("path", "rect", "circle", "ellipse", "polygon", "polyline")
_NAMED = SVG_NAMED_COLORS
@dataclass(frozen=True)
class SvgShape:
    """Painted SVG object; the order of the shapes is the paint order (Z)."""
    index: int; color_id: int; rgb: RGB
    polygons: Rings                    # closed subpaths of a fill, centre line of a stroke
    fill_rule: str = FILL_RULE_DEFAULT
    is_background: bool = False
    is_stroke: bool = False
    stroke_width: float = 0.0          # document units
@dataclass(frozen=True)
class SvgDocument:
    width: float; height: float
    palette: tuple[RGB, ...]
    shapes: tuple[SvgShape, ...]
# --- rings and winding numbers (the fill rules are built on them) --------------------
def ring_points(ring) -> list[Point]:
    """Points of a ring: a sequence of (x, y) or a Shapely Polygon (its exterior)."""
    if hasattr(ring, "exterior"):
        return [(float(x), float(y)) for x, y in ring.exterior.coords]
    return [(float(p[0]), float(p[1])) for p in ring]
def ring_winding(ring, x: float, y: float) -> int:
    """Winding number of a closed ring around the point (x, y): 0 outside."""
    pts = ring_points(ring); wind = 0
    for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
        cross = (bx - ax) * (y - ay) - (x - ax) * (by - ay)
        if ay <= y < by and cross > 0: wind += 1
        elif by <= y < ay and cross < 0: wind -= 1
    return wind
def _signed_area(pts) -> float:
    """Signed area of a closed ring: positive when the ring turns counter-clockwise."""
    if len(pts) < 3: return 0.0
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
def _interior_point(pts) -> Point:
    """A point inside a ring: the middle of the first horizontal span of the ring.

    The centroid of a concave ring can lie outside it, so a scan line is used instead: the
    middle of the first span of the ring under that line is always inside the ring.
    """
    if not pts: return (0.0, 0.0)
    ys = sorted(p[1] for p in pts)
    lo, hi = ys[0], ys[-1]
    for frac in (0.5, 0.42, 0.58, 0.34, 0.66):
        y = lo + (hi - lo) * frac
        xs = []
        for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
            if (ay <= y < by) or (by <= y < ay):
                xs.append(ax + (y - ay) * (bx - ax) / (by - ay))
        if len(xs) >= 2:
            xs.sort()
            return ((xs[0] + xs[1]) * 0.5, y)
    return (pts[0][0], pts[0][1])
def hole_hosts(rings) -> list[int]:
    """For every ring: the index of the smallest ring that contains it (-1 when none).

    A ring contains another one when every point of the inner ring lies inside the outer
    one; rings that only overlap are neighbours, not hosts.
    """
    pts = [ring_points(r) for r in rings]
    areas = [abs(_signed_area(p)) for p in pts]
    hosts = [-1] * len(rings)
    for i, inner in enumerate(pts):
        bigger = sorted((k for k in range(len(pts)) if k != i and areas[k] > areas[i]),
                        key=lambda k: areas[k])
        for j in bigger:
            if all(ring_winding(pts[j], x, y) != 0 for x, y in inner):
                hosts[i] = j
                break
    return hosts
def hole_depths(hosts) -> list[int]:
    """Nesting depth of every ring: 0 for a top ring, one more than its host."""
    depths = [0] * len(hosts)
    for i, host in enumerate(hosts):
        if host >= 0: depths[i] = depths[host] + 1
    return depths
def hole_table(rings) -> list[tuple[int, int]]:
    """(host, depth) of every ring: the nesting table of a set of rings."""
    hosts = hole_hosts(rings)
    return list(zip(hosts, hole_depths(hosts)))
# --- style, colours, lengths, gradients ---------------------------------------------
def _parse_style(text: str) -> dict[str, str]:
    return {k.strip().lower(): v.strip() for p in text.split(";") if ":" in p
            for k, v in (p.split(":", 1),)}
def parse_color(raw: str | None) -> RGB | None:
    """CSS colour (#rgb, #rrggbb, rgb(), name) as an (r, g, b) tuple; None when there is none."""
    if not raw: return None
    val = raw.strip().lower()
    if val in _NAMED: val = "#" + _NAMED[val]
    if val == "none": return None
    if val.startswith("#"):
        hx = "".join(c * 2 for c in val[1:]) if len(val) == 4 else val[1:]
        if len(hx) == 6: return int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
    if val.startswith("rgb("):
        ns = [max(0, min(255, int(float(m)))) for m in _NUM_RE.findall(val)[:3]]
        if len(ns) == 3: return ns[0], ns[1], ns[2]
    return None
def parse_length(raw: str | None, default: float) -> float:
    """Length attribute as a number (the first number of the value)."""
    m = _NUM_RE.search(str(raw)) if raw is not None else None
    return float(m.group(0)) if m else default
def _gradient_colors(root: ET.Element) -> dict[str, RGB]:
    """Average colour of every linearGradient / radialGradient with an id."""
    result = {}
    for grad in root.iter():
        if grad.tag.rsplit("}", 1)[-1] not in ("linearGradient", "radialGradient"): continue
        stops = []
        for stop in grad:
            st = _parse_style(stop.attrib.get("style", ""))
            color = parse_color(st.get("stop-color", stop.attrib.get("stop-color", "black")))
            alpha = float(st.get("stop-opacity", stop.attrib.get("stop-opacity", "1")))
            if color is not None and alpha > 0.0: stops.append((color, alpha))
        if stops and grad.attrib.get("id"):
            total = sum(a for _, a in stops)
            result[grad.attrib["id"]] = tuple(round(sum(c[i] * a for c, a in stops) / total)
                                              for i in range(3))
    return result
def _resolve_fill(fill, gradients):
    """Colour of a fill or stroke attribute (a gradient reference is averaged)."""
    return gradients.get(fill[5:-1]) if fill and fill.startswith("url(#") else parse_color(fill)
# --- transforms -----------------------------------------------------------------------
def _mat_mul(m1: Matrix, m2: Matrix) -> Matrix:
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (a1 * a2 + c1 * b2, b1 * a2 + d1 * b2, a1 * c2 + c1 * d2,
            b1 * c2 + d1 * d2, a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1)
def parse_transform(raw: str | None) -> Matrix:
    """SVG transform list -> one matrix (a, b, c, d, e, f), applied left to right."""
    if not raw: return _ID
    mat = _ID
    for kind, body in _TF_RE.findall(raw):
        v = [float(x) for x in _NUM_RE.findall(body)]
        if kind == "matrix" and len(v) >= 6: step: Matrix = (v[0], v[1], v[2], v[3], v[4], v[5])
        elif kind == "translate" and v: step = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0.0)
        elif kind == "scale" and v: step = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0.0, 0.0)
        elif kind == "rotate" and v:
            rad = math.radians(v[0]); ca, sa = math.cos(rad), math.sin(rad)
            step = (ca, sa, -sa, ca, 0.0, 0.0)
            if len(v) >= 3:                              # rotate(a cx cy) = T R T^-1
                cx, cy = v[1], v[2]
                step = _mat_mul(_mat_mul((1, 0, 0, 1, cx, cy), step), (1, 0, 0, 1, -cx, -cy))
        elif kind == "skewX" and v: step = (1, 0, math.tan(math.radians(v[0])), 1, 0.0, 0.0)
        elif kind == "skewY" and v: step = (1, math.tan(math.radians(v[0])), 0, 1, 0.0, 0.0)
        else: continue
        mat = _mat_mul(mat, step)
    return mat
# --- path data: Beziers and arcs are flattened to polylines ---------------------------
def _flat_cubic(p0: Point, p1: Point, p2: Point, p3: Point, tol: float) -> list[Point]:
    """Cubic Bezier -> polyline points (the chord error stays under `tol`)."""
    chord = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
    if chord < tol: return [p3]
    ctrl = (math.hypot(p1[0] - p0[0], p1[1] - p0[1]) + math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            + math.hypot(p3[0] - p2[0], p3[1] - p2[1]))
    steps = max(1, min(1024, int(math.ceil(math.sqrt(max(0.0, ctrl - chord) / tol) * 1.4))))
    out: list[Point] = []
    for i in range(1, steps + 1):
        t = i / steps; mt = 1.0 - t
        a, b, c, d = mt * mt * mt, 3.0 * mt * mt * t, 3.0 * mt * t * t, t * t * t
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out
def _flat_quad(p0: Point, p1: Point, p2: Point, tol: float) -> list[Point]:
    """Quadratic Bezier: the cubic with the control points a third of the way."""
    c1 = (p0[0] + 2.0 * (p1[0] - p0[0]) / 3.0, p0[1] + 2.0 * (p1[1] - p0[1]) / 3.0)
    c2 = (p2[0] + 2.0 * (p1[0] - p2[0]) / 3.0, p2[1] + 2.0 * (p1[1] - p2[1]) / 3.0)
    return _flat_cubic(p0, c1, c2, p2, tol)
def _flat_arc(p0, rx, ry, phi_deg, fa, fs, p1, tol) -> list[Point]:
    """SVG endpoint arc -> polyline points."""
    if p0 == p1: return []
    rx, ry = abs(rx), abs(ry)
    if rx < 1e-9 or ry < 1e-9: return [p1]
    phi = math.radians(phi_deg % 360.0); cp, sp = math.cos(phi), math.sin(phi)
    dx2, dy2 = (p0[0] - p1[0]) * 0.5, (p0[1] - p1[1]) * 0.5
    x1p, y1p = cp * dx2 + sp * dy2, -sp * dx2 + cp * dy2
    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1.0:
        s = math.sqrt(lam); rx, ry = rx * s, ry * s
    rx2, ry2 = rx * rx, ry * ry
    num = max(0.0, rx2 * ry2 - rx2 * y1p * y1p - ry2 * x1p * x1p)
    den = max(1e-18, rx2 * y1p * y1p + ry2 * x1p * x1p)
    coef = (-1.0 if bool(fa) == bool(fs) else 1.0) * math.sqrt(num / den)
    cxp, cyp = coef * rx * y1p / ry, -coef * ry * x1p / rx
    mx, my = (p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5
    cx, cy = cp * cxp - sp * cyp + mx, sp * cxp + cp * cyp + my
    ux, uy = (x1p - cxp) / rx, (y1p - cyp) / ry
    vx, vy = (-x1p - cxp) / rx, (-y1p - cyp) / ry
    th1 = math.atan2(uy, ux); dth = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
    if not fs and dth > 0.0: dth -= 2.0 * math.pi
    elif fs and dth < 0.0: dth += 2.0 * math.pi
    ang = max(0.02, 2.0 * math.acos(max(-1.0, 1.0 - tol / max(rx, ry, tol))))
    steps = max(2, min(2048, int(math.ceil(abs(dth) / ang))))
    return [(cx + cp * rx * math.cos(th1 + dth * k / steps) - sp * ry * math.sin(th1 + dth * k / steps),
             cy + sp * rx * math.cos(th1 + dth * k / steps) + cp * ry * math.sin(th1 + dth * k / steps))
            for k in range(1, steps)] + [p1]
def _pop_flag(tokens: list[str], idx: int) -> tuple[int, int]:
    """Arc flags may be packed ("a1 1 0 0110 0"): read one flag token."""
    if idx >= len(tokens): return 0, idx
    tok = tokens[idx]; flag = 1 if tok[0] != "0" else 0
    if len(tok) > 1:
        tokens[idx] = tok[1:]; return flag, idx
    return flag, idx + 1
def _step_curve(cmd, toks, idx, cur, pc, pq, tol):
    """One curve command: the points of the curve, the new point and the control points."""
    up, (ox, oy) = cmd.upper(), cur if cmd.islower() else (0.0, 0.0)
    if up == "A":
        if idx + 7 > len(toks): return [], cur, pc, pq, len(toks)
        rx, ry, rot = float(toks[idx]), float(toks[idx + 1]), float(toks[idx + 2])
        fa, i = _pop_flag(toks, idx + 3); fs, i = _pop_flag(toks, i)
        if i + 2 > len(toks): return [], cur, pc, pq, len(toks)
        end = (ox + float(toks[i]), oy + float(toks[i + 1]))
        return _flat_arc(cur, rx, ry, rot, fa, fs, end, tol), end, None, None, i + 2
    ar = {"C": 6, "S": 4, "Q": 4, "T": 2}[up]
    if idx + ar > len(toks): return [], cur, pc, pq, len(toks)
    ns = [float(toks[idx + k]) for k in range(ar)]
    if up == "C":
        p1, p2, p3 = (ox + ns[0], oy + ns[1]), (ox + ns[2], oy + ns[3]), (ox + ns[4], oy + ns[5])
        return _flat_cubic(cur, p1, p2, p3, tol), p3, p2, None, idx + ar
    if up == "S":
        p1 = (2 * cur[0] - pc[0], 2 * cur[1] - pc[1]) if pc else cur
        p2, p3 = (ox + ns[0], oy + ns[1]), (ox + ns[2], oy + ns[3])
        return _flat_cubic(cur, p1, p2, p3, tol), p3, p2, None, idx + ar
    if up == "Q":
        p1, p2 = (ox + ns[0], oy + ns[1]), (ox + ns[2], oy + ns[3])
        return _flat_quad(cur, p1, p2, tol), p2, None, p1, idx + ar
    p1 = (2 * cur[0] - pq[0], 2 * cur[1] - pq[1]) if pq else cur
    p2 = (ox + ns[0], oy + ns[1])
    return _flat_quad(cur, p1, p2, tol), p2, None, p1, idx + ar
def parse_path_d(d: str | None, tol: float = 0.25) -> list[Ring]:
    """Flatten an SVG path 'd' into rings, one per subpath. Malformed data gives no rings."""
    toks, polys, ring = _TOK_RE.findall(d or ""), [], []
    cur = start = (0.0, 0.0); pc = pq = None; cmd, i = "", 0
    while i < len(toks):
        if toks[i].isalpha(): cmd = toks[i]; i += 1
        if not cmd: break
        up, rel = cmd.upper(), cmd.islower()
        if up == "Z":
            if len(ring) >= 2: polys.append(tuple(ring))
            ring, cur, pc, pq, cmd = [], start, None, None, ""
            continue
        if up == "M":
            if len(ring) >= 2: polys.append(tuple(ring))
            if i + 2 > len(toks): break
            x, y = float(toks[i]), float(toks[i + 1]); i += 2
            cur = (cur[0] + x, cur[1] + y) if rel else (x, y)
            start, ring, pc, pq, cmd = cur, [cur], None, None, ("l" if rel else "L")
        elif up in ("L", "H", "V"):
            k = 2 if up == "L" else 1
            if i + k > len(toks): break
            ns = [float(toks[i + j]) for j in range(k)]; i += k
            nx = (cur[0] + ns[0] if rel else ns[0]) if up in ("L", "H") else cur[0]
            ny = (cur[1] + ns[-1] if rel else ns[-1]) if up in ("L", "V") else cur[1]
            cur, pc, pq = (nx, ny), None, None
            ring.append(cur)
        else:
            pts, cur, pc, pq, i = _step_curve(cmd, toks, i, cur, pc, pq, tol)
            ring.extend(pts)
    if len(ring) >= 2: polys.append(tuple(ring))
    return polys
# --- elements -> rings ----------------------------------------------------------------
def _canvas_box(root: ET.Element) -> tuple[float, float, float, float]:
    """(ox, oy, width, height) of the SVG canvas: the viewBox, else the width/height."""
    vals = [float(x) for x in _NUM_RE.findall(root.attrib.get("viewBox", ""))]
    if len(vals) == 4 and vals[2] > 0 and vals[3] > 0: return vals[0], vals[1], vals[2], vals[3]
    def dim(k: str) -> float:
        m = _NUM_RE.search(root.attrib.get(k, ""))
        return float(m.group(0)) if m else 512.0
    return 0.0, 0.0, dim("width"), dim("height")
def _close_ring(ring) -> Ring:
    """Closed ring: the first point repeated at the end."""
    pts = tuple((float(p[0]), float(p[1])) for p in ring)
    return pts if len(pts) > 2 and pts[0] == pts[-1] else pts + pts[:1]
def _is_closed(ring) -> bool:
    return len(ring) > 2 and math.hypot(ring[0][0] - ring[-1][0], ring[0][1] - ring[-1][1]) < 1e-6
def _ellipse_ring(cx: float, cy: float, rx: float, ry: float, tol: float) -> Ring:
    """Circle or ellipse as a closed ring of `n` points."""
    n = max(12, min(2048, int(math.ceil(math.pi * math.sqrt(max(rx, ry, 1) / max(tol, 0.01))))))
    pts = tuple((cx + rx * math.cos(i * math.tau / n), cy + ry * math.sin(i * math.tau / n))
                for i in range(n))
    return pts + pts[:1]
def _round_rect(x, y, w, h, rx, ry, tol) -> Ring:
    """Rectangle with rounded corners: four quarter arcs, flattened."""
    n = max(3, min(512, int(math.ceil(0.5 * math.pi * math.sqrt(max(rx, ry, 1) / max(tol, 0.01))))))
    ring: list[Point] = []
    for cx, cy, a0 in ((x + w - rx, y + ry, -0.5), (x + w - rx, y + h - ry, 0.0),
                       (x + rx, y + h - ry, 0.5), (x + rx, y + ry, 1.0)):
        for k in range(n + 1):
            th = (a0 + 0.5 * k / n) * math.pi
            ring.append((cx + rx * math.cos(th), cy + ry * math.sin(th)))
    return tuple(ring + ring[:1])
def _primitive_polys(elem, tag, tol) -> list[Ring]:
    """Rings of one SVG primitive in element units (path, polygon, polyline, rect, circle)."""
    if tag == "path": return parse_path_d(elem.get("d", ""), tol=tol)
    if tag in ("polygon", "polyline"):
        nums = iter(map(float, _NUM_RE.findall(elem.get("points", ""))))
        pts = list(zip(nums, nums))
        if len(pts) > 2 and (tag == "polygon" or _is_closed(pts)) and pts[-1] != pts[0]:
            pts.append(pts[0])
        return [tuple(pts)] if len(pts) > 1 else []
    if tag == "rect":
        x, y = parse_length(elem.get("x"), 0.0), parse_length(elem.get("y"), 0.0)
        w, h = parse_length(elem.get("width"), 0.0), parse_length(elem.get("height"), 0.0)
        if w <= 0 or h <= 0: return []
        rx, ry = parse_length(elem.get("rx"), -1.0), parse_length(elem.get("ry"), -1.0)
        rx, ry = max(0.0, min(rx, w * 0.5)), max(0.0, min(ry, h * 0.5))
        if rx < 1e-9 or ry < 1e-9:
            return [((x, y), (x + w, y), (x + w, y + h), (x, y + h))]
        return [_round_rect(x, y, w, h, rx, ry, tol)]
    cx, cy = parse_length(elem.get("cx"), 0.0), parse_length(elem.get("cy"), 0.0)
    r = parse_length(elem.get("r"), 0.0)
    rx = r if tag == "circle" else parse_length(elem.get("rx"), 0.0)
    ry = r if tag == "circle" else parse_length(elem.get("ry"), 0.0)
    if rx <= 0 or ry <= 0: return []
    return [_ellipse_ring(cx, cy, rx, ry, tol)]
def _elem_tol(elem, base: float) -> float:
    """W13: допуск флаттенизации по размеру элемента (оценка по числам атрибутов)."""
    vals = [float(x) for x in _NUM_RE.findall(" ".join(elem.attrib.get(k, "") for k in
            ("d", "points", "x", "y", "width", "height", "cx", "cy", "r", "rx", "ry")))]
    if len(vals) < 2: return base
    return min(base, max((max(vals) - min(vals)) * 0.02, 1e-3))
# --- paint items: the fill and the stroke of every element, in document order ---------
def _is_background(rings, canvas) -> bool:
    """True when the geometry covers all four canvas corners (the fabric under the artwork)."""
    box = [p for ring in rings for p in ring]
    cw, ch = canvas
    return all(any(abs(px - x) < 0.5 and abs(py - y) < 0.5 for px, py in box)
               for x, y in ((0, 0), (cw, 0), (cw, ch), (0, ch)))
def _fill_item(rgb, rings, rule, canvas, out) -> None:
    """Fill paint of a primitive: every subpath is closed, as the SVG specification says."""
    closed = [_close_ring(r) for r in rings]
    closed = [r for r in closed if len(r) >= 4] or closed
    if rgb is not None and closed:
        out.append((rgb, tuple(closed), rule, _is_background(closed, canvas), False, 0.0))
def _stroke_item(elem, st, stroke, gradients, rings, mat_scale, out) -> None:
    """Stroke paint of a primitive, always a paint item of its own (the Z-order is kept).

    The rings of a stroke are its centre line: a thin stroke stays a line and never becomes
    a filled shape. The machine paints the band of that line (regions._piece_masks).
    A stroke in the colour of the fabric is invisible on it and is dropped (W09).
    """
    sc = _resolve_fill(stroke, gradients)
    width = parse_length(st.get("stroke-width", elem.get("stroke-width")), 1.0) * mat_scale
    if sc is None or width <= 0.0 or not rings: return
    if any(item[0] == sc and item[3] for item in out): return   # W09: the fabric colour
    centre = tuple(tuple((float(p[0]), float(p[1])) for p in r) for r in rings)
    out.append((sc, centre, FILL_RULE_NONZERO, False, True, float(width)))
def _walk_primitive(elem, tag, st, fill, stroke, rule, mat, flat_tol, gradients, canvas, out) -> None:
    """Filled area first, then its stroke: both keep the document paint order."""
    polys = _primitive_polys(elem, tag, _elem_tol(elem, flat_tol))
    if not polys: return
    a, b, c, d, e, f = mat
    tf = [tuple((a * x + c * y + e, b * x + d * y + f) for x, y in r) for r in polys]
    _fill_item(_resolve_fill(fill, gradients), tf, rule, canvas, out)
    _stroke_item(elem, st, stroke, gradients, tf, math.sqrt(abs(a * d - b * c)), out)
_USE_NODE_LIMIT = 1024 * 16  # Allow sixteen visited nodes per reference at the total reference limit.
def _walk(elem, pmat, fill, stroke, rule, op, flat_tol, gradients, canvas, out, refs, stack=()) -> None:
    """Depth-first walk in document order: groups inherit fill, stroke and fill rule.
    `display="none"` is skipped and an accumulated opacity below 0.08 is invisible."""
    if stack and next(refs[2], None) is None:
        raise ValueError("SVG use expanded node limit")
    tag = elem.tag.rsplit("}", 1)[-1]
    if tag in _SKIP: return
    st = _parse_style(elem.attrib.get("style", ""))
    if st.get("display", elem.attrib.get("display")) == "none": return
    op *= float(st.get("opacity", elem.attrib.get("opacity", "1")) or "1")
    if op < 0.08: return
    mat = _mat_mul(pmat, parse_transform(elem.attrib.get("transform")))
    fill = st.get("fill", elem.get("fill", fill)); stroke = st.get("stroke", elem.get("stroke", stroke))
    declared = st.get("fill-rule", elem.get("fill-rule", rule))
    rule = FILL_RULE_EVENODD if declared == FILL_RULE_EVENODD else FILL_RULE_NONZERO
    if tag == "use":
        ids, budget, _ = refs
        href = elem.get("href", elem.get("{http://www.w3.org/1999/xlink}href", ""))
        if not href.startswith("#") or not href[1:]:
            raise ValueError("SVG use requires a local fragment")
        target = ids.get(href[1:])
        if target is None or target.tag.rsplit("}", 1)[-1] not in (*_SHAPES, "g", "use"):
            raise ValueError("SVG use target missing or unsupported")
        if href in stack or len(stack) >= 16 or budget[0] <= 0:
            raise ValueError("SVG use cycle or expansion limit")
        budget[0] -= 1
        mat = _mat_mul(mat, (1, 0, 0, 1, parse_length(elem.get("x"), 0), parse_length(elem.get("y"), 0)))
        _walk(target, mat, fill, stroke, rule, op, flat_tol, gradients, canvas, out, refs, (*stack, href))
        return
    if tag in _SHAPES:
        _walk_primitive(elem, tag, st, fill, stroke, rule, mat, flat_tol, gradients, canvas, out)
        return
    for child in elem:
        _walk(child, mat, fill, stroke, rule, op, flat_tol, gradients, canvas, out, refs, stack)
# --- document --------------------------------------------------------------------------
def _sanitize_svg(text: str) -> str:
    """Drop BOM, NUL and zero-width characters and anything after the closing svg tag."""
    text = text.replace("\ufeff", "").replace("\u200b", "").replace("\x00", "")
    end = re.search(r"</svg\s*>", text, re.IGNORECASE)
    return text[:end.end()] if end else text
def _root_rule(root: ET.Element) -> str:
    """Document default fill rule: the root declaration, else the SVG default `nonzero`."""
    declared = _parse_style(root.attrib.get("style", "")).get(
        "fill-rule", root.attrib.get("fill-rule", FILL_RULE_DEFAULT))
    return FILL_RULE_EVENODD if declared == FILL_RULE_EVENODD else FILL_RULE_NONZERO
def paint_items(svg_text: str, flat_tol: float = 0.25) -> tuple[float, float, list[PaintItem]]:
    """Flatten SVG text into (width, height, paint items) in document paint order.

    A paint item is (rgb, rings, fill rule, is background, is stroke, stroke width).
    """
    root = ET.fromstring(_sanitize_svg(svg_text))
    ox, oy, width, height = _canvas_box(root)
    out: list[PaintItem] = []
    curve_tol = min(flat_tol, min(width, height) / 1200.0 * 0.25)
    refs = ({e.get("id"): e for e in root.iter() if e.get("id")}, [1024], iter(range(_USE_NODE_LIMIT)))
    _walk(root, (1.0, 0.0, 0.0, 1.0, -ox, -oy), None, None, _root_rule(root), 1.0,
          curve_tol, _gradient_colors(root), (width, height), out, refs)
    return width, height, out
def _document_from(width: float, height: float, raw: list[PaintItem]) -> SvgDocument:
    """Paint items -> shapes: the palette keeps the order of the first paint of a colour."""
    palette = list(dict.fromkeys(it[0] for it in raw))
    shapes = tuple(SvgShape(n, palette.index(it[0]), it[0], it[1], it[2], it[3], it[4], it[5])
                   for n, it in enumerate(raw))
    return SvgDocument(width=width, height=height, palette=tuple(palette), shapes=shapes)
def load_svg(svg_text: str, color_tol: float = 28.0, flat_tol: float = 0.25) -> SvgDocument:
    """Parse SVG text into a fitted SvgDocument; the shapes keep their paint order (Z)."""
    width, height, raw = paint_items(svg_text, flat_tol)
    doc = _document_from(width, height, raw)
    from src.embroidery.regions import fit_document  # W13: единственная реализация центрирования
    return fit_document(doc)
