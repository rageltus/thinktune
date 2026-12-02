"""Luefter: Anzeige und Steuerung ueber thinkfan (optional, mit Sicherheitsnetz)."""
import os, shutil, subprocess, tempfile
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib
from .common import page, heading, dim, msg, run_async, install_cmd
from .i18n import _

from .sysinfo import FAN, fan_status, cpu_temp
from .fanctl import PROFILES, CONF, MODPROBE, make_conf, control_enabled, APPLY_SNIPPET, OFF_SNIPPET

LABELS = [("quiet", "Leise"), ("balanced", "Ausgewogen"), ("cool", "Kuehl")]


class FanPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        box = page(10)
        self.pack_start(box, True, True, 0)
        box.pack_start(heading(_("Luefter")), False, False, 0)
        self.status = Gtk.Label(xalign=0, selectable=True)
        box.pack_start(self.status, False, False, 0)
        box.pack_start(Gtk.Separator(), False, False, 4)
        box.pack_start(heading(_("Luefterkurve (thinkfan)")), False, False, 0)
        warn = Gtk.Label(xalign=0, wrap=True, use_markup=True)
        warn.set_markup("<b>%s</b> %s" % (_("Achtung:"), _(
            "Eine zu leise Kurve kann das Geraet heisser werden lassen. Die Profile hier sind konservativ "
            "(volle Drehzahl spaetestens bei 66-84 Grad). Mit dem Knopf unten gibst du die Steuerung "
            "jederzeit an die Firmware zurueck.")))
        box.pack_start(warn, False, False, 0)
        self.hint = Gtk.Label(xalign=0, wrap=True)
        box.pack_start(self.hint, False, False, 0)
        row = Gtk.Box(spacing=8)
        self.combo = Gtk.ComboBoxText()
        for k, t in LABELS:
            self.combo.append(k, _(t))
        self.combo.set_active_id("balanced")
        self.combo.connect("changed", self.show_curve)
        row.pack_start(Gtk.Label(label=_("Profil:")), False, False, 0)
        row.pack_start(self.combo, False, False, 0)
        box.pack_start(row, False, False, 0)
        self.curve = Gtk.Label(xalign=0)
        box.pack_start(self.curve, False, False, 0)
        bar = Gtk.Box(spacing=8)
        self.b_install = Gtk.Button(label=_("thinkfan installieren"))
        self.b_install.connect("clicked", self.on_install)
        self.b_ctrl = Gtk.Button(label=_("Luefter-Steuerung freischalten (Neustart noetig)"))
        self.b_ctrl.connect("clicked", self.on_ctrl)
        self.b_apply = Gtk.Button(label=_("Profil anwenden"))
        self.b_apply.connect("clicked", self.on_apply)
        self.b_off = Gtk.Button(label=_("Zurueck zur Firmware-Steuerung"))
        self.b_off.connect("clicked", self.on_off)
        for b in (self.b_install, self.b_ctrl, self.b_apply, self.b_off):
            bar.pack_start(b, False, False, 0)
        box.pack_start(bar, False, False, 0)
        self.show_curve()
        self.refresh()
        GLib.timeout_add_seconds(2, self.refresh)

    def refresh(self):
        if not self.get_mapped() and getattr(self, "_seen", False):
            return True
        self._seen = True
        st = fan_status()
        t = cpu_temp()
        self.status.set_text("%s: %s     %s: %s     %s: %s °C" % (
            _("Drehzahl"), (st.get("speed", "?") + " rpm") if st else _("nicht verfuegbar"),
            _("Stufe"), st.get("level", "?"), _("CPU"), t if t is not None else "?"))
        have = bool(shutil.which("thinkfan"))
        ctrl = control_enabled()
        active = subprocess.run(["systemctl", "is-active", "--quiet", "thinkfan"]).returncode == 0
        self.b_install.set_visible(not have)
        self.b_ctrl.set_visible(have and not ctrl)
        self.b_apply.set_visible(have and ctrl)
        self.b_off.set_visible(have and active)
        self.combo.set_sensitive(have and ctrl)
        if not os.path.exists(FAN):
            self.hint.set_text(_("Keine Luefter-Schnittstelle gefunden (kein ThinkPad oder thinkpad_acpi fehlt)."))
        elif not have:
            self.hint.set_text(_("thinkfan ist nicht installiert."))
        elif not ctrl:
            self.hint.set_text(_("Die Steuerung ist im Kernel noch gesperrt. Freischalten, dann neu starten."))
        else:
            self.hint.set_text(_("thinkfan laeuft.") if active else _("thinkfan ist bereit, aber nicht aktiv."))
        return True

    def show_curve(self, *_a):
        key = self.combo.get_active_id() or "balanced"
        self.curve.set_text(_("Stufen (Grad -> Stufe): ") + "  ".join(
            "%d°+ → %d" % (a if l else 0, l) for l, a, b in PROFILES[key]))

    def on_install(self, *_a):
        cmd = install_cmd(["thinkfan"])
        if not cmd:
            msg(self.get_toplevel(), _("Paketmanager unbekannt. Bitte thinkfan manuell installieren."),
                Gtk.MessageType.ERROR)
            return
        run_async(cmd, lambda rc, o, e: (msg(self.get_toplevel(), _("Installiert.") if rc == 0 else e,
                                            Gtk.MessageType.INFO if rc == 0 else Gtk.MessageType.ERROR),
                                         self.refresh()))

    def on_ctrl(self, *_a):
        script = 'printf "options thinkpad_acpi fan_control=1\\n" > "$1"'
        run_async(["pkexec", "sh", "-c", script, "sh", MODPROBE], lambda rc, o, e: msg(
            self.get_toplevel(), _("Gesetzt. Bitte neu starten, danach hier ein Profil anwenden.") if rc == 0 else e,
            Gtk.MessageType.INFO if rc == 0 else Gtk.MessageType.ERROR), 60)

    def on_apply(self, *_a):
        key = self.combo.get_active_id() or "balanced"
        fd, tmp = tempfile.mkstemp(suffix=".yaml")
        with os.fdopen(fd, "w") as f:
            f.write(make_conf(key))
        os.chmod(tmp, 0o644)
        run_async(["pkexec", "sh", "-c", APPLY_SNIPPET, "sh", tmp], lambda rc, o, e: (
            os.unlink(tmp), msg(self.get_toplevel(), _("Profil aktiv.") if rc == 0 else
                                _("Nicht geaendert:\n") + (e or _("Abgebrochen.")),
                                Gtk.MessageType.INFO if rc == 0 else Gtk.MessageType.ERROR), self.refresh()), 60)

    def on_off(self, *_a):
        run_async(["pkexec", "sh", "-c", OFF_SNIPPET], lambda rc, o, e: (
            msg(self.get_toplevel(), _("Firmware steuert den Luefter wieder.") if rc == 0 else e,
                Gtk.MessageType.INFO if rc == 0 else Gtk.MessageType.ERROR), self.refresh()), 60)
