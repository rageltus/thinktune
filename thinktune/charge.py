"""Reise-Modus: einmal auf 100 % laden und danach die Ladegrenze aus der TLP-Konfiguration wiederherstellen
(ohne GTK). Beides ueber TLP mit pkexec; nach einem Neustart setzt TLP die Grenze ohnehin wieder."""
from . import sysinfo as S


def end_now(bat):
    try:
        return int(S.bat(bat, "charge_control_end_threshold", "charge_stop_threshold") or 100)
    except ValueError:
        return 100


def configured_stop(bat):
    """In TLP eingestellte Ladegrenze (STOP_CHARGE_THRESH_<bat>) oder None."""
    try:
        from . import tlpconf
        v = tlpconf.load_all()[2].get("STOP_CHARGE_THRESH_%s" % bat, "")
        return int(v) if str(v).isdigit() else None
    except Exception:
        return None


def travel_active(bat, configured=None, end=None):
    """Reise-Modus = Akku darf gerade bis 100 % laden, obwohl in TLP eine Grenze < 100 gesetzt ist."""
    configured = configured_stop(bat) if configured is None else configured
    end = end_now(bat) if end is None else end
    return bool(configured) and configured < 100 and end >= 100


def full_argv(bat):
    return ["pkexec", "tlp", "fullcharge", bat]


def restore_argv(bat):
    return ["pkexec", "tlp", "setcharge", bat]
