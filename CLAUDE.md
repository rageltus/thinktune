# ThinkTune – Arbeitsnotizen für Claude Code

GTK-3-Einstellungswerkzeug für ThinkPads unter Linux (Python 3, PyGObject). Oberfläche Deutsch/Englisch.
Repo: https://github.com/rageltus/thinktune · Lizenz MIT · Version in `thinktune/__init__.py` (aktuell 0.3.0; Release: Tag `vX.Y.Z` pushen → CI baut .deb und legt GitHub-Release mit Abschnitt aus `CHANGELOG.md` an).

## Zusammenarbeit
- Antworten auf **Deutsch**, knapp, Tabellen bevorzugt, immer den pragmatischen Weg nennen, Datenschutz beachten.
- Entwicklungsgerät: ThinkPad 13 Gen 1 (20GJ), Linux Mint 22.3 Cinnamon, **X11**. Akku heißt `BAT1`
  (Design 42 Wh, ca. 65 % Restkapazität). Fingerprint-Sensor intern (VFS5011) unter Linux unbrauchbar.
- Skripte laufen **ohne sudo**; Root-Aktionen nur über `pkexec` (ein Passwortdialog pro Aktion).
- Nichts installieren, was nicht aus den Distributions-Repos kommt (keine PPAs, kein Flatpak – bewusst verworfen).
- `ThinkPad` ist eine Lenovo-Marke → nicht in den Programmnamen; README-Hinweis „Not affiliated" bleibt.

## Befehle
Vor jeder Änderung laufende ThinkTune-Prozesse beenden (App, `--tray`) – nicht mit `pkill -f thinktune` (trifft die eigene Shell).

