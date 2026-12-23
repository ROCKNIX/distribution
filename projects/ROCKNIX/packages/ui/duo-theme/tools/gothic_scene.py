"""Duo Gothic's backdrop: a dark cathedral nave, a rose window, light
beams and two candles. Original drawing, all shapes made here."""
import math, random, sys
from PIL import Image, ImageDraw, ImageFilter, ImageChops



S = 2                       # supersampling
W, H = 1920 * S, 1080 * S
BLOOD = (150, 14, 24)
STONE = (24, 17, 20)
rnd = random.Random(11)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def arch_poly(cx, top, w, h, n=40):
    """Pointed arch outline: x centre, apex y, width, total height."""
    r = w
    spring = top + w * 0.866
    pts = []
    for i in range(n + 1):          # left arc: centre at right spring
        a = math.radians(180 + 60 * i / n)
        pts.append((cx + w / 2 + r * math.cos(a), spring + r * math.sin(a)))
    for i in range(n + 1):          # right arc: centre at left spring
        a = math.radians(300 + 60 * i / n)
        pts.append((cx - w / 2 + r * math.cos(a), spring + r * math.sin(a)))
    pts += [(cx + w / 2, top + h), (cx - w / 2, top + h)]
    return pts



def make(path):
    img = Image.new("RGB", (W, H), (7, 4, 6))
    d = ImageDraw.Draw(img)

    # the far end of the nave, a little lighter, where the window light falls
    glow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(glow).ellipse((W * 0.25, -H * 0.1, W * 0.75, H * 0.75), fill=255)
    glow = glow.filter(ImageFilter.GaussianBlur(W * 0.08)).point(lambda v: int(v * 0.55))
    img = Image.composite(Image.new("RGB", (W, H), (46, 14, 20)), img, glow)
    d = ImageDraw.Draw(img)

    # rows of arches going back to the middle (the nave's arcades)
    vx, vy = W / 2, H * 0.50
    for side in (-1, 1):
        for k in range(7, -1, -1):
            t = (k + 1) / 9.0                  # 1 = near, small = far
            x = vx + side * (W * 0.07 + W * 0.43 * t ** 1.25)
            w = W * 0.05 + W * 0.17 * t ** 1.3
            h = H * 0.28 + H * 0.62 * t ** 1.2
            top = vy - h * 0.55
            shade = mix((10, 6, 8), STONE, 0.25 + 0.6 * (1 - t))
            # the pier (column) in front of each arch
            pw = w * 0.16
            px = x + side * w * 0.58
            d.rectangle((px - pw / 2, top + w * 0.5, px + pw / 2, H * 1.1), fill=mix(shade, (0, 0, 0), 0.35))
            # the arch opening: darker, with a lighter rim
            d.polygon(arch_poly(x, top, w, h), fill=mix(shade, (0, 0, 0), 0.55))
            rim = arch_poly(x, top, w, h)[:-2]          # the arch, not its foot
            d.line(rim, fill=mix(shade, BLOOD, 0.22), width=max(2, int(3 * S * t + 1)))

    # the rose window, high in the middle, glowing deep red
    rc, R = (W / 2, H * 0.47), H * 0.19
    win = Image.new("RGB", (W, H), (0, 0, 0))
    wd = ImageDraw.Draw(win)
    wd.ellipse((rc[0] - R, rc[1] - R, rc[0] + R, rc[1] + R), fill=(70, 8, 16))
    for i in range(16):                       # petals of glass
        a0 = i * 2 * math.pi / 16
        col = [(92, 10, 20), (62, 12, 48), (104, 26, 22), (44, 8, 36)][i % 4]
        p = [(rc[0], rc[1])]
        for j in range(9):
            a = a0 + (j / 8.0) * (2 * math.pi / 16)
            p.append((rc[0] + R * 0.93 * math.cos(a), rc[1] + R * 0.93 * math.sin(a)))
        wd.polygon(p, fill=col)
    # stone tracery over the glass: spokes and rings
    lead = (16, 9, 12)
    for i in range(16):
        a = i * 2 * math.pi / 16
        wd.line((rc[0], rc[1], rc[0] + R * math.cos(a), rc[1] + R * math.sin(a)), fill=lead, width=int(5 * S))
    for rr, wdt in ((R, 14), (R * 0.62, 7), (R * 0.28, 7)):
        wd.ellipse((rc[0] - rr, rc[1] - rr, rc[0] + rr, rc[1] + rr), outline=lead, width=int(wdt * S))
    for i in range(8):                        # small circles between the spokes
        a = (i + 0.5) * 2 * math.pi / 8
        cx, cy = rc[0] + R * 0.8 * math.cos(a), rc[1] + R * 0.8 * math.sin(a)
        rr = R * 0.12
        wd.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=lead, width=int(4 * S))
    wd.ellipse((rc[0] - R * 0.1, rc[1] - R * 0.1, rc[0] + R * 0.1, rc[1] + R * 0.1), fill=(120, 26, 30))
    # light through the glass, brightest in the middle
    lit = Image.new("L", (W, H), 0)
    ImageDraw.Draw(lit).ellipse((rc[0] - R * 0.7, rc[1] - R * 0.7, rc[0] + R * 0.7, rc[1] + R * 0.7), fill=255)
    lit = lit.filter(ImageFilter.GaussianBlur(R * 0.35)).point(lambda v: int(v * 0.35))
    win = Image.composite(Image.new("RGB", (W, H), (200, 70, 60)), win, lit)
    win = win.filter(ImageFilter.GaussianBlur(S * 1.5))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).ellipse((rc[0] - R, rc[1] - R, rc[0] + R, rc[1] + R), fill=255)
    img = Image.composite(win, img, mask)
    # its glow on the stone round it
    halo = Image.new("L", (W, H), 0)
    ImageDraw.Draw(halo).ellipse((rc[0] - R * 1.9, rc[1] - R * 1.9, rc[0] + R * 1.9, rc[1] + R * 1.9), fill=255)
    halo = ImageChops.subtract(halo.filter(ImageFilter.GaussianBlur(R * 0.45)), mask)
    img = Image.composite(Image.new("RGB", (W, H), (110, 16, 26)), img, halo.point(lambda v: int(v * 0.45)))

    # light falling from the window in soft beams
    beams = Image.new("L", (W, H), 0)
    bd = ImageDraw.Draw(beams)
    for k in (-2, -1, 0, 1, 2):
        x0 = rc[0] + k * R * 0.35
        bd.polygon(((x0 - R * 0.10, rc[1]), (x0 + R * 0.10, rc[1]),
                    (x0 + k * W * 0.07 + W * 0.05, H), (x0 + k * W * 0.07 - W * 0.05, H)), fill=26)
    beams = beams.filter(ImageFilter.GaussianBlur(W * 0.02))
    img = Image.composite(Image.new("RGB", (W, H), (170, 60, 64)), img, beams)

    # two candles low in the corners, with a warm glow
    d = ImageDraw.Draw(img)
    for cx in (W * 0.07, W * 0.93):
        base_y = H * 0.875
        lightm = Image.new("L", (W, H), 0)
        ImageDraw.Draw(lightm).ellipse((cx - H * 0.16, base_y - H * 0.2, cx + H * 0.16, base_y + H * 0.06), fill=255)
        lightm = lightm.filter(ImageFilter.GaussianBlur(H * 0.08)).point(lambda v: int(v * 0.4))
        img = Image.composite(Image.new("RGB", (W, H), (120, 52, 20)), img, lightm)
        d = ImageDraw.Draw(img)
        for dx, hh in ((-H * 0.028, 0.06), (0, 0.085), (H * 0.028, 0.05)):
            x = cx + dx
            top = base_y - H * hh
            cw = H * 0.009
            d.rectangle((x - cw, top, x + cw, base_y), fill=(196, 178, 150))
            d.rectangle((x - cw, top, x - cw * 0.3, base_y), fill=(160, 140, 116))
            fl = Image.new("L", (W, H), 0)
            ImageDraw.Draw(fl).ellipse((x - cw * 0.8, top - H * 0.04, x + cw * 0.8, top - H * 0.004), fill=255)
            fl = fl.filter(ImageFilter.GaussianBlur(S * 3))
            img = Image.composite(Image.new("RGB", (W, H), (255, 196, 110)), img, fl)
            d = ImageDraw.Draw(img)
            d.line((x, top, x, top - H * 0.008), fill=(40, 30, 24), width=int(2 * S))
        d.rectangle((cx - H * 0.055, base_y, cx + H * 0.055, base_y + H * 0.01), fill=(36, 26, 22))

    # a dark vignette so the edges fall away, and a little grain
    vig = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vig).ellipse((-W * 0.15, -H * 0.25, W * 1.15, H * 1.2), fill=255)
    vig = ImageChops.invert(vig.filter(ImageFilter.GaussianBlur(W * 0.07))).point(lambda v: int(v * 0.85))
    img = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), img, vig)
    img = img.resize((1920, 1080), Image.LANCZOS)
    noise = Image.effect_noise((1920, 1080), 6).point(lambda v: v - 128 if v > 128 else 0)
    img = ImageChops.add(img, Image.merge("RGB", (noise, noise, noise)))
    img.save(path, quality=90)


if __name__ == "__main__":
    make(sys.argv[1] if len(sys.argv) > 1 else "scene.jpg")
