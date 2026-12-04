"""SSD-/Festplatten-Zustand aus `smartctl -j -H -A -i` (smartmontools ab 7.0) auswerten (ohne GTK).
smartctl braucht root -> Aufruf ueber pkexec in der Oberflaeche; hier nur Befehl und Auswertung."""
import json
from .i18n import T

# ATA-Attribute, deren normierter Wert die verbleibende Lebensdauer in % angibt (100 = neu)
WEAR_ATTRS = [233, 231, 177, 169, 202, 173, 230]


def argv(dev):
    if not dev.startswith("/dev/") or any(c in dev for c in " ;&|$`\\'\""):
        raise ValueError("bad device")
    return ["pkexec", "smartctl", "-j", "-H", "-A", "-i", dev]


def parse(text):
    """JSON-Text -> Zusammenfassung (dict) oder None, wenn kein JSON."""
    try:
        d = json.loads(text)
    except (ValueError, TypeError):
        return None
    if not isinstance(d, dict):
        return None
    s = {"model": d.get("model_name") or d.get("model_family"), "passed": None, "hours": None, "temp": None,
         "wear_used": None, "written_tb": None, "realloc": None, "pending": None, "uncorrectable": None,
         "media_errors": None, "unsafe": None, "spare": None, "spare_thresh": None,
         "messages": [m.get("string", "") for m in d.get("smartctl", {}).get("messages", [])
                      if m.get("severity") == "error"]}
    st = d.get("smart_status")
    if isinstance(st, dict) and isinstance(st.get("passed"), bool):
        s["passed"] = st["passed"]
    s["hours"] = (d.get("power_on_time") or {}).get("hours")
    s["temp"] = (d.get("temperature") or {}).get("current")
    nv = d.get("nvme_smart_health_information_log")
    if isinstance(nv, dict):
        s["wear_used"] = nv.get("percentage_used")
        s["media_errors"] = nv.get("media_errors")
        s["unsafe"] = nv.get("unsafe_shutdowns")
        s["spare"] = nv.get("available_spare")
        s["spare_thresh"] = nv.get("available_spare_threshold")
        if nv.get("data_units_written") is not None:
            s["written_tb"] = nv["data_units_written"] * 512000 / 1e12
    table = {a.get("id"): a for a in (d.get("ata_smart_attributes") or {}).get("table", []) if isinstance(a, dict)}

    def raw(i):
        a = table.get(i)
        return (a.get("raw") or {}).get("value") if a else None
    if table:
        s["realloc"] = raw(5)
        s["pending"] = raw(197)
        unc = [v for v in (raw(198), raw(187)) if v is not None]
        s["uncorrectable"] = max(unc) if unc else None
        s["unsafe"] = raw(192) if raw(192) is not None else raw(174)
        for i in WEAR_ATTRS:
            a = table.get(i)
            if a and isinstance(a.get("value"), int) and 0 < a["value"] <= 100:
                s["wear_used"] = 100 - a["value"]
                break
        w = table.get(241)
        if w and raw(241) is not None:
            n = (w.get("name") or "").lower()
            if "gib" in n:
                s["written_tb"] = raw(241) * 2 ** 30 / 1e12
            elif "lbas" in n:
                s["written_tb"] = raw(241) * 512 / 1e12
    return s


