# ThinkTune

**English** · [Deutsch](README.de.md)

Small GTK3 tool for **ThinkPads on Linux** (tested: ThinkPad 13 Gen 1, Linux Mint 22 Cinnamon, X11).
Everything in one place instead of config files. The UI is available in English and German (follows the system language; force with `THINKTUNE_LANG=de|en`).

| Page | Function |
|---|---|
| System | Model, BIOS, kernel, temperatures, fan, memory and swap usage, boot time |
| Monitor | Live charts (5 min) for CPU temperature, fan, power and CPU load; **power hogs**: top processes and wakeup sources |
| Profiles | **One-click profiles** Quiet / Balanced / Max. runtime / Performance (TLP + fan together, one password prompt); **export/import settings** to move to a new ThinkPad; panel icon on/off and **which values it shows** |
| Warnings | **Desktop notifications** when CPU temperature, time left, battery level, memory, system disk or SSD temperature cross a limit you set (held 20 s, once until it recovers; battery warnings repeat every 10 min); notification when a program starts using camera or microphone |
| ThinkPad | Keyboard backlight, lid/button actions, fan, sleep mode, fingerprint status |
| Fan | Live speed/level/temperature, **short fan boost** (level 1–7 or maximum, 30 s–10 min, then back to automatic), install thinkfan, Quiet/Balanced/Cool curves, one-click return to firmware control |
| Battery | Health, cycles, Wh, power draw, **accurate time left** (see below), **runtime estimate and replacement check**, **health history** (daily, local), **charge limit**, one-time full charge, **forecast** when health drops below 50 % (from 14 days of history) |
| Energy | **All TLP parameters** with explanations, defaults, search and tlp-stat |
| TrackPoint | Speed, acceleration, middle-button scrolling (persists across reboots) |
| Touchpad | Tap to click, natural scrolling, two-finger scrolling etc. (Cinnamon/GNOME) |
| Gestures | Swipe/pinch gestures for 2/3/4 fingers, **fully configurable** incl. a Mac-style preset (Cinnamon, via touchegg) |
| Standby | Sleep mode (deep/s2idle), wakeup devices, optional log of **battery drain per suspend** |
| Disk | Free space, **SSD health summary** (SMART via smartctl: condition, wear, power-on hours, data written, error counters; all values on request) |
| Backup | Create/list Timeshift snapshots |
| Camera & microphone | Live: which programs are using the camera or microphone right now (no root; microphone via PulseAudio/PipeWire) |
| Security | **Overview** (Secure Boot, disk encryption, TPM, firewall, updates, screen lock, swap); firewall and automatic security updates on/off |
| Firmware | BIOS/device updates via fwupd (LVFS): list devices, check, install in a terminal |
| Dual boot | Clock sync with Windows, fast-startup hint, NTFS partitions |
| Maintenance & BIOS | Notes for the ThinkPad 13 (parts, screws, thermal paste, BIOS tips) |

**Panel icon:** records the thermal comparison while a phase is active (see below). Starts at login by default (switch off under Profiles → Panel icon). `thinktune --tray` shows **your choice of values** next to the icon – CPU/SSD temperature, power, time left, time to charge limit, battery level, fan speed and boost time, CPU load, load average, CPU clock, memory (% and GB), swap, system disk usage, network rate ↓↑, Wi-Fi signal, screen brightness, active profile; separator selectable (default: temperature, power, time left; choose under Profiles → Panel icon, applies within seconds). The tooltip always shows temperature, fan, battery, memory and time left, plus camera/microphone use, fan boost and travel mode when active. The menu has quick actions: **fan boost** with the last level/duration from the Fan page, **travel mode** (charge to 100 % once via TLP; ends with one click or at the next boot) – switches profiles via its menu and opens ThinkTune. Uses XApp (Linux Mint), AyatanaAppIndicator or GtkStatusIcon – whatever is available.

TLP changes are written **only as deviations from the defaults** to `/etc/tlp.d/99-thinktune.conf` (via `pkexec`, with a backup). Original files stay untouched.

**Time left on battery** – more stable than the desktop applet: usable energy (actual capacity, not design, down to UPower's shutdown level `PercentageAction`) divided by the average draw of the last 15 minutes, measured from the battery's energy counter instead of the jumpy momentary value. Right after unplugging, the learned average of earlier battery sessions (≥ 10 min, last 30, stored in `~/.local/share/thinktune/battery-usage.json`) is blended in. While charging it shows the time until the charge limit. Restarts after plugging in/out and after standby.

**Thermal comparison (before/after)** – page *System → Thermal comparison* or the script below: measure how well the device cools before and after a change – new thermal paste, a cleaned fan, a BIOS update, different power settings. Each phase (default 3 days) records temperature, fan speed, load, clock and throttling every 15 s while the panel icon runs; a fixed 18-minute test (3 min idle, 10 min full load, 5 min cool-down) gives a directly comparable curve. The result compares medians per load level (AC time only – battery time uses other power settings) and both test curves, as text and chart. All data stays local in `~/.local/share/thinktune/thermal/`.

```bash
thinktune-thermal start before --note "new thermal paste"   # long-term phase (panel icon records)
thinktune-thermal test before                               # fixed test, plugged in, 18 min
# … make the change …
thinktune-thermal start after
thinktune-thermal test after
thinktune-thermal report --png comparison.png               # text report + chart
thinktune-thermal status | stop | record
```

## Installation
Tested on Linux Mint (Debian/Ubuntu family). The installer detects apt, dnf, pacman and zypper; on Fedora, Arch and openSUSE ThinkTune is **still untested**.
```bash
git clone https://github.com/rageltus/thinktune.git && cd thinktune
bash install.sh     # start menu -> ThinkTune
```
Optional base profile for ThinkPads (TLP, TRIM, fast boot, firewall): `bash setup.sh`; every step is asked separately.

Uninstall: `bash uninstall.sh`

### Debian/Ubuntu/Mint package
```bash
bash packaging/build-deb.sh          # -> dist/thinktune_<version>_all.deb
sudo apt install ./dist/thinktune_*_all.deb
```

## Development
```bash
python3 -m unittest discover -s tests          # logic tests
xvfb-run -a python3 -m unittest tests.test_gui  # builds every page in DE and EN
```
GitHub Actions runs both, checks the shell scripts with shellcheck and builds the .deb.

## Privacy
Everything stays local. The battery history and learned battery usage (`~/.local/share/thinktune/`) and the standby log (`/var/log/thinktune-sleep.log`, opt-in) are never sent anywhere. Firmware updates contact the LVFS only when you click.

## Requirements
Linux with systemd, Python 3, PyGObject + GTK 3 (with cairo), `xinput` (TrackPoint, X11), `tlp` (battery/energy), `polkit` (pkexec).
The touchpad page uses Cinnamon/GNOME settings; on other desktops it shows nothing.

## Notes
- The TrackPoint page does not work under Wayland (xinput).
- Charge limits need hardware and kernel support (`thinkpad_acpi`); START is set to 0 because some controllers ignore the start value.
- Not affiliated with Lenovo. ThinkPad is a trademark of Lenovo.
- License: MIT

## Related projects
ThinkTune does not replace these; it bundles settings in one UI:
- **TLP / TLPUI** – power management and its GUI; ThinkTune uses TLP in the background.
- **thinkfan** – fan curves; ThinkTune's Fan page sets it up.
- **tpacpi-bat / thinkpad_acpi** – charge thresholds and hotkeys; TLP already covers thresholds.
- **tp_smapi** – old models only, obsolete.
