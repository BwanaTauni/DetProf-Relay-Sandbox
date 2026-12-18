"""Послойный список цветов и редактор типа, угла и плотности."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk


_TYPES = ("Татами", "Гладь", "Криволинейная гладь")


class LayerPanel(ttk.Frame):
    """Таблица участков с простым редактированием параметров каждого ряда."""
    def __init__(self, master, on_change=None):
        super().__init__(master)
        self.on_change = on_change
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
        self.tree.delete(*self.tree.get_children())
        for r in regions:
            rgb = palette[r.color_id]
            color = "#%02x%02x%02x" % rgb
            label = "Татами" if r.mode == "tatami" else (
                "Криволинейная гладь" if r.mode == "satin_curved" else "Гладь")
            self.tree.insert("", "end", iid=str(r.rid), values=(color, label,
                              round(r.stitch_angle * 180 / 3.14159265), "0.84"))

    def _selected(self, _event=None) -> None:
        sel = self.tree.selection()
        if not sel: return
        _, kind, angle, density = self.tree.item(sel[0], "values")
        self.kind.set(kind); self.angle.set(str(angle)); self.density.set(str(density))

    def apply(self) -> None:
        """Apply editor values to selected region and notify the main window."""
        for iid in self.tree.selection():
            vals = list(self.tree.item(iid, "values"))
            vals[1:] = [self.kind.get(), self.angle.get(), self.density.get()]
            self.tree.item(iid, values=vals)
        if self.on_change: self.on_change()

    def layer_settings(self) -> dict[int, tuple[str, float, float]]:
        """Return per-region (stitch type, angle degrees, spacing pixels)."""
        out = {}
        for iid in self.tree.get_children():
            _, kind, angle, density = self.tree.item(iid, "values")
            try: out[int(iid)] = kind, float(angle), max(0.2, float(density))
            except ValueError: continue
        return out
