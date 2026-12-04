"""Lueftersteuerung ueber thinkfan (ohne GTK)."""
import os, shutil, subprocess, time
from .sysinfo import read, FAN, THERMAL
from .i18n import T

PARAM = "/sys/module/thinkpad_acpi/parameters/fan_control"
CONF = "/etc/thinkfan.yaml"
MODPROBE = "/etc/modprobe.d/thinktune-fan.conf"

# (Stufe, ab Grad beim Abkuehlen, bis Grad). Stufe 7 = volle Drehzahl.
PROFILES = {
    "quiet":    [(0, 0, 60), (1, 54, 66), (2, 60, 72), (3, 66, 76), (4, 72, 80), (5, 76, 84), (7, 80, 32767)],
    "balanced": [(0, 0, 55), (1, 48, 60), (2, 52, 65), (3, 58, 70), (4, 64, 75), (5, 70, 80), (7, 76, 32767)],
    "cool":     [(0, 0, 48), (1, 42, 54), (2, 48, 58), (3, 52, 62), (4, 58, 66), (5, 62, 70), (7, 66, 32767)],
}


def make_conf(key):
    lev = "\n".join("  - [%d, %d, %d]" % t for t in PROFILES[key])
    return ("# Managed by ThinkTune\nsensors:\n  - tpacpi: %s\n    indices: [0]\nfans:\n  - tpacpi: %s\n"
            "levels:\n%s\n" % (THERMAL, FAN, lev))


def installed():
    return bool(shutil.which("thinkfan"))


def control_enabled():
    return read(PARAM).upper() in ("Y", "1")


def ready():
    return installed() and control_enabled()


def active():
    return subprocess.run(["systemctl", "is-active", "--quiet", "thinkfan"]).returncode == 0


# Shell-Schnipsel: $1 = temporaere YAML-Datei. Schreibt Konfiguration und startet thinkfan.
APPLY_SNIPPET = ('[ -f %s ] && cp -n %s %s.bak; cp "$1" %s && chmod 644 %s; '
                 '[ -f /etc/default/thinkfan ] && sed -i "s/^START=.*/START=yes/" /etc/default/thinkfan; '
                 'systemctl enable thinkfan >/dev/null 2>&1; systemctl restart thinkfan'
                 % (CONF, CONF, CONF, CONF, CONF))
OFF_SNIPPET = 'systemctl disable --now thinkfan; echo "level auto" > %s 2>/dev/null; true' % FAN


# ---------- Luefter kurz hochdrehen ("Boost") ----------
# Stufe (1–7 oder Maximum) und Dauer waehlbar. Ein pkexec-Aufruf setzt den Firmware-Watchdog auf 120 s und
# die Stufe; ein Hintergrundprozess erneuert beides alle 30 s bis zum Ende und schaltet dann zurueck auf
# "auto" (Watchdog 0, vorher laufender thinkfan wird wieder gestartet). Stirbt der Prozess, faellt die
# Firmware spaetestens nach 120 s selbst auf "auto" zurueck.
# Zustand in /run (root, nicht vom Nutzer austauschbar): "<Ende> <Stufe> <thinkfan lief 0|1>".
BOOST_FILE = "/run/thinktune-fan-boost"
BOOST_LEVELS = ["1", "2", "3", "4", "5", "6", "7", "full-speed"]
BOOST_DURATIONS = [30, 60, 120, 300, 600]          # Sekunden
BOOST_MIN, BOOST_MAX = 30, 600

