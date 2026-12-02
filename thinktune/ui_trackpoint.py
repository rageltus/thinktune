"""TrackPoint (X11, per xinput)."""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from .common import page, heading, dim
from .i18n import _

from .trackpoint import CFG, DEFAULT, load, save, device, prop, apply  # noqa: F401


class TrackpointPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        box = page(12)
        self.pack_start(box, True, True, 0)
        self.c = load()
        dev = device()
        box.pack_start(dim(dev or _("Kein TrackPoint gefunden (nur X11, xinput noetig).")), False, False, 0)
        box.pack_start(heading(_("Geschwindigkeit")), False, False, 0)
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -1.0, 1.0, 0.05)
        self.scale.set_value(self.c["speed"])
        self.scale.add_mark(0.0, Gtk.PositionType.BOTTOM, _("Standard"))
        self.scale.connect("value-changed", self.changed)
        box.pack_start(self.scale, False, False, 0)
        box.pack_start(heading(_("Beschleunigung")), False, False, 0)
        hb = Gtk.Box(spacing=12)
        self.r_ad = Gtk.RadioButton.new_with_label(None, _("Adaptiv"))
        self.r_fl = Gtk.RadioButton.new_with_label_from_widget(self.r_ad, _("Flach (praezise)"))
        (self.r_fl if self.c["profile"] == "flat" else self.r_ad).set_active(True)
        for r in (self.r_ad, self.r_fl):
            r.connect("toggled", self.changed)
            hb.pack_start(r, False, False, 0)
        box.pack_start(hb, False, False, 0)
        self.cb = Gtk.CheckButton(label=_("Scrollen mit mittlerer Taste"))
        self.cb.set_active(self.c["scroll"])
        self.cb.connect("toggled", self.changed)
        box.pack_start(self.cb, False, False, 0)
        reset = Gtk.Button(label=_("Standard"), halign=Gtk.Align.START)
        reset.connect("clicked", self.reset)
        box.pack_start(reset, False, False, 0)
        box.pack_start(dim(_("Aenderungen wirken sofort und werden bei jedem Anmelden erneut gesetzt.")),
                       False, False, 0)

    def changed(self, *_a):
        self.c = {"speed": round(self.scale.get_value(), 2),
                  "profile": "flat" if self.r_fl.get_active() else "adaptive",
                  "scroll": self.cb.get_active()}
        apply(self.c)
        save(self.c)

    def reset(self, *_a):
        self.scale.set_value(0.0)
        self.r_ad.set_active(True)
        self.cb.set_active(True)
        self.changed()
