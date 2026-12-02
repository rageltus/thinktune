"""Touchpad-Gesten konfigurieren (Cinnamon: org.cinnamon.gestures). Andere Desktops: Hinweis."""
import shutil
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gio, GLib
from .common import page, heading, dim, msg, run_async, install_cmd
from .i18n import _


def x(keys):
    return "EXEC::xdotool key --clearmodifiers %s::end" % keys


SCHEMA = "org.cinnamon.gestures"

# (Rohwert, Anzeigename)
ACTIONS = [
    ("", _("Nichts")),
    ("TOGGLE_EXPO::end", _("Expo (alle Arbeitsflächen)")),
    ("TOGGLE_OVERVIEW::end", _("Fensterübersicht")),
    ("WORKSPACE_NEXT::end", _("Nächste Arbeitsfläche")),
    ("WORKSPACE_PREVIOUS::end", _("Vorherige Arbeitsfläche")),
    ("TOGGLE_DESKTOP::end", _("Schreibtisch zeigen")),
    ("MAXIMIZE::end", _("Maximieren")),
    ("MINIMIZE::end", _("Minimieren")),
    ("MEDIA_PLAY_PAUSE::end", _("Wiedergabe/Pause")),
    (x("alt+Left"), _("Zurück (Browser)")),
    (x("alt+Right"), _("Vor (Browser)")),
    (x("ctrl+plus"), _("Zoom rein (Strg +)")),
    (x("ctrl+minus"), _("Zoom raus (Strg -)")),
]
KINDS = [("swipe-up", _("Wischen hoch")), ("swipe-down", _("Wischen runter")), ("swipe-left", _("Wischen links")),
         ("swipe-right", _("Wischen rechts")), ("pinch-in", _("Pinch zusammen")), ("pinch-out", _("Pinch auseinander")),
         ("tap", _("Tippen"))]
FINGERS = [2, 3, 4, 5]

MAC = {
    "swipe-percent-threshold": 25, "pinch-percent-threshold": 20,
    "pinch-out-2": x("ctrl+plus"), "pinch-in-2": x("ctrl+minus"),
    "swipe-up-3": "TOGGLE_EXPO::end", "swipe-down-3": "TOGGLE_OVERVIEW::end",
    "swipe-left-3": "WORKSPACE_NEXT::end", "swipe-right-3": "WORKSPACE_PREVIOUS::end",
    "pinch-out-3": "TOGGLE_DESKTOP::end", "pinch-in-3": "TOGGLE_OVERVIEW::end",
    "swipe-right-4": x("alt+Left"), "swipe-left-4": x("alt+Right"),
    "swipe-up-4": "MAXIMIZE::end", "swipe-down-4": "MINIMIZE::end",
    "pinch-out-4": "TOGGLE_DESKTOP::end", "pinch-in-4": "TOGGLE_EXPO::end",
    "tap-4": "MEDIA_PLAY_PAUSE::end",
}


def label_of(raw):
    for r, l in ACTIONS:
        if r == raw:
            return _(l)
    return raw


def raw_of(text):
    t = text.strip()
    for r, l in ACTIONS:
        if t == _(l) or t == l:
            return r
    return t            # eigener Befehl (z. B. EXEC::befehl::end)


class GesturesPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        src = Gio.SettingsSchemaSource.get_default()
        if not src or not src.lookup(SCHEMA, True):
            box = page(10)
            self.pack_start(box, True, True, 0)
            box.pack_start(heading(_("Gesten")), False, False, 0)
            box.pack_start(dim(_("Gesten-Einstellungen gibt es hier nur unter Cinnamon. GNOME bringt eigene Gesten mit (Einstellungen -> Maus & Touchpad); fuer andere Desktops eignen sich libinput-gestures oder Touegg.")), False, False, 0)
            return
        self.s = Gio.Settings.new(SCHEMA)
        self.keys = self.s.list_keys()
        self.combos = {}
        self.tool = shutil.which("xdotool")
        root = page(8)
        self.pack_start(root, True, True, 0)

        top = Gtk.Box(spacing=8)
        a = Gtk.Button(label=_("Mac-Stil anwenden"))
        a.get_style_context().add_class("suggested-action")
        a.connect("clicked", self.apply_mac)
        top.pack_start(a, False, False, 0)
        r = Gtk.Button(label=_("Standard"))
        r.connect("clicked", self.reset)
        top.pack_start(r, False, False, 0)
        root.pack_start(top, False, False, 0)
        if not self.tool:
            root.pack_start(dim(_("Fuer Pinch-Zoom und Zurueck/Vor wird 'xdotool' benoetigt.")), False, False, 0)
            ib = Gtk.Button(label=_("xdotool installieren"), halign=Gtk.Align.START)
            ib.connect("clicked", self.install_tool)
            root.pack_start(ib, False, False, 0)

        # Empfindlichkeit
        for key, label in (("swipe-percent-threshold", _("Empfindlichkeit Wischen (%)")),
                           ("pinch-percent-threshold", _("Empfindlichkeit Pinch (%)"))):
            if key not in self.keys:
                continue
            tstr = self.s.get_value(key).get_type_string()
            kind, rng = self.s.get_range(key).unpack()
            lo, hi = (rng if kind == "range" else (5, 100))
            sp = Gtk.SpinButton.new_with_range(float(lo), float(hi), 1)
            sp.set_value(float(self.s.get_value(key).unpack()))
            sp.connect("value-changed", lambda w, k=key, t=tstr: self.s.set_value(
                k, GLib.Variant(t, float(w.get_value()) if t == "d" else int(w.get_value()))))
            row = Gtk.Box(spacing=12)
            row.pack_start(Gtk.Label(label=_(label), xalign=0), True, True, 0)
            row.pack_end(sp, False, False, 0)
            root.pack_start(row, False, False, 0)

        nb = Gtk.Notebook()
        root.pack_start(nb, True, True, 0)
        for n in FINGERS:
            grid = Gtk.Grid(row_spacing=8, column_spacing=12, margin=12)
            i = 0
            for kind_key, kind_label in KINDS:
                key = "%s-%d" % (kind_key, n)
                if key not in self.keys:
                    continue
                grid.attach(Gtk.Label(label=_(kind_label), xalign=0), 0, i, 1, 1)
                cb = Gtk.ComboBoxText.new_with_entry()
                for _r, l in ACTIONS:
                    cb.append_text(_(l))
                cb.get_child().set_width_chars(34)
                cb.get_child().set_text(label_of(self.s.get_string(key)))
                cb.connect("changed", lambda w, k=key: self.s.set_string(k, raw_of(w.get_child().get_text())))
                self.combos[key] = cb
                grid.attach(cb, 1, i, 1, 1)
                i += 1
            if i == 0:
                continue
            grid.attach(dim(_("Eigene Befehle: EXEC::befehl::end (Text einfach ins Feld schreiben).")), 0, i, 2, 1)
            nb.append_page(grid, Gtk.Label(label=_("%d Finger") % n))

    def refresh(self):
        for key, cb in self.combos.items():
            cb.get_child().set_text(label_of(self.s.get_string(key)))

    def install_tool(self, *_a):
        cmd = install_cmd(["xdotool"])
        if not cmd:
            msg(self.get_toplevel(), _("xdotool bitte mit dem Paketmanager installieren."), Gtk.MessageType.ERROR)
            return

        def done(rc, o, e):
            if rc == 0:
                self.tool = shutil.which("xdotool")
                msg(self.get_toplevel(), _("Installiert. ThinkTune neu starten."))
            else:
                msg(self.get_toplevel(), _("xdotool nicht installiert:\n") + e, Gtk.MessageType.ERROR)
        run_async(cmd, done, 300)

    def apply_mac(self, *_a):
        if "enabled" in self.keys:
            self.s.set_boolean("enabled", True)
        for k, v in MAC.items():
            if k not in self.keys:
                continue
            if isinstance(v, int):
                t = self.s.get_value(k).get_type_string()
                self.s.set_value(k, GLib.Variant(t, float(v) if t == "d" else v))
            else:
                self.s.set_string(k, v)
        self.refresh()
        msg(self.get_toplevel(), _("Mac-Stil-Gesten gesetzt."))

    def reset(self, *_a):
        for k in self.keys:
            self.s.reset(k)
        self.refresh()
        msg(self.get_toplevel(), _("Auf Cinnamon-Standard zurueckgesetzt."))
