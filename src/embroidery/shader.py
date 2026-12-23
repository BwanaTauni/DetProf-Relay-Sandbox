"""Anisotropic 3D rayon thread shading model and precomputed fast lookup tables."""
from __future__ import annotations

import math
from dataclasses import dataclass

from src.embroidery.svg_io import RGB

LUT_U = 128
LUT_V = 64
LUT_SPEC = 128
LUT_TWIST = 64


@dataclass(frozen=True)
class RenderConfig:
    """Visual lighting and rasterization parameters for realistic embroidery rendering."""
    scale: float = 3.0
    padding: int = 8
    light_dir: tuple[float, float, float] = (-0.28, -0.62, 0.73)
    twist_strength: float = 0.024  # W34: меньше периодической модуляции — без «бревенчатых» полос
    twist_freq: float = 0.48
    jitter_tatami: float = 0.032
    jitter_satin: float = 0.056
    shadow_strength: float = 0.28
    shadow_offset: tuple[float, float] = (0.35, 0.48)
    satin_arch: float = 0.50  # W34: мягче выгиб нормалей
    tatami_arch: float = 0.46
    recessed_base: bool = True
    background: RGB | None = None
    material: str = "rayon"
    texture: str = "silky"
    motif: str = "none"
    layer: str = "full"  # W03: full | fabric | stitch | tech


@dataclass(frozen=True)
class ThreadTables:
    """Precomputed profile and specular LUTs shared across all stitches."""
    lx: float
    ly: float
    lz: float
    hx: float
    hy: float
    hz: float
    u_h_tat: tuple[float, ...]
    u_sn_tat: tuple[float, ...]
    u_zn_tat: tuple[float, ...]
    u_ao_tat: tuple[float, ...]
    u_h_sat: tuple[float, ...]
    u_sn_sat: tuple[float, ...]
    u_zn_sat: tuple[float, ...]
    u_ao_sat: tuple[float, ...]
    u_taper: tuple[float, ...]
    v_val: tuple[float, ...]
    v_nz: tuple[float, ...]
    v_ao: tuple[float, ...]
    spec_tat: tuple[float, ...]
    spec_sat: tuple[float, ...]
    twist: tuple[float, ...]
    material: str = "rayon"
    texture: str = "silky"
    motif: str = "none"


def _norm3(x: float, y: float, z: float) -> tuple[float, float, float]:
    ln = math.sqrt(x * x + y * y + z * z)
    return (x / ln, y / ln, z / ln) if ln > 1e-9 else (0.0, 0.0, 1.0)


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _build_u_tables(is_satin: bool, arch: float, texture: str
                    ) -> tuple[tuple[float, ...], ...]:
    hs, sns, zns, aos = [], [], [], []
    exp_h = {"silky": 0.52, "plush": 0.30, "heavy": 0.24,
             "macro_relief": 0.72}.get(texture, 0.48 if is_satin else 0.38)
    height = {"silky": 0.84, "plush": 1.0, "heavy": 1.0,
              "macro_relief": 1.0}.get(texture, 1.0)
    ao_min = (0.34 if texture == "macro_relief" else
              (0.62 if texture == "plush" else (0.56 if is_satin else 0.48)))
    ao_span = 0.24 if texture == "macro_relief" else (0.20 if texture == "plush" else
                                                        (0.11 if is_satin else 0.16))
    for i in range(LUT_U):
        u = i / (LUT_U - 1)
        su = max(0.0, math.sin(math.pi * u))
        cu = math.cos(math.pi * u)
        hs.append(min(1.0, (su ** exp_h) * height))
        raw_sl = cu * (0.85 + 0.45 * abs(cu)) if is_satin else cu * (0.50 + 0.85 * abs(cu))
        sl = _clamp(raw_sl, -1.1, 1.1) * arch
        inv_n = 1.0 / math.sqrt(1.0 + sl * sl)
        sns.append(sl * inv_n)
        zns.append(inv_n)
        t = _clamp(min(u, 1.0 - u) / ao_span)
        aos.append(ao_min + (1.0 - ao_min) * (t * t * (3.0 - 2.0 * t)))
    return tuple(hs), tuple(sns), tuple(zns), tuple(aos)


def _build_v_tables() -> tuple[tuple[float, ...], tuple[float, ...], tuple[float, ...]]:
    vs, nzs, aos = [], [], []
    for i in range(LUT_V):
        v = (i / (LUT_V - 1)) * 2.0 - 1.0
        nz = math.sqrt(max(0.08, 1.0 - v * v))
        vs.append(v * 0.86)
        nzs.append(nz)
        aos.append(0.76 + 0.24 * (nz ** 0.70))
    return tuple(vs), tuple(nzs), tuple(aos)


