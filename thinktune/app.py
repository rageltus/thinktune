import sys, time
from . import APP_NAME, VERSION
from .i18n import _


def apply_saved():
    from . import trackpoint
    time.sleep(6)          # warten, bis Cinnamon seine Maus-Werte gesetzt hat
    trackpoint.apply(trackpoint.load())
    try:
        from . import history
        history.record()
    except Exception:
        pass


def main(argv):
    if "--apply" in argv:
        apply_saved()
        return 0
    if "--tray" in argv:
        from . import tray
        return tray.main()
    if "--version" in argv:
        print(APP_NAME, VERSION)
        return 0
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    from .common import load_css
    from .ui_energy import EnergyPage
    from .ui_battery import BatteryPage
    from .ui_trackpoint import TrackpointPage
    from .ui_touchpad import TouchpadPage
    from .ui_gestures import GesturesPage
    from .ui_system import SystemPage
    from .ui_security import SecurityPage
    from .ui_backup import BackupPage
    from .ui_dualboot import DualBootPage
    from .ui_disk import DiskPage
    from .ui_thinkpad import ThinkpadPage
    from .ui_wartung import WartungPage
    from .ui_fan import FanPage
    from .ui_monitor import MonitorPage
    from .ui_profiles import ProfilesPage
    from .ui_sleep import SleepPage
    from .ui_firmware import FirmwarePage
    from .i18n import T

    load_css()
    win = Gtk.Window(title=APP_NAME)
    win.set_default_size(1000, 680)
    hb = Gtk.HeaderBar(show_close_button=True, title=APP_NAME, subtitle="v" + VERSION)
    win.set_titlebar(hb)
    root = Gtk.Box()
    win.add(root)
    stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
    side = Gtk.StackSidebar(stack=stack)
    side.set_size_request(170, -1)
    root.pack_start(side, False, False, 0)
    root.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
    root.pack_start(stack, True, True, 0)
    pages = [("system", "System", SystemPage), ("monitor", "Monitor", MonitorPage),
             ("profiles", T("Profile", "Profiles"), ProfilesPage), ("thinkpad", "ThinkPad", ThinkpadPage),
             ("fan", _("Luefter"), FanPage), ("battery", _("Akku"), BatteryPage),
             ("energy", _("Energie (TLP)"), EnergyPage), ("trackpoint", "TrackPoint", TrackpointPage),
             ("touchpad", "Touchpad", TouchpadPage), ("gestures", _("Gesten"), GesturesPage),
             ("sleep", "Standby", SleepPage), ("disk", _("Festplatte"), DiskPage),
             ("backup", _("Sicherung"), BackupPage), ("security", _("Sicherheit"), SecurityPage),
             ("firmware", "Firmware", FirmwarePage), ("dualboot", "Dual-Boot", DualBootPage),
             ("wartung", _("Wartung & BIOS"), WartungPage)]
    for name, title, cls in pages:
        try:
            page = cls()
        except Exception as e:      # eine kaputte Seite darf die App nicht beenden
            page = Gtk.Label(label=_("Fehler: %s") % e, margin=30)
        if name in ("battery", "security", "profiles", "fan", "system"):
            sc = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
            sc.add(page)
            page = sc
        stack.add_titled(page, name, title)
    for i, a in enumerate(argv):
        if a == "--page" and i + 1 < len(argv):
            stack.set_visible_child_name(argv[i + 1])
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()
    return 0
