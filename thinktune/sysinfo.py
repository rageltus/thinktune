"""Messwerte aus /sys und /proc (ohne GTK, testbar). Pfade sind Modulvariablen, damit Tests sie umbiegen."""
import glob, os

PS = "/sys/class/power_supply"
PROC = "/proc"
FAN = "/proc/acpi/ibm/fan"
THERMAL = "/proc/acpi/ibm/thermal"
HWMON = "/sys/class/hwmon"


def read(p, default=""):
    try:
        with open(p) as f:
            return f.read().strip()
    except OSError:
        return default


def num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


# ---------- Akku ----------
def battery_name():
    b = sorted(glob.glob(os.path.join(PS, "BAT*")))
    return os.path.basename(b[0]) if b else None


def bat(name, *keys):
    for k in keys:
        v = read(os.path.join(PS, name or "", k))
        if v:
            return v
    return ""


def wh(name, kind):
    """Kapazitaet in Wh. kind: 'full', 'design' oder 'now'."""
    suffix = {"full": "full", "design": "full_design", "now": "now"}[kind]
    e = num(bat(name, "energy_" + suffix))
    if e:
        return e / 1e6
    c = num(bat(name, "charge_" + suffix))
    v = num(bat(name, "voltage_min_design"))
    return c * v / 1e12 if c and v else None


def watts(name):
    """Aktuelle Leistung des Akkus in W (beim Laden/Entladen), sonst None."""
    p = num(bat(name, "power_now"))
    if p:
        return p / 1e6
    c, v = num(bat(name, "current_now")), num(bat(name, "voltage_now"))
    return c * v / 1e12 if c and v else None


def on_ac():
    for d in glob.glob(os.path.join(PS, "*")):
        if read(os.path.join(d, "type")) == "Mains":
            return read(os.path.join(d, "online")) == "1"
    return None


def hours(h):
    if h is None or h <= 0:
        return "-"
    m = int(round(h * 60))
    return "%d:%02d h" % (m // 60, m % 60)


def verdict(full, design, cycles):
    """-> (stufe, prozent): 'new', 'good', 'worn', 'bad' oder (None, None)."""
    if not full or not design:
        return None, None
    r = full / design
    if cycles is not None and cycles <= 15 and r >= 0.93:
        return "new", 100 * r
    if r >= 0.80:
        return "good", 100 * r
    if r >= 0.50:
        return "worn", 100 * r
    return "bad", 100 * r


# ---------- Temperatur und Luefter ----------
def cpu_temp():
    """CPU-Temperatur in Grad C: thinkpad_acpi, sonst coretemp/k10temp/acpitz."""
    parts = read(THERMAL).split(":")
    if len(parts) > 1:
        v = num(parts[1].split()[0] if parts[1].split() else None)
        if v is not None and v > 0:
            return v
    for h in sorted(glob.glob(os.path.join(HWMON, "hwmon*"))):
        if read(os.path.join(h, "name")) in ("coretemp", "k10temp", "zenpower", "acpitz", "thinkpad"):
            v = num(read(os.path.join(h, "temp1_input")))
            if v:
                return v / 1000
    return None


def fan_status():
    d = {}
    for line in read(FAN).splitlines():
        k, _s, v = line.partition(":")
        d[k.strip()] = v.strip()
    return d


def fan_rpm():
    return num(fan_status().get("speed"))


# ---------- CPU und Prozesse ----------
def cpu_times():
    """-> (busy, total) Jiffies aus /proc/stat."""
    line = read(os.path.join(PROC, "stat")).splitlines()[0:1]
    if not line:
        return 0, 0
    v = [int(x) for x in line[0].split()[1:]]
    idle = v[3] + (v[4] if len(v) > 4 else 0)
    return sum(v) - idle, sum(v)


def cpu_percent(prev, cur):
    db, dt = cur[0] - prev[0], cur[1] - prev[1]
    return 100.0 * db / dt if dt > 0 else 0.0


def proc_times():
    """-> {pid: (name, utime+stime)}"""
    out = {}
    for p in glob.glob(os.path.join(PROC, "[0-9]*")):
        s = read(os.path.join(p, "stat"))
        if not s:
            continue
        try:
            name = s[s.index("(") + 1:s.rindex(")")]
            rest = s[s.rindex(")") + 2:].split()
            out[int(os.path.basename(p))] = (name, int(rest[11]) + int(rest[12]))
        except (ValueError, IndexError):
            continue
    return out


def top_procs(prev, cur, total_jiffies, n=10):
    """Prozesse mit dem groessten CPU-Anteil zwischen zwei Messungen; Anteil in % einer CPU."""
    ncpu = os.cpu_count() or 1
    rows = []
    for pid, (name, t) in cur.items():
        if pid in prev:
            d = t - prev[pid][1]
            if d > 0:
                rows.append((100.0 * d * ncpu / total_jiffies if total_jiffies else 0, pid, name))
    rows.sort(reverse=True)
    return rows[:n]


def interrupts():
    """-> {quelle: summe} aus /proc/interrupts (zum Zaehlen von Aufweckern)."""
    out = {}
    lines = read(os.path.join(PROC, "interrupts")).splitlines()
    if not lines:
        return out
    ncpu = len(lines[0].split())
    for line in lines[1:]:
        parts = line.split()
        if not parts:
            continue
        key = parts[0].rstrip(":")
        counts = []
        for x in parts[1:1 + ncpu]:
            if x.isdigit():
                counts.append(int(x))
        desc = " ".join(parts[1 + len(counts):]) or key
        out["%s %s" % (key, desc)[:60]] = sum(counts)
    return out


def top_interrupts(prev, cur, secs, n=8):
    rows = [((cur[k] - prev.get(k, cur[k])) / secs, k) for k in cur]
    rows = [r for r in rows if r[0] > 0]
    rows.sort(reverse=True)
    return rows[:n]
