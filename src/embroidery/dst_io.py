"""Tajima DST binary embroidery format exporter and lossless verification reader."""
from __future__ import annotations
import math
from pathlib import Path
from src.embroidery.planner import StitchPlan, machine_stitches, tech_summary
from src.embroidery.satin import KIND_SATIN, Stitch
from src.embroidery.dst_routes import order_for_dst, can_hidden_travel, split_dst_delta
_HEADER_SIZE = 512; _MAX_STEP = 121
_FLAG_STITCH = 0x03
_FLAG_JUMP = 0x83
_FLAG_COLOR = 0xC3
_FLAG_END = 0xF3
_X_BITS = ((40, 81, 2, 0x04, 0x08), (13, 27, 1, 0x04, 0x08), (4, 9, 0, 0x04, 0x08),
           (1, 3, 1, 0x01, 0x02), (0, 1, 0, 0x01, 0x02))
_Y_BITS = ((40, 81, 2, 0x20, 0x10), (13, 27, 1, 0x20, 0x10), (4, 9, 0, 0x20, 0x10),
           (1, 3, 1, 0x80, 0x40), (0, 1, 0, 0x80, 0x40))
def encode_record(dx: int, dy: int, flag: int = _FLAG_STITCH) -> bytes:
    if not (-_MAX_STEP <= dx <= _MAX_STEP and -_MAX_STEP <= dy <= _MAX_STEP):
        raise ValueError(f"DST delta out of range [-121, 121]: ({dx}, {dy})")
    b = [0, 0, flag]
    for thresh, val, bi, pos_m, neg_m in _X_BITS:
        if dx > thresh:
            b[bi] |= pos_m; dx -= val
        elif dx < -thresh:
            b[bi] |= neg_m; dx += val
    for thresh, val, bi, pos_m, neg_m in _Y_BITS:
        if dy > thresh:
            b[bi] |= pos_m; dy -= val
        elif dy < -thresh:
            b[bi] |= neg_m; dy += val
    return bytes(b)
def decode_record(rec: bytes | memoryview) -> tuple[int, int, str]:
    b0, b1, b2 = rec[0], rec[1], rec[2]
    if b2 == _FLAG_END and b0 == 0 and b1 == 0:
        return 0, 0, "end"
    dx = ((1 if b0 & 0x01 else 0) - (1 if b0 & 0x02 else 0)
          + (9 if b0 & 0x04 else 0) - (9 if b0 & 0x08 else 0)
          + (3 if b1 & 0x01 else 0) - (3 if b1 & 0x02 else 0)
          + (27 if b1 & 0x04 else 0) - (27 if b1 & 0x08 else 0)
          + (81 if b2 & 0x04 else 0) - (81 if b2 & 0x08 else 0))
    dy = ((1 if b0 & 0x80 else 0) - (1 if b0 & 0x40 else 0)
          + (9 if b0 & 0x20 else 0) - (9 if b0 & 0x10 else 0)
          + (3 if b1 & 0x80 else 0) - (3 if b1 & 0x40 else 0)
          + (27 if b1 & 0x20 else 0) - (27 if b1 & 0x10 else 0)
          + (81 if b2 & 0x20 else 0) - (81 if b2 & 0x10 else 0))
    kind = "color" if (b2 & 0x40) else ("jump" if (b2 & 0x80) else "stitch")
    return dx, dy, kind
def _fmt_signed(val: int) -> str:
    sign = "-" if val < 0 else "+"
    return f"{sign}{abs(val):5d}"
def _build_header(label: str, count: int, colors: int,
                  bounds: tuple[int, int, int, int], end_xy: tuple[int, int]) -> bytes:
    clean = "".join(ch if 32 <= ord(ch) < 127 else "_" for ch in label)[:16]
    min_x, max_x, min_y, max_y = bounds
    fields = (
        f"LA:{clean:<16}\r",
        f"ST:{min(9999999, count):7d}\r",
        f"CO:{min(999, max(0, colors)):3d}\r",
        f"+X:{max(0, max_x):5d}\r",
        f"-X:{max(0, -min_x):5d}\r",
        f"+Y:{max(0, max_y):5d}\r",
        f"-Y:{max(0, -min_y):5d}\r",
        f"AX:{_fmt_signed(end_xy[0])}\r",
        f"AY:{_fmt_signed(end_xy[1])}\r",
        "MX:+    0\r",
        "MY:+    0\r",
        "PD:******\r",
    )
    head = "".join(fields).encode("ascii") + b"\x1a"
    if len(head) > _HEADER_SIZE:
        raise ValueError("DST header exceeds 512 bytes")
    return head + b" " * (_HEADER_SIZE - len(head))
