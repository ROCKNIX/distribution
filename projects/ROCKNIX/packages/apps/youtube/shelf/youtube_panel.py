# SPDX-License-Identifier: GPL-2.0-or-later
"""The controls of the YouTube app on the bottom screen, drawn by duo-shelf.

They share their drawing with the Space Rabbit browser's (browser_panel.py).
The app writes what to show to /run/duo-ui/youtube (JSON); taps go back
through the /run/duo-ui/youtube-keys FIFO: "video <id>", "section <number>",
"find", "home", "return", "play", "seek <seconds>".
/run/duo-ui/youtube-panel (our pid) tells the app that this exists."""
import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
for name in ("youtube_panel_base.py", "browser_panel.py"):
    if os.path.exists(os.path.join(HERE, name)):
        break
spec = importlib.util.spec_from_file_location("youtube_panel_base",
                                              os.path.join(HERE, name))
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
SOFT, DIM = base.SOFT, base.DIM
RED, LIT = (178, 38, 30, 255), (225, 70, 60, 255)
NAMES = {"watch": "Play next", "search": "Results", "browse": "Videos"}


class YouTubePanel(base.BrowserPanel):
    NAME = "youtube"

    def __init__(self, shelf):
        super().__init__(shelf)
        self.place = None

    def poll(self):
        super().poll()
        st = self.state or {}
        vids = st.get("videos") or [{}]
        place = (st.get("view"), vids[0].get("id"))
        if place != self.place:                 # another list: from its top
            self.place = place
            if not self.sc.down:
                self.sc.reset()

    def header(self, L, st, accent, side, W, head):
        S, ren, u = self.S, self.ren, self.u
        b, y = int(9.5 * u), int(2.6 * u)
        x = side - int(1.8 * u)
        self.icon("←", x, y, b, "return")
        self.house(x + b, y, b)
        s, px, h = "Search YouTube", 3.2 * u, int(7.6 * u)
        w = self.txt.width(s, "SemiBold", int(px)) + int(12 * u)
        bx, by = side + W - w, y + (b - h) // 2
        lit = self.hit(bx, by - int(0.8 * u), w, h + int(1.6 * u), "find")
        S.rounded(ren, LIT if lit else RED, bx, by, w, h, h // 2)
        k, t = int(2.4 * u), max(3, int(0.45 * u))   # a magnifier
        cx, cy = bx + int(3.2 * u), by + h // 2 - int(1.6 * u)
        S.outline(ren, S.WHITE + (255,), cx, cy, k, k, k // 2, t)
        for i in range(int(1.1 * u)):
            S.fill(ren, S.WHITE, cx + int(k * 0.8) + i, cy + int(k * 0.8) + i,
                   t, t)
        self.text(s, "SemiBold", px, S.WHITE, bx + int(8 * u), by, h)
        left = x + 2 * b + int(1.5 * u)
        self.text(self.cut(NAMES.get(st.get("view"), ""), "SemiBold", 3.6 * u,
                           bx - left), "SemiBold", 3.6 * u, DIM, left, y, b)

    def lists(self, L, st, accent, side, head, W):
        u = self.u
        y0 = y = head - int(self.sc.off)
        if st.get("view") == "browse" and st.get("sections"):
            y = self.sections(st["sections"], side, y, W)
        vids = st.get("videos") or []
        if vids:
            y = self.grid(L, vids, side, y, head, W)
        else:
            s = ("Search with the button above, or type on the keyboard."
                 if st.get("view") == "search" else "Looking for videos…")
            self.text(s, "Medium", 3.3 * u, DIM, side, y, 7 * u)
            y += int(8 * u)
        self.high = y - y0

    def sections(self, names, side, y, W):
        """Home, Subscriptions, …: as wide as their names, on one line."""
        S, u = self.S, self.u
        gap, h, px = int(1.2 * u), int(8 * u), 2.9 * u
        x = side
        for i, s in enumerate(names):
            w = self.txt.width(s, "Medium", int(px)) + int(6 * u)
            if x + w > side + W:
                break
            lit = self.hit(x, y, w, h, "section", i, True)
            S.rounded(self.ren, (255, 255, 255, 60 if lit else 24), x, y, w, h,
                      h // 2)
            self.text(s, "Medium", px, S.WHITE, x, y, h, w, "center")
            x += w + gap
        return y + h + int(1.6 * u)
