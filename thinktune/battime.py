"""Akku-Restlaufzeit (ohne GTK): gemittelter Verbrauch statt Momentanwert.

Das Panel-Symbol sammelt alle 5 s (Status, Energie in Wh, Leistung in W) und legt die letzten 15 Minuten in
$XDG_RUNTIME_DIR ab; die Akkuseite nutzt diese Daten, laeuft kein Panel-Symbol, sammelt sie selbst.

Rechnung im Akkubetrieb:
  nutzbare Energie = energy_now − Reserve (UPower schaltet bei PercentageAction, Standard 2 %, ab)
  Verbrauch        = Energieabnahme pro Zeit ueber das Fenster (Coulomb-Zaehler, misst den echten Mittelwert);
                     solange zu wenig Daten: zeitgewichteter Mittelwert von power_now
  Restzeit         = nutzbare Energie / Verbrauch
Beim Laden: (Ziel − energy_now) / mittlere Ladeleistung, Ziel = Ladegrenze (charge_control_end_threshold).
Neustart der Mittelung bei Statuswechsel (Netzteil an/ab) und nach Luecken > 90 s (Standby).
Lernen: Jede Akku-Sitzung ab 10 min landet mit ihrem Mittelverbrauch in battery-usage.json (letzte 30).
Direkt nach dem Abstecken (wenig Messdaten) wird der Median davon beigemischt, bis 3 min Daten da sind.
"""
import json, os, time
from . import sysinfo as S
from .i18n import T

WINDOW = 900            # s, Mittelungsfenster
GAP = 90                # s, groessere Luecke = Standby -> neu anfangen
SLOPE_MIN_SPAN = 180    # s, ab hier zaehlt die Energieabnahme
SLOPE_MIN_WH = 0.15     # Wh, Mindestabnahme fuer die Energie-Rechnung
UPOWER_CONF = "/etc/UPower/UPower.conf"
USAGE = os.path.join(os.path.expanduser("~/.local/share/thinktune"), "battery-usage.json")
LEARN_MIN_SPAN = 600    # s, kuerzere Akku-Sitzungen werden nicht gelernt
LEARN_KEEP = 30


def shared_path():
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "thinktune-battery.json")


def reserve(conf=None):
    """-> ("pct", n) oder ("time", s): wann UPower die kritische Aktion ausloest (dann ist Schluss)."""
    vals = {}
    try:
        with open(conf or UPOWER_CONF) as f:
            for line in f:
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.split("=", 1)
                    vals[k.strip()] = v.strip()
    except OSError:
        pass
    try:
        if vals.get("UsePercentageForPolicy", "true").lower() == "false":
            return "time", max(0, int(vals.get("TimeAction", "120")))
        return "pct", min(50.0, max(0.0, float(vals.get("PercentageAction", "2"))))
    except ValueError:
        return "pct", 2.0


def read_now(bat):
    """-> (status, energie_wh, leistung_w) des Akkus; Werte None, wenn nicht lesbar."""
    return S.bat(bat, "status") or "Unknown", S.wh(bat, "now"), S.watts(bat)


class Estimator:
    def __init__(self, samples=None):
        self.samples = list(samples or [])     # [ts, status, wh, w]
        self.finished = None                   # (Watt, Sekunden) einer gerade beendeten Akku-Sitzung
        self._run = None                       # laufende Akku-Sitzung: [Start, Wh am Start, letzte ts, letzte Wh]

    def add(self, ts, status, energy, power):
        self.finished = None
        if self.samples:
            last = self.samples[-1]
            if last[1] != status or ts - last[0] > GAP or ts < last[0]:
                self._close()
                self.samples = []
        if status == "Discharging" and energy is not None:
            if self._run is None:
                self._run = [ts, energy, ts, energy]
            else:
                self._run[2:] = [ts, energy]
        self.samples.append([ts, status, energy, power])
        self.samples = [s for s in self.samples if ts - s[0] <= WINDOW]

    def _close(self):
        r, self._run = self._run, None
        if r and r[2] - r[0] >= LEARN_MIN_SPAN and r[1] - r[3] > 0:
            self.finished = ((r[1] - r[3]) / (r[2] - r[0]) * 3600, r[2] - r[0])

    def span(self):
        return self.samples[-1][0] - self.samples[0][0] if len(self.samples) > 1 else 0

    def avg_power(self):
        """-> (Watt, Grundlage) Grundlage: 'energy' (Energieabnahme), 'mean' (Mittel power_now), 'now'."""
        s = self.samples
        if not s:
            return None, None
        span = self.span()
        es = [x for x in s if x[2] is not None]
        if span >= SLOPE_MIN_SPAN and len(es) > 1:
            d = abs(es[-1][2] - es[0][2])
            t = es[-1][0] - es[0][0]
            if d >= SLOPE_MIN_WH and t > 0:
                return d / t * 3600, "energy"
        ps = [x for x in s if x[3]]
        if len(ps) > 1 and ps[-1][0] > ps[0][0]:
            tot = sum((b[0] - a[0]) * (a[3] + b[3]) / 2 for a, b in zip(ps, ps[1:]))
            return tot / (ps[-1][0] - ps[0][0]), "mean"
        return (ps[-1][3], "now") if ps else (None, None)

    def estimate(self, full=None, end_pct=100, res=("pct", 2.0), typical=None):
        """-> dict(state, seconds, watts, basis, span). state: discharging/charging/full/idle/unknown.
        typical: gelernter Mittelverbrauch im Akkubetrieb, wird anfangs beigemischt (basis 'mix')."""
        out = {"state": "unknown", "seconds": None, "watts": None, "basis": None, "span": self.span()}
        if not self.samples:
            return out
        status, energy = self.samples[-1][1], self.samples[-1][2]
        w, basis = self.avg_power()
        out.update(watts=w, basis=basis)
        if status == "Discharging" and typical and basis != "energy":
            k = min(1.0, self.span() / SLOPE_MIN_SPAN)
            w = k * w + (1 - k) * typical if w else typical
            out.update(watts=w, basis="mix")
        if status == "Discharging":
            out["state"] = "discharging"
            if energy is None or not w:
                return out
            usable = energy - (full * res[1] / 100 if res[0] == "pct" and full else 0)
            sec = max(0.0, usable) / w * 3600
            if res[0] == "time":
                sec = max(0.0, sec - res[1])
            out["seconds"] = sec
        elif status == "Charging":
            out["state"] = "charging"
            if energy is None or not w or not full:
                return out
            target = full * min(100, max(1, end_pct)) / 100
            out["seconds"] = max(0.0, target - energy) / w * 3600
        elif status == "Full":
            out["state"] = "full"
        elif status == "Not charging":
            out["state"] = "idle"
        return out

    def save(self, path=None):
        path = path or shared_path()
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.samples, f)
        os.replace(tmp, path)

    @classmethod
    def load(cls, path=None):
        try:
            with open(path or shared_path()) as f:
                data = json.load(f)
            return cls([s for s in data if isinstance(s, list) and len(s) == 4])
        except (OSError, ValueError, TypeError):
            return cls()


