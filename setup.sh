#!/usr/bin/env bash
# ThinkTune setup: sensible ThinkPad defaults, distribution-independent.
# Every section is asked separately. Usage: bash setup.sh   (no sudo; asks by itself)
#   --yes   no questions        --no-grub   never touch the bootloader
case "${THINKTUNE_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in de*) L=de;; *) L=en;; esac
t() { if [ "$L" = de ]; then printf '%s' "$1"; else printf '%s' "$2"; fi; }
[ "$EUID" -eq 0 ] && { echo "$(t "Bitte ohne sudo starten." "Please run without sudo.")"; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
YES=0; NOGRUB=0
for a in "$@"; do [ "$a" = "--yes" ] && YES=1; [ "$a" = "--no-grub" ] && NOGRUB=1; done
sudo -v || exit 1

ask() { [ "$YES" = 1 ] && return 0; read -r -p "$1 [$(t j y)/N] " a; [[ "$a" =~ ^[jJyY] ]]; }

# --- Paketmanager erkennen ---
if   command -v apt-get >/dev/null; then PM=apt;    INST="sudo apt-get install -y"; REMOVE="sudo apt-get purge -y"
elif command -v dnf     >/dev/null; then PM=dnf;    INST="sudo dnf install -y";     REMOVE="sudo dnf remove -y"
elif command -v pacman  >/dev/null; then PM=pacman; INST="sudo pacman -S --needed --noconfirm"; REMOVE="sudo pacman -Rns --noconfirm"
elif command -v zypper  >/dev/null; then PM=zypper; INST="sudo zypper -n install";  REMOVE="sudo zypper -n remove"
else echo "$(t "Paketmanager unbekannt." "Unknown package manager.")"; exit 1; fi
echo "$(t Paketmanager "Package manager"): $PM"

# --- 1. TLP ---
if ask "$(t "1. TLP installieren und ThinkPad-Grundprofil setzen (Netzteil = Leistung, Akku = Laufzeit, Ladegrenze 80 %)?" "1. Install TLP and set a ThinkPad base profile (AC = performance, battery = runtime, charge limit 80 %)?")"; then
  $INST tlp
  $REMOVE power-profiles-daemon 2>/dev/null   # kollidiert mit TLP
  sudo systemctl enable --now tlp
  BAT=$(basename "$(ls -d /sys/class/power_supply/BAT* 2>/dev/null | head -1)")
  F=/etc/tlp.d/99-thinktune.conf
  sudo mkdir -p /etc/tlp.d
  [ -f "$F" ] && sudo cp -n "$F" "$F.bak"
  {
    echo "# ThinkTune base profile"
    echo "CPU_ENERGY_PERF_POLICY_ON_AC=balance_performance"
    echo "CPU_ENERGY_PERF_POLICY_ON_BAT=balance_power"
    echo "CPU_BOOST_ON_AC=1"; echo "CPU_BOOST_ON_BAT=0"
    echo "PLATFORM_PROFILE_ON_AC=balanced"; echo "PLATFORM_PROFILE_ON_BAT=low-power"
    echo "WIFI_PWR_ON_AC=off"; echo "WIFI_PWR_ON_BAT=on"
    echo "PCIE_ASPM_ON_BAT=powersupersave"
    grep -q deep /sys/power/mem_sleep 2>/dev/null && { echo "MEM_SLEEP_ON_AC=deep"; echo "MEM_SLEEP_ON_BAT=deep"; }
    if [ -n "$BAT" ] && [ -e "/sys/class/power_supply/$BAT/charge_control_end_threshold" ]; then
      echo "START_CHARGE_THRESH_$BAT=0"; echo "STOP_CHARGE_THRESH_$BAT=80"
    fi
  } | sudo tee "$F" >/dev/null
  sudo tlp start >/dev/null && echo "$(t "TLP aktiv (Akku: ${BAT:-keiner}). Anpassen: ThinkTune -> Energie / Akku." "TLP active (battery: ${BAT:-none}). Adjust: ThinkTune -> Energy / Battery.")"
fi

# --- 2. Systemfeinheiten ---
if ask "$(t "2. SSD-TRIM wöchentlich und weniger Swap-Nutzung (swappiness 10)?" "2. Weekly SSD TRIM and less swap usage (swappiness 10)?")"; then
  sudo systemctl enable --now fstrim.timer 2>/dev/null
  printf 'vm.swappiness=10\nvm.dirty_writeback_centisecs=1500\n' | sudo tee /etc/sysctl.d/99-thinktune.conf >/dev/null
  sudo sysctl --system >/dev/null && echo "$(t gesetzt. done.)"
fi

# --- 3. Schneller Start ---
if [ "$NOGRUB" = 0 ] && [ -f /etc/default/grub ] && ask "$(t "3. Schneller Start: GRUB-Menü verstecken (Windows/andere über ESC bzw. F12 erreichbar)?" "3. Faster boot: hide the GRUB menu (Windows/others reachable via ESC or F12)?")"; then
  sudo cp -n /etc/default/grub /etc/default/grub.thinktune.bak
  if [ -d /etc/default/grub.d ]; then
    printf 'GRUB_TIMEOUT_STYLE=hidden\nGRUB_TIMEOUT=1\nGRUB_RECORDFAIL_TIMEOUT=1\nGRUB_DISABLE_OS_PROBER=false\n' \
      | sudo tee /etc/default/grub.d/99-thinktune.cfg >/dev/null
  else
    sudo sed -i -e 's/^GRUB_TIMEOUT_STYLE=.*/GRUB_TIMEOUT_STYLE=hidden/' -e 's/^GRUB_TIMEOUT=.*/GRUB_TIMEOUT=1/' /etc/default/grub
    grep -q '^GRUB_TIMEOUT_STYLE' /etc/default/grub || echo 'GRUB_TIMEOUT_STYLE=hidden' | sudo tee -a /etc/default/grub >/dev/null
  fi
  if   command -v update-grub >/dev/null; then sudo update-grub
  elif command -v grub2-mkconfig >/dev/null; then sudo grub2-mkconfig -o /boot/grub2/grub.cfg
  elif command -v grub-mkconfig >/dev/null; then sudo grub-mkconfig -o /boot/grub/grub.cfg
  else echo "$(t "Bitte GRUB-Konfiguration von Hand neu erzeugen." "Please regenerate the GRUB configuration by hand.")"; fi
  echo "$(t Sicherung Backup): /etc/default/grub.thinktune.bak"
fi
if ask "$(t "   Netzwerk-Wartezeit beim Start abschalten (wait-online)?" "   Disable network wait at boot (wait-online)?")"; then
  sudo systemctl disable NetworkManager-wait-online.service systemd-networkd-wait-online.service 2>/dev/null
fi

# --- 4. Sicherheit ---
if ask "$(t "4. Firewall aktivieren (ufw bzw. vorhandene firewalld) und automatische Sicherheitsupdates (Debian-Familie)?" "4. Enable firewall (ufw or existing firewalld) and automatic security updates (Debian family)?")"; then
  if command -v firewall-cmd >/dev/null; then
    sudo systemctl enable --now firewalld
  else
    command -v ufw >/dev/null || $INST ufw
    sudo ufw default deny incoming; sudo ufw default allow outgoing; sudo ufw --force enable
  fi
  if [ "$PM" = apt ]; then
    $INST unattended-upgrades
    . /etc/os-release
    if [ -n "$UBUNTU_CODENAME" ]; then ORIG="Ubuntu:${UBUNTU_CODENAME}-security"
    else ORIG="origin=Debian,codename=${DEBIAN_CODENAME:-$VERSION_CODENAME}-security,label=Debian-Security"; fi
    printf 'Unattended-Upgrade::Allowed-Origins { "%s"; };\nUnattended-Upgrade::Automatic-Reboot "false";\n' "$ORIG" \
      | sudo tee /etc/apt/apt.conf.d/52-thinktune >/dev/null
    printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' \
      | sudo tee /etc/apt/apt.conf.d/20auto-upgrades >/dev/null
  else
    echo "$(t "Automatische Updates: für $PM bitte den Paketmanager-Timer nutzen (z. B. dnf-automatic)." "Automatic updates: for $PM please use the package manager timer (e.g. dnf-automatic).")"
  fi
fi

# --- 5. ThinkTune ---
if ask "$(t "5. ThinkTune installieren (Startmenü-Eintrag)?" "5. Install ThinkTune (start menu entry)?")"; then
  bash "$HERE/install.sh"
fi
echo "$(t "Fertig. Ein Neustart ist sinnvoll." "Done. A reboot is recommended.")"
