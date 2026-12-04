"""Tests fuer die Panel-Werte-Auswahl (ohne GTK)."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from thinktune import traycfg as C  # noqa: E402


class TestTrayCfg(unittest.TestCase):
    def test_default_when_missing_or_broken(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "tray.json")
            self.assertEqual(C.load(p), C.DEFAULT)
            for bad in ("kaputt", "[]", '{"items": 3}'):
                with open(p, "w") as f:
                    f.write(bad)
                self.assertEqual(C.load(p), C.DEFAULT)

    def test_save_load_order_and_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "sub", "tray.json")
            C.save(["fan", "temp", "nonsense"], p)
            self.assertEqual(json.load(open(p)), {"items": ["temp", "fan"]})
            self.assertEqual(C.load(p), ["temp", "fan"])
            C.save([], p)
            self.assertEqual(C.load(p), [])              # leer = nur Symbol, kein Standard
            self.assertIsNotNone(C.mtime(p))

    def test_label(self):
        v = {"temp": 45.4, "power": 7.25, "time": 3 * 3600 + 12 * 60, "charge": None, "percent": 78,
             "fan": 3100, "load": 12.3, "mhz": 1795}
        self.assertEqual(C.label(v, ["time", "temp", "power"]), "45°C  7.2 W  3:12 h")
        self.assertEqual(C.label(v, ["charge"]), "")
        self.assertEqual(C.label(v, C.KEYS), "45°C  7.2 W  3:12 h  78 %  3100 rpm  12 %  1.8 GHz")
        self.assertEqual(C.fmt("charge", 40 * 60), "↑0:40 h")
        self.assertEqual(C.guide(["temp", "time"]), "00°C  0:00 h")

    def test_names_translated(self):
        for k in C.KEYS:
            self.assertTrue(C.name(k))


if __name__ == "__main__":
    unittest.main()
