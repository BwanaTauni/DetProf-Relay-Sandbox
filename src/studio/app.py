"""Окно студии вышивки: загрузка, послойная настройка и PNG/DST экспорт."""
from __future__ import annotations

import math
import tkinter as tk
from array import array
from dataclasses import replace
from tkinter import filedialog, messagebox, ttk

from src.embroidery.dst_io import _encode_body, export_dst, export_exp, export_pes
from src.embroidery.planner import (StitchConfig, _compute_stats, _sewing_order,
                                    plan_embroidery, plan_embroidery_png, tech_summary)
from src.embroidery.png_io import composite_bg, write_png_rgba
from src.embroidery.renderer import render_plan
from src.embroidery.shader import RenderConfig
from src.embroidery.satin import (KIND_SATIN, KIND_TATAMI, KIND_UNDERLAY,
                                  generate_curved_satin, generate_straight_satin)
from src.embroidery.tatami import generate_tatami, generate_underlay
from src.studio.canvas_view import CanvasView
from src.studio.layer_panel import LayerPanel

_MATERIALS = ("rayon", "polyester", "cotton", "metallic")
_TEXTURES = ("silky", "plush", "heavy", "macro_relief")


class Studio(tk.Tk):
    """Основное окно макета и управления процессом оцифровки."""
    def __init__(self):
        super().__init__()
        self.title("Студия вышивки | DetProf")
        self.geometry("1180x760")
        self.input_path = ""
        self.plan = None
        self.mode = tk.StringVar(value="Простой")
        self.material = tk.StringVar(value=_MATERIALS[0])
        self.texture = tk.StringVar(value=_TEXTURES[0])
        self.thread_order = []
        self._layout()

    def _layout(self) -> None:
        bar = ttk.Frame(self, padding=6); bar.pack(fill="x")
        ttk.Button(bar, text="Открыть макет", command=self.open_file).pack(side="left")
        ttk.Label(bar, text="Режим:").pack(side="left", padx=(14, 3))
        ttk.Radiobutton(bar, text="Простой", value="Простой", variable=self.mode).pack(side="left")
        ttk.Radiobutton(bar, text="Профи", value="Профи", variable=self.mode).pack(side="left")
        ttk.Label(bar, text="Материал").pack(side="left", padx=(12, 3))
        ttk.Combobox(bar, textvariable=self.material, values=_MATERIALS,
                     state="readonly", width=12).pack(side="left")
        ttk.Label(bar, text="Фактура").pack(side="left", padx=(8, 3))
        ttk.Combobox(bar, textvariable=self.texture, values=_TEXTURES,
                     state="readonly", width=14).pack(side="left")
        queue = ttk.LabelFrame(self, text="Очередь катушек", padding=4)
        queue.pack(fill="x", padx=6)
        self.spools = ttk.Treeview(queue, columns=("color",), show="headings", height=2)
        self.spools.heading("color", text="Порядок смен нити · выберите цвет и двигайте")
        self.spools.pack(side="left", fill="x", expand=True)
        ttk.Button(queue, text="↑", command=lambda: self._move_spool(-1)).pack(side="left")
        ttk.Button(queue, text="↓", command=lambda: self._move_spool(1)).pack(side="left")
        body = ttk.Panedwindow(self, orient="horizontal"); body.pack(fill="both", expand=True)
        self.canvas = CanvasView(body); self.layers = LayerPanel(body, self.rebuild)
        body.add(self.canvas, weight=4); body.add(self.layers, weight=2)
        foot = ttk.Frame(self, padding=6); foot.pack(fill="x")
        ttk.Button(foot, text="PNG · прозрачный", command=self.save_transparent).pack(side="left")
        ttk.Button(foot, text="PNG · на ткани", command=self.save_fabric).pack(side="left", padx=6)
        ttk.Button(foot, text="Tajima .DST", command=self.save_dst).pack(side="left")
        ttk.Button(foot, text="Brother .PES", command=self.save_pes).pack(side="left", padx=4)
        ttk.Button(foot, text="Melco .EXP", command=self.save_exp).pack(side="left")
        ttk.Button(foot, text="Масштаб 1:1",
                   command=lambda: self.canvas.set_scale(1.0)).pack(side="right")
        self.status = ttk.Label(foot, text="Откройте SVG или PNG-макет")
        self.status.pack(side="right", padx=12)

    def _config(self) -> StitchConfig:
        return StitchConfig(material=self.material.get(), texture=self.texture.get())

    def open_file(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("SVG и PNG", "*.svg *.txt *.png")])
        if not path: return
        try:
            self.input_path = path
            cfg = self._config()
            self.plan = (plan_embroidery_png(path, cfg) if path.lower().endswith(".png")
                         else plan_embroidery(open(path, encoding="utf-8").read(), cfg))
            self.layers.load_regions(self.plan.regions, self.plan.palette)
            self._load_spools()
            self.rebuild()
        except Exception as exc:
            messagebox.showerror("Не удалось открыть макет", str(exc))

    def rebuild(self) -> None:
        if self.plan is None: return
        cfg, settings, regs = self._config(), self.layers.layer_settings(), []
        for r in self.plan.regions:
            defaults = ("Гладь", r.stitch_angle * 180 / math.pi, 0.84)
            kind, angle, spacing = settings.get(r.rid, defaults)
            mode = {"Татами": "tatami", "Гладь": "satin_straight",
                    "Криволинейная гладь": "satin_curved"}.get(kind, r.mode)
            regs.append(replace(r, mode=mode, stitch_angle=math.radians(angle)))
        ordered = _sewing_order(regs)
        stitches = []
        for r in ordered:
            setting = settings.get(r.rid, ("Гладь", 0.0, cfg.satin_pitch))
            density = setting[2]
            local = replace(cfg, satin_pitch=density, tatami_pitch=density)
            if cfg.underlay:
                under = generate_underlay(r, local.underlay_pitch, local.tatami_len,
                                          local.tatami_width)
                stitches.extend(under)
            if r.mode == "tatami":
                rows = generate_tatami(r, local.tatami_pitch, local.tatami_len,
                                       local.tatami_stagger, local.pull_comp, local.tatami_width)
                stitches.extend(rows)
            elif r.mode == "satin_curved":
                rows = generate_curved_satin(
                    r, local.satin_pitch, local.pull_comp, local.satin_width)
                stitches.extend(rows)
            else:
                stitches.extend(generate_straight_satin(r, local.satin_pitch,
                                                        local.pull_comp, local.satin_width))
        self.plan = replace(self.plan, regions=tuple(ordered), stitches=tuple(stitches),
                            stats=_compute_stats(ordered, stitches, self.plan.palette, cfg))
        self._preview()

    def _preview(self) -> None:
        if self.plan is None: return
        conf = RenderConfig(material=self.material.get(), texture=self.texture.get())
        w, h, rgba = render_plan(self.plan, conf)
        path = ".detprof/studio-preview.png"
        write_png_rgba(path, w, h, rgba)
        source = self.input_path
        if not source.lower().endswith(".png"):
            flat = bytearray(self.plan.width * self.plan.height * 4)
            for i, cid in enumerate(self.plan.color_map):
                if cid >= 0:
                    rgb = self.plan.palette[cid]; flat[i * 4:i * 4 + 4] = bytes((*rgb, 255))
            source = ".detprof/studio-source.png"
            write_png_rgba(source, self.plan.width, self.plan.height, flat)
        self.canvas.set_images(source, path)
        self._update_tech_status()

    def _update_tech_status(self) -> None:
        if self.plan is None: return
        _, counts, _, _, thread_mm = _encode_body(self.plan, 0.145, True)
        nst, _, colors, trims = counts
        tech = tech_summary(self.plan, 0.145, nst, trims, colors, thread_mm / 1000.0)
        text = (f"{tech['width_mm']}×{tech['height_mm']} мм · {nst} стежков · "
                f"{trims} обрезок · {colors} смен · {tech['thread_m']} м · "
                f"{tech['minutes_at_850_spm']} мин (850 ст/мин)")
        self.status.config(text=text)

    def _save(self, fabric: bool) -> None:
        if self.plan is None: return
        path = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png")])
        if not path: return
        conf = RenderConfig(material=self.material.get(), texture=self.texture.get())
        w, h, rgba = render_plan(self.plan, conf)
        if fabric: rgba = composite_bg(rgba, (174, 151, 119))
        write_png_rgba(path, w, h, rgba)
        self.status.config(text=f"Сохранено: {path}")

    def save_transparent(self) -> None:
        """Export rendered stitches with transparent background."""
        self._save(False)

    def save_fabric(self) -> None:
        """Export rendered stitches over a fabric-colored background."""
        self._save(True)

    def _load_spools(self) -> None:
        self.thread_order = list(range(len(self.plan.palette)))
        self.spools.delete(*self.spools.get_children())
        for cid in self.thread_order:
            rgb = self.plan.palette[cid]
            label = "#%02x%02x%02x" % rgb
            self.spools.insert("", "end", iid=str(cid), values=(label,))

    def _move_spool(self, delta: int) -> None:
        selected = self.spools.selection()
        if not selected: return
        cid = int(selected[0]); index = self.thread_order.index(cid)
        target = max(0, min(len(self.thread_order)-1, index+delta))
        self.thread_order[index], self.thread_order[target] = (
            self.thread_order[target], self.thread_order[index])
        self.spools.move(str(cid), "", target); self.spools.selection_set(str(cid))

    def _ordered_plan(self):
        order = self.thread_order or list(range(len(self.plan.palette)))
        remap = {old: new for new, old in enumerate(order)}
        palette = tuple(self.plan.palette[i] for i in order)
        regions = tuple(replace(r, color_id=remap[r.color_id]) for r in self.plan.regions)
        stitches = tuple(replace(s, color_id=remap[s.color_id]) for s in self.plan.stitches)
        cmap = array(self.plan.color_map.typecode,
                     (remap[v] if v >= 0 else v for v in self.plan.color_map))
        return replace(self.plan, palette=palette, regions=regions,
                       stitches=stitches, color_map=cmap)

    def _save_machine(self, extension: str) -> None:
        if self.plan is None: return
        kinds = {".DST": ("Tajima DST", export_dst), ".PES": ("Brother PES", export_pes),
                 ".EXP": ("Melco EXP", export_exp)}
        label, writer = kinds[extension]
        path = filedialog.asksaveasfilename(defaultextension=extension,
                                             filetypes=[(label, "*"+extension)])
        if path:
            result = writer(self._ordered_plan(), path)
            self._update_tech_status()
            self.title(f"Студия вышивки | {extension} сохранён: {result['bytes']} байт")

    def save_dst(self) -> None:
        """Export machine stitches to Tajima DST."""
        self._save_machine(".DST")

    def save_pes(self) -> None:
        """Export machine stitches to Brother PES."""
        self._save_machine(".PES")

    def save_exp(self) -> None:
        """Export machine stitches to Melco EXP."""
        self._save_machine(".EXP")


def main() -> None:
    """Start the desktop application."""
    Studio().mainloop()


if __name__ == "__main__":
    main()
