"""Lueftersteuerung ueber thinkfan (ohne GTK)."""
import shutil, subprocess
from .sysinfo import read, FAN, THERMAL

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
