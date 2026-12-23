#!/usr/bin/env python3
"""Makes the Duo Gothic theme's art from duo-shelf's palette.json and the
system list in tiles.py: cathedral-window tiles (pointed arches in dark
stone, faintly tinted with each system's colour, its name in Pirata One), the
same arches without a name for duo-shelf --logo-tiles, and the backdrop
(gothic_scene.py: a cathedral nave with a rose window). Packed into
es-theme-duo-gothic/gothic.tar.gz for package.mk. Needs Pillow.
    python3 tools/gothic.py"""
import json, math, os, random, sys, tarfile, tempfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tiles as T                                   # noqa: E402
import gothic_scene                                 # noqa: E402
import gothic_shelf                                 # noqa: E402

PKG = os.path.dirname(HERE)
THEME = os.path.join(PKG, "es-theme-duo-gothic")
CARDO = os.path.join(THEME, "fonts", "PirataOne-Regular.ttf")  # the lettering
W, H, SS = 300, 435, 3          # an arch: width, height, supersampling
BLOOD = (150, 14, 24)           # the theme's red
BONE = (236, 226, 212)          # the lettering


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def arch_mask(w, h, inset=0.0):
    """A pointed (equilateral) arch filling w x h, shrunk by `inset` px."""
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    x0, x1 = inset, w - inset
    span = x1 - x0
    spring = inset + span * 0.866            # where the arch meets the walls
    r = span
    left = Image.new("L", (w, h), 0)
    ImageDraw.Draw(left).ellipse((x1 - r, spring - r, x1 + r, spring + r),
                                 fill=255)
    right = Image.new("L", (w, h), 0)
    ImageDraw.Draw(right).ellipse((x0 - r, spring - r, x0 + r, spring + r),
                                  fill=255)
    from PIL import ImageChops
    top = ImageChops.darker(left, right)
    top = top.crop((0, 0, w, int(spring) + 1))
    m.paste(top, (0, 0))
    d.rectangle((x0, spring, x1, h - inset), fill=255)
    return m


def stone(w, h, base, seed):
    """Dark stone: a light-to-dark wash with a fine grain."""
    rnd = random.Random(seed)
    top, bot = mix(base, (255, 255, 255), 0.10), mix(base, (0, 0, 0), 0.55)
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        d.line((0, y, w, y), fill=mix(top, bot, y / (h - 1)))
    # soft mottling, like old stone (broad, so the PNG stays small)
    rnd_img = Image.effect_noise((12, 17), 40).resize((w, h), Image.BICUBIC)
    rnd_img = rnd_img.filter(ImageFilter.GaussianBlur(w * 0.03))
    img = Image.composite(Image.new("RGB", (w, h), mix(base, (255, 255, 255),
                                                       0.14)),
                          img, rnd_img.point(lambda v: max(0, v - 110)))
    return img


def ornament(d, cx, y, half, col):
    """A thin line with a small diamond in the middle."""
    lw = max(2, int(1.6 * SS))
    d.line((cx - half, y, cx - 10 * SS, y), fill=col, width=lw)
    d.line((cx + 10 * SS, y, cx + half, y), fill=col, width=lw)
    s = 6 * SS
    d.polygon(((cx, y - s), (cx + s, y), (cx, y + s), (cx - s, y)), fill=col)


LEAD = (18, 12, 14)             # the lead between the glass
GLASS_TOP = 0.68                # the glass stops here; the plaque is below


def glass_colours(top, bot, rnd):
    """A few panes' worth of the system's colours: rich and a little
    varied, the way old glass is."""
    import colorsys
    r, g, b = [v / 255.0 for v in mix(top, bot, 0.25)]
    h, l, s_ = colorsys.rgb_to_hls(r, g, b)
    out = []
    for k in range(10):
        hh = (h + rnd.uniform(-0.05, 0.05)) % 1.0
        ll = min(0.62, max(0.18, l * rnd.uniform(0.6, 1.05)))
        ss = min(1.0, max(0.35, s_ * rnd.uniform(0.9, 1.3)))
        rr, gg, bb = colorsys.hls_to_rgb(hh, ll, ss)
        out.append((int(rr * 255), int(gg * 255), int(bb * 255)))
    out.append(mix(BLOOD, (255, 255, 255), 0.1))      # a red pane or two
    return out


