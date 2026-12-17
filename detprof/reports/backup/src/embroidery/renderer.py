"""High-speed pure-Python RGBA + height-buffer 3D embroidery stitch rasterizer."""
from __future__ import annotations

import math
from array import array
from pathlib import Path

from src.embroidery.planner import StitchPlan
from src.embroidery.png_io import composite_bg, write_png_rgba
from src.embroidery.satin import KIND_SATIN, KIND_UNDERLAY, Stitch
from src.embroidery.shader import (
    LUT_SPEC,
    LUT_TWIST,
    LUT_U,
    LUT_V,
    RenderConfig,
    ThreadTables,
    build_tables,
    lift_thread_color,
    stitch_jitter,
    stitch_lighting,
)

_AA = 0.85


def _x_span(x0: float, dy: float, tx: float, ty: float, px: float, py: float,
            s_lo: float, s_hi: float, t_lim: float, width: int) -> tuple[int, int]:
    lo, hi = -1e9, 1e9
    for d, off, a, b in ((tx, dy * ty, s_lo, s_hi), (px, dy * py, -t_lim, t_lim)):
        if abs(d) < 1e-9:
            if off < a or off > b:
                return 1, 0
        else:
            u0, u1 = (a - off) / d, (b - off) / d
            if u0 > u1:
                u0, u1 = u1, u0
            lo, hi = (u0 if u0 > lo else lo), (u1 if u1 < hi else hi)
    return max(0, int(math.floor(x0 + lo))), min(width - 1, int(math.ceil(x0 + hi)))


def _paint_recessed_base(plan: StitchPlan, rgba: bytearray, zbuf: array,
                         out_w: int, out_h: int, scale: float, pad: int,
                         mats: list[tuple[float, ...]]) -> None:
    gw, gh, cmap = plan.width, plan.height, plan.color_map
    eroded = bytearray(gw * gh)
    for y in range(1, gh - 1):
        row = y * gw
        for x in range(1, gw - 1):
            c = cmap[row + x]
            if c >= 0 and cmap[row + x - 1] >= 0 and cmap[row + x + 1] >= 0 \
                    and cmap[row - gw + x] >= 0 and cmap[row + gw + x] >= 0:
                eroded[row + x] = c + 1
    inv_s = 1.0 / scale
    cols = [bytes((int(m[0] * 0.28), int(m[1] * 0.28), int(m[2] * 0.28), 245)) for m in mats]
    for y in range(pad, out_h - pad):
        gy = int((y - pad) * inv_s)
        if not (0 <= gy < gh):
            continue
        grow, orow = gy * gw, y * out_w
        for x in range(pad, out_w - pad):
            gx = int((x - pad) * inv_s)
            if 0 <= gx < gw and eroded[grow + gx]:
                p = (orow + x) * 4
                rgba[p:p + 4] = cols[eroded[grow + gx] - 1]
                zbuf[orow + x] = 2


def _draw_shadow(rgba: bytearray, zbuf: array, out_w: int, out_h: int,
                 x0: float, y0: float, tx: float, ty: float, px: float, py: float,
                 length: float, hw: float, z_ceil: int, drop: float) -> None:
    t_lim = hw + 0.85
    y_lo = max(0, int(math.floor(min(y0, y0 + ty * length) - abs(py) * t_lim - 1.0)))
    y_hi = min(out_h - 1, int(math.ceil(max(y0, y0 + ty * length) + abs(py) * t_lim + 1.0)))
    for y in range(y_lo, y_hi + 1):
        dy = y - y0
        ix0, ix1 = _x_span(x0, dy, tx, ty, px, py, -0.4, length + 0.4, t_lim, out_w)
        if ix0 > ix1:
            continue
        orow = y * out_w
        s, t = (ix0 - x0) * tx + dy * ty, (ix0 - x0) * px + dy * py
        for x in range(ix0, ix1 + 1):
            at = -t if t < 0.0 else t
            if -0.4 <= s <= length + 0.4 and at <= t_lim:
                idx = orow + x
                if zbuf[idx] < z_ceil and rgba[idx * 4 + 3] > 20:
                    f = 1.0 - drop * (1.0 if at <= hw else (t_lim - at) / 0.85)
                    p = idx * 4
                    rgba[p] = int(rgba[p] * f)
                    rgba[p + 1] = int(rgba[p + 1] * f)
                    rgba[p + 2] = int(rgba[p + 2] * f)
            s += tx
            t += px


