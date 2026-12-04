"""Kamera & Mikrofon: welche Programme sie gerade nutzen (live, ohne root)."""
import glob
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib
from .common import page, heading, dim
from .i18n import T
from . import privacy, traycfg


def fmt_users(users):
    if not users:
        return T("niemand", "nobody")
    return "\n".join("%s%s" % (n, "  (PID %d)" % p if p else "") for p, n in users)


class PrivacyPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        box = page(10)
        self.pack_start(box, True, True, 0)
        box.pack_start(heading(T("Kamera & Mikrofon", "Camera & microphone")), False, False, 0)
        box.pack_start(dim(T("Zeigt live, welche Programme Kamera oder Mikrofon gerade benutzen. Die Kamera hat eine "
                             "Leuchte, das Mikrofon nicht – hier siehst du beides. Erkannt werden Programme dieses "
                             "Benutzers (Kamera) bzw. alle Aufnahmen über PulseAudio/PipeWire (Mikrofon).",
                             "Shows live which programs are using the camera or microphone. The camera has a light, "
                             "the microphone does not – here you see both. Detects programs of this user (camera) "
                             "and all recordings via PulseAudio/PipeWire (microphone).")), False, False, 0)
        grid = Gtk.Grid(column_spacing=16, row_spacing=8)
        self.cam = Gtk.Label(xalign=0, selectable=True)
        self.mic = Gtk.Label(xalign=0, selectable=True)
        for i, (t, w) in enumerate(((T("Kamera:", "Camera:"), self.cam), (T("Mikrofon:", "Microphone:"), self.mic))):
            lab = Gtk.Label(xalign=0, valign=Gtk.Align.START)
            lab.set_markup("<b>%s</b>" % t)
            grid.attach(lab, 0, i, 1, 1)
            grid.attach(w, 1, i, 1, 1)
        box.pack_start(grid, False, False, 0)
        n = len(glob.glob("/dev/video*"))
        box.pack_start(dim(T("Kamera-Geräte: %d", "Camera devices: %d") % n), False, False, 0)
        box.pack_start(Gtk.Separator(), False, False, 4)
        box.pack_start(dim(T("Benachrichtigung beim Start einer Nutzung: Seite Warnungen. Anzeige im Panel: Profile → "
                             "Symbol im Panel → „%s“." % traycfg.name("privacy"),
                             "Notification when a use starts: Warnings page. Show in panel: Profiles → Panel icon → "
                             "'%s'." % traycfg.name("privacy"))), False, False, 0)
        self.refresh()
        GLib.timeout_add_seconds(2, self.refresh)

    def refresh(self):
        if not self.get_mapped() and getattr(self, "_seen", False):
            return True
        self._seen = True
        self.cam.set_text(fmt_users(privacy.camera_users()))
        self.mic.set_text(fmt_users(privacy.mic_users()))
        return True
