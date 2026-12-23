"""High-speed pure-Python RGBA + height-buffer 3D embroidery stitch rasterizer."""
from __future__ import annotations

import math
from array import array
from pathlib import Path

from src.embroidery.planner import RenderCancelled, StitchPlan
from src.embroidery.png_io import composite_bg, write_png_rgba
from src.embroidery.satin import KIND_SATIN, KIND_UNDERLAY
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
_INV_AA = 1.0 / _AA
_MAX_THREAD_HW = 7.0  # 14 render px ~= 1.4 mm at the 10 px/mm output scale.
_UM, _VM, _SM, _TM = LUT_U - 1, LUT_V - 1, LUT_SPEC - 1, LUT_TWIST - 1
_LAYERS = ("full", "fabric", "stitch", "tech")  # W03: слои без источника


def _paint_recessed_base(plan: StitchPlan, rgba: bytearray, zbuf: array,
                         out_w: int, out_h: int, scale: float, pad: int,
                         mats: list[tuple[float, ...]]) -> None:
    """Paint eroded recessed interior base using fast run-length row replication."""
    gw, gh, cmap = plan.width, plan.height, plan.color_map
    cols = [bytes((int(m[0] * 0.28), int(m[1] * 0.28), int(m[2] * 0.28), 245)) * out_w
            for m in mats]
    xs = [min(out_w - pad, max(pad, pad + int(round(x * scale)))) for x in range(gw + 1)]
    ys = [min(out_h - pad, max(pad, pad + int(round(y * scale)))) for y in range(gh + 1)]
    stride, blank_r = out_w * 4, bytes(out_w * 4)
    blank_z, fill_z = array("H", [0] * out_w), array("H", [2] * out_w)
    for gy in range(1, gh - 1):
        y0, y1 = ys[gy], ys[gy + 1]
        if y0 >= y1:
            continue
        row, rbuf, zrow, dirty = gy * gw, bytearray(blank_r), array("H", blank_z), False
        for gx in range(1, gw - 1):
            c = cmap[row + gx]
            if c >= 0 and cmap[row + gx - 1] >= 0 and cmap[row + gx + 1] >= 0 \
                    and cmap[row - gw + gx] >= 0 and cmap[row + gw + gx] >= 0:
                x0, x1 = xs[gx], xs[gx + 1]
                if x0 < x1:
                    rbuf[x0 * 4:x1 * 4] = cols[c][:(x1 - x0) * 4]
                    zrow[x0:x1] = fill_z[:x1 - x0]
                    dirty = True
        if dirty:
            rb = bytes(rbuf)
            for y in range(y0, y1):
                rgba[y * stride:(y + 1) * stride] = rb
                zbuf[y * out_w:(y + 1) * out_w] = zrow


def _row_bounds(x0: float, dy: float, ty: float, py: float, itx: float, ipx: float,
                s_lo: float, s_hi: float, t_lim: float, width: int) -> tuple[int, int]:
    lo, hi, os, ot = -1e9, 1e9, dy * ty, dy * py
    if itx:
        a, b = (s_lo - os) * itx, (s_hi - os) * itx
        lo, hi = (a, b) if a <= b else (b, a)
    elif os < s_lo or os > s_hi:
        return 1, 0
    if ipx:
        a, b = (-t_lim - ot) * ipx, (t_lim - ot) * ipx
        if a > b:
            a, b = b, a
        if a > lo: lo = a
        if b < hi: hi = b
    elif ot < -t_lim or ot > t_lim:
        return 1, 0
    fx0, fx1 = x0 + lo, x0 + hi
    ix0, ix1 = int(fx0), int(fx1)
    if fx0 < ix0: ix0 -= 1
    if fx1 > ix1: ix1 += 1
    return (0 if ix0 < 0 else ix0), (width - 1 if ix1 >= width else ix1)


