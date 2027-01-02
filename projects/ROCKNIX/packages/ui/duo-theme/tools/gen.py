#!/usr/bin/env python3
"""Generates the Duo drawer's per-system pictures and colours.

Each system gets a colour pair, a backdrop (night scene + its picture)
and an icon for the drawer on the bottom screen.

    python3 tools/gen.py            # writes duo-shelf/art, palette.json
                                    # and art.tar.gz (unpacked at build)

To add a system: add a line to SYSTEMS and run it again.
"""
import json
import os
import sys
import zlib


from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import art  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHELF = os.path.join(ROOT, "duo-shelf")
ART = os.path.join(SHELF, "art")
FONT = os.path.join(SHELF, "fonts", "Inter-Bold.otf")

# es system name: (carousel label, top colour, bottom colour)
SYSTEMS = {
    # Nintendo
    "nes":          ("NES",        "#d83a3a", "#3a0d12"),
    "famicom":      ("FAMICOM",    "#c8343c", "#360b14"),
    "fds":          ("DISK SYSTEM","#d9a21b", "#3b2306"),
    "snes":         ("SNES",       "#7b5cd6", "#1c1240"),
    "sfc":          ("SUPER FAMICOM","#6d5fd0", "#191444"),
    "n64":          ("N64",        "#22a35a", "#06301a"),
    "gb":           ("GAME BOY",   "#8fae2a", "#1e2a06"),
    "gbc":          ("GB COLOR",   "#d6409a", "#3a0c2a"),
    "gba":          ("GBA",        "#5b4fe0", "#141046"),
    "nds":          ("NDS",        "#9aa4b8", "#1e2230"),
    "3ds":          ("3DS",        "#e0333f", "#3e0a10"),
    "virtualboy":   ("VIRTUAL BOY","#e0252f", "#2a0406"),
    "gamecube":     ("GAMECUBE",   "#6a4cc4", "#170f38"),
    "gc":           ("GAMECUBE",   "#6a4cc4", "#170f38"),
    "wii":          ("WII",        "#2fb5e6", "#082c3e"),
    "wiiu":         ("WII U",      "#1f9fd6", "#062a3a"),
    "switch":       ("SWITCH",     "#e6413a", "#3a0d0b"),
    "pokemini":     ("POKÉMON MINI","#e5c21f", "#3a2f06"),
    # Sega
    "mastersystem": ("MASTER SYSTEM","#e03a3a", "#300808"),
    "megadrive":    ("MEGA DRIVE", "#2b6fe0", "#0a1a40"),
    "genesis":      ("GENESIS",    "#2b6fe0", "#0a1a40"),
    "segacd":       ("SEGA CD",    "#3c8ad8", "#0c2140"),
    "sega32x":      ("32X",        "#d6a21c", "#3a2a06"),
    "saturn":       ("SATURN",     "#5a6a86", "#121722"),
    "dreamcast":    ("DREAMCAST",  "#f07a1c", "#3e1a04"),
    "gamegear":     ("GAME GEAR",  "#3046b8", "#0a1036"),
    "sg-1000":      ("SG-1000",    "#c83a50", "#2e0a12"),
    "naomi":        ("NAOMI",      "#e9862c", "#3a1e06"),
    "atomiswave":   ("ATOMISWAVE", "#2ab8a0", "#06302a"),
    # Sony
    "psx":          ("PLAYSTATION","#8a94a6", "#1a1e28"),
    "ps2":          ("PS2",        "#2f5bd6", "#0a1440"),
    "psp":          ("PSP",        "#3a3f4c", "#0c0d12"),
    "psvita":       ("PS VITA",    "#2c7ad6", "#08203c"),
    "ps3":          ("PS3",        "#4c5564", "#0e1016"),
    # NEC / SNK / others
    "pcengine":     ("PC ENGINE",  "#e05a2a", "#3a1408"),
    "tg16":         ("TURBOGRAFX", "#e05a2a", "#3a1408"),
    "pcenginecd":   ("PCE CD",     "#d64c3c", "#360f0c"),
    "pcfx":         ("PC-FX",      "#b0408a", "#2c0c22"),
    "supergrafx":   ("SUPERGRAFX", "#d0503a", "#330e0a"),
    "neogeo":       ("NEO GEO",    "#d8b020", "#382c04"),
    "neogeocd":     ("NEO GEO CD", "#c99e1a", "#342804"),
    "ngp":          ("NGP",        "#4a8ad0", "#0c2036"),
    "ngpc":         ("NGP COLOR",  "#3aa0d8", "#082a3c"),
    "wonderswan":   ("WONDERSWAN", "#9aa0b0", "#1e2028"),
    "wonderswancolor": ("WS COLOR", "#4fbad0", "#08303a"),
    "3do":          ("3DO",        "#d6b41c", "#382e04"),
    "jaguar":       ("JAGUAR",     "#d03030", "#2e0606"),
    "lynx":         ("LYNX",       "#e0a020", "#3a2604"),
    "atari2600":    ("ATARI 2600", "#c8642a", "#341808"),
    "atari5200":    ("ATARI 5200", "#b8602e", "#30180a"),
    "atari7800":    ("ATARI 7800", "#b8542e", "#2e140a"),
    "atari800":     ("ATARI 800",  "#a0582e", "#2a160a"),
    "atarist":      ("ATARI ST",   "#5a7a9a", "#141c26"),
    "colecovision": ("COLECOVISION","#3a6ad0", "#0c1a3a"),
    "intellivision":("INTELLIVISION","#c8a040", "#30260c"),
    "vectrex":      ("VECTREX",    "#3ad0e0", "#06262c"),
    "odyssey2":     ("ODYSSEY²",   "#c0303a", "#2c080c"),
    # computers
    "c64":          ("C64",        "#7a6ad8", "#1a1440"),
    "amiga":        ("AMIGA",      "#e04a3a", "#380e0a"),
    "amiga500":     ("AMIGA 500",  "#e04a3a", "#380e0a"),
    "amiga1200":    ("AMIGA 1200", "#d8443e", "#360c0c"),
    "amigacd32":    ("CD32",       "#c83e4a", "#300a10"),
    "msx":          ("MSX",        "#3a8ae0", "#0a2240"),
    "msx2":         ("MSX2",       "#3a7ae0", "#0a1e40"),
    "zxspectrum":   ("ZX SPECTRUM","#e04a8a", "#360c22"),
    "amstradcpc":   ("AMSTRAD CPC","#2ac070", "#063018"),
    "x68000":       ("X68000",     "#7a8090", "#181a20"),
    "pc98":         ("PC-98",      "#6a90b8", "#141e2a"),
    "dos":          ("DOS",        "#3a4a5a", "#0a0e12"),
    "pc":           ("PC",         "#3a4a5a", "#0a0e12"),
    # arcade
    "arcade":       ("ARCADE",     "#f0402a", "#3a0a06"),
    "mame":         ("MAME",       "#e83a3a", "#360a0a"),
    "fbneo":        ("FBNEO",      "#f05a2a", "#3a1206"),
    "cps1":         ("CPS1",       "#e0402a", "#340c06"),
    "cps2":         ("CPS2",       "#d04a8a", "#300c22"),
    "cps3":         ("CPS3",       "#8a4ad0", "#1e0c34"),
    "daphne":       ("LASERDISC",  "#c0c4d0", "#20222a"),
    # misc
    "scummvm":      ("SCUMMVM",    "#2ab05a", "#062c16"),
    "pico-8":       ("PICO-8",     "#ff4d6d", "#3a0a16"),
    "pico8":        ("PICO-8",     "#ff4d6d", "#3a0a16"),
    "tic-80":       ("TIC-80",     "#3ac0a0", "#06302a"),
    "ports":        ("PORTS",      "#e08a2a", "#381e06"),
    "openbor":      ("OPENBOR",    "#d05a2a", "#321206"),
    "easyrpg":      ("EASYRPG",    "#4ab06a", "#0c2c18"),
    "doom":         ("DOOM",       "#c0301c", "#2c0804"),
    "moonlight":    ("MOONLIGHT",  "#4a6ad8", "#0e1640"),
    "imageviewer":  ("GALLERY",    "#30b8a0", "#062e28"),
    "mplayer":      ("MEDIA",      "#30a0d8", "#06263a"),
    "favorites":    ("FAVORITES",  "#e8b820", "#3a2c04"),
    "recent":       ("RECENT",     "#4ac0e0", "#082c38"),
    "collections":  ("COLLECTIONS","#a05ad8", "#240c3a"),
    "all":          ("ALL GAMES",  "#7a86a0", "#161a24"),
    "tools":        ("TOOLS",      "#5c6680", "#10131c"),
}
DEFAULT = ("", "#3c4a8a", "#0b1026")


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

