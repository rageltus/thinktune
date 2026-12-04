"""Tests fuer die Akku-Restlaufzeit (ohne GTK)."""
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from thinktune import battime as B  # noqa: E402


def feed(est, n, step=5, start=1000, status="Discharging", wh=20.0, w=7.2, dwh=None):
    """n Messpunkte; Energie sinkt passend zur Leistung (oder um dwh je Schritt)."""
    for i in range(n):
        d = dwh if dwh is not None else w * step / 3600
        est.add(start + i * step, status, wh - i * d if status == "Discharging" else wh + i * d, w)


class TestEstimator(unittest.TestCase):
    def test_constant_discharge(self):
        e = B.Estimator()
        feed(e, 61)                                      # 5 min
        r = e.estimate(full=27.0, res=("pct", 2.0))
        self.assertEqual(r["state"], "discharging")
        self.assertEqual(r["basis"], "energy")
        self.assertAlmostEqual(r["watts"], 7.2, places=3)
        usable = (20.0 - 60 * 0.01) - 27.0 * 0.02
        self.assertAlmostEqual(r["seconds"], usable / 7.2 * 3600, delta=1)

    def test_energy_slope_beats_noisy_power(self):
        e = B.Estimator()
        for i in range(61):                              # power_now springt, echter Mittelwert 6 W
            e.add(1000 + i * 5, "Discharging", 20.0 - i * 6 * 5 / 3600, 2.0 if i % 2 else 10.0)
        self.assertAlmostEqual(e.avg_power()[0], 6.0, places=3)

    def test_mean_power_when_little_data(self):
        e = B.Estimator()
        e.add(0, "Discharging", 20.0, 6.0)
        self.assertEqual(e.avg_power(), (6.0, "now"))
        e.add(10, "Discharging", 20.0, 10.0)
        e.add(20, "Discharging", 20.0, 10.0)
        w, basis = e.avg_power()
        self.assertEqual(basis, "mean")
        self.assertAlmostEqual(w, 9.0)                   # Trapez: (8*10 + 10*10)/20

    def test_reset_on_status_change_and_gap(self):
        e = B.Estimator()
        feed(e, 10)
        e.add(1100, "Charging", 15.0, 20.0)
        self.assertEqual(len(e.samples), 1)
        e.add(1100 + B.GAP + 1, "Charging", 15.0, 20.0)  # Standby
        self.assertEqual(len(e.samples), 1)

    def test_window_pruned(self):
        e = B.Estimator()
        feed(e, B.WINDOW // 5 + 50)
        self.assertLessEqual(e.span(), B.WINDOW)

    def test_charging_to_threshold(self):
        e = B.Estimator()
        e.add(0, "Charging", 15.0, 20.0)
        r = e.estimate(full=27.0, end_pct=80)
        self.assertEqual(r["state"], "charging")
        self.assertAlmostEqual(r["seconds"], (21.6 - 15.0) / 20.0 * 3600)
        e2 = B.Estimator()
        e2.add(0, "Charging", 22.0, 5.0)
        self.assertEqual(e2.estimate(full=27.0, end_pct=80)["seconds"], 0)

    def test_states_and_time_reserve(self):
        for st, exp in (("Full", "full"), ("Not charging", "idle"), ("Unknown", "unknown")):
            e = B.Estimator()
            e.add(0, st, 20.0, None)
            self.assertEqual(e.estimate(full=27)["state"], exp)
            self.assertIsNone(e.estimate(full=27)["seconds"])
        e = B.Estimator()
        e.add(0, "Discharging", 10.0, 10.0)
        self.assertAlmostEqual(e.estimate(full=27, res=("time", 120))["seconds"], 3600 - 120)
        self.assertEqual(B.Estimator().estimate()["state"], "unknown")

    def test_no_power(self):
        e = B.Estimator()
        e.add(0, "Discharging", 10.0, None)
        self.assertIsNone(e.estimate(full=27)["seconds"])

    def test_save_load(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "b.json")
            e = B.Estimator()
            feed(e, 5)
            e.save(p)
            self.assertEqual(B.Estimator.load(p).samples, e.samples)
            with open(p, "w") as f:
                f.write("kaputt")
            self.assertEqual(B.Estimator.load(p).samples, [])
            self.assertEqual(B.Estimator.load(os.path.join(d, "fehlt")).samples, [])

    def test_reserve(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "UPower.conf")
            self.assertEqual(B.reserve(p), ("pct", 2.0))
            with open(p, "w") as f:
                f.write("[UPower]\n# PercentageAction=9\nPercentageAction=5\n")
            self.assertEqual(B.reserve(p), ("pct", 5.0))
            with open(p, "w") as f:
                f.write("[UPower]\nUsePercentageForPolicy=false\nTimeAction=300\n")
            self.assertEqual(B.reserve(p), ("time", 300))

    def test_live_uses_fresh_shared_data(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "b.json")
            tray = B.Estimator()
            feed(tray, 61)
            tray.save(p)
            gui = B.Estimator()
            B.live(gui, None, path=p, now=1000 + 300 + 5)
            self.assertEqual(gui.samples, tray.samples)

    def test_learns_finished_session(self):
        e = B.Estimator()
        feed(e, 200, w=6.0)                              # ~16,6 min Akku
        self.assertIsNone(e.finished)
        e.add(1000 + 200 * 5, "Charging", 15.0, 20.0)
        w, secs = e.finished
        self.assertAlmostEqual(w, 6.0, places=2)
        self.assertEqual(secs, 199 * 5)
        e.add(1000 + 201 * 5, "Charging", 15.0, 20.0)
        self.assertIsNone(e.finished)
        short = B.Estimator()
        feed(short, 20)
        short.add(2000, "Charging", 15.0, 20.0)
        self.assertIsNone(short.finished)                # < 10 min: nicht lernen

    def test_learning_survives_window(self):
        e = B.Estimator()
        feed(e, 400, w=8.0)                              # 33 min > Fenster
        e.add(1000 + 400 * 5 + B.GAP + 10, "Discharging", 5.0, 8.0)   # Standby beendet Sitzung
        self.assertAlmostEqual(e.finished[0], 8.0, places=2)

    def test_typical_and_mix(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "u.json")
            self.assertIsNone(B.typical(p))
            for w in (5.0, 9.0, 6.0):
                B.remember(w, 900, path=p)
            self.assertEqual(B.typical(p), 6.0)
            B.remember(7.0, 900, path=p)
            self.assertEqual(B.typical(p), 6.5)
        e = B.Estimator()
        e.add(0, "Discharging", 20.0, 12.0)              # Spitze direkt nach dem Abstecken
        r = e.estimate(full=27, typical=6.0)
        self.assertEqual(r["basis"], "mix")
        self.assertAlmostEqual(r["watts"], 6.0)
        e.add(90, "Discharging", 20.0, 12.0)             # halbe Anlaufzeit -> halb/halb
        self.assertAlmostEqual(e.estimate(full=27, typical=6.0)["watts"], 9.0)

    def test_fmt(self):
        self.assertEqual(B.fmt(None), "–")
        self.assertEqual(B.fmt(42 * 60), "42 min")
        self.assertEqual(B.fmt(3 * 3600 + 7 * 60 + 10), "3:07 h")


if __name__ == "__main__":
    unittest.main()
