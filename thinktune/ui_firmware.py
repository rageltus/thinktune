"""Firmware-Updates ueber fwupd (LVFS): BIOS, Thunderbolt, SSD u. a."""
import shutil
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from . import sysinfo as S
from .common import page, heading, dim, msg, run_async, textview, install_cmd
from .i18n import T


class FirmwarePage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        box = page(10)
        self.pack_start(box, True, True, 0)
        box.pack_start(heading(T("Firmware (fwupd)", "Firmware (fwupd)")), False, False, 0)
        box.pack_start(dim(T(
            "Lenovo liefert BIOS- und Geräte-Updates über den Linux Vendor Firmware Service (LVFS). "
            "Datenschutz: Es werden nur Update-Listen geladen. Die Frage nach einem Erfolgsbericht kannst du im Terminal mit Nein beantworten. "
            "Updates nur am Netzteil installieren und das Gerät währenddessen nicht ausschalten.",
            "Lenovo ships BIOS and device updates via the Linux Vendor Firmware Service (LVFS). "
            "Privacy: only update lists are downloaded. You can answer No when the terminal asks to upload a report. "
            "Install updates on AC power only and do not switch off the device meanwhile.")), False, False, 0)
        bar = Gtk.Box(spacing=8)
        if not shutil.which("fwupdmgr"):
            cmd = install_cmd(["fwupd"])
            b = Gtk.Button(label=T("fwupd installieren", "Install fwupd"))
            b.set_sensitive(bool(cmd))
            b.connect("clicked", lambda *_a: run_async(cmd, lambda rc, o, e: msg(
                self.get_toplevel(), T("Installiert. ThinkTune neu starten.", "Installed. Restart ThinkTune.")
                if rc == 0 else e)))
            bar.pack_start(b, False, False, 0)
        else:
            for label, fn in ((T("Geräte anzeigen", "Show devices"), self.devices),
                              (T("Nach Updates suchen", "Check for updates"), self.check),
                              (T("Updates installieren", "Install updates"), self.install)):
                b = Gtk.Button(label=label)
                b.connect("clicked", fn)
                bar.pack_start(b, False, False, 0)
        box.pack_start(bar, False, False, 0)
        self.tv, sw = textview()
        box.pack_start(sw, True, True, 0)

    def show(self, text):
        self.tv.get_buffer().set_text(text)

    def run(self, cmd, timeout=600):
        self.show(T("Läuft …", "Running …"))
        run_async(cmd, lambda rc, o, e: self.show((o or "") + (("\n" + e) if e else "")), timeout)

    def devices(self, *_a):
        self.run(["fwupdmgr", "get-devices", "--no-unreported-check"])

    def check(self, *_a):
        self.run(["sh", "-c", "pkexec fwupdmgr refresh --force >/dev/null 2>&1; "
                              "fwupdmgr get-updates --no-unreported-check 2>&1"])

    def install(self, *_a):
        if S.on_ac() is False:
            msg(self.get_toplevel(), T("Bitte zuerst das Netzteil anschließen.", "Please connect AC power first."),
                Gtk.MessageType.WARNING)
            return
        term = next((t for t in ("x-terminal-emulator", "gnome-terminal", "konsole", "xfce4-terminal", "xterm")
                     if shutil.which(t)), None)
        if not term:
            msg(self.get_toplevel(), T("Kein Terminal gefunden. Bitte von Hand ausführen: fwupdmgr update",
                                       "No terminal found. Please run manually: fwupdmgr update"))
            return
        # Im Terminal, damit du jede Rueckfrage selbst beantwortest (auch: Bericht hochladen -> Nein).
        inner = "fwupdmgr update --no-unreported-check; echo; printf 'Enter …'; read x"
        args = [term, "--", "sh", "-c", inner] if term == "gnome-terminal" else [term, "-e", "sh", "-c", inner]
        import subprocess
        subprocess.Popen(args)
