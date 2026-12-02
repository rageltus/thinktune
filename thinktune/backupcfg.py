"""Einstellungen exportieren/importieren (z. B. fuer ein neues Geraet). Ohne GTK."""
import json, re, shutil, subprocess, time
from . import VERSION, tlpconf, profiles, sysinfo

# Desktop-Einstellungen, die mitgenommen werden (nur wenn das Schema existiert)
SCHEMAS = ["org.cinnamon.gestures",
           "org.cinnamon.desktop.peripherals.touchpad",
           "org.gnome.desktop.peripherals.touchpad"]
THRESH = re.compile(r"^(START|STOP)_CHARGE_THRESH_BAT\d+$")


def gsettings_dump(schema):
    """-> {key: gvariant-text} oder None, wenn das Schema fehlt."""
    if not shutil.which("gsettings"):
        return None
    r = subprocess.run(["gsettings", "list-recursively", schema], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        return None
    out = {}
    for line in r.stdout.splitlines():
        p = line.split(" ", 2)
        if len(p) == 3 and p[0] == schema:
            out[p[1]] = p[2]
    return out


def collect():
    from . import trackpoint as tp
    data = {"app": "ThinkTune", "version": VERSION, "created": time.strftime("%Y-%m-%d %H:%M"),
            "tlp": tlpconf.read_active(tlpconf.target()),
            "trackpoint": tp.load(),
            "state": profiles.load_state(),
            "gsettings": {}}
    for s in SCHEMAS:
        d = gsettings_dump(s)
        if d is not None:
            data["gsettings"][s] = d
    return data


def export(path):
    with open(path, "w") as f:
        json.dump(collect(), f, indent=1, ensure_ascii=False)


def remap_battery(tlp, bat):
    """Ladeschwellen auf den Akku-Namen dieses Geraets umschreiben (BAT0 <-> BAT1)."""
    out = {}
    for k, v in tlp.items():
        if THRESH.match(k) and bat:
            k = re.sub(r"BAT\d+$", bat, k)
        out[k] = v
    return out


def validate(data):
    if not isinstance(data, dict) or data.get("app") != "ThinkTune":
        raise ValueError("not a ThinkTune export")
    for k in ("tlp", "trackpoint", "gsettings", "state"):
        if k in data and not isinstance(data[k], dict):
            raise ValueError("invalid section: " + k)
    for k, v in data.get("tlp", {}).items():
        if not re.match(r"^[A-Z][A-Z0-9_]*$", k) or any(c in str(v) for c in '"\n`$\\'):
            raise ValueError("invalid TLP entry: " + k)
    return data


def import_file(path, parts=("tlp", "trackpoint", "gsettings")):
    """-> Liste (teil, ok, info)"""
    from . import trackpoint as tp
    with open(path) as f:
        data = validate(json.load(f))
    res = []
    if "trackpoint" in parts and data.get("trackpoint"):
        c = {**tp.load(), **data["trackpoint"]}
        tp.save(c)
        tp.apply(c)
        res.append(("trackpoint", True, ""))
    if "gsettings" in parts:
        for schema, keys in data.get("gsettings", {}).items():
            if gsettings_dump(schema) is None:
                res.append((schema, False, "schema missing"))
                continue
            bad = 0
            for k, v in keys.items():
                r = subprocess.run(["gsettings", "set", schema, k, v], capture_output=True)
                bad += r.returncode != 0
            res.append((schema, bad == 0, "%d errors" % bad if bad else ""))
    if "tlp" in parts and data.get("tlp"):
        over = remap_battery(data["tlp"], sysinfo.battery_name())
        _n, base, _c, _cm = tlpconf.load_all()
        over = {k: v for k, v in over.items() if v != base.get(k, "")}
        ok, err = tlpconf.write_overrides(over)
        res.append(("tlp", ok, "" if ok else err))
    if data.get("state", {}).get("profile"):
        profiles.save_state(profile=data["state"]["profile"])
    return res
