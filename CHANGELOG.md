# Changelog

## Unreleased

**New**
- Warnings page: desktop notifications for CPU temperature, time left, battery level, memory, system disk and SSD temperature with your own limits; checked by the panel icon every 5 s, no false alarms from short spikes.
- Camera & microphone page: shows live which programs use the camera or microphone; optional notification when a use starts and a panel indicator (`● Cam Mic`).
- Panel menu: fan boost (last level and duration from the Fan page) and travel mode (charge to 100 % once, end with one click).
- Battery page: forecast when health drops below 50 % (linear trend, from 14 days of history).
- Disk page: SMART summary (condition, wear, power-on hours, data written, error counters) instead of raw output; all values on request.
- Choose which values the panel icon shows next to the symbol (Profiles → Panel icon, grouped): CPU/SSD temperature, power, time left, time to charge limit, battery level, fan speed, fan boost time left, CPU load, load average, CPU clock, memory in % and GB, swap, system disk usage, network rate, Wi-Fi signal, screen brightness, active profile; separator selectable, reset to default. Changes apply within a few seconds, no restart. Tooltip now also shows memory.
- System page shows used memory and swap.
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
