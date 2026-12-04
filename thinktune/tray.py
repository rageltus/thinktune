"""Panel-Symbol: Temperatur/Leistung anzeigen, Profil wechseln, ThinkTune oeffnen.
Nutzt XApp.StatusIcon (Linux Mint/Cinnamon), sonst AyatanaAppIndicator3, sonst Gtk.StatusIcon."""
import os, subprocess, sys, time
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib
from . import sysinfo as S, profiles as P, history, autostart, thermal, battime, traycfg, fanctl
from .i18n import T
from .ui_profiles import NAMES

# symbolisch = einfarbig; Panel faerbt es passend zum Theme (hell/dunkel) ein
ICON = "preferences-system-symbolic"


def make_icon():
    try:
        gi.require_version("XApp", "1.0")
        from gi.repository import XApp
        i = XApp.StatusIcon()
        i.set_icon_name(ICON)
        return "xapp", i
    except (ValueError, ImportError):
        pass
    try:
        gi.require_version("AyatanaAppIndicator3", "0.1")
        from gi.repository import AyatanaAppIndicator3 as AI
        i = AI.Indicator.new("thinktune", ICON, AI.IndicatorCategory.HARDWARE)
        i.set_status(AI.IndicatorStatus.ACTIVE)
        return "ayatana", i
    except (ValueError, ImportError):
        pass
    i = Gtk.StatusIcon.new_from_icon_name(ICON)
    return "gtk", i


