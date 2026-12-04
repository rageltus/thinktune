"""Messwerte aus /sys und /proc (ohne GTK, testbar). Pfade sind Modulvariablen, damit Tests sie umbiegen."""
import glob, os

PS = "/sys/class/power_supply"
PROC = "/proc"
FAN = "/proc/acpi/ibm/fan"
THERMAL = "/proc/acpi/ibm/thermal"
HWMON = "/sys/class/hwmon"
BACKLIGHT = "/sys/class/backlight"
ROOT = "/"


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
def mem():
    """Arbeitsspeicher aus /proc/meminfo in GB: total, used (ohne Cache = total − MemAvailable), percent,
    swap_total, swap_used, swap_percent (None ohne Swap). {} wenn nicht lesbar."""
    v = {}
    for line in read(os.path.join(PROC, "meminfo")).splitlines():
        k, _sep, rest = line.partition(":")
        try:
            v[k] = int(rest.split()[0]) / 1048576
        except (IndexError, ValueError):
            pass
    total, avail = v.get("MemTotal"), v.get("MemAvailable")
    if not total or avail is None:
        return {}
    st, sf = v.get("SwapTotal", 0), v.get("SwapFree", 0)
    return {"total": total, "used": total - avail, "percent": 100 * (total - avail) / total,
            "swap_total": st, "swap_used": st - sf, "swap_percent": 100 * (st - sf) / st if st else None}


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


# ---------- weitere Werte fuers Panel ----------
def disk_temp():
    """Temperatur der SSD in Grad C (hwmon nvme oder drivetemp), sonst None."""
    for h in sorted(glob.glob(os.path.join(HWMON, "hwmon*"))):
        if read(os.path.join(h, "name")) in ("nvme", "drivetemp"):
            v = num(read(os.path.join(h, "temp1_input")))
            if v:
                return v / 1000
    return None


def net_bytes():
    """-> (empfangen, gesendet) Bytes aller Schnittstellen ausser lo, oder None."""
    rx = tx = 0
    lines = read(os.path.join(PROC, "net", "dev")).splitlines()[2:]
    if not lines:
        return None
    for line in lines:
        name, _sep, rest = line.partition(":")
        f = rest.split()
        if name.strip() == "lo" or len(f) < 9:
            continue
        rx, tx = rx + int(f[0]), tx + int(f[8])
    return rx, tx


def net_rate(prev, cur, secs):
    """-> (Bytes/s empfangen, gesendet) oder None."""
    if not prev or not cur or secs <= 0:
        return None
    return max(0, cur[0] - prev[0]) / secs, max(0, cur[1] - prev[1]) / secs


def wifi_quality():
    """WLAN-Signal in % (Link-Qualitaet / 70 aus /proc/net/wireless), None ohne WLAN-Verbindung."""
    for line in read(os.path.join(PROC, "net", "wireless")).splitlines()[2:]:
        f = line.split()
        if len(f) > 2:
            q = num(f[2].rstrip("."))
            if q is not None:
                return min(100.0, 100 * q / 70)
    return None


def root_usage():
    """Belegung des Systemlaufwerks (/) in %."""
    try:
        st = os.statvfs(ROOT)
    except OSError:
        return None
    total = st.f_blocks * st.f_frsize
    return 100 * (total - st.f_bavail * st.f_frsize) / total if total else None


def loadavg():
    return num(read(os.path.join(PROC, "loadavg")).split(" ")[0])


def brightness():
    """Bildschirmhelligkeit in %."""
    for d in sorted(glob.glob(os.path.join(BACKLIGHT, "*"))):
        cur, mx = num(read(os.path.join(d, "brightness"))), num(read(os.path.join(d, "max_brightness")))
        if cur is not None and mx:
            return 100 * cur / mx
    return None
