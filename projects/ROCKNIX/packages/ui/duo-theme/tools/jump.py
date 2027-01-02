"""Duo Jump: a bright platformer theme. Tiles are chunky toy blocks in
each system's colour with a thick cartoon outline, a glossy top and
rivets; the icon (or, put in on the Duo, the console's logo) on the face
and the name in big outlined letters. The backdrop is a sunny sky with
puffy clouds over rolling polka-dot hills. All drawn here.

Run:  python3 tools/jump.py   (writes es-theme-duo-jump/)"""
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import duo_kit as K          # noqa: E402

THEME = os.path.join(K.PKG, "es-theme-duo-jump")
FONT = os.path.join(THEME, "fonts", "ArchivoBlack-Regular.ttf")
W = H = 300
SS = 2
OUTLINE = (30, 34, 58)


def fit_font(text, maxw, start):
    s = start
    while s > 10:
        f = ImageFont.truetype(FONT, s)
        if f.getlength(text) <= maxw:
            return f
        s -= 2
    return ImageFont.truetype(FONT, s)


def sparkle(d, cx, cy, r, fill, outline, lw):
    pts = []
    for k in range(8):
        a = -math.pi / 2 + k * math.pi / 4
        rr = r if k % 2 == 0 else r * 0.38
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=fill, outline=outline, width=lw)


