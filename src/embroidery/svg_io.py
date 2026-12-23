"""Pure-stdlib SVG parser (transforms, arcs, Beziers), flattener, and color clustering."""
from __future__ import annotations
import math, re, xml.etree.ElementTree as ET; from dataclasses import dataclass, replace
from src.embroidery.svg_colors import SVG_NAMED_COLORS
Point=tuple[float,float]; RGB=tuple[int,int,int]; Matrix=tuple[float,float,float,float,float,float]
_ID: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
_TOK_RE = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_NUM_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_TF_RE = re.compile(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)")
_SKIP = ("defs", "clipPath", "mask", "symbol", "style", "title", "desc")
_NAMED = SVG_NAMED_COLORS
@dataclass(frozen=True)
class SvgShape:
    index: int; color_id: int; rgb: RGB; polygons: tuple[tuple[Point, ...], ...]
    fill_rule: str; is_background: bool = False
@dataclass(frozen=True)
class SvgDocument:
    width: float; height: float; palette: tuple[RGB, ...]; shapes: tuple[SvgShape, ...]
def _parse_style(text: str) -> dict[str, str]:
    return {k.strip().lower(): v.strip() for p in text.split(";") if ":" in p
            for k, v in (p.split(":", 1),)}
def parse_color(raw: str | None) -> RGB | None:
    if not raw: return None
    val = raw.strip().lower()
    if val in _NAMED: val = "#" + _NAMED[val]
    if val == "none": return None
    if val.startswith("#"):
        hx = "".join(c * 2 for c in val[1:]) if len(val) == 4 else val[1:]
        if len(hx) == 6: return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16))
    if val.startswith("rgb("):
        ns = [max(0, min(255, int(float(m)))) for m in _NUM_RE.findall(val)[:3]]
        if len(ns) == 3: return (ns[0], ns[1], ns[2])
    return None
def _gradient_colors(root: ET.Element) -> dict[str, RGB]:
    result = {}
    for grad in root.iter():
        if grad.tag.rsplit("}", 1)[-1] not in ("linearGradient", "radialGradient"):
            continue
        stops = []
        for stop in grad:
            st = _parse_style(stop.attrib.get("style", ""))
            color = parse_color(st.get("stop-color", stop.attrib.get("stop-color", "black")))
            alpha = float(st.get("stop-opacity", stop.attrib.get("stop-opacity", "1")))
            if color is not None and alpha > 0.0: stops.append((color, alpha))
        if stops and grad.attrib.get("id"):
            total = sum(a for _, a in stops)
            result[grad.attrib["id"]] = tuple(round(sum(c[i]*a for c,a in stops)/total)
                                                for i in range(3))
    return result
def _resolve_fill(fill, gradients):
    return gradients.get(fill[5:-1]) if fill and fill.startswith("url(#") else parse_color(fill)
def _mat_mul(m1: Matrix, m2: Matrix) -> Matrix:
    a1, b1, c1, d1, e1, f1 = m1; a2, b2, c2, d2, e2, f2 = m2
    return (a1 * a2 + c1 * b2, b1 * a2 + d1 * b2, a1 * c2 + c1 * d2,
            b1 * c2 + d1 * d2, a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1)
def parse_transform(raw: str | None) -> Matrix:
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
            if len(v) >= 3:
                cx, cy = v[1], v[2]
                step = _mat_mul(_mat_mul((1, 0, 0, 1, cx, cy), step), (1, 0, 0, 1, -cx, -cy))
        elif kind == "skewX" and v: step = (1, 0, math.tan(math.radians(v[0])), 1, 0.0, 0.0)
        elif kind == "skewY" and v: step = (1, math.tan(math.radians(v[0])), 0, 1, 0.0, 0.0)
        else: continue
        mat = _mat_mul(mat, step)
    return mat
