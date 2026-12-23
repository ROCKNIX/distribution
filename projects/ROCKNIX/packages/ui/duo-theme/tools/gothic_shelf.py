"""Duo Gothic's backdrop for the bottom screen (duo-shelf): a dark stone
wall under a vault, a tall stained-glass window down each side, and
candle light along the floor. The middle stays dark for the game list.
Original drawing."""
import math, random, sys
from PIL import Image, ImageDraw, ImageFilter, ImageChops

S = 2
LEAD = (14, 9, 11)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def lancet(w, h):
    """A pointed-arch mask w x h."""
    m = Image.new("L", (w, h), 0)
    r = w
    spring = w * 0.866
    a = Image.new("L", (w, h), 0)
    ImageDraw.Draw(a).ellipse((w - r, spring - r, w + r, spring + r), fill=255)
    b = Image.new("L", (w, h), 0)
    ImageDraw.Draw(b).ellipse((-r, spring - r, r, spring + r), fill=255)
    top = ImageChops.darker(a, b).crop((0, 0, w, int(spring) + 1))
    m.paste(top, (0, 0))
    ImageDraw.Draw(m).rectangle((0, spring, w, h), fill=255)
    return m


def window(w, h, seed):
    """Diamond-leaded glass in deep reds and purples, lit in the middle."""
    rnd = random.Random(seed)
    cols = [(110, 12, 24), (70, 10, 44), (130, 30, 26), (48, 8, 36),
            (90, 16, 60), (150, 40, 34)]
    img = Image.new("RGB", (w, h), cols[0])
    d = ImageDraw.Draw(img)
    step = w * 0.26
    n = int((w + h) / step) + 2
    for i in range(-n, n):
        for j in range(-n, n):
            cx, cy = (i - j) * step / 2 + w / 2, (i + j) * step / 2
            if -step < cx < w + step and -step < cy < h + step:
                d.polygon(((cx, cy - step / 2), (cx + step / 2, cy),
                           (cx, cy + step / 2), (cx - step / 2, cy)),
                          fill=cols[rnd.randrange(len(cols))])
    lw = max(3, int(2 * S))
    for k in range(-n, n):
        x = k * step
        d.line((x, 0, x + h, h), fill=LEAD, width=lw)
        d.line((x, 0, x - h, h), fill=LEAD, width=lw)
    lit = Image.new("L", (w, h), 0)
    ImageDraw.Draw(lit).ellipse((-w * 0.2, h * 0.05, w * 1.2, h * 0.75), fill=255)
    lit = lit.filter(ImageFilter.GaussianBlur(w * 0.5))
    return Image.composite(Image.eval(img, lambda v: min(255, int(v * 1.1))),
                           Image.eval(img, lambda v: int(v * 0.35)), lit)


def make(path, W0=1280, H0=1080):
    W, H = W0 * S, H0 * S
    rnd = random.Random(5)
    img = Image.new("RGB", (W, H), (9, 6, 8))
    # stone courses: faint horizontal joints and staggered vertical ones
    d = ImageDraw.Draw(img)
    course = H * 0.055
    for k in range(int(H / course) + 1):
        y = k * course
        d.line((0, y, W, y), fill=(17, 12, 14), width=int(2 * S))
        off = (k % 2) * W * 0.06
        x = -off
        while x < W:
            x += W * rnd.uniform(0.1, 0.16)
            d.line((x, y, x, y + course), fill=(17, 12, 14), width=int(2 * S))
    # a little stone texture
    mott = Image.effect_noise((32, 27), 50).resize((W, H), Image.BICUBIC)
    mott = mott.filter(ImageFilter.GaussianBlur(W * 0.01))
    img = Image.composite(Image.new("RGB", (W, H), (26, 18, 21)), img,
                          mott.point(lambda v: max(0, v - 120)))
    # the vault: a big pointed arch overhead, its ribs lit faintly
    vault = lancet(int(W * 1.05), int(H * 1.4))
    rib = vault.filter(ImageFilter.FIND_EDGES).point(
        lambda v: 255 if v > 30 else 0).filter(ImageFilter.MaxFilter(9))
    big = Image.new("L", (W, H), 0)
    big.paste(rib, (int(-W * 0.025), int(-H * 0.12)))
    img.paste(Image.new("RGB", (W, H), (46, 26, 30)), (0, 0), big)
    # two tall windows, one down each side
    ww, wh = int(W * 0.14), int(H * 0.7)
    for i, x in enumerate((int(W * 0.035), int(W - W * 0.035 - ww))):
        y = int(H * 0.12)
        m = lancet(ww, wh)
        glass = window(ww, wh, 20 + i)
        # deep stone reveal round the window
        reveal = lancet(ww + int(W * 0.03), wh + int(W * 0.03))
        img.paste(Image.new("RGB", reveal.size, (22, 15, 18)),
                  (x - int(W * 0.015), y - int(W * 0.015)), reveal)
        img.paste(glass, (x, y), m)
        rim = m.filter(ImageFilter.FIND_EDGES).point(
            lambda v: 255 if v > 30 else 0).filter(ImageFilter.MaxFilter(5))
        img.paste(Image.new("RGB", m.size, LEAD), (x, y), rim)
        # the window's red light spilling onto the wall
        spill = Image.new("L", (W, H), 0)
        ImageDraw.Draw(spill).ellipse((x - ww, y, x + ww * 2, y + wh * 1.15), fill=255)
        spill = ImageChops.subtract(spill.filter(ImageFilter.GaussianBlur(ww * 0.7)),
                                    Image.new("L", (W, H), 0))
        mask = Image.new("L", (W, H), 0)
        mask.paste(m, (x, y))
        spill = ImageChops.subtract(spill, mask).point(lambda v: int(v * 0.35))
        img = Image.composite(Image.new("RGB", (W, H), (90, 14, 22)), img, spill)
    # candle light along the floor
    floor = Image.new("L", (W, H), 0)
    fd = ImageDraw.Draw(floor)
    for cx in (W * 0.25, W * 0.5, W * 0.75):
        fd.ellipse((cx - W * 0.18, H * 0.86, cx + W * 0.18, H * 1.15), fill=255)
    floor = floor.filter(ImageFilter.GaussianBlur(H * 0.06)).point(lambda v: int(v * 0.4))
    img = Image.composite(Image.new("RGB", (W, H), (110, 48, 20)), img, floor)
    # darker in the middle, where the list goes, and at the very edges
    mid = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mid).ellipse((W * 0.15, H * 0.05, W * 0.85, H * 0.95), fill=255)
    mid = mid.filter(ImageFilter.GaussianBlur(W * 0.12)).point(lambda v: int(v * 0.45))
    img = Image.composite(Image.new("RGB", (W, H), (4, 3, 4)), img, mid)
    img = img.resize((W0, H0), Image.LANCZOS)
    noise = Image.effect_noise((W0, H0), 6).point(lambda v: v - 128 if v > 128 else 0)
    img = ImageChops.add(img, Image.merge("RGB", (noise, noise, noise)))
    img.save(path, quality=90)


if __name__ == "__main__":
    make(sys.argv[1] if len(sys.argv) > 1 else "shelf.jpg")
