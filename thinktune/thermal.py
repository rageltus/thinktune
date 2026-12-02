"""Temperaturvergleich vorher/nachher (ohne GTK, testbar).
Langzeitaufzeichnung je Phase (Panel-Symbol, alle 15 s), fester Lasttest, Auswertung, Berichtstext.
Daten: ~/.local/share/thinktune/thermal/ – Pfade als Modulvariablen, damit Tests sie umbiegen."""
import csv, glob, json, multiprocessing, os, shutil, signal, time
from . import sysinfo

DIR = os.path.expanduser("~/.local/share/thinktune/thermal")
CPU = "/sys/devices/system/cpu"
LONG_INTERVAL = 15          # Sekunden zwischen Langzeit-Messpunkten
GAP = 60                    # groessere Luecke (Standby, Abmeldung) -> Punkt verwerfen
PHASES = ("before", "after")
FIELDS = ["ts", "temp_c", "fan_rpm", "load_pct", "mhz", "throttle_ms", "ac"]
TEXT_FIELDS = ("stage",)    # Spalten, die Text bleiben
# letzter Schreibfehler der Aufzeichnung (tmpfs, damit er auch bei vollem Datentraeger gemeldet werden kann)
ERROR_FILE = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "thinktune-thermal-error")


# ---------- Sensoren ----------
def mhz():
    vals = [sysinfo.num(sysinfo.read(p)) for p in glob.glob(os.path.join(CPU, "cpu[0-9]*", "cpufreq",
                                                                          "scaling_cur_freq"))]
    vals = [v for v in vals if v]
    return round(sum(vals) / len(vals) / 1000, 1) if vals else None


def throttle_ms():
    """Kumulierte Drosselzeit in ms: je physischem Kern einmal (Hyperthreading-Geschwister teilen den Zaehler)
    plus je Package einmal. None, wenn das System keine Zaehler hat. Faellt nach Neustart auf 0 zurueck."""
    cores, packages = {}, {}
    for d in sorted(glob.glob(os.path.join(CPU, "cpu[0-9]*"))):
        tt = os.path.join(d, "thermal_throttle")
        if not os.path.isdir(tt):
            continue
        pkg = sysinfo.read(os.path.join(d, "topology", "physical_package_id")) or "0"
        core = sysinfo.read(os.path.join(d, "topology", "core_id"))
        key = (pkg, core) if core != "" else os.path.basename(d)
        cores.setdefault(key, sysinfo.num(sysinfo.read(os.path.join(tt, "core_throttle_total_time_ms"))))
        packages.setdefault(pkg, sysinfo.num(sysinfo.read(os.path.join(tt, "package_throttle_total_time_ms"))))
    vals = [v for v in list(cores.values()) + list(packages.values()) if v is not None]
    return int(sum(vals)) if vals else None


def snapshot(prev_times, now):
    """-> (row, times): ein Messpunkt; Last aus der CPU-Zeit seit prev_times."""
    times = sysinfo.cpu_times()
    ac = sysinfo.on_ac()
    t = sysinfo.cpu_temp()
    row = {"ts": int(now), "temp_c": round(t, 1) if t is not None else None, "fan_rpm": sysinfo.fan_rpm(),
           "load_pct": round(sysinfo.cpu_percent(prev_times, times), 1) if prev_times else None,
           "mhz": mhz(), "throttle_ms": throttle_ms(), "ac": "" if ac is None else int(ac)}
    return row, times


def set_record_error(text):
    try:
        if text:
            os.makedirs(os.path.dirname(ERROR_FILE), exist_ok=True)
            with open(ERROR_FILE, "w") as f:
                f.write(str(text))
        elif os.path.exists(ERROR_FILE):
            os.remove(ERROR_FILE)
    except OSError:
        pass


def record_error():
    try:
        with open(ERROR_FILE) as f:
            return f.read().strip() or None
    except OSError:
        return None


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
    fields = fields or (FIELDS + list(TEXT_FIELDS) if kind.startswith("test") else FIELDS)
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


def report_base(now=None):
    """Freier Dateiname fuer ein Protokoll: DIR/report-YYYY-MM-DD, bei Bedarf -2, -3 …"""
    day = time.strftime("%Y-%m-%d", time.localtime(now if now is not None else time.time()))
    base, n = os.path.join(DIR, "report-" + day), 1
    while os.path.exists(base + ".txt") or os.path.exists(base + ".png"):
        n += 1
        base = os.path.join(DIR, "report-%s-%d" % (day, n))
    return base


