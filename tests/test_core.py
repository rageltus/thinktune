"""Tests fuer die Logik ohne GTK. Start: python3 -m unittest discover -s tests"""
import ast, glob, json, os, subprocess, sys, tempfile, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from thinktune import tlpconf, sysinfo, fanctl, history, sleeplog, backupcfg, profiles, autostart  # noqa: E402
from thinktune.strings import TABLE  # noqa: E402


def src(path):
    with open(path) as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


class FakeBattery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = sysinfo.PS
        sysinfo.PS = self.tmp.name
        b = os.path.join(self.tmp.name, "BAT1")
        for k, v in {"energy_full": "27400000", "energy_full_design": "42000000", "energy_now": "20000000",
                     "power_now": "7000000", "cycle_count": "312", "status": "Discharging",
                     "capacity": "73"}.items():
            write(os.path.join(b, k), v)
        write(os.path.join(self.tmp.name, "AC", "type"), "Mains")
        write(os.path.join(self.tmp.name, "AC", "online"), "0")

    def tearDown(self):
        sysinfo.PS = self.old
        self.tmp.cleanup()


class TestSysinfo(FakeBattery):
    def test_battery(self):
        self.assertEqual(sysinfo.battery_name(), "BAT1")
        self.assertAlmostEqual(sysinfo.wh("BAT1", "full"), 27.4)
        self.assertAlmostEqual(sysinfo.wh("BAT1", "design"), 42.0)
        self.assertAlmostEqual(sysinfo.watts("BAT1"), 7.0)
        self.assertIs(sysinfo.on_ac(), False)

    def test_charge_units(self):
        b = os.path.join(self.tmp.name, "BAT1")
        for k in ("energy_full", "energy_full_design"):
            os.remove(os.path.join(b, k))
        write(os.path.join(b, "charge_full"), "2400000")
        write(os.path.join(b, "charge_full_design"), "3685000")
        write(os.path.join(b, "voltage_min_design"), "11400000")
        self.assertAlmostEqual(sysinfo.wh("BAT1", "design"), 42.009, places=2)

    def test_hours(self):
        self.assertEqual(sysinfo.hours(27.4 / 7), "3:55 h")
        self.assertEqual(sysinfo.hours(6.0), "6:00 h")
        self.assertEqual(sysinfo.hours(1.999), "2:00 h")
        self.assertEqual(sysinfo.hours(0), "-")

    def test_verdict(self):
        self.assertEqual(sysinfo.verdict(27.4, 42, 312)[0], "worn")
        self.assertEqual(sysinfo.verdict(41.5, 42, 3)[0], "new")
        self.assertEqual(sysinfo.verdict(36, 42, 100)[0], "good")
        self.assertEqual(sysinfo.verdict(15, 42, 900)[0], "bad")
        self.assertEqual(sysinfo.verdict(None, 42, 1), (None, None))

    def test_cpu_percent(self):
        self.assertAlmostEqual(sysinfo.cpu_percent((100, 1000), (150, 1100)), 50.0)
        self.assertEqual(sysinfo.cpu_percent((1, 1), (1, 1)), 0.0)


class TestHistory(FakeBattery):
    def test_record_once_per_day(self):
        p = os.path.join(self.tmp.name, "h.csv")
        self.assertTrue(history.record(p, "2026-01-01", "BAT1"))
        self.assertFalse(history.record(p, "2026-01-01", "BAT1"))
        write(os.path.join(self.tmp.name, "BAT1", "energy_full"), "26400000")
        self.assertTrue(history.record(p, "2026-03-02", "BAT1"))
        rows = history.load(p)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["cycles"], 312)
        lm = history.loss_per_month(rows)
        self.assertAlmostEqual(lm, (100 * 1.0 / 42) * 30 / 60, places=2)


