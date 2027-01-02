#!/usr/bin/env python3
"""Makes the Duo Tiles theme's system tiles from duo-shelf's palette.json:
a rounded square in the system's colours with its name (no logos), and
a background per system (a scene in its colours for its kind of machine,
tiles_bg.py), packed into es-theme-duo-tiles/tiles.tar.gz for package.mk; the
drawer reads the same backgrounds so both screens match.
Needs Pillow.  python3 tools/tiles.py"""
import json, os, sys, tarfile, tempfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
PAL = os.path.join(PKG, "duo-shelf", "palette.json")
FONT = os.path.join(PKG, "duo-shelf", "fonts", "Inter-Bold.otf")
THEME = os.path.join(PKG, "es-theme-duo-tiles")
S, R, SS = 400, 40, 3          # size, corner radius, supersampling


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def candidates(words):
    yield [" ".join(words)]
    for k in range(1, len(words)):
        yield [" ".join(words[:k]), " ".join(words[k:])]


def fit_font(d, text, maxw, start, name=FONT):
    size = start
    while size > 16 and d.textlength(text, font=ImageFont.truetype(
            name, size * SS)) > maxw:
        size -= 2
    return ImageFont.truetype(name, size * SS)


def tile(label, top, bot, icon=None):
    """The "glass" tile: a diagonal gradient in the system's colours with
    two soft light circles, the name bottom-left under a small bar (or a
    drawn icon in the middle). With no label it's the plain tile a logo
    goes on (duo-shelf --logo-tiles)."""
    W = S * SS
    # diagonal gradient: light top-left, deep bottom-right
    small = Image.new("L", (64, 64))
    small.putdata([int(255 * (x + y) / 126) for y in range(64)
                   for x in range(64)])
    g = small.resize((W, W), Image.BILINEAR)
    c1 = mix(top, (255, 255, 255), 0.08)
    c2 = mix(top, bot, 0.7)
    base = Image.composite(Image.new("RGB", (W, W), c2),
                           Image.new("RGB", (W, W), c1), g)
    # two soft circles of lighter colour
    orb = Image.new("L", (W, W), 0)
    od = ImageDraw.Draw(orb)
    od.ellipse((W * 0.42, W * 0.30, W * 1.25, W * 1.13), fill=90)
    od.ellipse((W * 0.62, -W * 0.18, W * 1.15, W * 0.35), fill=60)
    orb = orb.filter(ImageFilter.GaussianBlur(W * 0.012))
    base = Image.composite(Image.new("RGB", (W, W),
                                     mix(top, (255, 255, 255), 0.35)),
                           base, orb)
    d = ImageDraw.Draw(base)
    white = (255, 255, 255)
    if icon:
        base = blend_icon(base, icon, top, bot, W)
        d = ImageDraw.Draw(base)
    if label:
        maxw = W * 0.8
        f = fit_font(d, label, maxw, 64)
        if d.textlength(label, font=f) > maxw or f.size < 38 * SS:
            # long names: two lines, a little bigger than one squeezed line
            words = label.split()
            best = None
            for k in range(1, len(words)):
                lines = [" ".join(words[:k]), " ".join(words[k:])]
                f2 = fit_font(d, max(lines, key=len), maxw, 56)
                if not best or f2.size > best[1].size:
                    best = (lines, f2)
            lines, f = best if best and best[1].size > f.size else ([label], f)
        else:
            lines = [label]
        y = W * 0.86
        lh = f.size * 1.08
        for l in reversed(lines):
            d.text((W * 0.1, y), l, font=f, fill=white, anchor="ls")
            y -= lh
        bar = y + lh - f.size * 0.8 - 26 * SS
        d.rounded_rectangle((W * 0.1, bar, W * 0.1 + W * 0.12, bar + 5 * SS),
                            3 * SS, fill=white)
    mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, W - 1), R * SS,
                                           fill=255)
    out = base.convert("RGBA")
    out.putalpha(mask)
    return out.resize((S, S), Image.LANCZOS)


