# Temperaturvergleich vorher/nachher – Entwurf

Stand 02.12.2026 · Status: freigegeben (02.12.2026)

## Wozu
Mit Zahlen und Grafik belegen, ob eine Änderung am Gerät die Kühlung verbessert hat: **vorher** messen,
etwas ändern, **nachher** messen, beides gegenübergestellt, als Protokoll in ThinkTune. Dazu ein Skript im
Repo, das dasselbe ohne Oberfläche kann.
**Allgemein halten:** Anlass beim Nutzer ist neue Wärmeleitpaste (ThinkPad 13), die Funktion soll aber für jede
Änderung passen (Lüfter reinigen, BIOS-Update, TLP-/Lüfterprofil, neues Gerät).
Darum nirgends „Wärmeleitpaste“ in Namen oder Oberfläche; stattdessen optionales Notizfeld
„Was wurde geändert?“ (`note` in `state.json`/Bericht), z. B. „Wärmeleitpaste erneuert“.

## Ziele
1. **Langzeitmessung** je Phase (Vorschlag 3 Tage) im normalen Alltag, aufgezeichnet vom Panel-Symbol.
2. **Fester Test** je Phase: immer gleicher Ablauf, damit vorher/nachher direkt vergleichbar sind.
3. **Vergleich** als Tabelle + Grafik in ThinkTune und als Protokoll-Datei (Text + PNG).
4. **Skript** `bin/thinktune-thermal` für Terminal: Phase starten/stoppen, Test fahren, Status, Bericht.

## Nicht-Ziele
- Keine Lüftersteuerung, kein Übertakten, kein Undervolting.
- Keine Raumtemperatur (kein Sensor); wird im Bericht als Hinweis erwähnt.
- Kein Hochladen/Teilen; alles bleibt lokal.
- Keine Mehrfach-Vergleiche/Projekte: genau ein Paar vorher/nachher; neuer Vergleich archiviert das alte Paar.

## Anti-Ziele (wäre ein Fehlschlag, auch wenn es „läuft“)
- Aufzeichnung bremst oder wärmt das Gerät spürbar (Messung verfälscht sich selbst).
- GUI öffnet Fenster/Dialoge ungefragt oder blinkt (Nutzer arbeitet am selben Bildschirm).
- Fester Test läuft weiter, wenn die App/das Skript abstürzt oder abgebrochen wird (Lastprozesse müssen sterben).
- Ein Vergleich, der Äpfel mit Birnen vergleicht, ohne es zu sagen (z. B. Test einmal am Akku, einmal am Netz).

## Rahmen
- Ohne Root, ohne neue Pakete (Last per Python-Prozesse, Sensoren aus /sys und /proc, PNG per pycairo).
- Logik GTK-frei und testbar (`thermal.py`), Oberfläche in `ui_thermal.py`, Texte zweisprachig per `T()`.
- GUI-Tests nur unter xvfb (nie auf dem echten Display).

## Messwerte (alle ohne Root lesbar, am Gerät geprüft)
| Wert | Quelle |
|---|---|
| CPU-Temperatur °C | `sysinfo.cpu_temp()` (thinkpad_acpi / coretemp) |
| Lüfter U/min | `sysinfo.fan_rpm()` |
| CPU-Last % | Differenz `sysinfo.cpu_times()` |
| Takt MHz | Mittel über `/sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq` |
| Drosselung ms | Summe `core_throttle_total_time_ms` aller CPUs + `package_throttle_total_time_ms` (cpu0), kumulativ |
| Netzteil | `sysinfo.on_ac()` |

## Ansätze (gewählt: 1)
| | Ansatz | Abwägung |
|---|---|---|
| **1 ✔** | Aufzeichnung im Panel-Symbol (läuft ab Anmeldung) | nichts Neues im Autostart; aufgezeichnet wird nur, solange das Symbol läuft |
| 2 | eigener systemd-Benutzerdienst | robuster, aber weiterer Dienst |
| 3 | nur Skript im Terminal | Terminal müsste tagelang offen bleiben |

Fester Test: Variante A (immer gleicher Ablauf) gewählt; freie Aufnahme nicht nötig, weil die Langzeitmessung den Alltag abdeckt.

