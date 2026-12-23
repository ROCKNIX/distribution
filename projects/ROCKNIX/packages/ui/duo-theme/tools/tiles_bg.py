"""Duo Tiles' per-system backgrounds: a dark scene in the system's own
colours, with a motif for its kind of machine:

  handheld   an LCD's dot matrix lit by a glowing screen
  arcade     a neon grid floor running to a striped sun
  computer   bright retro stripes across a CRT with scanlines
  disc       the rings of a huge spinning disc catching the light
  modern     slow aurora ribbons
  console    floating pixel blocks, near ones blurred (depth of field)
  collection soft bokeh lights

All drawn here (numpy + OpenCV), nothing copied. The middle stays calm so
the tile row and the drawer's list read well on top of it."""
import math, random, zlib
import numpy as np
import cv2

W, H = 1280, 720

FAMILY = {}
for _k in ("3ds gameandwatch gamegear gb gba gbah gbav gbc gbch gbh ggh gp32 "
           "lynx atarilynx megaduck ngp ngpc nds ndsiware pokemini psp "
           "pspminis psvita supervision virtualboy wonderswan "
           "wonderswancolor arduboy").split():
    FAMILY[_k] = "handheld"
for _k in ("arcade mame fbneo cps1 cps2 cps3 neogeo naomi atomiswave daphne "
           "model3 stv triforce auto-verticalarcade auto-lightgun "
           "vectrex").split():
    FAMILY[_k] = "arcade"
for _k in ("amiga amiga1200 amiga500 amstradcpc atari800 atarist bbcmicro bk "
           "c128 c16 c64 dos pc pc88 pc98 pet macintosh msx msx2 vic20 x1 "
           "x68000 zx81 zxspectrum moto scummvm zmachine chip-8 pico-8 pico8 "
           "tic-80 tic80 wasm4 uzebox j2me palm easyrpg openbor doom "
           "idtech").split():
    FAMILY[_k] = "computer"
for _k in ("3do amigacd32 cdi dreamcast gamecube gc megacd segacd neogeocd "
           "pce-cd pcenginecd tg-cd pcfx ps2 psx saturn wii wiiware n64dd "
           "xbox").split():
    FAMILY[_k] = "disc"
for _k in "switch wiiu ps3 steam windows heroic moonlight ios vircon32".split():
    FAMILY[_k] = "modern"
for _k in ("_default all collections favorites recent music mplayer tools "
           "imageviewer ports").split():
    FAMILY[_k] = "collection"


def family(name):
    if name.startswith("auto-") and name not in FAMILY:
        return "collection"
    return FAMILY.get(name, "console")


def _f(c):
    return np.array(c, np.float32)


def _lit(c, t):
    """c towards white by t."""
    c = _f(c)
    return c + (255 - c) * t


def _vivid(c):
    """The colour with its brightness pushed up, hue kept: a light."""
    c = _f(c)
    m = max(c.max(), 1)
    return np.clip(c * (235.0 / m), 0, 255)


def _blur(a, s):
    """A wide gaussian, done at quarter size."""
    if s < 6:
        return cv2.GaussianBlur(a, (0, 0), s)
    h, w = a.shape[:2]
    small = cv2.resize(a, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), s / 4)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def _add(img, mask, col, k=1.0):
    """img += mask * col (mask 0..1, float)."""
    img += mask[..., None] * (_f(col) * k)


def _grid():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    return x, y


def _base(top, bot):
    """A deep wash of the system's dark colour, lifted near the top."""
    x, y = _grid()
    deep = _f(bot) * 0.22 + 8
    img = np.empty((H, W, 3), np.float32)
    img[:] = deep
    glow = np.exp(-(((x - W * 0.5) / (W * 0.62)) ** 2 +
                    ((y + H * 0.15) / (H * 0.75)) ** 2))
    _add(img, glow, _vivid(top), 0.20)
    return img


