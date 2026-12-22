#!/usr/bin/env python3
"""VisionGuard desktop widget: a small always-on-top card at the top right.

Shows whether the engine is running, how healthy it is and what the Jetson is
doing, with Start / Restart / Stop one click away. It is a quicker front for the
same thing tools/vg-control.sh does: the same /healthz check and the same
`sudo -n systemctl <action> visionguard` rule (installed by install-control.sh).

    tools/vg-widget.py            run the widget
    tools/vg-widget.py --once     print the readings once and exit (no window)

Drag the card to move it; click the header to fold it; right-click for the menu.
"""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request

UNIT = os.environ.get("VG_CONTROL_UNIT", "visionguard")
RELAY_UNIT = "cloudflared"  # the Cloudflare tunnel replaced vg-relay on 6 Dec 2026
HEALTH_URL = os.environ.get("VG_CONTROL_URL", "http://127.0.0.1:8000/healthz")
STATE_DIR = os.path.join(os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state")), "visionguard")
AUDIT = os.path.join(STATE_DIR, "control.log")
ENGINE_LOG = os.path.join(STATE_DIR, "engine.log")
CONF = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "visionguard-widget.json")
SYSTEMCTL = os.path.realpath("/usr/bin/systemctl")
POLL_SECONDS = 3


# ---------------------------------------------------------------- readings
def run(*cmd, timeout=4):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception:
        return None


def unit_props(unit, *props):
    r = run(SYSTEMCTL, "show", unit, *[a for p in props for a in ("-p", p)])
    out = {}
    if r:
        for line in r.stdout.splitlines():
            k, _, v = line.partition("=")
            out[k] = v
    return out


def health():
    """(ok, milliseconds) from /healthz."""
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=2) as resp:
            ok = resp.status == 200 and bool(json.loads(resp.read() or b"{}").get("ok", True))
        return ok, (time.monotonic() - t0) * 1000
    except Exception:
        return False, None


def fmt_dur(seconds):
    seconds = int(seconds)
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return f"{d}d {h}h"
    if h:
        return f"{h}h {m}m"
    return f"{m}m" if m else f"{seconds}s"


def read_int(path):
    try:
        with open(path) as f:
            return int(f.read().strip())
    except Exception:
        return None


_cpu_prev = [None]


def cpu_percent():
    try:
        with open("/proc/stat") as f:
            parts = [int(x) for x in f.readline().split()[1:]]
        idle, total = parts[3] + parts[4], sum(parts)
        prev, _cpu_prev[0] = _cpu_prev[0], (idle, total)
        if prev and total > prev[1]:
            return 100.0 * (1 - (idle - prev[0]) / (total - prev[1]))
    except Exception:
        pass
    return None


def mem_percent():
    try:
        info = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":")
                info[k] = int(v.split()[0])
        return 100.0 * (1 - info["MemAvailable"] / info["MemTotal"]), info["MemTotal"] / 1048576
    except Exception:
        return None, None


def gpu_percent():
    for p in ("/sys/devices/platform/gpu.0/load", "/sys/devices/gpu.0/load"):
        v = read_int(p)
        if v is not None:
            return v / 10.0
    return None


def temp_c():
    best = None
    for i in range(20):
        base = f"/sys/devices/virtual/thermal/thermal_zone{i}"
        try:
            with open(base + "/type") as f:
                kind = f.read().strip()
        except Exception:
            break
        if kind in ("cpu-thermal", "gpu-thermal", "tj-thermal"):
            v = read_int(base + "/temp")
            if v is not None:
                best = max(best or 0, v / 1000.0)
    return best


def recent_errors():
    """Count of ERROR / Traceback lines in the last ~300 lines of the engine log."""
    try:
        with open(ENGINE_LOG, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 60000))
            lines = f.read().decode("utf-8", "replace").splitlines()[-300:]
        return sum(1 for ln in lines if " ERROR" in ln or ln.startswith("ERROR") or "Traceback" in ln)
    except Exception:
        return None