def blend_icon(base, icon, top, bot, W):
    """The drawn icon as part of the glass: its shape (cut-outs see the
    glass through), filled light at the top and taking on the tile's
    colour lower down, a soft shadow in the tile's deep colour under it,
    a faint glow round it, and the glass's sheen over the top of it."""
    m = Image.new("L", (W, W), 0)
    draw_icon(ImageDraw.Draw(m), icon, W / 2, W * 0.40, W * 0.19, 255, 0)
    # shadow, a little down
    sh = m.filter(ImageFilter.GaussianBlur(W * 0.022))
    off = Image.new("L", (W, W), 0)
    off.paste(sh, (0, int(W * 0.018)))
    base = Image.composite(Image.new("RGB", (W, W), mix(top, bot, 0.85)),
                           base, off.point(lambda v: int(v * 0.55)))
    # glow round it, in a light of its own colour
    glow = m.filter(ImageFilter.GaussianBlur(W * 0.04))
    base = Image.composite(Image.new("RGB", (W, W), mix(top, (255, 255, 255),
                                                        0.6)),
                           base, glow.point(lambda v: int(v * 0.35)))
    # the fill: near white at the top, the tile's light colour at the bottom
    g = Image.linear_gradient("L").resize((W, W))
    hi = Image.new("RGB", (W, W), (255, 255, 255))
    lo = Image.new("RGB", (W, W), mix(top, (255, 255, 255), 0.55))
    fill = Image.composite(lo, hi, g)
    base = Image.composite(fill, base, m.point(lambda v: int(v * 0.94)))
    # the glass sheen across the upper half, over the icon too
    sheen = Image.new("L", (W, W), 0)
    ImageDraw.Draw(sheen).ellipse((-W * 0.35, -W * 0.75, W * 1.2, W * 0.42),
                                  fill=255)
    sheen = sheen.filter(ImageFilter.GaussianBlur(W * 0.03))
    base = Image.composite(Image.new("RGB", (W, W), (255, 255, 255)), base,
                           sheen.point(lambda v: int(v * 0.10)))
    return base


# Systems in ROCKNIX's es_systems.cfg (and ES's automatic collections)
# that palette.json doesn't name: (label, palette entry to borrow the
# colours from, or None for a colour of their own). Names are ES's theme
# names (${system.theme}).
EXTRA = {
    "apps": ("APPS", None),
    "arduboy": ("ARDUBOY", None), "atarijaguar": ("JAGUAR", "jaguar"),
    "atarilynx": ("LYNX", "lynx"), "bbcmicro": ("BBC MICRO", None),
    "bk": ("BK", None), "c128": ("C128", "c64"), "c16": ("C16", "c64"),
    "cdi": ("CD-i", None), "channelf": ("CHANNEL F", None),
    "chip-8": ("CHIP-8", None), "gameandwatch": ("GAME & WATCH", None),
    "gbah": ("GBA HACKS", "gba"), "gbav": ("GBA VIDEO", "gba"),
    "gbch": ("GBC HACKS", "gbc"), "gbh": ("GB HACKS", "gb"),
    "genh": ("GENESIS HACKS", "genesis"), "ggh": ("GG HACKS", "gamegear"),
    "gp32": ("GP32", None), "heroic": ("HEROIC", None),
    "idtech": ("IDTECH", "doom"), "ios": ("iOS", None), "j2me": ("J2ME", None),
    "macintosh": ("MACINTOSH", None), "megacd": ("MEGA CD", "segacd"),
    "megadrivejp": ("MEGA DRIVE", "megadrive"),
    "megadriveh": ("MD HACKS", "megadrive"), "megaduck": ("MEGA DUCK", None),
    "moto": ("MO/TO", None), "n64dd": ("64DD", "n64"),
    "ndsiware": ("DSiWARE", "nds"), "nesh": ("NES HACKS", "nes"),
    "palm": ("PALM OS", None), "pc88": ("PC-88", "pc98"),
    "pce-cd": ("PCE CD", "pcenginecd"), "pet": ("PET", "c64"),
    "pspminis": ("PSP MINIS", "psp"), "satellaview": ("SATELLAVIEW", "sfc"),
    "scv": ("SUPER CASSETTE VISION", None), "model3": ("MODEL 3", "naomi"),
    "snesh": ("SNES HACKS", "snes"), "snes-msu1": ("SNES MSU-1", "snes"),
    "stv": ("ST-V", "saturn"), "steam": ("STEAM", None),
    "sufami": ("SUFAMI TURBO", "sfc"), "supervision": ("SUPERVISION", None),
    "tg-cd": ("TURBOGRAFX CD", "tg16"), "tic80": ("TIC-80", "tic-80"),
    "triforce": ("TRIFORCE", "gamecube"), "uzebox": ("UZEBOX", None),
    "vic20": ("VIC-20", "c64"), "videopac": ("VIDEOPAC", "odyssey2"),
    "vircon32": ("VIRCON32", None), "wasm4": ("WASM-4", None),
    "wiiware": ("WIIWARE", "wii"), "windows": ("WINDOWS", "pc"),
    "x1": ("X1", None), "xbox": ("XBOX", None), "zmachine": ("Z-MACHINE", None),
    "zx81": ("ZX81", "zxspectrum"), "music": ("MUSIC", None),
    "auto-favorites": ("FAVORITES", "favorites"),
    "auto-lastplayed": ("LAST PLAYED", "recent"),
    "auto-allgames": ("ALL GAMES", "all"),
    "auto-neverplayed": ("NEVER PLAYED", None),
    "auto-at2players": ("2 PLAYERS", None), "auto-at4players": ("4 PLAYERS", None),
    "auto-retroachievements": ("ACHIEVEMENTS", None),
    "auto-verticalarcade": ("VERTICAL ARCADE", "arcade"),
    "auto-lightgun": ("LIGHTGUN", None),
}