def handheld(img, top, bot, rnd):
    x, y = _grid()
    # the screen's glow, a soft rounded rectangle up and to one side
    cx = W * rnd.uniform(0.35, 0.65)
    cy = H * 0.42
    sw, sh = W * 0.34, H * 0.36
    dx = np.maximum(np.abs(x - cx) - sw / 2, 0)
    dy = np.maximum(np.abs(y - cy) - sh / 2, 0)
    d = np.sqrt(dx * dx + dy * dy)
    screen = np.exp(-(d / (H * 0.16)) ** 2)
    _add(img, screen, _vivid(top), 0.28)
    # dot matrix over everything, its dots lit by that glow
    p = 9
    gx, gy = (x % p) - p / 2 + 0.5, (y % p) - p / 2 + 0.5
    dot = np.clip(3.4 - np.sqrt(gx * gx + gy * gy), 0, 1)
    light = 0.10 + 0.9 * screen
    _add(img, dot * light, _lit(top, 0.3), 0.30)
    # a diagonal sheen like glass over an LCD
    band = np.exp(-(((x * 0.55 + y) - (W * 0.55)) / (H * 0.22)) ** 2)
    _add(img, band, (255, 255, 255), 0.05)


def arcade(img, top, bot, rnd):
    x, y = _grid()
    hz = H * 0.58                       # the horizon
    neon = _vivid(top)
    neon2 = _vivid(bot) * 0.6 + _f((255, 60, 170)) * 0.4
    # stars in the sky
    sky = np.zeros((H, W), np.float32)
    for _ in range(160):
        sx, sy = rnd.uniform(0, W), rnd.uniform(0, hz * 0.95)
        cv2.circle(sky, (int(sx), int(sy)), 1, rnd.uniform(0.3, 1.0), -1,
                   cv2.LINE_AA)
    _add(img, sky, (255, 255, 255), 0.55)
    # the sun: a disc cut by thinning stripes, glowing
    cx, cy, r = W * 0.5, hz - H * 0.02, H * 0.27
    disc = np.clip(r - np.sqrt((x - cx) ** 2 + (y - cy) ** 2), 0, 1.5) / 1.5
    disc *= (y < hz)
    t = np.clip((y - (cy - r)) / (2 * r), 0, 1)
    gap = (np.sin((y - cy) / (H * 0.018) * math.pi) > (1.0 - 1.7 * t ** 1.4))
    disc = disc * ~(gap & (y > cy - r * 0.25))
    sun = _lit(neon, 0.15) * (1 - t[..., None]) + neon2 * t[..., None]
    img += disc[..., None] * (sun - img) * 0.85
    halo = _blur(disc.astype(np.float32), H * 0.08)
    _add(img, halo, neon, 0.45)
    # the floor: a perspective grid
    floor = np.zeros((H, W), np.float32)
    for i in range(-24, 25):
        x1 = W * 0.5 + i * W * 0.16
        cv2.line(floor, (int(W * 0.5 + i * 6), int(hz)), (int(x1), H),
                 1.0, 2, cv2.LINE_AA)
    k = 1.0
    while True:
        yy = hz + (H - hz) * (k ** 2.2) * 0.02
        if yy >= H:
            break
        cv2.line(floor, (0, int(yy)), (W, int(yy)), 1.0, 2, cv2.LINE_AA)
        k += 1
    floor *= (y > hz)
    fade = np.clip((y - hz) / (H - hz), 0, 1) ** 0.7
    fg = floor * (0.25 + 0.75 * fade)
    _add(img, _blur(fg, 4), neon2, 0.9)
    _add(img, fg, _lit(neon2, 0.4), 0.7)
    # the horizon line, bright
    hl = np.exp(-((y - hz) / 3.0) ** 2)
    _add(img, hl, _lit(neon, 0.5), 0.8)
    _add(img, _blur(hl, 14), neon, 0.6)