def _emit_move(body: bytearray, dx: int, dy: int, jump: bool) -> int:
    span = max(abs(dx), abs(dy))
    if span == 0:
        return 0
    steps = (span + _MAX_STEP - 1) // _MAX_STEP
    flag = _FLAG_JUMP if (jump or steps > 1) else _FLAG_STITCH
    rx = ry = 0
    for i in range(1, steps + 1):
        nx = round(dx * i / steps)
        ny = round(dy * i / steps)
        body.extend(encode_record(nx - rx, ny - ry, flag))
        rx, ry = nx, ny
    return steps
def _order_for_dst(plan: StitchPlan, minimize_stops: bool,
                   stitches: tuple[Stitch, ...]) -> list[Stitch]:
    if not minimize_stops:
        return list(stitches)
    return order_for_dst(plan, minimize_stops, stitches)
def _tie(body: bytearray) -> int:
    for dx, dy in ((5, 0), (-3, 4), (-2, -4)):
        body.extend(encode_record(dx, dy, _FLAG_STITCH))
    return 3
def _trim(body: bytearray) -> int:
    body.extend(encode_record(0, 0, _FLAG_JUMP) * 3)
    return 3
def _encode_body(plan: StitchPlan, mm_per_px: float, minimize_stops: bool
                 ) -> tuple[bytearray, tuple[int, int, int, int],
                            tuple[int, int, int, int], tuple[int, int], float]:
    scale = mm_per_px * 10.0
    stitches = machine_stitches(plan, mm_per_px)
    items = _order_for_dst(plan, minimize_stops, stitches)
    ox, oy, body = plan.width * 0.5, plan.height * 0.5, bytearray()
    cx = cy = min_x = max_x = min_y = max_y = n_st = n_jp = n_co = trims = 0
    cur_cid: int | None = None
    cur_rid: int | None = None
    thread_units = 0.0
    for i, st in enumerate(items):
        sx0, sy0 = round((st.x0 - ox) * scale), -round((st.y0 - oy) * scale)
        sx1, sy1 = round((st.x1 - ox) * scale), -round((st.y1 - oy) * scale)
        hidden = can_hidden_travel(plan, cur_rid, st.region_id,
                                   (ox + cx / scale, oy - cy / scale),
                                   (st.x0, st.y0), 6.5 / mm_per_px)
        cx, cy, n_st, n_jp, n_co, trims, thread_units = _route_start(
            body, st, sx0, sy0, cx, cy, cur_cid, cur_rid, n_st, n_jp, n_co,
            trims, thread_units, hidden)
        dx, dy = sx1 - cx, sy1 - cy
        if dx or dy:
            parts=split_dst_delta(dx,dy,40)
            body.extend(b"".join(encode_record(ax,ay,_FLAG_STITCH) for ax,ay in parts))
            n_st += len(parts); thread_units += math.hypot(dx, dy); cx, cy = sx1, sy1
        last = i + 1 == len(items) or items[i + 1].region_id != st.region_id
        if last:
            n_st += _tie(body)
            thread_units += 15.0
            cx, cy = _tie_end(cx, cy)
        cur_cid, cur_rid = st.color_id, st.region_id
        min_x, max_x = min(min_x, cx), max(max_x, cx)
        min_y, max_y = min(min_y, cy), max(max_y, cy)
    counts = (n_st, n_jp, n_co, trims)
    return body, counts, (min_x, max_x, min_y, max_y), (cx, cy), thread_units * 0.1
def _tie_end(cx: int, cy: int) -> tuple[int, int]:
    return cx, cy
