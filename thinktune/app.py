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


def build_window(argv=()):
    """Hauptfenster mit gruppierter Seitenleiste; liefert das (noch nicht gezeigte) Fenster."""
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib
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
    from .ui_thermal import ThermalPage
    from .ui_alerts import AlertsPage
    from .ui_privacy import PrivacyPage
    from .i18n import T

    # (Gruppe, [(interner Name fuer --page, Menuetext, Klasse)]) – Namen nicht aendern, --page nutzt sie
    groups = [
        (T("Übersicht", "Overview"), [
            ("system", T("Systeminfo", "System info"), SystemPage),
            ("monitor", T("Live-Monitor", "Live monitor"), MonitorPage),
            ("profiles", T("Profile", "Profiles"), ProfilesPage),
            ("alerts", T("Warnungen", "Warnings"), AlertsPage)]),
        (T("Energie", "Power"), [
            ("battery", _("Akku"), BatteryPage),
            ("energy", T("Energiesparen (TLP)", "Power saving (TLP)"), EnergyPage),
            ("fan", _("Luefter"), FanPage),
            ("sleep", T("Standby", "Sleep"), SleepPage)]),
        (T("Eingabe", "Input"), [
            ("thinkpad", T("Tastatur & Deckel", "Keyboard & lid"), ThinkpadPage),
            ("trackpoint", "TrackPoint", TrackpointPage),
            ("touchpad", "Touchpad", TouchpadPage),
            ("gestures", _("Gesten"), GesturesPage)]),
        (T("System", "System"), [
            ("disk", T("Datenträger", "Storage"), DiskPage),
            ("thermal", T("Temperaturvergleich", "Thermal comparison"), ThermalPage),
            ("security", _("Sicherheit"), SecurityPage),
            ("privacy", T("Kamera & Mikrofon", "Camera & microphone"), PrivacyPage),
            ("backup", T("Snapshots", "Snapshots"), BackupPage),
            ("firmware", T("Firmware-Updates", "Firmware updates"), FirmwarePage),
            ("dualboot", "Dual-Boot", DualBootPage)]),
        (T("Hilfe", "Help"), [
            ("wartung", T("Wartung & BIOS", "Maintenance & BIOS"), WartungPage)]),
    ]
    scrolled = ("battery", "security", "profiles", "fan", "system", "thermal", "alerts", "privacy")   # Seiten ohne eigenen ScrolledWindow

    load_css()
    win = Gtk.Window(title=APP_NAME)
    win.set_default_size(1000, 680)
    hb = Gtk.HeaderBar(show_close_button=True, title=APP_NAME, subtitle="v" + VERSION)
    win.set_titlebar(hb)
    root = Gtk.Box()
    win.add(root)
    stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
    side = Gtk.ListBox(selection_mode=Gtk.SelectionMode.BROWSE)
    side.get_style_context().add_class("sidebar")
    side_sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
    side_sw.set_size_request(190, -1)
    side_sw.add(side)
    root.pack_start(side_sw, False, False, 0)
    root.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
    root.pack_start(stack, True, True, 0)

    rows = {}
    for gi_, (gtitle, items) in enumerate(groups):
        hdr = Gtk.Label(xalign=0, margin_start=12, margin_top=4 if gi_ == 0 else 14, margin_bottom=2)
        hdr.set_markup("<small><b>%s</b></small>" % GLib.markup_escape_text(gtitle.upper()))
        hdr.get_style_context().add_class("dim")
        hrow = Gtk.ListBoxRow(selectable=False, activatable=False, can_focus=False)
        hrow.add(hdr)
        side.add(hrow)
        for name, title, cls in items:
            try:
                page = cls()
            except Exception as e:      # eine kaputte Seite darf die App nicht beenden
                page = Gtk.Label(label=_("Fehler: %s") % e, margin=30)
            if name in scrolled:
                sc = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
                sc.add(page)
                page = sc
            stack.add_titled(page, name, title)
            row = Gtk.ListBoxRow()
            row.add(Gtk.Label(label=title, xalign=0, margin_start=20, margin_end=12, margin_top=5, margin_bottom=5))
            row.page_name = name
            side.add(row)
            rows[name] = row

    side.connect("row-selected", lambda _lb, row: row and stack.set_visible_child_name(row.page_name))
    start = "system"
    for i, a in enumerate(argv):
        if a == "--page" and i + 1 < len(argv) and argv[i + 1] in rows:
            start = argv[i + 1]
    side.select_row(rows[start])
    win.stack = stack
    win.sidebar = side
    win.sidebar_rows = rows
    return win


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
    win = build_window(argv)
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    from . import autostart, trackpoint
    trackpoint.watch()              # falls das Panel-Symbol nicht laeuft
    if autostart.tray_enabled():    # Symbol nachstarten, falls es beendet wurde
        autostart.start_tray(sys.argv[0])
    Gtk.main()
    return 0
