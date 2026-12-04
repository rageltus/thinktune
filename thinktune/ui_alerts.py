"""Warnungen: Grenzen fuer Desktop-Benachrichtigungen (geprueft vom Panel-Symbol)."""
import shutil
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from .common import page, heading, dim, msg
from .i18n import T
from . import alerts, autostart


class AlertsPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        box = page(10)
        self.pack_start(box, True, True, 0)
        box.pack_start(heading(T("Warnungen", "Warnings")), False, False, 0)
        box.pack_start(dim(T("Das Panel-Symbol prüft alle 5 s und meldet sich per Desktop-Benachrichtigung, wenn ein "
                             "Wert länger als %d s über bzw. unter der Grenze liegt. Jede Warnung kommt einmal und "
                             "erst wieder, wenn der Wert sich erholt hat; Akku-Warnungen wiederholen sich alle "
                             "%d min." % (alerts.HOLD, alerts.COOLDOWN // 60),
                             "The panel icon checks every 5 s and sends a desktop notification when a value stays "
                             "above or below its limit for more than %d s. Each warning comes once and again only "
                             "after the value has recovered; battery warnings repeat every %d min."
                             % (alerts.HOLD, alerts.COOLDOWN // 60))), False, False, 0)
        self.hint = Gtk.Label(xalign=0, wrap=True)
        box.pack_start(self.hint, False, False, 0)
        self.cfg = alerts.load()
        grid = Gtk.Grid(column_spacing=12, row_spacing=6)
        self.widgets = {}
        for i, r in enumerate(alerts.RULES):
            key, unit, lo, hi, direction = r[0], r[3], r[6], r[7], r[8]
            cb = Gtk.CheckButton(label=alerts.name(key), active=self.cfg[key]["on"])
            sp = Gtk.SpinButton.new_with_range(lo, hi, 1)
            sp.set_value(self.cfg[key]["limit"])
            rel = Gtk.Label(label=("≥" if direction == "above" else "≤"), xalign=1)
            grid.attach(cb, 0, i, 1, 1)
            grid.attach(rel, 1, i, 1, 1)
            grid.attach(sp, 2, i, 1, 1)
            grid.attach(Gtk.Label(label=unit, xalign=0), 3, i, 1, 1)
            cb.connect("toggled", self.on_change)
            sp.connect("value-changed", self.on_change)
            self.widgets[key] = (cb, sp)
        box.pack_start(grid, False, False, 0)
        self.privacy_cb = Gtk.CheckButton(label=T("Melden, wenn ein Programm Kamera oder Mikrofon zu nutzen beginnt",
                                            "Notify when a program starts using the camera or microphone"),
                                    active=self.cfg["privacy"]["on"])
        self.privacy_cb.connect("toggled", self.on_change)
        box.pack_start(self.privacy_cb, False, False, 0)
        test = Gtk.Button(label=T("Test-Benachrichtigung", "Test notification"), halign=Gtk.Align.START)
        test.connect("clicked", self.on_test)
        box.pack_start(test, False, False, 0)
        self.show_hint()

    def show_hint(self):
        if not shutil.which("notify-send"):
            self.hint.set_text(T("notify-send fehlt (Paket libnotify-bin bzw. libnotify) – ohne kommen keine "
                                 "Benachrichtigungen.", "notify-send is missing (package libnotify-bin or "
                                 "libnotify) – no notifications without it."))
        elif not autostart.tray_running():
            self.hint.set_text(T("Das Panel-Symbol läuft nicht – nur dann wird geprüft (Profile → Symbol im Panel).",
                                 "The panel icon is not running – checks only happen while it runs "
                                 "(Profiles → Panel icon)."))
        else:
            self.hint.set_text("")

    def on_change(self, *_a):
        for key, (cb, sp) in self.widgets.items():
            self.cfg[key] = {"on": cb.get_active(), "limit": sp.get_value_as_int()}
        self.cfg["privacy"] = {"on": self.privacy_cb.get_active()}
        try:
            alerts.save(self.cfg)
        except OSError as e:
            msg(self.get_toplevel(), T("Nicht gespeichert:\n", "Not saved:\n") + str(e), Gtk.MessageType.ERROR)

    def on_test(self, *_a):
        if not alerts.notify("ThinkTune", T("So sieht eine Warnung aus.", "This is what a warning looks like.")):
            msg(self.get_toplevel(), T("Benachrichtigung nicht möglich (notify-send fehlt).",
                                       "Notification not possible (notify-send missing)."), Gtk.MessageType.ERROR)
