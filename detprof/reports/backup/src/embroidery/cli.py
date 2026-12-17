"""Headless CLI for realistic pure-stdlib SVG-to-embroidery digitization and rendering."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from src.embroidery.planner import StitchConfig, export_plan_json, plan_embroidery
from src.embroidery.renderer import render_to_png
from src.embroidery.shader import RenderConfig
from src.embroidery.svg_io import parse_color

_PRESETS = {
    "draft": 1.5,
    "standard": 2.2,
    "fine": 3.14,
}


def build_parser() -> argparse.ArgumentParser:
    """Create argument parser for the headless embroidery engine."""
    p = argparse.ArgumentParser(
        prog="python -m src.embroidery.cli",
        description="Convert an SVG logo into realistic 3D-shaded embroidery (RGBA PNG + JSON).",
    )
    p.add_argument("input_svg", help="Path to input SVG file (e.g. logo.svg or logo.txt).")
    p.add_argument("output_png", help="Path to output rendered RGBA PNG file.")
    p.add_argument("--quality", choices=tuple(_PRESETS), default="fine",
                   help="Resolution preset: draft (1.5x), standard (2.2x), fine (3.14x).")
    p.add_argument("--scale", type=float, default=None,
                   help="Override output pixel scale relative to SVG canvas.")
    p.add_argument("--padding", type=int, default=4, help="Transparent margin around output (px).")
    p.add_argument("--bg", default=None, help="Optional solid background color (e.g. #000000).")
    p.add_argument("--plan", default=None, help="Optional path to export JSON stitch plan.")
    p.add_argument("--tatami-pitch", type=float, default=1.22, help="Tatami row spacing (SVG px).")
    p.add_argument("--tatami-len", type=float, default=9.2, help="Tatami stitch length (SVG px).")
    p.add_argument("--satin-pitch", type=float, default=0.84, help="Satin spacing (SVG px).")
    p.add_argument("--satin-max-hw", type=float, default=11.5,
                   help="Max half-width classified as satin (SVG px).")
    p.add_argument("--pull-comp", type=float, default=0.45,
                   help="Pull compensation overlap at edges (SVG px).")
    p.add_argument("--no-underlay", action="store_true", help="Disable sparse underlay layer.")
    p.add_argument("--quiet", action="store_true", help="Suppress progress summary on stdout.")
    return p


def _build_configs(ns: argparse.Namespace) -> tuple[StitchConfig, RenderConfig]:
    scale = _PRESETS[ns.quality] if ns.scale is None else ns.scale
    if scale <= 0.0:
        raise ValueError("--scale must be positive")
    bg = parse_color(ns.bg) if ns.bg else None
    if ns.bg and bg is None:
        raise ValueError(f"Invalid --bg color: {ns.bg!r}")
    scfg = StitchConfig(
        satin_max_hw=ns.satin_max_hw,
        tatami_pitch=ns.tatami_pitch,
        tatami_len=ns.tatami_len,
        tatami_width=round(ns.tatami_pitch * 1.20, 3),
        satin_pitch=ns.satin_pitch,
        satin_width=round(ns.satin_pitch * 1.31, 3),
        pull_comp=ns.pull_comp,
        underlay=not ns.no_underlay,
    )
    rcfg = RenderConfig(scale=scale, padding=max(0, ns.padding), background=bg)
    return scfg, rcfg


def main(argv: list[str] | None = None) -> int:
    """Run digitization + rendering and print concise telemetry."""
    ns = build_parser().parse_args(argv)
    scfg, rcfg = _build_configs(ns)
    src = Path(ns.input_svg)
    svg_text = src.read_text(encoding="utf-8")
    t0 = time.perf_counter()
    plan = plan_embroidery(svg_text, scfg)
    t_plan = time.perf_counter() - t0
    if ns.plan:
        export_plan_json(plan, ns.plan, scfg)
    t1 = time.perf_counter()
    out_w, out_h = render_to_png(plan, ns.output_png, rcfg)
    t_rend = time.perf_counter() - t1
    if not ns.quiet:
        st = plan.stats
        pal = ", ".join(f"#{r:02x}{g:02x}{b:02x}" for r, g, b in plan.palette)
        print(f"Input:    {src} ({plan.width}x{plan.height} SVG px)")
        print(f"Palette:  {pal}")
        print(f"Regions:  {st['regions_total']} {st['regions_by_mode']}")
        print(f"Stitches: {st['stitches_total']} "
              f"(tatami={st['stitches_tatami']}, satin={st['stitches_satin']}, "
              f"underlay={st['stitches_underlay']})")
        print(f"Thread:   {st['thread_meters']} m | avg={st['avg_stitch_mm']} mm | "
              f"jumps={st['jumps']}")
        print(f"Output:   {ns.output_png} ({out_w}x{out_h} px, scale={rcfg.scale})")
        if ns.plan:
            print(f"Plan:     {ns.plan}")
        print(f"Timing:   plan={t_plan:.2f}s | render={t_rend:.2f}s | "
              f"total={t_plan + t_rend:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
