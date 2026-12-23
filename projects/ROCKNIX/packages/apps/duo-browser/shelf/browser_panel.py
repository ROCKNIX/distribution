# SPDX-License-Identifier: GPL-2.0-or-later
"""The controls of the Space Rabbit browser on the bottom screen, drawn by duo-shelf.

duo-shelf loads this file and hands over its own module (S) for drawing.
The browser writes what to show to /run/duo-ui/browser (JSON); taps go back
as lines through the /run/duo-ui/browser-keys FIFO: "tab <id>", "close <id>",
"new", "address", "back", "forward", "reload", "home", "save", "open <id>",
"forget <id>", "site <id>", "video <id>", "find" (search YouTube), "play", "seek <seconds>", "return", "quit".
/run/duo-ui/browser-panel (our pid) tells the browser that this exists."""
import json
import os

SOFT, DIM = (255, 255, 255, 26), (170, 175, 188)
WARN = (255, 170, 120)


def clock(s):
    h, m, s = s // 3600, s // 60 % 60, s % 60
    return "%d:%02d:%02d" % (h, m, s) if h else "%d:%02d" % (m, s)


def short(n):
    """1234 -> 1.2k: the counters have little room."""
    for size, sign in ((1000000, "M"), (1000, "k")):
        if n >= size:
            v = n / size
            return ("%.1f" % (int(v * 10) / 10) if v < 100 else
                    "%d" % v).removesuffix(".0") + sign
    return str(n)