def _blend_px(rgba: bytearray, zbuf: array, idx: int, z: int, oz: int,
              cov: float, r8: int, g8: int, b8: int) -> None:
    al = cov if z >= oz else cov * 0.45
    ia = 1.0 - al
    p = idx * 4
    da = rgba[p + 3] / 255.0
    oa = al + da * ia
    if oa > 1e-4:
        rgba[p] = int((r8 * al + rgba[p] * da * ia) / oa)
        rgba[p + 1] = int((g8 * al + rgba[p + 1] * da * ia) / oa)
        rgba[p + 2] = int((b8 * al + rgba[p + 2] * da * ia) / oa)
        rgba[p + 3] = int(oa * 255.0)
    if z > oz and cov >= 0.55:
        zbuf[idx] = z


def _stitch_profiles(kind: int, tbl: ThreadTables) -> tuple[object, ...]:
    if kind == KIND_SATIN:
        return (tbl.u_h_sat, tbl.u_sn_sat, tbl.u_zn_sat, tbl.u_ao_sat, tbl.spec_sat, 44.0)
    return (tbl.u_h_tat, tbl.u_sn_tat, tbl.u_zn_tat, tbl.u_ao_tat, tbl.spec_tat,
            22.0 if kind != KIND_UNDERLAY else 8.0)


def _raster_row(rgba: bytearray, zbuf: array, orow: int, ix0: int, ix1: int,
                s: float, t: float, tx: float, px: float, length: float, hw: float,
                z_base: int, light: tuple[float, ...], prof: tuple[object, ...],
                tbl: ThreadTables, tw_k: float, tw_ph: int) -> None:
    u_h, u_sn, u_zn, u_ao, spec_lut, z_amp = prof
    u_tap, v_val, v_nz, v_ao, tw_lut = tbl.u_taper, tbl.v_val, tbl.v_nz, tbl.v_ao, tbl.twist
    lt, lp, ht, hp, cr, cg, cb, amb, kd, sr, sg, sb = light
    lz, hz, inv_l, aa = tbl.lz, tbl.hz, 1.0 / length, _AA
    um, vm, sm, tm = LUT_U - 1, LUT_V - 1, LUT_SPEC - 1, LUT_TWIST - 1
    for x in range(ix0, ix1 + 1):
        if -aa <= s <= length + aa:
            u = s * inv_l
            iu = 0 if u <= 0.0 else (um if u >= 1.0 else int(u * um))
            eff_hw, at = hw / u_tap[iu], (-t if t < 0.0 else t)
            if at <= eff_hw + aa:
                cov = 1.0 if at <= eff_hw else (eff_hw + aa - at) / aa
                cov *= (1.0 + s / aa) if s < 0.0 else (1.0 - (s - length) / aa if s > length else 1)
                vc = t / (eff_hw if eff_hw > 0.25 else 0.25)
                iv = 0 if vc <= -1.0 else (vm if vc >= 1.0 else int((vc + 1.0) * 0.5 * vm))
                nz, idx = v_nz[iv], orow + x
                z, oz = z_base + int(u_h[iu] * nz * z_amp), zbuf[idx]
                if z >= oz - 4 and cov > 0.02:
                    sn, zn, vv, ua = u_sn[iu], u_zn[iu], v_val[iv], u_ao[iu]
                    np_, nz_ = vv * zn, nz * zn
                    nl = lp * np_ - lt * sn + lz * nz_
                    nh = hp * np_ - ht * sn + hz * nz_
                    diff = 0.0 if nl <= -0.25 else (nl + 0.25) * 0.8
                    sp = (spec_lut[sm if nh >= 1.0 else int(nh * sm)] * ua) if nh > 0.0 else 0.0
                    lit = (amb + kd * diff) * ua * v_ao[iv] * tw_lut[
                        (int(s * tw_k + vc * 10.0) + tw_ph) & tm]
                    r8 = max(0, min(255, int(cr * lit + sr * sp)))
                    g8 = max(0, min(255, int(cg * lit + sg * sp)))
                    b8 = max(0, min(255, int(cb * lit + sb * sp)))
                    if z >= oz and cov >= 0.92:
                        p = idx * 4
                        rgba[p:p + 4] = bytes((r8, g8, b8, 255))
                        zbuf[idx] = z
                    else:
                        _blend_px(rgba, zbuf, idx, z, oz, cov, r8, g8, b8)
        s, t = s + tx, t + px


