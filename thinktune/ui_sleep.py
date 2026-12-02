"""Standby-Diagnose: Schlafmodus, Aufwecker, Akkuverlust pro Standby."""
import os, tempfile, time
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from . import sleeplog as L
from .common import page, heading, dim, msg, run_async
from .i18n import T


class SleepPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        sw = Gtk.ScrolledWindow()
        self.pack_start(sw, True, True, 0)
        box = page(10)
        sw.add(box)
        box.pack_start(heading(T("Schlafmodus", "Sleep mode")), False, False, 0)
        act, avail = L.sleep_mode()
        if act == "deep":
            txt = T("deep (S3) – sparsam, empfohlen.", "deep (S3) – frugal, recommended.")
        elif act == "s2idle":
            txt = T("s2idle – braucht im Standby mehr Strom. 'deep' ist hier %s. In TLP: MEM_SLEEP_ON_BAT=deep.",
                    "s2idle – uses more power while suspended. 'deep' is %s here. In TLP: MEM_SLEEP_ON_BAT=deep.") % (
                T("verfügbar", "available") if "deep" in avail else T("nicht verfügbar", "not available"))
        else:
            txt = T("unbekannt", "unknown")
        box.pack_start(Gtk.Label(label=txt, xalign=0, wrap=True), False, False, 0)

        box.pack_start(Gtk.Separator(), False, False, 4)
        box.pack_start(heading(T("Geräte, die aufwecken dürfen", "Devices allowed to wake the system")),
                       False, False, 0)
        devs = L.wakeup_devices()
        box.pack_start(Gtk.Label(label="\n".join("%-6s %s" % (d, p) for d, _s, p in devs) or "–",
                                 xalign=0, selectable=True), False, False, 0)
        box.pack_start(dim(T("Typisch: LID (Deckel), SLPB, XHC (USB). Ein USB-Gerät, das ständig aufweckt, "
                             "leert den Akku über Nacht.", "Typical: LID, SLPB, XHC (USB). A USB device that keeps "
                             "waking the system drains the battery overnight.")), False, False, 0)

        box.pack_start(Gtk.Separator(), False, False, 4)
        box.pack_start(heading(T("Akkuverlust im Standby", "Battery drain while suspended")), False, False, 0)
        box.pack_start(dim(T("Dazu wird ein kleines Protokoll-Skript in systemd eingehängt. Es schreibt vor und nach "
                             "jedem Standby den Akkustand nach %s – nur lokal.",
                             "This adds a small logging hook to systemd. It writes the battery level before and "
                             "after every suspend to %s – local only.") % L.LOG), False, False, 0)
        bb = Gtk.Box(spacing=8)
        self.b_on = Gtk.Button(label=T("Protokoll einschalten", "Enable logging"))
        self.b_on.connect("clicked", self.on_install)
        self.b_off = Gtk.Button(label=T("Protokoll ausschalten", "Disable logging"))
        self.b_off.connect("clicked", self.on_remove)
        rf = Gtk.Button(label=T("Aktualisieren", "Refresh"))
        rf.connect("clicked", lambda *_a: self.show_log())
        for b in (self.b_on, self.b_off, rf):
            bb.pack_start(b, False, False, 0)
        box.pack_start(bb, False, False, 0)
        self.log = Gtk.Label(xalign=0, selectable=True)
        box.pack_start(self.log, False, False, 0)
        self.show_log()

    def show_log(self):
        self.b_on.set_visible(not L.installed())
        self.b_off.set_visible(L.installed())
        rows = L.load()[-15:]
        if not rows:
            self.log.set_text(T("Noch keine Messung. Gerät einmal in den Standby schicken.",
                                "No data yet. Suspend the device once."))
            return
        head = T("Beginn            Dauer     Verbrauch   Ø Leistung", "Start             duration  used        avg power")
        lines = [head]
        for r in reversed(rows):
            h = r["secs"] / 3600.0
            used = "%.2f Wh" % r["used_wh"] if r["used_wh"] is not None else "?"
            rate = "%.2f W" % r["rate_w"] if r["rate_w"] is not None else "?"
            lines.append("%s  %5.1f h   %-10s  %s" % (time.strftime("%d.%m. %H:%M", time.localtime(r["start"])),
                                                     h, used, rate))
        rates = [r["rate_w"] for r in rows if r["rate_w"] is not None and r["secs"] > 1800]
        if rates:
            avg = sum(rates) / len(rates)
            lines.append("")
            lines.append(T("Durchschnitt: %.2f W  →  ca. %.0f %% Akku pro 8 h Nacht (bei %s Wh).",
                           "Average: %.2f W  →  about %.0f %% battery per 8 h night (at %s Wh).") % (
                avg, 100 * avg * 8 / self.full_wh(), "%.0f" % self.full_wh()))
            lines.append(T("Gut: unter 0,5 W. Über 1 W lohnt die Suche nach Aufweckern oder s2idle.",
                           "Good: below 0.5 W. Above 1 W, look for wakeup sources or s2idle."))
        self.log.set_text("\n".join(lines))

    def full_wh(self):
        from . import sysinfo as S
        b = S.battery_name()
        return (S.wh(b, "full") if b else None) or 40.0

    def on_install(self, *_a):
        fd, tmp = tempfile.mkstemp()
        with os.fdopen(fd, "w") as f:
            f.write(L.HOOK_SCRIPT)
        os.chmod(tmp, 0o644)
        run_async(["pkexec", "sh", "-c", L.INSTALL, "sh", tmp],
                  lambda rc, o, e: (os.unlink(tmp), self.done(rc, e)), 60)

    def on_remove(self, *_a):
        run_async(["pkexec", "sh", "-c", L.REMOVE], lambda rc, o, e: self.done(rc, e), 60)

    def done(self, rc, err):
        if rc != 0:
            msg(self.get_toplevel(), err or T("Abgebrochen.", "Cancelled."), Gtk.MessageType.ERROR)
        self.show_log()
