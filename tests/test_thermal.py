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


if __name__ == "__main__":
    unittest.main()
