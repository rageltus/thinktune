"""Akku-Verlauf: einmal pro Tag Vollkapazitaet und Zyklen lokal speichern (ohne GTK)."""
import csv, datetime, os
from . import sysinfo

FILE = os.path.expanduser("~/.local/share/thinktune/battery-history.csv")
FIELDS = ["date", "full_wh", "design_wh", "cycles"]


def load(path=None):
    path = path or FILE
    rows = []
    try:
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                try:
                    rows.append({"date": r["date"], "full_wh": float(r["full_wh"]),
                                 "design_wh": float(r["design_wh"]),
                                 "cycles": int(r["cycles"]) if r.get("cycles") not in (None, "") else None})
                except (KeyError, ValueError):
                    continue
    except OSError:
        pass
    return rows


def record(path=None, today=None, bat=None):
    """Heutigen Wert anhaengen, falls fuer heute noch keiner existiert. -> True wenn geschrieben."""
    path = path or FILE
    today = today or datetime.date.today().isoformat()
    bat = bat or sysinfo.battery_name()
    if not bat:
        return False
    full, design = sysinfo.wh(bat, "full"), sysinfo.wh(bat, "design")
    if not full or not design:
        return False
    rows = load(path)
    if rows and rows[-1]["date"] == today:
        return False
    cyc = sysinfo.bat(bat, "cycle_count")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(FIELDS)
        w.writerow([today, "%.2f" % full, "%.2f" % design, cyc if cyc.isdigit() else ""])
    return True


def health_series(rows):
    return [(r["date"], 100.0 * r["full_wh"] / r["design_wh"]) for r in rows if r["design_wh"]]


def loss_per_month(rows):
    """Durchschnittlicher Gesundheitsverlust in Prozentpunkten pro 30 Tage, oder None."""
    s = health_series(rows)
    if len(s) < 2:
        return None
    d0 = datetime.date.fromisoformat(s[0][0])
    d1 = datetime.date.fromisoformat(s[-1][0])
    days = (d1 - d0).days
    if days < 7:
        return None
    return (s[0][1] - s[-1][1]) * 30.0 / days


def forecast(rows, limit=50.0, min_days=14, today=None):
    """Prognose aus dem Gesundheitsverlauf (lineare Regression ueber alle Tage).
    -> {"status": "short"|"stable"|"ok"|"below", "per_month": Prozentpunkte, "date": ISO, "days": n, "health": %}"""
    s = health_series(rows)
    if not s:
        return {"status": "short", "days": 0}
    d0 = datetime.date.fromisoformat(s[0][0])
    xs = [(datetime.date.fromisoformat(d) - d0).days for d, _v in s]
    ys = [v for _d, v in s]
    span = xs[-1] - xs[0]
    health = ys[-1]
    if health <= limit:
        return {"status": "below", "health": health, "days": span}
    if span < min_days:
        return {"status": "short", "days": span, "health": health}
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0   # Punkte pro Tag
    if slope >= -0.0005:
        return {"status": "stable", "per_month": -slope * 30, "health": health, "days": span}
    now_fit = my + slope * (xs[-1] - mx)
    left = (now_fit - limit) / -slope
    last = datetime.date.fromisoformat(s[-1][0])
    when = last + datetime.timedelta(days=int(round(left)))
    return {"status": "ok", "per_month": -slope * 30, "date": when.isoformat(), "days": span, "health": health,
            "days_left": int(round(left))}
