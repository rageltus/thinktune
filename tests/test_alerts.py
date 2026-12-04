"""Tests fuer Warnungen (ohne GTK)."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from thinktune import alerts as A  # noqa: E402


class TestAlerts(unittest.TestCase):
    def test_load_defaults_and_clamp(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.json")
            self.assertEqual(A.load(p), A.defaults())
            with open(p, "w") as f:
                json.dump({"temp": {"on": False, "limit": 500}, "ram": {"limit": "x"}, "nope": {}}, f)
            c = A.load(p)
            self.assertFalse(c["temp"]["on"])
            self.assertEqual(c["temp"]["limit"], 100)            # auf Maximum begrenzt
            self.assertEqual(c["ram"]["limit"], 90)
            self.assertNotIn("nope", c)
            A.save(c, p)
            self.assertEqual(A.load(p), c)
            with open(p, "w") as f:
                f.write("[]")
            self.assertEqual(A.load(p), A.defaults())

    def test_hold_once_and_hysteresis(self):
        w, cfg = A.Watcher(), A.defaults()
        self.assertEqual(w.check({"temp": 95}, cfg, 0), [])       # erst nach HOLD
        self.assertEqual(w.check({"temp": 95}, cfg, A.HOLD - 1), [])
        out = w.check({"temp": 95}, cfg, A.HOLD)
        self.assertEqual([k for k, _t in out], ["temp"])
        self.assertIn("95°C", out[0][1])
        self.assertEqual(w.check({"temp": 95}, cfg, A.HOLD + A.COOLDOWN + 5), [])   # Temperatur: nur einmal
        w.check({"temp": 85}, cfg, 2000)                          # knapp unter Grenze: nicht zurueckgesetzt
        self.assertEqual(w.check({"temp": 95}, cfg, 2000 + A.HOLD + 1), [])
        w.check({"temp": 70}, cfg, 3000)                          # deutlich darunter: zurueckgesetzt
        w.check({"temp": 95}, cfg, 3001)
        self.assertEqual(len(w.check({"temp": 95}, cfg, 3001 + A.HOLD)), 1)

    def test_spike_ignored(self):
        w, cfg = A.Watcher(), A.defaults()
        w.check({"temp": 99}, cfg, 0)
        w.check({"temp": 60}, cfg, 5)
        self.assertEqual(w.check({"temp": 99}, cfg, A.HOLD + 1), [])

    def test_battery_below_and_repeat(self):
        w, cfg = A.Watcher(), A.defaults()
        w.check({"time": 15}, cfg, 0)
        self.assertEqual(len(w.check({"time": 15}, cfg, A.HOLD)), 1)
        self.assertEqual(w.check({"time": 14}, cfg, A.HOLD + 60), [])
        w.check({"time": 8}, cfg, A.HOLD + A.COOLDOWN)
        self.assertEqual(len(w.check({"time": 8}, cfg, A.HOLD + A.COOLDOWN + 1)), 1)   # wiederholt
        w.check({"time": None}, cfg, 9000)                        # am Netzteil: zurueckgesetzt
        self.assertNotIn("time", w.fired)

    def test_disabled_rule(self):
        w, cfg = A.Watcher(), A.defaults()
        self.assertFalse(cfg["percent"]["on"])
        w.check({"percent": 3}, cfg, 0)
        self.assertEqual(w.check({"percent": 3}, cfg, 100), [])

    def test_texts(self):
        for k in A.KEYS:
            self.assertTrue(A.name(k))
            self.assertTrue(A.text(k, 50, 40))


if __name__ == "__main__":
    unittest.main()
