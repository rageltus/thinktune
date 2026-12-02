"""Dual-Boot mit Windows: Uhrzeit, Schnellstart, NTFS-Partitionen."""
import subprocess
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from .common import page, heading, dim, msg, run_async
from .i18n import _


def out(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=15).stdout.strip()
    except Exception:
        return ""


class DualBootPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        box = page(10)
        self.pack_start(box, True, True, 0)
        self.busy = False
        box.pack_start(heading(_("Uhrzeit (Linux + Windows)")), False, False, 0)
        box.pack_start(dim(_("Windows speichert die Zeit der Hardware-Uhr als Ortszeit, Linux als UTC. "
                           "Ohne Abgleich geht die Uhr nach dem Wechsel um 1–2 Stunden falsch. "
                           "Der einfachste Weg: Linux nutzt ebenfalls Ortszeit.")), False, False, 0)
        row = Gtk.Box(spacing=10)
        row.pack_start(Gtk.Label(label=_("Hardware-Uhr als Ortszeit (wie Windows)"), xalign=0), False, False, 0)
        self.sw = Gtk.Switch(active=out(["timedatectl", "show", "-p", "LocalRTC", "--value"]) == "yes")
        self.sw.connect("notify::active", self.toggle)
        row.pack_start(self.sw, False, False, 0)
        box.pack_start(row, False, False, 0)
        box.pack_start(Gtk.Separator(), False, False, 4)
        box.pack_start(heading(_("Windows-Schnellstart")), False, False, 0)
        box.pack_start(dim(_("In Windows abschalten, sonst bleibt die Windows-Partition gesperrt und Linux "
                           "kann sie nur lesen: Energieoptionen -> Netzschalter-Verhalten -> "
                           "'Schnellstart aktivieren' ausschalten (oder als Admin: powercfg /h off).")), False, False, 0)
        box.pack_start(heading(_("Windows-Partitionen")), False, False, 0)
        parts = [l for l in out(["lsblk", "-o", "NAME,FSTYPE,SIZE,MOUNTPOINT", "-n"]).splitlines() if "ntfs" in l]
        box.pack_start(Gtk.Label(label="\n".join(parts) or _("Keine NTFS-Partition gefunden."), xalign=0, selectable=True),
                       False, False, 0)

    def toggle(self, sw, _p):
        if self.busy:
            return
        want = sw.get_active()
        run_async(["pkexec", "timedatectl", "set-local-rtc", "1" if want else "0", "--adjust-system-clock"],
                  lambda rc, o, e: self.done(sw, want, rc == 0, e), 30)

    def done(self, sw, want, ok, err):
        if not ok:
            self.busy = True
            sw.set_active(not want)
            self.busy = False
            msg(self.get_toplevel(), _("Nicht geaendert:\n") + (err or _("Abgebrochen.")), Gtk.MessageType.ERROR)
