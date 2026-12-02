"""Touchpad (Cinnamon oder GNOME, per GSettings)."""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gio
from .common import page, heading, dim
from .i18n import _

SCHEMAS = ["org.cinnamon.desktop.peripherals.touchpad", "org.gnome.desktop.peripherals.touchpad"]
ITEMS = [
    ("tap-to-click", _("Tippen zum Klicken")),
    ("natural-scroll", _("Natuerliches Scrollen (Mac-Richtung)")),
    ("two-finger-scrolling-enabled", _("Scrollen mit zwei Fingern")),
    ("edge-scrolling-enabled", _("Scrollen am Rand")),
    ("horizontal-scrolling", _("Horizontales Scrollen")),
    ("disable-while-typing", _("Beim Tippen deaktivieren")),
    ("speed", _("Geschwindigkeit")),
    ("click-method", _("Klickmethode")),
    ("send-events", _("Touchpad-Betrieb")),
]


class TouchpadPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        box = page(10)
        self.pack_start(box, True, True, 0)
        src = Gio.SettingsSchemaSource.get_default()
        schema = next((x for x in SCHEMAS if src and src.lookup(x, True)), None)
        if not schema:
            box.pack_start(dim(_("Keine Touchpad-Einstellungen von Cinnamon oder GNOME gefunden.")), False, False, 0)
            return
        self.s = Gio.Settings.new(schema)
        keys = self.s.list_keys()
        box.pack_start(heading("Touchpad"), False, False, 0)
        for key, label in ITEMS:
            if key not in keys:
                continue
            t = self.s.get_value(key).get_type_string()
            if t == "b":
                sw = Gtk.Switch(valign=Gtk.Align.CENTER)
                self.s.bind(key, sw, "active", Gio.SettingsBindFlags.DEFAULT)
                box.pack_start(self.row(label, sw), False, False, 0)
            elif t == "d":
                kind, rng = self.s.get_range(key).unpack()
                lo, hi = rng if kind == "range" else (-1.0, 1.0)
                sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, 0.05)
                sc.set_size_request(240, -1)
                sc.set_value(self.s.get_double(key))
                sc.connect("value-changed", lambda w, k=key: self.s.set_double(k, round(w.get_value(), 2)))
                box.pack_start(self.row(label, sc), False, False, 0)
            elif t == "s":
                kind, vals = self.s.get_range(key).unpack()
                if kind != "enum":
                    continue
                cb = Gtk.ComboBoxText()
                for v in vals:
                    cb.append_text(v)
                cur = self.s.get_string(key)
                if cur in vals:
                    cb.set_active(list(vals).index(cur))
                cb.connect("changed", lambda w, k=key: w.get_active_text() and self.s.set_string(k, w.get_active_text()))
                box.pack_start(self.row(label, cb), False, False, 0)

    @staticmethod
    def row(label, widget):
        hb = Gtk.Box(spacing=12)
        hb.pack_start(Gtk.Label(label=label, xalign=0), True, True, 0)
        hb.pack_end(widget, False, False, 0)
        return hb
