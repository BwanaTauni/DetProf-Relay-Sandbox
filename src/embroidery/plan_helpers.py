"""Fallback digitizing and physical-size helpers."""
from __future__ import annotations
import math
from typing import Any
from src.embroidery.regions import Region
from src.embroidery.satin import Stitch, KIND_SATIN


def scale_for_width(svg_width: float, target_mm: float = 70.0) -> float:
    """Return working pixels per SVG unit at 10 pixels per millimeter."""
    if svg_width <= 0 or target_mm <= 0:
        raise ValueError("widths must be positive")
    return target_mm * 10.0 / svg_width


def centerline_stitches(reg: Region, width: float) -> list[Stitch]:
    """Sew adjacent pixels along the dominant axis of a tiny satin component."""
    x0, y0 = reg.bbox[:2]
    ax, ay = math.cos(reg.major_angle), math.sin(reg.major_angle)
    pixels = [(x, y) for y in range(reg.bh) for x in range(reg.bw)
              if reg.mask[y * reg.bw + x]]
    pixels.sort(key=lambda p: (p[0] * ax + p[1] * ay, p[1], p[0]))
    result = []
    for a, b in zip(pixels, pixels[1:]):
        if math.hypot(b[0] - a[0], b[1] - a[1]) <= 1.5:
            result.append(Stitch(x0+a[0]+.5, y0+a[1]+.5,
                                 x0+b[0]+.5, y0+b[1]+.5,
                                 reg.color_id, KIND_SATIN, max(.65, width), reg.rid))
    return result


def digitize_region(reg: Region, cfg: Any) -> list[Stitch]:
    """Generate stitches with a centerline fallback for missed satin pixels."""
    from src.embroidery.motifs import MOTIFS
    from src.embroidery.tatami import (generate_bean_outline, generate_motif_tatami,
        generate_satin_dot, generate_tatami, generate_underlay)
    from src.embroidery.satin import generate_curved_satin, generate_straight_satin
    from src.embroidery.planner import _merge_motif_stitches
    if reg.mode in MOTIFS:
        raw = generate_motif_tatami(reg, reg.mode, cfg.motif_pitch, cfg.tatami_width)
        if raw:
            return _merge_motif_stitches(raw)
    if reg.mode == "bean_outline":
        return _merge_motif_stitches(generate_bean_outline(reg), bean=True)
    if reg.mode == "satin_dot":
        return generate_satin_dot(reg)
    out = generate_underlay(reg, cfg.underlay_pitch, cfg.tatami_len,
                            cfg.tatami_width) if cfg.underlay else []
    if reg.mode == "tatami":
        out.extend(generate_tatami(reg, cfg.tatami_pitch, cfg.tatami_len,
            cfg.tatami_stagger, cfg.pull_comp, cfg.tatami_width))
    elif reg.mode == "satin_curved":
        out.extend(generate_curved_satin(reg, cfg.satin_pitch, cfg.pull_comp,
                                         cfg.satin_width))
    else:
        out.extend(generate_straight_satin(reg, cfg.satin_pitch, cfg.pull_comp,
                                           cfg.satin_width))
    if not out and reg.mode.startswith("satin_"):
        out = centerline_stitches(reg, cfg.satin_width)
    return out
