#!/usr/bin/env bash
case "${THINKTUNE_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in de*) L=de;; *) L=en;; esac
t() { if [ "$L" = de ]; then printf '%s' "$1"; else printf '%s' "$2"; fi; }
pkill -f "thinktune --tray" 2>/dev/null || true
rm -rf "$HOME/.local/share/thinktune" "$HOME/.local/bin/thinktune" \
       "$HOME/.local/share/applications/thinktune.desktop" "$HOME/.config/autostart/thinktune-apply.desktop" "$HOME/.config/autostart/thinktune-tray.desktop"
echo "$(t "ThinkTune entfernt. Einstellungen bleiben: ~/.config/thinktune und /etc/tlp.d/99-thinktune.conf (bei Bedarf von Hand löschen). Standby-Protokoll: in ThinkTune → Standby ausschalten." "ThinkTune removed. Settings are kept: ~/.config/thinktune and /etc/tlp.d/99-thinktune.conf (delete by hand if wanted). Standby logging: turn off in ThinkTune → Standby.")"
