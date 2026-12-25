#!/usr/bin/env python3
"""duo-shelf: the bottom-screen game drawer of the Retroid Pocket Duo.

Retroid Pocket Duo (ELIZA). EmulationStation runs on the top screen
with any theme and only slides between systems and tools. This program
fills the bottom screen with the games of whichever system is
highlighted up there, in that system's own colours.

  touch    drag to scroll, tap a game to start it, hold a game for
           its options (emulator, core, ...) on the top screen,
           up/down buttons on the right page the list,
           tap or drag the rail between them to jump
  pad      d-pad up/down moves the selector (hold to repeat),
           L1/R1 page, A starts the selected game, Select opens its
           options (emulator, core, ...) on the top screen,
           right stick scrolls
  Return   one step back, whatever runs: closes the top screen's menu,
           popup or text bar; in a game, quits back to the list
  Home     home, whatever runs: quits a game, closes every menu and
           goes back to the first system and the top of the list
           (both act on a tap: held with another button, as a hotkey
           combo, they do nothing)

Behind the list the drawer shows the top screen's own picture: once
the carousel rests on a system it takes a screenshot of the top screen
(kwin-screenshot), softens and darkens it, and keeps it per system.
Where that isn't possible, it uses the theme's artwork, else its own.

Text boxes (search, Wi-Fi password, ...): with the ES keyboard patch,
ES shows a slim text bar on the top screen and writes
/run/duo-ui/keyboard; this program then swaps the game list for a
keyboard and sends the keys to ES through the /run/duo-ui/keys FIFO.

  keyboard  tap keys, or d-pad + A; B backspace, X space, Y shift,
            L1 letters/symbols, Start OK, Select cancel

It talks to ES through ES's local web API (DUO_API), learns the
highlighted system from /run/duo-ui/system (written by ES's
system-selected script) and hides itself while /run/duo-ui/game
exists. While it runs, /run/duo-ui/active tells the patched ES to
keep the top screen to sliding and the Start menu; while a menu is
open there (/run/duo-ui/menu) this screen pauses and leaves the pad
to the menu. While ES's screensaver runs (/run/duo-ui/screensaver)
this screen goes dark, backlight off; a touch or button wakes both.

Environment:
  DUO_API      ES web API, default http://127.0.0.1:1234
  DUO_RUN      state folder, default /run/duo-ui
  DUO_DISPLAY  SDL display index of the bottom screen, or part of its
               name (default: the smaller of the two screens)
  DUO_PAD      evdev node of the gamepad (default: name has "Gamepad")
  DUO_OK       evdev key code of A, starts a game (default 0x131: the
               Duo's A is BTN_EAST, as in its ES and SDL mappings)
  DUO_OPTIONS  evdev key code that opens a game's options (default
               0x13a, Select)
  DUO_BACK, DUO_X, DUO_Y  evdev codes of B, X, Y for the keyboard
               (defaults 0x130, 0x133, 0x134)
  DUO_HOME, DUO_RETURN  evdev codes of Home and Return (defaults
               0x13c BTN_MODE, 0x116 BTN_BACK; InputPlumber's KEY_F1
               also counts as Return)
  DUO_MIRROR   "0" turns the top-screen picture off
  DUO_TOP_OUTPUT  KWin output of the top screen (default: the one that
               isn't DEVICE_SECOND_SCREEN, e.g. DSI-1)
  DUO_STICK    evdev axis of the scroll stick (default 4, ABS_RY)
  DUO_PALETTE  colour file, default next to this program or
               /usr/share/duo-shelf/palette.json
  DUO_FONTS    folder with Inter-*.otf, default /usr/share/duo-shelf/fonts
  DUO_ART      folder with the backdrops and icons, default
               /usr/share/duo-shelf/art
  DUO_LOOK     "theme" (default): follow the active ES theme where it
               offers artwork, logos, colours and fonts; "own": always
               use the drawer's own look
  DUO_DEBUG    print pad events
  DUO_SHOT     save the screen to this .bmp after a few seconds, then go on
"""
import atexit
import colorsys
import ctypes
import fcntl
import glob
import json
import math
import os
import signal
import struct
import sys
import threading
import time
import urllib.parse
import urllib.request
import zlib

API = os.environ.get("DUO_API", "http://127.0.0.1:1234")
RUN = os.environ.get("DUO_RUN", "/run/duo-ui")
SYSTEM_FILE = RUN + "/system"
ACTIVE_FILE = RUN + "/active"
GAME_FILE = RUN + "/game"
MENU_FILE = RUN + "/menu"
SAVER_FILE = RUN + "/screensaver"
HERE = os.path.dirname(os.path.abspath(__file__))
DEBUG = bool(os.environ.get("DUO_DEBUG"))
WEB = urllib.request.build_opener(urllib.request.ProxyHandler({}))

# ================================================================= SDL2


def load(*names):
    for n in names:
        try:
            return ctypes.CDLL(n)
        except OSError:
            pass
    return None


SDL = load("libSDL2-2.0.so.0", "libSDL2.so")
TTF = load("libSDL2_ttf-2.0.so.0", "libSDL2_ttf.so")
IMG = load("libSDL2_image-2.0.so.0", "libSDL2_image.so")
if SDL is None:
    sys.exit("duo-shelf: SDL2 not found")

c_int, c_u32, c_u8 = ctypes.c_int, ctypes.c_uint32, ctypes.c_uint8
c_ptr, c_str = ctypes.c_void_p, ctypes.c_char_p


class Rect(ctypes.Structure):
    _fields_ = [("x", c_int), ("y", c_int), ("w", c_int), ("h", c_int)]


class Colour(ctypes.Structure):
    _fields_ = [("r", c_u8), ("g", c_u8), ("b", c_u8), ("a", c_u8)]


class Surface(ctypes.Structure):
    _fields_ = [("flags", c_u32), ("format", c_ptr),
                ("w", c_int), ("h", c_int)]


p_int, p_rect = ctypes.POINTER(c_int), ctypes.POINTER(Rect)


def bind(lib, name, res, *args):
    f = getattr(lib, name)
    f.restype, f.argtypes = res, list(args)
    return f


sdl_init = bind(SDL, "SDL_Init", c_int, c_u32)
sdl_quit = bind(SDL, "SDL_Quit", None)
sdl_hint = bind(SDL, "SDL_SetHint", c_int, c_str, c_str)
sdl_error = bind(SDL, "SDL_GetError", c_str)
num_displays = bind(SDL, "SDL_GetNumVideoDisplays", c_int)
display_bounds = bind(SDL, "SDL_GetDisplayBounds", c_int, c_int, p_rect)
display_name = bind(SDL, "SDL_GetDisplayName", c_str, c_int)
window_display = bind(SDL, "SDL_GetWindowDisplayIndex", c_int, c_ptr)
set_fullscreen = bind(SDL, "SDL_SetWindowFullscreen", c_int, c_ptr, c_u32)
set_window_pos = bind(SDL, "SDL_SetWindowPosition", None, c_ptr, c_int, c_int)
create_window = bind(SDL, "SDL_CreateWindow", c_ptr,
                     c_str, c_int, c_int, c_int, c_int, c_u32)
show_window = bind(SDL, "SDL_ShowWindow", None, c_ptr)
hide_window = bind(SDL, "SDL_HideWindow", None, c_ptr)
show_cursor = bind(SDL, "SDL_ShowCursor", c_int, c_int)
create_renderer = bind(SDL, "SDL_CreateRenderer", c_ptr, c_ptr, c_int, c_u32)
output_size = bind(SDL, "SDL_GetRendererOutputSize", c_int,
                   c_ptr, p_int, p_int)
draw_colour = bind(SDL, "SDL_SetRenderDrawColor", c_int,
                   c_ptr, c_u8, c_u8, c_u8, c_u8)
blend_mode = bind(SDL, "SDL_SetRenderDrawBlendMode", c_int, c_ptr, c_int)
clear = bind(SDL, "SDL_RenderClear", c_int, c_ptr)
fill_rect = bind(SDL, "SDL_RenderFillRect", c_int, c_ptr, p_rect)
clip_rect = bind(SDL, "SDL_RenderSetClipRect", c_int, c_ptr, p_rect)
render_copy = bind(SDL, "SDL_RenderCopy", c_int, c_ptr, c_ptr, p_rect, p_rect)
present = bind(SDL, "SDL_RenderPresent", None, c_ptr)
wait_event = bind(SDL, "SDL_WaitEventTimeout", c_int, c_ptr, c_int)
tex_from_surface = bind(SDL, "SDL_CreateTextureFromSurface",
                        c_ptr, c_ptr, c_ptr)
tex_query = bind(SDL, "SDL_QueryTexture", c_int,
                 c_ptr, c_ptr, c_ptr, p_int, p_int)
tex_alpha = bind(SDL, "SDL_SetTextureAlphaMod", c_int, c_ptr, c_u8)
tex_free = bind(SDL, "SDL_DestroyTexture", None, c_ptr)
surf_free = bind(SDL, "SDL_FreeSurface", None, c_ptr)
surf_new = bind(SDL, "SDL_CreateRGBSurfaceWithFormat", c_ptr,
                c_u32, c_int, c_int, c_int, c_u32)
blit_scaled = bind(SDL, "SDL_UpperBlitScaled", c_int,
                   c_ptr, p_rect, c_ptr, p_rect)
try:  # SDL 2.0.16+: smooth downscaling for the soft top-screen picture
    stretch_linear = bind(SDL, "SDL_SoftStretchLinear", c_int,
                          c_ptr, p_rect, c_ptr, p_rect)
except AttributeError:
    stretch_linear = None
convert_surface = bind(SDL, "SDL_ConvertSurfaceFormat", c_ptr,
                       c_ptr, c_u32, c_u32)
rw_mem = bind(SDL, "SDL_RWFromConstMem", c_ptr, c_str, c_int)
rw_file = bind(SDL, "SDL_RWFromFile", c_ptr, c_str, c_str)
read_pixels = bind(SDL, "SDL_RenderReadPixels", c_int,
                   c_ptr, p_rect, c_u32, c_ptr, c_int)
save_bmp = bind(SDL, "SDL_SaveBMP_RW", c_int, c_ptr, c_ptr, c_int)
load_bmp = bind(SDL, "SDL_LoadBMP_RW", c_ptr, c_ptr, c_int)
if IMG is not None:
    img_load = bind(IMG, "IMG_Load_RW", c_ptr, c_ptr, c_int)
    img_load_file = bind(IMG, "IMG_Load", c_ptr, c_str)
    try:  # SDL2_image 2.6+: render SVGs at the size we need
        img_load_svg = bind(IMG, "IMG_LoadSizedSVG_RW", c_ptr,
                            c_ptr, c_int, c_int)
    except AttributeError:
        img_load_svg = None
if TTF is not None:
    ttf_init = bind(TTF, "TTF_Init", c_int)
    ttf_open = bind(TTF, "TTF_OpenFont", c_ptr, c_str, c_int)
    ttf_render = bind(TTF, "TTF_RenderUTF8_Blended", c_ptr,
                      c_ptr, c_str, Colour)
    ttf_size = bind(TTF, "TTF_SizeUTF8", c_int, c_ptr, c_str, p_int, p_int)

INIT_VIDEO = 0x20
WIN_FLAGS = 0x1001 | 0x2000          # fullscreen desktop, high dpi
WIN_POS_ON = 0x1FFF0000              # SDL_WINDOWPOS_UNDEFINED_DISPLAY(n)
ARGB8888 = 0x16362004
EV_QUIT, EV_KEYDOWN = 0x100, 0x300
EV_MOTION, EV_MDOWN, EV_MUP = 0x400, 0x401, 0x402
EV_FDOWN, EV_FUP, EV_FMOTION = 0x700, 0x701, 0x702
TOUCH_EVENTS = (EV_FDOWN, EV_FUP, EV_FMOTION, EV_MDOWN, EV_MUP, EV_MOTION)
TOUCH_MOUSE_ID = 0xFFFFFFFF


def size_of(ren):
    w, h = c_int(), c_int()
    output_size(ren, ctypes.byref(w), ctypes.byref(h))
    return w.value, h.value


def fill(ren, col, x, y, w, h):
    if w <= 0 or h <= 0:
        return
    a = col[3] if len(col) > 3 else 255
    draw_colour(ren, col[0], col[1], col[2], a)
    fill_rect(ren, ctypes.byref(Rect(int(x), int(y), int(w), int(h))))