def snapshot():
    p = unit_props(UNIT, "ActiveState", "ActiveEnterTimestampMonotonic", "MemoryCurrent", "NRestarts", "MainPID")
    ok, ms = health()
    active = p.get("ActiveState", "")
    uptime = None
    try:
        mono = int(p.get("ActiveEnterTimestampMonotonic") or 0)
        if mono:
            uptime = time.clock_gettime(time.CLOCK_MONOTONIC) - mono / 1e6
    except Exception:
        pass
    if ok and active == "active":
        kind = "running"
    elif ok:
        kind = "outside"
    elif active in ("active", "activating", "reloading"):
        kind = "starting"
    elif active == "failed":
        kind = "failed"
    else:
        kind = "stopped"
    relay = unit_props(RELAY_UNIT, "ActiveState").get("ActiveState", "")
    mem_pct, mem_total = mem_percent()
    try:
        engine_mem = int(p.get("MemoryCurrent", "")) / 1073741824
    except ValueError:
        engine_mem = None
    return dict(
        kind=kind, uptime=uptime, latency=ms, relay=relay, restarts=p.get("NRestarts", "0"),
        errors=recent_errors(), cpu=cpu_percent(), mem=mem_pct, mem_total=mem_total,
        gpu=gpu_percent(), temp=temp_c(), engine_mem=engine_mem,
    )