class BrowserPanel:
    NAME = "browser"              # of its files; YouTube's panel has its own

    def __init__(self, shelf):
        self.S = shelf
        self.file = shelf.RUN + "/" + self.NAME
        self.fifo = self.file + "-keys"
        self.flag = self.file + "-panel"
        self.state, self.mtime = None, 0
        self.sc = shelf.Scroll()
        self.down = None          # (what, value) under the finger
        self.drag = None          # seek bar: seconds under the finger
        self.sought = (None, 0)   # shown until the page reports it
        self.hits = []            # [(Rect, what, value, scrolls)]
        self.area = (0, 0)        # the scrolling part: top, bottom
        self.high = 0             # how tall its content is
        self.view = None          # None (tabs), "star" or "menu"
        self.seen = None
        self.last = 0.0
        self.thumbs = None
        with open(self.flag, "w") as f:
            f.write("%d\n" % os.getpid())

    def close(self):
        try:
            os.remove(self.flag)
        except OSError:
            pass

    # ---------------------------------------------- state

    @property
    def open(self):
        return self.state is not None

    def poll(self):
        try:
            m = os.stat(self.file).st_mtime_ns
            if self.state is None or m != self.mtime:
                with open(self.file, encoding="utf-8") as f:
                    new = json.load(f)
                if self.state is None:
                    self.sc.reset()
                    self.down = self.drag = self.seen = None
                    self.view = None
                self.state, self.mtime = new, m
            os.kill(int(self.state["pid"]), 0)   # still running?
        except PermissionError:
            pass
        except (OSError, ValueError, KeyError, TypeError):
            self.state = None

    def send(self, what, value=None):
        if what == "return" and self.view:   # the Return key closes it
            self.show(None)
            return
        line = what if value is None else "%s %s" % (what, value)
        try:
            fd = os.open(self.fifo, os.O_WRONLY | os.O_NONBLOCK)
        except OSError:
            return
        try:
            os.write(fd, (line + "\n").encode())
        except OSError:
            pass
        finally:
            os.close(fd)

    def pictures(self, ren, box):
        """The videos' pictures, loaded by duo-shelf's own cover loader."""
        if self.thumbs is None or self.thumbs.box != box:
            class Files(self.S.Covers):
                def _fetch(self, path):
                    surf = None
                    with self.slots:
                        try:
                            with open(path, "rb") as f:
                                surf = self._scaled(f.read(self.MAX_BYTES))
                        except Exception:
                            surf = None
                    with self.lock:
                        if surf:
                            self.done.append((path, surf, None))
                        else:
                            self.state[path] = "none"
            self.thumbs = Files(ren, box, limit=60)
        return self.thumbs

    @property
    def busy(self):
        if self.thumbs and self.thumbs.busy():
            return True
        return self.sc.moving or self.down is not None or self.drag is not None

    def changed(self, L, now):
        """Is there anything new to draw? (a video plays above: stay idle)"""
        if self.sought[0] is not None and now - self.sought[1] > 1.5:
            self.sought = (None, 0)
        if self.thumbs:
            self.thumbs.upload(3)
        look = (self.mtime, self.view, self.thumbs and tuple(self.thumbs.lru), self.down, self.drag, self.sought,
                int(self.sc.off), self.sc.moving, L.W, L.H)
        if look == self.seen:
            return False
        self.seen = look
        return True

    # ---------------------------------------------- touch

    def at(self, x, y):
        for r, what, value, scrolls in reversed(self.hits):
            if scrolls and not self.area[0] <= y < self.area[1]:
                continue
            if r.x <= x < r.x + r.w and r.y <= y < r.y + r.h:
                return (what, value)
        return None

    def seconds(self, x):
        r = next((h[0] for h in self.hits if h[1] == "bar"), None)
        n = ((self.state or {}).get("media") or {}).get("length", 0)
        if r is None:
            return 0
        pad = int(2 * self.u)
        return int(min(max((x - r.x - pad) / max(1, r.w - 2 * pad), 0), 1) * n)

    def touch(self, kind, x, y, L, now):
        S = self.S
        self.u = L.u
        if kind in (S.EV_FDOWN, S.EV_MDOWN):
            self.down = self.at(x, y)
            if self.down and self.down[0] == "bar":
                self.drag = self.seconds(x)
            elif self.area[0] <= y < self.area[1]:
                self.sc.press(y, now)
        elif kind in (S.EV_FMOTION, S.EV_MOTION):
            if self.drag is not None:
                self.drag = self.seconds(x)
            elif self.sc.down:
                self.sc.drag(y, now)
                if self.sc.moved > self.sc.TAP_MOVE:
                    self.down = None      # scrolling, not a tap
        else:
            if self.drag is not None:
                self.send("seek", self.drag)
                self.sought = (self.drag, now)
                self.drag = None
            else:
                if self.sc.down:
                    self.sc.release(now)
                if self.down and self.at(x, y) == self.down:
                    self.tap(*self.down, now)
            self.down = None

    def tap(self, what, value, now):
        if what == "skip":
            m = (self.state or {}).get("media") or {}
            t = self.sought[0] if self.sought[0] is not None else m.get("time", 0)
            t = min(max(t + value, 0), m.get("length", 0))
            self.send("seek", t)
            self.sought = (t, now)
        elif what in ("star", "menu"):
            self.show(None if self.view == what else what)
        else:
            if what not in ("save", "forget"):   # these stay in the list
                self.show(None)
            self.send(what, value)

    def show(self, view):
        if view != self.view:
            self.view = view
            self.sc.reset()

    # ---------------------------------------------- drawing

    def hit(self, x, y, w, h, what, value=None, scrolls=False):
        self.hits.append((self.S.Rect(int(x), int(y), int(w), int(h)),
                          what, value, scrolls))
        return self.down == (what, value)

    def text(self, s, weight, px, col, x, y, h, w=0, align="left", alpha=255):
        """One line, centred in the height h."""
        self.txt.draw(s, weight, int(px), col, x,
                      int(y + (h - px * 1.2) / 2), w, align, alpha)

    def cut(self, s, weight, px, w):
        """s, shortened with … to fit."""
        if self.txt.width(s, weight, int(px)) <= w:
            return s
        lo, hi = 0, len(s)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.txt.width(s[:mid] + "…", weight, int(px)) <= w:
                lo = mid
            else:
                hi = mid - 1
        return s[:lo].rstrip() + "…"

    def icon(self, sign, x, y, size, what, on=True, px=0.5):
        lit = on and self.hit(x, y, size, size, what)
        if lit:
            self.S.rounded(self.ren, SOFT, x, y, size, size, size // 2)
        self.text(sign, "SemiBold", size * px, self.S.WHITE, x, y, size,
                  size, "center", 255 if on else 70)

    def draw(self, ren, txt, L, top, now):
        S, st, u = self.S, self.state, L.u
        self.ren, self.txt, self.u = ren, txt, u
        self.hits = []
        accent = S.mix(top, S.WHITE, 0.25)
        side = int(3 * u)
        W = L.W - 2 * side

        media = st.get("media")
        head = int(15 * u)
        foot = L.H - (int(27 * u) if media else 0)
        self.area = (head, foot)
        self.sc.step(min(now - self.last, 0.1), self.high - (foot - head))
        self.last = now
        S.clip_rect(ren, S.ctypes.byref(S.Rect(0, head, L.W, foot - head)))
        {"star": self.star, "menu": self.sheet}.get(
            self.view, self.lists)(L, st, accent, side, head, W)
        S.clip_rect(ren, None)
        self.header(L, st, accent, side, W, head)
        if media:
            self.player(L, media, accent, side, foot, W)

    def header(self, L, st, accent, side, W, head):
        S, ren, u = self.S, self.ren, self.u
        b, y = int(9.5 * u), int(2.6 * u)
        x = side - int(1.8 * u)
        self.icon("←", x, y, b, "back", bool(st.get("back")) or
                  len(st["tabs"]) > 1)
        self.icon("→", x + b, y, b, "forward", bool(st.get("forward")))
        self.icon("×" if st.get("loading") else "↻", x + 2 * b, y, b, "reload")
        # on the right: search, favourites, new tab, home and the menu
        mx = side + W + int(1.8 * u) - b
        self.bars(mx, y, b, accent)
        self.house(mx - b, y, b)
        self.icon("+", mx - 2 * b, y, b, "new", px=0.62)
        if self.view == "star":
            S.rounded(ren, SOFT, mx - 3 * b, y, b, b, b // 2)
        self.icon("★" if st.get("saved") else "☆", mx - 3 * b, y, b, "star")
        self.magnifier(mx - 4 * b, y, b, accent)
        self.counter(st, accent, x + 3 * b, y, mx - 4 * b - x - 3 * b, b)

    def magnifier(self, x, y, b, accent):
        S, ren, u = self.S, self.ren, self.u
        if self.hit(x, y, b, b, "address"):
            S.rounded(ren, SOFT, x, y, b, b, b // 2)
        k, t = int(3.0 * u), max(3, int(0.5 * u))
        cx, cy = x + b // 2 - int(2.0 * u), y + b // 2 - int(2.0 * u)
        S.outline(ren, S.WHITE + (255,), cx, cy, k, k, k // 2, t)
        for i in range(int(1.4 * u)):
            S.fill(ren, S.WHITE, cx + int(k * 0.80) + i, cy + int(k * 0.80) + i,
                   t, t)

    def counter(self, st, accent, x, y, w, h):
        """Quietly, between the buttons: what was blocked on this page."""
        S, u = self.S, self.u
        found = st.get("search")
        if st.get("message"):
            s = self.cut(st["message"], "Medium", 2.9 * u, w)
            self.text(s, "Medium", 2.9 * u, S.mix(accent, S.WHITE, 0.6), x, y,
                      h, w, "center")
            return
        if self.hit(x, y, w, h, "menu"):         # a tap shows the totals
            S.rounded(self.ren, SOFT, x, y, w, h, h // 2)
        # the start page has nothing of its own to count: all so far
        got = (st.get("total") if st.get("start") else st.get("blocked")) or {}
        cells = []
        for key in ("ads", "trackers", "dangerous", "results"):
            n = int(got.get(key) or 0)
            if key == "results" and found:
                n = int(found["removed"])
            cells.append((key, short(n), n))
        k, px, near = int(3.0 * u), 2.7 * u, int(0.9 * u)
        widths = [k + near + self.txt.width(t, "SemiBold", int(px))
                  for _, t, _ in cells]
        gap = min(int(3.2 * u), max(int(u), (w - sum(widths)) // 4))
        cx = x + (w - sum(widths) - 3 * gap) // 2
        for (key, t, n), cw in zip(cells, widths):
            hot = n and key in ("dangerous", "results")
            col = WARN if hot else (205, 210, 222) if n else (120, 125, 138)
            self.sign(key, col, cx, y + (h - k) // 2, k)
            self.text(t, "SemiBold", px, col, cx + k + near, y, h)
            cx += cw + gap

    def sign(self, key, col, x, y, k):
        """The small pictures of the counters, k pixels high."""
        S, ren = self.S, self.ren
        t = max(2, k // 11)
        if key == "ads":                         # a small AD plate
            h = int(k * 0.74)
            S.outline(ren, col + (255,), x, y + (k - h) // 2, k, h,
                      int(k * 0.2), t)
            self.text("AD", "Bold", k * 0.42, col, x, y, k, k, "center")
        elif key == "trackers":                  # an eye
            a, b, cx, cy = k / 2, k * 0.33, x + k // 2, y + k // 2
            last = 0
            for i in range(k + 1):
                d = (i - a) / a
                e = int(b * (1 - d * d))
                tall = max(t, abs(e - last) + 1)
                S.fill(ren, col, x + i, cy - e, 1, tall)
                S.fill(ren, col, x + i, cy + e - tall + 1, 1, tall)
                last = e
            r = int(k * 0.15)
            S.rounded(ren, col + (255,), cx - r, cy - r, 2 * r, 2 * r, r)
        elif key == "dangerous":                 # a warning sign
            for i in range(int(k * 0.86)):
                w = max(2, int(i * 1.12))
                S.fill(ren, col, x + (k - w) // 2, y + int(k * 0.06) + i, w, 1)
            w = max(2, k // 9)
            S.fill(ren, (0, 0, 0), x + (k - w) // 2, y + int(k * 0.38), w,
                   int(k * 0.26))
            S.fill(ren, (0, 0, 0), x + (k - w) // 2, y + int(k * 0.72), w, w)
        else:                                    # search results
            r = int(k * 0.68)
            S.outline(ren, col + (255,), x + t, y + t, r, r, r // 2, t)
            for i in range(int(k * 0.3)):
                S.fill(ren, col, x + t + int(r * 0.82) + i,
                       y + t + int(r * 0.82) + i, t, t)

    def house(self, x, y, b):
        S, ren, u = self.S, self.ren, self.u
        if self.hit(x, y, b, b, "home"):
            S.rounded(ren, SOFT, x, y, b, b, b // 2)
        cx, cy, k = x + b // 2, y + b // 2, int(4.4 * u)
        S.triangle(ren, S.WHITE, cx, cy - int(k * 0.24), k, True)
        for dx, w, h in ((-0.34, 0.24, 0.5), (0.10, 0.24, 0.5),
                         (-0.34, 0.68, 0.2)):
            S.fill(ren, S.WHITE, cx + int(dx * k), cy, int(w * k), int(h * k))

    def bars(self, x, y, b, accent):
        S, ren, u = self.S, self.ren, self.u
        if self.hit(x, y, b, b, "menu") or (self.view == "menu"):
            S.rounded(ren, SOFT, x, y, b, b, b // 2)
        w, h = int(3.8 * u), max(3, int(0.5 * u))
        for i in (-1, 0, 1):
            S.rounded(ren, (accent if (self.view == "menu") else S.WHITE) + (255,),
                      x + (b - w) // 2, y + b // 2 + int(i * 1.25 * u) - h // 2,
                      w, h, h // 2)

    def tiles(self, L, st, side, y, head, W):
        """The sites from the start page; returns where they end."""
        S, ren, u = self.S, self.ren, self.u
        gap = int(1.5 * u)
        w, h = (W - 3 * gap) // 4, int(15 * u)
        sites = st.get("sites") or []
        for i, t in enumerate(sites):
            x, ty = side + i % 4 * (w + gap), y + i // 4 * (h + gap)
            if ty > L.H or ty + h < head:
                continue
            lit = self.hit(x, ty, w, h, "site", t["id"], True)
            col = S.hex_rgb(t["colour"])
            S.rounded(ren, S.mix(col, S.WHITE, 0.3 if lit else 0) + (255,),
                      x, ty, w, h, int(2.0 * u))
            pad = int(2.2 * u)
            px = 3.5 * u                         # long names a little smaller
            while px > 2.6 * u and self.txt.width(
                    t["title"], "SemiBold", int(px)) > w - 2 * pad:
                px -= 0.2 * u
            self.text(self.cut(t["title"], "SemiBold", px, w - 2 * pad),
                      "SemiBold", px, S.WHITE, x + pad, ty + h - int(7 * u),
                      5.5 * u)
        return y + (len(sites) + 3) // 4 * (h + gap) + gap

    def star(self, L, st, accent, side, head, W):
        """Favourites, and the button that adds or removes this page."""
        S, ren, u = self.S, self.ren, self.u
        gap, h, r = int(1.5 * u), int(12.5 * u), int(2.0 * u)
        y0 = y = head - int(self.sc.off)
        line = int(8 * u)
        self.heading("Favourites", side, y, line)
        if st.get("url") and not st.get("start"):
            s = "★  Remove this page" if st.get("saved") else "☆  Add this page"
            bw = int(36 * u)
            lit = self.hit(side + W - bw, y, bw, line, "save", None, True)
            self.text(s, "SemiBold", 3.6 * u, accent if lit else S.WHITE,
                      side + W - bw, y, line, bw, "right")
        y += line
        marks = st.get("bookmarks") or []
        if not marks:
            self.text("Nothing here yet. Open a page, then tap ☆ and Add this "
                      "page.", "Medium", 3.3 * u, DIM, side, y, 7 * u, W)
            y += int(8 * u)
        w = (W - gap) // 2
        for i, t in enumerate(marks):
            x, ty = side + i % 2 * (w + gap), y + i // 2 * (h + gap)
            if ty > L.H or ty + h < head:
                continue
            self.card(x, ty, w, h, r, "open", "forget", t["id"],
                      t["title"] or t["host"], t["host"], accent)
        y += (len(marks) + 1) // 2 * (h + gap) + gap
        self.high = y - y0

    def card(self, x, y, w, h, r, what, away, value, title, sub, accent,
             on=False):
        """A tab or favourite: two lines, and an x to take it away."""
        S, ren, u = self.S, self.ren, self.u
        lit = self.hit(x, y, w, h, what, value, True)
        S.rounded(ren, (255, 255, 255, 60 if lit else 44 if on else 20),
                  x, y, w, h, r)
        if on:
            S.outline(ren, accent + (255,), x, y, w, h, r,
                      max(2, int(0.35 * u)))
        cw = int(9 * u)
        tw = w - cw - int(3 * u)
        px, small, tx = 3.5 * u, 2.8 * u, x + int(2.6 * u)
        self.text(self.cut(title, "SemiBold", px, tw), "SemiBold", px,
                  S.WHITE, tx, y + 1.6 * u, 5 * u)
        self.text(self.cut(sub, "Medium", small, tw), "Medium", small, DIM,
                  tx, y + 6.4 * u, 4.5 * u)
        lit = self.hit(x + w - cw, y, cw, h, away, value, True)
        self.text("×", "SemiBold", 5 * u, accent if lit else S.WHITE,
                  x + w - cw, y, h, cw, "center", 200)

    def sheet(self, L, st, accent, side, head, W):
        """The menu: what was blocked so far, and the way out."""
        S, ren, u = self.S, self.ren, self.u
        self.high = 0                            # nothing to scroll
        y, line = head + int(0.5 * u), int(8 * u)
        self.heading("Blocked so far", side, y, line)
        y += line + int(0.5 * u)
        sums, gap = st.get("total") or {}, int(1.5 * u)
        w, h = (W - 3 * gap) // 4, int(20 * u)
        for i, (key, name) in enumerate((("ads", "Ads"),
                                         ("trackers", "Trackers"),
                                         ("dangerous", "Dangerous sites"),
                                         ("results", "Search results"))):
            tx = side + i * (w + gap)
            S.rounded(ren, (255, 255, 255, 20), tx, y, w, h, int(2 * u))
            col = WARN if i > 1 and sums.get(key) else S.WHITE
            k = int(4.2 * u)
            self.sign(key, col, tx + (w - k) // 2, int(y + 1.8 * u), k)
            self.text("{:,}".format(int(sums.get(key) or 0)), "SemiBold",
                      5.0 * u, col, tx, y + 6.6 * u, 6.6 * u, w, "center")
            self.text(name, "Medium", 2.8 * u, DIM, tx, y + 13.6 * u, 4.5 * u,
                      w, "center")
        y += h + int(3.5 * u)
        h = int(11 * u)
        lit = self.hit(side, y, W, h, "quit")
        S.rounded(ren, (255, 255, 255, 60 if lit else 20), side, y, W, h,
                  int(2 * u))
        self.text("Exit Space Rabbit", "SemiBold", 3.7 * u, S.WHITE, side, y, h, W,
                  "center")

    def heading(self, s, x, y, h):
        self.text(s, "SemiBold", 3.6 * self.u, DIM, x, y, h)

    def lists(self, L, st, accent, side, head, W):
        u = self.u
        y0 = y = head - int(self.sc.off)
        tabs = st["tabs"]
        if st.get("videos") is not None or st.get("start"):
            if len(tabs) > 1:
                y = self.chips(L, tabs, accent, side, y, head, W)
            if st.get("start"):
                y = self.tiles(L, st, side, y, head, W)
                y = self.buttons(side, y, W, self.area[1] - head - (y - y0))
            else:
                y = self.videos(L, st, accent, side, y, head, W)
        else:
            gap, h = int(1.5 * u), int(12.5 * u)
            w = (W - gap) // 2
            for i, t in enumerate(tabs):
                x, ty = side + i % 2 * (w + gap), y + i // 2 * (h + gap)
                if ty > L.H or ty + h < head:
                    continue
                self.card(x, ty, w, h, int(2 * u), "tab", "close", t["id"],
                          t["title"], "Loading…" if t.get("loading") else
                          t["host"] or "Start page", accent, t.get("on"))
            y += (len(tabs) + 1) // 2 * (h + gap)
        self.high = y - y0

    def chips(self, L, tabs, accent, side, y, head, W):
        """Small tabs, three in a row, where the room is needed."""
        S, ren, u = self.S, self.ren, self.u
        gap, h = int(1.2 * u), int(8 * u)
        w = (W - 2 * gap) // 3
        for i, t in enumerate(tabs):
            x, ty = side + i % 3 * (w + gap), y + i // 3 * (h + gap)
            if ty > L.H or ty + h < head:
                continue
            on = t.get("on")
            lit = self.hit(x, ty, w, h, "tab", t["id"], True)
            S.rounded(ren, (255, 255, 255, 60 if lit else 44 if on else 20),
                      x, ty, w, h, h // 2)
            if on:
                S.outline(ren, accent + (255,), x, ty, w, h, h // 2,
                          max(2, int(0.3 * u)))
            cw = int(7 * u)
            self.text(self.cut(t["title"], "Medium", 2.9 * u,
                               w - cw - int(3 * u)), "Medium", 2.9 * u,
                      S.WHITE, x + int(2.8 * u), ty, h)
            lit = self.hit(x + w - cw, ty, cw, h, "close", t["id"], True)
            self.text("×", "SemiBold", 4.2 * u, accent if lit else S.WHITE,
                      x + w - cw, ty, h, cw, "center", 200)
        return y + (len(tabs) + 2) // 3 * (h + gap) + int(0.8 * u)

    BUTTONS = (("Left stick", "Pointer"), ("Right stick", "Scroll"),
               ("A", "Click"), ("B", "Back"), ("X", "Search"),
               ("Y", "New tab"), ("L1  R1", "Switch tab"), ("L2", "Close tab"),
               ("R2", "Forward"), ("Start", "Start page"),
               ("Select", "Reload"), ("L3  R3", "Zoom"))

    def buttons(self, side, y, W, room):
        """What the gamepad does, in the middle of the room under the tiles."""
        u, h, px = self.u, int(5.4 * self.u), 2.8 * self.u
        near, gap = int(2.4 * u), int(7 * u)
        cols = []                                # (keys' width, whole width)
        for c in range(3):
            some = self.BUTTONS[c::3]
            kw = max(self.txt.width(k, "SemiBold", int(px)) for k, _ in some)
            dw = max(self.txt.width(d, "Medium", int(px)) for _, d in some)
            cols.append((kw, kw + near + dw))
        x = side + (W - sum(w for _, w in cols) - 2 * gap) // 2
        y += max(int(1.5 * u), (room - 4 * h) // 2)
        for c, (kw, w) in enumerate(cols):
            for i, (key, does) in enumerate(self.BUTTONS[c::3]):
                self.text(key, "SemiBold", px, self.S.WHITE, x, y + i * h, h,
                          kw, "right")
                self.text(does, "Medium", px, DIM, x + kw + near, y + i * h, h)
            x += w + gap
        return y + 4 * h

    def videos(self, L, st, accent, side, y, head, W):
        """YouTube: what to play next, and a search."""
        S, ren, u = self.S, self.ren, self.u
        url, vids = st.get("url", ""), st["videos"]
        gap, line = int(1.5 * u), int(8 * u)
        self.heading("Play next" if "/watch" in url else "Results"
                     if "/results" in url else "Videos", side, y, line)
        s = "Search YouTube"
        bw = self.txt.width(s, "SemiBold", int(3.2 * u)) + int(6 * u)
        lit = self.hit(side + W - bw, y, bw, line, "find", None, True)
        S.rounded(ren, (178, 38, 30, 255) if not lit else (225, 70, 60, 255),
                  side + W - bw, y + int(0.6 * u), bw, line - int(1.2 * u),
                  line // 2)
        self.text(s, "SemiBold", 3.2 * u, S.WHITE, side + W - bw, y, line, bw,
                  "center")
        y += line + int(0.8 * u)
        if not vids:
            self.text("Looking for videos…", "Medium", 3.3 * u, DIM, side, y,
                      7 * u)
            return y + int(8 * u)
        return self.grid(L, vids, side, y, head, W)

    def grid(self, L, vids, side, y, head, W):
        """Videos, two in a row; returns where they end."""
        S, ren, u = self.S, self.ren, self.u
        gap = int(1.5 * u)
        w, h = (W - gap) // 2, int(13.5 * u)
        th = h - int(1.6 * u)
        tw = th * 16 // 9
        pics = self.pictures(ren, tw)
        for i, v in enumerate(vids):
            x, ty = side + i % 2 * (w + gap), y + i // 2 * (h + gap)
            if ty > L.H + 2 * h or ty + h < head:
                continue
            lit = self.hit(x, ty, w, h, "video", v["id"], True)
            S.rounded(ren, (255, 255, 255, 60 if lit else 18), x, ty, w, h,
                      int(1.6 * u))
            px, py = x + int(0.8 * u), ty + int(0.8 * u)
            pic = v.get("picture")
            if pic:
                pics.want(pic)
            tex = pics.get(pic) if pic else None
            if tex:
                S.render_copy(ren, tex[0], None, S.ctypes.byref(S.Rect(
                    px, py + (th - tex[2]) // 2, tex[1], tex[2])))
            else:
                S.rounded(ren, (255, 255, 255, 22), px, py, tw, th,
                          int(0.8 * u))
            if v.get("length"):
                lw = self.txt.width(v["length"], "SemiBold", int(2.3 * u)) + \
                    int(1.4 * u)
                lx, ly = px + tw - lw - int(0.5 * u), py + th - int(4.1 * u)
                S.rounded(ren, (0, 0, 0, 215), lx, ly, lw, int(3.6 * u),
                          int(0.7 * u))
                self.text(v["length"], "SemiBold", 2.3 * u, S.WHITE, lx, ly,
                          3.6 * u, lw, "center")
            tx = px + tw + int(1.6 * u)
            room, fs = x + w - tx - int(1.2 * u), int(2.9 * u)
            ly = ty + int(1.1 * u)
            for s in S.wrap(self.txt, v["title"], "SemiBold", fs, room, 2):
                self.txt.draw(s, "SemiBold", fs, S.WHITE, tx, ly, room)
                ly += int(fs * 1.28)
            self.text(self.cut(v.get("from", ""), "Medium", 2.5 * u, room),
                      "Medium", 2.5 * u, DIM, tx, ty + h - int(4.6 * u),
                      3.8 * u)
        return y + (len(vids) + 1) // 2 * (h + gap)

    def player(self, L, m, accent, side, y, W):
        S, ren, u = self.S, self.ren, self.u
        S.fill(ren, (255, 255, 255, 40), 0, y, L.W, max(1, int(0.15 * u)))
        n = int(m.get("length") or 0)
        t = int(m.get("time") or 0)
        if self.drag is not None:
            t = self.drag
        elif self.sought[0] is not None:
            t = self.sought[0]
        t = min(t, n) if n else t
        px = 3.3 * u
        right = "%s / %s" % (clock(t), clock(n)) if n else "Live"
        rw = self.txt.width(right, "Medium", int(px))
        self.text(right, "Medium", px, DIM, side + W - rw, y + 1.2 * u, 5 * u)
        self.text(self.cut(m.get("title", ""), "SemiBold", px,
                           W - rw - int(3 * u)), "SemiBold", px, S.WHITE, side,
                  y + 1.2 * u, 5 * u)
        if n:
            pad, by, bh = int(2 * u), int(y + 10 * u), max(4, int(0.9 * u))
            self.hits.append((S.Rect(side - pad, int(y + 6.5 * u), W + 2 * pad,
                                     int(7 * u)), "bar", None, False))
            S.rounded(ren, (255, 255, 255, 60), side, by, W, bh, bh // 2)
            done = int(W * t / n)
            S.rounded(ren, accent + (255,), side, by, max(done, bh), bh, bh // 2)
            k = int((3.6 if self.drag is not None else 2.6) * u)
            S.rounded(ren, S.WHITE + (255,), side + done - k // 2,
                      by + bh // 2 - k // 2, k, k, k // 2)
        b, by = int(11 * u), int(y + 14.6 * u)
        cx = L.W // 2
        lit = self.hit(cx - b // 2, by, b, b, "play")
        S.rounded(ren, (accent if lit else S.WHITE) + (255,), cx - b // 2, by,
                  b, b, b // 2)
        k = int(4 * u)
        if m.get("paused"):                       # a triangle to the right
            for i in range(k):
                g = int((k * 1.15) * (1 - i / k))
                S.fill(ren, S.INK, cx - int(k * 0.38) + i, by + b // 2 - g // 2,
                       1, max(1, g))
        else:
            for dx in (-0.45, 0.15):
                S.fill(ren, S.INK, cx + int(dx * k), by + b // 2 - k // 2,
                       int(0.3 * k), k)
        if n:
            for s, d, bx in (("−10 s", -10, cx - int(2.3 * b)),
                             ("+10 s", 10, cx + int(1.0 * b))):
                bw = int(1.3 * b)
                if self.hit(bx, by, bw, b, "skip", d):
                    S.rounded(ren, SOFT, bx, by, bw, b, b // 2)
                self.text(s, "SemiBold", 3.8 * u, S.WHITE, bx, by, b, bw,
                          "center")