def lancet_masks(w, h, big_rose=False):
    """The window's openings in the stone: two tall pointed lights and a
    round rose above them (plate tracery). -> (lights mask, rose mask,
    rose centre, rose radius)"""
    lights = Image.new("L", (w, h), 0)
    lw_ = w * 0.29
    top = h * 0.39
    bottom = h * GLASS_TOP
    for x0 in (w * 0.185, w * 0.525):
        m = arch_mask(int(lw_), int(bottom - top))
        lights.paste(m, (int(x0), int(top)), m)
    rose = Image.new("L", (w, h), 0)
    rc, R = ((w / 2, h * 0.265), w * 0.30) if big_rose else \
        ((w / 2, h * 0.245), w * 0.17)
    if big_rose:   # shorter lights under a big rose
        lights = Image.new("L", (w, h), 0)
        top2 = h * 0.49
        for x0 in (w * 0.185, w * 0.525):
            m = arch_mask(int(lw_), int(bottom - top2))
            lights.paste(m, (int(x0), int(top2)), m)
    ImageDraw.Draw(rose).ellipse((rc[0] - R, rc[1] - R, rc[0] + R, rc[1] + R),
                                 fill=255)
    return lights, rose, rc, R


def stained_glass(w, h, top, bot, seed, glass_mask=None):
    """Leaded glass: diamond panes in the system's colours, lit from
    behind (bright in the middle), with lead between every pane."""
    rnd = random.Random(seed * 7 + 1)
    cols = glass_colours(top, bot, rnd)
    img = Image.new("RGB", (w, h), cols[0])
    d = ImageDraw.Draw(img)
    step = w * 0.082
    # diamonds: fill each with a colour, then lead along both diagonals
    n = int((w + h) / step) + 2
    for i in range(-n, n):
        for j in range(-n, n):
            cx = (i - j) * step / 2 + w / 2
            cy = (i + j) * step / 2
            if -step < cx < w + step and -step < cy < h + step:
                c = cols[-1] if rnd.random() < 0.08 else \
                    cols[rnd.randrange(len(cols) - 1)]
                d.polygon(((cx, cy - step / 2), (cx + step / 2, cy),
                           (cx, cy + step / 2), (cx - step / 2, cy)), fill=c)
    lw = max(3, int(1.8 * SS))
    for k in range(-n, n):
        x = k * step
        d.line((x, 0, x + h, h), fill=LEAD, width=lw)
        d.line((x, 0, x - h, h), fill=LEAD, width=lw)
    # light through it: bright in the middle, falling off to the edges
    lit = Image.new("L", (w, h), 0)
    ImageDraw.Draw(lit).ellipse((w * 0.12, h * 0.12, w * 0.88, h * 0.70),
                                fill=255)
    lit = lit.filter(ImageFilter.GaussianBlur(w * 0.15))
    bright = Image.eval(img, lambda v: min(255, int(v * 1.25 + 12)))
    dark = Image.eval(img, lambda v: int(v * 0.42))
    return Image.composite(bright, dark, lit)


