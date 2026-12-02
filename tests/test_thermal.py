"""Tests fuer den Temperaturvergleich (thermal.py, thermal_draw.py, thermal_cli.py) – ohne GTK."""
import os, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from thinktune import thermal, sysinfo  # noqa: E402


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


class ThermalCase(unittest.TestCase):
    """Fixture: eigener Datenordner, Fake-CPU-Baum (2 CPUs), feste Sensorwerte."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = {"DIR": thermal.DIR, "CPU": thermal.CPU}
        thermal.DIR = os.path.join(self.tmp.name, "thermal")
        thermal.CPU = os.path.join(self.tmp.name, "cpu")
        for i, (khz, core) in enumerate([(2000000, 30), (2400000, 40)]):
            c = os.path.join(thermal.CPU, "cpu%d" % i)
            write(os.path.join(c, "cpufreq", "scaling_cur_freq"), str(khz))
            write(os.path.join(c, "thermal_throttle", "core_throttle_total_time_ms"), str(core))
            write(os.path.join(c, "thermal_throttle", "package_throttle_total_time_ms"), "5")
        self.orig = {k: getattr(sysinfo, k) for k in ("cpu_temp", "fan_rpm", "cpu_times", "on_ac")}
        self.jiffies = [0]
        sysinfo.cpu_temp = lambda: 47.0
        sysinfo.fan_rpm = lambda: 2100.0
        sysinfo.on_ac = lambda: True

        def times():
            self.jiffies[0] += 100
            return (self.jiffies[0] // 4, self.jiffies[0])      # 25 % Last
        sysinfo.cpu_times = times

    def tearDown(self):
        for k, v in self.orig.items():
            setattr(sysinfo, k, v)
        thermal.DIR, thermal.CPU = self.saved["DIR"], self.saved["CPU"]
        self.tmp.cleanup()


class TestStateAndRecorder(ThermalCase):
    def test_state_start_stop(self):
        st = thermal.start_phase("before", days=3, note="x", now=1000)
        self.assertEqual(st["until"], 1000 + 3 * 86400)
        self.assertEqual(thermal.load_state()["phase"], "before")
        self.assertEqual(thermal.load_state()["until"], 1000 + 3 * 86400)
        st = thermal.stop_phase()
        self.assertIsNone(st["phase"])
        self.assertEqual(thermal.load_state()["note"], "x")

    def test_start_rejects_bad_phase(self):
        with self.assertRaises(ValueError):
            thermal.start_phase("during")

    def test_tick_writes_row(self):
        t0 = 100000
        thermal.start_phase("before", now=t0)
        r = thermal.Recorder()
        self.assertFalse(r.tick(now=t0))
        self.assertTrue(r.tick(now=t0 + 15))
        rows = thermal.read_rows("before", "long")
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(set(thermal.FIELDS) - set(row), set())
        self.assertEqual(row["throttle_ms"], 30 + 40 + 5)
        self.assertEqual(row["temp_c"], 47.0)
        self.assertEqual(row["mhz"], 2200.0)
        self.assertAlmostEqual(row["load_pct"], 25.0)
        self.assertEqual(row["ac"], 1)
        self.assertEqual(row["ts"], t0 + 15)

    def test_tick_gap_discards(self):
        t0 = 100000
        thermal.start_phase("before", now=t0)
        r = thermal.Recorder()
        r.tick(now=t0)
        r.tick(now=t0 + 15)
        self.assertFalse(r.tick(now=t0 + 15 + 3600))
        self.assertEqual(len(thermal.read_rows("before", "long")), 1)
        self.assertTrue(r.tick(now=t0 + 15 + 3600 + 15))
        self.assertEqual(len(thermal.read_rows("before", "long")), 2)

    def test_tick_auto_stop(self):
        t0 = 100000
        thermal.start_phase("after", days=1, now=t0)
        r = thermal.Recorder()
        r.tick(now=t0 + 86400 - 15)
        self.assertFalse(r.tick(now=t0 + 86400 + 1))
        self.assertIsNone(thermal.load_state()["phase"])

    def test_tick_no_phase(self):
        r = thermal.Recorder()
        self.assertFalse(r.tick(now=1000))
        self.assertFalse(r.tick(now=1015))
        self.assertFalse(os.path.exists(thermal.path("before", "long")))

    def test_new_comparison_archives(self):
        thermal.start_phase("before", now=1000)
        thermal.append("before", "long", {"ts": 1, "temp_c": 40})
        thermal.append("after", "test", {"ts": 2, "temp_c": 50})
        write(os.path.join(thermal.DIR, "report-2026-12-01.txt"), "x")
        now = 1764633600            # 2025-12-02 00:00 UTC
        day = __import__("time").strftime("%Y-%m-%d", __import__("time").localtime(now))
        arch = thermal.new_comparison(now=now)
        self.assertEqual(arch, os.path.join(thermal.DIR, "archive", day))
        self.assertTrue(os.path.exists(os.path.join(arch, "before-long.csv")))
        self.assertTrue(os.path.exists(os.path.join(arch, "state.json")))
        self.assertTrue(os.path.exists(os.path.join(arch, "report-2026-12-01.txt")))
        left = [f for f in os.listdir(thermal.DIR) if f != "archive"]
        self.assertEqual(left, [])
        self.assertIsNone(thermal.load_state()["phase"])
        thermal.append("before", "long", {"ts": 3, "temp_c": 41})
        self.assertEqual(thermal.new_comparison(now=now), os.path.join(thermal.DIR, "archive", day + "-2"))
        self.assertIsNone(thermal.new_comparison(now=now))

    def test_read_rows_tolerates_broken_tail(self):
        write(thermal.path("before", "long"),
              ",".join(thermal.FIELDS) + "\n"
              "1000,45.0,2000,5.0,1800,0,1\n"
              "1015,,2000,6.0,1800,0,1\n"
              "1030,46.0,20")
        rows = thermal.read_rows("before", "long")
        self.assertEqual(len(rows), 2)
        self.assertIsNone(rows[1]["temp_c"])
        self.assertEqual(rows[0]["temp_c"], 45.0)



def long_rows(n, temp, load, start=0, step=15, fan=2000.0, throttle=0, ac=1):
    return [{"ts": start + i * step, "temp_c": temp, "fan_rpm": fan, "load_pct": load, "mhz": 1800.0,
             "throttle_ms": throttle, "ac": ac} for i in range(n)]


def fixed_test_rows(idle=45.0, peak=80.0, t0=0):
    rows = []
    for k in range(180):
        rows.append({"ts": t0 + k, "temp_c": idle, "stage": "idle", "mhz": 800.0, "throttle_ms": 0})
    for k in range(600):
        temp = idle + (peak - idle) * min(k, 60) / 60
        rows.append({"ts": t0 + 180 + k, "temp_c": temp, "stage": "load", "mhz": 2500.0, "throttle_ms": k * 10})
    for k in range(300):
        rows.append({"ts": t0 + 780 + k, "temp_c": peak - 35 * k / 300, "stage": "cool", "mhz": 800.0,
                     "throttle_ms": 5990})
    return rows


class TestAnalysis(ThermalCase):
    def tearDown(self):
        from thinktune import i18n
        i18n.LANG = "en"
        super().tearDown()

    def test_buckets_median(self):
        rows = long_rows(10, 40.0, 5) + long_rows(10, 42.0, 5, start=150) + long_rows(10, 44.0, 5, start=300)
        rows += long_rows(5, 60.0, 30, start=450)
        s = thermal.summarize_long(rows)
        self.assertEqual(s["buckets"]["idle"]["temp"], 42.0)
        self.assertEqual(s["buckets"]["idle"]["n"], 30)
        self.assertEqual(s["buckets"]["mid"]["n"], 5)
        self.assertEqual(s["buckets"]["high"]["n"], 0)
        self.assertIsNone(s["buckets"]["high"]["temp"])

    def test_throttle_reset_not_negative(self):
        rows = long_rows(241, 50.0, 20)              # 0 .. 3600 s
        for i, r in enumerate(rows):
            r["throttle_ms"] = 0 if i < 60 else 1000 if i < 120 else 3000 if i < 180 else 500 if i < 200 else 1500
        s = thermal.summarize_long(rows)
        self.assertAlmostEqual(s["hours"], 1.0)
        self.assertAlmostEqual(s["throttle_s_per_h"], 4.5)      # nach Neustart zaehlt der neue Stand (500 ms)

    def test_exclude_test_ranges(self):
        rows = long_rows(40, 45.0, 5)
        s = thermal.summarize_long(rows, exclude=[(0, 15 * 9)])
        self.assertEqual(s["buckets"]["idle"]["n"], 30)

    def test_summarize_test(self):
        s = thermal.summarize_test(fixed_test_rows())
        self.assertEqual(s["idle_temp"], 45.0)
        self.assertEqual(s["load_temp"], 80.0)
        self.assertEqual(s["max_temp"], 80.0)
        self.assertEqual(s["load_mhz"], 2500.0)
        self.assertAlmostEqual(s["throttle_s"], 5.99)
        self.assertEqual(s["cooldown_s"], 258)

    def test_summarize_test_empty(self):
        s = thermal.summarize_test([])
        self.assertIsNone(s["load_temp"])
        self.assertIsNone(s["cooldown_s"])

    def _both(self):
        thermal.set_note("Lüfter gereinigt")
        for ph, t in (("before", 48.0), ("after", 41.0)):
            for r in long_rows(30, t, 5, start=1000):
                thermal.append(ph, "long", r)
            for r in fixed_test_rows(peak=80.0 if ph == "before" else 72.0, t0=5000):
                thermal.append(ph, "test", r)

    def test_report_both_languages(self):
        from thinktune import i18n
        self._both()
        i18n.LANG = "de"
        de = thermal.report_text(thermal.compare())
        self.assertIn("Leerlauf", de)
        self.assertIn("Lüfter gereinigt", de)
        self.assertIn("-7.0", de)
        self.assertIn("-8.0", de)                       # Test: Volllast 80 -> 72
        i18n.LANG = "en"
        en = thermal.report_text(thermal.compare())
        self.assertIn("Idle", en)
        self.assertIn("-7.0", en)

    def test_report_missing_after(self):
        from thinktune import i18n
        for r in long_rows(30, 48.0, 5):
            thermal.append("before", "long", r)
        i18n.LANG = "de"
        self.assertIn("Nachher: noch keine Daten", thermal.report_text(thermal.compare()))
        i18n.LANG = "en"
        self.assertIn("After: no data yet", thermal.report_text(thermal.compare()))

    def test_report_not_enough_data(self):
        from thinktune import i18n
        self._both()
        i18n.LANG = "en"
        self.assertIn("not enough data", thermal.report_text(thermal.compare()))   # mid/high leer

    def test_battery_note(self):
        from thinktune import i18n
        for r in long_rows(30, 48.0, 5, ac=0):
            thermal.append("before", "long", r)
        i18n.LANG = "en"
        self.assertIn("on battery", thermal.report_text(thermal.compare()))



def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:        # Zombie zaehlt als tot
        with open("/proc/%d/stat" % pid) as f:
            return f.read().split(")")[-1].split()[0] != "Z"
    except OSError:
        return False


class TestLoadAndFixedTest(ThermalCase):
    def test_load_children_die(self):
        import time
        procs = thermal.start_load(2)
        self.assertEqual(len(procs), 2)
        self.assertTrue(all(p.is_alive() for p in procs))
        thermal.stop_load(procs)
        time.sleep(0.5)
        self.assertFalse(any(p.is_alive() for p in procs))

    def test_load_child_exits_without_parent(self):
        import subprocess, time
        code = ("import os, sys; sys.path.insert(0, %r)\n"
                "from thinktune import thermal\n"
                "p = thermal.start_load(1)\n"
                "print(p[0].pid, flush=True)\n"
                "os._exit(0)\n" % ROOT)
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=20).stdout
        pid = int(out.split()[0])
        for _i in range(50):
            if not alive(pid):
                break
            time.sleep(0.1)
        self.assertFalse(alive(pid), "load child %d survived its parent" % pid)

    def test_run_test_short(self):
        import multiprocessing
        seen = []
        ok = thermal.run_test("before", stages=[("idle", 1), ("load", 1), ("cool", 1)], interval=0.5,
                              on_row=seen.append, allow_battery=True)
        self.assertTrue(ok)
        rows = thermal.read_rows("before", "test")
        self.assertEqual({r["stage"] for r in rows}, {"idle", "load", "cool"})
        self.assertEqual(len(seen), len(rows))
        self.assertEqual(multiprocessing.active_children(), [])

    def test_run_test_replaces_old_file(self):
        thermal.append("before", "test", {"ts": 1, "temp_c": 99, "stage": "load"})
        thermal.run_test("before", stages=[("idle", 1)], interval=0.5, allow_battery=True)
        self.assertNotIn(99.0, [r["temp_c"] for r in thermal.read_rows("before", "test")])

    def test_run_test_needs_ac(self):
        sysinfo.on_ac = lambda: False
        self.assertFalse(thermal.run_test("after", stages=[("idle", 1)], interval=0.5))
        self.assertFalse(os.path.exists(thermal.path("after", "test")))



class TestDraw(ThermalCase):
    def test_draw_functions_no_crash(self):
        import cairo
        from thinktune import thermal_draw as D
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 400, 200)
        cr = cairo.Context(surf)
        for groups in ([], [("Idle", None, None)], [("Idle", 48.0, 41.0), ("High", 81.0, None)]):
            D.draw_bars(cr, 400, 200, groups)
        for series in ([], [("Before", D.BEFORE, [])], [("Before", D.BEFORE, [(0, 45.0), (60, None), (120, 80.0)]),
                                                       ("After", D.AFTER, [(0, 44.0), (1080, 46.0)])]):
            D.draw_lines(cr, 400, 200, series)

    def test_save_png(self):
        import cairo
        from thinktune import thermal_draw as D
        for r in long_rows(30, 48.0, 5):
            thermal.append("before", "long", r)
        for r in fixed_test_rows():
            thermal.append("before", "test", r)
        out = os.path.join(self.tmp.name, "r.png")
        D.save_png(out, thermal.compare())
        with open(out, "rb") as f:
            self.assertEqual(f.read(4), b"\x89PNG")
        img = cairo.ImageSurface.create_from_png(out)
        self.assertEqual((img.get_width(), img.get_height()), (900, 620))

    def test_test_series(self):
        from thinktune import thermal_draw as D
        for r in fixed_test_rows(t0=5000):
            thermal.append("after", "test", r)
        pts = D.test_series("after")
        self.assertEqual(pts[0], (0, 45.0))
        self.assertEqual(len(pts), 1080)



class TestCliAndLock(ThermalCase):
    def setUp(self):
        super().setUp()
        from thinktune import autostart
        self.old_lock = autostart.LOCK
        autostart.LOCK = os.path.join(self.tmp.name, "run", "thinktune-tray.lock")
        thermal._lock_held = False

    def tearDown(self):
        from thinktune import autostart
        autostart.release("thermal-record")
        autostart.LOCK = self.old_lock
        thermal._lock_held = False
        super().tearDown()

    def run_cli(self, *args):
        import contextlib, io
        from thinktune import thermal_cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                rc = thermal_cli.main(list(args))
            except SystemExit as e:
                rc = e.code
        return rc, out.getvalue()

    def test_cli_start_status_stop(self):
        rc, _o = self.run_cli("start", "before", "--days", "2", "--note", "Lüfter gereinigt")
        self.assertEqual(rc, 0)
        st = thermal.load_state()
        self.assertEqual(st["phase"], "before")
        self.assertEqual(st["until"] - st["started"], 2 * 86400)
        rc, out = self.run_cli("status")
        self.assertEqual(rc, 0)
        self.assertIn("before", out)
        self.assertIn("Lüfter gereinigt", out)
        rc, _o = self.run_cli("stop")
        self.assertEqual(rc, 0)
        self.assertIsNone(thermal.load_state()["phase"])

    def test_cli_days_range(self):
        self.assertEqual(self.run_cli("start", "before", "--days", "0")[0], 2)
        self.assertEqual(self.run_cli("start", "before", "--days", "15")[0], 2)
        self.assertIsNone(thermal.load_state()["phase"])

    def test_cli_report_png(self):
        for r in long_rows(30, 48.0, 5):
            thermal.append("before", "long", r)
        png = os.path.join(self.tmp.name, "f.png")
        rc, out = self.run_cli("report", "--png", png)
        self.assertEqual(rc, 0)
        with open(png, "rb") as f:
            self.assertEqual(f.read(4), b"\x89PNG")
        self.assertIn("48.0", out)

    def test_single_writer(self):
        import subprocess, time
        from thinktune import autostart
        code = ("import sys, time; sys.path.insert(0, %r)\n"
                "from thinktune import autostart\n"
                "autostart.LOCK = %r\n"
                "print(autostart.acquire('thermal-record'), flush=True)\n"
                "time.sleep(5)\n" % (ROOT, autostart.LOCK))
        holder = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(holder.stdout.readline().strip(), "True")
            self.assertTrue(autostart.running("thermal-record"))
            thermal.start_phase("before")
            thermal.tick()
            time.sleep(0.05)
            self.assertFalse(thermal.tick())
            self.assertFalse(os.path.exists(thermal.path("before", "long")))
            rc, _o = self.run_cli("record", "--once")
            self.assertEqual(rc, 1)
        finally:
            holder.kill()
            holder.wait()



class TestReviewFixes(ThermalCase):
    def tearDown(self):
        from thinktune import i18n
        i18n.LANG = "en"
        super().tearDown()

    def test_aborted_test_keeps_old_file(self):
        for r in fixed_test_rows():
            thermal.append("before", "test", r)
        n_old = len(thermal.read_rows("before", "test"))

        def abort(_row):
            raise KeyboardInterrupt
        ok = thermal.run_test("before", stages=[("idle", 2), ("load", 2)], interval=0.5, on_row=abort,
                              allow_battery=True)
        self.assertFalse(ok)
        self.assertEqual(len(thermal.read_rows("before", "test")), n_old)
        self.assertEqual(thermal.read_rows("before", "test-running"), [])
        self.assertFalse(os.path.exists(thermal.path("before", "test-running")))

    def test_running_test_visible_while_running(self):
        seen = []

        def peek(_row):
            seen.append(thermal.last_row("before", "test-running"))
        thermal.run_test("before", stages=[("idle", 1)], interval=0.5, on_row=peek, allow_battery=True)
        self.assertTrue(seen and seen[-1] and seen[-1]["stage"] == "idle")
        self.assertTrue(thermal.read_rows("before", "test"))

    def test_last_row(self):
        self.assertIsNone(thermal.last_row("after", "long"))
        for r in long_rows(500, 44.0, 5):
            thermal.append("after", "long", r)
        self.assertEqual(thermal.last_row("after", "long")["ts"], 499 * 15)

    def test_load_survives_forkserver_default(self):
        import subprocess
        code = ("import multiprocessing, os, sys, time; sys.path.insert(0, %r)\n"
                "multiprocessing.set_start_method('forkserver', force=True)\n"
                "from thinktune import thermal\n"
                "p = thermal.start_load(1)\n"
                "time.sleep(1.5)\n"
                "print(p[0].is_alive(), flush=True)\n"
                "thermal.stop_load(p)\n" % ROOT)
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30).stdout
        self.assertEqual(out.strip(), "True")

    def test_report_mentions_test_on_battery(self):
        from thinktune import i18n
        rows = fixed_test_rows()
        for r in rows[:500]:
            r["ac"] = 0
        for r in rows:
            thermal.append("after", "test", r)
        s = thermal.summarize_test(thermal.read_rows("after", "test"))
        self.assertGreater(s["battery_share"], 0.4)
        i18n.LANG = "en"
        self.assertIn("fixed test partly on battery", thermal.report_text(thermal.compare()))



class TestMinorFixes(ThermalCase):
    def tearDown(self):
        from thinktune import i18n
        i18n.LANG = "en"
        super().tearDown()

    def test_throttle_counts_physical_cores_once(self):
        for i in (0, 1):            # zwei logische CPUs auf demselben Kern (Hyperthreading)
            write(os.path.join(thermal.CPU, "cpu%d" % i, "topology", "core_id"), "0")
            write(os.path.join(thermal.CPU, "cpu%d" % i, "topology", "physical_package_id"), "0")
        self.assertEqual(thermal.throttle_ms(), 30 + 5)

    def test_throttle_missing_is_none(self):
        import shutil
        shutil.rmtree(thermal.CPU)
        self.assertIsNone(thermal.throttle_ms())
        rows = long_rows(30, 45.0, 5, throttle=None)
        self.assertIsNone(thermal.summarize_long(rows)["throttle_s_per_h"])

    def test_load_child_ignores_sigint(self):
        import signal, time
        procs = thermal.start_load(1)
        try:
            time.sleep(0.3)
            os.kill(procs[0].pid, signal.SIGINT)
            time.sleep(0.5)
            self.assertTrue(procs[0].is_alive())     # Strg+C beendet nur den Testprozess, der raeumt auf
        finally:
            thermal.stop_load(procs)

    def test_run_test_stop_callback(self):
        for r in fixed_test_rows():
            thermal.append("after", "test", r)
        n = []
        ok = thermal.run_test("after", stages=[("idle", 3)], interval=0.5, allow_battery=True,
                              on_row=n.append, stop=lambda: len(n) >= 2)
        self.assertFalse(ok)
        self.assertLess(len(n), 4)
        self.assertEqual(len(thermal.read_rows("after", "test")), len(fixed_test_rows()))

    def test_battery_points_not_in_buckets(self):
        from thinktune import i18n
        rows = long_rows(30, 45.0, 5) + long_rows(10, 60.0, 5, start=1000, ac=0)
        s = thermal.summarize_long(rows)
        self.assertEqual(s["buckets"]["idle"]["n"], 30)
        self.assertEqual(s["buckets"]["idle"]["temp"], 45.0)
        for r in rows:
            thermal.append("before", "long", r)
        i18n.LANG = "en"
        self.assertIn("not included", thermal.report_text(thermal.compare()))

    def test_record_error_roundtrip(self):
        old = thermal.ERROR_FILE
        thermal.ERROR_FILE = os.path.join(self.tmp.name, "run", "err")
        try:
            self.assertIsNone(thermal.record_error())
            thermal.set_record_error("No space left on device")
            self.assertIn("No space", thermal.record_error())
            thermal.set_record_error(None)
            self.assertIsNone(thermal.record_error())
        finally:
            thermal.ERROR_FILE = old

    def test_report_base_unique(self):
        now = 1764633600
        a = thermal.report_base(now)
        write(a + ".txt", "x")
        b = thermal.report_base(now)
        self.assertNotEqual(a, b)
        self.assertTrue(b.endswith("-2"))

    def test_cli_localized_phase(self):
        import contextlib, io
        from thinktune import i18n, thermal_cli
        i18n.LANG = "de"
        thermal.start_phase("before")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            thermal_cli.main(["status"])
        self.assertIn("vorher", out.getvalue())
        self.assertNotIn("Aktive Phase: before", out.getvalue())
        help_out = io.StringIO()
        with contextlib.redirect_stdout(help_out):
            try:
                thermal_cli.main(["test", "--help"])
            except SystemExit:
                pass
        self.assertIn("Akku", help_out.getvalue())


if __name__ == "__main__":
    unittest.main()
