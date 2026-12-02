"""TrackPoint-Einstellungen (X11, per xinput). Ohne GTK."""
import json, os, subprocess

CFG = os.path.expanduser("~/.config/thinktune/trackpoint.json")
OLD = os.path.expanduser("~/.config/trackpoint-gui.json")
DEFAULT = {"speed": 0.0, "profile": "adaptive", "scroll": True}


def load():
    for p in (CFG, OLD):
        try:
            with open(p) as f:
                return {**DEFAULT, **json.load(f)}
        except Exception:
            continue
    return dict(DEFAULT)


def save(c):
    os.makedirs(os.path.dirname(CFG), exist_ok=True)
    with open(CFG, "w") as f:
        json.dump(c, f)


def device():
    try:
        out = subprocess.run(["xinput", "list", "--name-only"], capture_output=True, text=True).stdout
    except OSError:
        return None
    for line in out.splitlines():
        if "trackpoint" in line.lower():
            return line.strip()
    return None


def prop(dev, name, *vals):
    return subprocess.run(["xinput", "set-prop", dev, name, *map(str, vals)],
                          capture_output=True).returncode == 0


def apply(c):
    dev = device()
    if not dev:
        return False
    prop(dev, "libinput Accel Speed", "%.2f" % c["speed"])
    p = (1, 0) if c["profile"] == "adaptive" else (0, 1)
    if not prop(dev, "libinput Accel Profile Enabled", *p):
        prop(dev, "libinput Accel Profile Enabled", *p, 0)
    if c["scroll"]:
        prop(dev, "libinput Scroll Method Enabled", 0, 0, 1)
        prop(dev, "libinput Button Scrolling Button", 2)
    else:
        prop(dev, "libinput Scroll Method Enabled", 0, 0, 0)
    return True
