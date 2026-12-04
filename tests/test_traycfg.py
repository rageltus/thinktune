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
            self.assertEqual(json.load(open(p))["items"], ["temp", "fan"])
            self.assertEqual(C.load(p), ["temp", "fan"])
            C.save([], p)
            self.assertEqual(C.load(p), [])              # leer = nur Symbol, kein Standard
            self.assertIsNotNone(C.mtime(p))

    def test_label(self):
        v = {"temp": 45.4, "power": 7.25, "time": 3 * 3600 + 12 * 60, "charge": None, "percent": 78,
             "fan": 3100, "load": 12.3, "mhz": 1795, "ram": 42.4, "ramgb": 3.26, "swap": None,
             "ssd": None, "boost": 75, "loadavg": 1.234, "disk": 43.9, "net": (850, 1.5e6), "wifi": 77.1,
             "bright": 54.8, "profile": "Leise", "privacy": (True, False)}
        self.assertEqual(C.label(v, ["time", "temp", "power"]), "45°C  7.2 W  3:12 h")
        self.assertEqual(C.label(v, ["charge"]), "")
        from thinktune import i18n
        old, i18n.LANG = i18n.LANG, "de"
        try:
            self.assertEqual(C.label(v, C.KEYS),
                             "45°C  7.2 W  3:12 h  Akku 78 %  3100 rpm  Boost 1:15  CPU 12 %  Last 1.23  1.8 GHz  "
                             "RAM 42 %  RAM 3.3 GB  / 44 %  ↓850 B ↑1.5 M  WLAN 77 %  ● Kamera  ☀55 %  Leise")
            self.assertIsNone(C.fmt("privacy", (False, False)))
            self.assertEqual(C.label(v, ["temp", "power"], sep=" · "), "45°C · 7.2 W")
        finally:
            i18n.LANG = old
        self.assertEqual(C.fmt("charge", 40 * 60), "↑0:40 h")
        self.assertEqual(C.guide(["temp", "time"]), "00°C  0:00 h")

    def test_names_translated(self):
        for k in C.KEYS:
            self.assertTrue(C.name(k))
        grouped = [k for _n, ks in C.group_items() for k in ks]
        self.assertEqual(sorted(grouped), sorted(C.KEYS))        # jede Option in genau einer Gruppe
        self.assertEqual(len(grouped), len(set(grouped)))

    def test_sep(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "tray.json")
            self.assertEqual(C.load_sep(p), "  ")
            C.save(["temp"], p, sep=" | ")
            self.assertEqual(C.load_sep(p), " | ")
            C.save(["temp", "fan"], p)                          # Trenner bleibt erhalten
            self.assertEqual(C.load_sep(p), " | ")
            C.save(["temp"], p, sep="evil")
            self.assertEqual(C.load_sep(p), " | ")

    def test_rate(self):
        self.assertEqual(C.rate(0), "0 B")
        self.assertEqual(C.rate(12345), "12 K")
        self.assertEqual(C.rate(2.25e6), "2.2 M")


if __name__ == "__main__":
    unittest.main()
