"""Festplatte/SSD: Gesundheit (smartctl) und Platz."""
import re, shutil, subprocess
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from .common import page, heading, dim, msg, run_async, install_cmd, textview
from .i18n import _

KEY = re.compile(r"overall-health|PASSED|FAILED|Percentage Used|Wear|Reallocated|Power_On_Hours|"
                 r"Power On Hours|Temperature|Available Spare|Media_Wearout|Pending|Uncorrect|Unsafe Shutdowns|"
                 r"Data Units Written|Total_LBAs_Written", re.I)


def disks():
    try:
        o = subprocess.run(["lsblk", "-dn", "-o", "NAME,TYPE,SIZE,MODEL"], capture_output=True, text=True).stdout
    except OSError:
        return []
    return [l.split(None, 3) for l in o.splitlines() if " disk " in l]


def usage(path):
    try:
        u = shutil.disk_usage(path)
        return _("%s: %.1f von %.1f GB belegt (%.0f GB frei)") % (path, u.used / 1e9, u.total / 1e9, u.free / 1e9)
    except OSError:
        return ""


class DiskPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        box = page(10)
        self.pack_start(box, True, True, 0)
        box.pack_start(heading(_("Speicherplatz")), False, False, 0)
        box.pack_start(Gtk.Label(label="\n".join(filter(None, [usage("/"), usage("/home")])), xalign=0), False, False, 0)
        box.pack_start(heading(_("Gesundheit (SMART)")), False, False, 0)
        if not shutil.which("smartctl"):
            b = Gtk.Button(label=_("smartmontools installieren"), halign=Gtk.Align.START)
            b.connect("clicked", lambda *_a: run_async(
                install_cmd(["smartmontools"]) or ["false"],
                lambda rc, o, e: msg(self.get_toplevel(), _("Installiert. ThinkTune neu starten.") if rc == 0 else e)))
            box.pack_start(b, False, False, 0)
            return
        self.cb = Gtk.ComboBoxText()
        self.devs = disks()
        for d in self.devs:
            self.cb.append_text("/dev/%s  %s  %s" % (d[0], d[2], d[3] if len(d) > 3 else ""))
        if self.devs:
            self.cb.set_active(0)
        hb = Gtk.Box(spacing=8)
        hb.pack_start(self.cb, False, False, 0)
        b = Gtk.Button(label=_("Pruefen"))
        b.connect("clicked", self.check)
        hb.pack_start(b, False, False, 0)
        self.full = Gtk.CheckButton(label=_("alle Werte"))
        hb.pack_start(self.full, False, False, 0)
        box.pack_start(hb, False, False, 0)
        self.tv, sw = textview()
        box.pack_start(sw, True, True, 0)

    def check(self, *_a):
        i = self.cb.get_active()
        if i < 0:
            return
        self.tv.get_buffer().set_text(_("Pruefe …"))
        run_async(["pkexec", "smartctl", "-H", "-A", "/dev/" + self.devs[i][0]], self.show, 60)

    def show(self, rc, o, e):
        lines = o.splitlines()
        if not self.full.get_active():
            lines = [l for l in lines if KEY.search(l)] or lines
        self.tv.get_buffer().set_text("\n".join(lines) + (("\n" + e) if e.strip() else ""))
