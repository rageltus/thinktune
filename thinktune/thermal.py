"""Temperaturvergleich vorher/nachher (ohne GTK, testbar).
Langzeitaufzeichnung je Phase (Panel-Symbol, alle 15 s), fester Lasttest, Auswertung, Berichtstext.
Daten: ~/.local/share/thinktune/thermal/ – Pfade als Modulvariablen, damit Tests sie umbiegen."""
import csv, glob, json, os, shutil, time
from . import sysinfo

DIR = os.path.expanduser("~/.local/share/thinktune/thermal")
CPU = "/sys/devices/system/cpu"
LONG_INTERVAL = 15          # Sekunden zwischen Langzeit-Messpunkten
GAP = 60                    # groessere Luecke (Standby, Abmeldung) -> Punkt verwerfen
PHASES = ("before", "after")
FIELDS = ["ts", "temp_c", "fan_rpm", "load_pct", "mhz", "throttle_ms", "ac"]
TEXT_FIELDS = ("stage",)    # Spalten, die Text bleiben


# ---------- Sensoren ----------
def mhz():
    vals = [sysinfo.num(sysinfo.read(p)) for p in glob.glob(os.path.join(CPU, "cpu[0-9]*", "cpufreq",
                                                                          "scaling_cur_freq"))]
    vals = [v for v in vals if v]
    return round(sum(vals) / len(vals) / 1000, 1) if vals else None


def throttle_ms():
    """Kumulierte Drosselzeit in ms (alle Kerne + Package); faellt nach Neustart auf 0 zurueck."""
    total = 0
    for p in glob.glob(os.path.join(CPU, "cpu[0-9]*", "thermal_throttle", "core_throttle_total_time_ms")):
        total += int(sysinfo.num(sysinfo.read(p)) or 0)
    total += int(sysinfo.num(sysinfo.read(os.path.join(
        CPU, "cpu0", "thermal_throttle", "package_throttle_total_time_ms"))) or 0)
    return total


def snapshot(prev_times, now):
    """-> (row, times): ein Messpunkt; Last aus der CPU-Zeit seit prev_times."""
    times = sysinfo.cpu_times()
    ac = sysinfo.on_ac()
    t = sysinfo.cpu_temp()
    row = {"ts": int(now), "temp_c": round(t, 1) if t is not None else None, "fan_rpm": sysinfo.fan_rpm(),
           "load_pct": round(sysinfo.cpu_percent(prev_times, times), 1) if prev_times else None,
           "mhz": mhz(), "throttle_ms": throttle_ms(), "ac": "" if ac is None else int(ac)}
    return row, times


# ---------- Zustand ----------
def _state_file():
    return os.path.join(DIR, "state.json")


def load_state():
    st = {"phase": None, "started": None, "until": None, "note": ""}
    try:
        with open(_state_file()) as f:
            st.update(json.load(f))
    except (OSError, ValueError):
        pass
    return st


def save_state(d):
    os.makedirs(DIR, exist_ok=True)
    tmp = _state_file() + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, _state_file())


def start_phase(phase, days=3, note=None, now=None):
    if phase not in PHASES:
        raise ValueError("phase must be one of %s" % (PHASES,))
    now = int(now if now is not None else time.time())
    st = load_state()
    st.update(phase=phase, started=now, until=now + int(days * 86400))
    if note is not None:
        st["note"] = note
    save_state(st)
    return st


def stop_phase():
    st = load_state()
    st["phase"] = None
    save_state(st)
    return st


def set_note(note):
    st = load_state()
    st["note"] = note
    save_state(st)
    return st


# ---------- CSV ----------
def path(phase, kind):
    return os.path.join(DIR, "%s-%s.csv" % (phase, kind))


def append(phase, kind, row, fields=None):
    fields = fields or (FIELDS + list(TEXT_FIELDS) if kind == "test" else FIELDS)
    p = path(phase, kind)
    os.makedirs(DIR, exist_ok=True)
    new = not os.path.exists(p) or os.path.getsize(p) == 0
    with open(p, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow({k: ("" if row.get(k) is None else row.get(k)) for k in fields})


_MISSING = object()


def read_rows(phase, kind):
    """Zeilen als dicts; Zahlen float/None (ts, throttle_ms, ac als int). Kaputte Zeilen werden uebersprungen."""
    rows = []
    try:
        f = open(path(phase, kind), newline="")
    except OSError:
        return rows
    with f:
        for raw in csv.DictReader(f, restval=_MISSING):
            if _MISSING in raw.values() or None in raw:     # zu wenige / zu viele Felder
                continue
            row = {}
            for k, v in raw.items():
                if k in TEXT_FIELDS:
                    row[k] = v
                    continue
                n = sysinfo.num(v) if v != "" else None
                row[k] = int(n) if n is not None and k in ("ts", "throttle_ms", "ac") else n
            if row.get("ts") is None:
                continue
            rows.append(row)
    return rows


def new_comparison(now=None):
    """Altes Paar ins Archiv verschieben. -> Archivpfad oder None, wenn nichts da war."""
    names = [f for f in (os.listdir(DIR) if os.path.isdir(DIR) else [])
             if f.endswith(".csv") or f == "state.json" or f.startswith("report-")]
    if not names:
        return None
    day = time.strftime("%Y-%m-%d", time.localtime(now if now is not None else time.time()))
    dest, n = os.path.join(DIR, "archive", day), 1
    while os.path.exists(dest):
        n += 1
        dest = os.path.join(DIR, "archive", "%s-%d" % (day, n))
    os.makedirs(dest)
    for name in names:
        shutil.move(os.path.join(DIR, name), os.path.join(dest, name))
    return dest


# ---------- Langzeitaufzeichnung ----------
class Recorder:
    """Ein Takt pro Aufruf. Erster Takt und Takt nach einer Luecke > GAP setzen nur die Basis."""

    def __init__(self):
        self.prev_times = None
        self.prev_ts = None

    def tick(self, now=None):
        now = now if now is not None else time.time()
        st = load_state()
        phase = st.get("phase")
        if phase not in PHASES:
            self.prev_times = self.prev_ts = None
            return False
        if st.get("until") and now > st["until"]:
            stop_phase()
            self.prev_times = self.prev_ts = None
            return False
        if self.prev_ts is None or now - self.prev_ts > GAP:
            self.prev_times, self.prev_ts = sysinfo.cpu_times(), now
            return False
        row, self.prev_times = snapshot(self.prev_times, now)
        self.prev_ts = now
        append(phase, "long", row)
        return True


_recorder = Recorder()


def tick():
    return _recorder.tick()
