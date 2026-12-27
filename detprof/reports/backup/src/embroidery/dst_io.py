"""Tajima DST binary embroidery format exporter and lossless verification reader."""
from __future__ import annotations
import math
from pathlib import Path
from src.embroidery.planner import StitchPlan, machine_stitches, tech_summary
from src.embroidery.machine_plan import (ColorChange, Jump, MachineExecutionPlan,
                                         Penetration, Trim, build_machine_plan)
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
def serialize_machine_plan(plan_b: MachineExecutionPlan) -> bytes:
    """Serialize B events into a DST body (no 512-byte header, no EOF record).

    The serializer only encodes the already-materialized events: penetrations
    become single stitch records from the delta to the previous position,
    Jump events become single jump-flag records (same delta encoding), a
    Trim becomes the legacy three zero-length jump records and a
    ColorChange the legacy color record. It performs no routing, tie, trim
    or jump decisions of its own."""
    body = bytearray()
    x = y = 0
    for event in plan_b.events:
        if isinstance(event, Jump):
            body.extend(encode_record(event.x - x, event.y - y, _FLAG_JUMP))
            x, y = event.x, event.y
        elif isinstance(event, Penetration):
            body.extend(encode_record(event.x - x, event.y - y, _FLAG_STITCH))
            x, y = event.x, event.y
        elif isinstance(event, Trim):
            body.extend(encode_record(0, 0, _FLAG_JUMP) * 3)
        elif isinstance(event, ColorChange):
            body.extend(encode_record(0, 0, _FLAG_COLOR))
    return bytes(body)


def _encode_body(plan: StitchPlan, mm_per_px: float, minimize_stops: bool
                 ) -> tuple[bytearray, tuple[int, int, int, int],
                            tuple[int, int, int, int], tuple[int, int], float]:
    """Compatibility wrapper returning the legacy tuple derived from B."""
    plan_b = build_machine_plan(plan, mm_per_px, minimize_stops)
    return (serialize_machine_plan(plan_b), plan_b.counts(), plan_b.bounds,
            plan_b.end_xy, plan_b.thread_units * 0.1)


def export_dst(plan: StitchPlan, path: str | Path, mm_per_px: float | None = None,
               label: str = "EMBROIDERY", minimize_stops: bool = True) -> dict[str, object]:
    """Export DST from the materialized plan B.

    ``mm_per_px=None`` (omitted) consumes ``plan.scale`` — the plan's stored
    scale is authoritative. An explicitly supplied value is a documented
    export-time override. The resolved scale is recorded in B."""
    plan_b = build_machine_plan(plan, mm_per_px, minimize_stops)
    mm_per_px = plan_b.mm_per_px
    body = bytearray(serialize_machine_plan(plan_b))
    n_st, n_jp, n_co, trims = plan_b.counts(); total = n_st + n_jp + n_co
    bounds, end_xy, thread_mm = plan_b.bounds, plan_b.end_xy, plan_b.thread_units * 0.1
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
def serialize_exp_machine_plan(plan_b: MachineExecutionPlan) -> bytes:
    """Encode Melco EXP movements from B, with EOF implicit at file end.

    EXP has signed byte deltas in 0.1 mm, +Y up, and four-byte control
    records. The reserved X byte 0x80 cannot be a movement. B already
    splits movements to the stricter DST limits, so no rerouting is needed.
    """
    data = bytearray()
    x = y = 0
    for event in plan_b.events:
        if isinstance(event, (Penetration, Jump)):
            dx, dy = event.x - x, event.y - y
            if not (-127 <= dx <= 127 and -127 <= dy <= 127):
                raise ValueError(f"EXP delta out of range [-127, 127]: ({dx}, {dy})")
            if isinstance(event, Jump):
                data.extend(b"\x80\x04")
            data.extend((dx & 255, dy & 255))
            x, y = event.x, event.y
        elif isinstance(event, Trim):
            data.extend(b"\x80\x80\x07\x00")
        elif isinstance(event, ColorChange):
            data.extend(b"\x80\x01\x00\x00")
    return bytes(data)


def export_exp(plan: StitchPlan, path: str | Path, mm_per_px: float | None = None,
               minimize_stops: bool = True) -> dict[str, object]:
    """Write EXP from the same materialized machine plan as DST."""
    plan_b = build_machine_plan(plan, mm_per_px, minimize_stops)
    data = serialize_exp_machine_plan(plan_b)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return {"bytes": len(data), "records": len(plan_b.events),
            "stitches": sum(isinstance(e, Penetration) for e in plan_b.events),
            "jumps": sum(isinstance(e, Jump) for e in plan_b.events),
            "trims": sum(isinstance(e, Trim) for e in plan_b.events),
            "color_changes": sum(isinstance(e, ColorChange) for e in plan_b.events),
            "end_xy": plan_b.end_xy}


def inspect_exp(path: str | Path, include_records: bool = False) -> dict[str, object]:
    """Read complete EXP records in machine coordinates (+Y up), reject truncation."""
    blob = Path(path).read_bytes()
    x = y = i = 0
    counts = {"stitch": 0, "jump": 0, "trim": 0, "color": 0}
    records: list[dict[str, int | str]] = []

    def emit(kind: str, dx: int = 0, dy: int = 0) -> None:
        nonlocal x, y
        x, y = x + dx, y + dy
        counts[kind] += 1
        if include_records:
            records.append({"x": x, "y": y, "kind": kind})

    while i < len(blob):
        if i + 2 > len(blob):
            raise ValueError("EXP truncated coordinate pair")
        a, b = blob[i:i + 2]
        i += 2
        kind = "stitch"
        if a == 0x80:
            if i + 2 > len(blob):
                raise ValueError("EXP truncated control record")
            control = b
            a, b = blob[i:i + 2]
            i += 2
            if control == 0x80:
                emit("trim")
                continue
            if control == 0x01:
                emit("color")
                if (a, b) == (0, 0):
                    continue
                kind = "jump"  # optional displacement after external color-change records
            elif control == 0x04:
                kind = "jump"
            elif control != 0x02:
                raise ValueError(f"Unknown EXP control: 0x{control:02x}")
        dx, dy = (v - 256 if v > 127 else v for v in (a, b))
        emit(kind, dx, dy)
    result = {"stitches": counts["stitch"], "jumps": counts["jump"], "trims": counts["trim"],
              "color_changes": counts["color"], "end_xy": (x, y)}
    if include_records:
        result["records"] = records
    return result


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
