"""Live-Monitor: Temperatur, Luefter, Leistung, CPU-Last und Stromfresser."""
import time
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib
from . import sysinfo as S
from .common import page, heading, dim
from .widgets import Chart
from .i18n import T

N = 300  # 5 Minuten bei 1 s


class MonitorPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        sw = Gtk.ScrolledWindow()
        self.pack_start(sw, True, True, 0)
        box = page(8)
        sw.add(box)
        box.pack_start(dim(T("Letzte 5 Minuten, jede Sekunde. Die Messung läuft nur, solange diese Seite offen ist.",
                             "Last 5 minutes, every second. Measuring runs only while this page is open.")),
                       False, False, 0)
        self.bat = S.battery_name()
        self.c_temp = Chart(T("CPU-Temperatur", "CPU temperature"), "°C", 30, 100, color=(0.90, 0.40, 0.20))
        self.c_fan = Chart(T("Lüfter", "Fan"), "rpm", 0, None, color=(0.30, 0.65, 0.95))
        self.c_watt = Chart(T("Leistung (nur im Akkubetrieb messbar)", "Power (battery only)"), "W", 0, None,
                            color=(0.95, 0.75, 0.15))
        self.c_cpu = Chart(T("CPU-Last", "CPU load"), "%", 0, 100, color=(0.45, 0.80, 0.45))
        for c in (self.c_temp, self.c_fan, self.c_watt, self.c_cpu):
            box.pack_start(c, False, False, 0)
        box.pack_start(Gtk.Separator(), False, False, 4)
        box.pack_start(heading(T("Stromfresser", "Power hogs")), False, False, 0)
        box.pack_start(dim(T("Prozesse mit der meisten CPU-Zeit und die häufigsten Aufwecker (Interrupts pro "
                             "Sekunde) der letzten 5 Sekunden. Viel CPU = warm, Lüfter, weniger Laufzeit.",
                             "Processes using the most CPU time and the most frequent wakeups (interrupts per "
                             "second) over the last 5 seconds. High CPU = heat, fan, less runtime.")), False, False, 0)
        grid = Gtk.Box(spacing=20)
        self.procs = Gtk.Label(xalign=0, yalign=0, selectable=True)
        self.irqs = Gtk.Label(xalign=0, yalign=0, selectable=True)
        for l in (self.procs, self.irqs):
            l.get_style_context().add_class("monospace")
            l.set_attributes(None)
            grid.pack_start(l, False, False, 0)
        box.pack_start(grid, False, False, 0)
        self.data = {k: [] for k in ("t", "f", "w", "c")}
        self.cpu_prev = S.cpu_times()
        self.p_prev, self.p_cpu, self.p_t = S.proc_times(), S.cpu_times(), time.time()
        self.i_prev = S.interrupts()
        self.tick = 0
        GLib.timeout_add_seconds(1, self.update)

    def push(self, k, v):
        a = self.data[k]
        a.append(v)
        del a[:-N]

    def update(self):
        if not self.get_mapped():
            return True
        cur = S.cpu_times()
        self.push("c", S.cpu_percent(self.cpu_prev, cur))
        self.cpu_prev = cur
        self.push("t", S.cpu_temp())
        self.push("f", S.fan_rpm())
        w = S.watts(self.bat) if self.bat and S.bat(self.bat, "status") == "Discharging" else None
        self.push("w", w)
        self.c_temp.set_values(self.data["t"])
        self.c_fan.set_values(self.data["f"])
        self.c_watt.set_values(self.data["w"])
        self.c_cpu.set_values(self.data["c"])
        self.tick += 1
        if self.tick % 5 == 0:
            self.update_hogs()
        return True

    def update_hogs(self):
        now = time.time()
        pc, cpu = S.proc_times(), S.cpu_times()
        rows = S.top_procs(self.p_prev, pc, cpu[1] - self.p_cpu[1])
        self.procs.set_markup("<tt><b>%s</b>\n%s</tt>" % (
            GLib.markup_escape_text(T("  CPU%   PID   Prozess", "  CPU%   PID   process")),
            GLib.markup_escape_text("\n".join("%5.1f %6d   %s" % r for r in rows) or "–")))
        ir = S.interrupts()
        top = S.top_interrupts(self.i_prev, ir, max(now - self.p_t, 1))
        self.irqs.set_markup("<tt><b>%s</b>\n%s</tt>" % (
            GLib.markup_escape_text(T("   /s   Aufwecker", "   /s   wakeup source")),
            GLib.markup_escape_text("\n".join("%6.0f   %s" % r for r in top) or "–")))
        self.p_prev, self.p_cpu, self.p_t, self.i_prev = pc, cpu, now, ir