def remember(watts, secs, path=None, now=None):
    """Mittelverbrauch einer beendeten Akku-Sitzung speichern (letzte 30)."""
    path = path or USAGE
    data = load_usage(path)
    data.append([int(now if now is not None else time.time()), round(watts, 3), int(secs)])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data[-LEARN_KEEP:], f)
    os.replace(tmp, path)


def load_usage(path=None):
    try:
        with open(path or USAGE) as f:
            data = json.load(f)
        return [d for d in data if isinstance(d, list) and len(d) == 3 and d[1] > 0]
    except (OSError, ValueError, TypeError):
        return []


def typical(path=None):
    """Median des Mittelverbrauchs der gelernten Akku-Sitzungen (W) oder None."""
    w = sorted(d[1] for d in load_usage(path))
    if not w:
        return None
    n = len(w)
    return w[n // 2] if n % 2 else (w[n // 2 - 1] + w[n // 2]) / 2


def end_threshold(bat):
    try:
        return int(S.bat(bat, "charge_control_end_threshold", "charge_stop_threshold") or 100)
    except ValueError:
        return 100


def live(est, bat, path=None, now=None):
    """Fuer die Oberflaeche: frische Daten des Panel-Symbols uebernehmen, sonst selbst messen.
    -> Ergebnis von estimate()."""
    now = time.time() if now is None else now
    shared = Estimator.load(path)
    if shared.samples and 0 <= now - shared.samples[-1][0] < 20:
        est.samples = shared.samples
    else:
        est.add(now, *read_now(bat))
    return est.estimate(S.wh(bat, "full"), end_threshold(bat), reserve(), typical())


def fmt(seconds):
    """3:07 h bzw. 42 min; '–' ohne Wert."""
    if seconds is None:
        return "–"
    m = int(round(seconds / 60))
    return "%d min" % m if m < 60 else "%d:%02d h" % (m // 60, m % 60)


BASIS = {"energy": ("Energieabnahme", "energy drop"), "mean": ("Mittel der Leistung", "mean power"),
         "now": ("Momentanwert", "current value"), "mix": ("Anlauf, mit gelerntem Verbrauch",
                                                       "warming up, with learned usage")}


def describe(r, end_pct=100, detail=False):
    """Kurztext fuer Tooltip/Seite, z. B. 'Restlaufzeit 3:12 h (Ø 7,0 W)'."""
    st, sec, w = r["state"], r.get("seconds"), r.get("watts")
    if st == "discharging":
        txt = T("Restlaufzeit %s", "Time left %s") % fmt(sec)
    elif st == "charging":
        txt = (T("Voll (%d %%) in %s", "Full (%d %%) in %s") % (end_pct, fmt(sec)) if end_pct < 100
               else T("Voll in %s", "Full in %s") % fmt(sec))
    elif st == "idle":
        return T("Am Netzteil, Ladegrenze erreicht", "On AC, charge limit reached")
    elif st == "full":
        return T("Voll geladen", "Fully charged")
    else:
        return T("Restlaufzeit unbekannt", "Time left unknown")
    if w:
        txt += " (Ø %.1f W" % w
        if detail and r.get("basis"):
            b = BASIS[r["basis"]]
            txt += T(", %s, %d min Daten", ", %s, %d min of data") % (T(*b), r.get("span", 0) // 60)
        txt += ")"
    return txt
