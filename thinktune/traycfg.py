"""Welche Werte das Panel-Symbol neben dem Symbol anzeigt (ohne GTK).
Konfig: ~/.config/thinktune/tray.json {"items": [...], "sep": "  "}; das Panel-Symbol liest sie bei Aenderung neu."""
import json, os
from .i18n import T

CFG = os.path.expanduser("~/.config/thinktune/tray.json")

GROUPS = [
    ("temp", "Temperatur", "Temperature"),
    ("battery", "Akku", "Battery"),
    ("fan", "Lüfter", "Fan"),
    ("cpu", "Prozessor", "Processor"),
    ("memory", "Speicher", "Memory"),
    ("net", "Netzwerk", "Network"),
    ("other", "Sonstiges", "Other"),
]

# (Schluessel, Gruppe, Deutsch, Englisch, Beispiel fuer die Breite)
ITEMS = [
    ("temp",    "temp",    "CPU-Temperatur",            "CPU temperature",       "00°C"),
    ("ssd",     "temp",    "SSD-Temperatur",            "SSD temperature",       "SSD 00°C"),
    ("power",   "battery", "Leistung (im Akkubetrieb)", "Power (on battery)",    "00.0 W"),
    ("time",    "battery", "Restlaufzeit",              "Time left",             "0:00 h"),
    ("charge",  "battery", "Ladezeit bis Ladegrenze",   "Time to charge limit",  "↑0:00 h"),
    ("percent", "battery", "Akkustand",                 "Battery level",         "Akku 100 %"),
    ("fan",     "fan",     "Drehzahl",                  "Speed",                 "0000 rpm"),
    ("boost",   "fan",     "Boost-Restzeit",            "Boost time left",       "Boost 0:00"),
    ("load",    "cpu",     "CPU-Last",                  "CPU load",              "CPU 100 %"),
    ("loadavg", "cpu",     "Systemlast (1 min)",        "Load average (1 min)",  "Last 0.00"),
    ("mhz",     "cpu",     "CPU-Takt",                  "CPU clock",             "0.0 GHz"),
    ("ram",     "memory",  "Arbeitsspeicher in %",      "Memory in %",           "RAM 100 %"),
    ("ramgb",   "memory",  "Arbeitsspeicher in GB",     "Memory in GB",          "RAM 00.0 GB"),
    ("swap",    "memory",  "Auslagerung (Swap)",        "Swap",                  "Swap 100 %"),
    ("disk",    "memory",  "Systemlaufwerk belegt",     "System disk used",      "/ 100 %"),
    ("net",     "net",     "Datenrate ↓↑",              "Data rate ↓↑",          "↓000 K ↑000 K"),
    ("wifi",    "net",     "WLAN-Signal",               "Wi-Fi signal",          "WLAN 100 %"),
    ("privacy", "other",   "Kamera/Mikrofon aktiv",     "Camera/mic in use",     "● Kamera Mikro"),
    ("bright",  "other",   "Bildschirmhelligkeit",      "Screen brightness",     "☀100 %"),
    ("profile", "other",   "Aktives Profil",            "Active profile",        "Ausgewogen"),
]
KEYS = [i[0] for i in ITEMS]
DEFAULT = ["temp", "power", "time"]
SEPS = ["  ", " · ", " | "]


def name(key):
    for k, _g, de, en, _ex in ITEMS:
        if k == key:
            return T(de, en)
    return key


def group_items():
    """-> [(Gruppenname, [Schluessel …])] fuer die Auswahl in der Anwendung."""
    return [(T(de, en), [i[0] for i in ITEMS if i[1] == g]) for g, de, en in GROUPS]


def _read(path):
    try:
        with open(path or CFG) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def load(path=None):
    """-> gewaehlte Schluessel in fester Reihenfolge; Standard, wenn nichts gespeichert."""
    items = _read(path).get("items")
    if not isinstance(items, list):
        return list(DEFAULT)
    return [k for k in KEYS if k in items]


def load_sep(path=None):
    s = _read(path).get("sep")
    return s if s in SEPS else SEPS[0]


def save(items, path=None, sep=None):
    path = path or CFG
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = {"items": [k for k in KEYS if k in items], "sep": sep if sep in SEPS else load_sep(path)}
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def mtime(path=None):
    try:
        return os.path.getmtime(path or CFG)
    except OSError:
        return None


def rate(bps):
    """Bytes/s kurz: 850 B, 12 K, 1.4 M."""
    if bps < 1000:
        return "%.0f B" % bps
    if bps < 1000 ** 2:
        return "%.0f K" % (bps / 1000)
    return "%.1f M" % (bps / 1000 ** 2)


def fmt(key, v):
    """Ein Wert als Panel-Text; None = nicht anzeigen."""
    if v is None:
        return None
    if key == "temp":
        return "%.0f°C" % v
    if key == "ssd":
        return "SSD %.0f°C" % v
    if key == "power":
        return "%.1f W" % v
    if key in ("time", "charge"):
        m = int(round(v / 60))
        return ("↑" if key == "charge" else "") + "%d:%02d h" % (m // 60, m % 60)
    if key == "boost":
        return "Boost %d:%02d" % (v // 60, v % 60)
    if key == "percent":
        return T("Akku %.0f %%", "Bat %.0f %%") % v
    if key == "load":
        return "CPU %.0f %%" % v
    if key == "loadavg":
        return T("Last %.2f", "Load %.2f") % v
    if key == "ram":
        return "RAM %.0f %%" % v
    if key == "ramgb":
        return "RAM %.1f GB" % v
    if key == "swap":
        return "Swap %.0f %%" % v
    if key == "disk":
        return "/ %.0f %%" % v
    if key == "net":
        return "↓%s ↑%s" % (rate(v[0]), rate(v[1]))
    if key == "wifi":
        return T("WLAN %.0f %%", "Wi-Fi %.0f %%") % v
    if key == "privacy":       # (Kamera an?, Mikrofon an?) – nur anzeigen, wenn etwas aktiv ist
        on = [n for n, a in ((T("Kamera", "Cam"), v[0]), (T("Mikro", "Mic"), v[1])) if a]
        return "● " + " ".join(on) if on else None
    if key == "bright":
        return "☀%.0f %%" % v
    if key == "fan":
        return "%.0f rpm" % v
    if key == "mhz":
        return "%.1f GHz" % (v / 1000)
    return str(v)


def label(values, items, sep="  "):
    """values: {Schluessel: Wert oder None}. Nur gewaehlte und vorhandene Werte, in fester Reihenfolge."""
    return sep.join(t for t in (fmt(k, values.get(k)) for k in KEYS if k in items) if t)


def guide(items, sep="  "):
    """Breitester erwarteter Text (AppIndicator reserviert damit Platz)."""
    return sep.join(i[4] for i in ITEMS if i[0] in items)