## Ablauf für den Nutzer
1. Seite **System → Temperaturvergleich** (EN: *System → Thermal comparison*).
2. „Vorher-Messung starten“ → Langzeitaufzeichnung läuft (Anzeige: seit wann, Anzahl Messpunkte, Endzeit).
3. „Festen Test starten (vorher)“ – Hinweis vorab: Netzteil an, Programme schließen, Gerät auf den Tisch.
4. Nach Ablauf der Phase (Standard 3 Tage, automatisch beendet) → Änderung am Gerät vornehmen, optional notieren, was geändert wurde.
5. „Nachher-Messung starten“ + „Festen Test starten (nachher)“.
6. Vergleich erscheint, sobald beide Seiten Daten haben; „Protokoll speichern“ schreibt Text + PNG.

Skizze der Seite:
```
Temperaturvergleich
  Was wurde geändert? [Wärmeleitpaste erneuert__________]
  Vorher   ● läuft seit 1 T 4 h · 6 912 Punkte · endet am 05.12. 14:00   [Beenden]
           Fester Test: ✓ 02.12. 14:10                                   [Wiederholen]
  Nachher  – noch nicht gestartet                                         [Starten]
           Fester Test: –                                                 [Starten]
  ── Vergleich Alltag ──────────────────────────
  Stufe        Vorher °C / U/min   Nachher °C / U/min   Δ °C
  Leerlauf     48 / 0              41 / 0               −7
  Mittel       62 / 3100           55 / 2700            −7
  Hoch         81 / 4900           72 / 4300            −9
  Drosselung   42 s/h              3 s/h
  [Balkengrafik °C je Stufe, vorher grau / nachher blau]
  ── Vergleich fester Test ─────────────────────
  [Temperaturkurven übereinander, x = Minuten; Max-, Mittelwert Volllast, Abkühlzeit auf 50 °C]
  [Protokoll speichern]   Ordner: ~/.local/share/thinktune/thermal/
```

## Daten
Ordner `~/.local/share/thinktune/thermal/`:
| Datei | Inhalt |
|---|---|
| `state.json` | `{"phase": "before"|"after"|null, "started": iso, "until": iso, "note": str}` – das Panel-Symbol liest sie bei jedem Takt, Start/Stopp wirkt ohne Neustart |
| `before-long.csv`, `after-long.csv` | Langzeit: `ts,temp_c,fan_rpm,load_pct,mhz,throttle_ms,ac` alle 15 s |
| `before-test.csv`, `after-test.csv` | fester Test: gleiche Spalten + `stage` (idle/load/cool), jede Sekunde |
| `report-YYYY-MM-DD.txt` / `.png` | gespeichertes Protokoll |
| `archive/YYYY-MM-DD/` | altes Paar, wenn ein neuer Vergleich begonnen wird |
Größe: 3 Tage × 15 s ≈ 17 000 Zeilen ≈ 1 MB je Phase.

## Langzeitaufzeichnung (im Panel-Symbol)
- Takt 15 s per `GLib.timeout_add_seconds`; nur wenn `state.json` eine Phase hat und `until` nicht überschritten ist.
- Last = CPU-Zeit-Differenz seit dem letzten Takt. Lücke > 60 s (Standby, Abmeldung) → Punkt verwerfen, nur neue Basis setzen.
- `until` erreicht → Phase automatisch beenden (`phase: null`), kein Dialog.
- Aufwand pro Takt: ein paar Dateien lesen, eine Zeile anhängen (Datei nur zum Anhängen öffnen).

## Fester Test
- Ablauf: 3 min Leerlauf → 10 min Volllast (alle logischen CPUs) → 5 min Abkühlen; 1 Messpunkt/s. Gesamt 18 min.
- Last: `multiprocessing` mit je einem Rechenprozess pro CPU; Prozesse als Kinder mit `daemon=True`, zusätzlich
  `prctl`-freie Absicherung: Kinder prüfen `os.getppid()` und beenden sich, wenn der Elternprozess weg ist.
- Läuft immer im Skript (`thinktune-thermal test before|after`), auch wenn aus der GUI gestartet (GUI startet das
  Skript als Unterprozess und liest die CSV live mit) → GUI bleibt bedienbar, Abbrechen beendet alles.
