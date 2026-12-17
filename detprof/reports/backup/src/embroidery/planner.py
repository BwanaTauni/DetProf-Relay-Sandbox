"""High-level embroidery digitization pipeline, sewing order, stats, and JSON export."""
from __future__ import annotations

import json
import math
from array import array
from dataclasses import asdict, dataclass
from pathlib import Path

from src.embroidery.regions import Region, extract_regions
from src.embroidery.satin import (
    KIND_SATIN,
    KIND_TATAMI,
    KIND_UNDERLAY,
    Stitch,
    generate_curved_satin,
    generate_straight_satin,
)
from src.embroidery.svg_io import RGB, load_svg
from src.embroidery.tatami import generate_tatami, generate_underlay


@dataclass(frozen=True)
class StitchConfig:
    """Digitization parameters in SVG/working pixel units (1 px ~= 0.145 mm)."""
    work_scale: float = 1.0
    color_tol: float = 28.0
    satin_max_hw: float = 13.5
    tatami_pitch: float = 1.48
    tatami_len: float = 10.8
    tatami_width: float = 1.72
    tatami_stagger: tuple[float, ...] = (0.0, 0.25, 0.50, 0.75)
    satin_pitch: float = 1.02
    satin_width: float = 1.32
    pull_comp: float = 0.48
    underlay: bool = True
    underlay_pitch: float = 5.4
    min_area: int = 8
    mm_per_px: float = 0.145


@dataclass(frozen=True)
class StitchPlan:
    """Complete resolution-independent embroidery stitch plan."""
    width: int
    height: int
    palette: tuple[RGB, ...]
    color_map: array
    regions: tuple[Region, ...]
    stitches: tuple[Stitch, ...]
    stats: dict[str, object]


def _lum(rgb: RGB) -> float:
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def _sewing_order(regions: list[Region]) -> list[Region]:
    def key(r: Region) -> tuple[int, int, int]:
        if r.mode == "tatami":
            return (0, 1 if _lum(r.rgb) > 55.0 else 0, -r.area)
        return (1, 0, r.shape_id)
    return sorted(regions, key=key)


def _digitize_region(reg: Region, cfg: StitchConfig) -> list[Stitch]:
    out: list[Stitch] = []
    if cfg.underlay:
        out.extend(generate_underlay(reg, cfg.underlay_pitch, cfg.tatami_len, cfg.tatami_width))
    if reg.mode == "tatami":
        out.extend(generate_tatami(reg, cfg.tatami_pitch, cfg.tatami_len,
                                   cfg.tatami_stagger, cfg.pull_comp, cfg.tatami_width))
    elif reg.mode == "satin_curved":
        out.extend(generate_curved_satin(reg, cfg.satin_pitch, cfg.pull_comp, cfg.satin_width))
    else:
        out.extend(generate_straight_satin(reg, cfg.satin_pitch, cfg.pull_comp, cfg.satin_width))
    return out


def _compute_stats(regions: list[Region], stitches: list[Stitch],
                   palette: tuple[RGB, ...], cfg: StitchConfig) -> dict[str, object]:
    by_kind = {KIND_TATAMI: 0, KIND_SATIN: 0, KIND_UNDERLAY: 0}
    by_mode = {"tatami": 0, "satin_straight": 0, "satin_curved": 0}
    by_color = [0] * len(palette)
    total_px, jumps = 0.0, 0
    prev: Stitch | None = None
    for r in regions:
        by_mode[r.mode] = by_mode.get(r.mode, 0) + 1
    for s in stitches:
        by_kind[s.kind] = by_kind.get(s.kind, 0) + 1
        by_color[s.color_id] += 1
        total_px += math.hypot(s.x1 - s.x0, s.y1 - s.y0)
        if prev is not None and (prev.region_id != s.region_id
                                 or math.hypot(s.x0 - prev.x1, s.y0 - prev.y1) > 4.5):
            jumps += 1
        prev = s
    count = max(1, len(stitches))
    return {
        "regions_total": len(regions),
        "regions_by_mode": by_mode,
        "stitches_total": len(stitches),
        "stitches_tatami": by_kind[KIND_TATAMI],
        "stitches_satin": by_kind[KIND_SATIN],
        "stitches_underlay": by_kind[KIND_UNDERLAY],
        "stitches_by_color": by_color,
        "jumps": jumps,
        "thread_meters": round(total_px * cfg.mm_per_px / 1000.0, 2),
        "avg_stitch_mm": round(total_px * cfg.mm_per_px / count, 2),
    }


def plan_embroidery(svg_text: str, cfg: StitchConfig | None = None) -> StitchPlan:
    """Convert raw SVG text into an ordered embroidery StitchPlan."""
    conf = StitchConfig() if cfg is None else cfg
    doc = load_svg(svg_text, color_tol=conf.color_tol)
    gw, gh, cmap, regions = extract_regions(doc, work_scale=conf.work_scale,
                                            satin_max_hw=conf.satin_max_hw,
                                            min_area=conf.min_area)
    ordered = _sewing_order(regions)
    stitches: list[Stitch] = []
    for reg in ordered:
        stitches.extend(_digitize_region(reg, conf))
    stats = _compute_stats(ordered, stitches, doc.palette, conf)
    return StitchPlan(gw, gh, doc.palette, cmap, tuple(ordered), tuple(stitches), stats)


def export_plan_json(plan: StitchPlan, path: str | Path,
                     cfg: StitchConfig | None = None) -> None:
    """Write a compact machine-readable stitch plan JSON (UTF-8, LF)."""
    payload = {
        "width": plan.width,
        "height": plan.height,
        "palette": [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in plan.palette],
        "config": asdict(cfg) if cfg is not None else {},
        "stats": plan.stats,
        "stitches": [[round(s.x0, 2), round(s.y0, 2), round(s.x1, 2), round(s.y1, 2),
                      s.color_id, s.kind, round(s.width, 2)] for s in plan.stitches],
    }
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, separators=(",", ":"))
        fh.write("\n")