def computer(img, top, bot, rnd):
    x, y = _grid()
    # four retro stripes sweeping across, in shades of the colour
    base = _vivid(top)
    cols = [_lit(base, 0.35), base, base * 0.75 + _f(bot) * 0.25,
            _vivid(bot) * 0.8]
    ang = math.radians(rnd.choice((-28, -22, 22, 28)))
    u = (x - W * 0.5) * math.sin(ang) + (y - H * 0.62) * math.cos(ang)
    width = H * 0.05
    start = rnd.uniform(-0.15, 0.15) * H
    for i, c in enumerate(cols):
        a = start + i * width * 1.15
        m = np.clip(np.minimum(u - a, a + width - u), 0, 1.5) / 1.5
        _add(img, m, c, 0.38)
        _add(img, _blur(m, H * 0.05), c, 0.18)
    # blocky "pixels" scattered along the left, like a screen of text
    blk = np.zeros((H, W), np.float32)
    cell = 14
    for _ in range(140):
        bx = int(rnd.uniform(0.03, 0.30) * W / cell) * cell
        by = int(rnd.uniform(0.15, 0.85) * H / cell) * cell
        n = rnd.randint(1, 6)
        blk[by:by + cell - 3, bx:bx + n * cell - 3] = rnd.uniform(0.3, 1)
    _add(img, blk, _lit(top, 0.4), 0.10)
    # scanlines and a slight curve-darkened edge, like a CRT
    scan = 0.82 + 0.18 * (np.sin(y * math.pi / 2.0) ** 2)
    img *= scan[..., None]
    edge = ((x - W / 2) / (W * 0.6)) ** 4 + ((y - H / 2) / (H * 0.6)) ** 4
    img *= np.clip(1 - edge * 0.9, 0.25, 1)[..., None]


def disc(img, top, bot, rnd):
    x, y = _grid()
    cx = W * rnd.choice((0.86, 0.14))
    cy = H * 0.62
    R = H * 0.95
    r = np.sqrt((x - cx) ** 2 + (y - cy) ** 2)
    a = np.arctan2(y - cy, x - cx)
    inside = np.clip(R - r, 0, 2) / 2 * np.clip(r - R * 0.14, 0, 2) / 2
    # rings of data, fine and faint
    rings = 0.5 + 0.5 * np.sin(r / 2.2)
    # rainbow light where it catches the sweep
    sweep = np.cos(2 * (a - rnd.uniform(0, math.pi))) ** 16
    hue = ((r / R) * 1.7 + a / math.pi) % 1.0
    hsv = np.stack([hue * 180, np.full_like(hue, 150), np.full_like(hue, 255)],
                   -1).astype(np.uint8)
    rainbow = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB).astype(np.float32)
    tint = _vivid(top)
    surface = (rainbow * 0.45 + tint * 0.55)
    lit = inside * (0.12 + 0.55 * sweep) * (0.6 + 0.4 * rings)
    img += lit[..., None] * (surface * 0.55)
    _add(img, inside * 0.06, tint)
    # the hub and the outer rim, thin bright lines
    for rr, k in ((R, 0.5), (R * 0.14, 0.6), (R * 0.33, 0.25)):
        ln = np.exp(-((r - rr) / 2.0) ** 2)
        _add(img, ln, _lit(tint, 0.4), k)
    # a glint
    gl = np.exp(-(((x - (cx + R * 0.6 * math.cos(-2.3))) / 30) ** 2 +
                  ((y - (cy + R * 0.6 * math.sin(-2.3))) / 30) ** 2))
    _add(img, gl, (255, 255, 255), 0.25)