- Nicht am Netzteil → Hinweis und Abbruch (Skript: `--allow-battery` erzwingt). `ac` steht ohnehin in jeder Zeile.
- Während des Tests wird die Langzeitaufzeichnung nicht unterbrochen; Testzeiträume werden aber aus der
  Langzeitauswertung ausgeschlossen (sonst zählt die künstliche Last als Alltag).

## Auswertung
- **Alltag:** Punkte nach Last einsortieren: Leerlauf < 10 %, Mittel 10–50 %, Hoch > 50 %. Je Stufe Median °C,
  Median U/min, Anzahl Punkte. Stufe mit < 20 Punkten je Seite → „zu wenig Daten“. Drosselung = Zuwachs
  `throttle_ms` je Stunde Aufzeichnung (Rücksprünge, z. B. nach Neustart, als 0 werten).
- **Fester Test:** Leerlauf-Median, Volllast-Median der letzten 5 min, Maximum, mittlerer Takt unter Last,
  Drosselung während Last, Zeit von Lastende bis < 50 °C (bzw. bis Leerlauf-Median + 5 °C).
- Hinweise im Bericht: Anteil Akkubetrieb je Phase, Raumtemperatur unbekannt, unterschiedliche Datenmenge.

## Grafik
- In ThinkTune: `widgets.py` erweitern um
  - `BarChart` (gruppierte Balken je Stufe, zwei Farben, Werte als Beschriftung),
  - mehrere Reihen im bestehenden `Chart` (Überlagerung vorher/nachher).
- Protokoll-PNG: gleiche Zeichenfunktionen auf `cairo.ImageSurface` (ohne GTK, aus dem Skript nutzbar) →
  Zeichencode als GTK-freie Funktionen `draw_bars(cr, w, h, …)`, `draw_lines(cr, w, h, …)` in `thermal_draw.py`;
  die GTK-Widgets rufen sie nur auf.

## Skript `bin/thinktune-thermal`
```
thinktune-thermal start before|after [--days 3]   Langzeitphase starten (Panel-Symbol zeichnet auf)
thinktune-thermal stop                            Phase beenden
thinktune-thermal record                          selbst aufzeichnen (falls kein Panel-Symbol läuft)
thinktune-thermal test before|after               festen Test fahren (18 min)
thinktune-thermal status                          Phase, Dauer, Punkte, Tests
thinktune-thermal report [--png DATEI]            Vergleich als Text (+ PNG)
```
Zweisprachig über `T()`. `install.sh` → `~/.local/bin/thinktune-thermal`, `.deb` → `/usr/bin/`.
`record` nutzt denselben Lock-Mechanismus wie das Symbol, damit nie doppelt aufgezeichnet wird.

## Module
| Datei | Inhalt |
|---|---|
| `thermal.py` (ohne GTK) | Sensor-Snapshot, State lesen/schreiben, CSV anhängen/lesen, Lastgenerator, Testablauf, Auswertung, Berichtstext |
| `thermal_draw.py` (nur cairo) | Balken- und Linienzeichnung, PNG-Export |
| `ui_thermal.py` | Seite |
| `tray.py` | 15-s-Takt ruft `thermal.tick()` |
| `app.py` | Seite in Gruppe „System“, interner Name `thermal` |
| `bin/thinktune-thermal`, `thinktune/thermal_cli.py` | Skript |

## Tests
- `thermal`: Auswertung mit künstlichen CSVs (Stufen, Median, Drosselung inkl. Rücksprung, Lücken, Test-Ausschluss),
  State-Ablauf (Start, `until`, Auto-Ende), Tick schreibt Zeile / verwirft nach Lücke, Bericht DE+EN.
- Lastgenerator: Kinder sterben bei Abbruch (kurzer Test mit 1 s Last, Prozesse danach weg).
- `thermal_draw`: PNG wird erzeugt (ImageSurface, ohne Display).
- GUI-Test (nur xvfb/CI): Seite in DE und EN, mit und ohne Daten.

## Entscheidungen von mir (bitte prüfen)
- Phase endet automatisch nach 3 Tagen (einstellbar 1–14), damit man das Stoppen nicht vergisst.
- 15 s Takt Langzeit, 1 s im Test.
- Fester Test 3/10/5 min, Abbruch ohne Netzteil.
- Laststufen-Grenzen 10 % / 50 %.
- Seite unter „System“ (allgemeine Messfunktion, nicht nur Wartung).
- Ein Vergleichspaar; Neubeginn archiviert das alte.
