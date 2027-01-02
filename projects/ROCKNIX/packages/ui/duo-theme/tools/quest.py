"""Duo Quest: a fairy-tale adventure theme. Tiles are torn parchment cards
with a gold-ringed medallion (the icon, a compass rose, or - put in on
the Duo - the console's logo) and the name in ink below; the backdrop is
an old map by candlelight. All drawn here; nothing copied.

Run:  python3 tools/quest.py   (writes es-theme-duo-quest/)"""
import math
import os
import random
import shutil
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import duo_kit as K          # noqa: E402

THEME = os.path.join(K.PKG, "es-theme-duo-quest")
FONT = os.path.join(THEME, "fonts", "Cardo-Bold.ttf")
W, H, SS = 260, 340, 2
PARCH = (232, 214, 170)
INK = (66, 42, 22)
GOLD_HI, GOLD_LO = (238, 200, 108), (150, 104, 40)


def noise(w, h, scale, rnd, octaves=3):
    """Smooth noise 0..1, as a float array h x w."""
    out = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        sw, sh = max(2, int(w / scale) + 2), max(2, int(h / scale) + 2)
        a = rnd.random((sh, sw)).astype(np.float32)
        im = Image.fromarray((a * 255).astype(np.uint8)).resize(
            (w, h), Image.BICUBIC)
        out += np.asarray(im, np.float32) / 255 * amp
        tot += amp
        amp *= 0.5
        scale /= 2.0
    return out / tot


def parchment(w, h, seed, base=PARCH):
    rnd = np.random.default_rng(seed)
    n = noise(w, h, w / 3.0, rnd)
    a = np.empty((h, w, 3), np.float32)
    for k in range(3):
        a[..., k] = base[k] * (0.86 + 0.24 * n)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def torn_mask(w, h, inset, radius, seed):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((inset, inset, w - inset, h - inset),
                                        radius, fill=255)
    m = m.filter(ImageFilter.GaussianBlur(inset * 0.5))
    rnd = np.random.default_rng(seed)
    n = noise(w, h, w / 14.0, rnd, 2)
    a = np.asarray(m, np.float32) / 255 + (n - 0.5) * 0.55
    return Image.fromarray(((a > 0.5) * 255).astype(np.uint8))


def gold(size, cx, cy, r):
    """A gold fill lit from the top left."""
    g = Image.new("RGB", size, GOLD_LO)
    lit = Image.new("L", size, 0)
    ImageDraw.Draw(lit).ellipse((cx - r * 1.3, cy - r * 1.5, cx + r * 0.6,
                                 cy + r * 0.4), fill=255)
    lit = lit.filter(ImageFilter.GaussianBlur(r * 0.5))
    return Image.composite(Image.new("RGB", size, GOLD_HI), g, lit)


def fit_font(text, maxw, start):
    s = start
    while s > 10:
        f = ImageFont.truetype(FONT, s)
        if f.getlength(text) <= maxw:
            return f
        s -= 2
    return ImageFont.truetype(FONT, s)


def compass(d, cx, cy, r, col_a, col_b):
    for k in range(8):
        a = -math.pi / 2 + k * math.pi / 4
        rr = r if k % 2 == 0 else r * 0.55
        w = r * 0.16
        tip = (cx + rr * math.cos(a), cy + rr * math.sin(a))
        l = (cx + w * math.cos(a - math.pi / 2), cy + w * math.sin(a - math.pi / 2))
        rgt = (cx + w * math.cos(a + math.pi / 2), cy + w * math.sin(a + math.pi / 2))
        d.polygon((tip, l, (cx, cy)), fill=col_a)
        d.polygon((tip, rgt, (cx, cy)), fill=col_b)


