"""Duo Trainer: a creature-collector RPG theme in pixel art. Tiles are
trainer cards - a name bar in the DuoPixel font with a "No." index, a
window with a little pixel landscape (or a light panel the console's
logo goes on, put in on the Duo), and a row of badge pips. The backdrop
is a top-down grassy route. Everything is drawn at a third (tiles) or a
sixth (backdrop) of its size and scaled up with hard edges.

Run:  python3 tools/trainer.py   (writes es-theme-duo-trainer/)"""
import os
import random
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import duo_kit as K          # noqa: E402
import pixelfont as PF       # noqa: E402

THEME = os.path.join(K.PKG, "es-theme-duo-trainer")
PW, PH, PX = 80, 110, 3          # tile in pixels, and the scale
INK = (40, 40, 56)
CREAM = (248, 248, 232)


def px_rect(d, x0, y0, x1, y1, fill):
    d.rectangle((x0, y0, x1 - 1, y1 - 1), fill=fill)


def rounded(d, x0, y0, x1, y1, fill, r=2):
    """A pixel-rounded box (corners cut)."""
    px_rect(d, x0 + r, y0, x1 - r, y1, fill)
    px_rect(d, x0, y0 + r, x1, y1 - r, fill)
    if r > 1:
        px_rect(d, x0 + 1, y0 + 1, x1 - 1, y1 - 1, fill)