def last_row(phase, kind):
    """Letzte vollstaendige Zeile, ohne die ganze Datei zu lesen (fuer Live-Anzeigen)."""
    try:
        with open(path(phase, kind), "rb") as f:
            header = f.readline().decode().strip()
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 4096))
            lines = f.read().decode(errors="ignore").splitlines()
    except OSError:
        return None
    keys = header.split(",")
    for line in reversed(lines):
        vals = line.split(",")
        if len(vals) == len(keys) and line != header:
            row = {}
            for k, v in zip(keys, vals):
                if k in TEXT_FIELDS:
                    row[k] = v
                else:
                    n = sysinfo.num(v) if v != "" else None
                    row[k] = int(n) if n is not None and k in ("ts", "throttle_ms", "ac") else n
            return row
    return None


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
_lock_held = False
RECORD_LOCK = "thermal-record"


def tick():
    """Ein Langzeit-Takt – schreibt nur, wenn dieser Prozess der einzige Aufzeichner ist."""
    global _lock_held
    if not _lock_held:
        from . import autostart
        _lock_held = autostart.acquire(RECORD_LOCK)
        if not _lock_held:
            return False
    return _recorder.tick()



# ---------- Fester Test ----------
STAGES = [("idle", 180), ("load", 600), ("cool", 300)]


