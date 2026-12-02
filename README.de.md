# ThinkTune

[English](README.md) · **Deutsch**

Kleines GTK3-Werkzeug fuer **ThinkPads unter Linux** (getestet: ThinkPad 13 Gen 1, Linux Mint 22 Cinnamon, X11).
Alles an einem Ort statt Konfigurationsdateien. Die Oberfläche gibt es auf Deutsch und Englisch (automatisch nach Systemsprache, erzwingbar mit `THINKTUNE_LANG=de|en`).


| Seite | Funktion |
|---|---|
| System | Modell, BIOS, Kernel, Temperaturen, Lüfter, Startzeit |
| Monitor | Live-Diagramme (5 Min.) für CPU-Temperatur, Lüfter, Leistung und CPU-Last; **Stromfresser**: Top-Prozesse und Aufwecker |
| Profile | **Ein-Klick-Profile** Leise / Ausgewogen / Max. Laufzeit / Leistung (TLP + Lüfter gemeinsam, ein Passwortdialog); **Einstellungen exportieren/importieren** für ein neues ThinkPad; Panel-Symbol an/aus |
| ThinkPad | Tastaturbeleuchtung, Deckel-/Tastenaktionen, Lüfter, Schlafmodus, Fingerabdruck-Status |
| Lüfter | Drehzahl/Stufe/Temperatur live, thinkfan installieren, Kurven Leise/Ausgewogen/Kühl, Rückweg zur Firmware |
| Akku | Gesundheit, Zyklen, Wh, Leistung, **Laufzeit-Schätzung und Akku-Tausch-Check**, **Verlauf der Gesundheit** (täglich, lokal), **Ladegrenze**, einmal voll laden |
| Energie | **Alle TLP-Parameter** mit Erklärung, Standardwerten, Suche und tlp-stat |
| TrackPoint | Geschwindigkeit, Beschleunigung, Mittelklick-Scrollen (bleibt nach Neustart) |
| Touchpad | Tippen-Klick, natürliches Scrollen, Zwei-Finger-Scrollen u. a. (Cinnamon/GNOME) |
| Gesten | Wisch-/Pinch-Gesten für 2/3/4 Finger, **frei konfigurierbar** inkl. Mac-Vorlage (Cinnamon, via touchegg) |
| Standby | Schlafmodus (deep/s2idle), Aufweck-Geräte, optionales Protokoll des **Akkuverlusts pro Standby** |
| Festplatte | Speicherplatz, SSD-Gesundheit (SMART) |
| Sicherung | Timeshift-Snapshot erstellen/anzeigen |
| Sicherheit | **Überblick** (Secure Boot, Verschlüsselung, TPM, Firewall, Updates, Bildschirmsperre, Swap); Firewall und automatische Sicherheitsupdates ein/aus |
| Firmware | BIOS-/Geräte-Updates über fwupd (LVFS): Geräte, Suche, Installation im Terminal |
| Dual-Boot | Uhrzeit-Abgleich mit Windows, Hinweis Schnellstart, NTFS-Partitionen |
| Wartung & BIOS | Hinweise für das ThinkPad 13 (Teile, Schrauben, Paste, BIOS-Tipps) |

**Panel-Symbol:** `thinktune --tray` zeigt Temperatur und Leistung im Panel, wechselt Profile über das Menü und öffnet ThinkTune. Nutzt XApp (Linux Mint), AyatanaAppIndicator oder GtkStatusIcon – was vorhanden ist.

Aenderungen an TLP schreibt ThinkTune **nur als Abweichung vom Standard** nach
`/etc/tlp.d/99-thinktune.conf` (per `pkexec`, mit Backup). Die Originaldateien bleiben unveraendert.

## Installation
Getestet auf Linux Mint (Debian/Ubuntu-Familie). Der Installer erkennt apt, dnf, pacman und zypper; auf Fedora, Arch und openSUSE ist ThinkTune **noch ungetestet**.
```bash
git clone https://github.com/rageltus/thinktune.git && cd thinktune
./install.sh        # Startmenue -> ThinkTune
```
Optional ein Grundprofil fuer ThinkPads (TLP, TRIM, schneller Start, Firewall) mit `bash setup.sh`; jeder Schritt wird einzeln abgefragt.

Deinstallation: `./uninstall.sh`

### Paket für Debian/Ubuntu/Mint
```bash
bash packaging/build-deb.sh          # -> dist/thinktune_<version>_all.deb
sudo apt install ./dist/thinktune_*_all.deb
```

## Entwicklung
```bash
python3 -m unittest discover -s tests          # Logik-Tests
xvfb-run -a python3 -m unittest tests.test_gui  # baut jede Seite auf Deutsch und Englisch auf
```
GitHub Actions führt beides aus, prüft die Shell-Skripte mit shellcheck und baut das .deb.

## Datenschutz
Alles bleibt lokal. Akku-Verlauf (`~/.local/share/thinktune/`) und Standby-Protokoll (`/var/log/thinktune-sleep.log`, nur nach Einschalten) werden nirgends hingeschickt. Firmware-Updates fragen den LVFS-Server nur auf Klick.

## Voraussetzungen
Linux mit systemd, Python 3, PyGObject + GTK 3 (mit cairo), `xinput` (TrackPoint, X11), `tlp` (Akku/Energie), `polkit` (pkexec).
Touchpad-Seite nutzt die Cinnamon-Einstellungen; unter anderen Desktops zeigt sie nichts an.

## Hinweise
- Unter Wayland funktioniert die TrackPoint-Seite nicht (xinput).
- Ladegrenze braucht Unterstuetzung durch Hardware und Kernel (`thinkpad_acpi`); START wird auf 0 gesetzt, weil manche Controller den Startwert ignorieren.
- Nicht von Lenovo. ThinkPad ist eine Marke von Lenovo.
- Lizenz: MIT

## Verwandte Projekte
ThinkTune ersetzt diese nicht, sondern bündelt die Einstellungen in einer Oberfläche:
- **TLP / TLPUI** – Energieverwaltung bzw. deren GUI; ThinkTune nutzt TLP im Hintergrund.
- **thinkfan** – Lüfterkurven; ThinkTune bietet eine Lüfter-Seite, die thinkfan einrichtet.
- **tpacpi-bat / thinkpad_acpi** – Ladegrenzen und Hotkeys; Ladegrenzen deckt TLP bereits ab.
- **tp_smapi** – nur für alte Modelle, überholt.
