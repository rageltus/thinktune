"""Kleines Liniendiagramm mit Cairo (kein Zusatzpaket noetig)."""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk


class Chart(Gtk.DrawingArea):
    def __init__(self, title, unit, lo=None, hi=None, height=110, color=(0.29, 0.56, 0.89)):
        super().__init__()
        self.title, self.unit, self.lo, self.hi, self.color = title, unit, lo, hi, color
        self.values = []
        self.labels = None
        self.set_size_request(-1, height)
        self.connect("draw", self.on_draw)

    def set_values(self, values, labels=None):
        self.values = [v for v in values]
        self.labels = labels
        self.queue_draw()

    def on_draw(self, w, cr):
        a = w.get_allocation()
        W, H = a.width, a.height
        fg = w.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.08)
        cr.rectangle(0, 0, W, H)
        cr.fill()
        vals = [v for v in self.values if v is not None]
        cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.9)
        cr.select_font_face("Sans")
        cr.set_font_size(11)
        last = ("%.1f %s" % (vals[-1], self.unit)) if vals else "–"
        cr.move_to(6, 14)
        cr.show_text("%s: %s" % (self.title, last))
        if len(vals) < 2:
            return
        lo = self.lo if self.lo is not None else min(vals)
        hi = self.hi if self.hi is not None else max(vals)
        if hi - lo < 1e-6:
            hi = lo + 1
        top, bottom, left = 20, H - 4, 4
        cr.set_font_size(9)
        cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.5)
        cr.move_to(W - 46, top + 8)
        cr.show_text("%.0f" % hi)
        cr.move_to(W - 46, bottom - 2)
        cr.show_text("%.0f" % lo)
        n = len(self.values)
        step = (W - left - 50) / max(n - 1, 1)
        cr.set_source_rgb(*self.color)
        cr.set_line_width(1.6)
        started = False
        for i, v in enumerate(self.values):
            if v is None:
                started = False
                continue
            x = left + i * step
            y = bottom - (min(max(v, lo), hi) - lo) / (hi - lo) * (bottom - top)
            if started:
                cr.line_to(x, y)
            else:
                cr.move_to(x, y)
                started = True
        cr.stroke()
