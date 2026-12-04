"""Welche Werte das Panel-Symbol neben dem Symbol anzeigt (ohne GTK).
Konfig: ~/.config/thinktune/tray.json {"items": [...]}; das Panel-Symbol liest sie bei Aenderung neu ein."""
import json, os
from .i18n import T

CFG = os.path.expanduser("~/.config/thinktune/tray.json")

# (Schluessel, Deutsch, Englisch, Beispiel fuer die Breite)
ITEMS = [
    ("temp",    "CPU-Temperatur",              "CPU temperature",        "00°C"),
    ("power",   "Leistung (im Akkubetrieb)",   "Power (on battery)",     "00.0 W"),
    ("time",    "Restlaufzeit (Akku)",         "Time left (battery)",    "0:00 h"),
    ("charge",  "Ladezeit bis Ladegrenze",     "Time to charge limit",   "↑0:00 h"),
    ("percent", "Akkustand",                   "Battery level",          "100 %"),
    ("fan",     "Lüfterdrehzahl",              "Fan speed",              "0000 rpm"),
    ("load",    "CPU-Last",                    "CPU load",               "100 %"),
    ("mhz",     "CPU-Takt",                    "CPU clock",              "0.0 GHz"),
]
KEYS = [k for k, *_r in ITEMS]
DEFAULT = ["temp", "power", "time"]


def name(key):
    for k, de, en, _ex in ITEMS:
        if k == key:
            return T(de, en)
    return key


def load(path=None):
    """-> gewaehlte Schluessel in fester Reihenfolge; Standard, wenn nichts gespeichert."""
    try:
        with open(path or CFG) as f:
            items = json.load(f).get("items")
        if not isinstance(items, list):
            return list(DEFAULT)
    except (OSError, ValueError, AttributeError):
        return list(DEFAULT)
    return [k for k in KEYS if k in items]


def save(items, path=None):
    path = path or CFG
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"items": [k for k in KEYS if k in items]}, f)
    os.replace(tmp, path)


def mtime(path=None):
    try:
        return os.path.getmtime(path or CFG)
    except OSError:
        return None


def fmt(key, v):
    """Ein Wert als Panel-Text; None = nicht anzeigen."""
    if v is None:
        return None
    if key == "temp":
        return "%.0f°C" % v
    if key == "power":
        return "%.1f W" % v
    if key in ("time", "charge"):
        m = int(round(v / 60))
        return ("↑" if key == "charge" else "") + "%d:%02d h" % (m // 60, m % 60)
    if key in ("percent", "load"):
        return "%.0f %%" % v
    if key == "fan":
        return "%.0f rpm" % v
    if key == "mhz":
        return "%.1f GHz" % (v / 1000)
    return str(v)


def label(values, items):
    """values: {Schluessel: Zahl oder None}. Nur gewaehlte und vorhandene Werte, in fester Reihenfolge."""
    return "  ".join(t for t in (fmt(k, values.get(k)) for k in KEYS if k in items) if t)


def guide(items):
    """Breitester erwarteter Text (AppIndicator reserviert damit Platz)."""
    return "  ".join(ex for k, _d, _e, ex in ITEMS if k in items)
