"""Ein-Klick-Profile: TLP-Werte und (falls eingerichtet) Luefterkurve gemeinsam umschalten. Ohne GTK."""
import json, os, subprocess, tempfile
from . import tlpconf, fanctl

STATE = os.path.expanduser("~/.config/thinktune/state.json")

# name -> (TLP-Werte, Luefterprofil oder None)
PROFILES = {
    "quiet": ({
        "CPU_ENERGY_PERF_POLICY_ON_AC": "balance_power", "CPU_ENERGY_PERF_POLICY_ON_BAT": "power",
        "CPU_BOOST_ON_AC": "0", "CPU_BOOST_ON_BAT": "0",
        "PLATFORM_PROFILE_ON_AC": "low-power", "PLATFORM_PROFILE_ON_BAT": "low-power",
        "CPU_MAX_PERF_ON_AC": "100", "CPU_MAX_PERF_ON_BAT": "100",
    }, "quiet"),
    "balanced": ({
        "CPU_ENERGY_PERF_POLICY_ON_AC": "balance_performance", "CPU_ENERGY_PERF_POLICY_ON_BAT": "balance_power",
        "CPU_BOOST_ON_AC": "1", "CPU_BOOST_ON_BAT": "0",
        "PLATFORM_PROFILE_ON_AC": "balanced", "PLATFORM_PROFILE_ON_BAT": "low-power",
        "CPU_MAX_PERF_ON_AC": "100", "CPU_MAX_PERF_ON_BAT": "100",
    }, "balanced"),
    "battery": ({
        "CPU_ENERGY_PERF_POLICY_ON_AC": "balance_performance", "CPU_ENERGY_PERF_POLICY_ON_BAT": "power",
        "CPU_BOOST_ON_AC": "1", "CPU_BOOST_ON_BAT": "0",
        "PLATFORM_PROFILE_ON_AC": "balanced", "PLATFORM_PROFILE_ON_BAT": "low-power",
        "CPU_MAX_PERF_ON_AC": "100", "CPU_MAX_PERF_ON_BAT": "70",
        "WIFI_PWR_ON_BAT": "on", "RUNTIME_PM_ON_BAT": "auto",
    }, "balanced"),
    "performance": ({
        "CPU_ENERGY_PERF_POLICY_ON_AC": "performance", "CPU_ENERGY_PERF_POLICY_ON_BAT": "balance_performance",
        "CPU_BOOST_ON_AC": "1", "CPU_BOOST_ON_BAT": "1",
        "PLATFORM_PROFILE_ON_AC": "performance", "PLATFORM_PROFILE_ON_BAT": "balanced",
        "CPU_MAX_PERF_ON_AC": "100", "CPU_MAX_PERF_ON_BAT": "100",
    }, "cool"),
}
ORDER = ["quiet", "balanced", "battery", "performance"]


def load_state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(**kw):
    s = load_state()
    s.update(kw)
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w") as f:
        json.dump(s, f, indent=1)


def current():
    return load_state().get("profile")


def build_script(tlp_over=None, fan_key=None):
    """-> (argv fuer pkexec, temporaere Dateien). Ein einziger Passwortdialog fuer TLP und Luefter."""
    files, parts, args = [], [], []
    if tlp_over is not None:
        t = tempfile.NamedTemporaryFile("w", suffix=".conf", delete=False)
        t.write(tlpconf.render_overrides(tlp_over))
        t.close()
        os.chmod(t.name, 0o644)
        files.append(t.name)
        args += [t.name, tlpconf.target()]
        parts.append('set -- "$A1" "$A2"; ' + tlpconf.INSTALL_SNIPPET)
    if fan_key:
        f = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False)
        f.write(fanctl.make_conf(fan_key))
        f.close()
        os.chmod(f.name, 0o644)
        files.append(f.name)
        args.append(f.name)
        n = len(args)
        parts.append('set -- "$A%d"; ' % n + fanctl.APPLY_SNIPPET)
    pre = "; ".join('A%d="$%d"' % (i + 1, i + 1) for i in range(len(args)))
    script = pre + "; " + "; ".join("(%s)" % p for p in parts) if parts else "true"
    return ["pkexec", "sh", "-c", script, "sh"] + args, files


def apply(name):
    """Profil anwenden. -> (ok, fehlertext)"""
    tlp, fan = PROFILES[name]
    over = tlpconf.merged_overrides(tlp)
    fan = fan if fanctl.ready() else None
    argv, files = build_script(over, fan)
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=180)
        ok = r.returncode == 0
        if ok:
            save_state(profile=name)
        return ok, r.stderr or "Cancelled."
    except Exception as e:
        return False, str(e)
    finally:
        for f in files:
            try:
                os.unlink(f)
            except OSError:
                pass
