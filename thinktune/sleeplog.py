"""Standby-Diagnose: Schlafmodus, Aufwecker und Akkuverlust waehrend Standby (ohne GTK)."""
import os

HOOK = "/usr/lib/systemd/system-sleep/thinktune"
LOG = "/var/log/thinktune-sleep.log"
MEM_SLEEP = "/sys/power/mem_sleep"
WAKEUP = "/proc/acpi/wakeup"

# Wird von systemd vor ("pre") und nach ("post") jedem Standby aufgerufen.
HOOK_SCRIPT = """#!/bin/sh
# Managed by ThinkTune: logs battery energy around suspend.
B=$(ls -d /sys/class/power_supply/BAT* 2>/dev/null | head -1)
[ -n "$B" ] || exit 0
if [ -r "$B/energy_now" ]; then E=$(cat "$B/energy_now"); U=uWh
else E=$(cat "$B/charge_now" 2>/dev/null); U=uAh; fi
echo "$(date +%%s) $1 $2 ${E:-0} $U $(cat "$B/status" 2>/dev/null)" >> %s
chmod 644 %s 2>/dev/null
exit 0
""" % (LOG, LOG)

INSTALL = ('mkdir -p "$(dirname %s)"; cp "$1" %s && chmod 755 %s && touch %s && chmod 644 %s'
           % (HOOK, HOOK, HOOK, LOG, LOG))
REMOVE = "rm -f %s" % HOOK


def installed():
    return os.path.exists(HOOK)


def sleep_mode(path=MEM_SLEEP):
    """-> (aktiv, verfuegbar) z. B. ('deep', ['s2idle', 'deep'])"""
    try:
        with open(path) as f:
            parts = f.read().split()
    except OSError:
        return None, []
    act = next((p.strip("[]") for p in parts if p.startswith("[")), None)
    return act, [p.strip("[]") for p in parts]


def wakeup_devices(path=WAKEUP):
    """-> [(geraet, status, sysfs-pfad)] nur aktivierte Aufwecker."""
    out = []
    try:
        with open(path) as f:
            for line in f.readlines()[1:]:
                p = line.split()
                if len(p) >= 3 and p[2].startswith("*enabled"):
                    out.append((p[0], p[2].lstrip("*"), p[3] if len(p) > 3 else ""))
    except OSError:
        pass
    return out


def parse(text):
    """Logzeilen -> Liste von Standby-Phasen:
    {start, secs, used_wh (oder None), rate_w, kind}"""
    events = []
    for line in text.splitlines():
        p = line.split()
        if len(p) < 5:
            continue
        try:
            events.append((int(p[0]), p[1], p[2], float(p[3]), p[4]))
        except ValueError:
            continue
    out = []
    for a, b in zip(events, events[1:]):
        if a[1] == "pre" and b[1] == "post" and b[0] > a[0]:
            secs = b[0] - a[0]
            used = None
            if a[4] == "uWh" and b[4] == "uWh":
                used = (a[3] - b[3]) / 1e6
            out.append({"start": a[0], "secs": secs, "used_wh": used, "kind": a[2],
                        "rate_w": (used / (secs / 3600.0)) if used is not None and secs else None})
    return out


def load(path=LOG):
    try:
        with open(path) as f:
            return parse(f.read())
    except OSError:
        return []