def verdict(s):
    """-> ("good"|"watch"|"bad"|None, [Gruende])"""
    if not s:
        return None, []
    bad, watch = [], []
    if s["passed"] is False:
        bad.append(T("Selbsttest der Firmware: FEHLGESCHLAGEN", "Firmware self-assessment: FAILED"))
    if s["pending"]:
        bad.append(T("%d unsichere Sektoren", "%d pending sectors") % s["pending"])
    if s["uncorrectable"]:
        bad.append(T("%d nicht korrigierbare Fehler", "%d uncorrectable errors") % s["uncorrectable"])
    if s["media_errors"]:
        bad.append(T("%d Medienfehler", "%d media errors") % s["media_errors"])
    if s["spare"] is not None and s["spare_thresh"] is not None and s["spare"] <= s["spare_thresh"]:
        bad.append(T("Reserve erschöpft", "Spare exhausted"))
    if s["realloc"]:
        watch.append(T("%d ersetzte Sektoren", "%d reallocated sectors") % s["realloc"])
    if s["wear_used"] is not None and s["wear_used"] >= 80:
        (bad if s["wear_used"] >= 100 else watch).append(T("Verschleiß %d %%", "Wear %d %%") % s["wear_used"])
    if bad:
        return "bad", bad + watch
    if watch:
        return "watch", watch
    if s["passed"] is None and s["wear_used"] is None:
        return None, []
    return "good", []


def summary_text(s):
    """Mehrzeiliger Text fuer die Oberflaeche."""
    if not s:
        return T("Keine Auswertung möglich (kein JSON von smartctl).", "No evaluation possible (no JSON from smartctl).")
    v, why = verdict(s)
    head = {"good": T("Zustand: gut", "Condition: good"), "watch": T("Zustand: beobachten", "Condition: keep an eye on it"),
            "bad": T("Zustand: kritisch – Daten sichern, Tausch planen", "Condition: critical – back up data, plan replacement"),
            None: T("Zustand: unbekannt", "Condition: unknown")}[v]
    lines = [head] + ["  • " + w for w in why]

    def add(label, val, fmt):
        if val is not None:
            lines.append("%-24s %s" % (label, fmt % val))
    add(T("Modell:", "Model:"), s["model"], "%s")
    add(T("Firmware-Selbsttest:", "Firmware self-test:"), (T("bestanden", "passed") if s["passed"] else
                                                          T("fehlgeschlagen", "failed")) if s["passed"] is not None else None, "%s")
    add(T("Verschleiß:", "Wear:"), s["wear_used"], "%d %%")
    add(T("Betriebsstunden:", "Power-on hours:"), s["hours"], "%d h")
    add(T("Geschrieben:", "Written:"), s["written_tb"], "%.2f TB")
    add(T("Temperatur:", "Temperature:"), s["temp"], "%d °C")
    add(T("Ersetzte Sektoren:", "Reallocated sectors:"), s["realloc"], "%d")
    add(T("Unsichere Sektoren:", "Pending sectors:"), s["pending"], "%d")
    add(T("Nicht korrigierbar:", "Uncorrectable:"), s["uncorrectable"], "%d")
    add(T("Medienfehler:", "Media errors:"), s["media_errors"], "%d")
    add(T("Reserve:", "Spare:"), s["spare"], "%d %%")
    add(T("Unsauber ausgeschaltet:", "Unsafe shutdowns:"), s["unsafe"], "%d")
    for m in s["messages"]:
        lines.append("! " + m)
    return "\n".join(lines)


def details(text):
    """Alle Rohwerte aus dem JSON als Tabelle (ATA-Attribute bzw. NVMe-Log)."""
    try:
        d = json.loads(text)
    except (ValueError, TypeError):
        return text
    rows = []
    for a in (d.get("ata_smart_attributes") or {}).get("table", []):
        rows.append("%3s %-28s %4s %4s %4s  %s" % (a.get("id"), a.get("name"), a.get("value"), a.get("worst"),
                                                  a.get("thresh"), (a.get("raw") or {}).get("string",
                                                                                           (a.get("raw") or {}).get("value"))))
    if rows:
        rows.insert(0, "%3s %-28s %4s %4s %4s  %s" % ("ID", T("Attribut", "Attribute"), T("Wert", "Val"),
                                                     T("Min", "Wst"), T("Grenze", "Thr"), "Raw"))
    for k, v in (d.get("nvme_smart_health_information_log") or {}).items():
        if not isinstance(v, (list, dict)):
            rows.append("%-34s %s" % (k, v))
    return "\n".join(rows)
