"""Rotated-frame tatami fill and sparse perpendicular underlay stitch generators."""
from __future__ import annotations
import math
import numpy as np
from src.embroidery.regions import LEGACY_MM_PER_PX, PhysicalScale, Region
from src.embroidery.motifs import (generate_bean_outline as _bean,
                                   generate_motif_stitches, generate_satin_dot as _dot)
from src.embroidery.satin import KIND_TATAMI, KIND_UNDERLAY, Stitch
def _clip_ray_box(ox: float, oy: float, vx: float, vy: float,
                  bw: int, bh: int) -> tuple[float, float] | None:
    t0, t1 = -1e9, 1e9
    for o, d, hi in ((ox, vx, float(bw)), (oy, vy, float(bh))):
        if abs(d) < 1e-12:
            if o < 0.0 or o >= hi:
                return None
        else:
            a, b = -o / d, (hi - o) / d
            if a > b:
                a, b = b, a
            if a > t0:
                t0 = a
            if b < t1:
                t1 = b
            if t0 >= t1:
                return None
    return t0, t1

def _refine_edge(mask: bytearray, bw: int, bh: int, ox: float, oy: float,
                 vx: float, vy: float, lo: float, hi: float) -> float:
    """Уточнить границу отрезка: три шага пополам, как в прежнем коде."""
    for _ in range(3):
        m = 0.5 * (lo + hi)
        mx, my = int(ox + m * vx), int(oy + m * vy)
        if 0 <= mx < bw and 0 <= my < bh and mask[my * bw + mx]:
            lo = m
        else:
            hi = m
    return lo


def _scan_row_spans(mask: bytearray, bw: int, bh: int, ox: float, oy: float,
                    vx: float, vy: float, step: float = 0.75) -> list[tuple[float, float]]:
    """W52: отрезки вдоль луча — выборка маски сразу массивом, границы уточняются как раньше."""
    clipped = _clip_ray_box(ox, oy, vx, vy, bw, bh)
    if clipped is None:
        return []
    v_lo, v_hi = clipped
    count = int((v_hi - v_lo) / step) + 3
    if count <= 0:
        return []
    samples = np.cumsum(np.concatenate(([v_lo], np.full(count, step))))
    keep = int(np.searchsorted(samples, v_hi, side="right"))
    if keep <= 0:
        return []
    vs = samples[:keep]
    ix = (ox + vs * vx).astype(np.int64)
    iy = (oy + vs * vy).astype(np.int64)
    inside = (ix >= 0) & (ix < bw) & (iy >= 0) & (iy < bh)
    hits = np.zeros(len(vs), dtype=bool)
    if inside.any():
        grid = np.frombuffer(mask, dtype=np.uint8).reshape(bh, bw)
        hits[inside] = grid[iy[inside], ix[inside]] != 0
    spans: list[tuple[float, float]] = []
    start_v: float | None = None
    if hits[0]:
        start_v = _refine_edge(mask, bw, bh, ox, oy, vx, vy, float(vs[0]), float(vs[0]) - step)
    changes = np.nonzero(hits[1:] != hits[:-1])[0] + 1
    for index in changes.tolist():
        v = float(vs[index])
        if hits[index]:
            start_v = _refine_edge(mask, bw, bh, ox, oy, vx, vy, v, v - step)
        else:
            spans.append((start_v, _refine_edge(mask, bw, bh, ox, oy, vx, vy, v - step, v)))
            start_v = None
    if start_v is not None:
        spans.append((start_v, v_hi))
    return spans

def _split_span(sa: float, sb: float, stitch_len: float, phase: float,
                min_seg: float) -> list[tuple[float, float]]:
    length = sb - sa
    if length <= stitch_len * 1.18:
        return [(sa, sb)]
    cuts = [sa]
    k = math.floor((sa - phase) / stitch_len) + 1
    pos = k * stitch_len + phase
    while pos < sb:
        if pos - cuts[-1] >= min_seg and sb - pos >= min_seg:
            cuts.append(pos)
        pos += stitch_len
    cuts.append(sb)
    return [(cuts[i], cuts[i + 1]) for i in range(len(cuts) - 1)]
def _u_bounds(bw: int, bh: int, ux: float, uy: float) -> tuple[float, float]:
    vals = (0.0, bw * ux, bh * uy, bw * ux + bh * uy)
    return min(vals), max(vals)
def _row_jitter(row_idx: int, rid: int) -> float:
    h = ((row_idx * 374761393) ^ (rid * 668265263)) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h & 0xFF) / 255.0 - 0.5) * 0.06

def _tatami_edge(reg, kind, scale):
    return [Stitch(s.x0, s.y0, s.x1, s.y1, s.color_id, kind,
                   scale.cells(0.5 * LEGACY_MM_PER_PX), s.region_id)
            for s in _bean(reg, pitch=scale.cells(3.0 * LEGACY_MM_PER_PX),
                           width=scale.cells(0.5 * LEGACY_MM_PER_PX))[::3]] \
        if kind == KIND_TATAMI else []