def rose_glass(img, rc, R, top, bot, seed):
    """The rose: a red ring of glass with four coloured lobes."""
    rnd = random.Random(seed * 13 + 5)
    cols = glass_colours(top, bot, rnd)
    d = ImageDraw.Draw(img)
    lw = max(3, int(1.8 * SS))
    d.ellipse((rc[0] - R, rc[1] - R, rc[0] + R, rc[1] + R),
              fill=mix(BLOOD, (255, 120, 110), 0.15))
    for k in range(4):
        a = k * math.pi / 2 + math.pi / 4
        x, y = rc[0] + R * 0.42 * math.cos(a), rc[1] + R * 0.42 * math.sin(a)
        rr = R * 0.40
        d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=cols[(k * 3) % 10],
                  outline=LEAD, width=lw)
    for k in range(8):                       # spokes of lead in the ring
        a = k * math.pi / 4
        d.line((rc[0] + R * 0.82 * math.cos(a), rc[1] + R * 0.82 * math.sin(a),
                rc[0] + R * math.cos(a), rc[1] + R * math.sin(a)),
               fill=LEAD, width=lw)
    d.ellipse((rc[0] - R * 0.15, rc[1] - R * 0.15, rc[0] + R * 0.15,
               rc[1] + R * 0.15), fill=(255, 216, 170), outline=LEAD, width=lw)
    lit = Image.new("L", img.size, 0)
    ImageDraw.Draw(lit).ellipse((rc[0] - R, rc[1] - R, rc[0] + R, rc[1] + R),
                                fill=255)
    lit = lit.filter(ImageFilter.GaussianBlur(R * 0.5))
    return Image.composite(img, Image.eval(img, lambda v: int(v * 0.6)), lit)


def stone_frame(w, h, seed):
    """Carved stone round the window: lit from the upper left."""
    img = stone(w, h, (40, 33, 35), seed)
    outer = arch_mask(w, h)
    # bevel: light on the left and top edges, shade on the right
    edge = outer.filter(ImageFilter.GaussianBlur(w * 0.02))
    lightside = Image.new("L", (w, h), 0)
    ImageDraw.Draw(lightside).polygon(((0, 0), (w * 0.55, 0), (0, h)), fill=255)
    lightside = lightside.filter(ImageFilter.GaussianBlur(w * 0.2))
    img = Image.composite(Image.eval(img, lambda v: min(255, int(v * 1.35))),
                          Image.eval(img, lambda v: int(v * 0.7)), lightside)
    return img


GOLD_HI = (255, 222, 140)
GOLD_LO = (208, 140, 44)


def gothic_icon(icon, cx, cy, r, size):
    """The icon's shape for Duo Gothic, drawn in a gothic way, as an L
    mask, plus how its glass is cut: ("radial", pieces, turn) or
    ("bands", pieces)."""
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    if icon == "star":
        pts = []
        for k in range(10):
            a = -math.pi / 2 + k * math.pi / 5
            rr = r if k % 2 == 0 else r * 0.42
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        d.polygon(pts, fill=255)
        return m, ("radial", 10, -math.pi / 2)
    if icon == "clock":                       # an hourglass
        w2, h2 = r * 0.62, r * 0.92
        d.rectangle((cx - w2 - r * 0.12, cy - h2 - r * 0.12,
                     cx + w2 + r * 0.12, cy - h2 + r * 0.04), fill=255)
        d.rectangle((cx - w2 - r * 0.12, cy + h2 - r * 0.04,
                     cx + w2 + r * 0.12, cy + h2 + r * 0.12), fill=255)
        d.polygon(((cx - w2, cy - h2), (cx + w2, cy - h2), (cx + r * 0.07, cy),
                   (cx + w2, cy + h2), (cx - w2, cy + h2), (cx - r * 0.07, cy)),
                  fill=255)
        return m, ("bands", 5)
    if icon == "grid":                        # a quatrefoil
        lr = r * 0.5
        for k in range(4):
            a = k * math.pi / 2
            x, y = cx + lr * 0.95 * math.cos(a), cy + lr * 0.95 * math.sin(a)
            d.ellipse((x - lr, y - lr, x + lr, y + lr), fill=255)
        d.ellipse((cx - lr, cy - lr, cx + lr, cy + lr), fill=255)
        return m, ("radial", 4, math.pi / 4)
    if icon == "record":                      # two beamed notes
        hr = r * 0.30
        for x, y in ((cx - r * 0.48, cy + r * 0.55), (cx + r * 0.52, cy + r * 0.35)):
            d.ellipse((x - hr * 1.2, y - hr * 0.85, x + hr * 1.2, y + hr * 0.85),
                      fill=255)
        sw = r * 0.15
        d.rectangle((cx - r * 0.48 + hr * 0.95, cy - r * 0.62,
                     cx - r * 0.48 + hr * 0.95 + sw, cy + r * 0.55), fill=255)
        d.rectangle((cx + r * 0.52 + hr * 0.95, cy - r * 0.82,
                     cx + r * 0.52 + hr * 0.95 + sw, cy + r * 0.35), fill=255)
        x0, x1 = cx - r * 0.48 + hr * 0.95, cx + r * 0.52 + hr * 0.95 + sw
        d.polygon(((x0, cy - r * 0.62), (x1, cy - r * 0.82),
                   (x1, cy - r * 0.52), (x0, cy - r * 0.32)), fill=255)
        return m, ("bands", 4)
    if icon == "apps":                        # nine diamonds, three by three
        q = r * 0.66
        h = r * 0.27
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                x, y = cx + i * q, cy + j * q
                d.polygon(((x, y - h), (x + h, y), (x, y + h), (x - h, y)),
                          fill=255)
        return m, ("bands", 3)
    if icon == "play":
        d.polygon(((cx - r * 0.55, cy - r * 0.8), (cx + r * 0.85, cy),
                   (cx - r * 0.55, cy + r * 0.8)), fill=255)
        return m, ("radial", 3, math.pi)
    if icon == "gear":                        # a cog with eight teeth
        pts = []
        for k in range(32):
            a = k * math.pi / 16
            rr = r if (k % 4) in (1, 2) else r * 0.76
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        d.polygon(pts, fill=255)
        hr = r * 0.30
        d.ellipse((cx - hr, cy - hr, cx + hr, cy + hr), fill=0)
        return m, ("radial", 8, math.pi / 8)
    T.draw_icon(d, icon, cx, cy, r, 255, 0)
    return m, ("bands", 3)


