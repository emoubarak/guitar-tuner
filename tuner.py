#!/usr/bin/python3
"""Guitar tuner: GTK4 / libadwaita, listens to the microphone through PipeWire."""
import json, math, os, subprocess, sys, time
import gi
gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from mic import Mic
from pitch import TUNINGS, freq_midi, lowest, midi_freq, name, nearest_string, transpose

APP = "io.github.emoubarak.GuitarTuner"
CONF = os.path.join(GLib.get_user_config_dir(), "guitar-tuner.json")
SHIFT = 12             # transpose range, in semitones
OK = 3                 # cents: a string within this is in tune
CSS = """
.note{font-size:120px;font-weight:700;letter-spacing:-.03em}
.advice{font-size:22px;font-weight:600}
.cents{font-size:17px;font-feature-settings:"tnum"}
.intune{color:#248a3d}.off{color:#c45f00}
.dark .intune{color:#30d158}.dark .off{color:#ff9f0a}
.string{min-width:56px;min-height:60px;border-radius:16px;padding:2px;font-size:19px;font-weight:600}
.step{min-width:44px;min-height:40px}
.shift{min-width:118px;min-height:40px;font-feature-settings:"tnum"}
.shift.on{background:#0071e3}
.shift.on label{color:white}
.string.active{background:#0071e3}
.string.active label,.string.done label{color:white}
.string.done{background:#248a3d}
"""