def tile(label, top, bot, icon=None, seed=0, logo=False):
    w, h = W * SS, H * SS
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    face = K.vivid(top, 0.56, 0.72)
    dark = K.vivid(top, 0.32, 0.6)
    light = K.vivid(top, 0.74, 0.8)
    m = int(w * 0.05)
    r = int(w * 0.17)
    lw = int(w * 0.03)
    d = ImageDraw.Draw(img)
    # the block: a darker base under it for depth, then the face
    d.rounded_rectangle((m, m + w * 0.04, w - m, h - m), r, fill=dark + (255,),
                        outline=OUTLINE + (255,), width=lw)
    d.rounded_rectangle((m, m, w - m, h - m - w * 0.05), r, fill=face + (255,),
                        outline=OUTLINE + (255,), width=lw)
    # gloss across the top, a soft shade low down
    gl = Image.new("L", (w, h), 0)
    ImageDraw.Draw(gl).rounded_rectangle(
        (m + lw * 1.6, m + lw * 1.4, w - m - lw * 1.6, h * 0.36), r * 0.7,
        fill=255)
    gl = gl.filter(ImageFilter.GaussianBlur(w * 0.012))
    img.paste(Image.new("RGBA", (w, h), light + (255,)), (0, 0),
              gl.point(lambda v: int(v * 0.55)))
    d = ImageDraw.Draw(img)
    # rivets
    for x, y in ((0.17, 0.16), (0.83, 0.16), (0.17, 0.75), (0.83, 0.75)):
        rr = w * 0.03
        d.ellipse((w * x - rr, h * y - rr, w * x + rr, h * y + rr),
                  fill=light + (255,), outline=OUTLINE + (255,),
                  width=max(2, lw // 3))
    cx, cy = w / 2, h * 0.40
    if icon:
        ir = w * 0.20
        msk = K.icon_mask(icon, cx, cy, ir, (w, h))
        sh = Image.new("L", (w, h), 0)
        sh.paste(msk.filter(ImageFilter.MaxFilter(2 * lw + 1)),
                 (int(w * 0.012), int(w * 0.018)))
        img.paste(Image.new("RGBA", (w, h), (0, 0, 0, 90)), (0, 0), sh)
        img.paste(Image.new("RGBA", (w, h), OUTLINE + (255,)), (0, 0),
                  msk.filter(ImageFilter.MaxFilter(2 * (lw // 2) + 1)))
        img.paste(Image.new("RGBA", (w, h), (255, 255, 255, 255)), (0, 0), msk)
    elif not logo:
        sparkle(d, cx, cy, w * 0.17, (255, 255, 255, 255), OUTLINE + (255,),
                max(2, lw // 2))
    text = (label or "").upper()
    if text:
        f = fit_font(text, w * 0.74, int(w * 0.12))
        ty = h * 0.66 if len(text) < 14 else h * 0.665
        d.text((cx + w * 0.008, ty + w * 0.012), text, font=f,
               fill=(0, 0, 0, 90), anchor="mm",
               stroke_width=max(2, lw // 2), stroke_fill=(0, 0, 0, 90))
        d.text((cx, ty), text, font=f, fill=(255, 255, 255, 255), anchor="mm",
               stroke_width=max(2, lw // 2), stroke_fill=OUTLINE + (255,))
    return img.resize((W, H), Image.LANCZOS)


# ------------------------------------------------------------ the scene

def landscape(w, h, seed, tint=None):
    rnd = random.Random(seed)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    top, mid = np.array((86, 182, 255), np.float32), np.array((196, 238, 255), np.float32)
    t = (y / h)[..., None]
    sky = top * (1 - t) + mid * t
    img = Image.fromarray(sky.astype(np.uint8))
    d = ImageDraw.Draw(img)
    s = w / 1920
    lw = max(3, int(6 * s))
    # the sun, with soft rays
    sx, sy, sr = w * 0.84, h * 0.16, h * 0.08
    rays = Image.new("L", (w, h), 0)
    rd = ImageDraw.Draw(rays)
    for k in range(12):
        a = k * math.pi / 6
        rd.polygon(((sx, sy), (sx + h * 0.4 * math.cos(a - 0.08),
                               sy + h * 0.4 * math.sin(a - 0.08)),
                    (sx + h * 0.4 * math.cos(a + 0.08),
                     sy + h * 0.4 * math.sin(a + 0.08))), fill=60)
    rays = rays.filter(ImageFilter.GaussianBlur(h * 0.02))
    img = Image.composite(Image.new("RGB", (w, h), (255, 250, 210)), img, rays)
    d = ImageDraw.Draw(img)
    d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(255, 226, 90),
              outline=OUTLINE, width=lw)
    # puffy clouds
    for _ in range(6):
        cx, cy = rnd.uniform(0, w), rnd.uniform(h * 0.06, h * 0.32)
        cs = rnd.uniform(0.7, 1.2) * h * 0.05
        blobs = [(cx + dx * cs, cy + dy * cs, rr * cs) for dx, dy, rr in
                 ((-1.6, 0.3, 0.9), (-0.6, -0.3, 1.25), (0.7, -0.1, 1.05),
                  (1.7, 0.35, 0.8))]
        cm = Image.new("L", (w, h), 0)
        cd = ImageDraw.Draw(cm)
        for bx, by, br in blobs:
            cd.ellipse((bx - br, by - br, bx + br, by + br), fill=255)
        cd.rectangle((cx - 1.6 * cs, cy + 0.2 * cs, cx + 1.7 * cs,
                      cy + 1.1 * cs), fill=255)
        edge = cm.filter(ImageFilter.MaxFilter(2 * (lw // 2) + 1))
        img.paste(Image.new("RGB", (w, h), (120, 170, 220)), (0, 0), edge)
        img.paste(Image.new("RGB", (w, h), (255, 255, 255)), (0, 0), cm)
    # rolling hills, three layers, polka dots on each
    greens = [(150, 214, 96), (96, 186, 76), (62, 156, 66)]
    if tint:
        greens = [K.mix(g, K.vivid(tint, 0.5, 0.6), 0.25) for g in greens]
    for li, (g, base) in enumerate(zip(greens, (0.62, 0.72, 0.84))):
        hm = Image.new("L", (w, h), 0)
        hd = ImageDraw.Draw(hm)
        x = -rnd.uniform(0, w * 0.2)
        while x < w:
            hw = rnd.uniform(0.22, 0.4) * w * (1 - li * 0.15)
            hh = rnd.uniform(0.14, 0.24) * h
            hd.ellipse((x, h * base - hh, x + hw, h * base + hh * 1.4),
                       fill=255)
            x += hw * rnd.uniform(0.55, 0.8)
        hd.rectangle((0, h * base, w, h), fill=255)
        edge = hm.filter(ImageFilter.MaxFilter(2 * (lw // 2) + 1))
        img.paste(Image.new("RGB", (w, h), OUTLINE), (0, 0), edge)
        img.paste(Image.new("RGB", (w, h), g), (0, 0), hm)
        dots = Image.new("L", (w, h), 0)
        dd = ImageDraw.Draw(dots)
        for _ in range(int(60 * (li + 1))):
            px, py = rnd.uniform(0, w), rnd.uniform(h * (base - 0.2), h)
            pr = rnd.uniform(8, 16) * s
            dd.ellipse((px - pr, py - pr * 0.8, px + pr, py + pr * 0.8),
                       fill=255)
        dots = Image.fromarray(np.minimum(np.asarray(dots), np.asarray(hm)))
        img.paste(Image.new("RGB", (w, h), K.mix(g, (30, 80, 40), 0.25)),
                  (0, 0), dots)
    # a dirt strip along the bottom for the help line
    gy = h * 0.9
    d = ImageDraw.Draw(img)
    d.rectangle((0, gy, w, h), fill=(150, 98, 58), outline=OUTLINE, width=lw)
    d.rectangle((0, gy, w, gy + h * 0.022), fill=(96, 190, 70),
                outline=OUTLINE, width=lw)
    for k in range(int(w / (60 * s)) + 1):
        bx = k * 60 * s
        d.ellipse((bx + 14 * s, gy + h * 0.05, bx + 24 * s, gy + h * 0.06),
                  fill=(120, 76, 44))
    return img


def scene(path):
    landscape(1920, 1080, 4).save(path, quality=90)


def shelf(path):
    im = landscape(1280, 960, 9)
    im = Image.blend(im, Image.new("RGB", im.size, (20, 30, 60)), 0.35)
    im.save(path, quality=90)


def main():
    os.makedirs(os.path.join(THEME, "fonts"), exist_ok=True)
    K.make_all(THEME, "jump.tar.gz", tile, quantize=256,
               extras=[("scene.jpg", scene), ("shelf.jpg", shelf)])
    K.write_theme(
        THEME, NAME="Duo Jump", TOOL="jump.py",
        ABOUT="a bright platformer: chunky toy-block tiles over sunny\n"
              "               hills.",
        FONTS="Archivo Black and Fira Sans (SIL Open Font License,\n"
              "               fonts/OFL-ArchivoBlack.txt, fonts/OFL-FiraSans.txt)",
        BG="5ab0f0", LINE="1e223a33", ACCENT="ffffff", TEXT="1e223a",
        DIM="ffffffee", FONT_BOLD="ArchivoBlack-Regular.ttf",
        FONT_SEMI="FiraSans-Bold.ttf", FONT_MEDIUM="FiraSans-SemiBold.ttf",
        FONT_REGULAR="FiraSans-Medium.ttf",
        SCENE="scene.jpg", SCENE_ABOUT="a sunny sky over rolling hills",
        BAND="00000000", LOGO_SIZE="0.15 0.27", LOGO_SCALE="1.15",
        LOGO_COUNT="6", CACHE="duo-jump", NAME_SIZE="0.06",
        LIST_SELECTOR="ffcf3a66", MENU_BG="fffaf0", MENU_FOOTER="1e223a88",
        MENU_TEXT="1e223acc", MENU_SEP="1e223a1a", MENU_SELECTED="1e223a",
        MENU_SELECTOR="ffcf3a99", MENU_SMALL="1e223a99", MENU_TITLE="1e223a",
        MENU_GROUP="e8452c", UPPER="true", CLOCK_SIZE="0.036",
        NAME_GLOW="\n         <glowColor>1e223a</glowColor>\n         <glowSize>3</glowSize>",
        BATT_SIZE="0.032")


if __name__ == "__main__":
    main()