def _draw_shadow(rgba: bytearray, zbuf: array, out_w: int, out_h: int,
                 x0: float, y0: float, tx: float, ty: float, px: float, py: float,
                 length: float, hw: float, z_ceil: int, drop: float,
                 band: tuple[int, int] = (0, 1 << 30)) -> None:
    t_lim = hw + 0.85
    itx = 1.0 / tx if (tx > 1e-9 or tx < -1e-9) else 0.0
    ipx = 1.0 / px if (px > 1e-9 or px < -1e-9) else 0.0
    apy = (-py if py < 0.0 else py) * t_lim + 1.0
    y1, s_hi, inv_f = y0 + ty * length, length + 0.4, 1.0 / 0.85
    y_lo = max(0, int((y0 if y0 < y1 else y1) - apy))
    y_hi = min(out_h - 1, int((y1 if y1 > y0 else y0) + apy))
    for y in range(max(y_lo, band[0]), min(y_hi, band[1] - 1) + 1):
        dy = y - y0
        ix0, ix1 = _row_bounds(x0, dy, ty, py, itx, ipx, -0.4, s_hi, t_lim, out_w)
        if ix0 > ix1:
            continue
        orow = y * out_w
        s, t = (ix0 - x0) * tx + dy * ty, (ix0 - x0) * px + dy * py
        for idx in range(orow + ix0, orow + ix1 + 1):
            at = -t if t < 0.0 else t
            if -0.4 <= s <= s_hi and at <= t_lim and zbuf[idx] < z_ceil:
                p = idx * 4
                if rgba[p + 3] > 20:
                    f = 1.0 - drop * (1.0 if at <= hw else (t_lim - at) * inv_f)
                    rgba[p] = int(rgba[p] * f)
                    rgba[p + 1] = int(rgba[p + 1] * f)
                    rgba[p + 2] = int(rgba[p + 2] * f)
            s += tx; t += px


def _blend_px(rgba: bytearray, zbuf: array, idx: int, z: int, oz: int,
              cov: float, r8: int, g8: int, b8: int) -> None:
    al = cov if z >= oz else cov * 0.45
    ia, p = 1.0 - al, idx * 4
    da8 = rgba[p + 3]
    if da8 == 255:
        rgba[p] = int(r8 * al + rgba[p] * ia)
        rgba[p + 1] = int(g8 * al + rgba[p + 1] * ia)
        rgba[p + 2] = int(b8 * al + rgba[p + 2] * ia)
    else:
        da = da8 * (1.0 / 255.0)
        oa = al + da * ia
        if oa > 1e-4:
            inv_oa, da_ia = 1.0 / oa, da * ia
            rgba[p] = int((r8 * al + rgba[p] * da_ia) * inv_oa)
            rgba[p + 1] = int((g8 * al + rgba[p + 1] * da_ia) * inv_oa)
            rgba[p + 2] = int((b8 * al + rgba[p + 2] * da_ia) * inv_oa)
            rgba[p + 3] = int(oa * 255.0)
    if z > oz and cov >= 0.55:
        zbuf[idx] = z


def _stitch_rows(x0: float, y0: float, tx: float, ty: float, length: float, hw: float,
                 out_w: int, out_h: int, band: tuple[int, int] = (0, 1 << 30)
                 ) -> list[tuple[int, int, float, float]]:
    px, py, t_lim = -ty, tx, hw + _AA
    itx = 1.0 / tx if (tx > 1e-9 or tx < -1e-9) else 0.0
    ipx = 1.0 / px if (px > 1e-9 or px < -1e-9) else 0.0
    apy = (-py if py < 0.0 else py) * t_lim + 1.0
    y1, s_hi, rows = y0 + ty * length, length + _AA, []
    for y in range(max(band[0], 0, int((y0 if y0 < y1 else y1) - apy)),
                   min(out_h, band[1], int((y1 if y1 > y0 else y0) + apy) + 1)):
        dy = y - y0
        ix0, ix1 = _row_bounds(x0, dy, ty, py, itx, ipx, -_AA, s_hi, t_lim, out_w)
        if ix0 <= ix1:
            dx0, orow = ix0 - x0, y * out_w
            rows.append((orow + ix0, orow + ix1, dx0 * tx + dy * ty, dx0 * px + dy * py))
    return rows


