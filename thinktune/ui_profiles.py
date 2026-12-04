"""Profile mit einem Klick, Einstellungen exportieren/importieren, Tray-Autostart."""
import sys, time
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib
from . import profiles as P, backupcfg, fanctl, autostart, traycfg
from .common import page, heading, dim, msg, run_async
from .i18n import T

NAMES = {
    "quiet": (T("Leise", "Quiet"), T("Kein Turbo, sparsame CPU, leise Lüfterkurve.",
                                     "No turbo, frugal CPU, quiet fan curve.")),
    "balanced": (T("Ausgewogen", "Balanced"), T("Netzteil: Leistung mit Turbo. Akku: sparsam.",
                                                "AC: performance with turbo. Battery: frugal.")),
    "battery": (T("Max. Laufzeit", "Max. runtime"), T("Im Akkubetrieb CPU auf 70 % begrenzt, kein Turbo.",
                                                       "On battery CPU capped at 70 %, no turbo.")),
    "performance": (T("Leistung", "Performance"), T("Turbo immer an, kühle Lüfterkurve. Lauter und wärmer.",
                                                     "Turbo always on, cool fan curve. Louder and warmer.")),
}
class ProfilesPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        box = page(10)
        self.pack_start(box, True, True, 0)
        box.pack_start(heading(T("Profil", "Profile")), False, False, 0)
        box.pack_start(dim(T("Schaltet TLP-Werte und – wenn thinkfan eingerichtet ist – die Lüfterkurve gemeinsam. "
                             "Einzelwerte lassen sich danach weiter auf der Seite Energie anpassen.",
                             "Switches TLP values and – if thinkfan is set up – the fan curve together. "
                             "Individual values can still be changed on the Energy page.")), False, False, 0)
        if not fanctl.ready():
            box.pack_start(dim(T("Lüfter: thinkfan nicht eingerichtet – Profile ändern nur TLP.",
                                 "Fan: thinkfan not set up – profiles change TLP only.")), False, False, 0)
        self.cur = Gtk.Label(xalign=0)
        box.pack_start(self.cur, False, False, 0)
        grid = Gtk.Grid(column_spacing=10, row_spacing=6)
        for i, key in enumerate(P.ORDER):
            name, desc = NAMES[key]
            b = Gtk.Button(label=name)
            b.set_size_request(150, -1)
            b.connect("clicked", self.on_profile, key)
            grid.attach(b, 0, i, 1, 1)
            grid.attach(Gtk.Label(label=desc, xalign=0), 1, i, 1, 1)
        box.pack_start(grid, False, False, 0)
        self.show_cur()

        box.pack_start(Gtk.Separator(), False, False, 6)
        box.pack_start(heading(T("Einstellungen sichern / übertragen", "Back up / transfer settings")),
                       False, False, 0)
        box.pack_start(dim(T("Eine Datei mit TLP-Abweichungen, TrackPoint, Touchpad, Gesten und Profil – z. B. für "
                             "ein neues ThinkPad. Ladeschwellen werden auf den Akku des Zielgeräts umgeschrieben. "
                             "Die Datei enthält keine persönlichen Daten.",
                             "One file with TLP deviations, TrackPoint, touchpad, gestures and profile – e.g. for "
                             "a new ThinkPad. Charge thresholds are mapped to the target's battery. "
                             "The file contains no personal data.")), False, False, 0)
        bb = Gtk.Box(spacing=8)
        ex = Gtk.Button(label=T("Exportieren …", "Export …"))
        ex.connect("clicked", self.on_export)
        im = Gtk.Button(label=T("Importieren …", "Import …"))
        im.connect("clicked", self.on_import)
        bb.pack_start(ex, False, False, 0)
        bb.pack_start(im, False, False, 0)
        box.pack_start(bb, False, False, 0)

        box.pack_start(Gtk.Separator(), False, False, 6)
        box.pack_start(heading(T("Symbol im Panel", "Panel icon")), False, False, 0)
        box.pack_start(dim(T("Zeigt die gewählten Werte neben dem Symbol; alle Werte im Tooltip, Profile per "
                             "Rechtsklick. Änderungen gelten nach wenigen Sekunden.",
                             "Shows the chosen values next to the icon; all values in the tooltip, profiles via "
                             "right-click. Changes apply within a few seconds.")), False, False, 0)
        row = Gtk.Box(spacing=8)
        self.tray = Gtk.Switch(active=autostart.tray_enabled(), halign=Gtk.Align.START)
        self.tray.connect("notify::active", self.on_tray)
        row.pack_start(self.tray, False, False, 0)
        row.pack_start(Gtk.Label(label=T("Beim Anmelden starten", "Start at login")), False, False, 0)
        st = Gtk.Button(label=T("Jetzt starten", "Start now"))
        st.connect("clicked", lambda *_a: autostart.start_tray(sys.argv[0]))
        row.pack_start(st, False, False, 0)
        box.pack_start(row, False, False, 0)
        box.pack_start(Gtk.Label(label=T("Im Panel anzeigen:", "Show in panel:"), xalign=0), False, False, 0)
        grid = Gtk.Grid(column_spacing=14, row_spacing=4)
        chosen = traycfg.load()
        self.tray_items = {}
        for row_i, (gname, keys) in enumerate(traycfg.group_items()):
            gl = Gtk.Label(xalign=0, valign=Gtk.Align.START)
            gl.set_markup("<b>%s</b>" % GLib.markup_escape_text(gname))
            grid.attach(gl, 0, row_i, 1, 1)
            for col, key in enumerate(keys):
                cb = Gtk.CheckButton(label=traycfg.name(key), active=key in chosen)
                cb.connect("toggled", self.on_tray_items)
                self.tray_items[key] = cb
                grid.attach(cb, col + 1, row_i, 1, 1)
        box.pack_start(grid, False, False, 0)
        srow = Gtk.Box(spacing=8)
        srow.pack_start(Gtk.Label(label=T("Trennzeichen:", "Separator:")), False, False, 0)
        self.tray_sep = Gtk.ComboBoxText()
        for i, sep in enumerate(traycfg.SEPS):
            self.tray_sep.append(str(i), "45°C%s7.2 W" % sep)
        self.tray_sep.set_active(traycfg.SEPS.index(traycfg.load_sep()))
        self.tray_sep.connect("changed", self.on_tray_items)
        srow.pack_start(self.tray_sep, False, False, 0)
        reset = Gtk.Button(label=T("Standard", "Default"))
        reset.connect("clicked", self.on_tray_default)
        srow.pack_start(reset, False, False, 0)
        box.pack_start(srow, False, False, 0)

    def show_cur(self):
        c = P.current()
        self.cur.set_markup(T("Aktiv: <b>%s</b>", "Active: <b>%s</b>") % (NAMES[c][0] if c in NAMES else "–"))

    def on_profile(self, _b, key):
        def done(res):
            ok, err = res
            self.show_cur()
            if not ok:
                msg(self.get_toplevel(), T("Nicht geändert:\n", "Not changed:\n") + err, Gtk.MessageType.ERROR)
        run_in_thread(lambda: P.apply(key), done)

    def on_tray_default(self, *_a):
        for k, cb in self.tray_items.items():
            cb.set_active(k in traycfg.DEFAULT)
        self.tray_sep.set_active(0)

    def on_tray_items(self, *_a):
        try:
            traycfg.save([k for k, cb in self.tray_items.items() if cb.get_active()],
                         sep=traycfg.SEPS[max(0, self.tray_sep.get_active())])
        except OSError as e:
            msg(self.get_toplevel(), T("Nicht gespeichert:\n", "Not saved:\n") + str(e), Gtk.MessageType.ERROR)

    def on_tray(self, sw, _p):
        autostart.set_tray_autostart(sw.get_active())
        if sw.get_active():
            autostart.start_tray(sys.argv[0])

    def chooser(self, save):
        d = Gtk.FileChooserDialog(title=T("Exportieren", "Export") if save else T("Importieren", "Import"),
                                  transient_for=self.get_toplevel(),
                                  action=Gtk.FileChooserAction.SAVE if save else Gtk.FileChooserAction.OPEN)
        d.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
                      Gtk.STOCK_SAVE if save else Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        f = Gtk.FileFilter()
        f.set_name("ThinkTune (*.json)")
        f.add_pattern("*.json")
        d.add_filter(f)
        if save:
            d.set_do_overwrite_confirmation(True)
            d.set_current_name("thinktune-%s.json" % time.strftime("%Y-%m-%d"))
        path = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
        d.destroy()
        return path

    def on_export(self, *_a):
        p = self.chooser(True)
        if not p:
            return
        try:
            backupcfg.export(p)
            msg(self.get_toplevel(), T("Gespeichert: %s", "Saved: %s") % p)
        except Exception as e:
            msg(self.get_toplevel(), str(e), Gtk.MessageType.ERROR)

    def on_import(self, *_a):
        p = self.chooser(False)
        if not p:
            return
        try:
            res = backupcfg.import_file(p)
        except Exception as e:
            msg(self.get_toplevel(), T("Import fehlgeschlagen: %s", "Import failed: %s") % e, Gtk.MessageType.ERROR)
            return
        lines = ["%s %s %s" % ("✓" if ok else "✗", part, info) for part, ok, info in res]
        self.show_cur()
        msg(self.get_toplevel(), "\n".join(lines) or "–")


def run_in_thread(fn, cb):
    import threading
    from gi.repository import GLib

    def work():
        try:
            r = fn()
        except Exception as e:
            r = (False, str(e))
        GLib.idle_add(lambda: cb(r) and False)
    threading.Thread(target=work, daemon=True).start()
