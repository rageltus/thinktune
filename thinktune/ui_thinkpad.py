"""ThinkPad-spezifisch: Tastaturbeleuchtung, Deckel/Tasten, Luefter, Schlafmodus, Fingerabdruck."""
import os, re, subprocess
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gio, GLib
from .common import page, heading, dim
from .i18n import _

POWER_SCHEMA = "org.cinnamon.settings-daemon.plugins.power"
POWER_SCHEMAS = ["org.cinnamon.settings-daemon.plugins.power", "org.gnome.settings-daemon.plugins.power"]
POWER_KEYS = [("power-button-action", _("Ein-/Aus-Taste")), ("lid-close-ac-action", _("Deckel zuklappen (Netzteil)")),
              ("lid-close-battery-action", _("Deckel zuklappen (Akku)")),
              ("button-power", _("Ein-/Aus-Taste")),
              ("critical-battery-action", _("Akku kritisch"))]
ACTIONS = ["nothing", "blank", "suspend", "shutdown", "hibernate"]
LABEL = {"nothing": _("nichts"), "blank": _("Bildschirm aus"), "suspend": "Standby",
         "shutdown": _("Herunterfahren"), "hibernate": _("Ruhezustand"), "interactive": _("nachfragen")}


def rd(p):
    try:
        with open(p, errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


class KbdBacklight:
    """Tastaturbeleuchtung ueber UPower (ohne Root)."""
    def __init__(self):
        self.p = None
        try:
            self.p = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SYSTEM, 0, None, "org.freedesktop.UPower",
                "/org/freedesktop/UPower/KbdBacklight", "org.freedesktop.UPower.KbdBacklight", None)
            self.max = self.p.call_sync("GetMaxBrightness", None, 0, 2000, None).unpack()[0]
            self.cur = self.p.call_sync("GetBrightness", None, 0, 2000, None).unpack()[0]
        except Exception:
            self.p = None

    def set(self, v):
        self.p.call_sync("SetBrightness", GLib.Variant("(i)", (v,)), 0, 2000, None)


class ThinkpadPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        sw = Gtk.ScrolledWindow()
        self.pack_start(sw, True, True, 0)
        box = page(10)
        sw.add(box)

        box.pack_start(heading(_("Tastaturbeleuchtung")), False, False, 0)
        kb = KbdBacklight()
        if kb.p:
            hb = Gtk.Box(spacing=8)
            names = [_("Aus"), _("Niedrig"), _("Hoch")] if kb.max == 2 else [str(i) for i in range(kb.max + 1)]
            first = None
            for i in range(kb.max + 1):
                r = Gtk.RadioButton.new_with_label_from_widget(first, names[i] if i < len(names) else str(i))
                first = first or r
                r.set_active(i == kb.cur)
                r.connect("toggled", lambda w, v=i: w.get_active() and kb.set(v))
                hb.pack_start(r, False, False, 0)
            box.pack_start(hb, False, False, 0)
        else:
            box.pack_start(dim(_("Keine steuerbare Tastaturbeleuchtung gefunden (Modell ohne Beleuchtung?).")),
                           False, False, 0)

        box.pack_start(Gtk.Separator(), False, False, 4)
        box.pack_start(heading(_("Deckel und Tasten")), False, False, 0)
        src = Gio.SettingsSchemaSource.get_default()
        pschema = next((x for x in POWER_SCHEMAS if src and src.lookup(x, True)), None)
        if pschema:
            s = Gio.Settings.new(pschema)
            keys = s.list_keys()
            for key, label in POWER_KEYS:
                if key not in keys:
                    continue
                kind, vals = s.get_range(key).unpack()
                opts = list(vals) if kind == "enum" else ACTIONS
                cb = Gtk.ComboBoxText()
                for v in opts:
                    cb.append_text(LABEL.get(v, v))
                cur = s.get_string(key)
                if cur in opts:
                    cb.set_active(opts.index(cur))
                cb.connect("changed", lambda w, k=key, o=opts: w.get_active() >= 0 and s.set_string(k, o[w.get_active()]))
                row = Gtk.Box(spacing=12)
                row.pack_start(Gtk.Label(label=label, xalign=0), True, True, 0)
                row.pack_end(cb, False, False, 0)
                box.pack_start(row, False, False, 0)
        else:
            box.pack_start(dim(_("Keine Energieeinstellungen von Cinnamon oder GNOME gefunden.")), False, False, 0)

        box.pack_start(Gtk.Separator(), False, False, 4)
        box.pack_start(heading(_("Hardware-Status")), False, False, 0)
        self.info = Gtk.Label(xalign=0, selectable=True)
        box.pack_start(self.info, False, False, 0)
        self.refresh()
        GLib.timeout_add_seconds(3, self.refresh)

    def refresh(self):
        fan = rd("/proc/acpi/ibm/fan")
        m = re.search(r"speed:\s*(\d+)", fan)
        st = re.search(r"status:\s*(\w+)", fan)
        mem = rd("/sys/power/mem_sleep")
        try:
            usb = subprocess.run(["lsusb"], capture_output=True, text=True, timeout=5).stdout
        except Exception:
            usb = ""
        fp = [l for l in usb.splitlines() if re.search(r"fingerprint|validity|synaptics.*(0011|0017|00)|138a:", l, re.I)]
        lines = [
            _("Luefter:        %s") % ((_("%s U/min (%s)") % (m.group(1), st.group(1) if st else "?")) if m else _("nicht lesbar (thinkpad_acpi?)")),
            _("Schlafmodus:    %s   (deep = Standby mit geringem Verbrauch)") % (mem or "?"),
            _("Fingerabdruck:  %s") % (fp[0].split("ID", 1)[-1].strip() if fp else _("kein Leser gefunden")),
        ]
        if fp:
            lines.append(_("                Der interne Leser (Validity/Synaptics VFS) wird unter Linux meist nicht unterstuetzt."))
        self.info.set_text("\n".join(lines))
        return True