def gold_glass(img, m, cut, cx, cy, r):
    """Fills the mask with gold glass cut into pieces that catch the light
    differently, leads every piece, and lets the light glow round it."""
    w, h = img.size
    lw = max(3, int(1.8 * SS))
    # each piece light or deep gold
    pieces = Image.new("RGB", (w, h), GOLD_HI)
    pd = ImageDraw.Draw(pieces)
    lead = Image.new("L", (w, h), 0)
    ld = ImageDraw.Draw(lead)
    if cut[0] == "radial":
        n, turn = cut[1], cut[2]
        for k in range(n):
            a0 = turn + k * 2 * math.pi / n
            a1 = a0 + 2 * math.pi / n
            R2 = r * 2
            pd.polygon(((cx, cy), (cx + R2 * math.cos(a0), cy + R2 * math.sin(a0)),
                        (cx + R2 * math.cos((a0 + a1) / 2),
                         cy + R2 * math.sin((a0 + a1) / 2)),
                        (cx + R2 * math.cos(a1), cy + R2 * math.sin(a1))),
                       fill=GOLD_HI if k % 2 == 0 else GOLD_LO)
            ld.line((cx, cy, cx + R2 * math.cos(a0), cy + R2 * math.sin(a0)),
                    fill=255, width=lw)
    else:
        n = cut[1]
        for k in range(n):
            y0 = cy - r + k * 2 * r / n
            pd.rectangle((0, y0, w, y0 + 2 * r / n),
                         fill=GOLD_HI if k % 2 == 0 else GOLD_LO)
            if k:
                ld.line((0, y0, w, y0), fill=255, width=lw)
    # light through the gold, brightest a little above the middle
    lit = Image.new("L", (w, h), 0)
    ImageDraw.Draw(lit).ellipse((cx - r, cy - r * 1.2, cx + r, cy + r * 0.6),
                                fill=255)
    lit = lit.filter(ImageFilter.GaussianBlur(r * 0.5))
    pieces = Image.composite(Image.eval(pieces, lambda v: min(255, int(v * 1.12))),
                             Image.eval(pieces, lambda v: int(v * 0.72)), lit)
    # a warm glow round it, then the outline lead, the gold, the inner lead
    glow = m.filter(ImageFilter.GaussianBlur(r * 0.22))
    img.paste(Image.new("RGB", (w, h), (255, 190, 90)), (0, 0),
              glow.point(lambda v: int(v * 0.5)))
    img.paste(Image.new("RGB", (w, h), LEAD), (0, 0),
              m.filter(ImageFilter.MaxFilter(11)))
    img.paste(pieces, (0, 0), m)
    from PIL import ImageChops
    img.paste(Image.new("RGB", (w, h), LEAD), (0, 0), ImageChops.multiply(lead, m))
    return img