def tile(label, top, bot, icon=None, seed=0, logo=False):
    w, h = W * SS, H * SS
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    mask = torn_mask(w, h, int(w * 0.035), int(w * 0.05), seed)
    paper = parchment(w, h, seed)
    # the edges burnt a little darker
    inner = mask.filter(ImageFilter.GaussianBlur(w * 0.05))
    edge = ImageChops.subtract(mask, inner).point(lambda v: min(255, v * 2))
    paper = Image.composite(Image.new("RGB", (w, h), (150, 102, 52)), paper,
                            edge.point(lambda v: int(v * 0.8)))
    d = ImageDraw.Draw(paper)
    # a double ink border
    for k, a in ((0.075, 150), (0.092, 90)):
        i = int(w * k)
        ov = Image.new("L", (w, h), 0)
        ImageDraw.Draw(ov).rounded_rectangle((i, i, w - i, h - i),
                                             int(w * 0.04), outline=255,
                                             width=max(2, SS))
        paper = Image.composite(Image.new("RGB", (w, h), INK), paper,
                                ov.point(lambda v, a=a: v * a // 255))
    # the medallion
    cx, cy, R = w / 2, h * 0.40, w * 0.34
    ring = Image.new("L", (w, h), 0)
    ImageDraw.Draw(ring).ellipse((cx - R, cy - R, cx + R, cy + R), fill=255)
    sh = ring.filter(ImageFilter.GaussianBlur(w * 0.02))
    off = Image.new("L", (w, h), 0)
    off.paste(sh, (0, int(w * 0.012)))
    paper = Image.composite(Image.new("RGB", (w, h), (90, 60, 30)), paper,
                            off.point(lambda v: int(v * 0.6)))
    paper.paste(gold((w, h), cx, cy, R), (0, 0), ring)
    d = ImageDraw.Draw(paper)
    lw = max(2, SS)
    d.ellipse((cx - R, cy - R, cx + R, cy + R), outline=INK, width=lw)
    for k in range(24):                     # beads round the ring
        a = k * math.pi / 12
        x, y = cx + R * 0.925 * math.cos(a), cy + R * 0.925 * math.sin(a)
        br = R * 0.035
        d.ellipse((x - br, y - br, x + br, y + br), fill=(250, 224, 150))
    r2 = R * 0.85
    disc = Image.new("L", (w, h), 0)
    ImageDraw.Draw(disc).ellipse((cx - r2, cy - r2, cx + r2, cy + r2), fill=255)
    deep = K.vivid(top, 0.26, 0.45)
    light = K.vivid(top, 0.45, 0.5)
    glow = Image.new("L", (w, h), 0)
    ImageDraw.Draw(glow).ellipse((cx - r2 * 0.9, cy - r2 * 1.0, cx + r2 * 0.7,
                                  cy + r2 * 0.5), fill=255)
    glow = glow.filter(ImageFilter.GaussianBlur(r2 * 0.45))
    paper.paste(Image.composite(Image.new("RGB", (w, h), light),
                                Image.new("RGB", (w, h), deep), glow),
                (0, 0), disc)
    d = ImageDraw.Draw(paper)
    d.ellipse((cx - r2, cy - r2, cx + r2, cy + r2), outline=INK, width=lw)
    if icon:
        m = K.icon_mask(icon, cx, cy, r2 * 0.62, (w, h))
        outl = m.filter(ImageFilter.MaxFilter(2 * SS + 1))
        paper.paste(Image.new("RGB", (w, h), INK), (0, 0), outl)
        paper.paste(gold((w, h), cx, cy, r2 * 0.62), (0, 0), m)
    elif not logo:
        compass(d, cx, cy, r2 * 0.7, mix_a(top), (196, 150, 70))
        d.ellipse((cx - r2 * 0.09, cy - r2 * 0.09, cx + r2 * 0.09,
                   cy + r2 * 0.09), fill=(250, 226, 160), outline=INK)
    # the name in ink, a small flourish under it
    text = K.title(label) if label else ""
    if text:
        f = fit_font(text, w * 0.78, int(w * 0.125))
        ty = h * 0.80
        d.text((cx, ty), text, font=f, fill=INK, anchor="mm")
        fy = ty + f.size * 0.62
        d.line((cx - w * 0.2, fy, cx - w * 0.04, fy), fill=INK, width=lw)
        d.line((cx + w * 0.04, fy, cx + w * 0.2, fy), fill=INK, width=lw)
        q = w * 0.018
        d.polygon(((cx, fy - q), (cx + q, fy), (cx, fy + q), (cx - q, fy)),
                  fill=(170, 120, 50))
    img.paste(paper, (0, 0), mask)
    return img.resize((W, H), Image.LANCZOS)


def mix_a(top):
    return K.mix(GOLD_HI, K.vivid(top, 0.7, 0.4), 0.25)


# ------------------------------------------------------------ the map

def map_art(w, h, seed, dark=0.5):
    rnd = np.random.default_rng(seed)
    pr = random.Random(seed)
    paper = parchment(w, h, seed, (226, 204, 156))
    n = noise(w, h, w / 3.2, rnd, 4)
    land = n > 0.50
    landm = Image.fromarray((land * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(2)).point(lambda v: 255 if v > 127 else 0)
    sea = Image.composite(paper, Image.eval(paper, lambda v: int(v * 0.88)),
                          landm)
    sea = Image.composite(sea, Image.blend(sea, Image.new("RGB", (w, h),
                                                          (120, 150, 150)), 0.18),
                          landm)
    img = sea
    d = ImageDraw.Draw(img)
    # ripple lines along the coast, fading out to sea
    m = landm
    for k in range(5):
        m = m.filter(ImageFilter.MaxFilter(13))
        edge = ImageChops.subtract(m, m.filter(ImageFilter.MinFilter(3)))
        img = Image.composite(Image.new("RGB", (w, h), INK), img,
                              edge.point(lambda v, k=k: int(v * (0.45 - k * 0.08))))
    coast = ImageChops.subtract(landm, landm.filter(ImageFilter.MinFilter(5)))
    img = Image.composite(Image.new("RGB", (w, h), INK), img,
                          coast.point(lambda v: int(v * 0.85)))
    d = ImageDraw.Draw(img)
    la = np.asarray(landm)
    # mountains where the land is highest, forests lower down
    for _ in range(900):
        x, y = pr.randrange(20, w - 20), pr.randrange(20, h - 20)
        if la[y, x] == 0:
            continue
        v = n[y, x]
        if v > 0.62 and pr.random() < 0.5:
            s = pr.uniform(18, 34) * w / 1920
            d.polygon(((x - s, y + s * 0.6), (x, y - s), (x + s, y + s * 0.6)),
                      fill=(214, 190, 140), outline=INK)
            for t in range(4):
                xx = x + s * (0.15 + t * 0.18)
                d.line((xx, y - s * (0.7 - t * 0.2), xx - s * 0.12,
                        y + s * 0.6), fill=INK, width=1)
        elif 0.52 < v < 0.6 and pr.random() < 0.6:
            s = pr.uniform(6, 10) * w / 1920
            d.ellipse((x - s, y - s * 1.6, x + s, y + s * 0.2),
                      fill=(150, 150, 90), outline=INK)
            d.line((x, y + s * 0.2, x, y + s), fill=INK, width=1)
    # a dotted trail across the land
    pts = []
    x, y = w * 0.1, h * pr.uniform(0.3, 0.7)
    while x < w * 0.92:
        pts.append((x, y))
        x += w * 0.012
        y += pr.uniform(-1, 1) * h * 0.012
        y = min(max(y, h * 0.15), h * 0.85)
    for i in range(0, len(pts) - 1, 2):
        d.line((pts[i], pts[i + 1]), fill=(150, 40, 30), width=max(2, w // 640))
    # a compass rose in a corner
    cx, cy, r = w * 0.88, h * 0.78, h * 0.13
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=INK, width=2)
    d.ellipse((cx - r * 0.8, cy - r * 0.8, cx + r * 0.8, cy + r * 0.8),
              outline=INK, width=1)
    compass(d, cx, cy, r * 0.95, (196, 150, 70), (120, 80, 36))
    # by candlelight: darker, warm, black at the edges
    a = np.asarray(img, np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    v = ((xx - w / 2) / (w * 0.62)) ** 2 + ((yy - h * 0.5) / (h * 0.62)) ** 2
    lightv = np.clip(1.05 - v * 0.75, 0.12, 1.0) * dark
    a = a * lightv[..., None]
    a[..., 0] *= 1.06
    a[..., 2] *= 0.9
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def scene(path):
    map_art(1920, 1080, 11, dark=0.62).save(path, quality=88)


def shelf(path):
    map_art(1280, 960, 23, dark=0.5).save(path, quality=88)


def main():
    os.makedirs(os.path.join(THEME, "fonts"), exist_ok=True)
    K.make_all(THEME, "quest.tar.gz", tile,
               extras=[("scene.jpg", scene), ("shelf.jpg", shelf)])
    K.write_theme(
        THEME, NAME="Duo Quest", TOOL="quest.py",
        ABOUT="a fairy-tale adventure: parchment cards with gold medallions\n"
              "               on an old map by candlelight.",
        FONTS="Cardo (SIL Open Font License, fonts/OFL-Cardo.txt)",
        BG="120b06", LINE="e0b45055", ACCENT="e8b84a", TEXT="f3e6c4",
        DIM="c8b48cff", FONT_BOLD="Cardo-Bold.ttf", FONT_SEMI="Cardo-Bold.ttf",
        FONT_MEDIUM="Cardo-Regular.ttf", FONT_REGULAR="Cardo-Regular.ttf",
        SCENE="scene.jpg", SCENE_ABOUT="an old map by candlelight",
        BAND="00000030", LOGO_SIZE="0.135 0.40", LOGO_SCALE="1.12",
        LOGO_COUNT="6", CACHE="duo-quest", NAME_SIZE="0.056",
        LIST_SELECTOR="e8b84a33", MENU_BG="2a1d12", MENU_FOOTER="f3e6c477",
        MENU_TEXT="f3e6c4cc", MENU_SEP="f3e6c41a", MENU_SELECTED="fff6dc",
        MENU_SELECTOR="e8b84a44", MENU_SMALL="f3e6c488", MENU_TITLE="f3e6c4",
        MENU_GROUP="e8b84a", UPPER="false", CLOCK_SIZE="0.036",
        NAME_GLOW="",
        BATT_SIZE="0.032")


if __name__ == "__main__":
    main()
