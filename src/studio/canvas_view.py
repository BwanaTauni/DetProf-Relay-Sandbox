"""Интерактивный холст: сравнение, рамка области, масштаб 1:1 и миллиметровая линейка."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk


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
        self._ruler(x, y + ih * self.scale + 28)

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
        w, h, iw, ih, x, y = self._geometry()
        px = (event.x - x) / max(0.001, iw * self.scale)
        if abs(px - self.curtain) < 0.035:
            self.drag = "curtain"
        else:
            bx0, by0, bx1, by1 = self.box
            sx, sy = x + bx0 * self.scale, y + by0 * self.scale
            ex, ey = x + bx1 * self.scale, y + by1 * self.scale
            self.drag = "box" if sx <= event.x <= ex and sy <= event.y <= ey else "new_box"
            self.anchor = ((event.x - x) / self.scale, (event.y - y) / self.scale)
            if self.drag == "new_box": self.box = [self.anchor[0], self.anchor[1], *self.anchor]

    def _move(self, event) -> None:
        w, h, iw, ih, x, y = self._geometry()
        if self.drag == "curtain":
            self.curtain = max(0.0, min(1.0, (event.x - x) / max(1, iw * self.scale)))
        elif self.drag == "new_box":
            ax, ay = self.anchor
            bx, by = (event.x - x) / self.scale, (event.y - y) / self.scale
            self.box = [min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)]
        elif self.drag == "box":
            self._draw()
        self._draw()

    def _release(self, _event) -> None:
        self.drag = ""

    def _wheel(self, event) -> None:
        self.set_scale(self.scale * (1.1 if event.delta > 0 else 1 / 1.1))

    def crop_box(self) -> tuple[int, int, int, int]:
        """Return active Region/Crop Box in image-pixel coordinates."""
        return tuple(int(round(v)) for v in self.box)