def rose_icon(img, rc, R, icon, top, bot, seed):
    """A big rose window holding the icon: a ring of red cusps, eight
    petals of the system's glass, and a dark medallion in the middle with
    the icon in leaded gold glass."""
    rnd = random.Random(seed * 17 + 3)
    cols = glass_colours(top, bot, rnd)
    w, h = img.size
    d = ImageDraw.Draw(img)
    lw = max(3, int(1.8 * SS))
    cx, cy = rc
    red = mix(BLOOD, (255, 120, 110), 0.15)
    # outer ring: red glass, cut into sixteen cusps by lead
    d.ellipse((cx - R, cy - R, cx + R, cy + R), fill=red)
    for k in range(16):
        a = k * math.pi / 8
        x, y = cx + R * 0.91 * math.cos(a), cy + R * 0.91 * math.sin(a)
        cr = R * 0.13
        d.ellipse((x - cr, y - cr, x + cr, y + cr), fill=mix(red, (255, 200, 160), 0.25),
                  outline=LEAD, width=lw)
    # eight petals of the system's own glass (not round a logo: the
    # middle takes nearly all the rose then)
    d.ellipse((cx - R * 0.83, cy - R * 0.83, cx + R * 0.83, cy + R * 0.83),
              fill=LEAD)
    for k in range(8 if icon != "logo" else 0):
        a = k * math.pi / 4 + math.pi / 8
        x, y = cx + R * 0.66 * math.cos(a), cy + R * 0.66 * math.sin(a)
        pr = R * 0.17
        d.ellipse((x - pr, y - pr, x + pr, y + pr), fill=cols[(k * 3) % 10],
                  outline=LEAD, width=lw)
    # the medallion: deep glass, lit in the middle
    mr = R * 0.58 if icon != "logo" else R * 0.80
    deep = mix(cols[0], (6, 4, 10), 0.62)
    med = Image.new("L", (w, h), 0)
    ImageDraw.Draw(med).ellipse((cx - mr, cy - mr, cx + mr, cy + mr), fill=255)
    shine = Image.new("L", (w, h), 0)
    ImageDraw.Draw(shine).ellipse((cx - mr * 0.7, cy - mr * 0.8, cx + mr * 0.7,
                                   cy + mr * 0.5), fill=255)
    shine = shine.filter(ImageFilter.GaussianBlur(mr * 0.4))
    mfill = Image.composite(Image.new("RGB", (w, h), mix(deep, cols[0], 0.6)),
                            Image.new("RGB", (w, h), deep), shine)
    img.paste(mfill, (0, 0), med)
    d = ImageDraw.Draw(img)
    d.ellipse((cx - mr, cy - mr, cx + mr, cy + mr), outline=LEAD, width=lw * 2)
    if icon != "logo":    # a logo is put in on the Duo (duo-shelf)
        m, cut = gothic_icon(icon, cx, cy, mr * 0.8, (w, h))
        img = gold_glass(img, m, cut, cx, cy, mr * 0.8)
    lit = Image.new("L", (w, h), 0)
    ImageDraw.Draw(lit).ellipse((cx - R, cy - R, cx + R, cy + R), fill=255)
    lit = lit.filter(ImageFilter.GaussianBlur(R * 0.6))
    return Image.composite(img, Image.eval(img, lambda v: int(v * 0.62)), lit)


