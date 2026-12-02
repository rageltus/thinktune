import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk

CSS = b""".mod { color: #e5a50a; font-weight: bold; }
.dim { opacity: 0.65; font-size: 90%; }
.big { font-size: 140%; font-weight: bold; }"""


def load_css():
    p = Gtk.CssProvider()
    p.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), p, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def msg(parent, text, kind=Gtk.MessageType.INFO):
    d = Gtk.MessageDialog(transient_for=parent, message_type=kind,
                          buttons=Gtk.ButtonsType.OK, text=text)
    d.run()
    d.destroy()


def page(spacing=10):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing, margin=14)


def heading(text):
    l = Gtk.Label(xalign=0)
    l.set_markup("<b>%s</b>" % text)
    return l


def dim(text):
    l = Gtk.Label(label=text, xalign=0)
    l.set_line_wrap(True)
    l.get_style_context().add_class("dim")
    return l


def run_async(cmd, cb, timeout=900):
    """Befehl im Hintergrund ausfuehren; cb(returncode, stdout, stderr) im GTK-Thread."""
    import subprocess, threading
    from gi.repository import GLib

    def work():
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            res = (r.returncode, r.stdout, r.stderr)
        except Exception as e:
            res = (1, "", str(e))
        GLib.idle_add(lambda: cb(*res) and False)

    threading.Thread(target=work, daemon=True).start()


def textview():
    tv = Gtk.TextView(editable=False, monospace=True)
    sw = Gtk.ScrolledWindow()
    sw.set_min_content_height(220)
    sw.add(tv)
    return tv, sw


# ---------- Distributions-Helfer ----------
def os_release():
    d = {}
    try:
        with open("/etc/os-release") as f:
            for line in f:
                k, _, v = line.strip().partition("=")
                d[k] = v.strip('"')
    except OSError:
        pass
    return d


def family():
    """'debian' (Debian/Ubuntu/Mint), 'fedora', 'arch', 'suse' oder ''"""
    r = os_release()
    ids = (r.get("ID", "") + " " + r.get("ID_LIKE", "")).lower()
    for fam, keys in (("debian", ("debian", "ubuntu")), ("fedora", ("fedora", "rhel", "centos")),
                      ("arch", ("arch",)), ("suse", ("suse",))):
        if any(k in ids.split() for k in keys):
            return fam
    return ""


def install_cmd(pkgs):
    """Befehl zum Installieren (mit pkexec) fuer den vorhandenen Paketmanager oder None."""
    import shutil
    for exe, args in (("apt-get", ["apt-get", "install", "-y"]), ("dnf", ["dnf", "install", "-y"]),
                      ("pacman", ["pacman", "-S", "--noconfirm", "--needed"]),
                      ("zypper", ["zypper", "-n", "install"])):
        if shutil.which(exe):
            return ["pkexec"] + args + list(pkgs)
    return None