def build_tables(cfg: RenderConfig) -> ThreadTables:
    """Build normalized light/half vectors and all shading LUTs."""
    lx, ly, lz = _norm3(*cfg.light_dir)
    hx, hy, hz = _norm3(lx, ly, lz + 1.0)
    uh_t, usn_t, uzn_t, uao_t = _build_u_tables(False, cfg.tatami_arch, cfg.texture)
    uh_s, usn_s, uzn_s, uao_s = _build_u_tables(True, cfg.satin_arch, cfg.texture)
    vv, vnz, vao = _build_v_tables()
    taper = []
    for i in range(LUT_U):
        u = i / (LUT_U - 1)
        e = _clamp(min(u, 1.0 - u) / 0.09)
        taper.append(1.0 / (0.74 + 0.26 * (e * e * (3.0 - 2.0 * e))))
    power = {"silky": 16.0, "plush": 6.0,  # W34: шире блик у шёлка
             "heavy": 8.0,
             "macro_relief": 16.0}.get(cfg.texture, 12.0)
    spec_t = tuple((i / (LUT_SPEC - 1)) ** power for i in range(LUT_SPEC))
    spec_s = tuple((i / (LUT_SPEC - 1)) ** max(4.0, power - 1.0)
                   for i in range(LUT_SPEC))
    twist = cfg.twist_strength * {"silky": 0.55, "plush": 2.4, "heavy": 5.0,
                                  "macro_relief": 3.0}.get(cfg.texture, 1.0)
    tw = tuple(1.0 + twist * math.sin(2.0 * math.pi * i / LUT_TWIST)
               for i in range(LUT_TWIST))
    return ThreadTables(lx, ly, lz, hx, hy, hz, uh_t, usn_t, uzn_t, uao_t,
                        uh_s, usn_s, uzn_s, uao_s, tuple(taper), vv, vnz, vao,
                        spec_t, spec_s, tw, cfg.material, cfg.texture, cfg.motif)


def lift_thread_color(rgb: RGB) -> tuple[float, float, float, float, float, float, float]:
    """Lift crushed near-black albedos and return (r, g, b, amb, kd, ks_tat, ks_sat)."""
    r, g, b = float(rgb[0]), float(rgb[1]), float(rgb[2])
    lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    if lum < 0.16:
        boost = (0.16 - lum) / 0.16
        r = r * (1.0 - 0.55 * boost) + 25.0 * boost
        g = g * (1.0 - 0.55 * boost) + 25.5 * boost
        b = b * (1.0 - 0.55 * boost) + 24.5 * boost
        lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    amb = 0.37 - 0.04 * lum
    kd = 0.78 + 0.06 * lum
    ks_tat = 0.23 + 0.08 * lum
    ks_sat = 0.14 + 0.06 * lum
    return r, g, b, amb, kd, ks_tat, ks_sat


def stitch_jitter(idx: int, strength: float) -> tuple[float, int]:
    """Deterministic per-stitch reflectance jitter and twist-phase offset."""
    h = ((idx * 2654435761) ^ (idx >> 7)) & 0xFFFFFFFF
    h = ((h ^ (h >> 15)) * 2246822519) & 0xFFFFFFFF
    jit = 1.0 + (((h & 0xFF) / 127.5) - 1.0) * strength
    phase = (h >> 12) & (LUT_TWIST - 1)
    return jit, phase


def stitch_lighting(tbl: ThreadTables, tx: float, ty: float,
                    mat: tuple[float, ...], jitter: float, is_satin: bool,
                    is_underlay: bool) -> tuple[float, ...]:
    """Compute per-stitch constant dot products and anisotropic Kajiya-Kay weights."""
    px, py = -ty, tx
    lt, lp = tx * tbl.lx + ty * tbl.ly, px * tbl.lx + py * tbl.ly
    ht, hp = tx * tbl.hx + ty * tbl.hy, px * tbl.hx + py * tbl.hy
    sin_tl = math.sqrt(max(0.0, 1.0 - lt * lt))
    sin_th = math.sqrt(max(0.0, 1.0 - ht * ht))
    aniso_d = 0.86 + 0.22 * sin_tl
    aniso_s = 0.60 + 0.50 * (sin_th * sin_th)
    r, g, b, amb, kd, ks_tat, ks_sat = mat
    material = {"rayon": (1.05, 1.35), "polyester": (0.90, 0.42),
                "cotton": (0.66, 0.0), "metallic": (1.05, 2.6)}
    texture = {"silky": (0.92, 1.4), "plush": (1.25, 0.38),
               "heavy": (1.42, 0.62), "macro_relief": (0.82, 0.95)}
    md, ms = material.get(tbl.material, material["rayon"])
    td, ts = texture.get(tbl.texture, texture["silky"])
    pd, ps = {"diamonds": (1.05, 0.95), "basketweave": (0.96, 1.08),
              "wave": (1.0, 1.12), "circles": (1.08, 0.9), "cross": (0.9, 1.14),
              "bean_outline": (1.02, 1.18), "satin_dot": (1.1, 1.12)}.get(
                  tbl.motif, (1.0, 1.0))
    kd, ks_tat, ks_sat = kd * md * td * pd, ks_tat * ms * ts * ps, ks_sat * ms * ts * ps
    sc = 0.38 if is_underlay else jitter
    ks = 0.0 if is_underlay or tbl.material == "cotton" else (
        (ks_sat if is_satin else ks_tat) * aniso_s)
    if tbl.material == "metallic":
        sr = (r * 0.72 + g * 0.18) * ks * 2.4
        sg = (g * 0.72 + b * 0.18) * ks * 2.4
        sb = (b * 0.72 + r * 0.18) * ks * 2.4
    else:
        sr, sg, sb = (0.28 * r + 183.6) * ks, (0.28 * g + 183.6) * ks, (0.28 * b + 183.6) * ks
    return (lt, lp, ht, hp, r, g, b, amb * sc * aniso_d, kd * sc * aniso_d, sr, sg, sb)