class Win(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Guitar Tuner", default_width=560, default_height=700)
        self.set_size_request(360, 520)
        try:
            self.conf = json.load(open(CONF))
        except (OSError, ValueError):
            self.conf = {}
        if self.conf.get("tuning") not in TUNINGS:
            self.conf["tuning"] = "Standard"
        self.a4 = min(450, max(430, int(self.conf.get("a4", 440))))
        try:
            self.conf["transpose"] = min(SHIFT, max(-SHIFT, int(self.conf.get("transpose", 0))))
        except (TypeError, ValueError):
            self.conf["transpose"] = 0
        self.freq = self.cents = None
        self.needle, self.last, self.target = 0.0, 0, None
        self.locked, self.done, self.ok_since = None, set(), None
        self.srcs, self.names, self.muted = [], None, None
        self.busy = False

        bar = Adw.HeaderBar()
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=10, margin_bottom=10,
                      margin_start=10, margin_end=10)
        lab = Gtk.Label(label="Reference A (Hz)", xalign=0)
        spin = Gtk.SpinButton.new_with_range(430, 450, 1)
        spin.set_value(self.a4)
        spin.connect("value-changed", self.on_a4)
        box.append(lab); box.append(spin); pop.set_child(box)
        bar.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", popover=pop, tooltip_text="Settings"))
        self.tun = Gtk.DropDown.new_from_strings(list(TUNINGS))
        self.tun.set_selected(list(TUNINGS).index(self.conf["tuning"]))
        self.tun.connect("notify::selected", self.on_tuning)
        self.tun.set_tooltip_text("Tuning")
        bar.pack_start(self.tun)

        self.banner = Adw.Banner()
        self.banner.connect("button-clicked", self.unmute)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_start=20, margin_end=20,
                       margin_bottom=18, margin_top=6)
        self.note = Gtk.Label(label="–", vexpand=True, valign=Gtk.Align.END, css_classes=["note"])
        self.gauge = Gtk.DrawingArea(content_height=120, hexpand=True)
        self.gauge.set_draw_func(self.draw)
        self.advice = Gtk.Label(label="Play a string", css_classes=["advice"])
        self.detail = Gtk.Label(label=" ", css_classes=["cents", "dim-label"], vexpand=True, valign=Gtk.Align.START)
        shift = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER, margin_bottom=2)
        shift.append(Gtk.Label(label="Transpose", margin_end=4))
        self.down = Gtk.Button(icon_name="list-remove-symbolic", tooltip_text="One semitone lower", css_classes=["step"])
        self.up = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="One semitone higher", css_classes=["step"])
        self.reset = Gtk.Button(tooltip_text="Back to no transposition", css_classes=["shift"])
        for b, get in ((self.down, lambda: self.conf["transpose"] - 1), (self.reset, lambda: 0),
                       (self.up, lambda: self.conf["transpose"] + 1)):
            b.connect("clicked", lambda _, get=get: self.set_transpose(get()))
            shift.append(b)
        self.row = Gtk.Box(spacing=8, homogeneous=True)
        self.auto = Gtk.Label(css_classes=["dim-label"], wrap=True, justify=Gtk.Justification.CENTER)
        m = Gtk.Box(spacing=12, margin_top=10)
        m.append(Gtk.Image(icon_name="audio-input-microphone-symbolic"))
        self.mics = Gtk.DropDown.new_from_strings(["Looking for a microphone…"])
        self.mics.set_tooltip_text("Microphone")
        self.mics.connect("notify::selected", self.on_mic)
        m.append(self.mics)
        self.level = Gtk.LevelBar(hexpand=True, valign=Gtk.Align.CENTER, min_value=0, max_value=1,
                                  tooltip_text="Level from the microphone")
        for o in ("low", "high", "full"):
            self.level.remove_offset_value(o)
        m.append(self.level)
        for w in (self.note, self.gauge, self.advice, self.detail, shift, self.row, self.auto, m):
            body.append(w)
        view = Adw.ToolbarView(content=body)
        view.add_top_bar(bar); view.add_top_bar(self.banner)
        self.set_content(view)

        self.style = Adw.StyleManager.get_default()
        self.style.connect("notify::dark", lambda *_: self.theme())
        self.theme()
        self.paint_transpose()
        self.build_strings()
        self.mic = Mic(lambda f, d: GLib.idle_add(self.frame, f, d),
                       lambda s, a, e: GLib.idle_add(self.state, s, a, e), self.conf.get("mic"))
        self.mic.fmin = lowest(self.strings, self.a4)
        self.mic.start()
        self.connect("close-request", self.on_close)
        self.add_tick_callback(self.tick)

    # ---- settings
    def save(self):
        with open(CONF, "w") as f:
            json.dump(self.conf, f)

    def theme(self):
        (self.add_css_class if self.style.get_dark() else self.remove_css_class)("dark")

    def on_a4(self, s):
        self.a4 = self.conf["a4"] = int(s.get_value())
        self.done.clear(); self.save(); self.retarget()

    def on_tuning(self, *_):
        self.conf["tuning"] = list(TUNINGS)[self.tun.get_selected()]
        self.locked = None; self.done.clear(); self.save(); self.build_strings(); self.retarget()

    def set_transpose(self, n):
        n = min(SHIFT, max(-SHIFT, n))
        if n != self.conf["transpose"]:
            self.conf["transpose"] = n
            self.done.clear(); self.save(); self.paint_transpose(); self.build_strings(); self.retarget()

    def paint_transpose(self):
        n = self.conf["transpose"]
        self.reset.set_label(f"{n:+d} semitone{'s' if abs(n) > 1 else ''}".replace("-", "−") if n else "0 semitones")
        (self.reset.add_css_class if n else self.reset.remove_css_class)("on")
        self.reset.set_sensitive(bool(n))
        self.down.set_sensitive(n > -SHIFT); self.up.set_sensitive(n < SHIFT)

    def retarget(self):
        """The targets changed: listen low enough and forget the reading made against the old ones."""
        self.mic.fmin = lowest(self.strings, self.a4)
        self.ok_since = None
        self.clear()

    def clear(self):
        self.freq = self.cents = self.target = None
        self.note.set_label("–"); self.detail.set_label(" ")
        self.advice.set_label("Play a string"); self.colour(None); self.paint_strings()

    def on_mic(self, *_):
        i = self.mics.get_selected()
        if self.busy or not self.names or i >= len(self.names):
            return
        self.conf["mic"] = self.names[i]
        self.save(); self.mic.set_wanted(self.names[i])

    def unmute(self, *_):
        if self.muted:
            subprocess.run(["pactl", "set-source-mute", self.muted, "0"])
            self.mic.wake.set()

    def on_close(self, *_):
        self.mic.close()
        return False

    # ---- strings
    @property
    def strings(self):
        return transpose(TUNINGS[self.conf["tuning"]], self.conf["transpose"])

    def build_strings(self):
        while (c := self.row.get_first_child()):
            self.row.remove(c)
        self.btn = []
        for i, m in enumerate(self.strings):
            l = Gtk.Label(use_markup=True, justify=Gtk.Justification.CENTER,
                          label=f"{name(m)}\n<span size='x-small' weight='normal'>string {6 - i}</span>")
            b = Gtk.Button(child=l, css_classes=["string"])
            b.connect("clicked", self.on_string, i)
            self.row.append(b); self.btn.append(b)
        self.paint_strings()

    def on_string(self, _, i):
        self.locked = None if self.locked == i else i
        self.paint_strings()

    def paint_strings(self):
        act = self.locked if self.locked is not None else (self.target if self.freq else None)
        for i, b in enumerate(self.btn):
            for c, on in (("active", i == act), ("done", i in self.done and i != act)):
                (b.add_css_class if on else b.remove_css_class)(c)
        self.auto.set_label("Strings are detected automatically. Tap one to lock it."
                            if self.locked is None else
                            f"String {6 - self.locked} locked. Tap it again to go back to automatic.")

    # ---- microphone
    def state(self, srcs, active, err):
        names = [s[0] for s in srcs]
        self.busy = True
        if names != self.names:
            self.mics.set_model(Gtk.StringList.new([s[1] for s in srcs] or ["No microphone"]))
            self.names = names
        if active in names and self.mics.get_selected() != names.index(active):
            self.mics.set_selected(names.index(active))
        self.busy = False
        self.mics.set_sensitive(bool(names))
        self.muted = next((s[0] for s in srcs if s[0] == active and s[2]), None)
        if self.muted:
            self.banner.set_title("The microphone is muted."); self.banner.set_button_label("Unmute")
        elif err:
            self.banner.set_title(err); self.banner.set_button_label(None)
        self.banner.set_revealed(bool(err or self.muted))
        if err:
            self.level.set_value(0)
        return False

    def frame(self, f, db):
        self.level.set_value(min(1, max(0, (db + 70) / 65)))
        now = time.monotonic()
        if f is None:
            if self.freq and now - self.last > 1.5:
                self.ok_since = None
                self.clear()
            return False
        t = self.locked if self.locked is not None else nearest_string(f, self.strings, self.a4)
        goal = self.strings[t]
        c = 100 * (freq_midi(f, self.a4) - goal)
        if t != self.target:
            self.ok_since = None
        self.freq, self.cents, self.target, self.last = f, c, t, now
        self.note.set_label(name(round(freq_midi(f, self.a4))))
        ok = abs(c) <= OK
        self.advice.set_label("In tune" if ok else ("Too low: tighten the string" if c < 0 else
                                                  "Too high: loosen the string"))
        gap = f"{round(c):+d} cents" if round(c) else "0 cents"
        if abs(c) >= 100:
            gap = f"{c / 100:+.1f} semitones"
        self.detail.set_label(f"{f:.1f} Hz, target {midi_freq(goal, self.a4):.1f} Hz ({name(goal)})   {gap}")
        if ok:
            self.ok_since = self.ok_since or now
            if now - self.ok_since > .5:
                self.done.add(t)
        else:
            self.ok_since = None
            if abs(c) < 100:
                self.done.discard(t)
        self.colour(ok); self.paint_strings()
        return False

    def colour(self, ok):
        self.gauge.queue_draw()
        for w in (self.note, self.advice):
            w.remove_css_class("intune"); w.remove_css_class("off")
            if ok is not None:
                w.add_css_class("intune" if ok else "off")

    # ---- gauge
    def tick(self, *_):
        goal = max(-50, min(50, self.cents)) if self.freq else 0
        if abs(goal - self.needle) > .05:
            self.needle += (goal - self.needle) * .22
            self.gauge.queue_draw()
        return True

    def draw(self, area, cr, w, h):
        dark = self.style.get_dark()
        fg = (.96, .96, .97) if dark else (.11, .11, .12)
        green = (.19, .82, .35) if dark else (.14, .54, .24)
        orange = (1, .62, .04) if dark else (.77, .37, 0)
        x = lambda c: w / 2 + c / 50 * (w / 2 - 24)
        cr.set_line_cap(1)
        cr.set_source_rgba(*green, .22)
        cr.rectangle(x(-OK), 8, x(OK) - x(-OK), h - 34); cr.fill()
        for c in range(-50, 51, 5):
            big = c % 25 == 0
            cr.set_source_rgba(*fg, .75 if big else .3)
            cr.set_line_width(3 if big else 2)
            cr.move_to(x(c), h / 2 - 12 - (14 if big else 5)); cr.line_to(x(c), h / 2 - 12 + (14 if big else 5)); cr.stroke()
        cr.set_font_size(14)
        for c, s in ((-50, "flat"), (0, "in tune"), (50, "sharp")):
            e = cr.text_extents(s)
            cr.set_source_rgba(*fg, .7)
            cr.move_to(min(max(2, x(c) - e.width / 2), w - e.width - 4), h - 4); cr.show_text(s)
        if self.freq:
            cr.set_source_rgb(*(green if abs(self.cents) <= OK else orange))
        else:
            cr.set_source_rgba(*fg, .25)
        cr.set_line_width(7)
        cr.move_to(x(self.needle), 10); cr.line_to(x(self.needle), h - 32); cr.stroke()


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP)

    def do_activate(self):
        w = self.get_active_window()
        if not w:
            p = Gtk.CssProvider(); p.load_from_string(CSS)
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), p,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_USER + 10)
            w = Win(self)
        w.present()


if __name__ == "__main__":
    App().run(sys.argv)
