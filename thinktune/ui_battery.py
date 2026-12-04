"""Akku: Zustand + Ladegrenze (ueber TLP)."""
import glob, os, subprocess
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib
from . import tlpconf as TLP
from .common import page, heading, dim, msg
from .i18n import _, T
from .sysinfo import wh, hours
from . import history, battime
from .widgets import Chart

PRESETS = [(60, _("60 %  – maximale Lebensdauer (meist am Netzteil)")),
           (80, _("80 %  – guter Kompromiss (empfohlen)")),
           (90, _("90 %  – mehr Reserve")),
           (100, _("100 %  – volle Kapazitaet (unterwegs)"))]


def sysfs(bat, *names):
    for n in names:
        try:
            with open(os.path.join("/sys/class/power_supply", bat, n)) as f:
                return f.read().strip()
        except OSError:
            continue
    return ""


def num(s):
    try:
        return float(s)
    except ValueError:
        return None


class BatteryPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        box = page(12)
        self.pack_start(box, True, True, 0)
        self.bat = TLP.battery_name()
        box.pack_start(heading(_("Zustand (%s)") % self.bat), False, False, 0)
        self.info = Gtk.Label(xalign=0, selectable=True)
        box.pack_start(self.info, False, False, 0)
        self.est_now = battime.Estimator()
        self.runtime = Gtk.Label(xalign=0, selectable=True, wrap=True)
        box.pack_start(self.runtime, False, False, 0)
        box.pack_start(dim(T("Restlaufzeit = nutzbare Energie (Ist-Kapazität bis zur Abschaltschwelle von UPower) "
                             "÷ gemittelter Verbrauch der letzten 15 min. Direkt nach dem Abstecken hilft der "
                             "gelernte Verbrauch früherer Akku-Sitzungen; beim Laden zählt die Ladegrenze.",
                             "Time left = usable energy (actual capacity down to UPower's shutdown level) "
                             "÷ average usage of the last 15 min. Right after unplugging, the learned usage "
                             "of earlier battery sessions helps; when charging, the charge limit counts.")),
                       False, False, 0)
        box.pack_start(Gtk.Separator(), False, False, 4)
        box.pack_start(heading(_("Laufzeit und Akku-Tausch")), False, False, 0)
        box.pack_start(dim(T("Rechner: Laufzeit = Energie ÷ Verbrauch. Vorbelegt mit dem gemittelten Verbrauch "
                           "(im Akkubetrieb), sonst mit dem gelernten, sonst 7 W.",
                           "Calculator: runtime = energy ÷ power draw. Pre-filled with the average draw "
                           "(on battery), otherwise the learned one, otherwise 7 W.")), False, False, 0)
        row = Gtk.Box(spacing=8)
        self.w_spin = Gtk.SpinButton.new_with_range(2, 40, 0.5)
        self.w_spin.set_value(7)
        self.n_spin = Gtk.SpinButton.new_with_range(10, 100, 0.5)
        self.n_spin.set_value(42)
        for lab, sp in ((_("Verbrauch (W):"), self.w_spin), (_("Neuer Akku (Wh):"), self.n_spin)):
            row.pack_start(Gtk.Label(label=lab), False, False, 0)
            row.pack_start(sp, False, False, 0)
        self.w_spin.connect("value-changed", self.estimate)
        self.n_spin.connect("value-changed", self.estimate)
        box.pack_start(row, False, False, 0)
        self.est = Gtk.Label(xalign=0, selectable=True)
        box.pack_start(self.est, False, False, 0)
        self.verdict = Gtk.Label(xalign=0, wrap=True)
        box.pack_start(self.verdict, False, False, 0)
        self._w_set = False
        box.pack_start(Gtk.Separator(), False, False, 4)
        box.pack_start(heading(T("Verlauf der Akku-Gesundheit", "Battery health history")), False, False, 0)
        box.pack_start(dim(T("Einmal pro Tag lokal gespeichert (%s), wenn ThinkTune oder das Panel-Symbol läuft.",
                             "Stored locally once per day (%s) while ThinkTune or the panel icon runs.")
                           % history.FILE.replace(os.path.expanduser("~"), "~")), False, False, 0)
        self.hchart = Chart(T("Gesundheit", "Health"), "%", None, None, height=120, color=(0.45, 0.80, 0.45))
        box.pack_start(self.hchart, False, False, 0)
        self.hinfo = Gtk.Label(xalign=0, selectable=True)
        box.pack_start(self.hinfo, False, False, 0)
        history.record(bat=self.bat)
        self.show_history()
        box.pack_start(Gtk.Separator(), False, False, 4)
        box.pack_start(heading(_("Ladegrenze")), False, False, 0)
        box.pack_start(dim(_("Schont den Akku, wenn das Geraet meist am Netzteil haengt. "
                           "Wird ueber TLP gesetzt und bleibt nach dem Neustart erhalten.")), False, False, 0)
        self.radios = {}
        first = None
        for val, text in PRESETS:
            r = Gtk.RadioButton.new_with_label_from_widget(first, text)
            first = first or r
            self.radios[val] = r
            box.pack_start(r, False, False, 0)
        bb = Gtk.Box(spacing=8)
        ap = Gtk.Button(label=_("Ladegrenze anwenden"))
        ap.get_style_context().add_class("suggested-action")
        ap.connect("clicked", self.apply)
        bb.pack_start(ap, False, False, 0)
        full = Gtk.Button(label=_("Einmal voll laden"))
        full.set_tooltip_text(_("Laedt einmalig auf 100 %; danach gilt wieder die Ladegrenze"))
        full.connect("clicked", self.full)
        bb.pack_start(full, False, False, 0)
        box.pack_start(bb, False, False, 0)
        self.cbp = "/sys/class/power_supply/%s/charge_behaviour" % self.bat
        if os.path.exists(self.cbp):
            box.pack_start(Gtk.Separator(), False, False, 4)
            box.pack_start(heading(_("Laden steuern")), False, False, 0)
            box.pack_start(dim(_("Nur bis zum Neustart. 'Entladen' dient z. B. der Akku-Kalibrierung.")), False, False, 0)
            hb2 = Gtk.Box(spacing=8)
            for label, val in [("Normal", "auto"), (_("Laden pausieren"), "inhibit-charge"),
                               (_("Entladen erzwingen"), "force-discharge")]:
                bt = Gtk.Button(label=label)
                bt.connect("clicked", lambda w, v=val: self.behaviour(v))
                hb2.pack_start(bt, False, False, 0)
            box.pack_start(hb2, False, False, 0)
        self.refresh()
        GLib.timeout_add_seconds(5, self.refresh)

    def behaviour(self, val):
        try:
            r = subprocess.run(["pkexec", "sh", "-c", 'echo "$1" > "$2"', "sh", val, self.cbp],
                               capture_output=True, text=True, timeout=60)
            ok, err = r.returncode == 0, r.stderr
        except Exception as e:
            ok, err = False, str(e)
        if not ok:
            msg(self.get_toplevel(), _("Nicht moeglich:\n") + (err or _("Abgebrochen.")), Gtk.MessageType.ERROR)

    def refresh(self):
        b = self.bat
        full = num(sysfs(b, "energy_full", "charge_full"))
        design = num(sysfs(b, "energy_full_design", "charge_full_design"))
        health = ("%.0f %%" % (100 * full / design)) if full and design else "?"
        power = num(sysfs(b, "power_now"))
        cur_now, volt = num(sysfs(b, "current_now")), num(sysfs(b, "voltage_now"))
        watt = power / 1e6 if power else (cur_now * volt / 1e12 if cur_now and volt else None)
        end = sysfs(b, "charge_control_end_threshold")
        start = sysfs(b, "charge_control_start_threshold")
        lines = [
            _("Ladestand:      %s %%  (%s)") % (sysfs(b, "capacity") or "?", sysfs(b, "status") or "?"),
            _("Gesundheit:     %s der Neukapazitaet") % health,
            _("Kapazitaet:     %s Wh (neu: %s Wh)") % ("%.1f" % wh(b, "full") if wh(b, "full") else "?",
                                                      "%.1f" % wh(b, "design") if wh(b, "design") else "?"),
            _("Ladezyklen:     %s") % (sysfs(b, "cycle_count") or "?"),
            _("Leistung:       %s") % ("%.1f W" % watt if watt else "-"),
            _("Ladegrenze:     %s–%s %%") % (start or "?", end or "?"),
            _("Hersteller:     %s %s") % (sysfs(b, "manufacturer"), sysfs(b, "model_name")),
        ]
        self.info.set_text("\n".join(lines))
        try:
            r = battime.live(self.est_now, b)
            self.runtime.set_markup("<b>%s</b>" % GLib.markup_escape_text(
                battime.describe(r, battime.end_threshold(b), detail=True)))
        except Exception as e:
            r = None
            self.runtime.set_text(T("Restlaufzeit: Fehler – %s", "Time left: error – %s") % e)
        if not self._w_set:                 # Rechner unten: gemittelter, sonst gelernter Verbrauch
            w0 = (r["watts"] if r and r["state"] == "discharging" and r["basis"] in ("energy", "mean")
                  else battime.typical())
            if w0:
                self.w_spin.set_value(round(w0 * 2) / 2)
                self._w_set = True
        self.estimate()
        try:
            e = int(end)
            if e in self.radios:
                self.radios[e].set_active(True)
        except ValueError:
            pass
        return True

    def estimate(self, *_a):
        b = self.bat
        full, design = wh(b, "full"), wh(b, "design")
        w, new = self.w_spin.get_value(), self.n_spin.get_value()
        try:
            lim = int(sysfs(b, "charge_control_end_threshold") or 100)
        except ValueError:
            lim = 100
        rows = []
        if full:
            rows.append((_("Aktueller Akku, 100 %"), full))
            if lim < 100:
                rows.append((_("Aktueller Akku, Ladegrenze %d %%") % lim, full * lim / 100))
        rows.append((_("Neuer Akku, 100 %"), new))
        if lim < 100:
            rows.append((_("Neuer Akku, Ladegrenze %d %%") % lim, new * lim / 100))
        cur = rows[0][1] if full else None
        out = []
        for name, e in rows:
            rel = (" (%+.0f %%)" % (100 * (e / cur - 1))) if cur and e != cur else ""
            out.append("%-34s %6.1f Wh  %-9s%s" % (name, e, hours(e / w), rel))
        self.est.set_text("\n".join(out))
        cyc = num(sysfs(b, "cycle_count"))
        if full and design:
            r = full / design
            if cyc is not None and cyc <= 15 and r >= 0.93:
                v = _("Pruefung: Akku sieht neu aus (%.0f %% der Neukapazitaet, %d Zyklen).") % (100 * r, cyc)
            elif r >= 0.80:
                v = _("Pruefung: Akku ist noch gut (%.0f %%). Ein Tausch bringt wenig.") % (100 * r)
            elif r >= 0.50:
                v = _("Pruefung: Akku ist verschlissen (%.0f %%). Tausch lohnt, wenn du mobil arbeitest.") % (100 * r)
            else:
                v = _("Pruefung: Akku ist stark verschlissen (%.0f %%). Tausch empfohlen.") % (100 * r)
            self.verdict.set_text(v)

    def show_history(self):
        rows = history.load()
        ser = history.health_series(rows)
        self.hchart.set_values([v for _d, v in ser])
        if not rows:
            self.hinfo.set_text(T("Noch keine Daten.", "No data yet."))
            return
        first, last = rows[0], rows[-1]
        txt = T("Seit %s: %.1f → %.1f Wh, Zyklen %s → %s", "Since %s: %.1f → %.1f Wh, cycles %s → %s") % (
            first["date"], first["full_wh"], last["full_wh"],
            first["cycles"] if first["cycles"] is not None else "?",
            last["cycles"] if last["cycles"] is not None else "?")
        lm = history.loss_per_month(rows)
        if lm is not None:
            txt += "\n" + T("Verlust: %.2f Prozentpunkte pro Monat", "Loss: %.2f percentage points per month") % lm
        f = history.forecast(rows)
        if f["status"] == "short":
            txt += "\n" + T("Prognose: ab 14 Tagen Verlauf (bisher %d).", "Forecast: from 14 days of history "
                            "(so far %d).") % f["days"]
        elif f["status"] == "stable":
            txt += "\n" + T("Prognose: Kapazität derzeit stabil – kein Tausch absehbar.",
                            "Forecast: capacity currently stable – no replacement in sight.")
        elif f["status"] == "below":
            txt += "\n" + T("Prognose: schon unter 50 % – Tausch lohnt sich.",
                            "Forecast: already below 50 % – replacement worth it.")
        else:
            yrs = f["days_left"] / 365.0
            txt += "\n" + T("Prognose: unter 50 %% etwa am %s (in %.1f Jahren, Trend −%.2f Punkte/Monat).",
                            "Forecast: below 50 %% around %s (in %.1f years, trend −%.2f points/month).") % (
                f["date"], yrs, f["per_month"])
        self.hinfo.set_text(txt)

    def apply(self, *_a):
        sel = next((v for v, r in self.radios.items() if r.get_active()), 80)
        ok, err = TLP.set_params({"START_CHARGE_THRESH_%s" % self.bat: "0",
                                "STOP_CHARGE_THRESH_%s" % self.bat: str(sel)})
        msg(self.get_toplevel(), _("Ladegrenze %d %% gesetzt.") % sel if ok else _("Nicht gesetzt:\n") + err,
            Gtk.MessageType.INFO if ok else Gtk.MessageType.ERROR)
        self.refresh()

    def full(self, *_a):
        try:
            r = subprocess.run(["pkexec", "tlp", "fullcharge", self.bat],
                               capture_output=True, text=True, timeout=120)
            ok, err = r.returncode == 0, r.stderr
        except Exception as e:
            ok, err = False, str(e)
        msg(self.get_toplevel(), _("Volladung gestartet.") if ok else (err or _("Abgebrochen.")),
            Gtk.MessageType.INFO if ok else Gtk.MessageType.ERROR)
        self.refresh()
