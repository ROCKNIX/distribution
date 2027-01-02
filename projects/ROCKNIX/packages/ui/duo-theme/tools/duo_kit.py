"""Shared bits for the Duo themes' art generators (quest.py, jump.py,
trainer.py): the list of systems with their colours and names, the icon
shapes, writing the theme file, and packing the art."""
import json
import os
import tarfile
import tempfile

import tiles as T           # palette, extra systems, icons, colours
import gothic as GO         # the icon shapes (gothic_icon) and title case

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)

ICONS = dict(T.ICONS, apps="apps")


def systems():
    """[(index, name, label, top, bottom)] for every system, sorted."""
    pal = json.load(open(T.PAL))
    every = {k: (p.get("label", ""), T.hexrgb(p["top"]), T.hexrgb(p["bottom"]))
             for k, p in pal.items()}
    for name, (label, src) in T.EXTRA.items():
        if src and src in pal:
            top, bot = T.hexrgb(pal[src]["top"]), T.hexrgb(pal[src]["bottom"])
        else:
            top, bot = T.own_colour(name)
        every.setdefault(name, (label, top, bot))
    return [(i, n) + every[n] for i, n in enumerate(sorted(every))]


def title(label):
    """Title case with the usual short names kept (SNES, Game Boy...)."""
    return GO.title(label)


def icon_mask(icon, cx, cy, r, size):
    """The icon's shape as an L mask (white = icon)."""
    return GO.gothic_icon(icon, cx, cy, r, size)[0]


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def vivid(c, lum=0.55, sat=0.75):
    """The colour's hue at a set lightness and saturation."""
    import colorsys
    h, l, s = colorsys.rgb_to_hls(*[v / 255.0 for v in c])
    if s < 0.08:            # grey systems: keep them grey
        sat = s
    r, g, b = colorsys.hls_to_rgb(h, lum, max(sat, 0) if s >= 0.08 else s)
    return (int(r * 255), int(g * 255), int(b * 255))


def make_all(theme_dir, tar_name, tile, extras=(), quantize=None):
    """Draws every tile with tile(label, top, bot, icon, seed, logo) into
    tiles/ (named, with icon or ornament) and logo/ (named, logo spot
    left empty: duo-shelf --logo-tiles puts the installed logo there on
    the Duo), runs extras [(file name, maker(path))], packs it all."""
    work = tempfile.mkdtemp()
    for d in ("tiles", "logo"):
        os.makedirs(os.path.join(work, d))

    def save(img, path):
        if quantize:
            img = img.quantize(quantize, method=2, dither=0)
        img.save(path, optimize=False, compress_level=9)
    n = 0
    for i, name, label, top, bot in systems():
        icon = ICONS.get(name)
        save(tile(label, top, bot, icon, i, False),
             os.path.join(work, "tiles", name + ".png"))
        if not icon and not name.startswith("_"):
            save(tile(label, top, bot, None, i, True),
                 os.path.join(work, "logo", name + ".png"))
        n += 1
    for fname, maker in extras:
        maker(os.path.join(work, fname))
    dest = os.path.join(theme_dir, tar_name)
    with tarfile.open(dest, "w:gz") as tar:
        for d in ("tiles", "logo"):
            tar.add(os.path.join(work, d), arcname=d)
        for fname, _ in extras:
            tar.add(os.path.join(work, fname), arcname=fname)
    print("%d tiles in %s (%.1f MB)" % (n, dest,
                                         os.path.getsize(dest) / 1e6))


THEME_XML = os.path.join(HERE, "theme-template.xml")


def write_theme(theme_dir, **v):
    """theme.xml from the shared template with this theme's values."""
    s = open(THEME_XML).read()
    for k, val in v.items():
        s = s.replace("@" + k + "@", str(val))
    assert "@" not in s.replace("@@", ""), [l for l in s.splitlines()
                                             if "@" in l][:3]
    with open(os.path.join(theme_dir, "theme.xml"), "w") as f:
        f.write(s)