class Tray:
    def __init__(self):
        self.kind, self.icon = make_icon()
        self.bat = S.battery_name()
        self.est = battime.Estimator()          # Restlaufzeit: Verbrauch gemittelt, fuer GUI geteilt
        self.res = battime.reserve()
        self.typ = battime.typical()
        self.items_mtime = None                 # Werte neben dem Symbol: traycfg, bei Aenderung neu gelesen
        self.prev_cpu = S.cpu_times()
        self.prev_net = (time.time(), S.net_bytes())
        self.menu = Gtk.Menu()
        self.build_menu()
        if self.kind == "xapp":
            self.icon.set_primary_menu(self.menu)
            self.icon.set_secondary_menu(self.menu)
        elif self.kind == "ayatana":
            self.icon.set_menu(self.menu)
        else:
            self.icon.connect("popup-menu", lambda i, b, t: self.menu.popup(None, None, None, None, b, t))
            self.icon.connect("activate", lambda *_a: self.open_app())
        history.record()
        from . import trackpoint
        trackpoint.watch()          # TrackPoint nach Touchpad-/Maus-Aenderungen wiederherstellen
        self.update()
        GLib.timeout_add_seconds(5, self.update)
        # Temperaturvergleich: waehrend einer Phase alle 15 s aufzeichnen (Lock in thermal.tick)
        GLib.timeout_add_seconds(thermal.LONG_INTERVAL, self.thermal_tick)

    def thermal_tick(self):
        try:
            thermal.tick()
            thermal.set_record_error(None)
        except Exception as e:      # Takt laeuft weiter, Fehler wird auf der Seite und im Tooltip gemeldet
            thermal.set_record_error("%s: %s" % (type(e).__name__, e))
        return True

    def build_menu(self):
        for c in self.menu.get_children():
            self.menu.remove(c)
        self.info = Gtk.MenuItem(label="…", sensitive=False)
        self.menu.append(self.info)
        self.menu.append(Gtk.SeparatorMenuItem())
        cur = P.current()
        group = None
        for key in P.ORDER:
            it = Gtk.RadioMenuItem.new_with_label_from_widget(group, NAMES[key][0])
            group = group or it
            it.set_active(key == cur)
            it.connect("activate", self.on_profile, key)
            self.menu.append(it)
        self.menu.append(Gtk.SeparatorMenuItem())
        op = Gtk.MenuItem(label=T("ThinkTune öffnen", "Open ThinkTune"))
        op.connect("activate", lambda *_a: self.open_app())
        self.menu.append(op)
        q = Gtk.MenuItem(label=T("Symbol beenden", "Quit icon"))
        q.connect("activate", lambda *_a: Gtk.main_quit())
        self.menu.append(q)
        self.menu.show_all()

    def open_app(self):
        subprocess.Popen([sys.executable, sys.argv[0]])

    def on_profile(self, item, key):
        if not item.get_active() or key == P.current():
            return
        ok, err = P.apply(key)
        if not ok:
            GLib.idle_add(self.build_menu)

    def battery(self):
        """Messpunkt fuer die Restlaufzeit -> (Ergebnis, Ladegrenze) oder (None, 100)."""
        if not self.bat:
            return None, 100
        try:
            self.est.add(time.time(), *battime.read_now(self.bat))
            if self.est.finished:
                battime.remember(*self.est.finished)
                self.typ = battime.typical()
            self.est.save()
            end = battime.end_threshold(self.bat)
            return self.est.estimate(S.wh(self.bat, "full"), end, self.res, self.typ), end
        except Exception:          # Anzeige darf das Symbol nie beenden
            return None, 100

    def update(self):
        t = S.cpu_temp()
        r, end = self.battery()
        w = S.watts(self.bat) if self.bat else None
        cap = S.bat(self.bat, "capacity") if self.bat else ""
        if traycfg.mtime() != self.items_mtime or self.items_mtime is None:
            self.items, self.sep, self.items_mtime = traycfg.load(), traycfg.load_sep(), traycfg.mtime()
        cpu, now, net = S.cpu_times(), time.time(), S.net_bytes()
        load, self.prev_cpu = S.cpu_percent(self.prev_cpu, cpu), cpu
        rate = S.net_rate(self.prev_net[1], net, now - self.prev_net[0])
        self.prev_net = (now, net)
        state = r["state"] if r else None
        m = S.mem()
        boost = fanctl.boost_state()
        prof = P.current()
        # nur gewaehlte Werte lesen (Funktionen), Akku/CPU/RAM sind ohnehin da
        vals = {
            "temp": t,
            "power": w if w and S.bat(self.bat, "status") == "Discharging" else None,
            "time": r["seconds"] if state == "discharging" else None,
            "charge": r["seconds"] if state == "charging" else None,
            "percent": S.num(cap) if cap else None,
            "boost": boost["remaining"] if boost else None,
            "load": load,
            "ram": m.get("percent"),
            "ramgb": m.get("used"),
            "swap": m.get("swap_percent"),
            "net": rate,
            "profile": NAMES[prof][0] if prof in NAMES else None,
        }
        lazy = {"ssd": S.disk_temp, "fan": S.fan_rpm, "loadavg": S.loadavg, "mhz": thermal.mhz,
                "disk": S.root_usage, "wifi": S.wifi_quality, "bright": S.brightness}
        for k, fn in lazy.items():
            vals[k] = fn() if k in self.items else None
        label = traycfg.label(vals, self.items, self.sep)
        rpm = S.fan_rpm()
        tip = "ThinkTune\n%s: %s\n%s: %s\n%s: %s%%" % (
            T("CPU", "CPU"), "%.0f °C" % t if t is not None else "–",
            T("Lüfter", "Fan"), "%.0f rpm" % rpm if rpm is not None else "–",
            T("Akku", "Battery"), cap or "–")
        if m:
            tip += "\n" + T("RAM: %.1f von %.1f GB (%.0f %%)", "RAM: %.1f of %.1f GB (%.0f %%)") % (
                m["used"], m["total"], m["percent"])
        if r:
            tip += "\n" + battime.describe(r, end)
        phase = thermal.load_state().get("phase")
        err = thermal.record_error()
        if phase and err:
            tip += "\n" + T("Aufzeichnung: Fehler – %s", "Recording: error – %s") % err
        elif phase:
            tip += "\n" + T("Aufzeichnung: %s", "Recording: %s") % (T("vorher", "before") if phase == "before"
                                                                    else T("nachher", "after"))
        self.info.set_label("  ·  ".join(tip.split("\n")[1:]))
        if self.kind == "xapp":
            self.icon.set_label(label)
            self.icon.set_tooltip_text(tip)
        elif self.kind == "ayatana":
            self.icon.set_label(label, traycfg.guide(self.items, self.sep))
        else:
            self.icon.set_tooltip_text(tip)
        return True


def main():
    if not autostart.acquire():     # laeuft schon – kein zweites Symbol
        return 0
    Tray()
    Gtk.main()
    return 0