ACRONYMS = {"BBC", "BK", "CD", "CPC", "DOS", "GB", "GBA", "GBC", "GG", "MD",
            "MSX", "MAME", "NDS", "NES", "NGP", "OS", "PC", "PCE", "PET", "PS",
            "PSP", "SG", "SNES", "ST", "U", "WS", "ZX", "XBOX", "ST-V",
            "MSU-1", "FBNEO"}
SPELLED = {"DSiWARE": "DSiWare", "FBNEO": "FBNeo", "XBOX": "Xbox",
           "EASYRPG": "EasyRPG", "SCUMMVM": "ScummVM", "OPENBOR": "OpenBOR",
           "IDTECH": "id Tech", "SUPERGRAFX": "SuperGrafx",
           "TURBOGRAFX": "TurboGrafx", "COLECOVISION": "ColecoVision",
           "GAMECUBE": "GameCube", "WIIWARE": "WiiWare", "PLAYSTATION":
           "PlayStation", "WONDERSWAN": "WonderSwan", "NEO": "Neo",
           "PC-FX": "PC-FX", "ODYSSEY²": "Odyssey²"}


def title(label):
    """Blackletter in capitals is hard to read: words go to title case,
    abbreviations and model numbers (SNES, PSP, C64, 3DS...) stay."""
    out = []
    for w in label.split():
        if w in SPELLED:
            out.append(SPELLED[w])
        elif w in ACRONYMS or any(c.isdigit() for c in w) or "/" in w \
                or not w.isupper() or not any(c.isalpha() for c in w):
            out.append(w)
        else:
            out.append(w.capitalize())
    return " ".join(out)


def tile(label, top, bot, icon=None, seed=0):
    w, h = W * SS, H * SS
    frame = stone_frame(w, h, seed)
    from PIL import ImageChops
    # the inner face of the window (tympanum): stone a little lighter
    inner = arch_mask(w, h, inset=w * 0.075)
    cut = Image.new("L", (w, h), 0)
    ImageDraw.Draw(cut).rectangle((0, 0, w, h * GLASS_TOP), fill=255)
    inner = ImageChops.multiply(inner, cut)
    face = stone(w, h, (52, 44, 46), seed + 50)
    img = frame.copy()
    img.paste(face, (0, 0), inner)
    sh = inner.filter(ImageFilter.FIND_EDGES).filter(
        ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(5 * SS))
    img.paste(Image.new("RGB", (w, h), (10, 7, 8)), (0, 0),
              ImageChops.multiply(sh.point(lambda v: min(255, v * 2)), inner))
    # the openings: glass in the two lights and the rose
    lights, rose, rc, R = lancet_masks(w, h, big_rose=bool(icon))
    glass = stained_glass(w, h, top, bot, seed)
    img.paste(glass, (0, 0), lights)
    if icon:
        rimg = rose_icon(img.copy(), rc, R, icon, top, bot, seed)
    else:
        rimg = rose_glass(img.copy(), rc, R, top, bot, seed)
    img.paste(rimg, (0, 0), rose)
    # a dark rim round each opening, where glass meets stone
    for m in (lights, rose):
        rim = m.filter(ImageFilter.FIND_EDGES).point(
            lambda v: 255 if v > 30 else 0).filter(ImageFilter.MaxFilter(5))
        img.paste(Image.new("RGB", (w, h), (14, 10, 11)), (0, 0), rim)
    d = ImageDraw.Draw(img)
    # the sill and the plaque
    sill_y = h * GLASS_TOP
    d.rectangle((w * 0.06, sill_y, w * 0.94, sill_y + h * 0.022), fill=(78, 68, 70))
    d.rectangle((w * 0.06, sill_y + h * 0.022, w * 0.94, sill_y + h * 0.03),
                fill=(30, 24, 26))
    label = title(label) if label else label
    if label:
        maxw = w * 0.78
        f = T.fit_font(d, label, maxw, 46, name=CARDO)
        lines = [label]
        words = label.split()
        if (d.textlength(label, font=f) > maxw or f.size < 30 * SS) and \
                len(words) > 1:
            best = None
            for k in range(1, len(words)):
                ls = [" ".join(words[:k]), " ".join(words[k:])]
                f2 = T.fit_font(d, max(ls, key=len), maxw, 40, name=CARDO)
                if not best or f2.size > best[1].size:
                    best = (ls, f2)
            if best and best[1].size > f.size:
                lines, f = best
        lh = f.size * 1.0
        mid = (sill_y + h * 0.03 + h) / 2 - h * 0.012
        y = mid - lh * (len(lines) - 1) / 2 + f.size * 0.33
        for l in lines:   # carved: a dark cut with a light lower edge
            d.text((w / 2, y + 2 * SS), l, font=f, fill=(150, 132, 120), anchor="ms")
            d.text((w / 2, y), l, font=f, fill=(20, 14, 16), anchor="ms")
            d.text((w / 2, y - 0.6 * SS), l, font=f, fill=(236, 226, 212),
                   anchor="ms")
            y += lh
    out = img.convert("RGBA")
    out.putalpha(arch_mask(w, h))
    return out.resize((W, H), Image.LANCZOS)