def _burn(parent):
    """Rechenschleife fuer einen Kern; endet, sobald der Elternprozess weg ist.
    Strg+C ignorieren: der Testprozess beendet die Kinder selbst (sonst Tracebacks je Kern)."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    x, check = 1, time.monotonic()
    while True:
        x = (x * 1103515245 + 12345) & 0x7FFFFFFF
        now = time.monotonic()
        if now - check > 0.5:
            check = now
            if os.getppid() != parent:
                os._exit(0)


def start_load(n=None):
    # immer fork: unter forkserver/spawn (Standard ab Python 3.14) waere getppid() nicht der Testprozess
    ctx = multiprocessing.get_context("fork")
    procs = []
    for _i in range(n or os.cpu_count() or 1):
        p = ctx.Process(target=_burn, args=(os.getpid(),), daemon=True)
        p.start()
        procs.append(p)
    return procs


def stop_load(procs):
    for p in procs:
        if p.is_alive():
            p.terminate()
    for p in procs:
        p.join(2)
        if p.is_alive():
            p.kill()
            p.join(1)


def run_test(phase, stages=STAGES, interval=1.0, on_row=None, allow_battery=False, stop=None):
    """Fester Test: schreibt nach <phase>-test-running.csv und ersetzt <phase>-test.csv erst bei Erfolg.
    -> True wenn vollstaendig, False bei Abbruch/ohne Netzteil (alter Test bleibt dann erhalten)."""
    if phase not in PHASES:
        raise ValueError("phase must be one of %s" % (PHASES,))
    if not allow_battery and sysinfo.on_ac() is False:
        return False
    running = path(phase, "test-running")
    try:
        os.remove(running)
    except FileNotFoundError:
        pass
    procs, times, ok = [], sysinfo.cpu_times(), False
    try:
        for stage, secs in stages:
            if stage == "load":
                procs = start_load()
            end, nxt = time.monotonic() + secs, time.monotonic()
            while time.monotonic() < end:
                nxt += interval
                time.sleep(max(0.0, nxt - time.monotonic()))
                row, times = snapshot(times, time.time())
                row["stage"] = stage
                append(phase, "test-running", row)
                if on_row:
                    on_row(row)
                if stop and stop():         # z. B. aufrufende Oberflaeche ist weg
                    return False
            if stage == "load":
                stop_load(procs)
                procs = []
        ok = True
        return True
    except KeyboardInterrupt:
        return False
    finally:
        stop_load(procs)
        if ok and os.path.exists(running):
            os.replace(running, path(phase, "test"))
        elif os.path.exists(running):
            os.remove(running)

# ---------- Auswertung ----------
BUCKETS = [("idle", 0, 10), ("mid", 10, 50), ("high", 50, 101)]
MIN_POINTS = 20


def _median(vals):
    vals = sorted(v for v in vals if v is not None)
    if not vals:
        return None
    m = len(vals) // 2
    return vals[m] if len(vals) % 2 else (vals[m - 1] + vals[m]) / 2


def test_ranges(phase):
    rows = read_rows(phase, "test")
    return [(rows[0]["ts"], rows[-1]["ts"])] if rows else []


def summarize_long(rows, exclude=()):
    rows = sorted((r for r in rows if not any(a <= r["ts"] <= b for a, b in exclude)), key=lambda r: r["ts"])
    buckets = {}
    for name, lo, hi in BUCKETS:
        sel = [r for r in rows if r.get("load_pct") is not None and lo <= r["load_pct"] < hi
               and r.get("ac") != 0]       # Akkubetrieb = andere Energieeinstellungen -> nicht mischen
        buckets[name] = {"temp": _median(r.get("temp_c") for r in sel),
                         "fan": _median(r.get("fan_rpm") for r in sel), "n": len(sel)}
    secs = throttle = 0
    has_thr = any(r.get("throttle_ms") is not None for r in rows)
    for a, b in zip(rows, rows[1:]):
        if b["ts"] - a["ts"] <= GAP:
            secs += b["ts"] - a["ts"]
        if a.get("throttle_ms") is not None and b.get("throttle_ms") is not None:
            d = b["throttle_ms"] - a["throttle_ms"]
            throttle += d if d >= 0 else b["throttle_ms"]       # Ruecksprung = Neustart: neuer Stand zaehlt
    hours = secs / 3600
    with_ac = [r["ac"] for r in rows if r.get("ac") is not None]
    return {"buckets": buckets, "hours": hours, "n": len(rows),
            "throttle_s_per_h": ((throttle / 1000 / hours) if hours else 0.0) if has_thr else None,
            "battery_share": (with_ac.count(0) / len(with_ac)) if with_ac else 0.0,
            "first": rows[0]["ts"] if rows else None, "last": rows[-1]["ts"] if rows else None}


def summarize_test(rows):
    st = {s: [r for r in rows if r.get("stage") == s] for s in ("idle", "load", "cool")}
    load, cool = st["load"], st["cool"]
    out = {"idle_temp": _median(r.get("temp_c") for r in st["idle"]), "load_temp": None,
           "max_temp": max((r["temp_c"] for r in rows if r.get("temp_c") is not None), default=None),
           "load_mhz": _median(r.get("mhz") for r in load), "throttle_s": None, "cooldown_s": None,
           "when": rows[0]["ts"] if rows else None}
    acs = [r["ac"] for r in rows if r.get("ac") is not None]
    out["battery_share"] = acs.count(0) / len(acs) if acs else 0.0
    if load:
        end = load[-1]["ts"]
        out["load_temp"] = _median(r.get("temp_c") for r in load if r["ts"] >= end - 300)
        thr = [r["throttle_ms"] for r in load if r.get("throttle_ms") is not None]
        if thr:
            out["throttle_s"] = max(0, thr[-1] - thr[0]) / 1000
    if cool:
        limit = max(50.0, (out["idle_temp"] or 0) + 5)
        start = cool[0]["ts"]
        hit = next((r for r in cool if r.get("temp_c") is not None and r["temp_c"] <= limit), None)
        out["cooldown_s"] = hit["ts"] - start if hit else None
    return out


def compare():
    st = load_state()
    out = {"note": st.get("note") or "", "long": {}, "test": {}}
    for ph in PHASES:
        rows = read_rows(ph, "long")
        out["long"][ph] = summarize_long(rows, test_ranges(ph)) if rows else None
        trows = read_rows(ph, "test")
        out["test"][ph] = summarize_test(trows) if trows else None
    return out


# ---------- Bericht ----------
def _f(v, fmt="%.1f"):
    return fmt % v if v is not None else "–"


def _d(a, b):
    return "%+.1f" % (b - a) if a is not None and b is not None else "–"


def _day(ts):
    return time.strftime("%d.%m.%Y %H:%M", time.localtime(ts)) if ts else "–"


def report_text(cmp):
    from .i18n import T
    L = []
    L.append(T("Temperaturvergleich vorher/nachher", "Thermal comparison before/after"))
    L.append("=" * 44)
    if cmp.get("note"):
        L.append(T("Was wurde geändert: ", "What was changed: ") + cmp["note"])
    names = {"before": T("Vorher", "Before"), "after": T("Nachher", "After")}
    lb, la = cmp["long"].get("before"), cmp["long"].get("after")
    for ph, s in (("before", lb), ("after", la)):
        if s:
            L.append("%s: %s – %s, %.1f h, %d %s" % (names[ph], _day(s["first"]), _day(s["last"]), s["hours"],
                                                      s["n"], T("Messpunkte", "points")))
        else:
            L.append(names[ph] + T(": noch keine Daten", ": no data yet"))
    L.append("")
    L.append(T("Alltag (Median je Laststufe)", "Everyday use (median per load level)"))
    labels = {"idle": T("Leerlauf (<10 %)", "Idle (<10 %)"), "mid": T("Mittel (10–50 %)", "Medium (10–50 %)"),
              "high": T("Hoch (>50 %)", "High (>50 %)")}
    L.append("%-18s %15s %15s %8s" % ("", T("Vorher °C/U/min", "Before °C/rpm"),
                                       T("Nachher °C/U/min", "After °C/rpm"), "Δ °C"))
    for name, _lo, _hi in BUCKETS:
        b = lb["buckets"][name] if lb else None
        a = la["buckets"][name] if la else None
        few = (b and b["n"] < MIN_POINTS) or (a and a["n"] < MIN_POINTS)
        cell = lambda x: "%s / %s" % (_f(x["temp"]), _f(x["fan"], "%.0f")) if x else "–"
        delta = T("zu wenig Daten", "not enough data") if few else _d(b and b["temp"], a and a["temp"])
        L.append("%-18s %15s %15s %8s" % (labels[name], cell(b), cell(a), delta))
    L.append("%-18s %15s %15s %8s" % (T("Drosselung s/h", "Throttling s/h"),
                                       _f(lb and lb["throttle_s_per_h"]), _f(la and la["throttle_s_per_h"]),
                                       _d(lb and lb["throttle_s_per_h"], la and la["throttle_s_per_h"])))
    tb, ta = cmp["test"].get("before"), cmp["test"].get("after")
    L.append("")
    L.append(T("Fester Test (3 min Leerlauf, 10 min Volllast, 5 min Abkühlen)",
               "Fixed test (3 min idle, 10 min full load, 5 min cool-down)"))
    rows = [(T("Leerlauf °C", "Idle °C"), "idle_temp", "%.1f"), (T("Volllast °C", "Full load °C"), "load_temp", "%.1f"),
            (T("Maximum °C", "Maximum °C"), "max_temp", "%.1f"), (T("Takt unter Last MHz", "Clock under load MHz"),
                                                                 "load_mhz", "%.0f"),
            (T("Drosselung s", "Throttling s"), "throttle_s", "%.1f"),
            (T("Abkühlen auf 50 °C s", "Cool-down to 50 °C s"), "cooldown_s", "%.0f")]
    L.append("%-22s %10s %10s %8s" % ("", names["before"], names["after"], "Δ"))
    for label, key, fmt in rows:
        b, a = tb and tb[key], ta and ta[key]
        L.append("%-22s %10s %10s %8s" % (label, _f(b, fmt), _f(a, fmt), _d(b, a)))
    L.append("")
    L.append(T("Hinweise", "Notes"))
    L.append("- " + T("Raumtemperatur wird nicht gemessen – möglichst bei ähnlicher Raumtemperatur vergleichen.",
                      "Room temperature is not measured – compare at a similar room temperature if possible."))
    for ph, s in (("before", lb), ("after", la)):
        if s and s["battery_share"] > 0:
            L.append("- %s: %.0f %% %s" % (names[ph], s["battery_share"] * 100,
                                           T("der Zeit im Akkubetrieb – im Alltagsvergleich nicht enthalten "
                                             "(andere Energieeinstellungen).",
                                             "of the time on battery – not included in the everyday comparison "
                                             "(different power settings).")))
    if lb and la and min(lb["hours"], la["hours"]) > 0 and max(lb["hours"], la["hours"]) > 2 * min(lb["hours"],
                                                                                                 la["hours"]):
        L.append("- " + T("Die Phasen sind sehr unterschiedlich lang.", "The phases differ a lot in length."))
    for ph, t in (("before", tb), ("after", ta)):
        if t and t.get("battery_share"):
            L.append("- %s: %s" % (names[ph], T("fester Test teilweise im Akkubetrieb – nicht vergleichbar.",
                                                 "fixed test partly on battery – not comparable.")))
        if not t:
            L.append("- %s: %s" % (names[ph], T("fester Test fehlt.", "fixed test missing.")))
    return "\n".join(L) + "\n"
