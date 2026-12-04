"""Warnungen per Desktop-Benachrichtigung (ohne GTK).
Konfig: ~/.config/thinktune/alerts.json {"temp": {"on": true, "limit": 85}, ...}. Das Panel-Symbol prueft alle 5 s.
Jede Regel meldet einmal, wenn der Wert die Grenze (laenger als HOLD s) ueberschreitet, und erst wieder, nachdem
er deutlich zurueckgegangen ist (Hysterese); Akku-Warnungen wiederholen sich alle COOLDOWN s."""
import json, os, shutil, subprocess
from .i18n import T

CFG = os.path.expanduser("~/.config/thinktune/alerts.json")
HOLD = 20           # s, Wert muss so lange anliegen (keine Fehlalarme durch Spitzen)
COOLDOWN = 600      # s, Akku-Warnungen bei anhaltender Verletzung danach erneut melden
REPEAT = ("time", "percent")

# (Schluessel, Deutsch, Englisch, Einheit, Standard an, Standardgrenze, min, max, Richtung, Hysterese)
# Richtung "above": warnen, wenn Wert >= Grenze; "below": wenn Wert <= Grenze
RULES = [
    ("temp",    "CPU-Temperatur",          "CPU temperature",       "°C",  True,  88, 60, 100, "above", 8),
    ("time",    "Restlaufzeit (Akku)",     "Time left (battery)",   "min", True,  20,  5, 120, "below", 10),
    ("percent", "Akkustand (Akku)",        "Battery level (battery)", "%", False, 15,  5,  50, "below", 10),
    ("ram",     "Arbeitsspeicher belegt",  "Memory used",           "%",   True,  90, 50,  99, "above", 5),
    ("disk",    "Systemlaufwerk belegt",   "System disk used",      "%",   True,  90, 50,  99, "above", 2),
    ("ssd",     "SSD-Temperatur",          "SSD temperature",       "°C",  False, 65, 40,  85, "above", 5),
]
KEYS = [r[0] for r in RULES]


def rule(key):
    return next(r for r in RULES if r[0] == key)


def name(key):
    r = rule(key)
    return T(r[1], r[2])


def defaults():
    d = {r[0]: {"on": r[4], "limit": r[5]} for r in RULES}
    d["privacy"] = {"on": True}     # melden, wenn ein Programm Kamera/Mikrofon zu nutzen beginnt
    return d


def load(path=None):
    cfg = defaults()
    try:
        with open(path or CFG) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return cfg
    if not isinstance(data, dict):
        return cfg
    pv = data.get("privacy")
    if isinstance(pv, dict) and isinstance(pv.get("on"), bool):
        cfg["privacy"]["on"] = pv["on"]
    for k, v in data.items():
        if k in KEYS and isinstance(v, dict):
            r = rule(k)
            if isinstance(v.get("on"), bool):
                cfg[k]["on"] = v["on"]
            if isinstance(v.get("limit"), (int, float)) and not isinstance(v.get("limit"), bool):
                cfg[k]["limit"] = min(r[7], max(r[6], v["limit"]))
    return cfg


def save(cfg, path=None):
    path = path or CFG
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=1)
    os.replace(tmp, path)


def mtime(path=None):
    try:
        return os.path.getmtime(path or CFG)
    except OSError:
        return None


def text(key, value, limit):
    unit = rule(key)[3]
    v = "%.0f %s" % (value, unit) if unit != "°C" else "%.0f°C" % value
    msgs = {
        "temp": T("CPU ist heiß: %s (Grenze %s).", "CPU is hot: %s (limit %s)."),
        "time": T("Akku: nur noch %s Restlaufzeit (Grenze %s).", "Battery: only %s left (limit %s)."),
        "percent": T("Akku fast leer: %s (Grenze %s).", "Battery low: %s (limit %s)."),
        "ram": T("Arbeitsspeicher fast voll: %s belegt (Grenze %s).", "Memory almost full: %s used (limit %s)."),
        "disk": T("Systemlaufwerk fast voll: %s belegt (Grenze %s).", "System disk almost full: %s used (limit %s)."),
        "ssd": T("SSD ist heiß: %s (Grenze %s).", "SSD is hot: %s (limit %s)."),
    }
    lim = "%.0f %s" % (limit, unit) if unit != "°C" else "%.0f°C" % limit
    return msgs[key] % (v, lim)


class Watcher:
    def __init__(self):
        self.since = {}     # Schluessel -> Zeitpunkt, seit dem die Grenze verletzt ist
        self.fired = {}     # Schluessel -> Zeitpunkt der letzten Meldung (solange nicht zurueckgesetzt)

    def check(self, values, cfg, now):
        """values: {Schluessel: Zahl oder None} (time in Minuten). -> [(Schluessel, Text)] neu zu melden."""
        out = []
        for key in KEYS:
            r, c, v = rule(key), cfg.get(key, {}), values.get(key)
            if not c.get("on") or v is None:
                self.since.pop(key, None)
                if v is None:
                    self.fired.pop(key, None)
                continue
            lim, hyst = c["limit"], r[9]
            bad = v >= lim if r[8] == "above" else v <= lim
            clear = v < lim - hyst if r[8] == "above" else v > lim + hyst
            if clear:
                self.fired.pop(key, None)
            if not bad:
                self.since.pop(key, None)
                continue
            self.since.setdefault(key, now)
            if now - self.since[key] < HOLD or key in self.fired:
                continue
            self.fired[key] = now
            out.append((key, text(key, v, lim)))
        # Akku-Warnungen erneut melden, wenn lange danach immer noch verletzt
        for key, t in list(self.fired.items()):
            if key in REPEAT and now - t >= COOLDOWN and key in self.since:
                self.fired.pop(key)
        return out


def notify(summary, body, icon="dialog-warning", urgency="normal"):
    """Desktop-Benachrichtigung ueber notify-send (libnotify). -> True, wenn abgeschickt."""
    exe = shutil.which("notify-send")
    if not exe:
        return False
    try:
        subprocess.Popen([exe, "-a", "ThinkTune", "-i", icon, "-u", urgency, summary, body],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False