# ------------------------------------------------------------------- window
def main_gui():
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    COLORS = {  # kind -> (dot colour, headline, one line of detail)
        "running": ("#34c759", "Running", None),
        "starting": ("#ffb020", "Starting…", "Waiting for the engine to answer"),
        "stopped": ("#8e8e93", "Stopped", "The engine is not running"),
        "failed": ("#ff453a", "Failed", "It stopped with a failure"),
        "outside": ("#ffb020", "Running (unmanaged)", "Not started by the service; cannot control"),
    }

    CSS = b"""
    window.vg { background: transparent; }
    .card { background: rgba(30,31,34,0.985); border-radius: 14px; border: 1px solid rgba(255,255,255,0.10);
            padding: 12px 14px 12px 14px; color: #f2f2f4; }
    .title { font-weight: 700; font-size: 11pt; }
    .status { font-weight: 600; font-size: 10pt; }
    .sub { color: rgba(255,255,255,0.58); font-size: 9pt; }
    .key { color: rgba(255,255,255,0.58); font-size: 9pt; }
    .val { font-size: 9pt; font-weight: 600; }
    .warn { color: #ffb020; } .bad { color: #ff453a; } .good { color: #34c759; }
    separator { background: rgba(255,255,255,0.10); min-height: 1px; }
    levelbar trough { min-height: 5px; border-radius: 3px; background: rgba(255,255,255,0.10); border: none; }
    levelbar block.filled { border-radius: 3px; background: #0a84ff; border: none; }
    levelbar block.empty { background: transparent; border: none; }
    levelbar.hot block.filled { background: #ffb020; }
    levelbar.crit block.filled { background: #ff453a; }
    button.fold { background: rgba(255,255,255,0.08); color: #f2f2f4; border: none; border-radius: 7px;
                  padding: 0 7px; min-height: 22px; min-width: 22px; box-shadow: none; background-image: none; }
    button.fold:hover { background: rgba(255,255,255,0.20); }
    button.act { background: rgba(255,255,255,0.09); color: #f2f2f4; border: none; border-radius: 8px;
                 padding: 5px 10px; box-shadow: none; background-image: none; font-size: 9pt; font-weight: 600; }
    button.act:hover { background: rgba(255,255,255,0.17); }
    button.act:disabled { opacity: 0.35; }
    button.act.confirm { background: #ff453a; color: white; }
    button.act.go { background: #0a84ff; color: white; }
    """

    class Widget(Gtk.Window):
        def __init__(self):
            super().__init__(type=Gtk.WindowType.TOPLEVEL, title="VisionGuard")
            self.set_name("vg")
            self.get_style_context().add_class("vg")
            self.set_decorated(False)
            self.set_resizable(False)
            self.set_keep_below(True)  # on the desktop, under every app window
            self.stick()
            self.set_skip_taskbar_hint(True)
            self.set_skip_pager_hint(True)
            self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
            self.set_accept_focus(False)
            self.set_app_paintable(True)
            vis = self.get_screen().get_rgba_visual()
            if vis:
                self.set_visual(vis)
            prov = Gtk.CssProvider()
            prov.load_from_data(CSS)
            Gtk.StyleContext.add_provider_for_screen(self.get_screen(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

            self.busy = False
            self.pending = None  # action awaiting a second click
            self.pending_timer = None
            self.snap = None
            self.folded = self.load_conf().get("folded", False)

            self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK)
            self.connect("button-press-event", self.on_press)
            self.connect("button-release-event", self.on_release)
            self.connect("size-allocate", lambda *a: self.snap_to_corner() if not self.user_moved else None)
            self.user_moved = False
            self.press_at = None

            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.get_style_context().add_class("card")
            self.add(card)

            # header
            head = Gtk.Box(spacing=9)
            self.dot = Gtk.DrawingArea()
            self.dot.set_size_request(14, 14)
            self.dot.set_valign(Gtk.Align.CENTER)
            self.dot.connect("draw", self.draw_dot)
            self.dot_color = "#8e8e93"
            title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            t = Gtk.Label(label="VisionGuard", xalign=0)
            t.get_style_context().add_class("title")
            self.status = Gtk.Label(label="…", xalign=0)
            self.status.get_style_context().add_class("status")
            title_box.pack_start(t, False, False, 0)
            title_box.pack_start(self.status, False, False, 0)
            head.pack_start(self.dot, False, False, 0)
            head.pack_start(title_box, True, True, 0)
            self.chev = Gtk.Button(label="▾")
            self.chev.get_style_context().add_class("fold")
            self.chev.set_can_focus(False)
            self.chev.set_valign(Gtk.Align.CENTER)
            self.chev.set_tooltip_text("Fold / unfold")
            self.chev.connect("clicked", lambda *_: self.toggle_fold())
            head.pack_end(self.chev, False, False, 0)
            self.ring = Gtk.DrawingArea()
            self.ring.set_size_request(14, 14)
            self.ring.set_valign(Gtk.Align.CENTER)
            self.ring.set_tooltip_text("Refreshes every %d s" % POLL_SECONDS)
            self.ring.connect("draw", self.draw_ring)
            head.pack_end(self.ring, False, False, 4)
            self.last_refresh = time.monotonic()
            self.phase = 0.0
            self.targets = {}
            self.shown = {}
            card.pack_start(head, False, False, 0)

            self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.pack_start(self.body, False, False, 0)

            self.detail = Gtk.Label(label="", xalign=0, wrap=True, max_width_chars=34)
            self.detail.get_style_context().add_class("sub")
            self.body.pack_start(self.detail, False, False, 0)
            self.body.pack_start(Gtk.Separator(), False, False, 0)

            grid = Gtk.Grid(column_spacing=12, row_spacing=3)
            self.vals = {}
            rows = [("uptime", "Uptime"), ("health", "Health"), ("relay", "Remote access"), ("errors", "Recent errors")]
            for i, (k, name) in enumerate(rows):
                a = Gtk.Label(label=name, xalign=0)
                a.get_style_context().add_class("key")
                b = Gtk.Label(label="–", xalign=1)
                b.get_style_context().add_class("val")
                b.set_hexpand(True)
                grid.attach(a, 0, i, 1, 1)
                grid.attach(b, 1, i, 1, 1)
                self.vals[k] = b
            self.body.pack_start(grid, False, False, 0)
            self.body.pack_start(Gtk.Separator(), False, False, 0)

            self.bars = {}
            bgrid = Gtk.Grid(column_spacing=10, row_spacing=5)
            for i, (k, name) in enumerate([("cpu", "CPU"), ("gpu", "GPU"), ("mem", "Memory"), ("temp", "Temp")]):
                a = Gtk.Label(label=name, xalign=0)
                a.get_style_context().add_class("key")
                bar = Gtk.LevelBar()
                bar.set_min_value(0)
                bar.set_max_value(100)
                bar.set_hexpand(True)
                bar.set_valign(Gtk.Align.CENTER)
                for nm in ("low", "high", "full"):
                    bar.remove_offset_value(nm)
                v = Gtk.Label(label="–", xalign=1)
                v.get_style_context().add_class("val")
                v.set_width_chars(9)
                bgrid.attach(a, 0, i, 1, 1)
                bgrid.attach(bar, 1, i, 1, 1)
                bgrid.attach(v, 2, i, 1, 1)
                self.bars[k] = (bar, v)
            self.body.pack_start(bgrid, False, False, 0)
            self.body.pack_start(Gtk.Separator(), False, False, 0)

            btns = Gtk.Box(spacing=6, homogeneous=True)
            self.btn = {}
            for act, label in (("start", "Start"), ("restart", "Restart"), ("stop", "Stop")):
                b = Gtk.Button(label=label)
                b.get_style_context().add_class("act")
                b.set_can_focus(False)
                b.connect("clicked", self.on_action, act)
                btns.pack_start(b, True, True, 0)
                self.btn[act] = b
            self.body.pack_start(btns, False, False, 0)
            self.note = Gtk.Label(label="", xalign=0, wrap=True, max_width_chars=34)
            self.note.get_style_context().add_class("sub")
            self.body.pack_start(self.note, False, False, 0)

            self.menu = Gtk.Menu()
            for text, cb in (("Refresh now", lambda *_: self.refresh()),
                             ("Open engine log", lambda *_: subprocess.Popen(["xdg-open", ENGINE_LOG])),
                             ("Reset position", lambda *_: self.reset_pos()),
                             ("Close widget", lambda *_: Gtk.main_quit())):
                it = Gtk.MenuItem(label=text)
                it.connect("activate", cb)
                self.menu.append(it)
            self.menu.show_all()

            self.show_all()
            self.apply_fold()
            self.snap_to_corner()
            self.refresh()
            GLib.timeout_add_seconds(POLL_SECONDS, lambda: (self.refresh(), True)[1])
            GLib.timeout_add(40, self.tick)

        # ---- placement / config
        def load_conf(self):
            try:
                with open(CONF) as f:
                    return json.load(f)
            except Exception:
                return {}

        def save_conf(self):
            try:
                conf = self.load_conf()
                conf["folded"] = self.folded
                if self.user_moved:
                    conf["pos"] = list(self.get_position())
                os.makedirs(os.path.dirname(CONF), exist_ok=True)
                with open(CONF, "w") as f:
                    json.dump(conf, f)
            except Exception:
                pass

        def snap_to_corner(self):
            saved = self.load_conf().get("pos")
            if saved and not getattr(self, "_placed", False):
                self.user_moved = True
                self._placed = True
                self.move(*saved)
                return
            if self.user_moved:
                return
            disp = Gdk.Display.get_default()
            mon = disp.get_primary_monitor() or disp.get_monitor(0)
            geo = mon.get_workarea()  # excludes the top bar
            w, _ = self.get_size()
            self.move(geo.x + geo.width - w - 16, geo.y + 12)

        def reset_pos(self):
            self.user_moved = False
            try:
                conf = self.load_conf()
                conf.pop("pos", None)
                with open(CONF, "w") as f:
                    json.dump(conf, f)
            except Exception:
                pass
            self._placed = True
            self.snap_to_corner()

        def apply_fold(self):
            self.body.set_visible(not self.folded)
            self.body.set_no_show_all(self.folded)
            self.chev.set_label("▸" if self.folded else "▾")
            self.resize(1, 1)

        def toggle_fold(self):
            x, y = self.get_position()
            old_w = self.get_size()[0]
            self.folded = not self.folded
            self.apply_fold()
            self.save_conf()

            def keep_right_edge():
                new_w = self.get_size()[0]
                self.move(x + old_w - new_w, y)  # the right edge stays put
                return False
            GLib.timeout_add(60, keep_right_edge)

        # ---- mouse: drag anywhere on the card, click header to fold
        def on_press(self, _w, ev):
            if ev.button == 3:
                self.menu.popup_at_pointer(ev)
                return True
            if ev.button == 1:
                self.press_at = (ev.x_root, ev.y_root, ev.y)
                self.begin_move_drag(1, int(ev.x_root), int(ev.y_root), ev.time)
                return True
            return False

        def on_release(self, _w, ev):
            if ev.button == 1 and self.press_at:
                x, y, wy = self.press_at
                self.press_at = None
                if abs(ev.x_root - x) < 3 and abs(ev.y_root - y) < 3 and wy < 50:
                    self.toggle_fold()
            return False

        def tick(self):
            import math
            self.phase += 0.04
            self.dot.queue_draw()
            self.ring.queue_draw()
            for k, tgt in self.targets.items():
                cur = self.shown.get(k, 0.0)
                cur += (tgt - cur) * 0.18
                if abs(tgt - cur) < 0.05:
                    cur = tgt
                self.shown[k] = cur
                self.bars[k][0].set_value(cur)
            return True

        def draw_ring(self, area, cr):
            import math
            elapsed = time.monotonic() - self.last_refresh
            frac = min(1.0, elapsed / POLL_SECONDS)
            flash = max(0.0, 1 - elapsed / 0.6)  # a soft pulse right after new data lands
            cx = cy = 7
            cr.set_line_width(1.6)
            cr.set_source_rgba(1, 1, 1, 0.14)
            cr.arc(cx, cy, 5, 0, 2 * math.pi)
            cr.stroke()
            cr.set_source_rgba(0.04, 0.52, 1.0, 0.55 + 0.45 * flash)
            cr.arc(cx, cy, 5, -math.pi / 2, -math.pi / 2 + 2 * math.pi * frac)
            cr.stroke()
            if flash > 0:
                cr.set_source_rgba(0.04, 0.52, 1.0, 0.35 * flash)
                cr.arc(cx, cy, 5 + 2 * (1 - flash), 0, 2 * math.pi)
                cr.stroke()

        def draw_dot(self, area, cr):
            import math
            c = Gdk.RGBA()
            c.parse(self.dot_color)
            kind = self.snap["kind"] if self.snap else "stopped"
            speed = {"running": 1.0, "starting": 3.0, "outside": 1.0, "failed": 2.0}.get(kind, 0.0)
            wave = (math.sin(self.phase * speed * 2.2) + 1) / 2 if speed else 0.0
            cr.set_source_rgba(c.red, c.green, c.blue, 0.30 - 0.18 * wave if speed else 0.18)
            cr.arc(7, 7, 4.5 + 2.5 * wave, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgba(c.red, c.green, c.blue, 1)
            cr.arc(7, 7, 4, 0, 2 * math.pi)
            cr.fill()

        # ---- polling
        def refresh(self):
            def work():
                s = snapshot()
                GLib.idle_add(self.render, s)
            threading.Thread(target=work, daemon=True).start()

        def set_cls(self, widget, cls):
            ctx = widget.get_style_context()
            for c in ("warn", "bad", "good", "hot", "crit"):
                ctx.remove_class(c)
            if cls:
                ctx.add_class(cls)

        def render(self, s):
            self.snap = s
            self.last_refresh = time.monotonic()
            color, head, detail = COLORS[s["kind"]]
            self.dot_color = color
            self.dot.queue_draw()
            self.status.set_text(head)
            self.set_cls(self.status, {"running": "good", "failed": "bad", "starting": "warn", "outside": "warn"}.get(s["kind"]))
            running = s["kind"] in ("running", "outside")
            lat = s["latency"]
            if s["kind"] == "running":
                detail = None
                if lat is not None and lat > 800:
                    detail = "Responding slowly"
            self.detail.set_text(detail or "")
            self.detail.set_visible(bool(detail))

            if s["uptime"] is not None and running:
                started = time.strftime("%H:%M", time.localtime(time.time() - s["uptime"]))
                if s["uptime"] > 86400:
                    started = time.strftime("%b %d, %H:%M", time.localtime(time.time() - s["uptime"]))
                self.vals["uptime"].set_text(f"{fmt_dur(s['uptime'])} · since {started}")
            else:
                self.vals["uptime"].set_text("–")
            if running and lat is not None:
                self.vals["health"].set_text(f"OK · {lat:.0f} ms")
                self.set_cls(self.vals["health"], "warn" if lat > 800 else "good")
            else:
                self.vals["health"].set_text("No answer")
                self.set_cls(self.vals["health"], "bad" if s["kind"] in ("failed", "starting") else None)
            relay = s["relay"]
            self.vals["relay"].set_text({"active": "Online", "activating": "Connecting…", "failed": "Failed"}.get(relay, "Off" if relay else "–"))
            self.set_cls(self.vals["relay"], "good" if relay == "active" else "bad" if relay == "failed" else None)
            n = s["errors"]
            restarts = int(s["restarts"] or 0)
            txt = "–" if n is None else ("None" if n == 0 else str(n))
            if restarts:
                txt += f" · {restarts} auto-restart{'s' if restarts > 1 else ''}"
            self.vals["errors"].set_text(txt)
            self.set_cls(self.vals["errors"], "good" if n == 0 and not restarts else "warn" if (n or restarts) else None)

            def setbar(key, val, text, warn, crit):
                bar, lab = self.bars[key]
                self.targets[key] = min(100, val or 0)
                lab.set_text(text if val is not None else "–")
                ctx = bar.get_style_context()
                ctx.remove_class("hot"); ctx.remove_class("crit")
                if val is not None and val >= crit:
                    ctx.add_class("crit")
                elif val is not None and val >= warn:
                    ctx.add_class("hot")
            setbar("cpu", s["cpu"], f"{s['cpu'] or 0:.0f}%", 70, 90)
            setbar("gpu", s["gpu"], f"{s['gpu'] or 0:.0f}%", 70, 90)
            mem_txt = f"{s['mem'] or 0:.0f}%"
            setbar("mem", s["mem"], mem_txt, 80, 92)
            setbar("temp", s["temp"], f"{s['temp'] or 0:.0f} °C", 70, 85)

            if not self.busy:
                self.btn["start"].set_sensitive(s["kind"] in ("stopped", "failed"))
                self.btn["restart"].set_sensitive(s["kind"] in ("running", "starting", "failed"))
                self.btn["stop"].set_sensitive(s["kind"] in ("running", "starting"))
                self.btn["start"].get_style_context().add_class("go") if s["kind"] in ("stopped", "failed") else self.btn["start"].get_style_context().remove_class("go")
            self.resize(1, 1)
            return False

        # ---- actions
        def on_action(self, _b, act):
            if self.busy:
                return
            if act in ("stop", "restart") and self.pending != act:
                self.arm(act)
                return
            self.disarm()
            self.do_action(act)

        def arm(self, act):
            self.disarm()
            self.pending = act
            b = self.btn[act]
            b.set_label("Confirm?")
            b.get_style_context().add_class("confirm")
            self.note.set_text("Cameras stop for about %d seconds. Click again to confirm." % (20 if act == "stop" else 60))
            self.pending_timer = GLib.timeout_add_seconds(5, self.disarm)

        def disarm(self):
            if self.pending:
                b = self.btn[self.pending]
                b.set_label(self.pending.capitalize())
                b.get_style_context().remove_class("confirm")
                self.note.set_text("")
            self.pending = None
            if self.pending_timer:
                GLib.source_remove(self.pending_timer)
                self.pending_timer = None
            return False

        def do_action(self, act):
            self.busy = True
            for b in self.btn.values():
                b.set_sensitive(False)
            self.note.set_text({"start": "Starting…", "restart": "Restarting…", "stop": "Stopping…"}[act])
            want = ("stopped", "failed") if act == "stop" else ("running",)

            def work():
                err = None
                try:
                    os.makedirs(STATE_DIR, exist_ok=True)
                    with open(AUDIT, "a") as f:
                        f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S%z')} control-widget: {act} by {os.environ.get('USER', '?')}\n")
                except Exception as e:
                    err = f"Could not write the control log, so nothing was done ({e})."
                if err is None:
                    r = run("sudo", "-n", SYSTEMCTL, act, UNIT, timeout=120)
                    if r is None or r.returncode != 0:
                        msg = (r.stderr if r else "") or "no reason given"
                        err = ("Not allowed to control the engine yet. Run tools/install-control.sh once."
                               if "password" in msg.lower() or "not allowed" in msg.lower() else f"The {act} did not work: {msg.strip()}")
                if err is None:
                    for _ in range(90):
                        s = snapshot()
                        GLib.idle_add(self.render, s)
                        if s["kind"] in want:
                            break
                        time.sleep(1)
                    else:
                        err = "The engine did not reach the expected state within 90 seconds."
                GLib.idle_add(self.finish, err)
            threading.Thread(target=work, daemon=True).start()

        def finish(self, err):
            self.busy = False
            self.note.set_text(err or "")
            if err:
                self.set_cls(self.note, "bad")
            else:
                self.set_cls(self.note, None)
                GLib.timeout_add_seconds(4, lambda: (self.note.set_text("") if not self.busy else None, False)[1])
            if self.snap:
                self.render(self.snap)
            self.refresh()
            return False

    win = Widget()
    win.connect("destroy", lambda *_: (win.save_conf(), Gtk.main_quit()))
    # moving by hand is remembered
    win.connect("configure-event", lambda w, e: setattr(w, "user_moved", True) if w.press_at is not None or getattr(w, "_dragging", False) else None)
    Gtk.main()


if __name__ == "__main__":
    if "--once" in sys.argv:
        cpu_percent(); time.sleep(0.5)
        print(json.dumps(snapshot(), indent=2, default=str))
    else:
        main_gui()
