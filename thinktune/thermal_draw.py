"""Grafik fuer den Temperaturvergleich – nur cairo, ohne GTK (GUI und PNG-Export nutzen dieselben Funktionen)."""
import cairo
from . import thermal
from .i18n import T

BEFORE = (0.55, 0.55, 0.55)
AFTER = (0.29, 0.56, 0.89)


def _text(cr, x, y, s, size=11, fg=(0, 0, 0), alpha=0.9, center=False):
    cr.set_source_rgba(fg[0], fg[1], fg[2], alpha)
    cr.set_font_size(size)
    if center:
        x -= cr.text_extents(s).x_advance / 2
    cr.move_to(x, y)
    cr.show_text(s)


def _legend(cr, w, fg):
    x = w - 190
    for label, col in ((T("Vorher", "Before"), BEFORE), (T("Nachher", "After"), AFTER)):
        cr.set_source_rgb(*col)
        cr.rectangle(x, 6, 12, 10)
        cr.fill()
        _text(cr, x + 16, 15, label, 10, fg)
        x += 90


def draw_bars(cr, w, h, groups, fg=(0, 0, 0), title=None):
    """groups = [(label, before|None, after|None)] – gruppierte Balken, Werte darueber."""
    cr.select_font_face("Sans")
    if title:
        _text(cr, 6, 15, title, 11, fg)
    _legend(cr, w, fg)
    vals = [v for _g, b, a in groups for v in (b, a) if v is not None]
    if not vals:
        _text(cr, w / 2, h / 2, T("keine Daten", "no data"), 11, fg, 0.6, center=True)
        return
    top, bottom = 34, h - 22
    hi = max(vals) * 1.1 or 1
    gw = (w - 20) / len(groups)
    bw = min(46, gw / 3)
    for i, (label, b, a) in enumerate(groups):
        cx = 10 + gw * i + gw / 2
        for j, (v, col) in enumerate(((b, BEFORE), (a, AFTER))):
            x = cx - bw - 2 if j == 0 else cx + 2
            if v is None:
                _text(cr, x + bw / 2, bottom - 4, "–", 10, fg, 0.6, center=True)
                continue
            y = bottom - (bottom - top) * v / hi
            cr.set_source_rgb(*col)
            cr.rectangle(x, y, bw, bottom - y)
            cr.fill()
            _text(cr, x + bw / 2, y - 3, "%.0f" % v, 10, fg, center=True)
        _text(cr, cx, h - 6, label, 10, fg, 0.8, center=True)
    cr.set_source_rgba(fg[0], fg[1], fg[2], 0.3)
    cr.move_to(6, bottom + 0.5)
    cr.line_to(w - 6, bottom + 0.5)
    cr.stroke()


def draw_lines(cr, w, h, series, unit="°C", fg=(0, 0, 0), title=None):
    """series = [(label, color, [(x_sekunden, y|None)])] – Kurven uebereinander, x in Minuten."""
    cr.select_font_face("Sans")
    if title:
        _text(cr, 6, 15, title, 11, fg)
    _legend(cr, w, fg)
    pts = [(x, y) for _l, _c, s in series for x, y in s if y is not None]
    if len(pts) < 2:
        _text(cr, w / 2, h / 2, T("keine Daten", "no data"), 11, fg, 0.6, center=True)
        return
    left, right, top, bottom = 38, w - 10, 30, h - 22
    xmax = max(x for x, _y in pts) or 1
    lo, hi = min(y for _x, y in pts), max(y for _x, y in pts)
    lo, hi = lo - 2, hi + 2
    sx = lambda x: left + (right - left) * x / xmax
    sy = lambda y: bottom - (bottom - top) * (y - lo) / (hi - lo)
    for v in (lo, (lo + hi) / 2, hi):
        _text(cr, 2, sy(v) + 4, "%.0f" % v, 9, fg, 0.6)
    minutes = int(xmax // 60)
    for m in range(0, minutes + 1, 3 if minutes > 12 else 1):
        _text(cr, sx(m * 60), h - 6, "%d" % m, 9, fg, 0.6, center=True)
    _text(cr, right - 30, h - 6, "min", 9, fg, 0.6)
    _text(cr, 2, top - 4, unit, 9, fg, 0.6)
    for _label, col, s in series:
        cr.set_source_rgb(*col)
        cr.set_line_width(1.6)
        started = False
        for x, y in s:
            if y is None:
                started = False
                continue
            if started:
                cr.line_to(sx(x), sy(y))
            else:
                cr.move_to(sx(x), sy(y))
                started = True
        cr.stroke()


def bar_groups(cmp):
    lb, la = cmp["long"].get("before"), cmp["long"].get("after")
    names = {"idle": T("Leerlauf", "Idle"), "mid": T("Mittel", "Medium"), "high": T("Hoch", "High")}
    return [(names[n], lb and lb["buckets"][n]["temp"], la and la["buckets"][n]["temp"])
            for n, _lo, _hi in thermal.BUCKETS]


def test_series(phase):
    rows = thermal.read_rows(phase, "test")
    return [(r["ts"] - rows[0]["ts"], r.get("temp_c")) for r in rows] if rows else []


def line_series():
    return [(T("Vorher", "Before"), BEFORE, test_series("before")),
            (T("Nachher", "After"), AFTER, test_series("after"))]


def save_png(path, cmp, width=900, height=620):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    cr = cairo.Context(surf)
    cr.set_source_rgb(1, 1, 1)
    cr.paint()
    half = height // 2
    draw_bars(cr, width, half - 10, bar_groups(cmp),
              title=T("Alltag: Median °C je Laststufe", "Everyday use: median °C per load level"))
    cr.translate(0, half)
    draw_lines(cr, width, half - 10, line_series(), title=T("Fester Test: Temperaturverlauf",
                                                             "Fixed test: temperature curve"))
    surf.write_to_png(path)
    return path
