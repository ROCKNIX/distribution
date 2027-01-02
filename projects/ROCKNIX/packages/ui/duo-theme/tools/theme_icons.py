"""Menu, battery and Wi-Fi icons for Duo Quest, Duo Jump and Duo Trainer,
made from the Duo Gothic and Duo Tiles sets (es-theme-duo-*/icons):

  Quest    the gothic shapes, gold where they were red
  Jump     the rounded Tiles shapes with chunkier lines
  Trainer  the Jump shapes redrawn as 20 x 20 pixel icons

Run:  python3 tools/theme_icons.py"""
import io
import os
import re
import subprocess
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import duo_kit as K          # noqa: E402

GOTHIC = os.path.join(K.PKG, "es-theme-duo-gothic", "icons")
TILES = os.path.join(K.PKG, "es-theme-duo-tiles", "icons")


def svgs(d):
    for f in sorted(os.listdir(d)):
        if f.endswith(".svg"):
            s = open(os.path.join(d, f)).read()
            yield f, re.sub(r"<metadata>.*?</metadata>", "", s, flags=re.S)


def out(theme, name, text):
    d = os.path.join(K.PKG, theme, "icons")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "w") as f:
        f.write(text)


def quest():
    for f, s in svgs(GOTHIC):
        out("es-theme-duo-quest", f, s.replace("#ff3b3b", "#e8b84a"))


def jump():
    for f, s in svgs(TILES):
        s = re.sub(r'stroke-width="(\d+(?:\.\d+)?)"',
                   lambda m: 'stroke-width="%g"' % (float(m.group(1)) * 1.35),
                   s)
        out("es-theme-duo-jump", f, s)


def pixel(svg, n=16):
    """The icon on an n x n grid: white pixels, red where it was red."""
    png = subprocess.run(["rsvg-convert", "-w", str(n * 4), "-h", str(n * 4)],
                         input=svg.encode(), capture_output=True).stdout
    im = Image.open(io.BytesIO(png)).convert("RGBA").resize((n, n), Image.BOX)
    rects = []
    for y in range(n):
        for x in range(n):
            r, g, b, a = im.getpixel((x, y))
            if a < 110:
                continue
            col = "#ff3b3b" if (r > 180 and g < 130 and b < 130) else "#fff"
            rects.append('<rect x="%d" y="%d" width="1" height="1" '
                         'fill="%s"/>' % (x, y, col))
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" '
            'shape-rendering="crispEdges">%s</svg>\n' % (n, n, "".join(rects)))


def chunky(s, k=1.35):
    return re.sub(r'stroke-width="(\d+(?:\.\d+)?)"',
                  lambda m: 'stroke-width="%g"' % (float(m.group(1)) * k), s)


def trainer():
    for f, s in svgs(TILES):
        out("es-theme-duo-trainer", f, pixel(chunky(s, 1.45), 20))


if __name__ == "__main__":
    quest()
    jump()
    trainer()
    print("icons made")
