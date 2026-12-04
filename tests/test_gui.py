"""GUI-Rauchtest: baut jede Seite und das Hauptfenster einmal auf.
Wird uebersprungen, wenn GTK oder ein Bildschirm fehlt. In CI: xvfb-run python3 -m unittest"""
import os, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

try:
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib
    HAVE_GTK = Gtk.init_check(sys.argv)[0] if hasattr(Gtk, "init_check") else False
except Exception:
    HAVE_GTK = False


@unittest.skipUnless(HAVE_GTK, "GTK 3 or display not available")
class TestPages(unittest.TestCase):
    def setUp(self):
        # Fehler in GTK-Rueckrufen (z. B. Zeichnen) landen sonst nur im Terminal
        self.errors = []
        self._hook = sys.excepthook
        sys.excepthook = lambda t, v, tb: self.errors.append("%s: %s" % (t.__name__, v))

    def tearDown(self):
        sys.excepthook = self._hook
        self.assertEqual(self.errors, [])

    PAGES = [("ui_system", "SystemPage"), ("ui_monitor", "MonitorPage"), ("ui_profiles", "ProfilesPage"),
             ("ui_thinkpad", "ThinkpadPage"), ("ui_fan", "FanPage"), ("ui_battery", "BatteryPage"),
             ("ui_energy", "EnergyPage"), ("ui_trackpoint", "TrackpointPage"), ("ui_touchpad", "TouchpadPage"),
             ("ui_gestures", "GesturesPage"), ("ui_sleep", "SleepPage"), ("ui_disk", "DiskPage"),
             ("ui_backup", "BackupPage"), ("ui_security", "SecurityPage"), ("ui_firmware", "FirmwarePage"),
             ("ui_dualboot", "DualBootPage"), ("ui_wartung", "WartungPage"),
             ("ui_thermal", "ThermalPage"), ("ui_alerts", "AlertsPage"), ("ui_privacy", "PrivacyPage")]

    def pump(self, secs=0.3):
        end = GLib.get_monotonic_time() + int(secs * 1e6)
        while GLib.get_monotonic_time() < end:
            Gtk.main_iteration_do(False)

    def test_each_page(self):
        import importlib
        from thinktune.common import load_css
        load_css()
        from thinktune import i18n
        for lang in ("de", "en"):
            i18n.LANG = lang        # wird beim Import festgelegt, daher direkt setzen
            for mod, cls in self.PAGES:
                with self.subTest(page=cls, lang=lang):
                    m = importlib.import_module("thinktune." + mod)
                    w = Gtk.Window()
                    w.add(getattr(m, cls)())
                    w.show_all()
                    self.pump(0.2)
                    w.destroy()

    def test_main_window(self):
        from thinktune import app, i18n
        for lang in ("de", "en"):
            with self.subTest(lang=lang):
                i18n.LANG = lang
                w = app.build_window(["--page", "fan"])
                w.show_all()
                self.pump(0.3)
                self.assertEqual(w.stack.get_visible_child_name(), "fan")
                self.assertEqual(len(w.sidebar_rows), 20)
                for name, row in w.sidebar_rows.items():
                    page = w.stack.get_child_by_name(name)
                    self.assertNotIsInstance(page, Gtk.Label, name)   # Label = Seite ist beim Aufbau gescheitert
                w.sidebar.select_row(w.sidebar_rows["sleep"])
                self.pump(0.1)
                self.assertEqual(w.stack.get_visible_child_name(), "sleep")
                w.destroy()
        i18n.LANG = "en"

    def test_thermal_page_with_data(self):
        import tempfile
        sys.path.insert(0, os.path.join(ROOT, "tests"))
        import test_thermal as tt
        from thinktune import thermal, i18n
        from thinktune.ui_thermal import ThermalPage
        old = thermal.DIR
        with tempfile.TemporaryDirectory() as d:
            thermal.DIR = d
            try:
                for lang in ("de", "en"):
                    i18n.LANG = lang
                    for empty in (True, False):
                        if not empty:
                            thermal.start_phase("after", note="x")
                            for ph in thermal.PHASES:
                                for r in tt.long_rows(30, 45.0, 5):
                                    thermal.append(ph, "long", r)
                                for r in tt.fixed_test_rows():
                                    thermal.append(ph, "test", r)
                        w = Gtk.Window()
                        p = ThermalPage()
                        w.add(p)
                        w.show_all()
                        p.refresh()
                        self.pump(0.2)
                        if not empty:
                            self.assertIn("x", p.note.get_text())
                        w.destroy()
            finally:
                thermal.DIR = old
                i18n.LANG = "en"

    def test_thermal_poll_cheap_during_test(self):
        import tempfile
        sys.path.insert(0, os.path.join(ROOT, "tests"))
        import test_thermal as tt
        from thinktune import thermal
        from thinktune.ui_thermal import ThermalPage
        old = (thermal.DIR, thermal.compare, thermal.read_rows)
        with tempfile.TemporaryDirectory() as d:
            thermal.DIR = d
            try:
                for ph in thermal.PHASES:
                    for r in tt.long_rows(300, 45.0, 5):
                        thermal.append(ph, "long", r)
                thermal.append("before", "test-running", {"ts": 1, "temp_c": 61.0, "stage": "load"})
                w = Gtk.Window()
                p = ThermalPage()
                w.add(p)
                calls = []
                thermal.compare = lambda: calls.append("compare") or old[1]()
                thermal.read_rows = lambda *a: calls.append("read_rows") or old[2](*a)

                class Running:
                    def poll(self):
                        return None
                p.proc, p.proc_phase, p.proc_start = Running(), "before", 0
                for _i in range(5):
                    p.poll()
                self.assertEqual(calls, [])                    # waehrend des Tests keine ganzen CSVs lesen
                self.assertIn("61", p.rows["before"]["tstat"].get_text())
                self.assertFalse(p.new_btn.get_sensitive())     # kein neuer Vergleich waehrend des Tests
                p.proc = None
                w.destroy()
            finally:
                thermal.DIR, thermal.compare, thermal.read_rows = old

    def test_monitor_runs(self):
        from thinktune.ui_monitor import MonitorPage
        w = Gtk.Window()
        p = MonitorPage()
        w.add(p)
        w.show_all()
        for _i in range(6):
            p.update()
        p.update_hogs()
        self.pump(0.2)
        w.destroy()

    def test_tray_builds(self):
        from thinktune import tray
        t = tray.Tray()
        t.update()
        self.assertGreater(len(t.menu.get_children()), 5)

    def test_tray_thermal_tick_survives_errors(self):
        from thinktune import tray, thermal
        t = tray.Tray()
        old = thermal.tick
        old_err = thermal.ERROR_FILE
        import tempfile
        thermal.ERROR_FILE = os.path.join(tempfile.mkdtemp(), "err")
        thermal.tick = lambda: 1 / 0
        try:
            self.assertTrue(t.thermal_tick())       # Fehler darf den Takt nicht beenden
            self.assertIn("division", thermal.record_error())      # ... wird aber sichtbar gemeldet
            thermal.tick = lambda: True
            t.thermal_tick()
            self.assertIsNone(thermal.record_error())
        finally:
            thermal.tick = old
            thermal.ERROR_FILE = old_err


if __name__ == "__main__":
    unittest.main()