def _draw_stitch(rgba: bytearray, zbuf: array, out_w: int, out_h: int,
                 x0: float, y0: float, tx: float, ty: float, length: float, hw: float,
                 kind: int, z_base: int, light: tuple[float, ...],
                 tbl: ThreadTables, cfg: RenderConfig, tw_ph: int) -> None:
    px, py, t_lim = -ty, tx, hw + _AA
    y1 = y0 + ty * length
    y_lo = max(0, int(math.floor(min(y0, y1) - abs(py) * t_lim - 1.0)))
    y_hi = min(out_h - 1, int(math.ceil(max(y0, y1) + abs(py) * t_lim + 1.0)))
    prof = _stitch_profiles(kind, tbl)
    tw_k = cfg.twist_freq * LUT_TWIST / max(1.0, cfg.scale)
    for y in range(y_lo, y_hi + 1):
        dy = y - y0
        ix0, ix1 = _x_span(x0, dy, tx, ty, px, py, -_AA, length + _AA, t_lim, out_w)
        if ix0 <= ix1:
            _raster_row(rgba, zbuf, y * out_w, ix0, ix1,
                        (ix0 - x0) * tx + dy * ty, (ix0 - x0) * px + dy * py,
                        tx, px, length, hw, z_base, light, prof, tbl, tw_k, tw_ph)


def _z_for_stitch(st: Stitch, reg_rank: dict[int, int], total_regs: int) -> int:
    if st.kind == KIND_UNDERLAY:
        return 8
    bonus = int(28 * reg_rank.get(st.region_id, 0) / max(1, total_regs))
    return (110 + bonus) if st.kind == KIND_SATIN else (40 + bonus)


def render_plan(plan: StitchPlan, cfg: RenderConfig | None = None
                ) -> tuple[int, int, bytearray]:
    """Render a StitchPlan into an 8-bit RGBA bytearray with transparent background."""
    conf = RenderConfig() if cfg is None else cfg
    sc, pad = conf.scale, conf.padding
    out_w = int(math.ceil(plan.width * sc)) + 2 * pad
    out_h = int(math.ceil(plan.height * sc)) + 2 * pad
    rgba, zbuf = bytearray(out_w * out_h * 4), array("H", [0] * (out_w * out_h))
    tbl, mats = build_tables(conf), [lift_thread_color(c) for c in plan.palette]
    if conf.recessed_base:
        _paint_recessed_base(plan, rgba, zbuf, out_w, out_h, sc, pad, mats)
    reg_rank, n_regs = {r.rid: i for i, r in enumerate(plan.regions)}, len(plan.regions)
    sdx, sdy = conf.shadow_offset[0] * sc, conf.shadow_offset[1] * sc
    for idx, st in enumerate(plan.stitches):
        x0, y0 = st.x0 * sc + pad, st.y0 * sc + pad
        dx, dy = (st.x1 - st.x0) * sc, (st.y1 - st.y0) * sc
        ln = math.hypot(dx, dy)
        if ln < 0.6 or st.width * sc < 0.7:
            continue
        tx, ty, hw = dx / ln, dy / ln, st.width * 0.5 * sc
        is_sat, z_base = st.kind == KIND_SATIN, _z_for_stitch(st, reg_rank, n_regs)
        if is_sat and conf.shadow_strength > 0.0:
            _draw_shadow(rgba, zbuf, out_w, out_h, x0 + sdx, y0 + sdy,
                         tx, ty, -ty, tx, ln, hw * 1.10, z_base - 2, conf.shadow_strength)
        jit, tw_ph = stitch_jitter(idx, conf.jitter_satin if is_sat else conf.jitter_tatami)
        light = stitch_lighting(tbl, tx, ty, mats[st.color_id], jit, is_sat,
                                st.kind == KIND_UNDERLAY)
        _draw_stitch(rgba, zbuf, out_w, out_h, x0, y0, tx, ty, ln, hw,
                     st.kind, z_base, light, tbl, conf, tw_ph)
    return out_w, out_h, (rgba if conf.background is None else composite_bg(rgba, conf.background))


def render_to_png(plan: StitchPlan, path: str | Path,
                  cfg: RenderConfig | None = None) -> tuple[int, int]:
    """Render a StitchPlan and write the resulting RGBA PNG to disk."""
    w, h, rgba = render_plan(plan, cfg)
    write_png_rgba(path, w, h, rgba)
    return w, h