# Your own art, used instead of the generated pictures when present:
#   custom/hero/<system>.png   picture on the drawer's backdrop and icon
CUSTOM = os.path.join(ROOT, "custom")


def custom(kind, name):
    p = os.path.join(CUSTOM, kind, name + ".png")
    return p if os.path.exists(p) else None


def picture(name, top):
    """The system's hero picture: yours if you added one, else ours."""
    p = custom("hero", name)
    if p:
        src = Image.open(p).convert("RGBA")
        k = 1000 / max(src.size)
        src = src.resize((max(1, int(src.width * k)),
                          max(1, int(src.height * k))), Image.LANCZOS)
        out = Image.new("RGBA", (1000, 1000), (0, 0, 0, 0))
        out.alpha_composite(src, ((1000 - src.width) // 2,
                                  (1000 - src.height) // 2))
        return out
    return art.illustration(name, top)


SH_W, SH_H = 800, 600


def shelf_backdrop(name, top, bot):
    """Bottom screen backdrop (4:3): darker, scene + faded picture."""
    col = Image.new("RGB", (1, SH_H))
    px = col.load()
    a, b = mix3(top, bot, 0.35), bot
    for y in range(SH_H):
        f = y / (SH_H - 1)
        f = f * f * (3 - 2 * f)
        px[0, y] = tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3))
    img = col.resize((SH_W, SH_H), Image.NEAREST).convert("RGBA")
    img.alpha_composite(art.scene((SH_W, SH_H), a, bot,
                                  zlib.crc32((name or "_").encode()) + 1,
                                  moon=False))
    if name is not None:
        s = SH_H * 0.46
        art.place(img, picture(name, top),
                  (SH_W * 0.60, SH_H * 0.47, s, s), angle=8, alpha=0.35,
                  shadow=False)
    return img.convert("RGB")


