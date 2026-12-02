"""Sicherung: Timeshift-Snapshots (nur System)."""
import shutil, subprocess
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from .common import page, heading, dim, msg, run_async, install_cmd, textview
from .i18n import _


class BackupPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        box = page(10)
        self.pack_start(box, True, True, 0)
        box.pack_start(heading(_("System-Snapshots (Timeshift)")), False, False, 0)
        box.pack_start(dim(_("Rueckweg nach einem kaputten Update. Sichert das System, nicht deine Dateien. "
                           "Beim ersten Mal in Timeshift das Ziel waehlen (RSYNC, System-Partition).")), False, False, 0)
        if not shutil.which("timeshift"):
            b = Gtk.Button(label=_("Timeshift installieren"), halign=Gtk.Align.START)
            b.connect("clicked", lambda *_a: run_async(
                install_cmd(["timeshift"]) or ["false"],
                lambda rc, o, e: msg(self.get_toplevel(), _("Installiert. ThinkTune neu starten.") if rc == 0 else e)))
            box.pack_start(b, False, False, 0)
            return
        bb = Gtk.Box(spacing=8)
        for label, fn in [(_("Snapshot jetzt erstellen"), self.create), (_("Snapshots anzeigen"), self.listing),
                          (_("Timeshift oeffnen"), self.open_ts)]:
            b = Gtk.Button(label=label)
            b.connect("clicked", fn)
            bb.pack_start(b, False, False, 0)
        box.pack_start(bb, False, False, 0)
        self.tv, sw = textview()
        box.pack_start(sw, True, True, 0)

    def show(self, rc, out, err):
        self.tv.get_buffer().set_text((out + "\n" + err).strip() or _("(keine Ausgabe)"))

    def create(self, *_a):
        self.tv.get_buffer().set_text(_("Erstelle Snapshot … (kann einige Minuten dauern)"))
        run_async(["pkexec", "timeshift", "--create", "--comments", "ThinkTune", "--scripted"], self.show)

    def listing(self, *_a):
        run_async(["pkexec", "timeshift", "--list", "--scripted"], self.show, 120)

    def open_ts(self, *_a):
        for n in ("timeshift-launcher", "timeshift-gtk"):
            if shutil.which(n):
                subprocess.Popen([n])
                return
        msg(self.get_toplevel(), _("Timeshift-Oberflaeche nicht gefunden."), Gtk.MessageType.ERROR)