def background(top):
    """640x360: a deep red glow from above on black, faintly tinted by the
    system's colour, darker at the edges."""
    w, h = 640, 360
    col = mix(mix(BLOOD, top, 0.25), (0, 0, 0), 0.35)
    img = Image.new("RGB", (w, h), (6, 4, 5))
    g = Image.new("L", (w, h), 0)
    ImageDraw.Draw(g).ellipse((-w * 0.1, -h * 0.7, w * 1.1, h * 0.75), fill=255)
    g = g.filter(ImageFilter.GaussianBlur(h * 0.25)).point(
        lambda v: int(v * 0.7))
    img = Image.composite(Image.new("RGB", (w, h), col), img, g)
    rnd = random.Random(3)
    px = img.load()
    for y in range(h):
        for x in range(w):
            n = rnd.randint(-2, 2)
            r, gg, b = px[x, y]
            px[x, y] = (max(0, min(255, r + n)), max(0, min(255, gg + n)),
                        max(0, min(255, b + n)))
    return img


# Duo Tiles' icons, but the Apps menu gets its own here (nine diamonds)
ICONS = dict(T.ICONS, apps="apps")


def main():
    pal = json.load(open(T.PAL))
    every = {k: (p.get("label", ""), T.hexrgb(p["top"]), T.hexrgb(p["bottom"]))
             for k, p in pal.items()}
    for name, (label, src) in T.EXTRA.items():
        if src and src in pal:
            top, bot = T.hexrgb(pal[src]["top"]), T.hexrgb(pal[src]["bottom"])
        else:
            top, bot = T.own_colour(name)
        every.setdefault(name, (label, top, bot))
    work = tempfile.mkdtemp()
    dirs = {k: os.path.join(work, k) for k in ("tiles", "plain", "logo")}
    for p in dirs.values():
        os.makedirs(p)
    for i, (name, (label, top, bot)) in enumerate(sorted(every.items())):
        icon = ICONS.get(name)
        tile(label, top, bot, icon, i).save(
            os.path.join(dirs["tiles"], name + ".png"), compress_level=9)
        if not icon:
            tile("", top, bot, None, i).save(
                os.path.join(dirs["plain"], name + ".png"), compress_level=9)
            # named, with an empty big rose: duo-shelf puts the installed
            # Art Book Next logo in its middle on the Duo
            tile(label, top, bot, "logo", i).save(
                os.path.join(dirs["logo"], name + ".png"), compress_level=9)
    scene = os.path.join(work, "scene.jpg")
    gothic_scene.make(scene)
    shelf = os.path.join(work, "shelf.jpg")      # the bottom screen's
    gothic_shelf.make(shelf)
    dest = os.path.join(THEME, "gothic.tar.gz")
    with tarfile.open(dest, "w:gz") as tar:
        for k, p in dirs.items():
            tar.add(p, arcname=k)
        tar.add(scene, arcname="scene.jpg")
        tar.add(shelf, arcname="shelf.jpg")
    print("%d gothic tiles in %s" % (len(every), dest))


if __name__ == "__main__":
    main()