def tile(label, top, bot, icon=None, seed=0, logo=False):
    rnd = random.Random(seed * 7 + 1)
    img = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    main = K.vivid(top, 0.55, 0.65)
    deep = K.vivid(top, 0.32, 0.6)
    light = K.vivid(top, 0.78, 0.7)
    # card: dark outline, white border, coloured body
    rounded(d, 0, 0, PW, PH, INK, 3)
    rounded(d, 1, 1, PW - 1, PH - 1, CREAM, 3)
    rounded(d, 3, 3, PW - 3, PH - 3, main, 2)
    # name bar
    px_rect(d, 3, 3, PW - 3, 20, deep)
    px_rect(d, 3, 20, PW - 3, 21, INK)
    text = (label or "").upper()
    num = "No.%03d" % (seed + 1)
    if text:
        # one line in the bar if it fits, else two smaller rows below it
        if PF.width(text) <= PW - 10:
            PF.draw(img, text, (PW - PF.width(text)) // 2, 7, 1, CREAM, INK)
        else:
            words, lines, cur = text.split(), [], ""
            for wd in words:
                t = (cur + " " + wd).strip()
                if PF.width(t) <= PW - 10:
                    cur = t
                else:
                    if cur:
                        lines.append(cur)
                    cur = wd
            lines.append(cur)
            lines = [l[:12] for l in lines[:2]]
            PF.draw(img, lines[0], (PW - PF.width(lines[0])) // 2, 3 if
                    len(lines) > 1 else 7, 1, CREAM, INK)
            if len(lines) > 1:
                PF.draw(img, lines[1], (PW - PF.width(lines[1])) // 2, 11, 1,
                        CREAM, INK)
    # the window
    wx0, wy0, wx1, wy1 = 7, 25, PW - 7, 78
    px_rect(d, wx0 - 1, wy0 - 1, wx1 + 1, wy1 + 1, INK)
    if logo:
        px_rect(d, wx0, wy0, wx1, wy1, CREAM)
        px_rect(d, wx0, wy1 - 3, wx1, wy1, K.mix(CREAM, main, 0.25))
    else:
        sky = K.mix((150, 210, 248), light, 0.25)
        px_rect(d, wx0, wy0, wx1, wy1, sky)
        # far hill, near grass, tufts, a tree
        hy = wy0 + 30 + rnd.randint(-3, 3)
        for x in range(wx0, wx1):
            yy = hy - int(5 * abs(((x - wx0) / (wx1 - wx0)) - 0.5) * -1) - \
                (2 if (x // 6) % 2 else 0)
            px_rect(d, x, yy, x + 1, wy1, (120, 190, 110))
        gy = wy0 + 40
        px_rect(d, wx0, gy, wx1, wy1, (88, 168, 72))
        for _ in range(10):
            tx = rnd.randrange(wx0, wx1 - 3)
            ty = rnd.randrange(gy + 2, wy1 - 3)
            px_rect(d, tx, ty, tx + 1, ty + 2, (56, 128, 56))
            px_rect(d, tx + 2, ty, tx + 3, ty + 2, (56, 128, 56))
        tx = rnd.choice((wx0 + 8, wx1 - 14))
        px_rect(d, tx + 2, gy - 6, tx + 4, gy + 1, (120, 80, 48))
        rounded(d, tx - 2, gy - 15, tx + 8, gy - 5, (56, 140, 64), 2)
        px_rect(d, tx, gy - 13, tx + 2, gy - 12, (110, 196, 104))
        # a cloud
        cxp = rnd.randrange(wx0 + 4, wx1 - 16)
        rounded(d, cxp, wy0 + 5, cxp + 12, wy0 + 9, CREAM, 1)
        rounded(d, cxp + 3, wy0 + 3, cxp + 9, wy0 + 6, CREAM, 1)
    if icon and not logo:
        # the icon, pixelated, white with a dark outline, on the window
        big = 8
        m = K.icon_mask(icon, (wx0 + wx1) / 2 * big, (wy0 + wy1) / 2 * big,
                        19 * big, (PW * big, PH * big))
        m = m.resize((PW, PH), Image.BOX).point(lambda v: 255 if v > 110
                                                else 0)
        from PIL import ImageFilter
        o = m.filter(ImageFilter.MaxFilter(3))
        img.paste(Image.new("RGBA", (PW, PH), INK + (255,)), (0, 0), o)
        img.paste(Image.new("RGBA", (PW, PH), (255, 255, 255, 255)), (0, 0), m)
    # number and badge pips along the bottom
    d = ImageDraw.Draw(img)
    PF.draw(img, num, 7, 82, 1, CREAM, INK)
    cols = [(232, 80, 48), (248, 200, 56), (72, 176, 232), (120, 200, 96)]
    for k in range(4):
        x = 9 + k * 12
        c = cols[(k + seed) % 4] if (seed >> k) & 1 or k == 0 else \
            K.mix(main, INK, 0.4)
        rounded(d, x, 94, x + 8, 102, INK, 2)
        rounded(d, x + 1, 95, x + 7, 101, c, 1)
        px_rect(d, x + 2, 96, x + 4, 97, K.mix(c, (255, 255, 255), 0.6))
    return img.resize((PW * PX, PH * PX), Image.NEAREST)


# ------------------------------------------------------------ the route

GRASS = [(112, 200, 96), (104, 192, 88)]
TALL = (64, 152, 72)
PATH = (232, 212, 152)
PATH_EDGE = (200, 176, 120)
WATER = (88, 160, 232)


def route(w, h, seed):
    rnd = random.Random(seed)
    img = Image.new("RGB", (w, h), GRASS[0])
    d = ImageDraw.Draw(img)
    for y in range(0, h, 4):         # a gentle checker in the grass
        for x in range((y // 4) % 2 * 4, w, 8):
            px_rect(d, x, y, x + 4, y + 4, GRASS[1])
    # a winding path left to right
    y = h // 2 + rnd.randint(-h // 8, h // 8)
    for x in range(0, w, 4):
        if rnd.random() < 0.15:
            y += rnd.choice((-4, 4))
        y = min(max(y, h // 5), h - h // 5)
        px_rect(d, x, y - 6, x + 4, y + 7, PATH_EDGE)
        px_rect(d, x, y - 5, x + 4, y + 6, PATH)
    # patches of tall grass
    for _ in range(9):
        cx, cy = rnd.randrange(0, w), rnd.randrange(0, h)
        pw_, ph_ = rnd.randrange(16, 40), rnd.randrange(12, 28)
        for yy in range(cy, cy + ph_, 4):
            for xx in range(cx, cx + pw_, 4):
                px_rect(d, xx, yy + 1, xx + 1, yy + 4, TALL)
                px_rect(d, xx + 2, yy, xx + 3, yy + 4, TALL)
    # a pond
    px_, py_ = rnd.randrange(w // 6, w - w // 6), rnd.choice((h // 6, h - h // 4))
    rounded(d, px_ - 2, py_ - 2, px_ + 38, py_ + 22, (200, 176, 120), 5)
    rounded(d, px_, py_, px_ + 36, py_ + 20, WATER, 5)
    for k in range(3):
        rx = px_ + 6 + k * 10
        px_rect(d, rx, py_ + 6 + k * 3, rx + 5, py_ + 7 + k * 3,
                (176, 216, 248))
    # trees along the top and bottom edges
    for edge_y in (2, h - 18):
        x = rnd.randrange(-8, 4)
        while x < w:
            rounded(d, x, edge_y, x + 16, edge_y + 14, (40, 112, 56), 4)
            rounded(d, x + 2, edge_y + 1, x + 14, edge_y + 10, (64, 144, 64), 3)
            px_rect(d, x + 4, edge_y + 3, x + 7, edge_y + 5, (104, 184, 96))
            px_rect(d, x + 7, edge_y + 14, x + 9, edge_y + 17, (104, 72, 40))
            x += 16
    # a fence and some flowers
    fy = rnd.randrange(h // 4, h // 3)
    fx = rnd.randrange(w // 8, w // 2)
    for x in range(fx, fx + 64, 8):
        px_rect(d, x, fy, x + 2, fy + 8, (168, 120, 72))
    px_rect(d, fx, fy + 2, fx + 58, fy + 3, (200, 152, 96))
    for _ in range(40):
        x, y = rnd.randrange(0, w), rnd.randrange(0, h)
        c = rnd.choice(((248, 96, 96), (248, 232, 96), (248, 248, 248)))
        px_rect(d, x, y, x + 2, y + 2, c)
    return img


def scene(path):
    route(320, 180, 3).resize((1920, 1080), Image.NEAREST).save(path)


def shelf(path):
    im = route(320, 240, 8).resize((1280, 960), Image.NEAREST)
    im = Image.blend(im, Image.new("RGB", im.size, (16, 24, 40)), 0.45)
    im.save(path)


def main():
    os.makedirs(os.path.join(THEME, "fonts"), exist_ok=True)
    PF.build(os.path.join(THEME, "fonts", "DuoPixel.ttf"))
    K.make_all(THEME, "trainer.tar.gz", tile, quantize=64,
               extras=[("scene.png", scene), ("shelf.png", shelf)])
    K.write_theme(
        THEME, NAME="Duo Trainer", TOOL="trainer.py",
        ABOUT="a creature-collector RPG in pixel art: trainer-card tiles\n"
              "               on a grassy route.",
        FONTS="DuoPixel, drawn for this theme (tools/pixelfont.py; SIL Open\n"
              "               Font License, fonts/OFL-DuoPixel.txt)",
        BG="70c860", LINE="28283855", ACCENT="f8f8e8", TEXT="f8f8e8",
        DIM="f8f8e8ee", FONT_BOLD="DuoPixel.ttf", FONT_SEMI="DuoPixel.ttf",
        FONT_MEDIUM="DuoPixel.ttf", FONT_REGULAR="DuoPixel.ttf",
        SCENE="scene.png", SCENE_ABOUT="a top-down grassy route",
        BAND="18182840", LOGO_SIZE="0.125 0.40", LOGO_SCALE="1.12",
        LOGO_COUNT="7", CACHE="duo-trainer", NAME_SIZE="0.05",
        NAME_GLOW="\n         <glowColor>282838</glowColor>\n"
                  "         <glowSize>3</glowSize>",
        LIST_SELECTOR="f8c83866", MENU_BG="f8f8f0", MENU_FOOTER="28283888",
        MENU_TEXT="282838cc", MENU_SEP="2828381a", MENU_SELECTED="282838",
        MENU_SELECTOR="58a8f866", MENU_SMALL="28283899", MENU_TITLE="282838",
        MENU_GROUP="e85030", UPPER="true", CLOCK_SIZE="0.032",
        BATT_SIZE="0.028")
    crisp(os.path.join(THEME, "theme.xml"))


def crisp(path):
    """Every text size to a whole number of font pixels on the 1080 line
    screen (a DuoPixel pixel is a tenth of the size), so ES draws it
    sharp: at least 3 screen pixels per font pixel."""
    import re
    s = open(path).read()

    def snap(m):
        px = max(3, round(float(m.group(1)) * 1080 / 10))
        return "<fontSize>%.4f</fontSize>" % (px * 10 / 1080.0)
    open(path, "w").write(re.sub(r"<fontSize>([0-9.]+)</fontSize>", snap, s))


if __name__ == "__main__":
    main()