def modern(img, top, bot, rnd):
    x, y = _grid()
    c1, c2 = _vivid(top), _vivid(bot) * 0.7 + _vivid(top) * 0.3
    for i in range(3):
        ph = rnd.uniform(0, 6.28)
        amp = H * rnd.uniform(0.06, 0.12)
        mid = H * (0.30 + 0.22 * i) + rnd.uniform(-20, 20)
        curve = mid + amp * np.sin(x / W * math.pi * rnd.uniform(1.2, 2.2) + ph)
        d = y - curve
        thick = H * (0.05 + 0.03 * i)
        ribbon = np.exp(-(d / thick) ** 2) * (0.6 + 0.4 * np.sin(
            x / W * 7 + ph) ** 2)
        line = np.exp(-(d / 1.6) ** 2)
        c = c1 if i % 2 == 0 else c2
        _add(img, ribbon, c, 0.26)
        _add(img, line, _lit(c, 0.5), 0.35)
    # fine dust in the light
    dust = np.zeros((H, W), np.float32)
    for _ in range(220):
        cv2.circle(dust, (int(rnd.uniform(0, W)), int(rnd.uniform(0, H))),
                   1, rnd.uniform(0.2, 0.8), -1, cv2.LINE_AA)
    _add(img, dust, _lit(c1, 0.6), 0.35)


def console(img, top, bot, rnd):
    near = np.zeros((H, W), np.float32)
    mid = np.zeros((H, W), np.float32)
    far = np.zeros((H, W), np.float32)
    for layer, n, (lo, hi) in ((far, 60, (10, 26)), (mid, 26, (30, 60)),
                               (near, 9, (80, 150))):
        for _ in range(n):
            s = rnd.uniform(lo, hi)
            cx, cy = rnd.uniform(0, W), rnd.uniform(0, H)
            # keep the big ones away from the middle row
            if layer is near and abs(cy - H * 0.5) < H * 0.22:
                cy += H * 0.32 * (1 if cy > H * 0.5 else -1)
            ang = rnd.uniform(-25, 25)
            box = cv2.boxPoints(((cx, cy), (s, s), ang)).astype(np.int32)
            cv2.fillConvexPoly(layer, box, rnd.uniform(0.4, 1.0), cv2.LINE_AA)
    c1, c2 = _vivid(top), _lit(top, 0.4)
    _add(img, far, c1, 0.14)
    _add(img, _blur(mid, 2.5), c2, 0.18)
    _add(img, _blur(near, 14), c1, 0.20)
    # a soft light down from above
    x, y = _grid()
    beam = np.exp(-((x - W * 0.5) / (W * 0.35)) ** 2) * np.clip(
        1 - y / H, 0, 1) ** 1.5
    _add(img, beam, c2, 0.10)


def collection(img, top, bot, rnd):
    spots = np.zeros((H, W), np.float32)
    big = np.zeros((H, W), np.float32)
    for _ in range(70):
        r = rnd.uniform(4, 14)
        cv2.circle(spots, (int(rnd.uniform(0, W)), int(rnd.uniform(0, H))),
                   int(r), rnd.uniform(0.3, 1.0), -1, cv2.LINE_AA)
    for _ in range(14):
        r = rnd.uniform(50, 120)
        cv2.circle(big, (int(rnd.uniform(0, W)), int(rnd.uniform(0, H))),
                   int(r), rnd.uniform(0.4, 1.0), -1, cv2.LINE_AA)
    c = _vivid(top)
    _add(img, _blur(spots, 2), _lit(c, 0.4), 0.30)
    _add(img, _blur(big, 6), c, 0.16)


MOTIFS = dict(handheld=handheld, arcade=arcade, computer=computer, disc=disc,
              modern=modern, console=console, collection=collection)


def make(name, top, bot, path):
    rnd = random.Random(zlib.crc32(name.encode()))
    img = _base(top, bot)
    MOTIFS[family(name)](img, top, bot, rnd)
    # calm the middle a touch, darken the corners
    x, y = _grid()
    v = ((x - W / 2) / (W * 0.75)) ** 2 + ((y - H / 2) / (H * 0.8)) ** 2
    img *= np.clip(1.05 - v * 0.55, 0.35, 1)[..., None]
    # a little grain so it doesn't band when scaled
    img += np.random.default_rng(zlib.crc32(name.encode())).normal(
        0, 0.8, (H, W, 1)).astype(np.float32)
    out = np.clip(img, 0, 255).astype(np.uint8)
    cv2.imwrite(path, cv2.cvtColor(out, cv2.COLOR_RGB2BGR),
                [cv2.IMWRITE_JPEG_QUALITY, 84])
