"""Послойный список цветов и редактор типа, угла и плотности."""
from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from tkinter import ttk

from src.embroidery.planner import StitchConfig, _compute_stats, _digitize_region, _sewing_order

_TYPES = ("Татами", "Гладь", "Криволинейная гладь", "Ромбы", "Плетёнка",
          "Волна", "Кружочки", "Крестик", "Тройная контурная строчка", "Сатиновая точка")
_ART_TYPES = {"Ромбы": "diamonds", "Плетёнка": "basketweave", "Волна": "wave",
              "Кружочки": "circles", "Крестик": "cross",
              "Тройная контурная строчка": "bean_outline", "Сатиновая точка": "satin_dot"}
_LABELS = {v: k for k, v in _ART_TYPES.items()}


class LayerPanel(ttk.Frame):
    """Таблица участков с простым редактированием параметров каждого ряда."""
    def __init__(self, master, on_change=None):
        super().__init__(master)
        self.on_change = on_change
        self._regions = ()
        self.tree = ttk.Treeview(self, columns=("color", "type", "angle", "density"),
                                 show="headings", height=12)
        for key, label, width in (("color", "Цвет", 90), ("type", "Стежок", 150),
                                  ("angle", "Угол°", 65), ("density", "Шаг px", 70)):
            self.tree.heading(key, text=label); self.tree.column(key, width=width, anchor="center")
        self.tree.pack(fill="both", expand=True)
        form = ttk.Frame(self); form.pack(fill="x", pady=6)
        self.kind = tk.StringVar(value=_TYPES[0]); self.angle = tk.StringVar(value="0")
        self.density = tk.StringVar(value="0.84")
        ttk.Combobox(form, textvariable=self.kind, values=_TYPES,
                     state="readonly", width=20).pack(side="left")
        ttk.Entry(form, textvariable=self.angle, width=6).pack(side="left", padx=3)
        ttk.Entry(form, textvariable=self.density, width=7).pack(side="left", padx=3)
        ttk.Button(form, text="Применить", command=self.apply).pack(side="left", padx=3)
        self.tree.bind("<<TreeviewSelect>>", self._selected)

    def load_regions(self, regions, palette) -> None:
        """Fill the list with current connected regions and default stitch settings."""
        self._regions = tuple(regions)
        self.tree.delete(*self.tree.get_children())
        for r in regions:
            rgb = palette[r.color_id]
            color = "#%02x%02x%02x" % rgb
            label = _LABELS.get(r.mode, "Татами" if r.mode == "tatami" else (
                "Криволинейная гладь" if r.mode == "satin_curved" else "Гладь"))
            self.tree.insert("", "end", iid=str(r.rid), values=(color, label,
                              round(r.stitch_angle * 180 / 3.14159265), "0.84"))

    def select_region(self, rid: int) -> None:
        """Select a layer from a canvas hit and show its edit values."""
        iid = str(rid)
        if iid in self.tree.get_children():
            self.tree.selection_set(iid); self.tree.focus(iid); self.tree.see(iid)
            self._selected()

    def _selected(self, _event=None) -> None:
        sel = self.tree.selection()
        if not sel: return
        _, kind, angle, density = self.tree.item(sel[0], "values")
        self.kind.set(kind); self.angle.set(str(angle)); self.density.set(str(density))

    def _apply_art(self, selected: tuple[str, ...]) -> bool:
        owner = getattr(self.master, "master", None)
        plan = getattr(owner, "plan", None)
        mode = _ART_TYPES.get(self.kind.get())
        if plan is None or mode is None: return False
        settings = self.layer_settings(); changed = []
        for r in self._regions:
            changed.append(replace(r, mode=mode) if str(r.rid) in selected else r)
        ordered = _sewing_order(changed)
        cfg = StitchConfig(material=owner.material.get(), texture=owner.texture.get(),
                           motif_pitch=settings.get(int(selected[0]), ("", 0, 8.0))[2])
        stitches = [s for r in ordered for s in _digitize_region(r, cfg)]
        owner.plan = replace(plan, regions=tuple(ordered), stitches=tuple(stitches),
                             stats=_compute_stats(ordered, stitches, plan.palette, cfg))
        self._regions = tuple(ordered); owner._preview()
        return True

    def apply(self) -> None:
        """Apply editor values to selected region and notify the main window."""
        selected = self.tree.selection()
        for iid in selected:
            vals = list(self.tree.item(iid, "values"))
            vals[1:] = [self.kind.get(), self.angle.get(), self.density.get()]
            self.tree.item(iid, values=vals)
        if selected and self._apply_art(selected): return
        if self.on_change: self.on_change()

    def layer_settings(self) -> dict[int, tuple[str, float, float]]:
        """Return per-region (stitch type, angle degrees, spacing pixels)."""
        out = {}
        for iid in self.tree.get_children():
            _, kind, angle, density = self.tree.item(iid, "values")
            try: out[int(iid)] = kind, float(angle), max(0.2, float(density))
            except ValueError: continue
        return out
