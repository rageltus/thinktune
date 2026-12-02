#!/usr/bin/env bash
# Baut ein .deb fuer Debian/Ubuntu/Linux Mint. Ergebnis: dist/thinktune_<version>_all.deb
# Builds a .deb for Debian/Ubuntu/Linux Mint. Output: dist/thinktune_<version>_all.deb
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
VER=$(python3 -c "import sys; sys.path.insert(0, '$HERE'); from thinktune import VERSION; print(VERSION)")
ROOT=$(mktemp -d)
trap 'rm -rf "$ROOT"' EXIT

install -d "$ROOT/DEBIAN" "$ROOT/usr/bin" "$ROOT/usr/share/thinktune" "$ROOT/usr/share/applications" \
           "$ROOT/etc/xdg/autostart" "$ROOT/usr/share/doc/thinktune"
cp -r "$HERE/thinktune" "$ROOT/usr/share/thinktune/"
find "$ROOT" -name __pycache__ -prune -exec rm -rf {} +
install -m 755 "$HERE/bin/thinktune" "$ROOT/usr/bin/thinktune"
install -m 755 "$HERE/bin/thinktune-thermal" "$ROOT/usr/bin/thinktune-thermal"
install -m 644 "$HERE/LICENSE" "$ROOT/usr/share/doc/thinktune/copyright"
install -m 644 "$HERE/README.md" "$ROOT/usr/share/doc/thinktune/README.md"

cat > "$ROOT/usr/share/applications/thinktune.desktop" <<EOD
[Desktop Entry]
Type=Application
Name=ThinkTune
Comment=ThinkPad settings: battery, power, fan, TrackPoint, touchpad
Comment[de]=ThinkPad-Einstellungen: Akku, Energie, Lüfter, TrackPoint, Touchpad
Exec=/usr/bin/thinktune
Icon=preferences-system
Categories=Settings;HardwareSettings;
Keywords=ThinkPad;TLP;Battery;Akku;TrackPoint;Touchpad;Fan;Lüfter;
EOD
cat > "$ROOT/etc/xdg/autostart/thinktune-apply.desktop" <<EOD
[Desktop Entry]
Type=Application
Name=ThinkTune: apply settings
Name[de]=ThinkTune: Einstellungen anwenden
Exec=/usr/bin/thinktune --apply
NoDisplay=true
X-GNOME-Autostart-enabled=true
EOD
cat > "$ROOT/etc/xdg/autostart/thinktune-tray.desktop" <<EOD
[Desktop Entry]
Type=Application
Name=ThinkTune Tray
Name[de]=ThinkTune Panel-Symbol
Exec=/usr/bin/thinktune --tray
Icon=preferences-system
NoDisplay=true
X-GNOME-Autostart-enabled=true
EOD

SIZE=$(du -sk "$ROOT" | cut -f1)
cat > "$ROOT/DEBIAN/control" <<EOD
Package: thinktune
Version: $VER
Section: utils
Priority: optional
Architecture: all
Installed-Size: $SIZE
Depends: python3 (>= 3.8), python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, pkexec | policykit-1
Recommends: tlp, xinput, gir1.2-xapp-1.0, fwupd, smartmontools
Suggests: thinkfan, timeshift, ufw, touchegg, xdotool
Maintainer: ThinkTune contributors <noreply@example.invalid>
Description: Settings tool for ThinkPads on Linux
 GTK 3 tool for battery charge limits, all TLP options, fan curves (thinkfan),
 TrackPoint, touchpad and gestures, live monitor, standby diagnostics,
 firmware updates (fwupd) and a security overview. English and German UI.
EOD
cat > "$ROOT/DEBIAN/postrm" <<'EOD'
#!/bin/sh
# Remove the optional standby logging hook on purge only.
if [ "$1" = purge ]; then rm -f /usr/lib/systemd/system-sleep/thinktune; fi
exit 0
EOD
chmod 755 "$ROOT/DEBIAN/postrm"

mkdir -p "$HERE/dist"
OUT="$HERE/dist/thinktune_${VER}_all.deb"
# einheitliche Rechte, unabhaengig von umask/Checkout: Verzeichnisse 755, Dateien 644, Ausfuehrbares 755
chmod -R u=rwX,go=rX "$ROOT"
dpkg-deb --root-owner-group --build "$ROOT" "$OUT" >/dev/null
echo "$OUT"
