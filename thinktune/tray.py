"""Panel-Symbol: Temperatur/Leistung anzeigen, Profil wechseln, ThinkTune oeffnen.
Nutzt XApp.StatusIcon (Linux Mint/Cinnamon), sonst AyatanaAppIndicator3, sonst Gtk.StatusIcon."""
import os, subprocess, sys, time
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib
from . import sysinfo as S, profiles as P, history, autostart, thermal, battime, traycfg, fanctl
from . import alerts, privacy, charge
from .common import run_async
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
        self.watch = alerts.Watcher()           # Warnungen per Benachrichtigung
        self.alert_mtime, self.alert_cfg = None, alerts.defaults()
        self.cam, self.mic = [], []             # Kamera/Mikrofon-Nutzer beim letzten Blick
        self.stop_cfg, self.stop_ts = None, 0   # in TLP eingestellte Ladegrenze (gecacht, 60 s)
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
        self.m_boost = Gtk.MenuItem(label="…")
        self.m_boost.connect("activate", self.on_boost)
        self.m_boost_stop = Gtk.MenuItem(label=T("Lüfter-Boost beenden", "Stop fan boost"))
        self.m_boost_stop.connect("activate", self.on_boost_stop)
        self.m_travel = Gtk.MenuItem(label=T("Reise-Modus: einmal auf 100 % laden", "Travel mode: charge to 100 % once"))
        self.m_travel.connect("activate", self.on_travel)
        self.m_restore = Gtk.MenuItem(label="…")
        self.m_restore.connect("activate", self.on_restore)
        for it in (self.m_boost, self.m_boost_stop, self.m_travel, self.m_restore):
            self.menu.append(it)
        self.menu.append(Gtk.SeparatorMenuItem())
        op = Gtk.MenuItem(label=T("ThinkTune öffnen", "Open ThinkTune"))
        op.connect("activate", lambda *_a: self.open_app())
        self.menu.append(op)
        q = Gtk.MenuItem(label=T("Symbol beenden", "Quit icon"))
        q.connect("activate", lambda *_a: Gtk.main_quit())
        self.menu.append(q)
        self.menu.show_all()
        self.update_menu()

    def update_menu(self, boost=None):
        """Sichtbarkeit/Texte der Schnellaktionen nach aktuellem Zustand."""
        can = fanctl.can_boost()
        lv, sec = fanctl.load_boost_prefs()
        lvt = T("Maximum", "maximum") if lv == "full-speed" else T("Stufe %s", "level %s") % lv
        dur = "%d s" % sec if sec < 60 else "%d min" % (sec // 60)
        self.m_boost.set_label(T("Lüfter-Boost (%s, %s)", "Fan boost (%s, %s)") % (lvt, dur))
        self.m_boost.set_visible(can and not boost)
        self.m_boost_stop.set_visible(bool(boost))
        if self.bat and time.time() - self.stop_ts > 60:
            self.stop_cfg, self.stop_ts = charge.configured_stop(self.bat), time.time()
        has_limit = bool(self.bat and self.stop_cfg and self.stop_cfg < 100)
        travel = has_limit and charge.travel_active(self.bat, configured=self.stop_cfg)
        self.m_travel.set_visible(has_limit and not travel)
        self.m_restore.set_visible(travel)
        if has_limit:
            self.m_restore.set_label(T("Reise-Modus beenden (Ladegrenze %d %%)", "End travel mode (limit %d %%)")
                                     % self.stop_cfg)
        return travel

    def run_root(self, argv, what):
        def done(rc, _o, e):
            if rc != 0 and rc != 126:       # 126 = Passwortdialog abgebrochen
                alerts.notify("ThinkTune", T("%s fehlgeschlagen: %s", "%s failed: %s") % (what, (e or "").strip()[:200]))
            self.stop_ts = 0
            self.update()
        run_async(argv, done, 120)

    def on_boost(self, *_a):
        lv, sec = fanctl.load_boost_prefs()
        self.run_root(fanctl.boost_argv(sec, lv), T("Lüfter-Boost", "Fan boost"))

    def on_boost_stop(self, *_a):
        self.run_root(fanctl.boost_stop_argv(), T("Lüfter-Boost beenden", "Stop fan boost"))

    def on_travel(self, *_a):
        self.run_root(charge.full_argv(self.bat), T("Reise-Modus", "Travel mode"))

    def on_restore(self, *_a):
        self.run_root(charge.restore_argv(self.bat), T("Ladegrenze wiederherstellen", "Restore charge limit"))

    def check_privacy(self):
        """Kamera/Mikrofon pruefen (nur wenn Anzeige oder Meldung gewuenscht) und neue Nutzer melden."""
        if not (self.alert_cfg["privacy"]["on"] or "privacy" in self.items):
            self.cam, self.mic = [], []
            return
        cam, mic = privacy.camera_users(), privacy.mic_users()
        if self.alert_cfg["privacy"]["on"]:
            for title, old, new in ((T("Kamera wird benutzt", "Camera in use"), self.cam, cam),
                                    (T("Mikrofon wird benutzt", "Microphone in use"), self.mic, mic)):
                started = privacy.changes(old, new)
                if started:
                    alerts.notify(title, ", ".join(started), icon="dialog-information")
        self.cam, self.mic = cam, mic

    def check_alerts(self, t, r, cap, m):
        if alerts.mtime() != self.alert_mtime:
            self.alert_cfg, self.alert_mtime = alerts.load(), alerts.mtime()
        cfg = self.alert_cfg
        dis = bool(r and r["state"] == "discharging")
        vals = {"temp": t,
                "time": r["seconds"] / 60 if dis and r["seconds"] is not None else None,
                "percent": S.num(cap) if dis and cap else None,
                "ram": m.get("percent"),
                "disk": S.root_usage() if cfg["disk"]["on"] else None,
                "ssd": S.disk_temp() if cfg["ssd"]["on"] else None}
        for key, txt in self.watch.check(vals, cfg, time.time()):
            alerts.notify(T("ThinkTune – Warnung", "ThinkTune – warning"), txt,
                          urgency="critical" if key in ("temp", "time", "percent") else "normal")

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
        for step in (lambda: self.check_alerts(t, r, cap, m), self.check_privacy):
            try:
                step()
            except Exception:       # Warnungen duerfen das Symbol nie beenden
                pass
        vals["privacy"] = (bool(self.cam), bool(self.mic))
        travel = self.update_menu(boost)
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
        if travel:
            tip += "\n" + T("Reise-Modus: lädt bis 100 %", "Travel mode: charging to 100 %")
        if boost:
            tip += "\n" + T("Lüfter-Boost: noch %d:%02d", "Fan boost: %d:%02d left") % (boost["remaining"] // 60,
                                                                                    boost["remaining"] % 60)
        for title, users in ((T("Kamera", "Camera"), self.cam), (T("Mikrofon", "Microphone"), self.mic)):
            if users:
                tip += "\n● %s: %s" % (title, ", ".join(privacy.names(users)))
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
