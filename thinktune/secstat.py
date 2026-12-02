"""Sicherheitsstatus auf einen Blick (nur lesend, ohne GTK).
Jede Pruefung liefert (zustand, detail) mit zustand True (gut), False (schlecht) oder None (unbekannt)."""
import glob, os, shutil, subprocess
from .sysinfo import read

EFI = "/sys/firmware/efi"
SB_VAR = "/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c"


def _run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return ""


def uefi():
    return (os.path.isdir(EFI), "UEFI" if os.path.isdir(EFI) else "Legacy BIOS")


def secure_boot():
    if not os.path.isdir(EFI):
        return None, "-"
    try:
        with open(SB_VAR, "rb") as f:
            on = f.read()[-1:] == b"\x01"
        return on, "on" if on else "off"
    except OSError:
        out = _run(["mokutil", "--sb-state"]) if shutil.which("mokutil") else ""
        if "enabled" in out:
            return True, "on"
        if "disabled" in out:
            return False, "off"
        return None, "?"


def disk_encryption():
    out = _run(["lsblk", "-rno", "TYPE,MOUNTPOINT"])
    crypt = any(l.split()[0] == "crypt" for l in out.splitlines() if l.split())
    return crypt, "LUKS" if crypt else "-"


def tpm():
    for d in sorted(glob.glob("/sys/class/tpm/tpm*")):
        v = read(os.path.join(d, "tpm_version_major"))
        return True, "TPM %s" % (v or "?")
    return False, "-"


def firewall():
    if shutil.which("ufw"):
        txt = read("/etc/ufw/ufw.conf").replace(" ", "")
        return "ENABLED=yes" in txt, "ufw"
    if shutil.which("firewall-cmd"):
        on = subprocess.run(["systemctl", "is-active", "--quiet", "firewalld"]).returncode == 0
        return on, "firewalld"
    return False, "-"


def auto_updates():
    p = "/etc/apt/apt.conf.d/20auto-upgrades"
    if os.path.exists("/etc/apt"):
        return 'Unattended-Upgrade "1"' in read(p), "unattended-upgrades"
    for t in ("dnf-automatic.timer", "dnf-automatic-install.timer"):
        if subprocess.run(["systemctl", "is-enabled", "--quiet", t]).returncode == 0:
            return True, t
    return None, "?"


def screen_lock():
    if not shutil.which("gsettings"):
        return None, "?"
    for schema in ("org.cinnamon.desktop.screensaver", "org.gnome.desktop.screensaver"):
        out = _run(["gsettings", "get", schema, "lock-enabled"]).strip()
        if out in ("true", "false"):
            return out == "true", schema.split(".")[1]
    return None, "?"


def swap_encrypted():
    lines = read("/proc/swaps").splitlines()[1:]
    if not lines:
        return True, "no swap"
    names = [l.split()[0] for l in lines]
    enc = all("/dev/mapper/" in n or "/dev/dm-" in n or n.startswith("/dev/zram") for n in names)
    return (enc or None), ", ".join(os.path.basename(n) for n in names)


CHECKS = [("uefi", uefi), ("secure_boot", secure_boot), ("disk", disk_encryption), ("tpm", tpm),
          ("firewall", firewall), ("updates", auto_updates), ("lock", screen_lock), ("swap", swap_encrypted)]


def all_checks():
    out = []
    for key, fn in CHECKS:
        try:
            out.append((key,) + tuple(fn()))
        except Exception as e:
            out.append((key, None, str(e)))
    return out
