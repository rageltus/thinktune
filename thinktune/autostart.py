"""Panel-Symbol: Autostart-Eintrag und Einzelinstanz (ohne GTK, testbar).
Ausschalten schreibt Hidden=true statt zu loeschen – so ueberschreibt der Nutzer auch einen
systemweiten Eintrag (/etc/xdg/autostart) und install.sh legt ihn nicht wieder an."""
import fcntl, os, subprocess, sys

TRAY_DESKTOP = os.path.expanduser("~/.config/autostart/thinktune-tray.desktop")
LOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or os.path.expanduser("~/.cache"), "thinktune-tray.lock")
SYSTEM_DESKTOP = "/etc/xdg/autostart/thinktune-tray.desktop"
_held = None        # offener Lock der laufenden Tray-Instanz


def launcher():
    p = os.path.expanduser("~/.local/bin/thinktune")
    return p if os.path.exists(p) else "thinktune"


def desktop_text(exe, enabled=True):
    return ("[Desktop Entry]\nType=Application\nName=ThinkTune Tray\nName[de]=ThinkTune Panel-Symbol\n"
            "Exec=%s --tray\nIcon=preferences-system\nNoDisplay=true\n"
            "X-GNOME-Autostart-enabled=%s\nHidden=%s\n"
            % (exe, "true" if enabled else "false", "false" if enabled else "true"))


def _enabled_in(path):
    try:
        with open(path) as f:
            txt = f.read()
    except OSError:
        return None
    return "Hidden=true" not in txt and "X-GNOME-Autostart-enabled=false" not in txt


def tray_enabled():
    """Startet das Symbol beim Anmelden? Nutzer-Eintrag hat Vorrang vor dem systemweiten."""
    own = _enabled_in(TRAY_DESKTOP)
    if own is not None:
        return own
    return bool(_enabled_in(SYSTEM_DESKTOP))


def set_tray_autostart(on, exe=None):
    os.makedirs(os.path.dirname(TRAY_DESKTOP), exist_ok=True)
    with open(TRAY_DESKTOP, "w") as f:
        f.write(desktop_text(exe or launcher(), on))


_others = {}        # weitere Locks (z. B. "thermal-record") dieses Prozesses


def _lock_path(name):
    return LOCK if name == "tray" else os.path.join(os.path.dirname(LOCK), "thinktune-%s.lock" % name)


def acquire(name="tray"):
    """Einzelinstanz: True, wenn noch kein anderer Prozess diesen Lock haelt (bleibt bis Prozessende)."""
    global _held
    if (name == "tray" and _held is not None) or name in _others:
        return True
    p = _lock_path(name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    fd = open(p, "w")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fd.close()
        return False
    if name == "tray":
        _held = fd
    else:
        _others[name] = fd
    return True


def release(name):
    fd = _others.pop(name, None)
    if fd:
        fd.close()


def running(name="tray"):
    if (name == "tray" and _held is not None) or name in _others:
        return True
    try:
        fd = open(_lock_path(name), "a")
    except OSError:             # kein Lock-Verzeichnis/-Datei -> keine Instanz
        return False
    with fd:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:         # von anderer Instanz gehalten
            return True
        fcntl.flock(fd, fcntl.LOCK_UN)
    return False


def tray_running():
    return running("tray")


def start_tray(argv0=None):
    """Symbol starten, falls es noch nicht laeuft. argv0: Startskript der laufenden App."""
    if tray_running():
        return False
    if argv0 and os.path.basename(argv0) == "thinktune" and os.path.exists(argv0):
        cmd = [sys.executable, argv0, "--tray"]
    else:
        cmd = [launcher(), "--tray"]
    try:
        subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    return True