# Tiles with a drawn icon (plus a small name) instead of a logo
ICONS = {"auto-favorites": "star", "favorites": "star",
         "music": "record", "auto-lastplayed": "clock", "recent": "clock",
         "auto-allgames": "grid", "all": "grid", "mplayer": "play",
         "tools": "gear", "apps": "grid"}


def own_colour(name):
    """A steady colour for a system with none in the palette."""
    import colorsys, zlib
    h = (zlib.crc32(name.encode()) % 360) / 360.0
    top = colorsys.hls_to_rgb(h, 0.52, 0.55)
    bot = colorsys.hls_to_rgb(h, 0.12, 0.6)
    return (tuple(int(v * 255) for v in top),
            tuple(int(v * 255) for v in bot))


def draw_icon(d, kind, cx, cy, r, ink, deep):
    """Simple drawn icons (scaled up already): r = half the icon size."""
    import math
    if kind == "star":
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            rr = r if i % 2 == 0 else r * 0.42
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        d.polygon(pts, fill=ink)
    elif kind == "record":   # an old record player: deck, record, arm
        w, h = r * 2.1, r * 1.7
        x0, y0 = cx - w / 2, cy - h / 2
        d.rounded_rectangle((x0, y0, x0 + w, y0 + h), r * 0.16, fill=ink)
        rc = (x0 + w * 0.42, cy)
        rr = h * 0.40
        d.ellipse((rc[0] - rr, rc[1] - rr, rc[0] + rr, rc[1] + rr), fill=deep)
        for k in (0.82, 0.64, 0.46):            # grooves
            g = rr * k
            d.ellipse((rc[0] - g, rc[1] - g, rc[0] + g, rc[1] + g),
                      outline=ink, width=max(2, int(r * 0.03)))
        lab = rr * 0.26                          # the label
        d.ellipse((rc[0] - lab, rc[1] - lab, rc[0] + lab, rc[1] + lab),
                  fill=ink)
        piv = (x0 + w * 0.86, y0 + h * 0.2)      # the tone arm
        d.ellipse((piv[0] - r * 0.11, piv[1] - r * 0.11,
                   piv[0] + r * 0.11, piv[1] + r * 0.11), fill=deep)
        tip = (rc[0] + rr * 0.62, rc[1] + rr * 0.30)
        elbow = (x0 + w * 0.84, rc[1] + rr * 0.55)
        lw = max(4, int(r * 0.08))
        d.line((piv, elbow, tip), fill=deep, width=lw, joint="curve")
        d.rectangle((tip[0] - r * 0.09, tip[1] - r * 0.05,
                     tip[0] + r * 0.06, tip[1] + r * 0.07), fill=deep)
        for k in range(2):                       # two knobs
            kx = x0 + w * (0.80 + 0.1 * k)
            ky = y0 + h * 0.86
            d.ellipse((kx - r * 0.05, ky - r * 0.05, kx + r * 0.05,
                       ky + r * 0.05), fill=deep)
    elif kind == "clock":
        lw = max(6, int(r * 0.13))
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=ink, width=lw)
        d.line((cx, cy, cx, cy - r * 0.62), fill=ink, width=lw)
        d.line((cx, cy, cx + r * 0.45, cy + r * 0.2), fill=ink, width=lw)
        d.ellipse((cx - lw, cy - lw, cx + lw, cy + lw), fill=ink)
    elif kind == "grid":
        g = r * 0.12
        s_ = (2 * r - g) / 2
        for i in range(2):
            for j in range(2):
                x = cx - r + i * (s_ + g)
                y = cy - r + j * (s_ + g)
                d.rounded_rectangle((x, y, x + s_, y + s_), s_ * 0.18, fill=ink)
    elif kind == "play":
        d.rounded_rectangle((cx - r, cy - r * 0.75, cx + r, cy + r * 0.75),
                            r * 0.2, fill=ink)
        d.polygon(((cx - r * 0.28, cy - r * 0.38), (cx - r * 0.28, cy + r * 0.38),
                   (cx + r * 0.4, cy)), fill=deep)
    elif kind == "gear":
        teeth = 8
        for i in range(teeth):
            a = i * 2 * math.pi / teeth
            pts = []
            for da, rr in ((-0.2, r * 0.78), (-0.12, r), (0.12, r), (0.2, r * 0.78)):
                pts.append((cx + rr * math.cos(a + da), cy + rr * math.sin(a + da)))
            d.polygon(pts, fill=ink)
        d.ellipse((cx - r * 0.8, cy - r * 0.8, cx + r * 0.8, cy + r * 0.8), fill=ink)
        d.ellipse((cx - r * 0.32, cy - r * 0.32, cx + r * 0.32, cy + r * 0.32),
                  fill=deep)