class TestTlpconf(unittest.TestCase):
    def test_unquote(self):
        self.assertEqual(tlpconf.unquote('"a b" # c'), "a b")
        self.assertEqual(tlpconf.unquote("on  # x"), "on")

    def test_read_active(self):
        with tempfile.NamedTemporaryFile("w", suffix=".conf", delete=False) as f:
            f.write('#CPU_BOOST_ON_AC=1\nCPU_BOOST_ON_BAT=0\nWIFI_PWR_ON_BAT="on"\n')
        try:
            self.assertEqual(tlpconf.read_active(f.name), {"CPU_BOOST_ON_BAT": "0", "WIFI_PWR_ON_BAT": "on"})
        finally:
            os.unlink(f.name)

    def test_render(self):
        txt = tlpconf.render_overrides({"A_B": "1"}, "/etc/tlp.d/x.conf")
        self.assertIn('A_B="1"', txt)
        self.assertTrue(txt.startswith("# Managed by ThinkTune"))


class TestFan(unittest.TestCase):
    def test_profiles_monotonic(self):
        for key, lv in fanctl.PROFILES.items():
            levels = [l for l, _a, _b in lv]
            self.assertEqual(levels, sorted(levels), key)
            self.assertEqual(levels[-1], 7, key)
            for (_l, lo, hi), (_l2, lo2, hi2) in zip(lv, lv[1:]):
                self.assertLess(lo2, hi, "hysteresis overlap " + key)
                self.assertLess(hi, hi2, key)
            self.assertLessEqual(lv[-1][1], 84, "full speed too late " + key)

    def test_conf(self):
        c = fanctl.make_conf("balanced")
        self.assertIn("tpacpi: /proc/acpi/ibm/fan", c)
        self.assertIn("  - [7, 76, 32767]", c)



class TestMem(unittest.TestCase):
    def test_mem(self):
        with tempfile.TemporaryDirectory() as d:
            old = sysinfo.PROC
            sysinfo.PROC = d
            try:
                self.assertEqual(sysinfo.mem(), {})
                with open(os.path.join(d, "meminfo"), "w") as f:
                    f.write("MemTotal:  8388608 kB\nMemFree: 1 kB\nMemAvailable: 6291456 kB\n"
                            "SwapTotal: 2097152 kB\nSwapFree: 1572864 kB\n")
                m = sysinfo.mem()
                self.assertAlmostEqual(m["total"], 8.0)
                self.assertAlmostEqual(m["used"], 2.0)
                self.assertAlmostEqual(m["percent"], 25.0)
                self.assertAlmostEqual(m["swap_used"], 0.5)
                self.assertAlmostEqual(m["swap_percent"], 25.0)
                with open(os.path.join(d, "meminfo"), "w") as f:
                    f.write("MemTotal: 1048576 kB\nMemAvailable: 524288 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n")
                self.assertIsNone(sysinfo.mem()["swap_percent"])
            finally:
                sysinfo.PROC = old


