"""Energie: alle TLP-Parameter (wie TLPUI)."""
import subprocess
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango
from . import tlpconf as T
from .common import msg
from .i18n import _

STATS = [(_("Komplett"), None), (_("System (-s)"), "-s"), (_("Konfiguration (-c)"), "-c"),
         (_("Akku (-b)"), "-b"), (_("Prozessor (-p)"), "-p"), (_("Festplatten (-d)"), "-d"),
         ("PCIe (-e)", "-e"), (_("Grafik (-g)"), "-g"), (_("Funk (-r)"), "-r"),
         (_("Temperaturen (-t)"), "-t"), ("USB (-u)", "-u")]


class Row(Gtk.ListBoxRow):
    def __init__(self, page, name, base, cur, comment):
        super().__init__()
        self.page, self.name, self.base, self.comment = page, name, base, comment
        hb = Gtk.Box(spacing=10, margin=6)
        self.add(hb)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        hb.pack_start(left, True, True, 0)
        t = Gtk.Label(xalign=0)
        t.set_markup("<b>%s</b>" % name)
        left.pack_start(t, False, False, 0)
        first = " ".join(l for l in comment.splitlines() if l and not l.startswith("Default"))[:140]
        if first:
            d = Gtk.Label(label=first, xalign=0)
            d.get_style_context().add_class("dim")
            d.set_ellipsize(Pango.EllipsizeMode.END)
            left.pack_start(d, False, False, 0)
        self.set_tooltip_text((comment + _("\n\nStandard: %s") % (base if base != "" else _("(leer)"))).strip())
        if T.is_bool(name, base, cur):
            self.kind = "bool"
            self.w = Gtk.Switch(active=(cur == "1"), valign=Gtk.Align.CENTER)
            self.w.connect("notify::active", self.changed)
        elif T.choices_of(name):
            self.kind = "choice"
            self.w = Gtk.ComboBoxText.new_with_entry()
            for o in T.choices_of(name):
                self.w.append_text(o)
            self.w.get_child().set_text(cur)
            self.w.get_child().set_width_chars(22)
            self.w.connect("changed", self.changed)
        else:
            self.kind = "text"
            self.w = Gtk.Entry(text=cur, width_chars=28)
            self.w.connect("changed", self.changed)
        hb.pack_start(self.w, False, False, 0)
        self.mark = Gtk.Label(label=" ")
        self.mark.set_width_chars(2)
        hb.pack_start(self.mark, False, False, 0)
        self.reset = Gtk.Button.new_from_icon_name("edit-undo-symbolic", Gtk.IconSize.BUTTON)
        self.reset.set_tooltip_text(_("Auf Standard zuruecksetzen"))
        self.reset.connect("clicked", lambda *_a: self.set_value(self.base))
        hb.pack_start(self.reset, False, False, 0)
        self.refresh()

    def get_value(self):
        if self.kind == "bool":
            return "1" if self.w.get_active() else "0"
        if self.kind == "choice":
            return self.w.get_child().get_text()
        return self.w.get_text()

    def set_value(self, v):
        if self.kind == "bool":
            self.w.set_active(v == "1")
        elif self.kind == "choice":
            self.w.get_child().set_text(v)
        else:
            self.w.set_text(v)

    def modified(self):
        return self.get_value() != self.base

    def refresh(self):
        ctx = self.mark.get_style_context()
        if self.modified():
            self.mark.set_text("●")
            ctx.add_class("mod")
        else:
            self.mark.set_text(" ")
            ctx.remove_class("mod")
        self.reset.set_sensitive(self.modified())

    def changed(self, *_a):
        self.refresh()
        self.page.update_count()


class EnergyPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.rows, self.lists = [], []
        if not T.read_active(T.DEFAULTS) and not T.read_active(T.MAINCONF):
            l = Gtk.Label(label=_("TLP ist nicht installiert.\n\nBitte das Paket 'tlp' mit dem Paketmanager der Distribution installieren."), margin=30)
            self.pack_start(l, True, True, 0)
            return
        bar = Gtk.Box(spacing=8, margin=8)
        self.search = Gtk.SearchEntry(placeholder_text=_("Suchen …"))
        self.search.connect("search-changed", lambda *_a: [l.invalidate_filter() for l in self.lists])
        bar.pack_start(self.search, True, True, 0)
        self.count = Gtk.Label()
        bar.pack_start(self.count, False, False, 0)
        discard = Gtk.Button(label=_("Verwerfen"))
        discard.connect("clicked", self.on_discard)
        bar.pack_start(discard, False, False, 0)
        save = Gtk.Button(label=_("Speichern & anwenden"))
        save.get_style_context().add_class("suggested-action")
        save.connect("clicked", self.on_save)
        bar.pack_start(save, False, False, 0)
        self.pack_start(bar, False, False, 0)
        nb = Gtk.Notebook(tab_pos=Gtk.PositionType.TOP, scrollable=True)
        self.pack_start(nb, True, True, 0)
        names, base, cur, comments = T.load_all()
        grouped = {}
        for n in names:
            grouped.setdefault(T.group_of(n), []).append(n)
        for g in [x[0] for x in T.GROUPS] + [_("Sonstiges")]:
            if g not in grouped:
                continue
            lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
            lb.set_filter_func(self.match)
            for n in grouped[g]:
                r = Row(self, n, base.get(n, ""), cur.get(n, ""), comments.get(n, ""))
                self.rows.append(r)
                lb.add(r)
            self.lists.append(lb)
            sw = Gtk.ScrolledWindow()
            sw.add(lb)
            nb.append_page(sw, Gtk.Label(label=_(g)))
        nb.append_page(self.stat_page(), Gtk.Label(label=_("Status")))
        self.update_count()

    def match(self, row):
        q = self.search.get_text().strip().lower()
        return not q or q in row.name.lower() or q in row.comment.lower()

    def update_count(self):
        n = sum(1 for r in self.rows if r.modified())
        self.count.set_text(_("%d Abweichung(en)") % n)

    def stat_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=8)
        bar = Gtk.Box(spacing=8)
        self.stat_combo = Gtk.ComboBoxText()
        for t, _unused in STATS:
            self.stat_combo.append_text(t)
        self.stat_combo.set_active(0)
        bar.pack_start(self.stat_combo, False, False, 0)
        self.stat_root = Gtk.CheckButton(label=_("als Administrator (mehr Details)"))
        bar.pack_start(self.stat_root, False, False, 0)
        b = Gtk.Button(label=_("Aktualisieren"))
        b.connect("clicked", self.run_stat)
        bar.pack_start(b, False, False, 0)
        box.pack_start(bar, False, False, 0)
        self.stat_view = Gtk.TextView(editable=False, monospace=True)
        sw = Gtk.ScrolledWindow()
        sw.add(self.stat_view)
        box.pack_start(sw, True, True, 0)
        return box

    def run_stat(self, *_a):
        opt = STATS[self.stat_combo.get_active()][1]
        cmd = ["tlp-stat"] + ([opt] if opt else [])
        if self.stat_root.get_active():
            cmd = ["pkexec"] + cmd
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            txt = r.stdout + (("\n" + r.stderr) if r.stderr.strip() else "")
        except Exception as e:
            txt = _("Fehler: %s") % e
        self.stat_view.get_buffer().set_text(txt)

    def on_discard(self, *_a):
        names, base, cur, _c = T.load_all()
        for r in self.rows:
            r.set_value(cur.get(r.name, r.base))

    def on_save(self, *_a):
        over = {}
        for r in self.rows:
            v = r.get_value()
            if v != r.base:
                if '"' in v or "\n" in v:
                    msg(self.get_toplevel(), _("%s: Anfuehrungszeichen/Zeilenumbruch nicht erlaubt.") % r.name,
                        Gtk.MessageType.ERROR)
                    return
                over[r.name] = v
        ok, err = T.write_overrides(over)
        if ok:
            msg(self.get_toplevel(), _("Gespeichert und angewendet (%d Abweichung(en)).") % len(over))
        else:
            msg(self.get_toplevel(), _("Nicht gespeichert:\n") + err, Gtk.MessageType.ERROR)
