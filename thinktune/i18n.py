"""Minimale Uebersetzung: Quelltexte sind Schluessel, Tabelle liefert (Deutsch, Englisch).
Sprache: THINKTUNE_LANG=de|en, sonst aus LC_ALL / LC_MESSAGES / LANGUAGE / LANG (Standard: Englisch)."""
import os


def _detect():
    for v in ("THINKTUNE_LANG", "LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        x = os.environ.get(v, "")
        if x and x not in ("C", "POSIX"):
            return "de" if x.lower().startswith("de") else "en"
    return "en"


LANG = _detect()

from .strings import TABLE  # noqa: E402


def _(s):
    e = TABLE.get(s)
    if not e:
        return s
    return e[0] if LANG == "de" else e[1]


def T(de, en):
    """Fuer neue Texte: beide Sprachen direkt angeben."""
    return de if LANG == "de" else en
