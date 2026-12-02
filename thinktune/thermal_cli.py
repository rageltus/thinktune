"""thinktune-thermal: Temperaturvergleich vorher/nachher im Terminal (ohne GTK)."""
import argparse, os, signal, sys, time
from . import thermal, autostart
from .i18n import T


def _days(v):
    try:
        n = int(v)
    except ValueError:
        raise argparse.ArgumentTypeError(T("ganze Zahl 1–14", "whole number 1–14"))
    if not 1 <= n <= 14:
        raise argparse.ArgumentTypeError(T("Tage müssen zwischen 1 und 14 liegen", "days must be between 1 and 14"))
    return n


def _phase(ph):
    return T("vorher", "before") if ph == "before" else T("nachher", "after")


def _when(ts):
    return time.strftime("%d.%m.%Y %H:%M", time.localtime(ts)) if ts else "–"


def cmd_start(a):
    st = thermal.start_phase(a.phase, days=a.days, note=a.note)
    print(T("Phase „%s“ läuft bis %s.", "Phase '%s' runs until %s.") % (_phase(a.phase), _when(st["until"])))
    if not autostart.running(thermal.RECORD_LOCK):
        print(T("Hinweis: Es zeichnet gerade nichts auf. Panel-Symbol starten (thinktune --tray) "
                "oder: thinktune-thermal record",
                "Note: nothing is recording right now. Start the panel icon (thinktune --tray) "
                "or: thinktune-thermal record"))
    return 0


def cmd_stop(_a):
    thermal.stop_phase()
    print(T("Aufzeichnung beendet.", "Recording stopped."))
    return 0


def cmd_status(_a):
    st = thermal.load_state()
    if st["phase"]:
        print(T("Aktive Phase: %s (seit %s, endet %s)", "Active phase: %s (since %s, ends %s)")
              % (_phase(st["phase"]), _when(st["started"]), _when(st["until"])))
    else:
        print(T("Keine Phase aktiv.", "No phase active."))
    if st.get("note"):
        print(T("Was wurde geändert: ", "What was changed: ") + st["note"])
    print(T("Aufzeichnung läuft: ", "Recorder running: ")
          + (T("ja", "yes") if autostart.running(thermal.RECORD_LOCK) else T("nein", "no")))
    for ph in thermal.PHASES:
        n = len(thermal.read_rows(ph, "long"))
        t = thermal.read_rows(ph, "test")
        print("  %-7s %6d %s, %s %s" % (_phase(ph), n, T("Messpunkte", "points"), T("fester Test:", "fixed test:"),
                                        _when(t[0]["ts"]) if t else "–"))
    print(T("Daten: ", "Data: ") + thermal.DIR)
    return 0


def cmd_record(a):
    if not autostart.acquire(thermal.RECORD_LOCK):
        print(T("Es zeichnet bereits ein anderer Prozess auf (z. B. das Panel-Symbol).",
                "Another process is already recording (e.g. the panel icon)."), file=sys.stderr)
        return 1
    thermal._lock_held = True
    rec = thermal.Recorder()
    rec.tick()
    if a.once:
        return 0
    print(T("Zeichne alle %d s auf – Strg+C beendet.", "Recording every %d s – Ctrl+C stops.")
          % thermal.LONG_INTERVAL)
    try:
        while True:
            time.sleep(thermal.LONG_INTERVAL)
            rec.tick()
    except KeyboardInterrupt:
        return 0


def cmd_test(a):
    def term(*_a):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, term)
    total = sum(s for _n, s in thermal.STAGES)
    print(T("Fester Test (%s), %d min. Netzteil an, andere Programme schließen. Strg+C bricht ab.",
            "Fixed test (%s), %d min. Plug in AC, close other programs. Ctrl+C aborts.") % (_phase(a.phase),
                                                                                          total // 60))
    start = time.time()

    def show(row):
        if int(row["ts"] - start) % 10 == 0:
            print("%5.0f s  %-5s  %s °C  %s rpm  %s MHz" % (row["ts"] - start, row["stage"], row["temp_c"],
                                                         row["fan_rpm"], row["mhz"]), flush=True)
    if not a.allow_battery and thermal.sysinfo.on_ac() is False:
        print(T("Nicht am Netzteil – Test abgebrochen (erzwingen: --allow-battery).",
                "Not on AC power – test aborted (force: --allow-battery)."), file=sys.stderr)
        return 1
    parent = os.getppid()
    stop = (lambda: os.getppid() != parent) if a.with_parent else None
    ok = thermal.run_test(a.phase, on_row=show, allow_battery=a.allow_battery, stop=stop)
    print(T("Test fertig.", "Test finished.") if ok else T("Test abgebrochen.", "Test aborted."))
    return 0 if ok else 1


def cmd_report(a):
    cmp = thermal.compare()
    print(thermal.report_text(cmp))
    if a.png:
        from . import thermal_draw
        thermal_draw.save_png(a.png, cmp)
        print(T("Grafik: ", "Chart: ") + a.png)
    return 0


def main(argv):
    p = argparse.ArgumentParser(prog="thinktune-thermal",
                                description=T("Temperaturvergleich vorher/nachher", "Thermal comparison before/after"))
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start", help=T("Langzeitphase starten", "start a long-term phase"))
    s.add_argument("phase", choices=thermal.PHASES)
    s.add_argument("--days", type=_days, default=3)
    s.add_argument("--note", default=None, help=T("Was wurde geändert?", "What was changed?"))
    s.set_defaults(fn=cmd_start)
    sub.add_parser("stop", help=T("Phase beenden", "stop the phase")).set_defaults(fn=cmd_stop)
    r = sub.add_parser("record", help=T("selbst aufzeichnen (ohne Panel-Symbol)", "record yourself (no panel icon)"))
    r.add_argument("--once", action="store_true", help=argparse.SUPPRESS)
    r.set_defaults(fn=cmd_record)
    t = sub.add_parser("test", help=T("festen Test fahren (18 min)", "run the fixed test (18 min)"))
    t.add_argument("phase", choices=thermal.PHASES)
    t.add_argument("--allow-battery", action="store_true",
                   help=T("auch im Akkubetrieb testen (dann nicht vergleichbar)",
                          "also test on battery (then not comparable)"))
    t.add_argument("--with-parent", action="store_true", help=argparse.SUPPRESS)   # Abbruch, wenn die GUI stirbt
    t.set_defaults(fn=cmd_test)
    sub.add_parser("status", help=T("Stand anzeigen", "show status")).set_defaults(fn=cmd_status)
    rp = sub.add_parser("report", help=T("Vergleich als Text (+ PNG)", "comparison as text (+ PNG)"))
    rp.add_argument("--png", metavar="FILE")
    rp.set_defaults(fn=cmd_report)
    a = p.parse_args(argv)
    return a.fn(a)
