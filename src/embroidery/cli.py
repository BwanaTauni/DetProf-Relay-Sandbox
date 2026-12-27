"""Headless CLI for pure-stdlib SVG/PNG-to-embroidery digitization, rendering, and DST export."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from src.embroidery.dst_io import export_dst, export_exp, export_pes
from src.embroidery.planner import (
    StitchConfig,
    StitchPlan,
    export_plan_json,
    plan_embroidery,
    plan_embroidery_png,
)
from src.embroidery.regions import LEGACY_MM_PER_PX
from src.embroidery.renderer import render_to_png
from src.embroidery.shader import RenderConfig
from src.embroidery.svg_io import parse_color

_PRESETS = {"draft": 1.5, "standard": 2.2, "fine": 3.14}
_PNG_SIG = b"\x89PNG\r\n\x1a\n"


def _is_png(path: Path) -> bool:
    if path.suffix.lower() == ".png":
        return True
    with path.open("rb") as fh:
        return fh.read(8) == _PNG_SIG


def build_parser() -> argparse.ArgumentParser:
    """Create argument parser for the headless embroidery engine."""
    p = argparse.ArgumentParser(
        prog="python -m src.embroidery.cli",
        description="Convert an SVG or 8-bit PNG into realistic 3D-shaded embroidery.",
    )
    p.add_argument("input_file", help="Input SVG (e.g. logo.svg/.txt) or 8-bit PNG file.")
    p.add_argument("output_png", help="Output rendered RGBA PNG path.")
    p.add_argument("--quality", choices=tuple(_PRESETS), default="fine",
                   help="Resolution preset: draft (1.5x), standard (2.2x), fine (3.14x).")
    p.add_argument("--scale", type=float, default=None, help="Override output pixel scale.")
    p.add_argument("--padding", type=int, default=4, help="Margin around output (px).")
    p.add_argument("--bg", default=None, help="Optional solid background color (e.g. #000000).")
    p.add_argument("--plan", default=None, help="Optional path to export JSON stitch plan.")
    p.add_argument("--dst", default=None, help="Optional path to export Tajima .dst binary.")
    p.add_argument("--dst-label", default=None, help="Optional 16-char ASCII label in DST header.")
    p.add_argument("--pes", nargs="?", const="", default=None,
                   help="Optional Brother PES export path (default: output basename).")
    p.add_argument("--exp", nargs="?", const="", default=None,
                   help="Optional Melco EXP export path (default: output basename).")
    p.add_argument("--tech-sheet", action="store_true",
                   help="Save operator tech sheet next to --dst as a .txt file.")
    p.add_argument("--no-min-stops", action="store_true", help="Keep the raw sewing order for DST, EXP and PES.")
    p.add_argument("--colors", type=int, default=8, help="Max palette colors for PNG (1..64).")
    p.add_argument("--max-dim", type=int, default=800, help="Max working side for PNG (px).")
    p.add_argument("--drop-bg", action="store_true", help="Strip border bg color for opaque PNG.")
    p.add_argument("--color-tol", type=float, default=28.0, help="RGB merge tolerance.")
    p.add_argument("--mm-per-px", type=float, default=LEGACY_MM_PER_PX, help="Scale (mm per working px).")
    p.add_argument("--tatami-pitch", type=float, default=1.22, help="Tatami row spacing (px).")
    p.add_argument("--tatami-len", type=float, default=9.2, help="Tatami stitch length (px).")
    p.add_argument("--satin-pitch", type=float, default=0.84, help="Satin spacing (px).")
    p.add_argument("--satin-max-hw", type=float, default=11.5, help="Max satin half-width (px).")
    p.add_argument("--pull-comp", type=float, default=0.45, help="Pull compensation (px).")
    p.add_argument("--no-underlay", action="store_true", help="Disable sparse underlay layer.")
    p.add_argument("--quiet", action="store_true", help="Suppress progress summary on stdout.")
    return p


def _build_configs(ns: argparse.Namespace) -> tuple[StitchConfig, RenderConfig]:
    scale = _PRESETS[ns.quality] if ns.scale is None else ns.scale
    if scale <= 0.0:
        raise ValueError("--scale must be positive")
    if not (1 <= ns.colors <= 64):
        raise ValueError("--colors must be in 1..64")
    if ns.max_dim <= 0 or ns.mm_per_px <= 0.0:
        raise ValueError("--max-dim and --mm-per-px must be positive")
    bg = parse_color(ns.bg) if ns.bg else None
    if ns.bg and bg is None:
        raise ValueError(f"Invalid --bg color: {ns.bg!r}")
    # W2B boundary: CLI pitch arguments stay in working px at --mm-per-px and are
    # converted to the config's millimetre values here (legacy CLI behaviour).
    mpp = ns.mm_per_px
    scfg = StitchConfig(
        color_tol=max(0.0, ns.color_tol), satin_max_hw=ns.satin_max_hw * mpp,
        tatami_pitch=ns.tatami_pitch * mpp, tatami_len=ns.tatami_len * mpp,
        tatami_width=round(ns.tatami_pitch * 1.20, 3) * mpp,
        satin_pitch=ns.satin_pitch * mpp,
        satin_width=round(ns.satin_pitch * 1.31, 3) * mpp, pull_comp=ns.pull_comp * mpp,
        underlay=not ns.no_underlay, mm_per_px=mpp, scale_provenance="caller",
    )
    return scfg, RenderConfig(scale=scale, padding=max(0, ns.padding), background=bg)


def _print_summary(ns: argparse.Namespace, src: Path, kind: str, plan: StitchPlan,
                   out_size: tuple[int, int], scale: float, dst_info: dict[str, object] | None,
                   times: tuple[float, float, float]) -> None:
    st = plan.stats
    pal = ", ".join(f"#{r:02x}{g:02x}{b:02x}" for r, g, b in plan.palette)
    print(f"Input:    {src} [{kind}] ({plan.width}x{plan.height} px)")
    print(f"Palette:  {pal}")
    print(f"Regions:  {st['regions_total']} {st['regions_by_mode']}")
    print(f"Stitches: {st['stitches_total']} (tatami={st['stitches_tatami']}, "
          f"satin={st['stitches_satin']}, underlay={st['stitches_underlay']})")
    print(f"Thread:   {st['thread_meters']} m | avg={st['avg_stitch_mm']} mm | jumps={st['jumps']}")
    print(f"Output:   {ns.output_png} ({out_size[0]}x{out_size[1]} px, scale={scale})")
    if dst_info is not None:
        print(f"DST:      {ns.dst} ({dst_info['bytes']} B, {dst_info['records']} rec, "
              f"{dst_info['stitches']} st, {dst_info['jumps']} jmp, "
              f"{dst_info['color_changes']} stops, "
              f"{dst_info['width_mm']}x{dst_info['height_mm']} mm)")
        tech = dst_info["tech_summary"]
        print(f"Operator: {tech['width_mm']}x{tech['height_mm']} mm | "
              f"{tech['stitches']} stitches | {tech['trims']} trims | "
              f"{tech['color_changes']} color changes | {tech['thread_m']} m | "
              f"{tech['minutes_at_850_spm']} min @ 850 stitches/min")
        if ns.tech_sheet:
            print(f"Tech sheet: {Path(ns.dst).with_suffix('.txt')}")
    if ns.plan:
        print(f"Plan:     {ns.plan}")
    t_plan, t_rend, t_dst = times
    print(f"Timing:   plan={t_plan:.2f}s | render={t_rend:.2f}s | dst={t_dst:.2f}s | "
          f"total={t_plan + t_rend + t_dst:.2f}s")


def _write_tech_sheet(path: Path, info: dict[str, object]) -> None:
    """Save the operator machine summary as UTF-8 text with LF line endings."""
    data = info["tech_summary"]
    lines = ("ТЕХКАРТА ЗАКАЗА", f"Габариты: {data['width_mm']} x {data['height_mm']} мм",
             f"Стежков: {data['stitches']}", f"Обрезок нити: {data['trims']}",
             f"Смен катушки: {data['color_changes']}", f"Расход нити: {data['thread_m']} м",
             f"Время при 850 ст/мин: {data['minutes_at_850_spm']} мин")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")


def _export_alt(plan: StitchPlan, ns: argparse.Namespace, src: Path,
                mm_per_px: float) -> None:
    """Write optional Brother PES and Melco EXP alongside other outputs."""
    stem = Path(ns.output_png).with_suffix("")
    if ns.pes is not None:
        path = Path(ns.pes) if ns.pes else stem.with_suffix(".pes")
        info = export_pes(plan, path, mm_per_px, src.stem.upper(), minimize_stops=not ns.no_min_stops)
        print(f"PES:      {path} ({info['bytes']} B)")
    if ns.exp is not None:
        path = Path(ns.exp) if ns.exp else stem.with_suffix(".exp")
        info = export_exp(plan, path, mm_per_px, minimize_stops=not ns.no_min_stops)
        print(f"EXP:      {path} ({info['bytes']} B)")


def main(argv: list[str] | None = None) -> int:
    """Run digitization, optional DST/JSON export, and PNG rendering."""
    parser = build_parser()
    ns = parser.parse_args(argv)
    if ns.tech_sheet and not ns.dst:
        parser.error("--tech-sheet requires --dst")
    scfg, rcfg = _build_configs(ns)
    src = Path(ns.input_file)
    is_png = _is_png(src)
    t0 = time.perf_counter()
    if is_png:
        plan = plan_embroidery_png(src, scfg, max_colors=ns.colors, max_dim=ns.max_dim,
                                   drop_bg=ns.drop_bg)
    else:
        plan = plan_embroidery(src.read_text(encoding="utf-8"), scfg)
    t_plan = time.perf_counter() - t0
    if ns.plan:
        export_plan_json(plan, ns.plan, scfg)
    dst_info, t_dst = None, 0.0
    if ns.dst:
        td = time.perf_counter()
        lbl = ns.dst_label if ns.dst_label is not None else src.stem.upper()
        dst_info = export_dst(plan, ns.dst, mm_per_px=scfg.mm_per_px, label=lbl,
                              minimize_stops=not ns.no_min_stops)
        if ns.tech_sheet:
            _write_tech_sheet(Path(ns.dst).with_suffix(".txt"), dst_info)
        t_dst = time.perf_counter() - td
    if ns.pes is not None or ns.exp is not None:
        td = time.perf_counter()
        _export_alt(plan, ns, src, scfg.mm_per_px)
        t_dst += time.perf_counter() - td
    t1 = time.perf_counter()
    out_size = render_to_png(plan, ns.output_png, rcfg)
    t_rend = time.perf_counter() - t1
    if not ns.quiet:
        _print_summary(ns, src, "PNG" if is_png else "SVG", plan, out_size, rcfg.scale,
                       dst_info, (t_plan, t_rend, t_dst))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