def _route_start(body: bytearray, st: Stitch, sx: int, sy: int, cx: int, cy: int,
                 cid: int | None, rid: int | None, nst: int, njp: int, nco: int,
                 trims: int, thread: float, hidden: bool = False
                 ) -> tuple[int, int, int, int, int, int, float]:
    dist = math.hypot(sx - cx, sy - cy)
    boundary = rid is not None and rid != st.region_id; same_color = cid == st.color_id
    needs_trim = same_color and dist > 60.0
    if boundary and same_color and (hidden or dist <= 15.0):
        body.extend(encode_record(sx - cx, sy - cy, _FLAG_STITCH))
        nst += 1; thread += dist; cx, cy = sx, sy
    elif cid is None or boundary or needs_trim or (dist > 22.0 and not hidden):
        if boundary or needs_trim:
            nst += _tie(body); thread += 15.0  # W16: tie-off перед трим-командой (и для границы)
            body.extend(encode_record(0, 0, _FLAG_COLOR)) if cid != st.color_id else None
            nco += int(cid != st.color_id)
            njp += _trim(body); trims += 1
        elif cid is not None and cid != st.color_id:
            body.extend(encode_record(0, 0, _FLAG_COLOR)); nco += 1
        njp += _emit_move(body, sx - cx, sy - cy, jump=True); cx, cy = sx, sy
    elif dist > 1.5:
        body.extend(encode_record(sx - cx, sy - cy, _FLAG_STITCH))
        nst += 1; thread += dist; cx, cy = sx, sy
    if boundary or needs_trim or rid is None: nst += _tie(body); thread += 15.0
    return cx, cy, nst, njp, nco, trims, thread
def export_dst(plan: StitchPlan, path: str | Path, mm_per_px: float = 0.145,
               label: str = "EMBROIDERY", minimize_stops: bool = True) -> dict[str, object]:
    body, counts, bounds, end_xy, thread_mm = _encode_body(plan, mm_per_px, minimize_stops)
    n_st, n_jp, n_co, trims = counts; total = n_st + n_jp + n_co
    body.extend(encode_record(0, 0, _FLAG_END))
    header = _build_header(label, total, n_co, bounds, end_xy)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(header + body)
    thread_m = thread_mm / 1000.0
    tech = tech_summary(plan, mm_per_px, n_st, trims, n_co, thread_m)
    return {"bytes": len(header) + len(body), "records": total, "stitches": n_st,
            "jumps": n_jp, "trims": trims, "color_changes": n_co,
            "width_mm": tech["width_mm"], "height_mm": tech["height_mm"],
            "thread_m": tech["thread_m"], "minutes_at_850_spm": tech["minutes_at_850_spm"],
            "tech_summary": tech}
def reference_dst_stitches(path: str | Path) -> list[tuple[int, int, str]]:
    """W57: the records of a DST file read by pyembroidery, an independent reader.

    Each item is (x, y, kind) in 0.1 mm with the usual orientation (Y up); the
    kind is 'stitch', 'jump', 'trim', 'color' or 'end'. The helper is a check
    aid: it raises ImportError when the optional package is not installed."""
    import pyembroidery
    kinds = {0: "stitch", pyembroidery.JUMP: "jump", pyembroidery.TRIM: "trim",
             pyembroidery.COLOR_CHANGE: "color", pyembroidery.END: "end"}
    with open(path, "rb") as stream:
        pattern = pyembroidery.read_dst(stream)
    return [(s[0], s[1], kinds.get(s[2], "stitch")) for s in pattern.stitches]


def inspect_dst(path: str | Path, include_records: bool = False) -> dict[str, object]:
    blob = Path(path).read_bytes()
    if len(blob) < _HEADER_SIZE + 3:
        raise ValueError("DST file too short")
    hdr_txt = blob[:_HEADER_SIZE].split(b"\x1a", 1)[0].decode("ascii", errors="replace")
    hdr = dict(ln.split(":", 1) for ln in hdr_txt.split("\r") if ":" in ln)
    x = y = min_x = max_x = min_y = max_y = 0
    counts = {"stitch": 0, "jump": 0, "color": 0}
    has_eof = False
    records: list[dict[str, int | str]] = []
    mv = memoryview(blob)[_HEADER_SIZE:]
    for off in range(0, len(mv) - 2, 3):
        dx, dy, kind = decode_record(mv[off:off + 3])
        if kind == "end":
            has_eof = True
            break
        counts[kind] += 1; x += dx; y += dy
        if include_records:
            records.append({"x": x, "y": y, "kind": kind})
        if kind == "stitch":
            min_x, max_x = min(min_x, x), max(max_x, x)
            min_y, max_y = min(min_y, y), max(max_y, y)
    result = {"header": {k: v.strip() for k, v in hdr.items()}, "counts": counts,
              "bounds_01mm": (min_x, max_x, min_y, max_y), "end_01mm": (x, y), "eof": has_eof}
    if include_records:
        result["records"] = records
    return result