BG = (30, 31, 35)              # the theme's background colour


def background(top):
    """640x360: the system's colour glowing from above the tiles, fading
    into the dark grey; a little noise so it doesn't band when scaled."""
    import random
    w, h = 640, 360
    col = mix(BG, top, 0.55)
    img = Image.new("RGB", (w, h), BG)
    glow = Image.new("L", (w, h), 0)
    ImageDraw.Draw(glow).ellipse((-w * 0.15, -h * 0.55, w * 1.15, h * 0.95),
                                 fill=255)
    glow = glow.filter(ImageFilter.GaussianBlur(h * 0.22))
    glow = glow.point(lambda v: int(v * 0.62))
    img = Image.composite(Image.new("RGB", (w, h), col), img, glow)
    # darker towards the bottom, where the buttons are
    shade = Image.linear_gradient("L").resize((w, h))
    shade = shade.point(lambda v: int(v * 0.45))
    img = Image.composite(Image.new("RGB", (w, h), (12, 12, 14)), img, shade)
    rnd = random.Random(7)
    px = img.load()
    for y in range(h):
        for x in range(w):
            n = rnd.randint(-2, 2)
            r, g, b = px[x, y]
            px[x, y] = (max(0, min(255, r + n)), max(0, min(255, g + n)),
                        max(0, min(255, b + n)))
    return img


def main():
    pal = json.load(open(PAL))
    work = tempfile.mkdtemp()
    out = os.path.join(work, "tiles")
    os.makedirs(out)
    bgs = os.path.join(work, "bg")
    os.makedirs(bgs)
    plain = os.path.join(work, "plain")
    os.makedirs(plain)
    every = {k: (p.get("label", ""), hexrgb(p["top"]), hexrgb(p["bottom"]))
             for k, p in pal.items()}
    for name, (label, src) in EXTRA.items():
        if src and src in pal:
            top, bot = hexrgb(pal[src]["top"]), hexrgb(pal[src]["bottom"])
        else:
            top, bot = own_colour(name)
        every.setdefault(name, (label, top, bot))
    for name, (label, top, bot) in every.items():
        icon = ICONS.get(name)
        img = tile(label, top, bot, icon)
        img.save(os.path.join(out, name + ".png"))
        if icon:   # drawn icon tiles keep their icon, no logo goes on them
            continue
        # the same tile without its name: duo-shelf --logo-tiles puts an
        # installed theme's logo on it on the Duo itself
        tile("", top, bot).save(os.path.join(plain, name + ".png"))
    import tiles_bg
    for name, (label, top, bot) in every.items():
        if name == "_default":
            top, bot = (70, 74, 86), (24, 26, 32)
        tiles_bg.make(name, top, bot, os.path.join(bgs, name + ".jpg"))
    dest = os.path.join(THEME, "tiles.tar.gz")
    with tarfile.open(dest, "w:gz") as tar:
        tar.add(out, arcname="tiles")
        tar.add(bgs, arcname="bg")
        tar.add(plain, arcname="plain")
    print("%d tiles in %s" % (len(every), dest))


if __name__ == "__main__":
    main()
