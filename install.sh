#!/usr/bin/env bash
# Install ThinkTune (current user only). Distribution-independent:
# detects apt / dnf / pacman / zypper and installs missing dependencies.
set -e
case "${THINKTUNE_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in de*) L=de;; *) L=en;; esac
t() { if [ "$L" = de ]; then printf '%s' "$1"; else printf '%s' "$2"; fi; }
[ "$EUID" -eq 0 ] && { echo "$(t "Bitte ohne sudo starten." "Please run without sudo.")"; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/share/thinktune"

need_gtk() { python3 -c "import gi; gi.require_version('Gtk','3.0'); from gi.repository import Gtk" 2>/dev/null; }
need_cairo() { python3 -c "import gi._gi_cairo" 2>/dev/null; }
MISSING=0
need_gtk || MISSING=1
need_cairo || MISSING=1
command -v xinput  >/dev/null || MISSING=1
command -v pkexec  >/dev/null || MISSING=1
if [ "$MISSING" = 1 ]; then
  if   command -v apt-get >/dev/null; then PKG="python3-gi python3-gi-cairo gir1.2-gtk-3.0 xinput pkexec";           CMD="sudo apt-get install -y"
  elif command -v dnf     >/dev/null; then PKG="python3-gobject python3-cairo gtk3 xinput polkit";                CMD="sudo dnf install -y"
  elif command -v pacman  >/dev/null; then PKG="python-gobject python-cairo gtk3 xorg-xinput polkit";            CMD="sudo pacman -S --needed --noconfirm"
  elif command -v zypper  >/dev/null; then PKG="python3-gobject-Gdk python3-gobject-cairo typelib-1_0-Gtk-3_0 xinput polkit"; CMD="sudo zypper -n install"
  else echo "$(t "Paketmanager unbekannt. Benötigt: Python 3, PyGObject mit GTK 3, xinput, polkit (pkexec)." "Unknown package manager. Required: Python 3, PyGObject with GTK 3, xinput, polkit (pkexec).")"; exit 1
  fi
  echo "$(t "Installiere" "Installing"): $PKG"; $CMD $PKG || echo "$(t "Hinweis: Paketnamen können je nach Distribution abweichen." "Note: package names may differ per distribution.")"
fi
need_gtk || { echo "$(t "GTK 3 für Python fehlt weiterhin - bitte PyGObject/GTK3 manuell installieren." "GTK 3 for Python is still missing - please install PyGObject/GTK3 manually.")"; exit 1; }
command -v tlp >/dev/null || echo "$(t "Hinweis: TLP ist nicht installiert (Paket tlp) - die Seiten Akku/Energie brauchen es." "Note: TLP is not installed (package tlp) - the Battery/Energy pages need it.")"

# nur den Programmordner ersetzen – Nutzerdaten (Akku-Verlauf, thermal/) in $DEST bleiben erhalten
rm -rf "$DEST/thinktune"; mkdir -p "$DEST" "$HOME/.local/bin" "$HOME/.local/share/applications" "$HOME/.config/autostart"
cp -r "$HERE/thinktune" "$DEST/"
install -m 755 "$HERE/bin/thinktune" "$HOME/.local/bin/thinktune"
install -m 755 "$HERE/bin/thinktune-thermal" "$HOME/.local/bin/thinktune-thermal"
find "$DEST" -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

cat > "$HOME/.local/share/applications/thinktune.desktop" <<EOD
[Desktop Entry]
Type=Application
Name=ThinkTune
Comment=ThinkPad settings: battery, power, TrackPoint, touchpad
Comment[de]=ThinkPad-Einstellungen: Akku, Energie, TrackPoint, Touchpad
Exec=$HOME/.local/bin/thinktune
Icon=preferences-system
Categories=Settings;HardwareSettings;
Keywords=ThinkPad;TLP;Akku;TrackPoint;Touchpad;
EOD
cat > "$HOME/.config/autostart/thinktune-apply.desktop" <<EOD
[Desktop Entry]
Type=Application
Name=ThinkTune: apply settings
Name[de]=ThinkTune: Einstellungen anwenden
Exec=$HOME/.local/bin/thinktune --apply
NoDisplay=true
X-GNOME-Autostart-enabled=true
EOD
# Panel-Symbol beim Anmelden starten – nur anlegen, wenn der Nutzer es nicht schon ein- oder ausgeschaltet hat
TRAY="$HOME/.config/autostart/thinktune-tray.desktop"
if [ ! -e "$TRAY" ]; then
cat > "$TRAY" <<EOD
[Desktop Entry]
Type=Application
Name=ThinkTune Tray
Name[de]=ThinkTune Panel-Symbol
Exec=$HOME/.local/bin/thinktune --tray
Icon=preferences-system
NoDisplay=true
X-GNOME-Autostart-enabled=true
Hidden=false
EOD
fi
rm -f "$HOME/.local/bin/tlp-gui" "$HOME/.local/share/applications/tlp-gui.desktop" \
      "$HOME/.local/bin/trackpoint-gui" "$HOME/.local/share/applications/trackpoint-gui.desktop" \
      "$HOME/.config/autostart/trackpoint-gui-apply.desktop"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "$(t "Hinweis: ~/.local/bin ist nicht im PATH - Start über das Menü oder" "Note: ~/.local/bin is not in PATH - start from the menu or") $HOME/.local/bin/thinktune";; esac
# laufendes Symbol neu starten (neue Version), falls eingeschaltet
[ -z "${THINKTUNE_TEST:-}" ] && { pkill -f "thinktune --tray" 2>/dev/null || true; }
if [ -z "${THINKTUNE_TEST:-}" ] && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && ! grep -q "Hidden=true" "$TRAY"; then
  sleep 1; setsid "$HOME/.local/bin/thinktune" --tray >/dev/null 2>&1 < /dev/null &
fi
echo "$(t "ThinkTune installiert. Startmenü -> ThinkTune   (oder: thinktune)" "ThinkTune installed. Start menu -> ThinkTune   (or: thinktune)")"
