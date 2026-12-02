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