def _format_points(plan: StitchPlan, mm_per_px: float) -> list[tuple[int, int, int]]:
    pts=[]
    for st in machine_stitches(plan,mm_per_px):
        x0=round((st.x0-plan.width/2)*mm_per_px*10);y0=round(-(st.y0-plan.height/2)*mm_per_px*10)
        x1=round((st.x1-plan.width/2)*mm_per_px*10);y1=round(-(st.y1-plan.height/2)*mm_per_px*10)
        pts.extend(((x0,y0,st.color_id),(x1,y1,st.color_id)))
    return pts
def export_exp(plan: StitchPlan, path: str | Path, mm_per_px: float = 0.145) -> dict[str, object]:
    data=bytearray();x=y=cid=None;records=0
    for px,py,color in _format_points(plan,mm_per_px):
        if cid is not None and color!=cid:data.extend((0x80,0x01));records+=1
        dx,dy=px-(x or 0),py-(y or 0);jump=x is not None and max(abs(dx),abs(dy))>24
        n=max(1,math.ceil(max(abs(dx),abs(dy))/24))
        for i in range(1,n+1):
            ax=round(dx*i/n)-round(dx*(i-1)/n);ay=round(dy*i/n)-round(dy*(i-1)/n)
            if jump:data.extend((0x80,0x04))
            data.extend((ax&255,ay&255));records+=1;jump=False
        x,y,cid=px,py,color
    out=Path(path);out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data)
    return {"bytes":len(data),"records":records}
def inspect_exp(path: str | Path) -> dict[str, object]:
    b=Path(path).read_bytes()
    if len(b)%2:raise ValueError("EXP truncated coordinate pair")
    x=y=i=stitches=jumps=colors=0
    while i<len(b):
        if b[i:i+2]==b"\x80\x01":colors+=1;i+=2;continue
        jump=b[i:i+2]==b"\x80\x04"
        if jump:i+=2
        if i+1>=len(b):raise ValueError("EXP truncated jump")
        dx,dy=(v-256 if v>127 else v for v in b[i:i+2]);x+=dx;y+=dy
        jumps+=int(jump);stitches+=int(not jump);i+=2
    return {"stitches":stitches,"jumps":jumps,"color_changes":colors,"end_xy":(x,y)}
def export_pes(plan: StitchPlan, path: str | Path, mm_per_px: float = 0.145,
               label: str = "EMBROIDERY") -> dict[str, object]:
    pts=_format_points(plan,mm_per_px);stream=bytearray();x=y=0;cid=None
    for px,py,color in pts:
        if cid is not None and cid!=color:stream.extend((0xFE,0xB0,color&255))
        dx,dy=px-x,py-y;n=max(1,math.ceil(max(abs(dx),abs(dy))/60))
        for i in range(1,n+1):
            ax=round(dx*i/n)-round(dx*(i-1)/n);ay=round(dy*i/n)-round(dy*(i-1)/n)
            stream.extend((ax&0x7F,ay&0x7F))
        x,y,cid=px,py,color
    stream.extend((0xFF,0x00));name=label.encode("ascii",errors="replace")[:8].ljust(8,b" ")
    pec=bytearray(b"\xff\x00PEC0001")+name+bytes((max(1,len(plan.palette)),))
    pec.extend(bytes(i%64 for i in range(32)));pec.extend(bytes(8))
    pec.extend(bytes((min(255,plan.width),0,min(255,plan.height),0)));pec.extend(stream)
    out=Path(path);out.parent.mkdir(parents=True,exist_ok=True)
    out.write_bytes(b"#PES0001"+(12).to_bytes(4,"little")+pec)
    return {"bytes":12+len(pec),"stitches":len(pts)//2,"pec_offset":12}