# $1 Sekunden, $2 Stufe, $3 Luefterdatei, $4 Zustandsdatei
BOOST_SNIPPET = r"""
case "$1" in ''|*[!0-9]*) exit 2;; esac
[ "$1" -ge 1 ] && [ "$1" -le 600 ] || exit 2
case "$2" in [1-7]|full-speed) ;; *) exit 2;; esac
tf=0
if [ -f "$4" ]; then
  tf=$(cut -d' ' -f3 "$4"); [ "$tf" = 1 ] || tf=0
elif systemctl is-active --quiet thinkfan 2>/dev/null; then
  tf=1; systemctl stop thinkfan
fi
echo "watchdog 120" > "$3" || exit 1
echo "level $2" > "$3" || exit 1
line="$(( $(date +%s) + $1 )) $2 $tf"
rm -f "$4"; echo "$line" > "$4" || exit 1
nohup setsid sh -c '
end=${1%% *}
while [ "$(cat "$4" 2>/dev/null)" = "$1" ]; do
  r=$(( end - $(date +%s) ))
  if [ "$r" -le 0 ]; then
    echo "level auto" > "$3"; echo "watchdog 0" > "$3"; rm -f "$4"
    [ "$5" = 1 ] && systemctl start thinkfan
    exit 0
  fi
  [ "$r" -gt 30 ] && r=30
  sleep "$r"
  if [ "$(cat "$4" 2>/dev/null)" = "$1" ] && [ "$(date +%s)" -lt "$end" ]; then
    echo "watchdog 120" > "$3"; echo "level $2" > "$3"
  fi
done' sh "$line" "$2" "$3" "$4" "$tf" >/dev/null 2>&1 &
exit 0
"""

# $1 Luefterdatei, $2 Zustandsdatei – sofort zurueck auf auto (laufende Schleife endet beim naechsten Blick)
BOOST_STOP_SNIPPET = r"""
tf=0
if [ -f "$2" ]; then tf=$(cut -d' ' -f3 "$2"); rm -f "$2"; fi
echo "level auto" > "$1"; echo "watchdog 0" > "$1"
[ "$tf" = 1 ] && systemctl start thinkfan
exit 0
"""


def boost_argv(seconds, level, fan=None, state=None):
    """pkexec-Befehl fuer den Boost. Dauer 30–600 s, Stufe aus BOOST_LEVELS; sonst ValueError."""
    if not isinstance(seconds, int) or isinstance(seconds, bool) or not BOOST_MIN <= seconds <= BOOST_MAX:
        raise ValueError("seconds must be an int between %d and %d" % (BOOST_MIN, BOOST_MAX))
    level = str(level)
    if level not in BOOST_LEVELS:
        raise ValueError("level must be one of %s" % ", ".join(BOOST_LEVELS))
    return ["pkexec", "sh", "-c", BOOST_SNIPPET, "sh", str(seconds), level, fan or FAN, state or BOOST_FILE]


def boost_stop_argv(fan=None, state=None):
    return ["pkexec", "sh", "-c", BOOST_STOP_SNIPPET, "sh", fan or FAN, state or BOOST_FILE]


def boost_state(path=None, now=None):
    """Laufender Boost als {"remaining": s, "level": "5"} oder None."""
    parts = (read(path or BOOST_FILE) or "").split()
    try:
        until = int(parts[0])
    except (IndexError, ValueError):
        return None
    rem = until - int(now if now is not None else time.time())
    if rem <= 0 or len(parts) < 2:
        return None
    return {"remaining": rem, "level": parts[1]}


BOOST_PREFS = os.path.expanduser("~/.config/thinktune/boost.json")


def load_boost_prefs(path=None):
    """Zuletzt gewaehlte Stufe und Dauer (fuer Panel-Menue) -> (Stufe, Sekunden)."""
    import json
    try:
        with open(path or BOOST_PREFS) as f:
            d = json.load(f)
        lv, sec = str(d.get("level")), d.get("seconds")
        if lv in BOOST_LEVELS and isinstance(sec, int) and BOOST_MIN <= sec <= BOOST_MAX:
            return lv, sec
    except (OSError, ValueError, AttributeError):
        pass
    return "5", 60


def save_boost_prefs(level, seconds, path=None):
    import json
    path = path or BOOST_PREFS
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump({"level": str(level), "seconds": int(seconds)}, f)


def can_boost():
    return control_enabled() and os.path.exists(FAN)
