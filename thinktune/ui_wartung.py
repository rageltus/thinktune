"""Wartung und BIOS-Tipps fuer das ThinkPad 13 (Gen 1, Typ 20GJ). Statische Hinweise (DE/EN)."""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from .common import page
from . import i18n

TEXT_DE = """<b>BIOS-Tipps</b>  (im BIOS prüfen: beim Start <b>F1</b>, Bootmenü <b>F12</b>, Auswahl <b>Enter</b>)
• UEFI Network Stack: <b>aus</b> – spart ein paar Sekunden beim Start (nur nötig für PXE-Netzwerkboot)
• Dual-Boot: Windows über F12 wählen, wenn GRUB versteckt ist
• BIOS-/Firmware-Updates nur am Netzteil und mit geladenem Akku

<b>Netzteil</b>
• Eckiger Lenovo-Slim-Tip-Stecker. USB-C-Laden geht nur, wenn der Akku nicht ganz leer ist –
  bei 0 % zuerst das mitgelieferte Netzteil nutzen.

<b>Akku</b>
• Erst tauschen bei Aufblähen, Abschaltungen oder unter ca. 50 % Gesundheit (Seite „Akku“).
• Ladegrenze 80 %: Der Controller ignoriert den Start-Wert, daher wird START=0 gesetzt.

<b>Scharniere</b>
• Rutscht das Display nach hinten, ist die Reibung der Scharniere verschlissen –
  Nachziehen hilft nicht (die sichtbaren Schrauben sind nur Befestigung).
• Ersatzteil laut Lenovo-Teileliste: <b>01AV621</b> (Kunststoff-Deckelbaugruppe)
• Schrauben laut Hardware Maintenance Manual (HMM): Displayeinheit 6× M2,5×4, Panel 4× M2×3,
  Scharniere im Deckel 6× M2,5×3. Bitte vor dem Zerlegen im HMM gegenprüfen.

<b>Wärmeleitpaste</b>
• Lenovo-Vorgabe laut HMM: etwa 0,2 g. Neue Paste (z. B. Arctic MX-6) nur auftragen,
  wenn das Gerät ohnehin offen ist. Vorher Akku trennen.

<b>Handbuch</b>
• Hardware Maintenance Manual des ThinkPad 13 bei Lenovo (PDF). Seitenzahl im PDF = gedruckte Seite + 6.

<i>Angaben ohne Gewähr; Teilenummern und Maße bitte im HMM bestätigen.</i>"""

TEXT_EN = """<b>BIOS tips</b>  (check in the BIOS: press <b>F1</b> at startup, boot menu <b>F12</b>, <b>Enter</b> interrupts)
• UEFI Network Stack: <b>off</b> – saves a few seconds at boot (only needed for PXE network boot)
• Dual boot: pick Windows with F12 when GRUB is hidden
• BIOS/firmware updates only on AC power with a charged battery

<b>Power adapter</b>
• Rectangular Lenovo Slim Tip connector. USB-C charging only works if the battery is not completely empty –
  at 0 % use the supplied adapter first.

<b>Battery</b>
• Replace only if it swells, shuts down unexpectedly or health drops below ~50 % (see “Battery” page).
• 80 % charge limit: the controller ignores the start value, so START=0 is set.

<b>Hinges</b>
• If the display slips backwards, the hinge friction is worn –
  tightening does not help (the visible screws only hold the mounts).
• Spare part according to the Lenovo parts list: <b>01AV621</b> (plastic lid assembly)
• Screws according to the Hardware Maintenance Manual (HMM): display unit 6× M2.5×4, panel 4× M2×3,
  lid hinges 6× M2.5×3. Please verify against the HMM before disassembly.

<b>Thermal paste</b>
• Lenovo specification per HMM: about 0.2 g. Only apply new paste (e.g. Arctic MX-6)
  if the device is open anyway. Disconnect the battery first.

<b>Manual</b>
• Hardware Maintenance Manual of the ThinkPad 13 from Lenovo (PDF). PDF page = printed page + 6.

<i>No warranty; please confirm part numbers and dimensions in the HMM.</i>"""


class WartungPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        sw = Gtk.ScrolledWindow()
        self.pack_start(sw, True, True, 0)
        box = page()
        sw.add(box)
        l = Gtk.Label(xalign=0, yalign=0, wrap=True, selectable=True)
        l.set_markup(TEXT_DE if i18n.LANG == "de" else TEXT_EN)
        box.pack_start(l, True, True, 0)
