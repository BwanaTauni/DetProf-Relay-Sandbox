"""Интерактивный холст: сравнение, рамка области, масштаб 1:1 и миллиметровая линейка."""
from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk

from src.embroidery.motifs import _trace_rings


class CanvasView(ttk.Frame):
    """Холст с независимыми исходным и готовым изображениями."""
    def __init__(self, master, mm_per_px: float = 0.145):
        super().__init__(master)
        self.mm_per_px = mm_per_px
        self.scale = 1.0
        self.before = self.after = None
        self.before_path = self.after_path = ""
        self.curtain = 0.5
        self.box = [40, 40, 360, 260]
        self.drag = ""
        self.selected = None
        self.regions = ()
        self.on_region = None
        self.image_factor = 1.0
        self.canvas = tk.Canvas(self, background="#24282d", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self._draw)
        self.canvas.bind("<Button-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._move)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<MouseWheel>", self._wheel)

    def set_images(self, before_path: str, after_path: str) -> None:
        """Load source and rendered PNG images for comparison."""
        self.before_path, self.after_path = before_path, after_path
        self.before = tk.PhotoImage(file=before_path)
        self.after = tk.PhotoImage(file=after_path)
        owner = getattr(self.master, "master", None)
        panel, plan = getattr(owner, "layers", None), getattr(owner, "plan", None)
        self.regions = getattr(panel, "_regions", ())
        self.on_region = getattr(panel, "select_region", None)
        if plan is not None:
            self.image_factor = max(0.01, (self.after.width()-16) / max(1, plan.width))
            if self.before.width() == plan.width and abs(self.image_factor-3.0) < 0.02:
                self._source_scaled = self.before.zoom(3, 3)
                self.before = tk.PhotoImage(width=self.after.width(), height=self.after.height())
                self.before.tk.call(self.before, "copy", self._source_scaled, "-to", 8, 8)
        self._draw()

    def set_scale(self, scale: float) -> None:
        """Set display scale; 1.0 displays one source pixel per screen pixel."""
        self.scale = max(0.05, min(8.0, float(scale)))
        self._draw()

    def _geometry(self):
        w, h = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        iw = max(self.before.width() if self.before else 1,
                 self.after.width() if self.after else 1)
        ih = max(self.before.height() if self.before else 1,
                 self.after.height() if self.after else 1)
        x = (w - iw * self.scale) * 0.5
        y = (h - ih * self.scale) * 0.5
        return w, h, iw, ih, x, y

    def _draw_slice(self, image, x0: int, x1: int, dx: float, dy: float) -> None:
        if x1 <= x0:
            return
        part = tk.PhotoImage(width=x1 - x0, height=image.height())
        part.tk.call(part, "copy", image, "-from", x0, 0, x1, image.height())
        self._slices.append(part)
        self.canvas.create_image(dx, dy, image=part, anchor="nw")

    def _draw(self, _event=None) -> None:
        c = self.canvas
        c.delete("all")
        self._slices = []
        w, h, iw, ih, x, y = self._geometry()
        if not self.before and not self.after:
            c.create_text(w / 2, h / 2, text="Откройте макет вышивки", fill="#d4d8dc")
            return
        cut = x + iw * self.scale * self.curtain
        if self.before:
            self._draw_slice(self.before, 0, int(iw * self.curtain), x, y)
        if self.after:
            self._draw_slice(self.after, int(iw * self.curtain), iw, cut, y)
        c.create_line(cut, y, cut, y + ih * self.scale, fill="#f6c85f", width=2)
        c.create_text(x + 8, y + 8, text="До", anchor="nw", fill="white")
        c.create_text(x + iw * self.scale - 8, y + 8, text="После", anchor="ne", fill="white")
        bx0, by0, bx1, by1 = self.box
        c.create_rectangle(x + bx0 * self.scale, y + by0 * self.scale,
                           x + bx1 * self.scale, y + by1 * self.scale,
                           outline="#61d6ad", dash=(5, 3), width=2)
        self._draw_selected(x, y)
        self._ruler(x, y + ih * self.scale + 28)

    def _draw_selected(self, x: float, y: float) -> None:
        if self.selected is None: return
        factor = self.scale * self.image_factor
        for ring in _trace_rings(self.selected):
            pts = [v for px, py in ring for v in
                   (x + (px*factor+8*self.scale), y + (py*factor+8*self.scale))]
            self.canvas.create_polygon(*pts, fill="", outline="#ffe25b", width=2)
        reg = self.selected
        cx = (reg.bbox[0] + reg.bbox[2]) * 0.5
        cy = (reg.bbox[1] + reg.bbox[3]) * 0.5
        half = max(12.0, min(reg.bw, reg.bh) * 0.35) * factor
        dx, dy = math.cos(reg.stitch_angle) * half, math.sin(reg.stitch_angle) * half
        px, py = x + (cx*factor+8*self.scale), y + (cy*factor+8*self.scale)
        self.canvas.create_line(px-dx, py-dy, px+dx, py+dy, fill="#50e8ff",
                               width=2, arrow="last")

    def _ruler(self, x: float, y: float) -> None:
        c = self.canvas
        pixels = max(1, int(round(10.0 / self.mm_per_px)))
        length = pixels * self.scale
        c.create_line(x, y, x + length, y, fill="#e8edf1", width=2)
        for i in range(11):
            xx = x + length * i / 10
            c.create_line(xx, y - 4, xx, y + 4, fill="#e8edf1")
        c.create_text(x + length + 6, y, text="10 мм", anchor="w", fill="#e8edf1")

    def _press(self, event) -> None:
        _, _, iw, _, x, y = self._geometry()
        frac = (event.x-x) / max(1.0, iw*self.scale)
        if abs(frac-self.curtain) < 0.035:
            self.drag = "curtain"; return
        sx, sy = (event.x-x)/self.scale, (event.y-y)/self.scale
        self.anchor = (sx, sy); self.origin_box = list(self.box)
        inside = self.box[0] <= sx <= self.box[2] and self.box[1] <= sy <= self.box[3]
        self.drag = "move_box" if inside else "pending"
        self.press_xy = (event.x, event.y)

    def _move(self, event) -> None:
        _, _, iw, ih, x, y = self._geometry()
        if self.drag == "curtain":
            self.curtain = max(0.0, min(1.0, (event.x-x)/max(1, iw*self.scale)))
        elif self.drag in ("pending", "new_box"):
            if self.drag == "pending" and math.hypot(event.x-self.press_xy[0],
                                                       event.y-self.press_xy[1]) > 4:
                self.drag = "new_box"
            if self.drag == "new_box":
                ax, ay = self.anchor; bx, by = (event.x-x)/self.scale, (event.y-y)/self.scale
                self.box = [min(ax,bx), min(ay,by), max(ax,bx), max(ay,by)]
        elif self.drag == "move_box":
            dx, dy = (event.x-self.press_xy[0])/self.scale, (event.y-self.press_xy[1])/self.scale
            a,b,c,d = self.origin_box
            self.box = [a+dx,b+dy,c+dx,d+dy]
        self._draw()

    def _release(self, event) -> None:
        if self.drag in ("pending", "move_box"):
            self._select_region(event)
        self.drag = ""

    def _select_region(self, event) -> None:
        _, _, _, _, x, y = self._geometry()
        px = ((event.x-x)/self.scale - 8.0) / self.image_factor
        py = ((event.y-y)/self.scale - 8.0) / self.image_factor
        for reg in reversed(self.regions):
            bx, by = reg.bbox[:2]; ix, iy = int(px-bx), int(py-by)
            if 0 <= ix < reg.bw and 0 <= iy < reg.bh and reg.mask[iy*reg.bw+ix]:
                self.selected = reg
                if self.on_region: self.on_region(reg.rid)
                self._draw(); return

    def _wheel(self, event) -> None:
        self.set_scale(self.scale * (1.1 if event.delta > 0 else 1 / 1.1))

    def crop_box(self) -> tuple[int, int, int, int]:
        """Return active Region/Crop Box in image-pixel coordinates."""
        return tuple(int(round(v)) for v in self.box)
