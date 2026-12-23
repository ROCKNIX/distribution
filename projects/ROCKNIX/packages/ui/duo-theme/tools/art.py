"""Original illustrations for the Duo theme (drawn with Pillow).

Generic hardware only - a cartridge, a disc, a handheld, an arcade
cabinet, a home computer and so on - never a real product's design,
plus a night scene (stars, moon, hills) behind everything.
"""
import math
import random

from PIL import Image, ImageDraw, ImageFilter

S = 2          # supersampling factor
N = 1000       # icon canvas (before supersampling)

# which picture each system gets
KINDS = {
    "cart": ["nes", "famicom", "snes", "sfc", "n64", "megadrive", "genesis",
             "sega32x", "mastersystem", "sg-1000", "atari2600", "atari5200",
             "atari7800", "colecovision", "intellivision", "odyssey2",
             "jaguar", "pcengine", "tg16", "supergrafx", "neogeo", "fds",
             "virtualboy", "vectrex", "pokemini", "switch"],
    "handheld": ["gb", "gbc", "gba", "gamegear", "lynx", "ngp", "ngpc",
                 "wonderswan", "wonderswancolor", "psp", "psvita"],
    "dual": ["nds", "3ds"],
    "disc": ["psx", "ps2", "ps3", "segacd", "saturn", "dreamcast",
             "pcenginecd", "pcfx", "neogeocd", "3do", "gamecube", "gc",
             "wii", "wiiu", "amigacd32"],
    "arcade": ["arcade", "mame", "fbneo", "cps1", "cps2", "cps3", "naomi",
               "atomiswave", "daphne"],
    "computer": ["c64", "amiga", "amiga500", "amiga1200", "msx", "msx2",
                 "zxspectrum", "amstradcpc", "x68000", "pc98", "dos", "pc",
                 "atari800", "atarist", "scummvm"],
    "tiny": ["pico-8", "pico8", "tic-80", "easyrpg", "openbor"],
    "ports": ["ports", "doom"],
    "tools": ["tools"],
    "star": ["favorites"],
    "clock": ["recent"],
    "stack": ["collections", "all"],
    "play": ["mplayer", "moonlight"],
    "photo": ["imageviewer"],
}
KIND_OF = {s: k for k, names in KINDS.items() for s in names}


def kind_of(system):
    return KIND_OF.get(system, "cart")


# ---------------------------------------------------------------- utils


def mix(a, b, f):
    return tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3))


def shade(c, f):
    """f>0 lighter, f<0 darker."""
    return mix(c, (255, 255, 255), f) if f > 0 else mix(c, (0, 0, 0), -f)


