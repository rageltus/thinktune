"""Temperaturvergleich vorher/nachher: Phasen starten, festen Test fahren, Vergleich als Tabelle und Grafik."""
import os, subprocess, sys, time
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib
from . import thermal, thermal_draw, autostart, sysinfo
from .common import page, heading, dim, msg, textview
from .i18n import T

PKG_PARENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _when(ts):
    return time.strftime("%d.%m. %H:%M", time.localtime(ts)) if ts else "–"


def _fg(widget):
    c = widget.get_style_context().get_color(Gtk.StateFlags.NORMAL)
    return (c.red, c.green, c.blue)


class ThermalPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.proc = None            # laufender fester Test (Unterprozess)
        self.proc_phase = None
        self.proc_start = 0
        box = page(10)
        self.pack_start(box, True, True, 0)
        box.pack_start(heading(T("Temperaturvergleich", "Thermal comparison")), False, False, 0)
        box.pack_start(dim(T(
            "Vorher messen, etwas am Gerät ändern (z. B. Wärmeleitpaste, Lüfter reinigen, BIOS-Update), nachher "
            "messen. Die Langzeitmessung läuft im Panel-Symbol mit (alle 15 s); der feste Test dauert 18 Minuten "
            "und braucht das Netzteil.",
            "Measure before, change something (e.g. thermal paste, cleaned fan, BIOS update), measure after. The "
            "long-term recording runs in the panel icon (every 15 s); the fixed test takes 18 minutes and needs "
            "AC power.")), False, False, 0)

        nb = Gtk.Box(spacing=8)
        nb.pack_start(Gtk.Label(label=T("Was wurde geändert?", "What was changed?")), False, False, 0)
        self.note = Gtk.Entry(hexpand=True, placeholder_text=T("z. B. Wärmeleitpaste erneuert",
                                                               "e.g. new thermal paste"))
        self.note.connect("activate", self.save_note)
        self.note.connect("focus-out-event", self.save_note)
        nb.pack_start(self.note, True, True, 0)
        box.pack_start(nb, False, False, 0)

        grid = Gtk.Grid(column_spacing=10, row_spacing=6)
        self.rows = {}
        for i, ph in enumerate(thermal.PHASES):
            name = Gtk.Label(xalign=0)
            name.set_markup("<b>%s</b>" % (T("Vorher", "Before") if ph == "before" else T("Nachher", "After")))
            status = Gtk.Label(xalign=0, hexpand=True, wrap=True)
            days = Gtk.SpinButton.new_with_range(1, 14, 1)
            days.set_value(3)
            days.set_tooltip_text(T("Dauer in Tagen", "Duration in days"))
            run = Gtk.Button()
            run.connect("clicked", self.on_phase, ph)
            tstat = Gtk.Label(xalign=0, wrap=True)
            tbtn = Gtk.Button()
            tbtn.connect("clicked", self.on_test, ph)
            grid.attach(name, 0, i * 2, 1, 1)
            grid.attach(status, 1, i * 2, 1, 1)
            grid.attach(days, 2, i * 2, 1, 1)
            grid.attach(run, 3, i * 2, 1, 1)
            grid.attach(tstat, 1, i * 2 + 1, 2, 1)
            grid.attach(tbtn, 3, i * 2 + 1, 1, 1)
            self.rows[ph] = {"status": status, "days": days, "run": run, "tstat": tstat, "tbtn": tbtn}
        box.pack_start(grid, False, False, 0)
        self.rec = dim("")
        box.pack_start(self.rec, False, False, 0)

        box.pack_start(Gtk.Separator(), False, False, 4)
        box.pack_start(heading(T("Vergleich", "Comparison")), False, False, 0)
        self.bars = Gtk.DrawingArea()
        self.bars.set_size_request(-1, 200)
        self.bars.connect("draw", self.draw_bars)
        box.pack_start(self.bars, False, False, 0)
        self.lines = Gtk.DrawingArea()
        self.lines.set_size_request(-1, 200)
        self.lines.connect("draw", self.draw_lines)
        box.pack_start(self.lines, False, False, 0)
        self.tv, sw = textview()
        box.pack_start(sw, True, True, 0)
        bb = Gtk.Box(spacing=8)
        for label, fn in ((T("Aktualisieren", "Refresh"), lambda *_a: self.refresh()),
                          (T("Protokoll speichern", "Save report"), self.save_report),
                          (T("Neuer Vergleich …", "New comparison …"), self.new_comparison)):
            b = Gtk.Button(label=label)
            b.connect("clicked", fn)
            bb.pack_start(b, False, False, 0)
        self.new_btn = b
        box.pack_start(bb, False, False, 0)
        box.pack_start(dim(T("Daten: ", "Data: ") + thermal.DIR), False, False, 0)

        self.cmp = None
        self.refresh()
        self.timer = GLib.timeout_add_seconds(2, self.poll)
        self.connect("destroy", self.on_destroy)

    # ---------- Anzeige ----------
    def refresh(self):
        """Volle Aktualisierung: CSVs lesen, Vergleich rechnen, Ergebnisse zwischenspeichern."""
        self.mtimes = self._mtimes()
        self.counts = {ph: len(thermal.read_rows(ph, "long")) for ph in thermal.PHASES}
        self.tests = {}
        for ph in thermal.PHASES:
            t = thermal.read_rows(ph, "test")
            self.tests[ph] = t[0]["ts"] if t else None
        self.cmp = thermal.compare()
        self.series = thermal_draw.line_series()
        self.tv.get_buffer().set_text(thermal.report_text(self.cmp))
        self.bars.queue_draw()
        self.lines.queue_draw()
        self.show_status()

    def _mtimes(self):
        out = []
        for ph in thermal.PHASES:
            for kind in ("long", "test"):
                try:
                    out.append(os.path.getmtime(thermal.path(ph, kind)))
                except OSError:
                    out.append(None)
        return out

    def show_status(self):
        """Nur Statuszeilen – liest state.json und hoechstens das Ende der laufenden Test-Datei."""
        st = thermal.load_state()
        if not self.note.has_focus():
            self.note.set_text(st.get("note") or "")
        for ph, r in self.rows.items():
            n = self.counts.get(ph, 0)
            if st["phase"] == ph:
                r["status"].set_text(T("läuft seit %s · endet %s · %d Messpunkte",
                                       "running since %s · ends %s · %d points")
                                     % (_when(st["started"]), _when(st["until"]), n))
                r["run"].set_label(T("Beenden", "Stop"))
            else:
                r["status"].set_text(T("%d Messpunkte", "%d points") % n if n else T("noch nicht gestartet",
                                                                                      "not started yet"))
                r["run"].set_label(T("Starten", "Start"))
            r["days"].set_sensitive(st["phase"] != ph)
            if self.proc and self.proc_phase == ph:
                last = thermal.last_row(ph, "test-running")
                mins = (time.time() - self.proc_start) / 60
                r["tstat"].set_text(T("Fester Test läuft: %.0f/18 min · %s · %s °C",
                                      "Fixed test running: %.0f/18 min · %s · %s °C")
                                    % (mins, last["stage"] if last else "–", last["temp_c"] if last else "–"))
                r["tbtn"].set_label(T("Abbrechen", "Cancel"))
                r["tbtn"].set_sensitive(True)
            else:
                t = self.tests.get(ph)
                r["tstat"].set_text(T("Fester Test: ", "Fixed test: ") + _when(t))
                r["tbtn"].set_label(T("Test wiederholen", "Repeat test") if t else T("Festen Test starten",
                                                                                      "Start fixed test"))
                r["tbtn"].set_sensitive(self.proc is None)
        self.new_btn.set_sensitive(self.proc is None)
        err = thermal.record_error()
        if err and autostart.running(thermal.RECORD_LOCK):
            status = T("Fehler beim Schreiben – %s", "write error – %s") % err
        elif autostart.running(thermal.RECORD_LOCK):
            status = T("läuft (Panel-Symbol)", "running (panel icon)")
        else:
            status = T("läuft nicht – Panel-Symbol starten (Profile → Panel-Symbol)",
                       "not running – start the panel icon (Profiles → Panel icon)")
        self.rec.set_text(T("Aufzeichnung: ", "Recorder: ") + status)

    def draw_bars(self, w, cr):
        a = w.get_allocation()
        if self.cmp:
            thermal_draw.draw_bars(cr, a.width, a.height, thermal_draw.bar_groups(self.cmp), fg=_fg(w),
                                   title=T("Alltag: Median °C je Laststufe", "Everyday use: median °C per load level"))

    def draw_lines(self, w, cr):
        a = w.get_allocation()
        thermal_draw.draw_lines(cr, a.width, a.height, getattr(self, "series", []), fg=_fg(w),
                                title=T("Fester Test: Temperaturverlauf", "Fixed test: temperature curve"))

    def poll(self):
        """Alle 2 s. Waehrend eines Tests nur Statuszeilen (ganze CSVs lesen kostet CPU und waermt das Geraet);
        sonst alle 30 s, und neu gerechnet wird nur, wenn sich Dateien geaendert haben."""
        self.polls = getattr(self, "polls", 0) + 1
        if self.proc and self.proc.poll() is not None:
            self.proc = None
            self.refresh()
        elif self.proc:
            self.show_status()
        elif self.polls % 15 == 0:
            if self._mtimes() != self.mtimes:
                self.refresh()
            else:
                self.show_status()
        return True

    # ---------- Aktionen ----------
    def save_note(self, *_a):
        if self.note.get_text() != (thermal.load_state().get("note") or ""):
            thermal.set_note(self.note.get_text())
        return False

    def on_phase(self, _b, ph):
        st = thermal.load_state()
        if st["phase"] == ph:
            thermal.stop_phase()
        else:
            if st["phase"] and not self.ask(T("Die laufende Phase „%s“ wird beendet. Weiter?",
                                              "The running phase '%s' will be stopped. Continue?") % st["phase"]):
                return
            self.save_note()
            thermal.start_phase(ph, days=int(self.rows[ph]["days"].get_value()))
            if not autostart.running(thermal.RECORD_LOCK):
                autostart.start_tray(sys.argv[0])
        self.refresh()

    def on_test(self, _b, ph):
        if self.proc:
            self.proc.terminate()
            return
        if sysinfo.on_ac() is False:
            msg(self.get_toplevel(), T("Bitte das Netzteil anschließen – der Test misst nur am Netz vergleichbar.",
                                       "Please plug in AC power – the test is only comparable on AC."),
                Gtk.MessageType.WARNING)
            return
        if not self.ask(T("Fester Test (18 min): 3 min Leerlauf, 10 min Volllast, 5 min Abkühlen.\n\n"
                          "Vorher andere Programme schließen und das Gerät auf eine feste Unterlage stellen. "
                          "Der Lüfter wird laut. Ein früherer Test dieser Phase wird ersetzt.",
                          "Fixed test (18 min): 3 min idle, 10 min full load, 5 min cool-down.\n\n"
                          "Close other programs first and put the device on a hard surface. The fan will get "
                          "loud. An earlier test of this phase will be replaced.")):
            return
        env = dict(os.environ, PYTHONPATH=PKG_PARENT + os.pathsep + os.environ.get("PYTHONPATH", ""))
        code = "import sys; from thinktune.thermal_cli import main; sys.exit(main(sys.argv[1:]))"
        # --with-parent: Test bricht ab, wenn ThinkTune abstuerzt (sonst liefe die Last 18 min verwaist weiter)
        self.proc = subprocess.Popen([sys.executable, "-c", code, "test", ph, "--with-parent"], env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        self.proc_phase, self.proc_start = ph, time.time()
        self.refresh()

    def save_report(self, *_a):
        os.makedirs(thermal.DIR, exist_ok=True)
        base = thermal.report_base()            # nie ein frueheres Protokoll ueberschreiben
        with open(base + ".txt", "w") as f:
            f.write(thermal.report_text(thermal.compare()))
        thermal_draw.save_png(base + ".png", thermal.compare())
        msg(self.get_toplevel(), T("Protokoll gespeichert:\n", "Report saved:\n") + base + ".txt\n" + base + ".png")

    def new_comparison(self, *_a):
        if not self.ask(T("Neuen Vergleich beginnen? Die bisherigen Messungen werden ins Archiv verschoben "
                          "(nicht gelöscht).", "Start a new comparison? The current measurements are moved "
                          "to the archive (not deleted).")):
            return
        dest = thermal.new_comparison()
        self.refresh()
        if dest:
            msg(self.get_toplevel(), T("Archiviert in:\n", "Archived to:\n") + dest)

    def ask(self, text):
        d = Gtk.MessageDialog(transient_for=self.get_toplevel(), message_type=Gtk.MessageType.QUESTION,
                              buttons=Gtk.ButtonsType.OK_CANCEL, text=text)
        ok = d.run() == Gtk.ResponseType.OK
        d.destroy()
        return ok

    def on_destroy(self, *_a):
        GLib.source_remove(self.timer)
        if self.proc and self.proc.poll() is None:      # Test nie verwaist weiterlaufen lassen
            self.proc.terminate()
