# Changelog

## Unreleased

**New**
- Choose which values the panel icon shows next to the symbol (Profiles → Panel icon): CPU temperature, power, time left, time to charge limit, battery level, fan speed, CPU load, CPU clock. Changes apply within a few seconds, no restart.
- Accurate time left on battery in the panel icon and on the Battery page: average draw of the last 15 min from the energy counter, actual capacity minus UPower's shutdown reserve, learned usage from earlier battery sessions right after unplugging, time to the charge limit while charging.
- Short fan boost on the Fan page: choose a level (1–7 or maximum) and a duration (30 s – 10 min); afterwards the fan returns to automatic control (a running thinkfan is restarted). Needs the fan control enabled in the kernel; the firmware watchdog switches back by itself within 2 minutes if anything hangs.
- Thermal comparison before/after: long-term recording per phase (panel icon, every 15 s), fixed 18-minute load test, comparison per load level, text report and chart. Command-line script `thinktune-thermal`. An aborted test keeps the previous one; a test run on battery is flagged in the report. Everyday medians use AC time only; throttling counts each physical core once; reports are never overwritten; the test stops if ThinkTune crashes; write errors of the recorder are shown on the page and in the panel tooltip.

**Fixes**
- `install.sh` / `uninstall.sh` no longer delete measurement data in `~/.local/share/thinktune` (battery history was wiped on every reinstall).

## 0.2.1

**Fixes**
- Changing a touchpad (or mouse) setting no longer resets the TrackPoint speed. Cinnamon/GNOME re-apply their mouse speed to every pointer device; ThinkTune now restores its TrackPoint values right afterwards.
- `.deb`: files are now always world-readable (644/755), independent of the build machine's checkout permissions.

**Panel icon**
- Starts at login by default (switch off under *Profiles → Panel icon*; the choice survives reinstalls).
- Monochrome symbolic icon that follows the panel theme (dark on light panels, light on dark panels).
- Only one icon at a time; opening ThinkTune restarts it if it was closed.

**Interface**
- Sidebar grouped into Overview, Power, Input, System and Help, with clearer page names.
- The GUI test now really builds every page and the main window in German and English.

**Install**
- `.deb`: `sudo apt install ./thinktune_0.2.1_all.deb`
- From source: `./install.sh`

## 0.2.0

First public version.