def _flat_cubic(p0: Point, p1: Point, p2: Point, p3: Point, tol: float) -> list[Point]:
    chord = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
    if chord < tol: return [p3]
    ctrl = (math.hypot(p1[0] - p0[0], p1[1] - p0[1]) + math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            + math.hypot(p3[0] - p2[0], p3[1] - p2[1]))
    steps = max(1, min(48, int(math.ceil(math.sqrt(max(0.0, ctrl - chord) / tol) * 1.4))))
    out: list[Point] = []
    for i in range(1, steps + 1):
        t = i / steps; mt = 1.0 - t
        a, b, c, d = mt * mt * mt, 3.0 * mt * mt * t, 3.0 * mt * t * t, t * t * t
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out
def _flat_quad(p0: Point, p1: Point, p2: Point, tol: float) -> list[Point]:
    c1 = (p0[0] + 2.0 * (p1[0] - p0[0]) / 3.0, p0[1] + 2.0 * (p1[1] - p0[1]) / 3.0)
    c2 = (p2[0] + 2.0 * (p1[0] - p2[0]) / 3.0, p2[1] + 2.0 * (p1[1] - p2[1]) / 3.0)
    return _flat_cubic(p0, c1, c2, p2, tol)
def _flat_arc(p0, rx, ry, phi_deg, fa, fs, p1, tol):
    if p0 == p1: return []
    rx, ry = abs(rx), abs(ry)
    if rx < 1e-9 or ry < 1e-9: return [p1]
    phi = math.radians(phi_deg % 360.0); cp, sp = math.cos(phi), math.sin(phi)
    dx2, dy2 = (p0[0] - p1[0]) * 0.5, (p0[1] - p1[1]) * 0.5
    x1p, y1p = cp * dx2 + sp * dy2, -sp * dx2 + cp * dy2
    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1.0:
        s = math.sqrt(lam); rx *= s; ry *= s
    rx2, ry2 = rx * rx, ry * ry; num = max(0.0, rx2 * ry2 - rx2 * y1p * y1p - ry2 * x1p * x1p)
    den = max(1e-18, rx2 * y1p * y1p + ry2 * x1p * x1p)
    coef = (-1.0 if bool(fa) == bool(fs) else 1.0) * math.sqrt(num / den)
    cxp, cyp = coef * rx * y1p / ry, -coef * ry * x1p / rx
    mx, my = (p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5
    cx, cy = cp * cxp - sp * cyp + mx, sp * cxp + cp * cyp + my
    ux, uy, vx, vy = (x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry
    th1, dth = math.atan2(uy, ux), math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
    if not fs and dth > 0.0: dth -= 2.0 * math.pi
    elif fs and dth < 0.0: dth += 2.0 * math.pi
    ang_s = max(0.02, 2.0 * math.acos(max(-1.0, 1.0 - tol / max(rx, ry, tol))))
    steps = max(2, min(128, int(math.ceil(abs(dth) / ang_s))))
    return [(cx + cp * rx * math.cos(th) - sp * ry * math.sin(th),
             cy + sp * rx * math.cos(th) + cp * ry * math.sin(th))
            for k in range(1, steps) for th in (th1 + dth * k / steps,)] + [p1]
def _pop_flag(tokens: list[str], idx: int) -> tuple[int, int]:
    tok = tokens[idx]; flag = 1 if tok[0] != "0" else 0
    if len(tok) > 1:
        tokens[idx] = tok[1:]; return flag, idx
    return flag, idx + 1
def _step_curve(cmd, toks, idx, cur, pc, pq, tol):
    up, (ox, oy) = cmd.upper(), cur if cmd.islower() else (0.0, 0.0)
    if up == "A":
        rx, ry, rot = float(toks[idx]), float(toks[idx + 1]), float(toks[idx + 2])
        fa, i = _pop_flag(toks, idx + 3); fs, i = _pop_flag(toks, i)
        end = (ox + float(toks[i]), oy + float(toks[i + 1]))
        return _flat_arc(cur, rx, ry, rot, fa, fs, end, tol), end, None, None, i + 2
    ar = {"C": 6, "S": 4, "Q": 4, "T": 2}[up]; ns = [float(toks[idx + k]) for k in range(ar)]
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
    p1 = (2 * cur[0] - pq[0], 2 * cur[1] - pq[1]) if pq else cur; p2 = (ox + ns[0], oy + ns[1])
    return _flat_quad(cur, p1, p2, tol), p2, None, p1, idx + ar
def parse_path_d(d: str, tol: float = 0.25) -> list[tuple[Point, ...]]:
    toks, polys, ring = _TOK_RE.findall(d), [], []; cur = start = (0.0, 0.0)
    pc = pq = None; cmd, i = "", 0
    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]; i += 1
            if cmd in "Zz":
                if len(ring) >= 2: polys.append(tuple(ring))
                ring, cur, pc, pq = [], start, None, None
            continue
        up, rel = cmd.upper(), cmd.islower()
        if up == "M":
            if len(ring) >= 2: polys.append(tuple(ring))
            x, y = float(toks[i]), float(toks[i + 1]); i += 2
            cur = (cur[0] + x, cur[1] + y) if rel else (x, y)
            start, ring, pc, pq, cmd = cur, [cur], None, None, ("l" if rel else "L")
        elif up in ("L", "H", "V"):
            k = 2 if up == "L" else 1; ns = [float(toks[i + j]) for j in range(k)]; i += k
            nx = (cur[0] + ns[0] if rel else ns[0]) if up in ("L", "H") else cur[0]
            ny = (cur[1] + ns[-1] if rel else ns[-1]) if up in ("L", "V") else cur[1]
            cur, pc, pq = (nx, ny), None, None; ring.append(cur)
        else:
            pts, cur, pc, pq, i = _step_curve(cmd, toks, i, cur, pc, pq, tol); ring.extend(pts)
    if len(ring) >= 2: polys.append(tuple(ring))
    return polys
def _canvas_box(root: ET.Element) -> tuple[float, float, float, float]:
    vals = [float(x) for x in _NUM_RE.findall(root.attrib.get("viewBox", ""))]
    if len(vals) == 4 and vals[2] > 0 and vals[3] > 0:
        return vals[0], vals[1], vals[2], vals[3]
    def dim(k: str) -> float:
        m = _NUM_RE.search(root.attrib.get(k, "")); return float(m.group(0)) if m else 512.0
    return 0.0, 0.0, dim("width"), dim("height")
def _cluster_colors(raw: list[RGB], dist_thresh: float) -> tuple[tuple[RGB, ...], list[int]]:
    """Map identical fills together but never merge distinct SVG color zones."""
    palette = list(dict.fromkeys(raw))
    return tuple(palette), [palette.index(rgb) for rgb in raw]
def _stroke_polys(rings, width, elem):
    half=max(.05,width*.5);closed=elem.tag[-4:]=="rect" or "z" in elem.get("d","").lower();out=[]
    for ring in rings:
        for a,b in zip(ring,ring[1:]+(ring[:1] if closed else ())):
            dx,dy=b[0]-a[0],b[1]-a[1]; length=math.hypot(dx,dy)
            if length<1e-9: continue
            nx,ny=-dy*half/length,dx*half/length
            out.append(((a[0]+nx,a[1]+ny),(b[0]+nx,b[1]+ny),(b[0]-nx,b[1]-ny),(a[0]-nx,a[1]-ny)))
    return tuple(out)
def _primitive_polys(elem, tag, tol):
    if tag == "path": return parse_path_d(elem.get("d", ""), tol=tol)
    if tag in ("polygon", "polyline"):
        nums=iter(map(float,_NUM_RE.findall(elem.get("points", "")))); pts=list(zip(nums,nums))
        if tag == "polygon" and len(pts)>2 and pts[-1]!=pts[0]: pts.append(pts[0])
        return [tuple(pts)] if len(pts)>1 else []
    if tag == "rect":
        x,y,w,h=(float(elem.get(k,0)) for k in ("x","y","width","height"))
        return [((x,y),(x+w,y),(x+w,y+h),(x,y+h))] if w>0 and h>0 else []
    cx,cy=float(elem.get("cx",0)),float(elem.get("cy",0));r=float(elem.get("r",0))
    rx,ry=(r,r) if tag=="circle" else (float(elem.get("rx",0)),float(elem.get("ry",0)))
    n=max(12,min(128,int(math.ceil(math.pi*math.sqrt(max(rx,ry,1)/max(tol,.01))))))
    ring=tuple((cx+rx*math.cos(i*math.tau/n),cy+ry*math.sin(i*math.tau/n)) for i in range(n))
    return [ring] if rx>0 and ry>0 else []
def _walk(elem, pmat, fill, stroke, rule, op, flat_tol, gradients, canvas, out):
    tag = elem.tag.rsplit("}", 1)[-1]
    if tag in _SKIP: return
    st = _parse_style(elem.attrib.get("style", ""))
    if st.get("display", elem.attrib.get("display")) == "none": return
    op *= float(st.get("opacity", elem.attrib.get("opacity", "1")) or "1")
    if op < 0.08: return
    mat = _mat_mul(pmat, parse_transform(elem.attrib.get("transform")))
    fill=st.get("fill",elem.get("fill",fill)); stroke=st.get("stroke",elem.get("stroke",stroke))
    rule = st.get("fill-rule", elem.attrib.get("fill-rule", rule))
    if tag in ("path", "rect", "circle", "ellipse", "polygon", "polyline"):
        rgb = _resolve_fill(fill, gradients)
        if polys := _primitive_polys(elem, tag, flat_tol):
            a,b,c,dm,e,f=mat; tf=tuple(tuple((a*x+c*y+e,b*x+dm*y+f) for x,y in r) for r in polys)
            if rgb is None and stroke:
                rgb=_resolve_fill(stroke,gradients)
                width=float(_NUM_RE.findall(st.get("stroke-width",elem.get("stroke-width","1")))[0])
                tf=_stroke_polys(tf,width*math.sqrt(abs(a*dm-b*c)),elem); rule="nonzero"
            if rgb is not None and tf:
                box=[p for ring in tf for p in ring]
                cw,ch=canvas; corners=((0,0),(cw,0),(cw,ch),(0,ch))
                bg=all(any(abs(px-x)<.5 and abs(py-y)<.5 for px,py in box)
                       for x,y in corners)
                out.append((rgb,tf,rule,bg))
            sc=_resolve_fill(stroke,gradients)
            w=float(_NUM_RE.findall(st.get("stroke-width",elem.get("stroke-width","1")))[0])
            if (sc and fill and fill.lower()!="none" and _resolve_fill(fill,gradients)
                    and w>0.0 and not any(item[0]==sc and item[3] for item in out)):  # W09: hairline — вектор
                out.append((sc,_stroke_polys(tf,w*math.sqrt(abs(a*dm-b*c)),elem),"nonzero",False))
        return
    for child in elem: _walk(child,mat,fill,stroke,rule,op,flat_tol,gradients,canvas,out)
def _sanitize_svg(text: str) -> str:
    text=text.replace("\ufeff", "").replace("\u200b", "").replace("\x00", "")
    end=re.search(r"</svg\s*>",text,re.IGNORECASE)
    return text[:end.end()] if end else text
FIT_MARGIN = 0.125  # W12: поле холста 10–15 % с каждой стороны
def _fit_to_canvas(shapes: tuple[SvgShape, ...], width: float, height: float,
                   margin: float = FIT_MARGIN) -> tuple[SvgShape, ...]:
    """W11/W12: истинный bbox векторов -> центр холста с полем margin; фон не трогаем."""
    pts = [p for s in shapes if not s.is_background for ring in s.polygons for p in ring]
    if not pts or width <= 0 or height <= 0:
        return shapes
    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
    y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
    bw, bh = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
    k = min(width * (1 - 2 * margin) / bw, height * (1 - 2 * margin) / bh)
    dx, dy = (width - bw * k) / 2 - x0 * k, (height - bh * k) / 2 - y0 * k
    def move(ring):
        return tuple((p[0] * k + dx, p[1] * k + dy) for p in ring)
    return tuple(s if s.is_background else replace(s, polygons=tuple(move(r) for r in s.polygons))
                 for s in shapes)


def load_svg(svg_text: str, color_tol: float = 28.0, flat_tol: float = 0.25) -> SvgDocument:
    root=ET.fromstring(_sanitize_svg(svg_text)); ox,oy,width,height=_canvas_box(root)
    rule = _parse_style(root.attrib.get("style", "")).get("fill-rule", "evenodd")
    raw: list[tuple[RGB, tuple[tuple[Point, ...], ...], str, bool]] = []
    grads = _gradient_colors(root); curve_tol = min(flat_tol, min(width, height) / 1200.0 * 0.25)
    _walk(root, (1.0, 0.0, 0.0, 1.0, -ox, -oy), None, None, rule, 1.0,
          curve_tol, grads, (width, height), raw)
    palette, ids = _cluster_colors([it[0] for it in raw], color_tol)
    shapes=tuple(SvgShape(n,ids[n],palette[ids[n]],*item[1:])
                 for n,item in enumerate(raw))
    shapes=_fit_to_canvas(shapes, width, height)
    return SvgDocument(width=width, height=height, palette=palette, shapes=shapes)
