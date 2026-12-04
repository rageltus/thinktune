"""Kamera/Mikrofon-Waechter (ohne GTK, ohne root): welche Programme nutzen gerade Kamera oder Mikrofon.
Kamera: offene Dateien /dev/video* in /proc/<pid>/fd (nur eigene Prozesse lesbar – reicht fuer Desktop-Programme).
Mikrofon: Aufnahme-Streams aus `pactl list source-outputs` (PulseAudio/PipeWire), sonst ALSA-Status
/proc/asound/card*/pcm*c/sub*/status (state: RUNNING, owner_pid). Pegelanzeigen auf "Monitor"-Quellen zaehlen nicht."""
import glob, os, re, shutil, subprocess

PROC = "/proc"
ASOUND = "/proc/asound"


def comm(pid):
    try:
        with open(os.path.join(PROC, str(pid), "comm")) as f:
            return f.read().strip()
    except OSError:
        return "?"


def camera_users():
    """-> sortierte Liste (pid, Programmname) aller Prozesse mit offener /dev/video*-Datei."""
    out = set()
    for fd_dir in glob.glob(os.path.join(PROC, "[0-9]*", "fd")):
        try:
            fds = os.listdir(fd_dir)
        except OSError:
            continue
        for fd in fds:
            try:
                target = os.readlink(os.path.join(fd_dir, fd))
            except OSError:
                continue
            if target.startswith("/dev/video"):
                pid = int(fd_dir.split(os.sep)[-2])
                out.add((pid, comm(pid)))
                break
    return sorted(out)


def parse_pactl(text):
    """`pactl list source-outputs` -> [(pid oder None, Name)] ohne Aufnahmen von Monitor-Quellen."""
    out = []
    for block in re.split(r"\n(?=\S)", text.strip()):
        if not block.strip():
            continue
        props = dict(re.findall(r'^\s*([\w.]+) = "(.*)"\s*$', block, re.M))
        src = re.search(r"^\s*Source: (.+)$", block, re.M)
        if "media.class" in props and not props["media.class"].startswith("Stream/Input"):
            continue
        if ((src and src.group(1).strip().endswith(".monitor")) or props.get("stream.monitor") == "true"
                or props.get("stream.capture.sink") == "true"):
            continue
        name = props.get("application.name") or props.get("application.process.binary") or props.get(
            "media.name") or "?"
        pid = props.get("application.process.id")
        out.append((int(pid) if pid and pid.isdigit() else None, name))
    return out


def parse_alsa_status(text):
    """ALSA-Status einer Aufnahme-Unterstation -> owner_pid oder None (nur wenn RUNNING)."""
    if not re.search(r"^state:\s*RUNNING", text, re.M):
        return None
    m = re.search(r"^owner_pid\s*:\s*(\d+)", text, re.M)
    return int(m.group(1)) if m else 0


def mic_users():
    """-> sortierte Liste (pid oder None, Name) laufender Mikrofon-Aufnahmen."""
    exe = shutil.which("pactl")
    if exe:
        try:
            r = subprocess.run([exe, "list", "source-outputs"], capture_output=True, text=True, timeout=3,
                               env=dict(os.environ, LC_ALL="C"))
            if r.returncode == 0:
                return sorted(set(parse_pactl(r.stdout)), key=lambda x: (x[1], x[0] or 0))
        except (OSError, subprocess.SubprocessError):
            pass
    out = set()
    for st in glob.glob(os.path.join(ASOUND, "card*", "pcm*c", "sub*", "status")):
        try:
            with open(st) as f:
                pid = parse_alsa_status(f.read())
        except OSError:
            continue
        if pid is not None:
            out.add((pid or None, comm(pid) if pid else "?"))
    return sorted(out, key=lambda x: (x[1], x[0] or 0))


def names(users):
    """Programmnamen ohne Doppelte, in Reihenfolge."""
    seen = []
    for _pid, n in users:
        if n not in seen:
            seen.append(n)
    return seen


def changes(old, new):
    """-> neu hinzugekommene Programmnamen (fuer Benachrichtigung beim Start einer Nutzung)."""
    o = set(names(old))
    return [n for n in names(new) if n not in o]