class TestPanelValues(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.old = (sysinfo.PROC, sysinfo.HWMON, sysinfo.BACKLIGHT)
        sysinfo.PROC, sysinfo.HWMON, sysinfo.BACKLIGHT = self.d, self.d + "/hwmon", self.d + "/bl"

    def tearDown(self):
        sysinfo.PROC, sysinfo.HWMON, sysinfo.BACKLIGHT = self.old
        import shutil
        shutil.rmtree(self.d)

    def w(self, rel, text):
        p = os.path.join(self.d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)

    def test_missing_is_none(self):
        for fn in (sysinfo.disk_temp, sysinfo.net_bytes, sysinfo.wifi_quality, sysinfo.loadavg,
                   sysinfo.brightness):
            self.assertIsNone(fn(), fn.__name__)

    def test_values(self):
        self.w("net/dev", "h1\nh2\n    lo: 500 1 0 0 0 0 0 0 500 1 0 0 0 0 0 0\n"
                          "  wlp3s0: 1000 9 0 0 0 0 0 0 200 3 0 0 0 0 0 0\n"
                          "enp0s31f6: 24 1 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n")
        self.assertEqual(sysinfo.net_bytes(), (1024, 200))
        self.assertEqual(sysinfo.net_rate((0, 0), (1024, 200), 2), (512, 100))
        self.assertIsNone(sysinfo.net_rate(None, (1, 1), 2))
        self.w("net/wireless", "h1\nh2\nwlp3s0: 0000   53.  -57.  -256 0 0 0 0 468 0\n")
        self.assertAlmostEqual(sysinfo.wifi_quality(), 100 * 53 / 70)
        self.w("loadavg", "4.08 3.03 2.00 1/991 13839\n")
        self.assertEqual(sysinfo.loadavg(), 4.08)
        self.w("bl/intel_backlight/brightness", "468\n")
        self.w("bl/intel_backlight/max_brightness", "852\n")
        self.assertAlmostEqual(sysinfo.brightness(), 100 * 468 / 852)
        self.w("hwmon/hwmon0/name", "coretemp\n")
        self.w("hwmon/hwmon1/name", "nvme\n")
        self.w("hwmon/hwmon1/temp1_input", "38850\n")
        self.assertAlmostEqual(sysinfo.disk_temp(), 38.85)
        self.assertTrue(0 <= sysinfo.root_usage() <= 100)


class TestFanBoost(unittest.TestCase):
    """Luefter kurz hochdrehen: Stufe + Dauer waehlbar, Watchdog als Sicherheitsnetz."""

    def test_argv_validates(self):
        from thinktune import fanctl
        a = fanctl.boost_argv(60, "5", fan="/f", state="/s")
        self.assertEqual(a[:3], ["pkexec", "sh", "-c"])
        self.assertEqual(a[4:], ["sh", "60", "5", "/f", "/s"])
        self.assertIs(a[3], fanctl.BOOST_SNIPPET)          # Werte nie im Befehl, nur als Argumente
        fanctl.boost_argv(600, "full-speed")
        for bad in [(29, "5"), (601, "5"), ("60", "5"), (True, "5"), (60, "8"), (60, "0"), (60, "auto"),
                    (60, "5; reboot")]:
            with self.assertRaises(ValueError):
                fanctl.boost_argv(*bad)

    def test_durations_and_levels(self):
        from thinktune import fanctl
        self.assertTrue(all(fanctl.BOOST_MIN <= d <= fanctl.BOOST_MAX for d in fanctl.BOOST_DURATIONS))
        self.assertIn(60, fanctl.BOOST_DURATIONS)
        self.assertIn(120, fanctl.BOOST_DURATIONS)
        self.assertEqual(fanctl.BOOST_LEVELS[-1], "full-speed")

    def _env(self, d, active):
        stub = os.path.join(d, "systemctl")
        with open(stub, "w") as f:
            f.write('#!/bin/sh\necho "$*" >> "%s/sc.log"\n[ "$1" = is-active ] && exit %d\nexit 0\n'
                    % (d, 0 if active else 3))
        os.chmod(stub, 0o755)
        return dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"])

    def _wait_gone(self, path, limit=10):
        t = time.time()
        while os.path.exists(path) and time.time() - t < limit:
            time.sleep(0.1)

    def test_snippet_runs_and_returns_to_auto(self):
        from thinktune import fanctl
        with tempfile.TemporaryDirectory() as d:
            fan, st = os.path.join(d, "fan"), os.path.join(d, "boost")
            open(fan, "w").close()
            env = self._env(d, active=True)
            r = subprocess.run(["sh", "-c", fanctl.BOOST_SNIPPET, "sh", "4", "4", fan, st], env=env, timeout=10)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(open(fan).read().strip(), "level 4")
            with open(st) as f:                                 # unabhaengig von der Uhr (CI kann langsam sein)
                end, lv, tf = f.read().split()
            self.assertEqual((lv, tf), ("4", "1"))
            b = fanctl.boost_state(st, now=int(end) - 3)
            self.assertEqual(b, {"remaining": 3, "level": "4"})
            self._wait_gone(st, limit=30)
            time.sleep(0.3)
            self.assertFalse(os.path.exists(st))
            self.assertEqual(open(fan).read().strip(), "watchdog 0")
            log = open(os.path.join(d, "sc.log")).read().split("\n")
            self.assertIn("stop thinkfan", log)
            self.assertIn("start thinkfan", log)          # thinkfan lief vorher -> wieder an

    def test_snippet_rejects_bad_values(self):
        from thinktune import fanctl
        with tempfile.TemporaryDirectory() as d:
            fan, st = os.path.join(d, "fan"), os.path.join(d, "boost")
            open(fan, "w").close()
            env = self._env(d, active=False)
            for sec, lev in [("abc", "4"), ("0", "4"), ("601", "4"), ("5", "9"), ("5", "4;x")]:
                r = subprocess.run(["sh", "-c", fanctl.BOOST_SNIPPET, "sh", sec, lev, fan, st], env=env, timeout=10)
                self.assertEqual(r.returncode, 2, (sec, lev))
            self.assertEqual(open(fan).read(), "")

    def test_stop_snippet(self):
        from thinktune import fanctl
        with tempfile.TemporaryDirectory() as d:
            fan, st = os.path.join(d, "fan"), os.path.join(d, "boost")
            open(fan, "w").close()
            env = self._env(d, active=False)
            subprocess.run(["sh", "-c", fanctl.BOOST_SNIPPET, "sh", "60", "full-speed", fan, st], env=env, timeout=10)
            self.assertEqual(open(fan).read().strip(), "level full-speed")
            a = fanctl.boost_stop_argv(fan=fan, state=st)
            r = subprocess.run(a[1:], env=env, timeout=10)    # ohne pkexec
            self.assertEqual(r.returncode, 0)
            self.assertFalse(os.path.exists(st))
            self.assertEqual(open(fan).read().strip(), "watchdog 0")
            self.assertNotIn("start thinkfan", open(os.path.join(d, "sc.log")).read())
            subprocess.run(["pkill", "-f", st])               # Schleife endet sonst erst nach bis zu 30 s

    def test_boost_state(self):
        from thinktune import fanctl
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "b")
            self.assertIsNone(fanctl.boost_state(p))
            with open(p, "w") as f:
                f.write("1000 6 0\n")
            self.assertEqual(fanctl.boost_state(p, now=900), {"remaining": 100, "level": "6"})
            self.assertIsNone(fanctl.boost_state(p, now=1000))
            with open(p, "w") as f:
                f.write("kaputt\n")
            self.assertIsNone(fanctl.boost_state(p, now=900))


