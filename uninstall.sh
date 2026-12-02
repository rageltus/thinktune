#!/usr/bin/env bash
case "${THINKTUNE_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in de*) L=de;; *) L=en;; esac
t() { if [ "$L" = de ]; then printf '%s' "$1"; else printf '%s' "$2"; fi; }
[ -z "${THINKTUNE_TEST:-}" ] && { pkill -f "thinktune --tray" 2>/dev/null || true; }
# nur das Programm – Messdaten (Akku-Verlauf, thermal/) in ~/.local/share/thinktune bleiben
rm -rf "$HOME/.local/share/thinktune/thinktune" "$HOME/.local/bin/thinktune" "$HOME/.local/bin/thinktune-thermal" \
       "$HOME/.local/share/applications/thinktune.desktop" "$HOME/.config/autostart/thinktune-apply.desktop" "$HOME/.config/autostart/thinktune-tray.desktop"
echo "$(t "ThinkTune entfernt. Einstellungen und Messdaten bleiben: ~/.config/thinktune, ~/.local/share/thinktune und /etc/tlp.d/99-thinktune.conf (bei Bedarf von Hand löschen). Standby-Protokoll: in ThinkTune → Standby ausschalten." "ThinkTune removed. Settings and measurements are kept: ~/.config/thinktune, ~/.local/share/thinktune and /etc/tlp.d/99-thinktune.conf (delete by hand if wanted). Standby logging: turn off in ThinkTune → Standby.")"
