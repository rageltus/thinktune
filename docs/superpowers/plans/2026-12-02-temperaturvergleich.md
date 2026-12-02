# Temperaturvergleich – Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Vorher/Nachher-Temperaturvergleich (Langzeit im Panel-Symbol + fester Lasttest) mit Auswertung, Grafik, Protokoll und Skript `thinktune-thermal`.

**Architecture:** GTK-freier Kern `thinktune/thermal.py` (Sensoren, Zustand, CSV, Aufzeichnung, Test, Auswertung, Berichtstext), reines-cairo-Zeichnen in `thinktune/thermal_draw.py` (GUI und PNG), CLI `thinktune/thermal_cli.py` + `bin/thinktune-thermal`, Seite `thinktune/ui_thermal.py`. Das Panel-Symbol ruft alle 15 s `thermal.tick()`.

**Tech Stack:** Python 3 stdlib (csv, json, multiprocessing, statistics), pycairo, PyGObject/GTK 3, unittest.

**Spec:** `docs/superpowers/specs/2026-12-02-temperaturvergleich-design.md`

## Global Constraints
- Ohne Root, keine neuen Pakete. Last per Python-Prozesse.
- Kein „Wärmeleitpaste“ in Namen/Oberfläche; Seite heißt „Temperaturvergleich“ / „Thermal comparison“, interner Name `thermal`, Gruppe „System“.
- Neue Texte nur als `T("Deutsch", "English")`; nie `_` als Parametername (`*_a`, `_unused`).
- Logik ohne GTK in `thermal.py`/`thermal_draw.py`; GUI nur in `ui_thermal.py`.
- Datenordner `~/.local/share/thinktune/thermal/` (Modulvariable `DIR`, für Tests umbiegbar).
- Langzeit-Takt 15 s, Test-Takt 1 s, Test 3/10/5 min (idle/load/cool), Phase standardmäßig 3 Tage (1–14).
- Laststufen: idle < 10 %, mid 10–50 %, high > 50 %; < 20 Punkte je Seite → „zu wenig Daten“.
- Lücke > 60 s zwischen Takten → Punkt verwerfen, nur Basis neu setzen.
- Vor jeder Änderung laufende ThinkTune-Prozesse beenden; GUI-Tests nur unter xvfb, nie auf dem echten Display.
- **Jede Task passt Doku mit an:** `README.md` (Nutzersicht), `CHANGELOG.md` (`## Unreleased`) im selben Commit wie der Code; `CLAUDE.md` nur lokal pflegen, **nie committen** (gitignored).
- Commits enden mit `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; direkt auf `main`.

## Review Focus
1. Test wird abgebrochen (Strg+C, GUI „Abbrechen“, Elternprozess stirbt) → keine Lastprozesse bleiben übrig (Task 3).
2. Rechner war im Standby/abgemeldet → kein Riesen-Lastwert aus einem 8-h-Intervall (Task 1, Lücken-Test).
3. Neustart setzt `throttle_ms` zurück → Drosselung pro Stunde wird nie negativ (Task 2).
4. Panel-Symbol und `thinktune-thermal record` laufen gleichzeitig → nur einer schreibt (Task 5).
5. CSV mit halber letzter Zeile (Absturz beim Schreiben) oder fehlende Werte (`temp_c` leer) → Auswertung läuft weiter (Task 2).

---

### Task 1: Sensor-Snapshot, Zustand, CSV und `tick`

**Files:**
- Create: `thinktune/thermal.py`
- Modify: `CLAUDE.md` (Modultabelle: `thermal.py`)
- Test: `tests/test_thermal.py`

**Interfaces:**
- Consumes: `sysinfo.cpu_temp()`, `sysinfo.fan_rpm()`, `sysinfo.cpu_times() -> (busy, total)`, `sysinfo.cpu_percent(prev, cur)`, `sysinfo.on_ac()`
- Produces:
  - Modulvariablen `DIR`, `CPU = "/sys/devices/system/cpu"`, `LONG_INTERVAL = 15`, `GAP = 60`, `PHASES = ("before", "after")`
  - `FIELDS = ["ts", "temp_c", "fan_rpm", "load_pct", "mhz", "throttle_ms", "ac"]`
  - `mhz() -> float|None` (Mittel `cpu*/cpufreq/scaling_cur_freq` / 1000)
  - `throttle_ms() -> int` (Summe `cpu*/thermal_throttle/core_throttle_total_time_ms` + `cpu0/.../package_throttle_total_time_ms`)
  - `snapshot(prev_times, now) -> (row: dict, times)` – row mit allen FIELDS; `ts` = `int(now)`, `ac` = 1/0/"" 
  - `load_state() -> dict` (Standard `{"phase": None, "started": None, "until": None, "note": ""}`), `save_state(d)`
  - `start_phase(phase, days=3, note="", now=None) -> dict`, `stop_phase() -> dict`
  - `path(phase, kind) -> str` mit kind `"long"|"test"` → `DIR/<phase>-<kind>.csv`
  - `append(phase, kind, row)` (Kopfzeile nur bei neuer Datei), `read_rows(phase, kind) -> list[dict]` (Zahlen als float/None)
  - `new_comparison(now=None) -> str|None` – verschiebt vorhandene CSVs, `state.json` und Berichte nach `DIR/archive/YYYY-MM-DD[-n]/`, liefert den Archivpfad (None, wenn nichts da war)
  - Klasse `Recorder` mit `tick(now=None) -> bool` (True = Zeile geschrieben); Modulfunktion `tick()` nutzt eine Modul-Instanz

- [ ] **Step 1: Failing tests** in `tests/test_thermal.py` (Fixture: `thermal.DIR` → tempdir, `sysinfo`-Funktionen per Monkeypatch auf feste Werte, `thermal.CPU` auf Fake-Baum mit 2 CPUs)
  - `test_state_start_stop`: `start_phase("before", days=3, note="x", now=1000)` → `until == 1000 + 3*86400` (als Zahl gespeichert), `load_state()["phase"] == "before"`; `stop_phase()` → phase None, note bleibt.
  - `test_start_rejects_bad_phase`: `start_phase("during")` → `ValueError`.
  - `test_tick_writes_row`: nach `start_phase`, `r = Recorder()`; `r.tick(now=t0)` → False (nur Basis); `r.tick(now=t0+15)` → True; `read_rows("before","long")` hat 1 Zeile mit allen FIELDS, `throttle_ms == 30+40+5` aus Fake-Baum.
  - `test_tick_gap_discards`: `tick(t0)`, `tick(t0+15)`, `tick(t0+15+3600)` → False und Zeilenzahl bleibt 1; `tick(+15)` danach → True.
  - `test_tick_auto_stop`: `start_phase(days=1, now=t0)`; `tick(now=t0+86400+1)` → False, `load_state()["phase"] is None`.
  - `test_tick_no_phase`: ohne Phase → False, keine Datei.
  - `test_new_comparison_archives`: CSVs + state anlegen → `new_comparison(now=…)` → Dateien liegen unter `archive/<datum>/`, `DIR` enthält keine CSV mehr; zweiter Aufruf am selben Tag → `archive/<datum>-2/`.
  - `test_read_rows_tolerates_broken_tail`: CSV mit halber letzter Zeile und leerem `temp_c` → `read_rows` liefert die ganzen Zeilen, `temp_c` None.
- [ ] **Step 2:** `python3 -m unittest tests.test_thermal -v` → FAIL (Modul fehlt)
- [ ] **Step 3:** `thermal.py` implementieren. Zustand in `DIR/state.json` (Zeiten als Unix-Sekunden). `append` öffnet mit `"a"`. `Recorder` hält `prev_times`, `prev_ts`; erster Takt und Takt nach Lücke > `GAP` setzen nur die Basis.
- [ ] **Step 4:** `python3 -m unittest tests.test_thermal -v` → PASS
- [ ] **Step 5:** Commit `thermal: sensors, state, csv and recorder tick`

### Task 2: Auswertung und Berichtstext

**Files:**
- Modify: `thinktune/thermal.py`
- Test: `tests/test_thermal.py`

**Interfaces:**
- Produces:
  - `BUCKETS = [("idle", 0, 10), ("mid", 10, 50), ("high", 50, 101)]`, `MIN_POINTS = 20`
  - `test_ranges(phase) -> list[(start_ts, end_ts)]` aus der Test-CSV der Phase
  - `summarize_long(rows, exclude=()) -> dict`: `{"buckets": {name: {"temp": median|None, "fan": median|None, "n": int}}, "throttle_s_per_h": float, "hours": float, "battery_share": float}`
  - `summarize_test(rows) -> dict`: `{"idle_temp", "load_temp" (Median letzte 5 min load), "max_temp", "load_mhz", "throttle_s", "cooldown_s"}` (Werte None, wenn nicht ermittelbar)
  - `compare() -> dict`: `{"note", "long": {"before": …, "after": …}, "test": {"before": …, "after": …}}` (fehlende Seite = None)
  - `report_text(cmp) -> str` (zweisprachig über `T`)

- [ ] **Step 1: Failing tests**
  - `test_buckets_median`: 30 Punkte Last 5 % mit 40/42/44 °C → idle temp 42, n 30; mid n < 20 → im Bericht „zu wenig Daten“/„not enough data“.
  - `test_throttle_reset_not_negative`: throttle_ms 0, 1000, 3000, 500 (Neustart), 1500 über 1 h → `throttle_s_per_h == 4.0`.
  - `test_exclude_test_ranges`: Punkte innerhalb `exclude` zählen nicht in `n`.
  - `test_summarize_test`: synthetischer Ablauf idle 45 °C (180 s), load ansteigend auf 80 °C (600 s), cool fällt linear auf 45 °C (300 s) → `load_temp == 80`, `max_temp == 80`, `cooldown_s` = Sekunden bis ≤ max(50, idle_temp+5).
  - `test_report_both_languages`: `i18n.LANG="de"` → enthält „Leerlauf“ und die Notiz; `"en"` → „Idle“; Δ-Spalte zeigt `-7.0` bei 48→41 °C.
  - `test_report_missing_after`: nur vorher-Daten → Bericht nennt „Nachher: noch keine Daten“ / „After: no data yet“, kein Fehler.
  - `test_battery_note`: Langzeitdaten mit > 20 % `ac == 0` → Bericht enthält Hinweis Akkubetrieb.
- [ ] **Step 2:** Tests → FAIL
- [ ] **Step 3:** Implementieren (statistics.median; Drosselung: Summe positiver Differenzen / 1000 / Stunden; Stunden = Summe der Abstände ≤ GAP). Bericht: Kopf mit Notiz und Zeiträumen, Tabelle Laststufen (°C, U/min, Δ °C), Drosselung s/h, Testblock, Hinweise (Raumtemperatur unbekannt, Akkuanteil, ungleiche Datenmenge > Faktor 2).
- [ ] **Step 4:** Tests → PASS
- [ ] **Step 5:** Commit `thermal: analysis and report`

### Task 3: Lastgenerator und fester Test

**Files:**
- Modify: `thinktune/thermal.py`
- Test: `tests/test_thermal.py`

**Interfaces:**
- Produces:
  - `STAGES = [("idle", 180), ("load", 600), ("cool", 300)]`
  - `start_load(n=None) -> list[multiprocessing.Process]`, `stop_load(procs)`
  - `run_test(phase, stages=STAGES, interval=1.0, on_row=None, allow_battery=False) -> bool` – schreibt `DIR/<phase>-test.csv` neu (alte Datei ersetzen), Zeilen mit FIELDS + `stage`; False bei Abbruch/ohne Netzteil; Lastprozesse immer in `finally` beendet

- [ ] **Step 1: Failing tests**
  - `test_load_children_die`: `p = start_load(2)`; alle `is_alive()`; `stop_load(p)`; nach 2 s keiner lebt.
  - `test_load_child_exits_without_parent`: Unterprozess (via `subprocess`, `python3 -c`) startet `start_load(1)`, gibt Kind-PID aus und beendet sich per `os._exit(0)`; innerhalb 5 s existiert die Kind-PID nicht mehr (`os.kill(pid, 0)` → `ProcessLookupError`).
  - `test_run_test_short`: `run_test("before", stages=[("idle",1),("load",1),("cool",1)], interval=0.5, allow_battery=True)` → True; CSV hat Zeilen mit allen drei `stage`-Werten; keine Lastprozesse übrig.
  - `test_run_test_needs_ac`: `sysinfo.on_ac` → False, ohne `allow_battery` → False, keine CSV.
- [ ] **Step 2:** Tests → FAIL
- [ ] **Step 3:** Implementieren: Kind = Endlosrechenschleife, prüft alle ~0,5 s `os.getppid() != ursprünglicher_ppid` → `os._exit(0)`; `daemon=True`. `run_test` fängt `KeyboardInterrupt` → False.
- [ ] **Step 4:** Tests → PASS
- [ ] **Step 5:** Commit `thermal: load generator and fixed test`

### Task 4: Zeichnen und PNG (nur cairo)

**Files:**
- Create: `thinktune/thermal_draw.py`
- Test: `tests/test_thermal.py`

**Interfaces:**
- Produces:
  - `BEFORE = (0.55, 0.55, 0.55)`, `AFTER = (0.29, 0.56, 0.89)`
  - `draw_bars(cr, w, h, groups, fg=(0,0,0))` – `groups = [(label, before|None, after|None)]`, Werte über Balken, Legende „Vorher/Nachher“ (`T`)
  - `draw_lines(cr, w, h, series, unit="°C", fg=(0,0,0))` – `series = [(label, color, [(x_s, y)])]`, x in Minuten beschriftet
  - `save_png(path, cmp, width=900, height=620)` – oben Balken (Alltag °C je Stufe), unten Linien (Testkurven); fehlende Daten → Text „keine Daten“

- [ ] **Step 1: Failing tests** (`cairo.ImageSurface`, kein Display)
  - `test_draw_functions_no_crash`: beide Funktionen mit leeren, None-haltigen und normalen Daten auf 400×200-Surface.
  - `test_save_png`: `save_png(tmp/"r.png", cmp)` → Datei beginnt mit `b"\x89PNG"`, Größe 900×620 (`cairo.ImageSurface.create_from_png`).
- [ ] **Step 2:** Tests → FAIL
- [ ] **Step 3:** Implementieren
- [ ] **Step 4:** Tests → PASS
- [ ] **Step 5:** Commit `thermal: cairo drawing and png export`

### Task 5: Skript `thinktune-thermal`

**Files:**
- Modify (Doku): `README.md` (Abschnitt „Thermal comparison“ mit Skriptbefehlen), `CHANGELOG.md`, `CLAUDE.md` (Befehle + `thermal_cli.py`)
- Create: `thinktune/thermal_cli.py`, `bin/thinktune-thermal` (wie `bin/thinktune`, ruft `thermal_cli.main(sys.argv[1:])`)
- Modify: `thinktune/autostart.py` (Lock generalisieren), `install.sh` (Zeile 32: zweites `install -m 755`), `uninstall.sh`, `packaging/build-deb.sh:14`
- Test: `tests/test_thermal.py`, `tests/test_core.py` (Autostart-Tests bleiben grün)

**Interfaces:**
- Consumes: Tasks 1–4; `autostart.acquire()`/`tray_running()`
- Produces:
  - `autostart.acquire(name="tray") -> bool`, `autostart.running(name="tray") -> bool` (Lock `…/thinktune-<name>.lock`; `tray_running()` bleibt als Alias)
  - Recorder-Lock-Name `"thermal-record"`: `tick()` im Tray und `record` im Skript schreiben nur, wenn sie diesen Lock halten
  - `thermal_cli.main(argv) -> int` mit Befehlen `start before|after [--days N] [--note TEXT]`, `stop`, `record`, `test before|after [--allow-battery]`, `status`, `report [--png DATEI]`; `--days` außerhalb 1–14 → Fehler, Exit 2

- [ ] **Step 1: Failing tests**
  - `test_cli_start_status_stop`: `main(["start","before","--days","2","--note","x"])` → 0; `status` gibt Phase und Notiz aus (stdout abfangen); `stop` → 0.
  - `test_cli_days_range`: `--days 0` und `--days 15` → 2.
  - `test_cli_report_png`: mit Fixture-CSVs → `report --png f.png` → 0, Datei ist PNG, stdout enthält Bericht.
  - `test_single_writer`: `autostart.acquire("thermal-record")` im Test gehalten → zweiter `Recorder` mit Lock-Prüfung schreibt nicht (Lock-Haltender simuliert per separatem Prozess wie in `TestAutostart`).
- [ ] **Step 2:** Tests → FAIL
- [ ] **Step 3:** Implementieren (argparse, Texte über `T`); `bash -n install.sh uninstall.sh packaging/build-deb.sh`
- [ ] **Step 4:** `python3 -m unittest discover -s tests` → PASS; `bash packaging/build-deb.sh` → `.deb` enthält `usr/bin/thinktune-thermal` (755)
- [ ] **Step 5:** Commit `thermal: cli script thinktune-thermal`

### Task 6: Aufzeichnung im Panel-Symbol

**Files:**
- Modify: `thinktune/tray.py` (`Tray.__init__`), `README.md` (Panel-Symbol zeichnet während einer Phase auf), `CLAUDE.md` (`tray.py`-Zeile)

**Interfaces:**
- Consumes: `thermal.tick()`, `thermal.LONG_INTERVAL`, `autostart.acquire("thermal-record")`

- [ ] **Step 1:** In `Tray.__init__`: einmal `autostart.acquire("thermal-record")` versuchen; bei Erfolg `GLib.timeout_add_seconds(thermal.LONG_INTERVAL, self.thermal_tick)`; `thermal_tick` ruft `thermal.tick()` in `try/except Exception` und gibt immer True zurück. Tooltip ergänzt „Aufzeichnung: vorher/nachher“ wenn Phase aktiv (`T`).
- [ ] **Step 2:** `python3 -m unittest discover -s tests` → PASS (GUI-Test `test_tray_builds` nur in CI/xvfb)
- [ ] **Step 3:** Commit `tray: record thermal phase every 15 s`

### Task 7: Seite „Temperaturvergleich“

**Files:**
- Create: `thinktune/ui_thermal.py` (`ThermalPage(Gtk.Box)`)
- Modify (Doku): `README.md` (Seite, Ablauf vorher/nachher), `CHANGELOG.md`, `CLAUDE.md` (UI-Tabelle, 18 Seiten)
- Modify: `thinktune/app.py` (`groups` → „System“: `("thermal", T("Temperaturvergleich", "Thermal comparison"), ThermalPage)` nach „Datenträger“; `scrolled`-Tupel ergänzen), `tests/test_gui.py` (PAGES + Erwartung 18 Einträge)

**Interfaces:**
- Consumes: `thermal.load_state/start_phase/stop_phase/compare/report_text/read_rows`, `thermal_draw.draw_bars/draw_lines/save_png`

- [ ] **Step 1: Failing GUI-Test** (nur xvfb/CI): `("ui_thermal", "ThermalPage")` in `PAGES`; `test_main_window` erwartet 18 Einträge; neuer `test_thermal_page_with_data`: Fixture-CSVs in tempdir (`thermal.DIR`), Seite baut in DE und EN ohne Exception.
- [ ] **Step 2:** Lokal nur Logik-Tests; GUI-Test via CI (oder `xvfb-run`, falls installiert) → FAIL
- [ ] **Step 3:** Seite gemäß Skizze im Spec: Notizfeld (speichert in `state.json` bei Fokusverlust), je Phase Status-Zeile + Buttons Starten/Beenden + Tage-SpinButton (1–14, Standard 3), Test-Button startet `thinktune-thermal test <phase>` per `subprocess.Popen` (Hinweisdialog vorher: Netzteil, Programme schließen), Fortschritt per `GLib.timeout_add_seconds(2)` aus der Test-CSV; Button „Neuer Vergleich“ (mit Rückfrage) ruft `new_comparison()`; „Abbrechen“ beendet den Unterprozess (`terminate`). Vergleich: `Gtk.DrawingArea` je Grafik ruft `draw_bars`/`draw_lines` mit Theme-Vordergrundfarbe; Textbericht in `textview`; Button „Protokoll speichern“ → `report-YYYY-MM-DD.txt` + `.png` in `thermal.DIR`, Meldung mit Pfad.
- [ ] **Step 4:** Logik-Tests PASS; GUI-Test in CI PASS
- [ ] **Step 5:** Commit `ui: thermal comparison page`

### Task 8: Doku-Abgleich und Abschluss

**Files:**
- Modify: `README.md`, `CLAUDE.md`, `CHANGELOG.md` – gegen den fertigen Stand prüfen (Befehle, Seitenzahl 18, Modultabelle, Datenordner), Lücken schließen

- [ ] **Step 1:** Doku gegen Code abgleichen und Lücken schließen
- [ ] **Step 2:** `python3 -m unittest discover -s tests` → OK; `bash -n` aller Skripte
- [ ] **Step 3:** ThinkTune-Prozesse beenden, `bash install.sh`, `thinktune-thermal status` → „keine Phase aktiv“; Panel-Symbol läuft wieder
- [ ] **Step 4:** Commit `docs: thermal comparison`, `git push`