class TestProfiles(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(sorted(profiles.ORDER), sorted(profiles.PROFILES))
        for k, (tlp, fan) in profiles.PROFILES.items():
            self.assertTrue(fan is None or fan in fanctl.PROFILES, k)
            for name in tlp:
                self.assertRegex(name, r"^[A-Z][A-Z0-9_]*$")

    def test_script_single_prompt(self):
        argv, files = profiles.build_script({"CPU_BOOST_ON_AC": "0"}, "quiet")
        try:
            self.assertEqual(argv[:3], ["pkexec", "sh", "-c"])
            self.assertEqual(argv.count("pkexec"), 1)
            self.assertEqual(len(files), 2)
            self.assertIn("thinkfan", argv[3])
            self.assertIn("tlp start", argv[3])
        finally:
            for f in files:
                os.unlink(f)


class TestSleeplog(unittest.TestCase):
    def test_parse(self):
        log = ("1000 pre suspend 30000000 uWh Discharging\n"
               "1000+ garbage\n"
               "37000 post suspend 29100000 uWh Discharging\n"
               "40000 pre suspend 29000000 uAh Discharging\n"
               "41000 post suspend 28900000 uAh Discharging\n")
        r = sleeplog.parse(log)
        self.assertEqual(len(r), 2)
        self.assertAlmostEqual(r[0]["used_wh"], 0.9)
        self.assertAlmostEqual(r[0]["rate_w"], 0.09)
        self.assertIsNone(r[1]["used_wh"])

    def test_mem_sleep(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("s2idle [deep]\n")
        try:
            self.assertEqual(sleeplog.sleep_mode(f.name), ("deep", ["s2idle", "deep"]))
        finally:
            os.unlink(f.name)

    def test_hook_has_date_format(self):
        self.assertIn("date +%s", sleeplog.HOOK_SCRIPT)


class TestBackup(unittest.TestCase):
    def test_remap(self):
        r = backupcfg.remap_battery({"STOP_CHARGE_THRESH_BAT0": "80", "X": "1"}, "BAT1")
        self.assertEqual(r, {"STOP_CHARGE_THRESH_BAT1": "80", "X": "1"})

    def test_validate(self):
        backupcfg.validate({"app": "ThinkTune", "tlp": {"CPU_BOOST_ON_AC": "1"}})
        for bad in ({"app": "x"}, {"app": "ThinkTune", "tlp": {"A": '1"; rm -rf /'}},
                    {"app": "ThinkTune", "tlp": {"a b": "1"}}, {"app": "ThinkTune", "tlp": []}):
            with self.assertRaises(ValueError):
                backupcfg.validate(bad)


class TestI18n(unittest.TestCase):
    def test_all_keys_translated(self):
        missing = []
        for f in glob.glob(os.path.join(ROOT, "thinktune", "*.py")):
            for n in ast.walk(ast.parse(src(f))):
                if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_" and n.args
                        and isinstance(n.args[0], ast.Constant) and n.args[0].value not in TABLE):
                    missing.append((os.path.basename(f), n.args[0].value[:40]))
        self.assertEqual(missing, [])

    def test_no_shadowed_underscore(self):
        bad = []
        for f in glob.glob(os.path.join(ROOT, "thinktune", "*.py")):
            for n in ast.walk(ast.parse(src(f))):
                if isinstance(n, (ast.FunctionDef, ast.Lambda)):
                    a = n.args
                    names = [x.arg for x in a.args + a.kwonlyargs] + ([a.vararg.arg] if a.vararg else [])
                    if "_" in names:
                        bad.append((os.path.basename(f), n.lineno))
        self.assertEqual(bad, [])

    def test_T_two_args(self):
        for f in glob.glob(os.path.join(ROOT, "thinktune", "*.py")):
            for n in ast.walk(ast.parse(src(f))):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "T":
                    if not any(isinstance(a, ast.Starred) for a in n.args):
                        self.assertEqual(len(n.args), 2, "%s:%d" % (f, n.lineno))


class TestCompile(unittest.TestCase):
    def test_compile_all(self):
        import py_compile
        for f in glob.glob(os.path.join(ROOT, "thinktune", "*.py")):
            py_compile.compile(f, doraise=True)


class TestAutostart(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = (autostart.TRAY_DESKTOP, autostart.SYSTEM_DESKTOP, autostart.LOCK, autostart._held)
        autostart.TRAY_DESKTOP = os.path.join(self.tmp.name, "autostart", "thinktune-tray.desktop")
        autostart.SYSTEM_DESKTOP = os.path.join(self.tmp.name, "xdg", "thinktune-tray.desktop")
        autostart.LOCK = os.path.join(self.tmp.name, "run", "tray.lock")
        autostart._held = None

    def tearDown(self):
        if autostart._held:
            autostart._held.close()
        autostart.TRAY_DESKTOP, autostart.SYSTEM_DESKTOP, autostart.LOCK, autostart._held = self.old
        self.tmp.cleanup()

    def test_toggle(self):
        self.assertFalse(autostart.tray_enabled())
        autostart.set_tray_autostart(True, "/x/thinktune")
        self.assertTrue(autostart.tray_enabled())
        self.assertIn("Exec=/x/thinktune --tray", src(autostart.TRAY_DESKTOP))
        autostart.set_tray_autostart(False, "/x/thinktune")
        self.assertFalse(autostart.tray_enabled())
        self.assertTrue(os.path.exists(autostart.TRAY_DESKTOP))    # bleibt als Abschaltung bestehen

    def test_user_overrides_system(self):
        write(autostart.SYSTEM_DESKTOP, autostart.desktop_text("/usr/bin/thinktune"))
        self.assertTrue(autostart.tray_enabled())
        autostart.set_tray_autostart(False, "/x/thinktune")
        self.assertFalse(autostart.tray_enabled())

    def test_single_instance(self):
        self.assertFalse(autostart.tray_running())
        self.assertTrue(autostart.acquire())
        self.assertTrue(autostart.tray_running())
        held, autostart._held = autostart._held, None
        self.assertTrue(autostart.tray_running())         # Lock von "anderem Prozess" gehalten
        self.assertFalse(autostart.acquire())
        held.close()
        self.assertFalse(autostart.tray_running())


class TestTrackpointWatch(unittest.TestCase):
    """Touchpad-Aenderung darf den TrackPoint nicht zuruecksetzen: watch() wendet danach erneut an.
    Laeuft in eigenem Prozess mit GSETTINGS_BACKEND=memory – echte Einstellungen bleiben unberuehrt."""
    CODE = r"""
import sys; sys.path.insert(0, sys.argv[1])
from gi.repository import Gio, GLib
from thinktune import trackpoint as tp
src = Gio.SettingsSchemaSource.get_default()
names = [n for n in tp.WATCH_SCHEMAS if src and src.lookup(n, True) and n.endswith("touchpad")]
if not names:
    print("SKIP"); sys.exit(0)
calls = []
tp.apply = lambda c: calls.append(c) or True
tp.DELAY_MS = 50
tp.watch()
s = Gio.Settings.new(names[0])
loop = GLib.MainLoop()
GLib.idle_add(lambda: s.set_double("speed", 0.5 if s.get_double("speed") != 0.5 else 0.1) and False)
GLib.idle_add(lambda: s.set_double("speed", 0.3) and False)        # zweite Aenderung: nur ein Aufruf
GLib.timeout_add(600, loop.quit)
loop.run()
print(len(calls))
"""

    def test_reapply_after_touchpad_change(self):
        import subprocess
        try:
            import gi  # noqa: F401
        except ImportError:
            self.skipTest("PyGObject fehlt")
        env = dict(os.environ, GSETTINGS_BACKEND="memory")
        out = subprocess.run([sys.executable, "-c", self.CODE, ROOT], capture_output=True, text=True,
                             env=env, timeout=30).stdout.strip()
        if out == "SKIP":
            self.skipTest("kein Touchpad-Schema installiert")
        self.assertEqual(out, "1")



class TestInstallKeepsData(unittest.TestCase):
    """install.sh/uninstall.sh duerfen nur den Programmordner loeschen, nie Nutzerdaten in ~/.local/share/thinktune."""

    def run_script(self, name, home):
        import subprocess
        env = dict(os.environ, HOME=home, THINKTUNE_LANG="en", DISPLAY="", WAYLAND_DISPLAY="", THINKTUNE_TEST="1")
        return subprocess.run(["bash", os.path.join(ROOT, name)], env=env, capture_output=True, text=True,
                              timeout=60)

    def test_install_and_uninstall_keep_user_data(self):
        with tempfile.TemporaryDirectory() as home:
            data = os.path.join(home, ".local", "share", "thinktune")
            write(os.path.join(data, "battery-history.csv"), "date,full\n")
            write(os.path.join(data, "thermal", "before-long.csv"), "ts\n1\n")
            r = self.run_script("install.sh", home)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue(os.path.exists(os.path.join(data, "thinktune", "thermal.py")))
            self.assertTrue(os.path.exists(os.path.join(data, "battery-history.csv")))
            self.assertTrue(os.path.exists(os.path.join(data, "thermal", "before-long.csv")))
            self.run_script("uninstall.sh", home)
            self.assertFalse(os.path.exists(os.path.join(data, "thinktune")))
            self.assertFalse(os.path.exists(os.path.join(home, ".local", "bin", "thinktune-thermal")))
            self.assertTrue(os.path.exists(os.path.join(data, "battery-history.csv")))
            self.assertTrue(os.path.exists(os.path.join(data, "thermal", "before-long.csv")))


if __name__ == "__main__":
    unittest.main()
