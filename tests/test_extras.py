"""Tests: Akku-Prognose, SSD-Zustand, Kamera/Mikrofon, Reise-Modus, Boost-Vorgaben (ohne GTK)."""
import datetime, json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from thinktune import history, smart, privacy, charge, fanctl  # noqa: E402


def rows(days, start=80.0, per_day=-0.05, design=42.0):
    d0 = datetime.date(2026, 1, 1)
    return [{"date": (d0 + datetime.timedelta(days=i)).isoformat(), "full_wh": design * (start + per_day * i) / 100,
             "design_wh": design, "cycles": None} for i in days]


class TestForecast(unittest.TestCase):
    def test_short(self):
        self.assertEqual(history.forecast([])["status"], "short")
        self.assertEqual(history.forecast(rows(range(5)))["status"], "short")

    def test_linear(self):
        f = history.forecast(rows(range(0, 61, 3)))        # 80 % -> -1,5 Punkte/Monat
        self.assertEqual(f["status"], "ok")
        self.assertAlmostEqual(f["per_month"], 1.5, places=3)
        self.assertEqual(f["days_left"], 540)              # (77 - 50) / 0.05
        self.assertEqual(f["date"], (datetime.date(2026, 3, 2) + datetime.timedelta(days=540)).isoformat())

    def test_stable_and_below(self):
        self.assertEqual(history.forecast(rows(range(0, 30), per_day=0))["status"], "stable")
        self.assertEqual(history.forecast(rows(range(0, 30), start=45))["status"], "below")


SATA = {"model_name": "SanDisk SD8TN8U256G1001", "smart_status": {"passed": True},
        "power_on_time": {"hours": 12034}, "temperature": {"current": 34},
        "ata_smart_attributes": {"table": [
            {"id": 5, "name": "Reallocated_Sector_Ct", "value": 100, "raw": {"value": 0}},
            {"id": 230, "name": "Perc_Write/Erase_Count", "value": 91, "raw": {"value": 1234}},
            {"id": 241, "name": "Total_Writes_GiB", "value": 253, "raw": {"value": 9313}},
            {"id": 197, "name": "Current_Pending_Sector", "value": 100, "raw": {"value": 0}},
            {"id": 192, "name": "Power-Off_Retract_Count", "value": 100, "raw": {"value": 51}}]}}
NVME = {"model_name": "X NVMe", "smart_status": {"passed": True},
        "nvme_smart_health_information_log": {"percentage_used": 85, "media_errors": 0, "unsafe_shutdowns": 9,
                                               "available_spare": 100, "available_spare_threshold": 10,
                                               "data_units_written": 2000000}}


class TestSmart(unittest.TestCase):
    def test_argv(self):
        self.assertEqual(smart.argv("/dev/sda")[-1], "/dev/sda")
        for bad in ("sda", "/dev/sda; reboot", "/dev/$(x)"):
            with self.assertRaises(ValueError):
                smart.argv(bad)

    def test_sata(self):
        s = smart.parse(json.dumps(SATA))
        self.assertEqual(s["wear_used"], 9)
        self.assertEqual(s["hours"], 12034)
        self.assertAlmostEqual(s["written_tb"], 9313 * 2 ** 30 / 1e12)
        self.assertEqual(s["unsafe"], 51)
        self.assertEqual(smart.verdict(s), ("good", []))
        self.assertIn("12034 h", smart.summary_text(s))

    def test_nvme_and_bad(self):
        s = smart.parse(json.dumps(NVME))
        self.assertAlmostEqual(s["written_tb"], 1.024)
        self.assertEqual(smart.verdict(s)[0], "watch")
        bad = dict(SATA, smart_status={"passed": False})
        self.assertEqual(smart.verdict(smart.parse(json.dumps(bad)))[0], "bad")

    def test_garbage(self):
        self.assertIsNone(smart.parse("kein json"))
        self.assertEqual(smart.verdict(None), (None, []))
        self.assertTrue(smart.summary_text(None))
        self.assertEqual(smart.verdict(smart.parse("{}"))[0], None)


PACTL = '''Source Output #117
\tDriver: PipeWire
\tSource: 52
\tProperties:
\t\tapplication.name = "Firefox"
\t\tapplication.process.id = "4242"
\t\tmedia.class = "Stream/Input/Audio"
Source Output #118
\tSource: 53
\tProperties:
\t\tapplication.name = "Lautstaerke"
\t\tstream.capture.sink = "true"
\t\tmedia.class = "Stream/Input/Audio"
Source Output #119
\tSource: alsa_output.pci.analog-stereo.monitor
\tProperties:
\t\tapplication.name = "Meter"
'''


class TestPrivacy(unittest.TestCase):
    def test_parse_pactl(self):
        self.assertEqual(privacy.parse_pactl(PACTL), [(4242, "Firefox")])
        self.assertEqual(privacy.parse_pactl(""), [])

    def test_alsa_status(self):
        self.assertEqual(privacy.parse_alsa_status("state: RUNNING\nowner_pid   : 77\n"), 77)
        self.assertIsNone(privacy.parse_alsa_status("closed\n"))

    def test_camera_users(self):
        with tempfile.TemporaryDirectory() as d:
            old = privacy.PROC
            privacy.PROC = d
            try:
                for pid, target, name in ((10, "/dev/video0", "cheese"), (11, "/dev/null", "bash")):
                    os.makedirs(os.path.join(d, str(pid), "fd"))
                    os.symlink(target, os.path.join(d, str(pid), "fd", "3"))
                    with open(os.path.join(d, str(pid), "comm"), "w") as f:
                        f.write(name + "\n")
                self.assertEqual(privacy.camera_users(), [(10, "cheese")])
            finally:
                privacy.PROC = old

    def test_changes(self):
        self.assertEqual(privacy.changes([(1, "a")], [(1, "a"), (2, "b"), (3, "b")]), ["b"])
        self.assertEqual(privacy.names([(1, "a"), (2, "a")]), ["a"])


class TestChargeAndBoostPrefs(unittest.TestCase):
    def test_travel(self):
        self.assertTrue(charge.travel_active("BAT1", configured=80, end=100))
        self.assertFalse(charge.travel_active("BAT1", configured=80, end=80))
        self.assertFalse(charge.travel_active("BAT1", configured=100, end=100))
        self.assertEqual(charge.full_argv("BAT1"), ["pkexec", "tlp", "fullcharge", "BAT1"])
        self.assertEqual(charge.restore_argv("BAT1"), ["pkexec", "tlp", "setcharge", "BAT1"])

    def test_boost_prefs(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x", "boost.json")
            self.assertEqual(fanctl.load_boost_prefs(p), ("5", 60))
            fanctl.save_boost_prefs("full-speed", 120, p)
            self.assertEqual(fanctl.load_boost_prefs(p), ("full-speed", 120))
            with open(p, "w") as f:
                json.dump({"level": "9", "seconds": 60}, f)
            self.assertEqual(fanctl.load_boost_prefs(p), ("5", 60))


if __name__ == "__main__":
    unittest.main()