def _draw_stitch(rgba: bytearray, zbuf: array, out_w: int, out_h: int, x0: float, y0: float,
                 tx: float, ty: float, length: float, hw: float, z_base: int,
                 light: tuple[float, ...], prof: tuple[object, ...], tw_k: float,
                 tw_ph: int, band: tuple[int, int] = (0, 1 << 30)) -> None:
    u_h, u_sn, u_zn, u_ao, spec_lut, z_amp, u_w, u_tap, v_val, v_nz, v_ao, tw_lut, lz, hz = prof
    lt, lp, ht, hp, cr, cg, cb, amb, kd, sr, sg, sb = light
    px, inv_hw, u_mul, s_hi, z_max = -ty, 1.0 / hw, _UM / length, length + _AA, z_base + int(
        z_amp) + 4
    for idx, end, s, t in _stitch_rows(x0, y0, tx, ty, length, hw, out_w, out_h, band):
        while idx <= end:
            oz = zbuf[idx]
            if z_max >= oz and -_AA <= s <= s_hi:
                iu = 0 if s <= 0.0 else (_UM if s >= length else int(s * u_mul))
                eff_hw, at = hw * u_w[iu], (-t if t < 0.0 else t)
                if at <= eff_hw + _AA:
                    vc = t * inv_hw * u_tap[iu]
                    iv = 0 if vc <= -1.0 else (_VM if vc >= 1.0 else int((vc + 1.0) * 31.5))
                    nz = v_nz[iv]; z = z_base + int(u_h[iu] * nz * z_amp)
                    if z >= oz - 4:
                        cov = 1.0 if at <= eff_hw else (eff_hw + _AA - at) * _INV_AA
                        if s < 0.0: cov *= 1.0 + s * _INV_AA
                        elif s > length: cov *= 1.0 - (s - length) * _INV_AA
                        if cov > 0.02:
                            sn, zn, ua = u_sn[iu], u_zn[iu], u_ao[iu]
                            np_, nz_ = v_val[iv] * zn, nz * zn
                            nl = lp * np_ - lt * sn + lz * nz_; nh = hp * np_ - ht * sn + hz * nz_
                            diff = 0.0 if nl <= -0.25 else (nl + 0.25) * 0.8
                            sp = spec_lut[_SM if nh >= 1 else int(nh * _SM)] * ua if nh > 0 else 0
                            tw = tw_lut[(int(s * tw_k + vc * 10.0) + tw_ph) & _TM]
                            lit = (amb + kd * diff) * ua * v_ao[iv] * tw
                            r8 = int(cr * lit + sr * sp); g8 = int(cg * lit + sg * sp)
                            b8 = int(cb * lit + sb * sp)
                            r8 = 255 if r8 > 255 else r8; g8 = 255 if g8 > 255 else g8
                            b8 = 255 if b8 > 255 else b8
                            if z >= oz and cov >= 0.92:
                                p = idx * 4; zbuf[idx] = z
                                rgba[p] = r8; rgba[p + 1] = g8; rgba[p + 2] = b8; rgba[p + 3] = 255
                            else:
                                _blend_px(rgba, zbuf, idx, z, oz, cov, r8, g8, b8)
            s += tx; t += px; idx += 1


def _make_profiles(tbl: ThreadTables) -> tuple[tuple[object, ...], ...]:
    u_w = tuple(1.0 / t for t in tbl.u_taper)
    tail = (u_w, tbl.u_taper, tbl.v_val, tbl.v_nz, tbl.v_ao, tbl.twist, tbl.lz, tbl.hz)
    return ((tbl.u_h_tat, tbl.u_sn_tat, tbl.u_zn_tat, tbl.u_ao_tat, tbl.spec_tat, 22.0) + tail,
            (tbl.u_h_sat, tbl.u_sn_sat, tbl.u_zn_sat, tbl.u_ao_sat, tbl.spec_sat, 44.0) + tail,
            (tbl.u_h_tat, tbl.u_sn_tat, tbl.u_zn_tat, tbl.u_ao_tat, tbl.spec_tat, 8.0) + tail)


def _keep_stitch(layer: str, kind: int) -> bool:
    """W03: фотореалистичная строчка (stitch) отделена от технического слоя (tech)."""
    if layer == "full":
        return True
    if layer == "fabric":
        return False
    if layer == "stitch":
        return kind != KIND_UNDERLAY
    return True  # W30 tech: весь путь стежков вкл. подложку (прыжки/триммы — только в dst_io)


_TILE_PX = 256  # W07: высота полосы (tile) рендера, пикс.


def _clip_seg(x0: float, y0: float, x1: float, y1: float, w: float, h: float):
    """W17: отрезок в прямоугольнике холста (Liang-Barsky); None — полностью снаружи."""
    t0, t1, dx, dy = 0.0, 1.0, x1 - x0, y1 - y0
    for p, q in ((-dx, x0), (dx, w - x0), (-dy, y0), (dy, h - y0)):
        if p == 0.0:
            if q < 0.0:
                return None
            continue
        r = q / p
        if p < 0.0:
            if r > t1:
                return None
            t0 = max(t0, r)
        else:
            if r < t0:
                return None
            t1 = min(t1, r)
    return (x0 + dx * t0, y0 + dy * t0, x0 + dx * t1, y0 + dy * t1)


