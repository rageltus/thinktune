"""Sicherheit: Firewall (ufw/firewalld) und automatische Sicherheitsupdates (Debian-Familie)."""
import shutil, subprocess
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from .common import page, heading, dim, msg, run_async, family, os_release, install_cmd
from .i18n import _, T
from . import secstat

UFW_CONF = "/etc/ufw/ufw.conf"
AUTO = "/etc/apt/apt.conf.d/20auto-upgrades"


def read(p):
    try:
        with open(p) as f:
            return f.read()
    except OSError:
        return ""


def backend():
    if shutil.which("ufw"):
        return "ufw"
    if shutil.which("firewall-cmd"):
        return "firewalld"
    return None


def fw_on():
    b = backend()
    if b == "ufw":
        return "ENABLED=yes" in read(UFW_CONF).replace(" ", "")
    if b == "firewalld":
        return subprocess.run(["systemctl", "is-active", "--quiet", "firewalld"]).returncode == 0
    return False


def auto_on():
    return 'Unattended-Upgrade "1"' in read(AUTO)


def apt_origin():
    r = os_release()
    if r.get("UBUNTU_CODENAME"):
        return "Ubuntu:%s-security" % r["UBUNTU_CODENAME"]
    code = r.get("DEBIAN_CODENAME") or r.get("VERSION_CODENAME") or ""
    return "origin=Debian,codename=%s-security,label=Debian-Security" % code


def pkg_installed(name):
    return subprocess.run(["dpkg", "-s", name], capture_output=True).returncode == 0


class SecurityPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        box = page(12)
        self.pack_start(box, True, True, 0)
        self.busy = False
        box.pack_start(heading(T("Überblick", "Overview")), False, False, 0)
        self.overview = Gtk.Grid(column_spacing=12, row_spacing=3)
        box.pack_start(self.overview, False, False, 0)
        self.fill_overview()
        box.pack_start(Gtk.Separator(), False, False, 4)
        box.pack_start(heading("Firewall"), False, False, 0)
        b = backend()
        if b:
            box.pack_start(dim(_("Blockiert Verbindungen von aussen (%s). Ausgehend bleibt alles erlaubt.") % b),
                           False, False, 0)
            self.fw = Gtk.Switch(halign=Gtk.Align.START, active=fw_on())
            self.fw.connect("notify::active", self.on_fw)
            box.pack_start(self.fw, False, False, 0)
        else:
            box.pack_start(dim(_("Keine Firewall gefunden.")), False, False, 0)
            cmd = install_cmd(["ufw"])
            if cmd:
                bt = Gtk.Button(label=_("ufw installieren"), halign=Gtk.Align.START)
                bt.connect("clicked", lambda *_a: run_async(cmd, lambda rc, o, e: msg(
                    self.get_toplevel(), _("Installiert. ThinkTune neu starten.") if rc == 0 else e)))
                box.pack_start(bt, False, False, 0)
        box.pack_start(Gtk.Separator(), False, False, 4)
        box.pack_start(heading(_("Automatische Sicherheitsupdates")), False, False, 0)
        if family() == "debian":
            box.pack_start(dim(_("Nur Sicherheitsupdates, kein automatischer Neustart (unattended-upgrades).")),
                           False, False, 0)
            self.au = Gtk.Switch(halign=Gtk.Align.START, active=auto_on())
            self.au.connect("notify::active", self.on_auto)
            box.pack_start(self.au, False, False, 0)
        else:
            box.pack_start(dim(_("Fuer diese Distribution noch nicht eingebaut. Fedora: dnf-automatic, "
                               "Arch: regelmaessig pacman -Syu, openSUSE: zypper patch.")), False, False, 0)

    def done(self, sw, want, ok, err):
        self.busy = True
        sw.set_active(want if ok else not want)
        self.busy = False
        if not ok:
            msg(self.get_toplevel(), _("Nicht geaendert:\n") + (err or _("Abgebrochen.")), Gtk.MessageType.ERROR)
        self.fill_overview()

    def on_fw(self, sw, _p):
        if self.busy:
            return
        want = sw.get_active()
        if backend() == "ufw":
            cmd = ["pkexec", "ufw", "--force", "enable"] if want else ["pkexec", "ufw", "disable"]
        else:
            cmd = ["pkexec", "systemctl", "enable" if want else "disable", "--now", "firewalld"]
        run_async(cmd, lambda rc, o, e: self.done(sw, want, rc == 0, e), 60)

    def on_auto(self, sw, _p):
        if self.busy:
            return
        want = sw.get_active()
        if not pkg_installed("unattended-upgrades"):
            self.done(sw, want, False, _("Paket fehlt: unattended-upgrades installieren"))
            return
        v = "1" if want else "0"
        script = ('printf \'APT::Periodic::Update-Package-Lists "%s";\\nAPT::Periodic::Unattended-Upgrade "%s";\\n\' '
                  '> /etc/apt/apt.conf.d/20auto-upgrades; '
                  'printf \'Unattended-Upgrade::Allowed-Origins { "%s"; };\\n'
                  'Unattended-Upgrade::Automatic-Reboot "false";\\n\' > /etc/apt/apt.conf.d/52-thinktune'
                  % (v, v, apt_origin()))
        run_async(["pkexec", "sh", "-c", script], lambda rc, o, e: self.done(sw, want, rc == 0, e), 60)

    LABELS = {
        "uefi": ("Firmware-Modus", "Firmware mode"), "secure_boot": ("Secure Boot", "Secure Boot"),
        "disk": ("Festplattenverschlüsselung", "Disk encryption"), "tpm": ("TPM-Chip", "TPM chip"),
        "firewall": ("Firewall", "Firewall"), "updates": ("Automatische Updates", "Automatic updates"),
        "lock": ("Bildschirmsperre", "Screen lock"), "swap": ("Swap verschlüsselt", "Swap encrypted"),
    }

    def fill_overview(self):
        for c in self.overview.get_children():
            self.overview.remove(c)
        for i, (key, ok, detail) in enumerate(secstat.all_checks()):
            mark = {True: "✓", False: "✗", None: "?"}[ok]
            col = {True: "#3a9a3a", False: "#c0392b", None: "#999999"}[ok]
            m = Gtk.Label(xalign=0)
            m.set_markup('<span foreground="%s"><b>%s</b></span>' % (col, mark))
            self.overview.attach(m, 0, i, 1, 1)
            self.overview.attach(Gtk.Label(label=T(*self.LABELS[key]), xalign=0), 1, i, 1, 1)
            detail = {"no swap": T("kein Swap", "no swap"), "on": T("an", "on"), "off": T("aus", "off")}.get(
                detail, detail)
            self.overview.attach(Gtk.Label(label=detail, xalign=0), 2, i, 1, 1)
        self.overview.show_all()