def mix3(a, b, f):
    return tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3))


def icon(name, top):
    pic = picture(name, top).resize((220, 220), Image.LANCZOS)
    out = Image.new("RGBA", (240, 240), (0, 0, 0, 0))
    art.place(out, pic, (10, 6, 220, 220), shadow=True)
    return out


def main():
    shdir = os.path.join(ART, "shelf")
    icdir = os.path.join(ART, "icon")
    os.makedirs(shdir, exist_ok=True)
    os.makedirs(icdir, exist_ok=True)
    palette = {}
    for name, (label, top, bot) in SYSTEMS.items():
        t, b = rgb(top), rgb(bot)
        palette[name] = {"label": label, "top": top, "bottom": bot}
        shelf_backdrop(name, t, b).save(os.path.join(shdir, name + ".jpg"),
                                        quality=90)
        icon(name, t).save(os.path.join(icdir, name + ".png"))
        sys.stdout.write(".")
        sys.stdout.flush()
    shelf_backdrop(None, rgb(DEFAULT[1]), rgb(DEFAULT[2])).save(
        os.path.join(shdir, "_default.jpg"), quality=90)
    palette["_default"] = {"label": "", "top": DEFAULT[1],
                           "bottom": DEFAULT[2]}
    with open(os.path.join(SHELF, "palette.json"), "w") as f:
        json.dump(palette, f, indent=1, ensure_ascii=False)
    # pack the pictures for the build (package.mk unpacks art.tar.gz)
    import tarfile
    with tarfile.open(os.path.join(ROOT, "art.tar.gz"), "w:gz") as t:
        t.add(ART, arcname="art")
    print("\n%d systems, art.tar.gz written" % len(SYSTEMS))


if __name__ == "__main__":
    main()
