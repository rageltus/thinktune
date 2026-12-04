"""System: Modell, BIOS, Temperaturen, Luefter."""
import glob, os, platform, re, subprocess
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib
from .common import page, heading, dim
from .i18n import _, T
from . import sysinfo as S


def rd(path):
    try:
        with open(path, errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def cpu_model():
    m = re.search(r"model name\s*:\s*(.+)", rd("/proc/cpuinfo"))
    return m.group(1) if m else "?"


def ram():
    m = S.mem()
    if not m:
        return "?"
    txt = T("%.1f von %.1f GB belegt (%.0f %%)", "%.1f of %.1f GB used (%.0f %%)") % (m["used"], m["total"],
                                                                                    m["percent"])
    if m["swap_percent"] is not None:
        txt += T(", Swap %.1f von %.1f GB", ", swap %.1f of %.1f GB") % (m["swap_used"], m["swap_total"])
    return txt


def temps():
    out = []
    for h in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        name = rd(h + "/name")
        vals = []
        for t in glob.glob(h + "/temp*_input"):
            try:
                vals.append(int(rd(t)) / 1000)
            except ValueError:
                pass
        if vals:
            out.append("%s %.0f °C" % (name, max(vals)))
    return ", ".join(out) or "-"


def fan():
    m = re.search(r"speed:\s*(\d+)", rd("/proc/acpi/ibm/fan"))
    return _("%s U/min") % m.group(1) if m else "-"


def uptime():
    try:
        s = float(rd("/proc/uptime").split()[0])
        return "%dh %02dmin" % (s // 3600, (s % 3600) // 60)
    except (ValueError, IndexError):
        return "?"


class SystemPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        box = page(12)
        self.pack_start(box, True, True, 0)
        box.pack_start(heading(_("Dieses Geraet")), False, False, 0)
        self.info = Gtk.Label(xalign=0, selectable=True)
        box.pack_start(self.info, False, False, 0)
        bb = Gtk.Box(spacing=8)
        b = Gtk.Button(label=_("Startzeit messen"))
        b.connect("clicked", self.boot)
        bb.pack_start(b, False, False, 0)
        box.pack_start(bb, False, False, 0)
        self.boot_lbl = Gtk.Label(xalign=0, selectable=True)
        box.pack_start(self.boot_lbl, False, False, 0)
        self.refresh()
        GLib.timeout_add_seconds(3, self.refresh)

    def refresh(self):
        d = "/sys/class/dmi/id/"
        gov = rd("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor") or "?"
        try:
            mhz = int(rd("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq")) // 1000
        except ValueError:
            mhz = 0
        lines = [
            _("Modell:       %s %s") % (rd(d + "sys_vendor"), rd(d + "product_version") or rd(d + "product_name")),
            "BIOS:         %s (%s)" % (rd(d + "bios_version") or "?", rd(d + "bios_date") or "?"),
            "Kernel:       %s" % platform.release(),
            _("Prozessor:    %s") % cpu_model(),
            _("Takt/Governor: %s MHz / %s") % (mhz or "?", gov),
            _("Arbeitsspeicher: %s") % ram(),
            _("Temperaturen: %s") % temps(),
            _("Luefter:      %s") % fan(),
            _("Laufzeit:     %s") % uptime(),
        ]
        self.info.set_text("\n".join(lines))
        return True

    def boot(self, *_a):
        try:
            r = subprocess.run(["systemd-analyze"], capture_output=True, text=True, timeout=30)
            self.boot_lbl.set_text(r.stdout.strip() or r.stderr.strip())
        except Exception as e:
            self.boot_lbl.set_text(str(e))