```bash
python3 -m unittest discover -s tests            # Logik-Tests (ohne GTK, überspringen GUI-Test)
xvfb-run -a python3 -m unittest tests.test_gui   # baut jede Seite in DE und EN – NUR unter xvfb, nie auf dem echten Display
# lokal ohne xvfb, unsichtbar (Broadway + eigene D-Bus-Sitzung, kein Panel-Symbol im echten Panel):
broadwayd --address 127.0.0.1 --port 8099 :9 & dbus-run-session -- env GDK_BACKEND=broadway BROADWAY_DISPLAY=:9 DISPLAY= GSETTINGS_BACKEND=memory python3 -m unittest tests.test_gui; kill %1
shellcheck -S error install.sh uninstall.sh setup.sh packaging/build-deb.sh
bash packaging/build-deb.sh                      # -> dist/thinktune_<ver>_all.deb (dist/ ist gitignored)
bin/thinktune [--page NAME] [--tray] [--apply] [--version]
bin/thinktune-thermal status                     # Temperaturvergleich im Terminal (start/stop/test/report)
THINKTUNE_LANG=en bin/thinktune                  # Sprache erzwingen
```
Abhängigkeiten zum Testen: `python3-gi python3-gi-cairo gir1.2-gtk-3.0 xvfb`. Ohne `python3-gi-cairo`
zeichnen die Diagramme nicht (Fehler „foreign struct converter for cairo.Context").
CI: `.github/workflows/ci.yml` (Tests, GUI-Test unter xvfb, shellcheck, .deb als Artefakt; Tag `v*` → GitHub-Release mit .deb).

## Aufbau
**Regel:** Logik in GTK-freien Modulen (testbar), Oberfläche in `ui_*.py`.

| Modul (ohne GTK) | Inhalt |
|---|---|
| `tlpconf.py` | TLP lesen (defaults → /etc/tlp.conf → /etc/tlp.d/*), nur Abweichungen schreiben nach `/etc/tlp.d/99-thinktune.conf` (bzw. Altlast `99-thinkpad13.conf`, falls vorhanden). `render_overrides`, `merged_overrides`, `set_params`, `INSTALL_SNIPPET` |
| `sysinfo.py` | /sys, /proc: Akku (Wh, Watt, `verdict`), Temperatur, Lüfter, CPU-/Prozess-Zeiten, Interrupts, `mem` (RAM/Swap), Panel-Werte `disk_temp`, `net_bytes`/`net_rate`, `wifi_quality`, `root_usage`, `loadavg`, `brightness`. Pfade (`PS`, `PROC` …) als Modulvariablen für Tests |
| `fanctl.py` | thinkfan: Profile quiet/balanced/cool, `make_conf`, `APPLY_SNIPPET`, `OFF_SNIPPET`; Boost: `boost_argv(sek, stufe)` (30–600 s, Stufe 1–7/`full-speed`), `BOOST_SNIPPET` (Watchdog 120 s + Stufe, Hintergrundschleife erneuert alle 30 s, danach `level auto`/`watchdog 0`, thinkfan ggf. wieder an), `boost_stop_argv`, `boost_state` (Zustand `/run/thinktune-fan-boost`: „Ende Stufe thinkfan“), `can_boost` (braucht `fan_control=1`) |
| `thermal.py` | Temperaturvergleich vorher/nachher: Sensor-Snapshot (Temp, Lüfter, Last, MHz, Drosselung, Netz), Phasen in `~/.local/share/thinktune/thermal/state.json`, CSV je Phase (`before|after-long|test.csv`), `Recorder.tick` (15 s, Lücke > 60 s verworfen, Auto-Ende), `new_comparison` (Archiv); Auswertung `summarize_long` (Laststufen idle/mid/high, Drosselung s/h, Akkuanteil, Testzeiten ausgeschlossen), `summarize_test`, `compare`, `report_text` (DE/EN); fester Test `run_test` (3/10/5 min, 1 s; schreibt `<phase>-test-running.csv`, ersetzt `<phase>-test.csv` nur bei Erfolg; Last per `start_load` mit fork-Kontext: Kinder beenden sich selbst, wenn der Elternprozess stirbt); `last_row` liest nur das Dateiende (Live-Anzeige); Drosselung je physischem Kern einmal (None ohne Zähler); Alltags-Mediane nur Netzbetrieb; Schreibfehler der Aufzeichnung über `set_record_error`/`record_error` (Datei in `$XDG_RUNTIME_DIR`); `report_base` überschreibt nie |
| `thermal_draw.py` | nur cairo: `draw_bars`, `draw_lines`, `bar_groups`, `line_series`, `save_png` (900×620) – GUI und Protokoll-PNG zeichnen identisch |
| `autostart.py` | Panel-Symbol: Autostart-Eintrag (`Hidden=true` statt Löschen = Abwahl bleibt), Einzelinstanz per Lock in `$XDG_RUNTIME_DIR`, `start_tray` |
| `profiles.py` | Ein-Klick-Profile (TLP + Lüfter in **einem** pkexec-Aufruf via `build_script`), Zustand in `~/.config/thinktune/state.json` |
| `battime.py` | Restlaufzeit: `Estimator` (Fenster 15 min, Reset bei Statuswechsel/Lücke > 90 s; Verbrauch aus Energieabnahme ab 3 min/0,15 Wh, sonst Trapez-Mittel `power_now`), Reserve aus `/etc/UPower/UPower.conf` (`reserve`), Ladegrenze, gelernter Verbrauch (`remember`/`typical`, Median, `~/.local/share/thinktune/battery-usage.json`, Sitzungen ≥ 10 min) wird anfangs beigemischt (`basis` „mix“); Tray schreibt Messpunkte nach `$XDG_RUNTIME_DIR/thinktune-battery.json`, GUI übernimmt sie per `live()` (sonst misst sie selbst); `describe`, `fmt` |
| `traycfg.py` | Werte neben dem Panel-Symbol: `GROUPS`, `ITEMS` (Schlüssel, Gruppe, DE, EN, Breiten-Beispiel: temp, ssd, power, time, charge, percent, fan, boost, load, loadavg, mhz, ram, ramgb, swap, disk, net, wifi, bright, profile), `DEFAULT`, `SEPS`, `load`/`load_sep`/`save` (`~/.config/thinktune/tray.json`, leere Liste = nur Symbol), `label`, `fmt`, `rate`, `guide` (Platzhalter für Ayatana); Tray liest bei geänderter mtime neu und fragt teure Werte nur ab, wenn gewählt |
| `history.py` | Akku-Gesundheit 1×/Tag nach `~/.local/share/thinktune/battery-history.csv`; `forecast` (lineare Regression, ab 14 Tagen, Datum < 50 %) |
| `alerts.py` | Warnungen: `RULES` (temp, time, percent, ram, disk, ssd; Grenze, Richtung, Hysterese), `Watcher.check` (HOLD 20 s, einmal bis Erholung, Akku alle 10 min erneut), Konfig `~/.config/thinktune/alerts.json` (+ `privacy.on`), `notify` (notify-send) |
| `privacy.py` | Kamera: `/proc/*/fd` → `/dev/video*`; Mikrofon: `pactl list source-outputs` (`parse_pactl`, ohne Monitor/`stream.capture.sink`), sonst ALSA-Status; `changes` für Meldungen |
| `smart.py` | `smartctl -j -H -A -i` per pkexec (`argv` prüft Gerätenamen), `parse` (ATA + NVMe), `verdict` good/watch/bad, `summary_text`, `details` |
| `charge.py` | Reise-Modus: `tlp fullcharge BAT` / `tlp setcharge BAT` (stellt Konfig-Grenze her), `travel_active` (Grenze 100 bei Konfig < 100) |
| `sleeplog.py` | Standby: mem_sleep, Wakeup-Geräte, systemd-sleep-Hook (`/usr/lib/systemd/system-sleep/thinktune` → `/var/log/thinktune-sleep.log`), Auswertung |
| `backupcfg.py` | Export/Import JSON (TLP, TrackPoint, gsettings-Schemas, Profil); `validate` gegen Shell-Injection; Ladeschwellen auf lokalen Akku umbenennen |
| `secstat.py` | Nur lesend: UEFI, Secure Boot, LUKS, TPM, Firewall, Auto-Updates, Bildschirmsperre, Swap |
| `trackpoint.py` | xinput/libinput, Konfig `~/.config/thinktune/trackpoint.json`; `watch()` setzt Werte nach Maus-/Touchpad-gsettings-Änderung neu (Cinnamon überschreibt sonst den TrackPoint), läuft in Tray und App |
| `thermal_cli.py` | Skript `bin/thinktune-thermal`: `start before|after [--days 1–14] [--note]`, `stop`, `record`, `test before|after [--allow-battery] [--with-parent: Abbruch, wenn die GUI stirbt]`, `status`, `report [--png]`; nur ein Aufzeichner (Lock `thermal-record` über `autostart.acquire(name)`) |
| `i18n.py`, `strings.py` | Übersetzung, siehe unten |

| UI | Seite |
|---|---|
| `app.py` | `build_window`: Fenster, gruppierte Seitenleiste (`groups`: Übersicht/Energie/Eingabe/System/Hilfe; `alerts` = Warnungen unter Übersicht, `privacy` = Kamera & Mikrofon und `thermal` = Temperaturvergleich unter System; interne Namen = `--page`), `--apply` (Autostart: TrackPoint + Akku-Verlauf), `--tray` |
| `ui_system`, `ui_monitor`, `ui_profiles`, `ui_thinkpad`, `ui_fan`, `ui_battery`, `ui_energy`, `ui_trackpoint`, `ui_touchpad`, `ui_gestures`, `ui_sleep`, `ui_disk`, `ui_backup`, `ui_security`, `ui_firmware`, `ui_dualboot`, `ui_wartung`, `ui_thermal`, `ui_alerts`, `ui_privacy` | je eine Seite (20) |
| `tray.py` | Panel-Symbol: XApp.StatusIcon → AyatanaAppIndicator3 → Gtk.StatusIcon; alle 15 s `thermal.tick()` (Aufzeichnung Temperaturvergleich), alle 5 s Restlaufzeit (`battime`), Label aus `traycfg` (Auswahl auf der Profilseite), Warnungen (`alerts`), Kamera/Mikrofon (`privacy`, nur wenn Anzeige oder Meldung an); Menü: Lüfter-Boost (`fanctl.load_boost_prefs`, `~/.config/thinktune/boost.json`, von der Lüfterseite gesetzt) und Reise-Modus (`charge`); Tooltip zeigt aktive Phase, Boost, Reise-Modus, Kamera/Mikro |
| `widgets.py` | `Chart` (Cairo-Liniendiagramm) |
| `common.py` | `page`, `heading`, `dim`, `msg`, `run_async`, `textview`, Distro-Erkennung, `install_cmd` |

Eine Seite, die beim Aufbau wirft, wird in `app.py` als „Fehler: …" angezeigt statt die App zu beenden.
Seiten ohne eigenen ScrolledWindow werden in `app.py` eingewickelt (Liste dort pflegen).

## Konventionen
- **Jede Änderung passt die Doku mit an:** `README.md` (Nutzersicht), `CLAUDE.md` und `CHANGELOG.md` (`## Unreleased`) im selben Commit wie der Code.
- **Übersetzung:** Alte Texte: `_("ascii-deutscher Schlüssel")` + Eintrag in `strings.py` `(Schlüssel, Deutsch, Englisch)`.
  Neue Texte: `T("Deutsch", "English")` direkt im Code. Test prüft: alle `_()`-Schlüssel in TABLE, `T` immer 2 Argumente.
- **Nie `_` als Parametername** (`lambda *_`, `for x, _ in …`) – überdeckt die Übersetzungsfunktion. Stattdessen `*_a`, `_unused`. Test prüft das.
- In `ui_battery.py` heißt tlpconf `TLP` (nicht `T`, Kollision mit i18n).
- `install.sh`/`uninstall.sh` löschen nur `~/.local/share/thinktune/thinktune` (Programm), nie die Messdaten daneben. Mit `THINKTUNE_TEST=1` kein `pkill`/Tray-Start (für Tests).
- `i18n.LANG` wird beim Import festgelegt; Code muss `i18n.LANG` zur Laufzeit lesen (nicht `from .i18n import LANG`), Tests setzen es direkt.
- Root-Aktionen: Shell-Schnipsel mit Positionsargumenten (`"$1"`), Daten über Temp-Dateien, nie Werte in den Befehl interpolieren.
- Distro-unabhängig: apt/dnf/pacman/zypper (`common.install_cmd`, `install.sh`, `setup.sh`); Auto-Updates nur Debian-Familie.
- Shell-Skripte zweisprachig über `t "de" "en"`; vor Commit `bash -n` + shellcheck.

## Stand / offen
| Thema | Stand |
|---|---|
| Am Gerät | 0.3.0 per `install.sh` installiert (04.12.2026), Panel-Symbol (XApp, symbolisch) läuft, TrackPoint-Wächter am Gerät geprüft (02.12.2026). Einzelne Seiten noch nicht systematisch am Gerät durchgetestet |
| Ungetestet am Gerät | pkexec-Abläufe (Profile, Lüfter, Lüfter-Boost, Reise-Modus, SMART-Abfrage, Standby-Hook, Import), thinkfan-Einrichtung, Firmware-Update im Terminal, Temperaturvergleich (fester Test 18 min, 3-Tage-Phase) |
| GitHub | Repo angelegt; erster Push über `~/claude_scripteLinux/41-github-push.sh` (Token mit Contents + Workflows) |
| `ui_wartung.py` | eigene `TEXT_DE`/`TEXT_EN`, ThinkPad-13-spezifisch (Teile, Schrauben, HMM-Seiten) |
| Releases | v0.3.0 auf GitHub (CI-Release-Job): Temperaturvergleich, Lüfter-Boost, Restlaufzeit, Panel-Werte, Warnungen, Kamera/Mikrofon, Reise-Modus, Akku-Prognose, SMART-Zusammenfassung |
| Ideen | Aufräumen (Paket-Cache, Journal, alte Kernel, Vorschaubilder) – vom Nutzer auf später gelegt; Profil-Automatik; Verbrauch pro Tag; README-Screenshots, Fedora/Arch real testen, Wayland-Alternative für TrackPoint |
| Verwandt | Tray-Icons von KeePassXC/Synology Drive passend zu hellem/dunklem Theme (separates Skript `42-tray-icons.sh`, nicht Teil von ThinkTune) |
