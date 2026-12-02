"""TLP-Konfiguration lesen/schreiben (ohne GTK)."""
import glob, os, re, subprocess, tempfile

LEGACY = "/etc/tlp.d/99-thinkpad13.conf"
NEW = "/etc/tlp.d/99-thinktune.conf"
DEFAULTS = "/usr/share/tlp/defaults.conf"
MAINCONF = "/etc/tlp.conf"
DROPINS = "/etc/tlp.d/*.conf"
ASSIGN = re.compile(r'^\s*(#?)\s*([A-Z][A-Z0-9_]*)=(.*?)\s*$')

GROUPS = [
    ("Akku-Ladung", r"^(START|STOP)_CHARGE_|^RESTORE_THRESHOLDS|^NATACPI|^TPACPI|^TPSMAPI"),
    ("Prozessor", r"^CPU_|^SCHED_|^NMI_"),
    ("Plattform", r"^PLATFORM_|^MEM_SLEEP|^ACPI"),
    ("Festplatte", r"^DISK_|^AHCI_|^SATA_"),
    ("PCIe / Runtime-PM", r"^PCIE_|^RUNTIME_PM"),
    ("USB", r"^USB_"),
    ("Funk / Netzwerk", r"^WIFI_|^WOL_|^DEVICES_|^RESTORE_DEVICE"),
    ("Grafik", r"^RADEON_|^AMDGPU|^INTEL_GPU|^NVIDIA"),
    ("Sound", r"^SOUND_"),
    ("Allgemein", r"^TLP_"),
]
CHOICES = {
    "CPU_SCALING_GOVERNOR": ["performance", "powersave", "schedutil", "ondemand", "conservative"],
    "CPU_ENERGY_PERF_POLICY": ["performance", "balance_performance", "default", "balance_power", "power"],
    "PLATFORM_PROFILE": ["performance", "balanced", "low-power"],
    "CPU_DRIVER_OPMODE": ["active", "passive", "guided"],
    "MEM_SLEEP": ["s2idle", "deep"],
    "PCIE_ASPM": ["default", "performance", "powersave", "powersupersave"],
    "RUNTIME_PM": ["on", "auto"],
    "WIFI_PWR": ["on", "off"],
    "TLP_DEFAULT_MODE": ["AC", "BAT"],
    "RADEON_DPM_STATE": ["battery", "balanced", "performance"],
    "RADEON_POWER_PROFILE": ["default", "auto", "low", "mid", "high"],
    "RADEON_DPM_PERF_LEVEL": ["auto", "low", "high"],
    "AMDGPU_ABM_LEVEL": ["0", "1", "2", "3", "4"],
}
NOT_BOOL = re.compile(r"THRESH|TIMEOUT|LEVEL|SECS|PERF|PCT|FREQ|DELAY|SCALING_M")


def target():
    return LEGACY if os.path.exists(LEGACY) else NEW


def unquote(v):
    v = v.strip()
    for q in ('"', "'"):
        m = re.match(r'^%s(.*?)%s\s*(#.*)?$' % (q, q), v)
        if m:
            return m.group(1)
    return re.sub(r'\s+#.*$', '', v)


def read_active(path):
    out = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = ASSIGN.match(line.rstrip("\n"))
                if m and m.group(1) == "":
                    out[m.group(2)] = unquote(m.group(3))
    except OSError:
        pass
    return out


def read_conf_info(path):
    order, comments, cdef, buf, pend = [], {}, {}, [], []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.rstrip("\n")
                m = ASSIGN.match(s)
                if m:
                    name = m.group(2)
                    if name not in comments:
                        order.append(name)
                        comments[name] = "\n".join(buf or pend).strip()
                    cdef.setdefault(name, unquote(m.group(3)))
                    buf, pend = [], []
                elif s.startswith("#"):
                    buf.append(s.lstrip("#").strip())
                else:
                    if buf:
                        pend = buf
                    buf = []
    except OSError:
        pass
    return order, comments, cdef


def load_all():
    """-> (namen, standardwerte, aktuelle werte, kommentare)"""
    tgt = target()
    defaults = read_active(DEFAULTS)
    order, comments, cdef = read_conf_info(MAINCONF)
    base = dict(cdef)
    base.update(defaults)
    base.update(read_active(MAINCONF))
    for f in sorted(glob.glob(DROPINS)):
        if os.path.abspath(f) != tgt:
            base.update(read_active(f))
    mine = read_active(tgt)
    names = list(order)
    for k in list(defaults) + list(base) + list(mine):
        if k not in names:
            names.append(k)
    cur = {k: mine.get(k, base.get(k, "")) for k in names}
    return names, base, cur, comments


def group_of(name):
    for title, rx in GROUPS:
        if re.search(rx, name):
            return title
    return "Sonstiges"


def choices_of(name):
    return CHOICES.get(re.sub(r"_ON_(AC|BAT)$", "", name))


def is_bool(name, base, cur):
    return base in ("0", "1") and cur in ("0", "1") and not NOT_BOOL.search(name)


def battery_name():
    b = sorted(glob.glob("/sys/class/power_supply/BAT*"))
    return os.path.basename(b[0]) if b else "BAT0"


def render_overrides(over, tgt=None):
    """Dateiinhalt fuer die ThinkTune-Drop-in-Datei."""
    tgt = tgt or target()
    lines = ["# Managed by ThinkTune - only deviations from the defaults.",
             "# Previous version: %s.bak" % tgt]
    lines += ['%s="%s"' % (k, v) for k, v in over.items()]
    return "\n".join(lines) + "\n"


# Shell-Schnipsel: $1 = temporaere Datei, $2 = Ziel. Wird auch von profiles.py genutzt.
INSTALL_SNIPPET = ('mkdir -p /etc/tlp.d; [ -f "$2" ] && cp -n "$2" "$2.bak"; '
                   'cp "$1" "$2" && chmod 644 "$2" && tlp start')


def write_overrides(over):
    """Schreibt nur Abweichungen vom Standard (pkexec). -> (ok, fehlertext)"""
    tgt = target()
    tmp = tempfile.NamedTemporaryFile("w", suffix=".conf", delete=False)
    tmp.write(render_overrides(over, tgt))
    tmp.close()
    os.chmod(tmp.name, 0o644)
    try:
        r = subprocess.run(["pkexec", "sh", "-c", INSTALL_SNIPPET, "sh", tmp.name, tgt],
                           capture_output=True, text=True, timeout=180)
        return r.returncode == 0, (r.stderr or "Cancelled.")
    except Exception as e:
        return False, str(e)
    finally:
        os.unlink(tmp.name)


def merged_overrides(updates):
    """Aktuelle ThinkTune-Abweichungen + updates, ohne Werte, die dem Standard entsprechen."""
    _n, base, _cur, _c = load_all()
    mine = read_active(target())
    mine.update(updates)
    return {k: v for k, v in mine.items() if v != base.get(k, "")}


def set_params(updates):
    return write_overrides(merged_overrides(updates))