def _stitch_jobs(plan: StitchPlan, conf: RenderConfig, tbl: ThreadTables, mats: list,
                 cancel=None) -> list[tuple]:
    """W07: подготовить стежки один раз: (ymin, ymax, shadow|None, stitch) в исходном порядке."""
    sc, pad = conf.scale, conf.padding
    profs, tw_k = _make_profiles(tbl), conf.twist_freq * LUT_TWIST / max(1.0, sc)
    reg_rank, n_regs = {r.rid: i for i, r in enumerate(plan.regions)}, max(1, len(plan.regions))
    sdx, sdy = conf.shadow_offset[0] * sc, conf.shadow_offset[1] * sc
    margin, jobs = 16.0 + abs(sdx) + abs(sdy), []
    for idx, st in enumerate(plan.stitches):
        if cancel is not None and idx % 256 == 0 and cancel():
            raise RenderCancelled("render")
        if not _keep_stitch(conf.layer, st.kind):
            continue
        seg = _clip_seg(st.x0, st.y0, st.x1, st.y1, float(plan.width), float(plan.height))
        if seg is None:  # W17: шальной стежок вне холста — не рисуем
            continue
        st = st._replace(x0=seg[0], y0=seg[1], x1=seg[2], y1=seg[3])
        x0, y0 = st.x0 * sc + pad, st.y0 * sc + pad
        dx, dy = (st.x1 - st.x0) * sc, (st.y1 - st.y0) * sc
        ln = math.hypot(dx, dy)
        if ln < 0.6 or st.width * sc < 0.7:
            continue
        tx, ty = dx / ln, dy / ln
        hw = min(st.width * 0.5 * sc, _MAX_THREAD_HW)
        is_sat = st.kind == KIND_SATIN
        bonus = (28 * reg_rank.get(st.region_id, 0)) // n_regs
        z_base = 8 if st.kind == KIND_UNDERLAY else ((110 if is_sat else 40) + bonus)
        shadow = None
        if is_sat and conf.shadow_strength > 0.0:
            shadow = (x0 + sdx, y0 + sdy, tx, ty, -ty, tx, ln, min(hw * 1.10, _MAX_THREAD_HW),
                      z_base - 2, conf.shadow_strength)
        jit, tw_ph = stitch_jitter(idx, conf.jitter_satin if is_sat else conf.jitter_tatami)
        light = stitch_lighting(tbl, tx, ty, mats[st.color_id], jit, is_sat,
                                st.kind == KIND_UNDERLAY)
        y1 = y0 + ty * ln
        jobs.append((min(y0, y1) - margin, max(y0, y1) + margin, shadow,
                     (x0, y0, tx, ty, ln, hw, z_base, light, profs[st.kind], tw_k, tw_ph)))
    return jobs


def render_plan(plan: StitchPlan, cfg: RenderConfig | None = None, cancel=None,
                tile_px: int = _TILE_PX) -> tuple[int, int, bytearray]:
    """Render a StitchPlan into an 8-bit RGBA bytearray; stitches are drawn tile by tile."""
    conf = RenderConfig() if cfg is None else cfg
    if conf.layer not in _LAYERS:
        raise ValueError(f"unknown render layer: {conf.layer}")
    sc, pad = conf.scale, conf.padding
    out_w, out_h = int(math.ceil(plan.width * sc)) + 2 * pad, int(
        math.ceil(plan.height * sc)) + 2 * pad
    rgba, zbuf = bytearray(out_w * out_h * 4), array("H", [0] * (out_w * out_h))
    tbl, mats = build_tables(conf), [lift_thread_color(c) for c in plan.palette]
    if conf.recessed_base and conf.layer in ("full", "fabric"):
        _paint_recessed_base(plan, rgba, zbuf, out_w, out_h, sc, pad, mats)
    jobs = _stitch_jobs(plan, conf, tbl, mats, cancel)
    step = max(1, tile_px)
    buckets: list[list[tuple]] = [[] for _ in range(-(-out_h // step))]
    for job in jobs:  # порядок стежков внутри полосы сохраняется -> пиксели те же
        for t in range(max(0, int(job[0]) // step), min(len(buckets) - 1, int(job[1]) // step) + 1):
            buckets[t].append(job)
    for t, bucket in enumerate(buckets):
        if not bucket:  # пустая полоса пропускается
            continue
        if cancel is not None and cancel():
            raise RenderCancelled("render")
        lo, hi = t * step, min(out_h, (t + 1) * step)
        for _, _, shadow, stitch in bucket:
            if shadow is not None:
                _draw_shadow(rgba, zbuf, out_w, out_h, *shadow, band=(lo, hi))
            _draw_stitch(rgba, zbuf, out_w, out_h, *stitch, band=(lo, hi))
    return out_w, out_h, (rgba if conf.background is None else composite_bg(rgba, conf.background))


def render_to_png(plan: StitchPlan, path: str | Path,
                  cfg: RenderConfig | None = None, compress_level: int = 3,
                  cancel=None) -> tuple[int, int]:
    """Render a StitchPlan and write the resulting RGBA PNG to disk."""
    w, h, rgba = render_plan(plan, cfg, cancel)
    write_png_rgba(path, w, h, rgba, compress_level=compress_level)
    return w, h