class Pen:
    """ImageDraw in 0..1000 units on a supersampled canvas."""

    def __init__(self):
        self.img = Image.new("RGBA", (N * S, N * S), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def _b(self, box):
        return [v * S for v in box]

    def rect(self, box, fill, r=0, outline=None, width=0):
        self.d.rounded_rectangle(self._b(box), radius=r * S, fill=fill,
                                 outline=outline, width=width * S)

    def oval(self, box, fill, outline=None, width=0):
        self.d.ellipse(self._b(box), fill=fill, outline=outline,
                       width=width * S)

    def poly(self, pts, fill):
        self.d.polygon([(x * S, y * S) for x, y in pts], fill=fill)

    def line(self, pts, fill, width):
        self.d.line([(x * S, y * S) for x, y in pts], fill=fill,
                    width=width * S, joint="curve")

    def done(self):
        return self.img.resize((N, N), Image.LANCZOS)


def dpad(p, cx, cy, s, col):
    p.rect((cx - s, cy - s / 3, cx + s, cy + s / 3), col, r=s / 8)
    p.rect((cx - s / 3, cy - s, cx + s / 3, cy + s), col, r=s / 8)


def buttons(p, cx, cy, s, cols):
    pts = [(cx + s, cy - s * 0.35), (cx - s * 0.1, cy + s * 0.45)]
    for (x, y), c in zip(pts, cols):
        p.oval((x - s * 0.42, y - s * 0.42, x + s * 0.42, y + s * 0.42), c)


def screen(p, box, top, glow=True):
    x0, y0, x1, y1 = box
    p.rect(box, (14, 16, 26), r=14)
    inner = (x0 + 18, y0 + 18, x1 - 18, y1 - 18)
    p.rect(inner, shade(top, -0.35), r=8)
    w, h = inner[2] - inner[0], inner[3] - inner[1]
    # a tiny generic scene on the screen: sky, sun, ground blocks
    p.rect((inner[0], inner[1] + h * 0.70, inner[2], inner[3]),
           shade(top, 0.15), r=8)
    p.oval((inner[0] + w * 0.66, inner[1] + h * 0.14,
            inner[0] + w * 0.86, inner[1] + h * 0.14 + w * 0.20),
           (255, 236, 160))
    bw = w / 9
    for k, hh in enumerate((0.18, 0.30, 0.22, 0.38, 0.26)):
        bx = inner[0] + w * 0.06 + k * bw * 1.15
        p.rect((bx, inner[1] + h * (0.70 - hh), bx + bw,
                inner[1] + h * 0.70), shade(top, 0.45))
    if glow:  # glass shine
        p.poly([(x0 + 26, y0 + 26), (x0 + (x1 - x0) * 0.45, y0 + 26),
                (x0 + (x1 - x0) * 0.2, y1 - 26), (x0 + 26, y1 - 26)],
               (255, 255, 255, 26))


# ------------------------------------------------------------ pictures


def draw_cart(top):
    p = Pen()
    body, dark = (206, 210, 222), (150, 154, 170)
    p.rect((180, 120, 820, 900), dark, r=60)
    p.rect((180, 100, 820, 870), body, r=60)
    # grip ridges
    for k in range(5):
        y = 140 + k * 26
        p.rect((300, y, 700, y + 12), shade(body, -0.12), r=6)
    # label
    p.rect((240, 300, 760, 780), shade(top, -0.15), r=26)
    p.rect((240, 300, 760, 760), top, r=26)
    p.rect((280, 340, 720, 560), shade(top, 0.35), r=16)
    p.oval((540, 380, 680, 520), (255, 236, 160))          # sun
    p.poly([(280, 560), (420, 420), (520, 520), (600, 460),
            (720, 560)], shade(top, -0.25))                 # hills
    for k in range(3):
        p.rect((290, 600 + k * 46, 720 - k * 120, 626 + k * 46),
               (255, 255, 255, 200 - k * 50), r=12)
    # contacts
    p.rect((300, 870, 700, 910), (70, 74, 90), r=8)
    for k in range(12):
        x = 316 + k * 32
        p.rect((x, 878, x + 18, 906), (220, 190, 90), r=3)
    return p.done()


def draw_handheld(top):
    p = Pen()
    body = shade(top, 0.55)
    p.rect((40, 290, 960, 760), shade(body, -0.25), r=150)
    p.rect((40, 270, 960, 740), body, r=150)
    screen(p, (290, 320, 710, 690), top)
    dpad(p, 165, 470, 60, (40, 44, 58))
    p.oval((125, 580, 205, 660), shade(body, -0.3))       # stick
    p.oval((140, 595, 190, 645), shade(body, -0.5))
    for (x, y) in ((835, 410), (895, 470), (835, 530), (775, 470)):
        p.oval((x - 34, y - 34, x + 34, y + 34), shade(top, -0.3))
    p.rect((760, 610, 830, 630), (60, 64, 80), r=10)
    p.rect((850, 610, 920, 630), (60, 64, 80), r=10)
    p.rect((90, 240, 300, 290), shade(body, -0.2), r=20)  # shoulders
    p.rect((700, 240, 910, 290), shade(body, -0.2), r=20)
    return p.done()


def draw_dual(top):
    p = Pen()
    body = shade(top, 0.6)
    # top half (lid)
    p.rect((160, 60, 840, 470), shade(body, -0.2), r=50)
    p.rect((160, 40, 840, 450), body, r=50)
    screen(p, (260, 90, 740, 400), top)
    # hinge
    p.rect((180, 450, 820, 500), shade(body, -0.35), r=20)
    # bottom half
    p.rect((160, 500, 840, 960), shade(body, -0.2), r=50)
    p.rect((160, 500, 840, 935), body, r=50)
    screen(p, (330, 540, 670, 800), top, glow=False)
    dpad(p, 245, 650, 50, (40, 44, 58))
    buttons(p, 745, 640, 58, (shade(top, -0.2), shade(top, -0.35)))
    return p.done()


def draw_disc(top):
    p = Pen()
    cx = cy = 500
    p.oval((70, 90, 930, 950), (0, 0, 0, 70))
    p.oval((70, 70, 930, 930), (214, 218, 230))
    # rainbow sheen rings
    for k, a in enumerate(range(0, 360, 30)):
        col = shade(top, 0.25 + 0.5 * (0.5 + 0.5 * math.sin(math.radians(a))))
        p.d.pieslice([(70 * S, 70 * S), (930 * S, 930 * S)], a, a + 30,
                     fill=col + (255,))
    # rings
    for r, a in ((430, 0), (300, 50), (220, 0)):
        p.oval((cx - r, cy - r, cx + r, cy + r), None,
               outline=(255, 255, 255, 120), width=6)
    # shine wedges
    p.d.pieslice([(70 * S, 70 * S), (930 * S, 930 * S)], 200, 230,
                 fill=(255, 255, 255, 110))
    p.d.pieslice([(70 * S, 70 * S), (930 * S, 930 * S)], 20, 40,
                 fill=(255, 255, 255, 70))
    # hub
    p.oval((cx - 150, cy - 150, cx + 150, cy + 150), (236, 238, 245))
    p.oval((cx - 110, cy - 110, cx + 110, cy + 110), shade(top, 0.4))
    p.oval((cx - 55, cy - 55, cx + 55, cy + 55), (0, 0, 0, 0))
    img = p.done()
    # punch the centre hole
    hole = Image.new("L", img.size, 0)
    ImageDraw.Draw(hole).ellipse((cx - 50, cy - 50, cx + 50, cy + 50),
                                 fill=255)
    a = img.getchannel("A")
    a.paste(0, mask=hole)
    img.putalpha(a)
    return img


def draw_arcade(top):
    p = Pen()
    side, front = shade(top, -0.35), top
    # side panel
    p.poly([(250, 40), (420, 40), (420, 960), (250, 960), (250, 520),
            (200, 470), (200, 300), (250, 250)], side)
    # front
    p.rect((420, 40, 800, 960), front, r=10)
    p.rect((420, 40, 800, 190), (255, 236, 160), r=10)       # marquee
    for k in range(5):
        p.oval((450 + k * 70, 90, 500 + k * 70, 140), shade(top, -0.2))
    screen(p, (450, 220, 770, 480), top)
    # control panel
    p.poly([(400, 520), (820, 520), (860, 620), (380, 620)],
           shade(top, -0.2))
    p.line([(500, 570), (500, 520)], (40, 40, 50), 14)
    p.oval((475, 495, 525, 545), (230, 60, 60))
    for k, c in enumerate(((250, 210, 70), (70, 170, 240),
                           (90, 220, 120))):
        p.oval((600 + k * 60, 550, 640 + k * 60, 590), c)
    # coin door
    p.rect((540, 720, 680, 900), shade(top, -0.3), r=12)
    for k in range(2):
        p.rect((570 + k * 50, 760, 590 + k * 50, 810), (255, 200, 80),
               r=4)
    return p.done()


def draw_computer(top):
    p = Pen()
    beige, dark = (226, 220, 204), (170, 164, 150)
    # monitor
    p.rect((200, 60, 800, 560), dark, r=40)
    p.rect((200, 40, 800, 540), beige, r=40)
    p.rect((260, 90, 740, 470), (14, 16, 26), r=20)
    p.rect((280, 110, 720, 450), shade(top, -0.55), r=10)
    for k, w in enumerate((300, 380, 220, 340, 160)):       # text lines
        p.rect((310, 140 + k * 55, 310 + w, 168 + k * 55),
               shade(top, 0.3), r=4)
    p.rect((310 + 170, 140 + 4 * 55, 340 + 170, 168 + 4 * 55),
           (255, 255, 255))                                 # cursor
    p.rect((440, 540, 560, 610), dark)
    # keyboard
    p.poly([(120, 700), (880, 700), (940, 900), (60, 900)], dark)
    p.poly([(120, 680), (880, 680), (930, 870), (70, 870)], beige)
    for row in range(4):
        y = 705 + row * 40
        inset = 40 - row * 10
        n = 14
        x0, x1 = 120 + inset, 880 - inset
        kw = (x1 - x0) / n
        for k in range(n):
            p.rect((x0 + k * kw + 4, y, x0 + (k + 1) * kw - 4, y + 30),
                   shade(beige, -0.18) if (k + row) % 5 else top, r=5)
    p.rect((300, 870 - 34, 700, 870 - 8), shade(beige, -0.18), r=5)
    return p.done()


def draw_tiny(top):
    """A pixel-art moon rabbit for fantasy consoles / homebrew."""
    p = Pen()
    art = ["..X......X..",
           ".XPX....XPX.",
           ".XPX....XPX.",
           ".XPX....XPX.",
           ".XXXXXXXXXX.",
           "XXXXXXXXXXXX",
           "XXOWXXXXOWXX",
           "XXOOXXXXOOXX",
           "XXXXXPPXXXXX",
           "XXXXXXXXXXXX",
           ".XXXXXXXXXX.",
           "..XX....XX.."]
    cell = 70
    ox, oy = 500 - 6 * cell, 80
    for r, line in enumerate(art):
        for c, ch in enumerate(line):
            if ch == ".":
                continue
            col = {"X": (240, 240, 246), "O": (20, 20, 30),
                   "W": (255, 255, 255), "P": shade(top, 0.35)}[ch]
            p.rect((ox + c * cell, oy + r * cell, ox + (c + 1) * cell,
                    oy + (r + 1) * cell), col)
    return p.done()


def draw_ports(top):
    p = Pen()
    # a gamepad
    body = shade(top, 0.5)
    p.oval((120, 330, 460, 820), shade(body, -0.25))
    p.oval((540, 330, 880, 820), shade(body, -0.25))
    p.rect((220, 300, 780, 620), shade(body, -0.25), r=150)
    p.oval((120, 300, 460, 790), body)
    p.oval((540, 300, 880, 790), body)
    p.rect((220, 280, 780, 600), body, r=150)
    dpad(p, 300, 460, 70, (40, 44, 58))
    for (x, y), c in zip(((700, 380), (780, 460), (700, 540), (620, 460)),
                         (shade(top, -0.3),) * 4):
        p.oval((x - 38, y - 38, x + 38, y + 38), c)
    p.oval((380, 560, 470, 650), (50, 54, 68))
    p.oval((530, 560, 620, 650), (50, 54, 68))
    return p.done()


def draw_tools(top):
    p = Pen()
    col = shade(top, 0.55)
    cx = cy = 430
    # gear
    for k in range(10):
        a = math.radians(k * 36)
        pts = []
        for da, rr in ((-9, 300), (-6, 370), (6, 370), (9, 300)):
            b = a + math.radians(da)
            pts.append((cx + rr * math.cos(b), cy + rr * math.sin(b)))
        p.poly(pts, col)
    p.oval((cx - 305, cy - 305, cx + 305, cy + 305), col)
    p.oval((cx - 130, cy - 130, cx + 130, cy + 130), (0, 0, 0, 0))
    img = p.done()
    hole = Image.new("L", img.size, 0)
    ImageDraw.Draw(hole).ellipse((cx - 130, cy - 130, cx + 130, cy + 130),
                                 fill=255)
    a = img.getchannel("A")
    a.paste(0, mask=hole)
    img.putalpha(a)
    # wrench on top
    w = Pen()
    w.line([(560, 880), (860, 580)], (236, 238, 245), 90)
    w.oval((780, 420, 980, 620), (236, 238, 245))
    w.poly([(860, 440), (960, 400), (990, 470), (900, 520)], (0, 0, 0, 0))
    img.alpha_composite(w.done())
    return img


def draw_star(top):
    p = Pen()
    pts = []
    for k in range(10):
        r = 440 if k % 2 == 0 else 190
        a = math.radians(-90 + k * 36)
        pts.append((500 + r * math.cos(a), 520 + r * math.sin(a)))
    p.poly([(x, y + 25) for x, y in pts], shade(top, -0.4))
    p.poly(pts, (255, 214, 90))
    p.poly(pts[:3] + [(500, 520)], (255, 232, 150))
    return p.done()


def draw_clock(top):
    p = Pen()
    p.oval((80, 100, 920, 940), shade(top, -0.4))
    p.oval((80, 80, 920, 920), (236, 238, 245))
    p.oval((130, 130, 870, 870), shade(top, 0.75))
    for k in range(12):
        a = math.radians(k * 30)
        r0, r1 = (300, 350) if k % 3 else (270, 350)
        p.line([(500 + r0 * math.cos(a), 500 + r0 * math.sin(a)),
                (500 + r1 * math.cos(a), 500 + r1 * math.sin(a))],
               (40, 44, 58), 16 if k % 3 else 26)
    p.line([(500, 500), (500, 260)], (40, 44, 58), 34)
    p.line([(500, 500), (680, 590)], (40, 44, 58), 26)
    p.oval((470, 470, 530, 530), top)
    return p.done()


def draw_stack(top):
    p = Pen()
    for k in range(3):
        o = (2 - k) * 70
        c = shade(top, 0.2 + k * 0.2)
        p.rect((180 + o, 120 + o, 780 + o, 720 + o), shade(c, -0.3), r=40)
        p.rect((180 + o, 100 + o, 780 + o, 700 + o), c, r=40)
    p.rect((240, 160, 720, 520), shade(top, -0.3), r=20)
    p.oval((560, 200, 680, 320), (255, 236, 160))
    p.poly([(240, 520), (400, 330), (520, 450), (600, 380), (720, 520)],
           shade(top, 0.4))
    return p.done()


def draw_play(top):
    p = Pen()
    p.rect((100, 160, 900, 760), shade(top, -0.4), r=60)
    p.rect((100, 140, 900, 740), (236, 238, 245), r=60)
    p.rect((150, 190, 850, 690), shade(top, -0.2), r=30)
    p.poly([(430, 300), (430, 580), (650, 440)], (255, 255, 255))
    p.rect((380, 790, 620, 830), (236, 238, 245), r=20)
    return p.done()


def draw_photo(top):
    p = Pen()
    p.rect((140, 200, 900, 800), (0, 0, 0, 70), r=20)
    p.rect((120, 170, 880, 770), (245, 245, 250), r=20)
    p.rect((170, 220, 830, 640), shade(top, 0.3), r=8)
    p.oval((620, 260, 760, 400), (255, 236, 160))
    p.poly([(170, 640), (380, 400), (520, 540), (640, 450), (830, 640)],
           shade(top, -0.25))
    return p.done()


DRAW = {"cart": draw_cart, "handheld": draw_handheld, "dual": draw_dual,
        "disc": draw_disc, "arcade": draw_arcade,
        "computer": draw_computer, "tiny": draw_tiny,
        "ports": draw_ports, "tools": draw_tools, "star": draw_star,
        "clock": draw_clock, "stack": draw_stack, "play": draw_play,
        "photo": draw_photo}


def illustration(system, top):
    return DRAW[kind_of(system)](top)


# ---------------------------------------------------------------- scene


def scene(size, top, bot, seed, moon=True):
    """Stars, a moon and two rows of hills, on transparency."""
    W, H = size
    rnd = random.Random(seed)
    img = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # stars
    for _ in range(int(W * H / 2600)):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H * 0.62)
        r = rnd.choice((0.8, 1.0, 1.2, 1.6, 2.2))
        a = rnd.randint(60, 200)
        d.ellipse(((x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S),
                  fill=(255, 255, 255, a))
    # a few twinkle crosses
    for _ in range(6):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H * 0.5)
        s = rnd.uniform(4, 8)
        d.line(((x - s) * S, y * S, (x + s) * S, y * S),
               fill=(255, 255, 255, 170), width=S)
        d.line((x * S, (y - s) * S, x * S, (y + s) * S),
               fill=(255, 255, 255, 170), width=S)
    # crescent moon, top left
    mx, my, mr = W * 0.12, H * 0.20, H * 0.075
    if moon:
        d.ellipse(((mx - mr) * S, (my - mr) * S, (mx + mr) * S,
                   (my + mr) * S), fill=(255, 244, 214, 235))
        d.ellipse(((mx - mr * 0.55) * S, (my - mr * 1.1) * S,
                   (mx + mr * 1.35) * S, (my + mr * 0.8) * S),
                  fill=(0, 0, 0, 0))
    # hills: far and near
    for layer, (base, amp, col) in enumerate((
            (0.80, 0.07, shade(bot, 0.18) + (255,)),
            (0.90, 0.05, shade(bot, -0.25) + (255,)))):
        pts = [(0, H * S)]
        ph = rnd.uniform(0, 6.28)
        for k in range(0, W + 8, 8):
            y = H * base - H * amp * (0.6 * math.sin(k / W * 7 + ph) +
                                      0.4 * math.sin(k / W * 17 + ph * 2))
            pts.append((k * S, y * S))
        pts.append((W * S, H * S))
        d.polygon(pts, fill=col)
        if layer == 0:  # little pine trees on the far hills
            for _ in range(14):
                tx = rnd.uniform(0, W)
                ty = H * base - H * amp * (
                    0.6 * math.sin(tx / W * 7 + ph) +
                    0.4 * math.sin(tx / W * 17 + ph * 2))
                th = rnd.uniform(10, 22)
                d.polygon([((tx - th * 0.35) * S, (ty + 2) * S),
                           (tx * S, (ty - th) * S),
                           ((tx + th * 0.35) * S, (ty + 2) * S)],
                          fill=col)
    return img.resize((W, H), Image.LANCZOS)


def place(canvas, art, box, angle=0.0, alpha=1.0, shadow=True):
    """Pastes an illustration fitted into box, tilted, with a shadow."""
    x, y, w, h = box
    a = art.resize((int(w), int(h)), Image.LANCZOS)
    if angle:
        a = a.rotate(angle, resample=Image.BICUBIC, expand=True)
    if alpha < 1:
        a.putalpha(a.getchannel("A").point(lambda v: int(v * alpha)))
    px = int(x + (w - a.width) / 2)
    py = int(y + (h - a.height) / 2)
    if shadow:
        sh = Image.new("RGBA", a.size, (0, 0, 0, 0))
        sh.putalpha(a.getchannel("A").point(lambda v: int(v * 0.45)))
        sh = sh.filter(ImageFilter.GaussianBlur(max(2, w * 0.03)))
        canvas.alpha_composite(sh, (px + int(w * 0.03), py + int(h * 0.05)))
    canvas.alpha_composite(a, (px, py))