def generate_tatami(reg: Region, row_pitch: float, stitch_len: float,
                    stagger: tuple[float, ...], pull_comp: float, width: float,
                    angle: float | None = None, kind: int = KIND_TATAMI,
                    scale: PhysicalScale | None = None, *, span_joints: set[int] | None = None) -> list[Stitch]:
    """Add a boundary running stitch, then fill with staggered tatami.

    Pitch/length/pull/width are in grid cells; physical floors convert through
    ``scale`` (legacy compatibility default when omitted, W2B)."""
    scale = scale or PhysicalScale(LEGACY_MM_PER_PX)
    edge = _tatami_edge(reg, kind, scale)
    ang = reg.stitch_angle if angle is None else angle
    vx, vy = math.cos(ang), math.sin(ang)
    ux, uy = -vy, vx
    bw, bh, mask = reg.bw, reg.bh, reg.mask
    x0, y0 = float(reg.bbox[0]), float(reg.bbox[1])
    u_min, u_max = _u_bounds(bw, bh, ux, uy)
    min_seg = stitch_len * 0.28
    n_stag = max(1, len(stagger))
    stitches: list[Stitch] = []
    u, ridx = u_min + 0.5 * row_pitch, 0
    while u <= u_max:
        ox, oy = u * ux, u * uy
        spans = _scan_row_spans(mask, bw, bh, ox, oy, vx, vy)
        phase = (stagger[ridx % n_stag] + _row_jitter(ridx, reg.rid)) * stitch_len
        row_out: list[Stitch] = []
        joints = []
        for va, vb in spans:
            if vb - va < scale.cells(1.1 * LEGACY_MM_PER_PX):
                continue
            sa, sb = va - pull_comp, vb + pull_comp
            first = len(row_out)
            for a, b in _split_span(sa, sb, stitch_len, phase, min_seg):
                sw = min(width, max(scale.cells(0.7 * LEGACY_MM_PER_PX), (b - a) * 0.78))
                row_out.append(Stitch(x0 + ox + a * vx, y0 + oy + a * vy,
                                      x0 + ox + b * vx, y0 + oy + b * vy,
                                      reg.color_id, kind, sw, reg.rid))
            if span_joints is not None:
                joints.extend(range(first + 1, len(row_out)))
        if span_joints is not None:
            # Index of the second stitch at each interior cut. Never infer this from compensated caps.
            offset = len(edge) + len(stitches)
            span_joints.update(offset + (len(row_out)-i if ridx & 1 else i) for i in joints)
        if ridx & 1:
            row_out = [Stitch(s.x1, s.y1, s.x0, s.y0, s.color_id, s.kind, s.width, s.region_id)
                       for s in reversed(row_out)]
        stitches.extend(row_out)
        u += row_pitch
        ridx += 1
    return edge + stitches

def _underlay_angles(reg: Region, method: str,
                     scale: PhysicalScale | None = None) -> tuple[float, ...]:
    """Resolve explicit or width-selected underlay paths.

    The auto thresholds are physical (legacy 5 / 18 cells) converted through
    ``scale`` (W2C); without a scale the legacy cell values apply."""
    scale = scale or PhysicalScale(LEGACY_MM_PER_PX)
    choices = {"center_run": (reg.stitch_angle,),
               "edge_run": (reg.stitch_angle + math.pi * .5,),
               "zig_zag": (reg.stitch_angle,),
               "tatami_lattice_90": (reg.stitch_angle,
                                     reg.stitch_angle + math.pi * .5)}
    if method == "auto":
        method = ("center_run" if reg.bw < scale.cells(5.0 * LEGACY_MM_PER_PX)
                  or reg.bh < scale.cells(5.0 * LEGACY_MM_PER_PX) else (
            "edge_run" if min(reg.bw, reg.bh) < scale.cells(18.0 * LEGACY_MM_PER_PX)
            else "zig_zag"))
    if method not in choices:
        raise ValueError(f"unknown underlay method: {method}")
    return choices[method]
def generate_underlay(reg: Region, pitch: float, stitch_len: float,
                      width: float, method: str = "auto",
                      scale: PhysicalScale | None = None) -> list[Stitch]:
    """Generate a selected center, edge, zig-zag, or orthogonal lattice underlay."""
    scale = scale or PhysicalScale(LEGACY_MM_PER_PX)
    if reg.area < scale.area_cells(450 * LEGACY_MM_PER_PX ** 2):
        return []
    angles = _underlay_angles(reg, method, scale)
    passes = []
    for angle in angles:
        row_pitch = pitch * (1.5 if method == "center_run" else 1.0)
        passes.extend(generate_tatami(reg, row_pitch, stitch_len * 1.45,
                                      (0.0, 0.5),
                                      pull_comp=scale.cells(-1.2 * LEGACY_MM_PER_PX),
                                      width=width * 0.85, angle=angle,
                                      kind=KIND_UNDERLAY, scale=scale))
    return passes
def generate_motif_tatami(reg: Region, motif: str, pitch: float = 8.0,
                          width: float = 1.0, *,
                          scale: PhysicalScale) -> list[Stitch]:
    """Layer a low perpendicular frame under a dense overlapping motif path."""
    underlay = generate_underlay(
        reg, max(scale.cells(4.0 * LEGACY_MM_PER_PX), pitch * .65),
        scale.cells(9.2 * LEGACY_MM_PER_PX), width * .8, scale=scale)
    raised = generate_motif_stitches(reg, motif, pitch, width, scale=scale)
    return underlay + raised
def generate_bean_outline(reg: Region, pitch: float = 3.0,
                          width: float = 0.8) -> list[Stitch]:
    """Trace region edges with three-pass bean stitch segments."""
    return _bean(reg, pitch, width)
def generate_satin_dot(reg: Region, width: float = 1.2,
                       rays: int = 12) -> list[Stitch]:
    """Fill compact accents with a radial satin eyelet or knot."""
    return _dot(reg, width, rays)