def rounded(ren, col, x, y, w, h, r):
    """Filled rectangle with rounded corners, from horizontal spans."""
    x, y, w, h = int(x), int(y), int(w), int(h)
    r = int(max(0, min(r, w // 2, h // 2)))
    if r == 0:
        fill(ren, col, x, y, w, h)
        return
    fill(ren, col, x, y + r, w, h - 2 * r)
    for k in range(r):
        dy = r - k - 0.5
        inset = r - int(round((r * r - dy * dy) ** 0.5))
        fill(ren, col, x + inset, y + k, w - 2 * inset, 1)
        fill(ren, col, x + inset, y + h - 1 - k, w - 2 * inset, 1)


def _inset(r, k):
    """How far a rounded corner of radius r is cut in on scanline k."""
    if k >= r:
        return 0
    dy = r - k - 0.5
    return r - int(round((r * r - dy * dy) ** 0.5))


def outline(ren, col, x, y, w, h, r, t):
    """A rounded ring t pixels thick, from horizontal spans."""
    x, y, w, h, t = int(x), int(y), int(w), int(h), max(1, int(t))
    r = int(max(0, min(r, w // 2, h // 2)))
    ri = max(0, r - t)
    for k in range(h):
        kk = min(k, h - 1 - k)
        a = _inset(r, kk)
        if kk < t:  # top and bottom edges: the whole span
            fill(ren, col, x + a, y + k, w - 2 * a, 1)
            continue
        b = t + _inset(ri, kk - t)
        fill(ren, col, x + a, y + k, b - a, 1)
        fill(ren, col, x + w - b, y + k, b - a, 1)


def glow(ren, col, x, y, w, h, r, size, strength):
    """A soft halo around a rounded box: rings fading outwards."""
    steps = max(1, int(size))
    for s in range(steps, 0, -1):
        a = int(strength * (1.0 - s / (steps + 1.0)) ** 1.6)
        if a > 0:
            outline(ren, col + (a,), x - s, y - s, w + 2 * s, h + 2 * s,
                    r + s, 1)


def glow_in(ren, col, x, y, w, h, r, size, strength):
    """A soft glow just inside a rounded box: rings fading inwards."""
    steps = max(1, int(size))
    for s in range(steps):
        a = int(strength * (1.0 - s / float(steps)) ** 1.6)
        if a > 0 and w - 2 * s > 2 and h - 2 * s > 2:
            outline(ren, col + (a,), x + s, y + s,
                    w - 2 * s, h - 2 * s, max(0, r - s), 1)


# ---- optional C helper (libduofast.so): a whole shape in one SDL call
_FAST = None
for _path in ("/usr/lib/libduofast.so", "libduofast.so"):
    try:
        _FAST = ctypes.CDLL(_path)
        break
    except OSError:
        _FAST = None
if _FAST is not None:
    try:
        _V, _I = ctypes.c_void_p, ctypes.c_int
        _FAST.duo_init.argtypes = [_V, _V]
        _FAST.duo_init.restype = _I
        _FAST.duo_rounded.argtypes = [_V] + [_I] * 9
        _FAST.duo_outline.argtypes = [_V] + [_I] * 10
        _FAST.duo_glow.argtypes = [_V] + [_I] * 10
        _FAST.duo_glow_in.argtypes = [_V] + [_I] * 10
        if not _FAST.duo_init(
                ctypes.cast(SDL.SDL_SetRenderDrawColor, _V),
                ctypes.cast(SDL.SDL_RenderFillRects, _V)):
            raise OSError("duofast init")
    except (OSError, AttributeError, ctypes.ArgumentError):
        _FAST = None
if _FAST is not None:
    def rounded(ren, col, x, y, w, h, r):
        _FAST.duo_rounded(ren, col[0], col[1], col[2],
                          col[3] if len(col) > 3 else 255,
                          int(x), int(y), int(w), int(h), int(r))

    def outline(ren, col, x, y, w, h, r, t):
        _FAST.duo_outline(ren, col[0], col[1], col[2],
                          col[3] if len(col) > 3 else 255,
                          int(x), int(y), int(w), int(h), int(r), int(t))

    def glow(ren, col, x, y, w, h, r, size, strength):
        _FAST.duo_glow(ren, col[0], col[1], col[2], int(x), int(y),
                       int(w), int(h), int(r), int(size), int(strength))

    def glow_in(ren, col, x, y, w, h, r, size, strength):
        _FAST.duo_glow_in(ren, col[0], col[1], col[2], int(x), int(y),
                          int(w), int(h), int(r), int(size), int(strength))


def triangle(ren, col, cx, cy, size, up):
    h = int(size * 0.55)
    for k in range(h):
        f = (k + 1) / h if up else (h - k) / h
        w = max(2, int(size * f))
        fill(ren, col, cx - w // 2, cy - h // 2 + k, w, 1)


# ============================================================ colours


def hex_rgb(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, f):
    return tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3))


class Palette:
    """System colours (palette.json, made by tools/gen.py)."""

    def __init__(self):
        self.table = {}
        for p in (os.environ.get("DUO_PALETTE", ""),
                  os.path.join(HERE, "palette.json"),
                  "/usr/share/duo-shelf/palette.json"):
            if p and os.path.exists(p):
                try:
                    with open(p, encoding="utf-8") as f:
                        self.table = json.load(f)
                    break
                except (OSError, ValueError):
                    pass

    def get(self, name):
        """(top, bottom, label) for a system."""
        e = self.table.get(name)
        if e:
            return hex_rgb(e["top"]), hex_rgb(e["bottom"]), e.get("label", "")
        if not name:
            e = self.table.get("_default")
            if e:
                return hex_rgb(e["top"]), hex_rgb(e["bottom"]), ""
            return (60, 74, 138), (11, 16, 38), ""
        hue = (zlib.crc32(name.encode()) % 360) / 360.0
        top = colorsys.hsv_to_rgb(hue, 0.65, 0.78)
        bot = colorsys.hsv_to_rgb(hue, 0.75, 0.18)
        return (tuple(int(v * 255) for v in top),
                tuple(int(v * 255) for v in bot), name.upper())


# =============================================================== text


def font_dir():
    for d in (os.environ.get("DUO_FONTS", ""),
              "/usr/share/duo-shelf/fonts",
              os.path.join(HERE, "fonts")):
        if d and os.path.exists(os.path.join(d, "Inter-Medium.otf")):
            return d
    return None


def any_font():
    for f in sorted(glob.glob("/usr/share/fonts/**/*.[ot]t[fc]",
                              recursive=True)):
        b = os.path.basename(f)
        if "Sans-Regular" in b or b == "DejaVuSans.ttf":
            return f
    return None


class Text:
    """Text through SDL2_ttf, cached as textures; silent if missing."""

    WEIGHTS = ("Regular", "Medium", "SemiBold", "Bold")

    def __init__(self, ren):
        self.ren = ren
        self.files = {}
        self.fonts = {}
        self.cache = {}
        self.own = {}
        if TTF is None or ttf_init() != 0:
            return
        d = font_dir()
        spare = any_font()
        for w in self.WEIGHTS:
            p = os.path.join(d, "Inter-%s.otf" % w) if d else None
            self.files[w] = p if p and os.path.exists(p) else spare

        self.own = dict(self.files)

    def use(self, regular=None, bold=None):
        """Theme fonts (or None for the drawer's own Inter)."""
        if not self.own:  # no SDL2_ttf: nothing to switch
            return
        files = dict(self.own)
        if regular:
            files.update(Regular=regular, Medium=regular)
            files.update(SemiBold=bold or regular, Bold=bold or regular)
        if files == self.files:
            return
        self.files = files
        for t, _, _ in self.cache.values():
            tex_free(t)
        self.cache.clear()
        self.fonts.clear()

    @property
    def ok(self):
        return any(self.files.values())

    def font(self, weight, size):
        key = (weight, size)
        if key not in self.fonts:
            p = self.files.get(weight)
            self.fonts[key] = ttf_open(p.encode(), size) if p else None
        return self.fonts[key]

    def texture(self, s, weight, size, col):
        key = (s, weight, size, col)
        hit = self.cache.get(key)
        if hit:
            return hit
        if len(self.cache) > 500:
            for t, _, _ in self.cache.values():
                tex_free(t)
            self.cache.clear()
        f = self.font(weight, max(6, int(size)))
        if not f:
            return None
        surf = None
        if not s.isascii():
            surf = self._mixed(s, f, max(6, int(size)), col)
        if not surf:
            surf = ttf_render(f, s.encode(),
                              Colour(col[0], col[1], col[2], 255))
        if not surf:
            return None
        t = tex_from_surface(self.ren, surf)
        surf_free(surf)
        if not t:
            return None
        w, h = c_int(), c_int()
        tex_query(t, None, None, ctypes.byref(w), ctypes.byref(h))
        self.cache[key] = (t, w.value, h.value)
        return self.cache[key]

    SPARE_FONTS = ("/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",
                   "/usr/share/fonts/truetype/noto-cjk/NotoSansCJKsc-Regular.otf")
    _tools = False

    def _kit(self):
        """SDL2_ttf / SDL calls for the fallback (None if unavailable)."""
        if self._tools is False:
            try:
                self._tools = (
                    bind(TTF, "TTF_GlyphIsProvided32", c_int, c_ptr, c_u32),
                    bind(TTF, "TTF_FontAscent", c_int, c_ptr),
                    bind(SDL, "SDL_UpperBlit", c_int, c_ptr, c_ptr, c_ptr,
                         c_ptr),
                    bind(SDL, "SDL_SetSurfaceBlendMode", c_int, c_ptr, c_int))
            except (AttributeError, TypeError):
                self._tools = None
        return self._tools

    def _spare(self, size):
        """The fallback fonts at this size, opened when first needed."""
        out = []
        for p in self.SPARE_FONTS:
            key = ("spare", p, size)
            if key not in self.fonts:
                self.fonts[key] = (ttf_open(p.encode(), size)
                                   if os.path.exists(p) else None)
            if self.fonts[key]:
                out.append(self.fonts[key])
        return out

    def _mixed(self, s, f, size, col):
        """Text with characters Inter lacks: every run is drawn with the
        first font that has its characters, then joined on one baseline."""
        kit = self._kit()
        spare = self._spare(size) if kit else None
        if not spare:
            return None
        has, ascent, blit, blend = kit
        runs = []                      # [font, text]
        for ch in s:
            font = f
            if not has(f, ord(ch)):
                for g in spare:
                    if has(g, ord(ch)):
                        font = g
                        break
            if runs and runs[-1][0] == font:
                runs[-1][1] += ch
            else:
                runs.append([font, ch])
        if len(runs) == 1 and runs[0][0] == f:
            return None                # nothing missing: the usual way
        colour = Colour(col[0], col[1], col[2], 255)
        parts = []
        for font, text in runs:
            sf = ttf_render(font, text.encode(), colour)
            if sf:
                parts.append((sf, ascent(font)))
        if not parts:
            return None
        base = max(a for _, a in parts)
        sizes = [Surface.from_address(sf) for sf, _ in parts]
        w = sum(z.w for z in sizes)
        h = max(base - a + z.h for (_, a), z in zip(parts, sizes))
        out = surf_new(0, max(1, w), max(1, h), 32, ARGB8888)
        x = 0
        for (sf, a), z in zip(parts, sizes):
            if out:
                blend(sf, 0)           # copy the pixels as they are
                blit(sf, None, out, ctypes.byref(Rect(x, base - a, 0, 0)))
            x += z.w
            surf_free(sf)
        return out or None

    def width(self, s, weight, size):
        e = self.texture(s, weight, size, (255, 255, 255)) if s else None
        return e[1] if e else 0

    def draw(self, s, weight, size, col, x, y, maxw=0, align="left",
             alpha=255):
        """Draws s with its top at y; clips (with a fade) at maxw."""
        if not s or not self.ok:
            return 0
        e = self.texture(s, weight, size, col[:3])
        if not e:
            return 0
        t, w, h = e
        show = min(w, int(maxw)) if maxw else w
        if align == "center" and maxw:
            x += (maxw - show) // 2
        elif align == "right" and maxw:
            x += maxw - show
        tex_alpha(t, alpha)
        render_copy(self.ren, t, ctypes.byref(Rect(0, 0, show, h)),
                    ctypes.byref(Rect(int(x), int(y), show, h)))
        tex_alpha(t, 255)
        return show


# ========================================================== ES web API


def api_json(path):
    with WEB.open(API + path, timeout=10) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


class Game:
    __slots__ = ("name", "path", "art", "shot", "info", "meta")

    def __init__(self, name, path, art, shot, info, meta=None):
        self.name, self.path, self.art, self.info = name, path, art, info
        self.shot = shot
        self.meta = meta or {}      # genre, year, developer, ... for the
                                    # info box on the right


def open_options(path):
    """Asks ES (duo-ui-game-options.patch) for the game's options."""
    try:
        req = urllib.request.Request(API + "/duo/options",
                                     data=path.encode(), method="POST")
        WEB.open(req, timeout=5).read()
    except Exception as e:
        sys.stderr.write("duo-shelf: options failed: %s\n" % e)


def fetch_games(system):
    data = api_json("/systems/" + urllib.parse.quote(system) + "/games")
    if isinstance(data, dict):
        data = data.get("games") or list(data.values())
    out = []
    for g in data or []:
        if not isinstance(g, dict) or not g.get("path"):
            continue
        bits = [str(g[k]) for k in ("genre", "releasedate", "developer")
                if g.get(k)]
        if len(bits) > 1 and bits[1][:4].isdigit():
            bits[1] = bits[1][:4]
        cover = g.get("thumbnail") or g.get("image") or ""
        shot = g.get("image") or ""
        meta = {k: str(g[k]).strip() for k in (
            "desc", "developer", "publisher", "genre", "players", "rating",
            "releasedate") if g.get(k) not in (None, "")}
        out.append(Game(str(g.get("name") or os.path.basename(g["path"])),
                        g["path"], cover, shot if shot != cover else "",
                        "  ·  ".join(bits[:2]), meta))
    out.sort(key=lambda g: g.name.casefold())
    return out


def fetch_system_names():
    return {s.get("name", ""): s.get("fullname") or s.get("name", "")
            for s in api_json("/systems")}


def es_awake():
    """Tells ES the user is active (duo-ui-game-options.patch)."""
    try:
        req = urllib.request.Request(API + "/duo/awake", data=b"",
                                     method="POST")
        WEB.open(req, timeout=3).read()
    except Exception:
        pass


def second_screen(state):
    """ROCKNIX's own backlight switch for the second screen."""
    import subprocess
    try:
        subprocess.run(["/bin/sh", "-c",
                        ". /etc/profile; second_screen_power " + state],
                       timeout=10, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    except Exception:
        pass


def launch(path):
    try:
        req = urllib.request.Request(API + "/launch", data=path.encode(),
                                     method="POST")
        WEB.open(req, timeout=5).read()
    except Exception as e:  # ES busy or gone; nothing to do but log
        sys.stderr.write("duo-shelf: launch failed: %s\n" % e)


def es_post(path, timeout=3):
    """POSTs to a /duo/... call of ES; the answer, or None."""
    try:
        req = urllib.request.Request(API + path, data=b"", method="POST")
        with WEB.open(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace").strip()
    except Exception as e:
        sys.stderr.write("duo-shelf: %s failed: %s\n" % (path, e))
        return None


def _children():
    """{pid: [child pids]} from /proc."""
    kids = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open("/proc/%s/stat" % d) as f:
                stat = f.read()
        except OSError:
            continue
        # the name can hold spaces and brackets: ppid follows the last ')'
        ppid = int(stat.rsplit(")", 1)[1].split()[1])
        kids.setdefault(ppid, []).append(int(d))
    return kids


def _pids_named(name):
    out = []
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open("/proc/%s/comm" % d) as f:
                if f.read().strip() == name[:15]:
                    out.append(int(d))
        except OSError:
            pass
    return out


def quit_game():
    """Ends the running game the way ROCKNIX's exit hotkey does.

    Like input_sense's execute_kill: the signal and names runemu.sh put
    in /tmp/.process-kill-data, else SIGTERM to what runemu.sh (or foot)
    started; whatever still runs 5 seconds later gets SIGKILL. Never
    touches EmulationStation, which saves its gamelists on SIGTERM.
    """
    try:
        with open("/tmp/.process-kill-data") as f:
            spec = f.read().split()
    except OSError:
        spec = []
    if "emulationstation" in spec:
        return
    sig = signal.SIGTERM
    names = []
    for s in spec:
        if s.startswith("-"):
            try:
                sig = int(s[1:]) if s[1:].isdigit() else getattr(
                    signal, "SIG" + s[1:].upper().replace("SIG", ""))
            except AttributeError:
                pass
        else:
            names.append(s)
    pids = [p for n in names for p in _pids_named(n)]
    if not pids:
        sig = signal.SIGTERM
        kids = _children()
        roots = _pids_named("runemu.sh") + _pids_named("foot")
        todo = [c for r in roots for c in kids.get(r, [])]
        while todo:
            p = todo.pop()
            pids.append(p)
            todo.extend(kids.get(p, []))
    es = set(_pids_named("emulationstation"))
    pids = sorted(set(pids) - es - {os.getpid()})
    if not pids:
        return
    sys.stderr.write("duo-shelf: quit game: signal %d to %s\n"
                     % (sig, pids))
    born = {p: _start_time(p) for p in pids}
    for p in pids:
        try:
            os.kill(p, sig)
        except OSError:
            pass

    def force():
        time.sleep(5)
        for p in pids:  # only the same processes, not a reused pid
            if born[p] is not None and _start_time(p) == born[p]:
                try:
                    os.kill(p, signal.SIGKILL)
                except OSError:
                    pass
    threading.Thread(target=force, daemon=True).start()


def _start_time(pid):
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return None


class Library:
    """Game lists per system, fetched off the main thread."""

    def __init__(self):
        self.lock = threading.Lock()
        self.lists = {}
        self.loading = set()
        self.names = {}
        self.error = ""

    def request(self, system):
        with self.lock:
            hit = self.lists.get(system)
            if system in self.loading or (hit and time.time() - hit[0] < 60):
                return
            self.loading.add(system)
        threading.Thread(target=self._load, args=(system,),
                         daemon=True).start()

    def _load(self, system):
        try:
            if not self.names:
                self.names = fetch_system_names()
            games = fetch_games(system)
            with self.lock:
                self.lists[system] = (time.time(), games)
            self.error = ""
        except Exception as e:  # ES still starting, odd data, ...
            self.error = str(e)[:70]
        finally:
            with self.lock:
                self.loading.discard(system)

    def games(self, system):
        with self.lock:
            hit = self.lists.get(system)
        return hit[1] if hit else None


# ============================================================ covers


def strip_artboard(raw):
    """SVG covers carry a solid artboard rectangle; drop it."""
    head = raw[:200].lstrip()
    if not (head.startswith(b"<?xml") or head.startswith(b"<svg")):
        return raw
    import re
    return re.sub(rb'<rect[^>]*id="Artboard[^"]*"[^>]*/>', b"",
                  raw, count=1)


# ---- glow that follows a picture's shape (libduofast.so: duo_edge_glow)
class _SurfPix(ctypes.Structure):
    _fields_ = [("flags", c_u32), ("format", c_ptr), ("w", c_int),
                ("h", c_int), ("pitch", c_int), ("pixels", c_ptr)]


_EDGE = None
for _path in ("/usr/lib/libduofast.so", "libduofast.so"):
    try:
        _EDGE = ctypes.CDLL(_path)
        _EDGE.duo_edge_glow.argtypes = [ctypes.c_void_p, c_int,
                                        ctypes.c_void_p, c_int,
                                        c_int, c_int, c_int]
        _EDGE.duo_edge_glow.restype = c_int
        break
    except (OSError, AttributeError):
        _EDGE = None
_tex_blend = bind(SDL, "SDL_SetTextureBlendMode", c_int, c_ptr, c_int)
_tex_color = bind(SDL, "SDL_SetTextureColorMod", c_int, c_ptr,
                  ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_ubyte)
_tex_alpha = bind(SDL, "SDL_SetTextureAlphaMod", c_int, c_ptr,
                  ctypes.c_ubyte)


class Covers:
    """Cover thumbnails: fetched and scaled in threads, uploaded here."""

    LIMIT = 120
    MAX_BYTES = 6 << 20

    def __init__(self, ren, box, limit=None):
        self.ren, self.box = ren, box
        if limit:
            self.LIMIT = limit
        self.lock = threading.Lock()
        self.state = {}      # url -> "wait" | "none" | (tex, w, h)
        self.done = []       # (url, surface) ready for upload
        self.lru = []
        self.slots = threading.Semaphore(2)
        self.glowtex = {}    # url -> glow texture that follows the shape
        self.want_glow = not limit

    def busy(self):
        with self.lock:
            return bool(self.done) or "wait" in self.state.values()

    def want(self, url):
        if not url:
            return
        with self.lock:
            if url in self.state:
                return
            self.state[url] = "wait"
        threading.Thread(target=self._fetch, args=(url,), daemon=True).start()

    def _fetch(self, url):
        surf = None
        with self.slots:
            try:
                with WEB.open(API + url, timeout=10) as r:
                    raw = r.read(self.MAX_BYTES)
                surf = self._scaled(raw)
            except Exception:
                surf = None
        with self.lock:
            if surf:
                self.done.append((url, surf))
            else:
                self.state[url] = "none"

    def _scaled(self, raw):
        raw = strip_artboard(raw)
        rw = rw_mem(raw, len(raw))
        if not rw:
            return None
        src = img_load(rw, 1) if IMG is not None else load_bmp(rw, 1)
        if not src:
            return None
        s = Surface.from_address(src)
        out = None
        if s.w > 0 and s.h > 0:
            k = min(self.box / s.w, self.box / s.h)
            out = surf_new(0, max(1, int(s.w * k)), max(1, int(s.h * k)),
                           32, ARGB8888)
            if out:
                blit_scaled(src, None, out, None)
        surf_free(src)
        return out

    def upload(self, most=2):
        for _ in range(most):
            with self.lock:
                if not self.done:
                    return
                url, surf = self.done.pop(0)
            s = Surface.from_address(surf)
            w, h = s.w, s.h
            t = tex_from_surface(self.ren, surf)
            gt = self._edge(surf, w, h) if (self.want_glow and t) else None
            surf_free(surf)
            with self.lock:
                self.state[url] = (t, w, h) if t else "none"
                if gt:
                    self.glowtex[url] = gt
                if not t:
                    continue
                self.lru.append(url)
                while len(self.lru) > self.LIMIT:
                    key = self.lru.pop(0)
                    old = self.state.pop(key, None)
                    gold = self.glowtex.pop(key, None)
                    if gold:
                        tex_free(gold)
                    if isinstance(old, tuple):
                        tex_free(old[0])

    def _edge(self, surf, w, h):
        """A white glow texture hugging the picture's own opaque shape."""
        if _EDGE is None:
            return None
        try:
            dst = surf_new(0, w, h, 32, ARGB8888)
            if not dst:
                return None
            a = _SurfPix.from_address(surf)
            b = _SurfPix.from_address(dst)
            ok = _EDGE.duo_edge_glow(a.pixels, a.pitch, b.pixels, b.pitch,
                                     w, h, max(2, self.box // 6))
            t = tex_from_surface(self.ren, dst) if ok == 0 else None
            surf_free(dst)
            if t:
                _tex_blend(t, 1)
            return t
        except Exception:
            return None

    def glow_for(self, url):
        with self.lock:
            return self.glowtex.get(url)

    def get(self, url):
        with self.lock:
            e = self.state.get(url)
        return e if isinstance(e, tuple) else None


# ========================================================== pictures


def art_dir():
    for d in (os.environ.get("DUO_ART", ""),
              "/usr/share/duo-shelf/art",
              os.path.join(HERE, "art")):
        if d and os.path.isdir(os.path.join(d, "shelf")):
            return d
    return None


class Pictures:
    """Per-system backdrop and icon (needs SDL2_image)."""

    def __init__(self, ren):
        self.ren = ren
        self.dir = art_dir() if IMG is not None else None
        self.cache = {}

    def _load(self, path):
        if not os.path.exists(path):
            return None
        surf = img_load_file(path.encode())
        if not surf:
            return None
        s = Surface.from_address(surf)
        w, h = s.w, s.h
        t = tex_from_surface(self.ren, surf)
        surf_free(surf)
        return (t, w, h) if t else None

    def file(self, path, w, h):
        """Any image file, SVGs rendered at w x h; cached."""
        if IMG is None or not path:
            return None
        key = ("file", path, w, h)
        if key not in self.cache:
            e = None
            if path.lower().endswith(".svg") and img_load_svg is not None:
                rw = rw_file(path.encode(), b"rb")
                surf = img_load_svg(rw, w, h) if rw else None
                if surf:
                    s = Surface.from_address(surf)
                    sw, sh = s.w, s.h
                    t = tex_from_surface(self.ren, surf)
                    surf_free(surf)
                    e = (t, sw, sh) if t else None
            else:
                e = self._load(path)
            self.cache[key] = e
        return self.cache[key]

    def get(self, kind, system):
        if not self.dir:
            return None
        key = (kind, system)
        if key not in self.cache:
            if len(self.cache) > 16:
                for e in self.cache.values():
                    if e:
                        tex_free(e[0])
                self.cache.clear()
            ext = ".jpg" if kind == "shelf" else ".png"
            e = self._load(os.path.join(self.dir, kind, system + ext))
            if e is None and kind == "shelf":
                e = self._load(os.path.join(self.dir, kind, "_default.jpg"))
            self.cache[key] = e
        return self.cache[key]


# ===================================================== top-screen picture


def top_output():
    """KWin's name for the top screen (the one that isn't the second)."""
    want = os.environ.get("DUO_TOP_OUTPUT", "").strip()
    if want:
        return want
    second = os.environ.get("DEVICE_SECOND_SCREEN", "DSI-2").strip()
    if second[-1:].isdigit() and second[-1] != "1":
        return second[:-1] + "1"
    return "DSI-1"


def soften(ren, surf, width=100):
    """Texture of a surface shrunk to ~width px wide (drawn back large,
    that is a soft blur), or None. Frees nothing: the caller owns surf."""
    s = Surface.from_address(surf)
    if s.w <= 0 or s.h <= 0:
        return None
    src = convert_surface(surf, ARGB8888, 0)
    if not src:
        return None
    try:
        w, h = s.w, s.h
        # halve step by step: each step averages, so no sparkle
        cur = src
        while w > width * 2:
            w, h = max(1, w // 2), max(1, h // 2)
            nxt = surf_new(0, w, h, 32, ARGB8888)
            if not nxt:
                break
            if stretch_linear is not None:
                stretch_linear(cur, None, nxt, None)
            else:
                blit_scaled(cur, None, nxt, None)
            if cur != src:
                surf_free(cur)
            cur = nxt
        t = tex_from_surface(ren, cur)
        sw, sh = Surface.from_address(cur).w, Surface.from_address(cur).h
        if cur != src:
            surf_free(cur)
        return (t, sw, sh) if t else None
    finally:
        surf_free(src)


class TopMirror:
    """The top screen's own picture, per system, for the drawer's backdrop.

    When the highlighted system has been still for a moment (and no menu,
    keyboard, screensaver or game is up), a thread takes a screenshot of
    the top screen with ROCKNIX's kwin-screenshot. The main thread turns
    it into a soft texture. Shots live in /run/duo-ui/top/<system>.png,
    so they last while the device is on; each system is retaken now and
    then, in case the theme's picture changed.
    """

    SETTLE = 0.8         # s the carousel must rest on a system first
    RETAKE = 300         # s before a system's picture is taken again
    TOOL = "/usr/bin/kwin-screenshot"

    def __init__(self, ren):
        self.ren = ren
        self.on = os.environ.get("DUO_MIRROR", "1") != "0" and (
            os.access(self.TOOL, os.X_OK) or os.environ.get("DUO_MIRROR_TOOL"))
        self.tool = os.environ.get("DUO_MIRROR_TOOL", self.TOOL)
        self.dir = os.path.join(RUN, "top")
        self.output = top_output()
        self.lock = threading.Lock()
        self.busy = False
        self.failed = 0
        self.taken = {}          # system -> time of the last shot
        self.tex = {}            # system -> (tex, w, h, mtime)
        self.seen = ("", 0.0)    # system, since when it is highlighted

    def path(self, system):
        safe = "".join(c if c.isalnum() or c in "-_." else "_"
                       for c in system)
        return os.path.join(self.dir, safe + ".png")

    def tick(self, system, now, quiet):
        """Called every frame; quiet: nothing covers the top screen."""
        if not self.on or not system:
            return
        if self.seen[0] != system:
            self.seen = (system, now)
            return
        if not quiet or now - self.seen[1] < self.SETTLE:
            return
        last = self.taken.get(system, 0.0)
        if last and now - last < self.RETAKE:
            return
        if self.failed >= 3:     # the tool doesn't work here: stop trying
            return
        with self.lock:
            if self.busy:
                return
            self.busy = True
        self.taken[system] = now
        threading.Thread(target=self._take, args=(system,),
                         daemon=True).start()

    def _take(self, system):
        import subprocess
        try:
            os.makedirs(self.dir, exist_ok=True)
            out = self.path(system)
            tmp = out + ".tmp.png"
            r = subprocess.run([self.tool, "--screen", self.output, tmp],
                               timeout=15, stdout=subprocess.DEVNULL,
                               stderr=subprocess.PIPE)
            if r.returncode == 0 and os.path.getsize(tmp) > 0:
                os.replace(tmp, out)
                self.failed = 0
            else:
                self.failed += 1
                sys.stderr.write("duo-shelf: top screenshot failed: %s\n"
                                 % r.stderr.decode("utf-8", "replace")[-200:])
        except Exception as e:
            self.failed += 1
            sys.stderr.write("duo-shelf: top screenshot failed: %s\n" % e)
        finally:
            with self.lock:
                self.busy = False

    def get(self, system):
        """(tex, w, h) of the system's soft picture, or None."""
        if not self.on or not system:
            return None
        p = self.path(system)
        try:
            mtime = os.stat(p).st_mtime
        except OSError:
            return None
        hit = self.tex.get(system)
        if hit and hit[3] == mtime:
            return hit[:3]
        if IMG is not None:
            surf = img_load_file(p.encode())
        else:  # test machines without SDL2_image: a .bmp under that name
            rw = rw_file(p.encode(), b"rb")
            surf = load_bmp(rw, 1) if rw else None
        if not surf:
            return hit[:3] if hit else None
        e = soften(self.ren, surf)
        surf_free(surf)
        if not e:
            return hit[:3] if hit else None
        if hit:
            tex_free(hit[0])
        if len(self.tex) >= 24:  # keep the memory small
            old = min(self.tex, key=lambda k: self.tex[k][3])
            tex_free(self.tex.pop(old)[0])
        self.tex[system] = e + (mtime,)
        return e


# ========================================================= theme look


def argb(hexstr):
    """'RRGGBBAA' -> ((r, g, b), a) or None."""
    try:
        v = int(hexstr, 16)
    except (TypeError, ValueError):
        return None
    return ((v >> 24) & 255, (v >> 16) & 255, (v >> 8) & 255), v & 255


class Look:
    """What the active theme offers for one system."""

    def __init__(self):
        self.theme = ""
        self.accent = None      # (r, g, b)
        self.art = ""           # big picture: the drawer's backdrop
        self.logo = ""          # system logo: the drawer's header
        self.font = ""
        self.title_font = ""


def usable(path):
    return bool(path) and not path.startswith(":") and os.path.isfile(path)


class ThemeLook:
    """Follows the active ES theme (duo-ui-game-options.patch: /duo/theme).

    From the theme's system view it takes the system's artwork (a big
    picture) as backdrop, its logo for the header, its background
    colour as accent; from its menu, the fonts. Anything a theme
    doesn't offer stays the drawer's own.
    """

    REFRESH = 15

    def __init__(self, pics):
        self.pics = pics
        self.on = os.environ.get("DUO_LOOK", "theme") != "own"
        self.lock = threading.Lock()
        self.data = {}          # system -> (time, json)
        self.loading = set()
        self.looks = {}         # (system, theme) -> Look

    def request(self, system):
        if not self.on or not system:
            return
        with self.lock:
            hit = self.data.get(system)
            if system in self.loading or (
                    hit and time.time() - hit[0] < self.REFRESH):
                return
            self.loading.add(system)
        threading.Thread(target=self._fetch, args=(system,),
                         daemon=True).start()

    def _fetch(self, system):
        try:
            d = api_json("/duo/theme/" + urllib.parse.quote(system))
        except Exception:
            d = None   # older ES without the patch: keep our own look
        with self.lock:
            self.data[system] = (time.time(), d)
            self.loading.discard(system)

    def get(self, system):
        """Look for the system, or None for the drawer's own."""
        if not self.on or not system:
            return None
        with self.lock:
            hit = self.data.get(system)
        d = hit[1] if hit else None
        if not d or d.get("theme", "").startswith("es-theme-duo"):
            return None
        key = (system, d.get("theme", ""), len(d.get("images", [])))
        if key not in self.looks:
            self.looks[key] = self._resolve(d)
        return self.looks[key]

    def _resolve(self, d):
        look = Look()
        look.theme = d.get("theme", "")
        menu = d.get("menu") or {}
        if usable(menu.get("font")):
            look.font = menu["font"]
        if usable(menu.get("titleFont")):
            look.title_font = menu["titleFont"]
        arts, logos = [], []
        for img in d.get("images", []):
            name = img.get("name", "").lower()
            path = img.get("path", "")
            col = argb(img.get("color", ""))
            if not usable(path):
                # a plain coloured shape, like a background: the accent
                if col and col[1] > 0x40 and look.accent is None and (
                        "background" in name or "bg" in name):
                    look.accent = col[0]
                continue
            if "background" in name or "art" in name or "fanart" in name:
                arts.append(path)
            elif "logo" in name:
                logos.append((img.get("extra", False), path))
        # a theme's own "logo" can be a full picture (Art Book Next): a big
        # raster image wider than tall, not an SVG wordmark, is artwork
        for extra, path in list(logos):
            if not extra and not path.lower().endswith(".svg"):
                e = self.pics.file(path, 0, 0)
                if e and e[1] >= 480 and 1.15 < e[1] / max(e[2], 1) < 2.4:
                    arts.insert(0, path)
                    logos.remove((extra, path))
        if arts:
            look.art = arts[0]
        if logos:  # extras first: that's what a theme draws on purpose
            logos.sort(key=lambda x: not x[0])
            look.logo = logos[0][1]
        if look.accent is None and menu.get("selector"):
            col = argb(menu["selector"])
            if col and col[1] > 0x40 and sum(col[0]) > 90:
                look.accent = col[0]
        return look


def draw_cover(ren, tex, W, H, ox=0):
    """Draws a picture to fill the screen, cropped, centred; ox shifts it
    sideways (for the sliding backdrop)."""
    t, w, h = tex
    k = max(W / w, H / h)
    cw, ch = int(W / k), int(H / k)
    render_copy(ren, t, ctypes.byref(Rect((w - cw) // 2, (h - ch) // 2,
                                          cw, ch)),
                ctypes.byref(Rect(int(ox), 0, W, H)))


# ============================================================ gamepad


class Gamepad:
    """Reads the pad from evdev, so it works without window focus."""

    EV_KEY, EV_ABS = 1, 3
    DPAD_UP, DPAD_DOWN, DPAD_LEFT, DPAD_RIGHT = 0x220, 0x221, 0x222, 0x223
    HAT_X, HAT_Y = 0x10, 0x11
    L1, R1 = 0x136, 0x137

    def __init__(self):
        self.lock = threading.Lock()
        self.queue = []
        self.stick = 0.0
        self.ok_key = int(os.environ.get("DUO_OK", "0x131"), 0)
        self.axis = int(os.environ.get("DUO_STICK", "4"), 0)
        self.lo, self.hi = -32767, 32767
        threading.Thread(target=self._run, daemon=True).start()

    EVIOCGNAME = 0x81004506          # name, 256 bytes
    EVIOCGBIT_KEY = 0x80604521       # EV_KEY bits, 96 bytes
    EVIOCGRAB = 0x40044590
    BTN_SOUTH = 0x130

    @classmethod
    def _probe(cls, node):
        """(score, name) for a readable gamepad node, else None.

        Skips devices someone else has grabbed: InputPlumber grabs the
        real "RetroidPocket Gamepad" and re-sends its input through a
        virtual pad, so only the virtual one delivers anything.
        """
        try:
            fd = os.open(node, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            return None
        try:
            try:
                name = fcntl.ioctl(fd, cls.EVIOCGNAME, bytes(256))
                name = name.split(b"\0", 1)[0].decode("utf-8", "replace")
                bits = fcntl.ioctl(fd, cls.EVIOCGBIT_KEY, bytes(96))
            except OSError:
                return None
            if not bits[cls.BTN_SOUTH // 8] & (1 << (cls.BTN_SOUTH % 8)):
                return None                      # not a gamepad
            try:
                fcntl.ioctl(fd, cls.EVIOCGRAB, 1)
                fcntl.ioctl(fd, cls.EVIOCGRAB, 0)
            except OSError:
                return None                      # grabbed by someone else
            low = name.lower()
            score = 1
            if "inputplumber" in low or "x-box" in low or "xbox" in low:
                score = 3
            elif "gamepad" in low or "pad" in low or "controller" in low:
                score = 2
            return score, name
        finally:
            os.close(fd)

    def _node(self):
        if os.environ.get("DUO_PAD"):
            return os.environ["DUO_PAD"]
        best = None
        for node in sorted(glob.glob("/dev/input/event*")):
            r = self._probe(node)
            if r and (best is None or r[0] > best[0]):
                best = (r[0], node, r[1])
        if best:
            sys.stderr.write("duo-shelf: gamepad %s (%s)\n"
                             % (best[1], best[2]))
            return best[1]
        return None

    def _run(self):
        while True:
            node = self._node()
            if node:
                try:
                    self._read(node)
                except OSError:
                    pass
            time.sleep(2)

    def _read(self, node):
        import select
        fd = os.open(node, os.O_RDONLY)
        try:
            try:  # EVIOCGABS(axis): value, min, max, ...
                info = fcntl.ioctl(fd, 0x80184540 + self.axis, bytes(24))
                _, lo, hi = struct.unpack("<3i", info[:12])
                if hi > lo:
                    self.lo, self.hi = lo, hi
            except OSError:
                pass
            checked = time.time()
            while True:
                ready, _, _ = select.select([fd], [], [], 3.0)
                if time.time() - checked > 3.0 and not os.environ.get(
                        "DUO_PAD"):
                    checked = time.time()
                    try:  # grabbed meanwhile (InputPlumber started)?
                        fcntl.ioctl(fd, self.EVIOCGRAB, 1)
                        fcntl.ioctl(fd, self.EVIOCGRAB, 0)
                    except OSError:
                        return                   # go and find the new pad
                if not ready:
                    continue
                chunk = os.read(fd, 24 * 32)
                if not chunk:
                    return
                for o in range(0, len(chunk) - 23, 24):
                    _, _, kind, code, value = struct.unpack_from(
                        "<qqHHi", chunk, o)
                    self._event(kind, code, value)
        finally:
            os.close(fd)

    def _event(self, kind, code, value):
        if DEBUG and kind in (self.EV_KEY, self.EV_ABS):
            sys.stderr.write("pad %d 0x%x %d\n" % (kind, code, value))
        act = None
        if kind == self.EV_ABS and code == self.axis:
            mid = (self.lo + self.hi) / 2.0
            f = (value - mid) / ((self.hi - self.lo) / 2.0)
            self.stick = 0.0 if abs(f) < 0.18 else max(-1.0, min(1.0, f))
            return
        code = {0x67: self.DPAD_UP, 0x6c: self.DPAD_DOWN,   # KEY_UP/DOWN
                0x69: self.DPAD_LEFT, 0x6a: self.DPAD_RIGHT}.get(
                    code, code) if kind == self.EV_KEY else code
        if kind == self.EV_KEY and code in (self.DPAD_UP, self.DPAD_DOWN):
            if value != 2:  # ignore autorepeat, we repeat ourselves
                act = ("move", (-1 if code == self.DPAD_UP else 1)
                       if value else 0)
        elif kind == self.EV_ABS and code == self.HAT_Y:
            act = ("move", max(-1, min(1, value)))
        elif kind == self.EV_KEY and code in (self.DPAD_LEFT, self.DPAD_RIGHT):
            if value != 2:
                act = ("hmove", (-1 if code == self.DPAD_LEFT else 1)
                       if value else 0)
        elif kind == self.EV_ABS and code == self.HAT_X:
            act = ("hmove", max(-1, min(1, value)))
        if kind == self.EV_KEY and value in (0, 1) and act is None:
            with self.lock:  # every button, for the keyboard
                self.queue.append(("btn", code, value))
        if act is None and kind == self.EV_KEY and value == 1:
            if code == self.ok_key:
                act = ("start",)
            elif code in (self.L1, self.R1):
                act = ("page", -1 if code == self.L1 else 1)
        if act:
            with self.lock:
                self.queue.append(act)

    def take(self):
        with self.lock:
            out, self.queue = self.queue, []
        return out


class SystemKeys:
    """Home and Return, from every input device that has them.

    Read without grabbing, next to whatever else reads the pad (ES, an
    emulator, the Gamepad thread above), so they work whatever runs on
    either screen. A key counts on release, as a tap: if another button
    went down while it was held (a hotkey combo, Home being the hotkey
    button in RetroArch and ROCKNIX), it does nothing.
    """

    KEY_F1 = 0x3b          # what InputPlumber's keyboard sends for Return
    TAP = 0.8              # s; held longer, it isn't a tap

    def __init__(self):
        self.home = int(os.environ.get("DUO_HOME", "0x13c"), 0)
        self.back = int(os.environ.get("DUO_RETURN", "0x116"), 0)
        self.lock = threading.Lock()
        self.queue = []
        self.last = {}           # key -> time it last counted
        self.readers = {}        # node -> thread
        threading.Thread(target=self._scan, daemon=True).start()

    def _wants(self, node):
        """Which of our keys the device has ({code: name}), or {}."""
        try:
            fd = os.open(node, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            return {}
        try:
            try:
                name = fcntl.ioctl(fd, Gamepad.EVIOCGNAME, bytes(256))
                name = name.split(b"\0", 1)[0].decode("utf-8", "replace")
                bits = fcntl.ioctl(fd, Gamepad.EVIOCGBIT_KEY, bytes(96))
            except OSError:
                return {}
        finally:
            os.close(fd)

        def has(code):
            return code // 8 < len(bits) and bits[code // 8] & (1 << code % 8)
        out = {}
        if has(self.home):
            out[self.home] = "home"
        if has(self.back):
            out[self.back] = "return"
        # F1 only from InputPlumber's virtual keyboard, not a real one
        if "plumber" in name.lower() and has(self.KEY_F1):
            out[self.KEY_F1] = "return"
        return out

    def _scan(self):
        while True:
            for node in sorted(glob.glob("/dev/input/event*")):
                t = self.readers.get(node)
                if t and t.is_alive():
                    continue
                keys = self._wants(node)
                if keys:
                    t = threading.Thread(target=self._read, args=(node, keys),
                                         daemon=True)
                    self.readers[node] = t
                    t.start()
            time.sleep(3)

    def _read(self, node, keys):
        try:
            fd = os.open(node, os.O_RDONLY)
        except OSError:
            return
        down = {}                # code -> (time, spoiled)
        try:
            while True:
                chunk = os.read(fd, 24 * 32)
                if not chunk:
                    return
                for o in range(0, len(chunk) - 23, 24):
                    _, _, kind, code, value = struct.unpack_from(
                        "<qqHHi", chunk, o)
                    if kind != 1 or value == 2:
                        continue
                    if code in keys:
                        if value == 1:
                            down[code] = (time.time(), False)
                        elif code in down:
                            t0, spoiled = down.pop(code)
                            if not spoiled and time.time() - t0 < self.TAP:
                                self._push(keys[code])
                    elif value == 1 and down:
                        for c in down:  # a combo: not a tap any more
                            down[c] = (down[c][0], True)
        except OSError:
            return               # unplugged; _scan finds it again
        finally:
            os.close(fd)

    def _push(self, what):
        """Queues a key; the same key from a second device (the pad and
        its InputPlumber copy) at the same moment counts once."""
        now = time.time()
        with self.lock:
            if self.last.get(what, 0.0) > now - 0.25:
                return
            self.last[what] = now
            self.queue.append(what)

    def take(self):
        with self.lock:
            out, self.queue = self.queue, []
        return out


# =========================================================== keyboard


KB_STATE = RUN + "/keyboard"
KB_FIFO = RUN + "/keys"
BTN_START, BTN_SELECT, BTN_L1 = 0x13b, 0x13a, 0x136


def key_glyph(ren, kind, col, rc):
    """Shift, caps lock and backspace drawn as shapes: the font has no
    such symbols and showed a square with an X."""
    def box(x, y, w, h):  # never draws outside the key
        x0, y0 = max(x, rc.x), max(y, rc.y)
        x1, y1 = min(x + w, rc.x + rc.w), min(y + h, rc.y + rc.h)
        if x1 > x0 and y1 > y0:
            fill(ren, col, x0, y0, x1 - x0, y1 - y0)
    cx = rc.x + rc.w // 2
    cy = rc.y + rc.h // 2
    s = max(4, int(rc.h * 0.22))               # half the arrow's size
    t = max(2, int(s * 0.5))                   # half the stem's thickness
    stem = int(s * 0.9)
    if kind in ("shift", "caps"):
        bar = max(2, s // 4)
        total = s + 1 + stem + (2 * bar if kind == "caps" else 0)
        top = cy - total // 2
        for i in range(s + 1):                 # head, wider downwards
            box(cx - i, top + i, 2 * i + 1, 1)
        box(cx - t, top + s + 1, 2 * t + 1, stem)
        if kind == "caps":                     # the bar under a caps lock
            box(cx - s, top + s + 1 + stem + bar, 2 * s + 1, bar)
    else:                                      # backspace: arrow to the left
        left = cx - s - s // 3
        for i in range(s + 1):
            box(left + i, cy - i, 1, 2 * i + 1)
        box(left + s + 1, cy - t, int(s * 1.5), 2 * t + 1)


def K(label, act=None, w=1.0):
    return (label, act if act is not None else "t:" + label, w)


def plain(chars):
    return [K(c) for c in chars]


BOTTOM = [K("Cancel", "cancel", 1.7), K("?123", "layer", 1.4),
          K("space", "space", 3.6), K(".", "t:.", 1.0),
          K("Show", "reveal", 1.4), K("OK", "ok", 1.9)]
LETTERS = [plain("1234567890"), plain("qwertyuiop"), plain("asdfghjkl'"),
           [K("\u21e7", "shift", 1.5)] + plain("zxcvbnm") +
           [K("\u232b", "back", 1.5)], BOTTOM]
SYMBOLS = [plain("1234567890"), plain("!@#$%^&*()"), plain("-_=+[]{};:"),
           [K("\u21e7", "shift", 1.5)] + plain(',"/\\|~<>?') +
           [K("\u232b", "back", 1.5)], BOTTOM]


class Keyboard:
    """The bottom-screen keyboard for ES text boxes."""

    REPEAT_DELAY, REPEAT_EVERY = 0.38, 0.07

    def __init__(self):
        self.state = None
        self.mtime = 0
        self.symbols = False
        self.shift = 0          # 0 off, 1 next letter, 2 caps lock
        self.shift_t = 0.0
        self.cur = (1, 0)
        self.down = None        # key index under the finger
        self.flash = (None, 0.0)
        self.hold = None        # ("move", dx, dy) or ("back",)
        self.hold_t = 0.0
        self.keys_ok = int(os.environ.get("DUO_OK", "0x131"), 0)
        self.keys_b = int(os.environ.get("DUO_BACK", "0x130"), 0)
        self.keys_x = int(os.environ.get("DUO_X", "0x133"), 0)
        self.keys_y = int(os.environ.get("DUO_Y", "0x134"), 0)

    # ---------------------------------------------- state

    @property
    def open(self):
        return self.state is not None

    def poll(self):
        try:
            st = os.stat(KB_STATE)
        except OSError:
            self._close()
            return
        if st.st_mtime_ns == self.mtime and self.state is not None:
            return
        try:
            with open(KB_STATE, encoding="utf-8") as f:
                data = json.load(f)
            os.kill(int(data.get("pid", 0)), 0)
        except PermissionError:
            pass
        except (OSError, ValueError):
            self._close()
            return
        if self.state is None:  # just opened
            self.symbols, self.shift, self.cur = False, 0, (1, 0)
        self.state = data
        self.mtime = st.st_mtime_ns

    def _close(self):
        self.state = None
        self.mtime = 0
        self.down = self.hold = None

    def send(self, line):
        try:
            fd = os.open(KB_FIFO, os.O_WRONLY | os.O_NONBLOCK)
        except OSError:
            return
        try:
            os.write(fd, (line + "\n").encode("utf-8"))
        except OSError:
            pass
        finally:
            os.close(fd)

    # ---------------------------------------------- layout

    def rows(self):
        rows = SYMBOLS if self.symbols else LETTERS
        if not (self.state or {}).get("secret"):
            rows = rows[:4] + [[k for k in rows[4] if k[1] != "reveal"]]
        return rows

    def label(self, key):
        label, act, _ = key
        if act == "layer":
            return "ABC" if self.symbols else "?123"
        if act == "reveal":
            return "Hide" if (self.state or {}).get("reveal") else "Show"
        if act == "shift" and self.shift == 2:
            return "\u21ea"
        if act.startswith("t:") and self.shift and label.isalpha():
            return label.upper()
        return label

    def geometry(self, L):
        """[(row, col, key, Rect)] for the current layout."""
        u = L.u
        top = L.head + int(2.5 * u)
        gap = max(3, int(1.1 * u))
        side = int(2.2 * u)
        rows = self.rows()
        rh = (L.H - top - int(1.8 * u)) // len(rows)
        out = []
        for r, row in enumerate(rows):
            total = sum(k[2] for k in row)
            x = float(side)
            unit = (L.W - 2 * side) / total
            for c, k in enumerate(row):
                w = unit * k[2]
                out.append((r, c, k, Rect(int(x + gap / 2), top + r * rh +
                                          gap // 2, int(w - gap),
                                          rh - gap)))
                x += w
        return out

    def key_at(self, x, y, L):
        for r, c, k, rc in self.geometry(L):
            if rc.x <= x < rc.x + rc.w and rc.y <= y < rc.y + rc.h:
                return (r, c)
        return None

    def key(self, rc, L):
        rows = self.rows()
        r = min(rc[0], len(rows) - 1)
        c = min(rc[1], len(rows[r]) - 1)
        return rows[r][c]

    # ---------------------------------------------- actions

    def press(self, rc, L, now):
        self.cur = rc
        self.flash = (rc, now)
        self.do(self.key(rc, L)[1], now)

    def do(self, act, now):
        if act.startswith("t:"):
            ch = act[2:]
            if self.shift and ch.isalpha():
                ch = ch.upper()
                if self.shift == 1:
                    self.shift = 0
            self.send("t " + ch)
        elif act == "space":
            self.send("t  ")
        elif act == "back":
            self.send("b")
        elif act == "shift":
            if self.shift == 1 and now - self.shift_t < 0.45:
                self.shift = 2
            else:
                self.shift = 0 if self.shift else 1
            self.shift_t = now
        elif act == "layer":
            self.symbols = not self.symbols
            self.shift = 0
        elif act == "reveal":
            self.send("reveal %d" % (0 if self.state.get("reveal") else 1))
        elif act in ("ok", "cancel"):
            self.send(act)

    def move(self, dx, dy, L):
        rows = self.rows()
        r, c = self.cur
        r = min(r, len(rows) - 1)
        c = min(c, len(rows[r]) - 1)
        if dx:
            c = (c + dx) % len(rows[r])
        if dy:
            geo = {(gr, gc): rc for gr, gc, _, rc in self.geometry(L)}
            cx = geo[(r, c)].x + geo[(r, c)].w / 2
            r = (r + dy) % len(rows)
            c = min(range(len(rows[r])), key=lambda i: abs(
                geo[(r, i)].x + geo[(r, i)].w / 2 - cx))
        self.cur = (r, c)

    # ---------------------------------------------- input

    def touch(self, kind, x, y, L, now):
        if kind in (EV_FDOWN, EV_MDOWN):
            self.down = self.key_at(x, y, L)
            if self.down and self.key(self.down, L)[1] == "back":
                self.hold, self.hold_t = ("back",), now
        elif kind in (EV_FUP, EV_MUP):
            rc = self.key_at(x, y, L)
            if self.hold == ("back",):
                self.hold = None
                if rc == self.down:  # a short tap still deletes once
                    self.press(rc, L, now)
            elif rc is not None and rc == self.down:
                self.press(rc, L, now)
            self.down = None

    def pad(self, acts, L, now):
        for act in acts:
            if act[0] in ("move", "hmove"):
                d = act[1]
                if not d:
                    self.hold = None
                    continue
                dx, dy = (d, 0) if act[0] == "hmove" else (0, d)
                self.move(dx, dy, L)
                self.hold, self.hold_t = ("move", dx, dy), now
            elif act[0] == "btn":
                code, value = act[1], act[2]
                if code == self.keys_b:
                    if value:
                        self.do("back", now)
                        self.hold, self.hold_t = ("back",), now
                    elif self.hold == ("back",):
                        self.hold = None
                elif not value:
                    continue
                elif code == self.keys_ok:
                    self.press(self.cur, L, now)
                elif code == self.keys_x:
                    self.do("space", now)
                elif code == self.keys_y:
                    self.do("shift", now)
                elif code == BTN_L1:
                    self.do("layer", now)
                elif code == BTN_START:
                    self.do("ok", now)
                elif code == BTN_SELECT:
                    self.do("cancel", now)
        if self.hold and now - self.hold_t > self.REPEAT_DELAY:
            self.hold_t = now - self.REPEAT_DELAY + self.REPEAT_EVERY
            if self.hold[0] == "move":
                self.move(self.hold[1], self.hold[2], L)
            else:
                self.send("b")

    @property
    def busy(self):
        return self.flash[0] is not None or self.hold is not None

    # ---------------------------------------------- drawing

    def draw(self, ren, txt, L, top, now):
        u = L.u
        fill(ren, (0, 0, 0, 110), 0, 0, L.W, L.H)
        fill(ren, (0, 0, 0, 80), 0, 0, L.W, L.head)
        fill(ren, (255, 255, 255, 40), 0, L.head - 1, L.W, 1)
        st = self.state or {}
        size = int(L.head * 0.30)
        n = int(st.get("length", 0))
        right = "%d character%s" % (n, "" if n == 1 else "s")
        rw = txt.width(right, "Medium", int(size * 0.75))
        txt.draw(st.get("title", "") or "Type", "SemiBold", size, WHITE,
                 L.list_x + int(0.6 * u), (L.head - int(size * 1.2)) // 2,
                 L.W - rw - int(9 * u))
        txt.draw(right, "Medium", int(size * 0.75), (230, 232, 240),
                 L.W - rw - int(3 * u),
                 (L.head - int(size * 0.75 * 1.2)) // 2, alpha=200)
        if self.flash[0] is not None and now - self.flash[1] > 0.18:
            self.flash = (None, 0.0)
        accent = mix(top, WHITE, 0.25)
        for r, c, k, rc in self.geometry(L):
            act = k[1]
            special = not act.startswith("t:")
            on = (act == "shift" and self.shift) or \
                 (act == "layer" and self.symbols) or \
                 (act == "reveal" and st.get("reveal"))
            if act == "ok":
                col = accent + (255,)
            elif on:
                col = mix(top, WHITE, 0.55) + (255,)
            elif special:
                col = (255, 255, 255, 34)
            else:
                col = (255, 255, 255, 62)
            if self.flash[0] == (r, c) or self.down == (r, c):
                col = (255, 255, 255, 230)
            rounded(ren, col, rc.x, rc.y, rc.w, rc.h, int(1.2 * u))
            if (r, c) == self.cur:  # pad selector: a ring
                ring = max(3, int(0.6 * u))
                rounded(ren, WHITE + (255,), rc.x - ring, rc.y - ring,
                        rc.w + 2 * ring, ring, ring // 2)
                rounded(ren, WHITE + (255,), rc.x - ring, rc.y + rc.h,
                        rc.w + 2 * ring, ring, ring // 2)
                fill(ren, WHITE, rc.x - ring, rc.y, ring, rc.h)
                fill(ren, WHITE, rc.x + rc.w, rc.y, ring, rc.h)
            label = self.label(k)
            dark = act == "ok" or on or self.flash[0] == (r, c) or \
                self.down == (r, c)
            px = int(rc.h * (0.40 if len(label) == 1 else 0.30))
            glyph = {"shift": "caps" if self.shift == 2 else "shift",
                     "back": "back"}.get(act)
            if glyph:  # shapes, not font symbols
                key_glyph(ren, glyph, INK if dark else WHITE, rc)
            else:
                txt.draw(label, "SemiBold", px, INK if dark else WHITE,
                         rc.x, rc.y + (rc.h - int(px * 1.2)) // 2, rc.w,
                         align="center")


# ============================================================ layout


class Layout:
    """All sizes, from the bottom screen's pixel size."""

    def __init__(self, W, H):
        self.W, self.H = W, H
        u = H / 100.0
        self.u = u
        self.head = int(13 * u)
        self.rail = max(int(W * 0.060), int(6.5 * u))   # slim side rail
        self.edge = int(1.6 * u)                        # rail to screen edge
        rx = W - self.rail - self.edge
        self.rail_x = rx
        # the list (and its selector) keeps clear of both screen edges
        # and of the rail
        self.list_x = int(4.0 * u)
        # info box on the right of the list (like Art Book Next's game
        # list): the selected game's picture, details and description
        self.panel_w = int((rx - self.list_x) * 0.42)
        self.panel_x = rx - int(2.0 * u) - self.panel_w
        self.list_w = self.panel_x - int(2.5 * u) - self.list_x
        self.top = self.head + int(2.0 * u)
        self.view = H - self.top - int(1.0 * u)
        self.row = int(15.5 * u)
        self.gap = max(2, int(1.0 * u))
        self.cover = self.row - self.gap - int(3.0 * u)
        self.radius = int(2.4 * u)
        # rail: up button, track, down button (slim, pill-shaped)
        self.btn = int(self.rail - 1.8 * u)             # button width
        self.btn_h = int(11 * u)                        # button height
        self.up = Rect(int(rx + (self.rail - self.btn) / 2),
                       int(self.top), self.btn, self.btn_h)
        self.down = Rect(self.up.x, int(H - self.btn_h - 1.4 * u),
                         self.btn, self.btn_h)
        self.track_y = self.up.y + self.btn_h + int(2.0 * u)
        self.track_h = self.down.y - int(2.0 * u) - self.track_y
        self.track_x = int(rx + self.rail / 2)

    def row_at(self, y, off, n):
        if y < self.top:
            return -1
        i = int((y - self.top + off) // self.row)
        return i if 0 <= i < n else -1

    def hit(self, x, y):
        """'up', 'down', 'track', 'list' or None."""
        # the rail is slim, so its touch zone reaches a little past it
        if x >= self.rail_x - 2.5 * self.u:
            for name, r in (("up", self.up), ("down", self.down)):
                pad = int(2.5 * self.u)
                if (r.x - pad <= x < r.x + r.w + pad and
                        r.y - pad <= y < r.y + r.h + pad):
                    return name
            if self.track_y - self.u * 3 <= y <= (self.track_y +
                                                 self.track_h + self.u * 3):
                return "track"
            return None
        if x >= self.panel_x - 1.0 * self.u:
            return None              # the info box takes no touches
        return "list" if y >= self.top else None


# ========================================================= scrolling


class Scroll:
    """Finger scrolling with fling, plus eased moves to a target."""

    TAP_MOVE = 14      # px a finger may wander and still be a tap
    TAP_TIME = 0.5

    def __init__(self):
        self.reset()

    def reset(self):
        self.off = 0.0
        self.vel = 0.0
        self.goal = None
        self.down = False
        self.moved = 0.0
        self.t_down = self.t_last = 0.0
        self.y_last = 0.0

    def press(self, y, now):
        self.down, self.moved, self.vel, self.goal = True, 0.0, 0.0, None
        self.y_down = y
        self.long_done = False
        self.t_down = self.t_last = now
        self.y_last = y

    def drag(self, y, now):
        if not self.down:
            return
        dy = y - self.y_last
        self.y_last = y
        self.moved += abs(dy)
        self.off -= dy
        dt = max(now - self.t_last, 1e-3)
        self.t_last = now
        self.vel = 0.7 * self.vel + 0.3 * (-dy / dt)

    def long_press(self, now):
        """y of a finger held still for a while (once), else None."""
        if (self.down and not self.long_done and
                self.moved < self.TAP_MOVE and now - self.t_down > 0.6):
            self.long_done = True
            return self.y_down
        return None

    def release(self, now):
        """True if the touch was a tap."""
        if not self.down:
            return False
        self.down = False
        if self.long_done:
            return False
        tap = self.moved < self.TAP_MOVE and now - self.t_down < self.TAP_TIME
        if tap:
            self.vel = 0.0
        return tap

    def aim(self, off):
        self.goal, self.vel = float(off), 0.0

    def step(self, dt, top):
        top = max(top, 0.0)
        if self.down:
            pass
        elif self.goal is not None:
            self.goal = min(max(self.goal, 0.0), top)
            d = self.goal - self.off
            self.off += d * min(1.0, dt * 14)
            if abs(d) < 0.8:
                self.off, self.goal = self.goal, None
        elif self.vel:
            self.off += self.vel * dt
            self.vel *= 0.03 ** dt
            if abs(self.vel) < 10:
                self.vel = 0.0
        self.off = min(max(self.off, 0.0), top)

    @property
    def moving(self):
        return self.down or bool(self.vel) or self.goal is not None


def bring_into_view(sc, i, L):
    cur = sc.off if sc.goal is None else sc.goal
    y = i * L.row
    if y < cur:
        sc.aim(y)
    elif y + L.row > cur + L.view:
        sc.aim(y + L.row - L.view)


# ============================================================ drawing


WHITE = (255, 255, 255)
INK = (14, 16, 24)


def draw_backdrop(ren, L, top, bot, ox=0):
    bands = 40
    for k in range(bands):
        f = k / (bands - 1)
        f = f * f * (3 - 2 * f)
        y0 = L.H * k // bands
        fill(ren, mix(mix(top, bot, 0.35), bot, f), int(ox), y0, L.W,
             L.H * (k + 1) // bands - y0 + 1)


def draw_shade(ren, L, ox=0):
    """Darker towards the bottom and behind the header, so the list
    reads well on any picture."""
    bands = 24
    for k in range(bands):
        f = k / (bands - 1.0)
        y0 = L.H * k // bands
        fill(ren, (0, 0, 0, int(70 * f * f)), int(ox), y0, L.W,
             L.H * (k + 1) // bands - y0)


def draw_header(ren, txt, L, top, label, title, sel, n, icon=None,
                shot=None, logo=None):
    u = L.u
    fill(ren, (0, 0, 0, 70), 0, 0, L.W, L.head)
    fill(ren, (255, 255, 255, 40), 0, L.head - 1, L.W, 1)
    x = L.list_x + int(0.6 * u)
    if logo:  # the theme's own system logo stands for icon, label, title
        t, lw, lh = logo
        k = min(L.head * 0.66 / max(lh, 1), L.W * 0.45 / max(lw, 1))
        dw, dh = int(lw * k), int(lh * k)
        render_copy(ren, t, None, ctypes.byref(Rect(
            x, (L.head - dh) // 2, dw, dh)))
        icon, label, title = None, "", ""
    if icon:
        t, iw, ih = icon
        s = int(L.head * 0.86)
        render_copy(ren, t, None, ctypes.byref(Rect(
            x, (L.head - s) // 2, s, s)))
        x += s + int(1.4 * u)
    size = int(L.head * 0.30)
    if label:
        pw = txt.width(label, "Bold", int(size * 0.72)) + int(3.2 * u)
        ph = int(L.head * 0.46)
        py = (L.head - ph) // 2
        rounded(ren, mix(top, WHITE, 0.25), x, py, pw, ph, ph // 2)
        txt.draw(label, "Bold", int(size * 0.72), INK,
                 x, py + (ph - int(size * 0.72 * 1.2)) // 2 + 1, pw,
                 align="center")
        x += pw + int(2.2 * u)
    right = "%d / %d" % (sel + 1, n) if n else ""
    rw = txt.width(right, "Medium", int(size * 0.78)) if right else 0
    count_x = L.W - rw - int(3 * u)
    if shot:  # the selected game's screenshot, left of the counter
        t, sw, sh = shot
        bh = int(L.head * 0.78)
        bw = int(bh * sw / max(sh, 1))
        sx = L.W - rw - int(5 * u) - bw
        sy = (L.head - bh) // 2
        rounded(ren, (0, 0, 0, 120), sx - 3, sy - 3, bw + 6, bh + 6, 6)
        render_copy(ren, t, None, ctypes.byref(Rect(sx, sy, bw, bh)))
        rw += bw + int(2 * u)
    txt.draw(title, "SemiBold", size, WHITE,
             x, (L.head - int(size * 1.2)) // 2,
             L.W - x - rw - int(4 * u))
    if right:
        txt.draw(right, "Medium", int(size * 0.78), (230, 232, 240),
                 count_x,
                 (L.head - int(size * 0.78 * 1.2)) // 2, alpha=200)


def draw_feature(ren, L, art):
    """The selected game's cover, big and faded, behind the list."""
    if not art:
        return
    t, w, h = art
    k = min(L.view * 0.96 / h, L.rail_x * 0.62 / w)
    dw, dh = int(w * k), int(h * k)
    x = L.rail_x - dw - int(1.5 * L.u)
    y = L.top + (L.view - dh) // 2
    tex_alpha(t, 105)
    render_copy(ren, t, None, ctypes.byref(Rect(x, y, dw, dh)))
    tex_alpha(t, 255)


def wrap(txt, s, weight, px, maxw, lines):
    """Up to `lines` lines of s that fit maxw; the last ends in an ellipsis
    when it had to cut."""
    out, cur = [], ""
    for word in s.split():
        test = (cur + " " + word).strip()
        if txt.width(test, weight, px) <= maxw or not cur:
            cur = test
            continue
        out.append(cur)
        cur = word
        if len(out) == lines:
            break
    if len(out) < lines and cur:
        out.append(cur)
        cur = ""
    if cur and out:  # text left over: mark the cut
        last = out[-1]
        while last and txt.width(last + "…", weight, px) > maxw:
            last = last[:-1]
        out[-1] = last.rstrip() + "…"
    return out


def stars(rating):
    try:
        r = float(rating)
    except (TypeError, ValueError):
        return ""
    if r > 1:      # some scrapers give 0..5 or 0..10
        r = r / 5.0 if r <= 5 else r / 10.0
    full = int(round(max(0.0, min(1.0, r)) * 5))
    return "★" * full + "☆" * (5 - full)


def draw_panel(ren, txt, L, g, pic, top):
    """The info box on the right: picture, title, details, description."""
    if g is None:
        return
    u = L.u
    x, w = L.panel_x, L.panel_w
    y0, h = L.top, L.view
    rounded(ren, (0, 0, 0, 0), x, y0, w, h, int(2.0 * u))
    pad = int(2.4 * u)
    ix, iw = x + pad, w - 2 * pad
    y = y0 + pad
    # picture: screenshot (or cover), as big as fits the top half
    if pic:
        t, pw, ph = pic
        k = min(iw / pw, (h * 0.42) / ph)
        dw, dh = int(pw * k), int(ph * k)
        render_copy(ren, t, None, ctypes.byref(Rect(
            ix + (iw - dw) // 2, y, dw, dh)))
        y += dh + int(2.0 * u)
    # title
    tpx = int(4.4 * u)
    for line in wrap(txt, g.name, "Bold", tpx, iw, 2):
        txt.draw(line, "Bold", tpx, WHITE, ix, y, iw)
        y += int(tpx * 1.25)
    y += int(0.8 * u)
    # details
    m = g.meta
    year = m.get("releasedate", "")[:4]
    rows = []
    if m.get("genre") or year:
        rows.append("  ·  ".join(v for v in (m.get("genre", ""), year) if v))
    if m.get("developer"):
        rows.append(m["developer"])
    if m.get("publisher") and m.get("publisher") != m.get("developer"):
        rows.append(m["publisher"])
    if m.get("players"):
        n = m["players"]
        rows.append(n + (" player" if n == "1" else " players"))
    dpx = int(2.9 * u)
    accent = mix(top, WHITE, 0.55)
    for r in rows:
        txt.draw(r, "Medium", dpx, (215, 220, 232), ix, y, iw)
        y += int(dpx * 1.4)
    st = stars(m.get("rating"))
    if st:
        txt.draw(st, "Medium", dpx, accent, ix, y, iw)
        y += int(dpx * 1.4)
    # description, as much as fits
    desc = " ".join(m.get("desc", "").split())
    if desc:
        y += int(1.0 * u)
        spx = int(2.6 * u)
        lh = int(spx * 1.35)
        room = (y0 + h - pad - y) // lh
        if room > 0:
            for line in wrap(txt, desc, "Regular", spx, iw, room):
                txt.draw(line, "Regular", spx, (190, 196, 210), ix, y, iw)
                y += lh


def focus_of(i, L, sel_y):
    """How much row i is the selected one, 0..1. Follows the gliding
    selector, so the glow fades from one game to the next."""
    return max(0.0, 1.0 - abs(i * L.row - sel_y) / float(L.row))


def draw_glow_text(txt, s, weight, px, col, x, y, maxw, light, amount):
    """Text with a soft halo of the system's light colour behind it."""
    if amount > 0.02:
        # light smeared in rings around the letters reads as a glow
        for k, frac in ((1, 0.07), (2, 0.14), (3, 0.22)):
            rad = max(1, int(px * frac))
            for n in range(12):
                a = n * math.pi / 6
                txt.draw(s, weight, px, light,
                         x + int(rad * math.cos(a)),
                         y + int(rad * math.sin(a)), maxw,
                         alpha=int((34, 20, 11)[k - 1] * amount))
    return txt.draw(s, weight, px, col, x, y, maxw,
                    alpha=int(160 + 95 * min(amount, 1.0)))


def draw_rows(ren, txt, covers, L, sc, games, sel, flash, top, now, sel_y, icon=None):
    u = L.u
    use_covers = not os.path.exists("/storage/.config/duo-shelf-icons")
    clip_rect(ren, ctypes.byref(Rect(0, L.top - int(1.5 * u),
                                     L.panel_x - int(1.0 * u),
                                     L.view + int(3 * u))))
    first = max(0, int(sc.off // L.row))
    last = min(len(games) - 1, int((sc.off + L.view) // L.row))
    for i in range(max(0, first - 4), min(len(games), last + 5)):
        if use_covers:
            covers.want(games[i].art)
    name_px = int(L.row * 0.235)
    info_px = int(L.row * 0.165)
    h = L.row - L.gap
    light = mix(top, WHITE, 0.55)
    # the glow breathes gently while it rests; a tap or A flashes it
    breathe = 0.88 + 0.12 * math.sin(now * 2.6)
    tap = 0.0
    if flash[0] >= 0:
        tap = max(0.0, 1.0 - (now - flash[1]) / 0.6)
    for i in range(first, last + 1):
        g = games[i]
        y = L.top + i * L.row - int(sc.off)
        x, w = L.list_x, L.list_w
        f = focus_of(i, L, sel_y)
        f = f * f * (3 - 2 * f)                # eased
        boost = f * (breathe + (tap if i == flash[0] else 0.0) * 0.6)
        # the cover: a little bigger and haloed when selected; the cover
        # itself is drawn clean (no shadow box, no rim, full opacity)
        grow = 1.0 + 0.10 * f
        size = int(L.cover * grow)
        cx = x + int(2.2 * u) - (size - L.cover) // 2
        cy = y + (h - size) // 2
        e = covers.get(g.art) if (g.art and use_covers) else None
        if e is None and icon and not use_covers:
            t0, w0, h0 = icon  # the system's own transparent icon
            k0 = min(L.cover / max(w0, 1), L.cover / max(h0, 1))
            e = (t0, int(w0 * k0), int(h0 * k0))
        if e:
            t, tw, th = e
            dw, dh = int(tw * grow), int(th * grow)
            dx = cx + (size - dw) // 2
            dy = cy + (size - dh) // 2
        else:
            dw = dh = size
            dx, dy = cx, cy
        rr = max(3, int(L.radius * 0.6))
        if e:
            render_copy(ren, t, None, ctypes.byref(Rect(dx, dy, dw, dh)))
        else:  # no cover: just its first letter, no box
            txt.draw(g.name[:1].upper(), "Bold", int(dw * 0.45),
                     WHITE, dx, dy + int(dh * 0.22), dw,
                     align="center", alpha=int(140 + 100 * f))
        if boost > 0.02 and (use_covers or not icon):
            gt = covers.glow_for(g.art) if (e and use_covers and g.art) \
                else None
            if gt:  # the glow follows the picture's own shape
                tint = mix(light, WHITE, 0.35)
                _tex_color(gt, int(tint[0]), int(tint[1]), int(tint[2]))
                _tex_alpha(gt, max(0, min(255, int(255 * boost))))
                render_copy(ren, gt, None,
                            ctypes.byref(Rect(dx, dy, dw, dh)))
            else:
                ring = max(2, min(int(2.4 * u), min(dw, dh) // 5))
                glow_in(ren, light, dx, dy, dw, dh, rr, ring,
                        int(235 * boost))
                glow_in(ren, WHITE, dx, dy, dw, dh, rr, max(1, ring // 3),
                        int(150 * boost))
        tx = x + int(2.2 * u) + L.cover + int(3.2 * u) + int(1.2 * u * f)
        tw_max = x + w - tx - int(1.0 * u)
        on = i == sel
        weight = "Bold" if on else "SemiBold"
        sub = mix((190, 196, 212), WHITE, f)
        if g.info:
            draw_glow_text(txt, g.name, weight, name_px, WHITE, tx,
                           y + h // 2 - int(name_px * 1.25), tw_max,
                           light, boost)
            txt.draw(g.info, "Medium", info_px, sub, tx,
                     y + h // 2 + int(info_px * 0.15), tw_max,
                     alpha=255)
        else:
            draw_glow_text(txt, g.name, weight, name_px, WHITE, tx,
                           y + (h - int(name_px * 1.2)) // 2, tw_max,
                           light, boost)
    clip_rect(ren, None)


def draw_rail(ren, txt, L, sc, games, sel, pressed, top):
    u = L.u
    for name, r in (("up", L.up), ("down", L.down)):
        col = mix(top, WHITE, 0.3) + (255,) if pressed == name \
            else (255, 255, 255, 34)
        rounded(ren, col, r.x, r.y, r.w, r.h, r.w // 2)
        triangle(ren, INK if pressed == name else WHITE,
                 r.x + r.w // 2, r.y + r.h // 2, int(r.w * 0.46),
                 name == "up")
    n = len(games) if games else 0
    tw = max(3, int(0.45 * u))
    fill(ren, (255, 255, 255, 40), L.track_x - tw // 2, L.track_y,
         tw, L.track_h)
    if not n:
        return
    total = n * L.row
    if total <= L.view:
        frac_h, frac_y = 1.0, 0.0
    else:
        frac_h = max(0.08, L.view / total)
        frac_y = sc.off / (total - L.view)
    th = int(L.track_h * frac_h)
    ty = L.track_y + int((L.track_h - th) * frac_y)
    knob = int(min(L.rail * 0.72, 6.5 * u))
    rounded(ren, WHITE + (230,), L.track_x - tw, ty, tw * 2, th, tw)
    # the letter of the selected game, on a knob that rides the track
    letter = games[min(sel, n - 1)].name[:1].upper()
    ky = min(max(ty + th // 2 - knob // 2, L.track_y),
             L.track_y + L.track_h - knob)
    rounded(ren, mix(top, WHITE, 0.25) + (255,),
            L.track_x - knob // 2, ky, knob, knob, knob // 2)
    px = int(knob * 0.52)
    txt.draw(letter, "Bold", px, INK, L.track_x - knob // 2,
             ky + (knob - int(px * 1.2)) // 2, knob, align="center")


def draw_message(ren, txt, L, msg, sub="", icon=None):
    size = int(L.u * 4.2)
    if icon:
        t, iw, ih = icon
        s = int(L.H * 0.30)
        render_copy(ren, t, None, ctypes.byref(Rect(
            (L.rail_x - s) // 2, L.H // 2 - size - s - int(2 * L.u), s, s)))
    txt.draw(msg, "SemiBold", size, WHITE, 0, L.H // 2 - size,
             L.rail_x, align="center")
    if sub:
        txt.draw(sub, "Medium", int(size * 0.7), (220, 224, 235),
                 0, L.H // 2 + int(size * 0.5), L.rail_x, align="center",
                 alpha=180)


# =============================================================== main


def displays():
    """[(index, name, Rect)] of the connected screens."""
    out = []
    for i in range(num_displays()):
        r = Rect()
        if display_bounds(i, ctypes.byref(r)) == 0 and r.w and r.h:
            name = (display_name(i) or b"").decode("utf-8", "replace")
            out.append((i, name, r))
    return out


def bottom_display():
    """The bottom screen: DUO_DISPLAY if set, else the smaller screen.

    On the Pocket Duo the top screen is the big 16:9 one; the bottom is
    the smaller, squarer one (by pixel count, whatever the rotation).
    """
    found = displays()
    for i, name, r in found:
        sys.stderr.write("duo-shelf: screen %d %r %dx%d at %d,%d\n"
                         % (i, name, r.w, r.h, r.x, r.y))
    want = os.environ.get("DUO_DISPLAY", "").strip()
    if want:
        if want.isdigit():
            return int(want)
        for i, name, r in found:
            if want.lower() in name.lower():
                return i
    if len(found) < 2:
        return found[0][0] if found else 0
    return min(found, key=lambda d: (d[2].w * d[2].h,
                                     abs(d[2].w / d[2].h - 4 / 3)))[0]


def read_system():
    try:
        with open(SYSTEM_FILE) as f:
            return f.read().strip()
    except OSError:
        return ""


def touch_point(kind, raw, W, H):
    """Pixel position of a finger or mouse event, or None."""
    if kind in (EV_FDOWN, EV_FUP, EV_FMOTION):
        return (struct.unpack_from("<f", raw, 24)[0] * W,
                struct.unpack_from("<f", raw, 28)[0] * H)
    if struct.unpack_from("<I", raw, 12)[0] == TOUCH_MOUSE_ID:
        return None
    if kind == EV_MOTION and not struct.unpack_from("<I", raw, 16)[0]:
        return None
    return (struct.unpack_from("<i", raw, 20)[0],
            struct.unpack_from("<i", raw, 24)[0])


def remove_active(*_):
    try:
        os.remove(ACTIVE_FILE)
    except OSError:
        pass


class Shelf:
    REPEAT_DELAY, REPEAT_EVERY = 0.34, 0.085

    def __init__(self):
        os.makedirs(RUN, exist_ok=True)
        # ROCKNIX's KWin script (dualscreen.js) sends fullscreen windows to
        # the main screen unless the title says otherwise ("Bottom", ...)
        if os.environ.get("WAYLAND_DISPLAY"):
            os.environ.setdefault("SDL_VIDEODRIVER", "wayland")
        os.environ.setdefault("SDL_VIDEO_WAYLAND_WMCLASS", "duo-shelf")
        sdl_hint(b"SDL_TOUCH_MOUSE_EVENTS", b"0")
        sdl_hint(b"SDL_RENDER_SCALE_QUALITY", b"1")
        if sdl_init(INIT_VIDEO) != 0:
            sys.exit("duo-shelf: " + (sdl_error() or b"").decode())
        disp = bottom_display()
        pos = WIN_POS_ON | disp
        self.win = create_window(b"Duo Shelf Bottom", pos, pos, 640, 480,
                                 WIN_FLAGS)
        if not self.win:
            sys.exit("duo-shelf: " + (sdl_error() or b"").decode())
        got = window_display(self.win)
        if got != disp:  # landed on the wrong screen: move, fullscreen again
            r = Rect()
            if display_bounds(disp, ctypes.byref(r)) == 0:
                set_fullscreen(self.win, 0)
                set_window_pos(self.win, r.x, r.y)
                set_fullscreen(self.win, 0x1001)
            got = window_display(self.win)
        sys.stderr.write("duo-shelf: bottom screen is display %d, window on "
                         "%d\n" % (disp, got))
        self.ren = create_renderer(self.win, -1, 0)
        if not self.ren:
            sys.exit("duo-shelf: " + (sdl_error() or b"").decode())
        show_cursor(0)
        blend_mode(self.ren, 1)
        draw_colour(self.ren, 0, 0, 0, 255)
        clear(self.ren)
        present(self.ren)
        self.txt = Text(self.ren)
        self.pics = Pictures(self.ren)
        self.look = ThemeLook(self.pics)
        self.mirror = TopMirror(self.ren)
        self.keys = SystemKeys()
        self.key_quiet = 0.0
        self.kb = Keyboard()
        self.pal = Palette()
        self.lib = Library()
        self.pad = Gamepad()
        self.sc = Scroll()
        self.covers = None
        self.big = None
        self.sel_since = 0.0
        self.sel_seen = -1
        self.system = ""
        self.sel = 0
        self.sel_y = 0.0
        self.flash = (-1, 0.0)
        self.pressed = None
        self.dragging_track = False
        self.hold = 0
        self.hold_t = 0.0
        self.hidden = False
        self.dark = False
        self.dark_drawn = False
        self.slide = None
        self.last_awake = 0.0
        self.last_poll = 0.0
        self.last_frame = self.born = time.time()
        self.shot_done = False
        with open(ACTIVE_FILE, "w") as f:
            f.write("%d\n" % os.getpid())
        atexit.register(remove_active)
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    # -------------------------------------------------- helpers

    def games(self):
        return (self.lib.games(self.system) or []) if self.system else []

    def start(self, i):
        g = self.games()
        if 0 <= i < len(g):
            self.sel = i
            self.flash = (i, time.time())
            threading.Thread(target=launch, args=(g[i].path,),
                             daemon=True).start()

    def options(self, i):
        g = self.games()
        if 0 <= i < len(g):
            self.sel = i
            threading.Thread(target=open_options, args=(g[i].path,),
                             daemon=True).start()

    def select(self, i, L):
        n = len(self.games())
        if n:
            self.sel = min(max(i, 0), n - 1)
            bring_into_view(self.sc, self.sel, L)

    def per_page(self, L):
        return max(1, L.view // L.row - 1)

    def jump_track(self, y, L):
        n = len(self.games())
        if not n or L.track_h <= 0:
            return
        f = min(max((y - L.track_y) / L.track_h, 0.0), 1.0)
        self.sel = min(int(f * n), n - 1)
        self.sc.goal = None
        self.sc.vel = 0.0
        self.sc.off = max(0.0, self.sel * L.row - L.view / 2 + L.row / 2)

    # -------------------------------------------------- input

    def touch(self, kind, raw, L):
        p = touch_point(kind, raw, L.W, L.H)
        if p is None:
            return
        x, y = p
        now = time.time()
        if self.dark:  # first touch only wakes the screens
            if kind in (EV_FDOWN, EV_MDOWN):
                threading.Thread(target=es_awake, daemon=True).start()
            return
        if now - self.last_awake > 3:  # touches keep the screensaver away
            self.last_awake = now
            threading.Thread(target=es_awake, daemon=True).start()
        if self.kb.open:
            self.kb.touch(kind, x, y, L, now)
            return
        if os.path.exists(MENU_FILE):
            return
        if kind in (EV_FDOWN, EV_MDOWN):
            where = L.hit(x, y)
            if where in ("up", "down"):
                self.pressed = where
            elif where == "track":
                self.dragging_track = True
                self.jump_track(y, L)
            elif where == "list":
                self.sc.press(y, now)
        elif kind in (EV_FMOTION, EV_MOTION):
            if self.dragging_track:
                self.jump_track(y, L)
            elif not self.pressed:
                self.sc.drag(y, now)
        else:
            if self.pressed:
                if L.hit(x, y) == self.pressed:
                    d = -1 if self.pressed == "up" else 1
                    self.page(d, L)
                self.pressed = None
            elif self.dragging_track:
                self.dragging_track = False
            elif self.sc.release(now):
                i = L.row_at(y, self.sc.off, len(self.games()))
                if i >= 0:
                    self.start(i)

    def page(self, d, L):
        n = len(self.games())
        if not n:
            return
        step = self.per_page(L)
        base = self.sc.off if self.sc.goal is None else self.sc.goal
        self.sc.aim(base + d * step * L.row)
        self.sel = min(max(self.sel + d * step, 0), n - 1)

    def to_top(self):
        """The list back to its first game."""
        self.sel = 0
        self.sc.aim(0)

    def system_keys(self, L, now):
        """Home and Return, whatever runs on either screen."""
        for key in self.keys.take():
            if now < self.key_quiet:   # a game is still closing
                continue
            if DEBUG:
                sys.stderr.write("duo-shelf: %s\n" % key)
            if self.dark:              # the screensaver: just wake up
                threading.Thread(target=es_awake, daemon=True).start()
                continue
            if self.hidden or os.path.exists(GAME_FILE):
                # in a game: both leave it; ES gets Home once it is back
                self.key_quiet = now + 2.0
                threading.Thread(target=quit_game, daemon=True).start()
                if key == "home":
                    self.to_top()
                    threading.Thread(target=es_post, args=("/duo/home",),
                                     daemon=True).start()
                continue
            if self.kb.open:
                self.kb.send("cancel")
                if key == "home":
                    self.to_top()
                    threading.Thread(target=es_post, args=("/duo/home",),
                                     daemon=True).start()
                continue
            if key == "home":
                self.to_top()
                threading.Thread(target=es_post, args=("/duo/home",),
                                 daemon=True).start()
            elif os.path.exists(MENU_FILE):
                threading.Thread(target=es_post, args=("/duo/back",),
                                 daemon=True).start()
            else:                      # nothing open: back to the top
                self.to_top()

    def gamepad(self, L, now):
        acts = self.pad.take()
        if self.hidden or self.dark:   # in a game, or ES is waking up
            self.hold = 0
            return
        if self.kb.open:
            self.hold = 0
            self.kb.pad(acts, L, now)
            return
        if os.path.exists(MENU_FILE):  # the top screen's menu has the pad
            self.hold = 0
            self.pressed = None
            return
        opt = int(os.environ.get("DUO_OPTIONS", "0x13a"), 0)
        for act in acts:
            if act[0] == "btn" and act[1] == opt and act[2] == 1:
                self.options(self.sel)
                continue
            if act[0] in ("hmove", "btn"):
                continue
            if act[0] == "move":
                self.hold = act[1]
                if self.hold:
                    self.select(self.sel + self.hold, L)
                    self.hold_t = now
            elif act[0] == "page":
                self.page(act[1], L)
            elif act[0] == "start":
                self.start(min(self.sel, len(self.games()) - 1))
        if self.hold and now - self.hold_t > self.REPEAT_DELAY:
            self.hold_t = now - self.REPEAT_DELAY + self.REPEAT_EVERY
            self.select(self.sel + self.hold, L)
        n = len(self.games())
        y = self.sc.long_press(now)
        if y is not None:
            i = L.row_at(y, self.sc.off, n)
            if i >= 0:
                self.flash = (i, now)
                self.options(i)
        if self.pad.stick and n:
            dt = min(now - self.last_frame, 0.1)
            self.sc.goal, self.sc.vel = None, 0.0
            self.sc.off += self.pad.stick * L.row * 10 * dt
            self.sc.off = min(max(self.sc.off, 0.0),
                              max(n * L.row - L.view, 0))
            mid = int((self.sc.off + L.view / 2) // L.row)
            self.sel = min(max(mid, 0), n - 1)

    # -------------------------------------------------- state

    def poll(self, now):
        if now - self.last_poll < 0.004:
            return
        self.last_poll = now
        s = read_system()
        if s != self.system:
            if self.system and s:  # slide the backdrop like the carousel
                order = list(self.lib.names)
                d = 1
                if self.system in order and s in order:
                    d = order.index(s) - order.index(self.system)
                    if abs(d) > len(order) / 2:      # wrapped around
                        d = -d
                self.slide = (self.system, now, 1 if d >= 0 else -1)
            self.system = s
            self.sel = 0
            self.sel_y = 0.0
            self.sc.reset()
        if self.system:
            self.lib.request(self.system)
            self.look.request(self.system)
        saver = os.path.exists(SAVER_FILE) and not self.hidden
        if saver != self.dark:
            self.dark = saver
            threading.Thread(target=second_screen,
                             args=("off" if saver else "on",),
                             daemon=True).start()
            self.hold = 0
        running = os.path.exists(GAME_FILE)
        if running != self.hidden:
            (hide_window if running else show_window)(self.win)
            self.hidden = running

    # -------------------------------------------------- frame

    SLIDE = 0.26   # seconds the backdrop takes to slide to a new system

    def colours(self, system):
        """(top, bottom, label, look) for a system."""
        top, bot, label = self.pal.get(system)
        look = self.look.get(system)
        if look and look.accent:
            top = look.accent
            bot = mix(look.accent, (0, 0, 0), 0.8)
        return top, bot, label, look

    def draw_back(self, system, L, ox=0):
        """One system's backdrop, shifted ox pixels sideways."""
        top, bot, _, look = self.colours(system)
        mirror = self.mirror.get(system)
        art = None
        if not mirror and look and look.art:
            art = self.pics.file(look.art, 0, 0)
        if mirror:  # the top screen's own picture, soft and darkened
            draw_cover(self.ren, mirror, L.W, L.H, ox)
            fill(self.ren, (0, 0, 0, 135), ox, 0, L.W, L.H)
            draw_shade(self.ren, L, ox)
        elif art:
            draw_cover(self.ren, art, L.W, L.H, ox)
            fill(self.ren, (0, 0, 0, 150), ox, 0, L.W, L.H)
        else:
            back = self.pics.get("shelf", system or "_default")
            if back and not (look and look.accent):
                render_copy(self.ren, back[0], None,
                            ctypes.byref(Rect(int(ox), 0, L.W, L.H)))
            else:
                draw_backdrop(self.ren, L, top, bot, ox)

    def sliding(self, now):
        return bool(self.slide) and now - self.slide[1] < self.SLIDE

    def style(self, L):
        """(top colour, bottom colour, label, logo) and draws the backdrop;
        while the system changes, the old one slides out and the new one
        slides in, the way the top screen's carousel moves."""
        top, bot, label, look = self.colours(self.system)
        self.txt.use(look.font if look else None,
                     look.title_font if look else None)
        now = time.time()
        if self.sliding(now):
            old, t0, d = self.slide
            p = (now - t0) / self.SLIDE
            p = 1 - (1 - p) ** 3                  # ease out
            self.draw_back(old, L, -d * p * L.W)
            self.draw_back(self.system, L, d * (1 - p) * L.W)
        else:
            self.slide = None
            self.draw_back(self.system, L)
        logo = None
        if look and look.logo:
            logo = self.pics.file(look.logo, 0, int(L.head * 0.66))
        return top, bot, label, logo

    def frame(self, L, now):
        if self.dark:
            if not self.dark_drawn:
                draw_colour(self.ren, 0, 0, 0, 255)
                clear(self.ren)
                present(self.ren)
                self.dark_drawn = True
            return
        self.dark_drawn = False
        self.kb.poll()
        if self.kb.open:
            top, bot, _, _ = self.style(L)
            self.kb.draw(self.ren, self.txt, L, top, now)
            self.screenshot(L, now)
            present(self.ren)
            return

        if self.covers is None or self.covers.box != L.cover:
            self.covers = Covers(self.ren, L.cover)
        big_box = int(L.view * 0.96)
        if self.big is None or self.big.box != big_box:
            self.big = Covers(self.ren, big_box, limit=10)
        self.covers.upload()
        self.big.upload(1)
        games = self.lib.games(self.system) if self.system else None
        n = len(games) if games else 0
        self.sc.step(now - self.last_frame, n * L.row - L.view)
        if self.flash[0] >= 0 and now - self.flash[1] > 0.6:
            self.flash = (-1, 0.0)
        goal = min(self.sel, max(n - 1, 0)) * L.row
        d = goal - self.sel_y
        if abs(d) > 6 * L.row or abs(d) < 0.5:   # far jumps don't glide
            self.sel_y = float(goal)
        else:
            self.sel_y += d * min(1.0, (now - self.last_frame) * 20)

        top, bot, label, logo = self.style(L)
        icon = self.pics.get("icon", self.system) if self.system else None
        feature = shot = None
        if games:
            g = games[min(self.sel, n - 1)]
            if self.sel != self.sel_seen:
                self.sel_seen, self.sel_since = self.sel, now
            if now - self.sel_since > 0.22:  # not while flicking past
                self.big.want(g.art)
                self.big.want(g.shot)
            feature = self.big.get(g.art) if g.art else None
            shot = self.big.get(g.shot) if g.shot else None
        title = self.lib.names.get(self.system, self.system) or "Games"
        draw_header(self.ren, self.txt, L, top, label, title,
                    min(self.sel, max(n - 1, 0)), n, icon, None, logo)
        if games:
            g = games[min(self.sel, n - 1)]
            draw_panel(self.ren, self.txt, L, g, shot or feature, top)
            draw_rows(self.ren, self.txt, self.covers, L, self.sc, games,
                      self.sel, self.flash, top, now, self.sel_y, icon)
        elif not self.system:
            draw_message(self.ren, self.txt, L, "Waiting for EmulationStation…")
        elif self.lib.error and games is None:
            draw_message(self.ren, self.txt, L,
                         "Can't reach EmulationStation", self.lib.error, icon)
        elif games is None:
            draw_message(self.ren, self.txt, L, "Loading…", "", icon)
        else:
            draw_message(self.ren, self.txt, L, "No games here yet",
                         "Add some to the roms folder", icon)
        draw_rail(self.ren, self.txt, L, self.sc, games, self.sel,
                  self.pressed, top)
        if os.path.exists(MENU_FILE):
            fill(self.ren, (0, 0, 0, 150), 0, 0, L.W, L.H)
            draw_message(self.ren, self.txt, L, "Menu open on the top screen",
                         "Press B there to close it")
        self.screenshot(L, now)
        present(self.ren)

    def screenshot(self, L, now):
        path = os.environ.get("DUO_SHOT")
        if not path or self.shot_done or now - self.born < 4:
            return
        self.shot_done = True
        surf = surf_new(0, L.W, L.H, 32, ARGB8888)
        if not surf:
            return
        s = Surface.from_address(surf)
        pixels = ctypes.c_void_p.from_address(surf + 32).value
        pitch = ctypes.c_int.from_address(surf + 24).value
        if read_pixels(self.ren, None, ARGB8888, pixels, pitch) == 0:
            save_bmp(surf, rw_file(path.encode(), b"wb"), 1)
        surf_free(surf)

    def busy(self):
        n = len(self.games())
        gliding = n and abs(min(self.sel, n - 1) * Layout(*size_of(
            self.ren)).row - self.sel_y) >= 0.5
        return bool(gliding or self.hold or self.pad.stick or
                    self.sliding(time.time()) or
                    self.sc.moving or
                    self.kb.open or
                    self.flash[0] >= 0 or self.pressed or
                    (self.covers and self.covers.busy()) or
                    (self.big and self.big.busy()))

    def sys_changed(self):
        """Cheap check: did the top screen pick another system?"""
        try:
            m = os.stat(SYSTEM_FILE).st_mtime_ns
        except OSError:
            m = 0
        if m != getattr(self, "_sys_m", None):
            self._sys_m = m
            return True
        return False

    def run(self):
        ev = ctypes.create_string_buffer(64)
        while True:
            live = self.busy()
            wait = 16 if live else 8
            while wait_event(ev, wait):
                wait = 0
                kind = struct.unpack_from("<I", ev.raw, 0)[0]
                if kind == EV_QUIT:
                    return
                if (kind == EV_KEYDOWN and
                        struct.unpack_from("<i", ev.raw, 20)[0] == 27):
                    return
                if kind in TOUCH_EVENTS and not self.hidden:
                    self.touch(kind, ev.raw, Layout(*size_of(self.ren)))
            now = time.time()
            if (not live and wait and now - self.last_frame < 0.05
                    and not self.sys_changed()):
                continue  # idle and nothing new: sleep again
            self.poll(now)
            L = Layout(*size_of(self.ren))
            self.system_keys(L, now)
            self.gamepad(L, now)
            quiet = not (self.hidden or self.dark or self.kb.open or
                         os.path.exists(MENU_FILE))
            self.mirror.tick(self.system, now, quiet)
            if not self.hidden:
                self.frame(L, now)
            self.last_frame = now


if __name__ == "__main__":
    try:
        Shelf().run()
    finally:
        remove_active()
        sdl_quit()
