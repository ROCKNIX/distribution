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

The drawer is black behind the list; its header shows the system's logo
from the top screen's theme. DUO_MIRROR=1 puts a soft, darkened
screenshot of the top screen behind the list instead.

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

While the browser runs (duo-browser), this screen shows its tabs, address,
bookmarks and player instead: see browser_panel.py, which draws them.
The YouTube app (youtube) does the same with youtube_panel.py.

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
  DUO_MIRROR   "1" puts the top screen's picture behind the list
               (default "0": plain black)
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
import random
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
        for v in self.cache.values():
            if v:
                tex_free(v[0])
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
            for v in self.cache.values():
                if v:
                    tex_free(v[0])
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
        d = font_dir()      # our own Inter first: it has ★ ☆ and the like,
        own = (os.path.join(d, "Inter-Medium.otf"),) if d else ()
        for p in own + self.SPARE_FONTS:   # which theme fonts often lack
            key = ("spare", p, size)
            if key not in self.fonts:
                self.fonts[key] = (ttf_open(p.encode(), size)
                                   if os.path.exists(p) else None)
            if self.fonts[key]:
                out.append(self.fonts[key])
        return out

    def _mixed(self, s, f, size, col):
        """Text with characters the font lacks: every run is drawn with the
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

    def glow_texture(self, s, weight, size):
        """s at its full size, shrunk to a third in a wide clear margin and
        blurred: blown up again it's a soft glow round the letters' own
        shape, centred on them (cached).
        -> (texture, full w, full h, small w, small h, small pad)"""
        key = ("glow", s, weight, size)
        if key in self.cache:
            return self.cache[key]
        e = None
        f = self.font(weight, max(6, int(size)))
        surf = ttf_render(f, s.encode(), Colour(255, 255, 255, 255)) \
            if f else None
        if surf:
            z = Surface.from_address(surf)
            sw, sh = max(1, z.w // 3), max(1, z.h // 3)
            pad = max(3, sh // 2)
            out = surf_new(0, sw + 2 * pad, sh + 2 * pad, 32, ARGB8888)
            if out:
                blit_scaled(surf, None, out,
                            ctypes.byref(Rect(pad, pad, sw, sh)))
                blur_alpha(out, max(1, pad // 3))
                t = tex_from_surface(self.ren, out)
                if t:
                    _tex_blend(t, 2)
                    e = (t, z.w, z.h, sw, sh, pad)
                surf_free(out)
            surf_free(surf)
        self.cache[key] = e
        return e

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
        # a picture for the carousel's backdrop: fanart, else screenshot
        back = g.get("fanart") or g.get("image") or ""
        if back:
            meta["_back"] = str(back)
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
    """SVG icons (ROCKNIX's Tools, many covers) are drawn on a solid
    background filling the whole picture: a <rect> (with id="Artboard..."
    or not) or a <path> going round the canvas. Drop it, so the icon has
    no box round it."""
    head = raw[:400].lstrip()
    if not (head.startswith(b"<?xml") or head.startswith(b"<svg")):
        return raw
    import re
    vb = re.search(rb'viewBox="\s*([-\d.]+)[\s,]+([-\d.]+)[\s,]+'
                   rb'([\d.]+)[\s,]+([\d.]+)', raw[:2000])
    vw, vh = (float(vb.group(3)), float(vb.group(4))) if vb else (None, None)

    def num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    def attr(tag, name):
        m = re.search(rb'\s' + name + rb'="([^"]*)"', tag)
        return m.group(1).decode("ascii", "replace").strip() if m else None

    def full(v, size):
        if v is None:
            return False
        if v.endswith("%"):
            return num(v[:-1]) == 100
        n = num(v)
        return n is not None and size is not None and abs(n - size) < 0.5

    def at_zero(v):
        return v is None or num(v) == 0

    for m in re.finditer(rb'<(rect|path)\b[^>]*?/?>', raw[:20000]):
        tag = m.group(0)
        whole = False
        if m.group(1) == b"rect":
            whole = (full(attr(tag, b"width"), vw) and
                     full(attr(tag, b"height"), vh) and
                     at_zero(attr(tag, b"x")) and at_zero(attr(tag, b"y")))
        else:
            d = attr(tag, b"d") or ""
            nums = [num(x) for x in re.findall(r"[-\d.]+", d)]
            letters = re.sub(r"[^A-Za-z]", "", d).upper()
            whole = (vw is not None and letters in ("MHVHVZ", "MHVHZ",
                                                    "MLLLZ", "MLLLLZ")
                     and sorted(set(nums)) == sorted({0.0, vw, vh}))
        if b"Artboard" in tag:
            whole = True
        if whole:
            return raw[:m.start()] + raw[m.end():]
        if m.start() > 4000:      # only the first few shapes are backgrounds
            break
    return raw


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


HALO_BOX = 64      # px: the picture is shrunk to this to make its halo
HALO_PAD = 10      # px of clear room round it, for the light to spread


def make_halo(surf):
    """A white halo that follows the picture's own outline: its shape
    (alpha) shrunk into a clear margin, blurred so it spreads past the
    edge and fades out. A cover gives a rounded halo round its box; an
    icon with a clear background gives one round the icon itself.
    -> (surface, pad fraction x, pad fraction y) or None."""
    try:
        z = Surface.from_address(surf)
        k = HALO_BOX / float(max(z.w, z.h, 1))
        sw, sh = max(1, int(z.w * k)), max(1, int(z.h * k))
        p = HALO_PAD
        out = surf_new(0, sw + 2 * p, sh + 2 * p, 32, ARGB8888)
        if not out:
            return None
        blit_scaled(surf, None, out, ctypes.byref(Rect(p, p, sw, sh)))
        px = _SurfPix.from_address(out)
        size = px.pitch * px.h
        shape = ctypes.string_at(px.pixels, size)[3::4]   # the outline
        blur_alpha(out, 3)
        raw = bytearray(ctypes.string_at(px.pixels, size))
        # brighter near the edge, and nothing over the picture itself
        raw[3::4] = bytes(max(0, min(255, v * 2) - s_)
                          for v, s_ in zip(raw[3::4], shape))
        ctypes.memmove(px.pixels, bytes(raw), size)
        return out, p / float(sw), p / float(sh)
    except Exception:
        return None


class Covers:
    """Cover thumbnails: fetched and scaled in threads, uploaded here."""

    LIMIT = 120
    MAX_BYTES = 6 << 20

    def __init__(self, ren, box, limit=None, soft=0):
        self.ren, self.box = ren, box
        self.soft = soft     # blur radius (px at box size), 0 = sharp
        if limit:
            self.LIMIT = limit
        self.lock = threading.Lock()
        self.state = {}      # url -> "wait" | "none" | (tex, w, h)
        self.done = []       # (url, surface) ready for upload
        self.lru = []
        self.slots = threading.Semaphore(2)
        self.glowtex = {}    # url -> glow texture that follows the shape
        self.avg = {}        # url -> the picture's average colour
        self.halos = {}      # url -> halo following the picture's shape
        self.want_glow = not limit   # a soft light around each cover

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
                surf = self._scaled(raw, url)
            except Exception:
                surf = None
            halo = make_halo(surf) if (surf and self.want_glow) else None
        with self.lock:
            if surf:
                self.done.append((url, surf, halo))
            else:
                self.state[url] = "none"

    def _scaled(self, raw, url=""):
        raw = strip_artboard(raw)
        rw = rw_mem(raw, len(raw))
        if not rw:
            return None
        src = img_load(rw, 1) if IMG is not None else load_bmp(rw, 1)
        if not src:
            return None
        # the Tools' icons come with a black frame drawn in: cut it off
        crop = trim_border(src) if "/systems/tools/" in url else None
        s = Surface.from_address(src)
        out = None
        cw, ch = (crop.w, crop.h) if crop else (s.w, s.h)
        if cw > 0 and ch > 0:
            k = min(self.box / cw, self.box / ch)
            out = surf_new(0, max(1, int(cw * k)), max(1, int(ch * k)),
                           32, ARGB8888)
            if out:
                blit_scaled(src, ctypes.byref(crop) if crop else None,
                            out, None)
                if self.soft:
                    blur_rgb(out, self.soft)
        surf_free(src)
        return out

    def upload(self, most=2):
        for _ in range(most):
            with self.lock:
                if not self.done:
                    return
                url, surf, halo = self.done.pop(0)
            s = Surface.from_address(surf)
            w, h = s.w, s.h
            t = tex_from_surface(self.ren, surf)
            ht = None
            if halo:
                hs, fx, fy = halo
                tex = tex_from_surface(self.ren, hs) if t else None
                surf_free(hs)
                if tex:
                    _tex_blend(tex, 1)
                    ht = (tex, fx, fy)
            gt = self._bloom(surf, w, h) if (self.want_glow and t) else None
            avg = self._average(surf)
            surf_free(surf)
            with self.lock:
                self.state[url] = (t, w, h) if t else "none"
                if avg:
                    self.avg[url] = avg
                if ht:
                    self.halos[url] = ht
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
                        tex_free(gold[0])
                    hold = self.halos.pop(key, None)
                    if hold:
                        tex_free(hold[0])
                    if isinstance(old, tuple):
                        tex_free(old[0])

    BLOOM = 7            # px: the cover squeezed this small, then
    BLOOM_PAD = 5        # this much clear room round it, blown up soft

    def _bloom(self, surf, w, h):
        """The cover's own light: the picture shrunk to a few pixels in a
        clear margin. Drawn blown up with smooth scaling it is a soft
        cloud of the cover's colours spilling past its edges, fading out
        with no line or ring anywhere. -> (texture, pad fraction x, y)"""
        try:
            k = self.BLOOM / float(max(w, h, 1))
            cw, ch = max(1, int(round(w * k))), max(1, int(round(h * k)))
            p = self.BLOOM_PAD
            dst = surf_new(0, cw + 2 * p, ch + 2 * p, 32, ARGB8888)
            if not dst:
                return None
            blit_scaled(surf, None, dst, ctypes.byref(Rect(p, p, cw, ch)))
            t = tex_from_surface(self.ren, dst)
            surf_free(dst)
            if not t:
                return None
            _tex_blend(t, 2)                   # added light
            return (t, p / float(cw), p / float(ch))
        except Exception:
            return None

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

    def _average(self, surf):
        """The picture's average colour (squeezed to one pixel)."""
        try:
            one = surf_new(0, 1, 1, 32, ARGB8888)
            if not one:
                return None
            blit_scaled(surf, None, one, None)
            p = _SurfPix.from_address(one)
            b, g, r, _ = ctypes.string_at(p.pixels, 4)
            surf_free(one)
            return (r, g, b)
        except Exception:
            return None

    def average(self, url):
        with self.lock:
            return self.avg.get(url)

    def halo_for(self, url):
        with self.lock:
            return self.halos.get(url)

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
        self.on = os.environ.get("DUO_MIRROR", "0") != "0" and (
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

    def theme_of(self, system):
        """The active ES theme's folder name, '' until known."""
        with self.lock:
            hit = self.data.get(system)
        d = hit[1] if hit else None
        return (d or {}).get("theme", "")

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
    L3, R3 = 0x13d, 0x13e   # stick clicks: both = Apps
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
        held, fired = set(), False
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
                    if code in (self.L3, self.R3):
                        if value == 1:
                            held.add(code)
                        else:
                            held.discard(code)
                        if len(held) == 2 and not fired:
                            fired = True
                            self._push("apps")
                        elif len(held) < 2:
                            fired = False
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


# =========================================================== apps launcher


import subprocess
import xml.etree.ElementTree as ET

APPS_DIR = "/storage/roms/apps"


def bottom_ready(t0):
    try:
        return os.path.getmtime("/run/duo-ui/bottom-ready") > t0
    except OSError:
        return False


class AppsPanel:
    """The apps of /storage/roms/apps as big buttons on the bottom screen,
    opened with L3 + R3 while a game runs. A tap starts the app with
    DUO_BOTTOM=1, which puts its window on this screen."""

    NAME = "apps"
    SOFT, LIT = (255, 255, 255, 26), (255, 255, 255, 64)
    DIM = (170, 175, 188)

    def __init__(self, shelf):
        self.S = shelf
        self.opened = False
        self.items = []          # [(name, text, script)]
        self.hits = []           # [(Rect, what, value)]
        self.down = None
        self.seen = None
        self.was = "on"          # the bottom screen's state before we opened
        self.starting = None     # [since, name, when the app was ready]

    @property
    def open(self):
        return self.opened

    @property
    def busy(self):
        return self.down is not None

    def close(self):
        pass

    def screen(self, state):
        threading.Thread(target=self.S.second_screen, args=(state,),
                         daemon=True).start()

    def toggle(self):
        if self.running():
            self.stop_app()
        elif self.opened:
            self.shut()
        elif os.path.exists(self.S.GAME_FILE):   # only while a game runs
            try:
                with open("/run/rocknix/second-screen") as f:
                    self.was = f.read().strip() or "on"
            except OSError:
                self.was = "on"
            self.items = self.load()
            self.opened, self.down, self.seen = True, None, None
            self.screen("on")

    def shut(self, launched=False):
        self.opened, self.down, self.seen = False, None, None
        self.starting = None
        if not launched and self.was == "off":
            self.screen("off")

    def load(self):
        out = []
        try:
            root = ET.parse(APPS_DIR + "/gamelist.xml").getroot()
            for g in root.iter("game"):
                rel = (g.findtext("path") or "").strip()
                script = os.path.join(APPS_DIR, rel)
                if rel and os.path.isfile(script):
                    out.append((g.findtext("name") or os.path.basename(rel),
                                (g.findtext("desc") or "").strip(), script))
        except (OSError, ET.ParseError):
            pass
        if not out:
            try:
                for f in sorted(os.listdir(APPS_DIR)):
                    if f.endswith(".sh"):
                        out.append((f[:-3], "", os.path.join(APPS_DIR, f)))
            except OSError:
                pass
        return out

    def running(self):
        """The process of the app we started, if it still runs (else 0)."""
        flag = self.S.RUN + "/bottom-app"
        try:
            with open(flag) as f:
                pid = int(f.read().strip())
            os.kill(pid, 0)
            return pid
        except (OSError, ValueError):
            try:
                os.remove(flag)
            except OSError:
                pass
            return 0

    OURS = ("vacuumtube", "duo-browser")

    def pactl(self, *args):
        env = dict(os.environ)
        env.setdefault("XDG_RUNTIME_DIR", "/var/run/0-runtime-dir")
        try:
            return subprocess.run(["pactl", *args], env=env, timeout=3,
                                  capture_output=True, text=True).stdout
        except (OSError, subprocess.SubprocessError):
            return ""

    def streams(self):
        """{sink input: program} of everything that plays sound now."""
        found, cur = {}, None
        for line in self.pactl("list", "sink-inputs").splitlines():
            line = line.strip()
            if line.startswith("Sink Input #"):
                cur = line[12:]
                found[cur] = ""
            elif cur and line.startswith("application.process.binary ="):
                found[cur] = line.split('"')[1] if '"' in line else ""
        return found

    def duck(self):
        """Mutes the game while the app on this screen runs, then undoes it."""
        muted = set()
        try:
            while self.running():
                for i, prog in self.streams().items():
                    if prog and prog not in self.OURS and i not in muted:
                        self.pactl("set-sink-input-mute", i, "1")
                        muted.add(i)
                time.sleep(1)
        finally:
            for i in sorted(muted):
                self.pactl("set-sink-input-mute", i, "0")

    def reap(self, proc):
        """Waits for the app to end, then forgets it."""
        proc.wait()
        flag = self.S.RUN + "/bottom-app"
        try:
            with open(flag) as f:
                same = int(f.read().strip()) == proc.pid
            if same:
                os.remove(flag)
        except (OSError, ValueError):
            pass

    def stop_app(self):
        """Closes the app on this screen; the game is left alone."""
        pid = self.running()
        if not pid:
            return

        def kill():
            for sig, wait in ((signal.SIGTERM, 3), (signal.SIGKILL, 0)):
                try:
                    os.killpg(pid, sig)
                except OSError:
                    break
                time.sleep(wait)
            for name in ("bottom-app", "keyboard"):
                try:
                    os.remove(self.S.RUN + "/" + name)
                except OSError:
                    pass
        threading.Thread(target=kill, daemon=True).start()
        if self.was == "off":
            self.screen("off")

    def poll(self):
        self.running()           # forgets an app that has ended
        if self.starting:
            t0, name, ready = self.starting
            if not ready:
                for f in ("youtube", "browser"):
                    try:
                        if os.stat(self.S.RUN + "/" + f).st_mtime >= t0:
                            ready = self.starting[2] = time.time()
                    except OSError:
                        pass
            now = time.time()
            if bottom_ready(t0) or now - t0 > 60 or not self.running():
                self.shut(True)
        if self.opened and not os.path.exists(self.S.GAME_FILE):
            self.shut(True)      # the game ended

    def send(self, what, value=None):
        if what == "return":
            self.shut()

    def changed(self, L, now):
        look = (self.opened, self.down, L.W, L.H, len(self.items),
                self.starting is not None)
        if look == self.seen:
            return False
        self.seen = look
        return True

    def at(self, x, y):
        for r, what, value in reversed(self.hits):
            if r.x <= x < r.x + r.w and r.y <= y < r.y + r.h:
                return (what, value)
        return None

    def touch(self, kind, x, y, L, now):
        S = self.S
        if kind in (S.EV_FDOWN, S.EV_MDOWN):
            self.down = self.at(x, y)
        elif kind in (S.EV_FMOTION, S.EV_MOTION):
            pass
        else:
            hit = self.down
            self.down = None
            if hit and self.at(x, y) == hit:
                if hit[0] == "close":
                    self.shut()
                elif hit[0] == "app":
                    self.start(hit[1])

    def start(self, i):
        name, desc, script = self.items[i]
        env = dict(os.environ, DUO_BOTTOM="1")
        try:
            log = open(self.S.RUN + "/apps.log", "ab")
            proc = subprocess.Popen(["/bin/bash", script], env=env,
                             cwd="/storage" if os.path.isdir("/storage") else None,
                             stdin=subprocess.DEVNULL, stdout=log,
                             stderr=log, start_new_session=True)
        except OSError as e:
            sys.stderr.write("duo-shelf: apps: %s: %s\n" % (name, e))
            return
        try:
            with open(self.S.RUN + "/bottom-app", "w") as f:
                f.write("%d\n" % proc.pid)
        except OSError:
            pass
        threading.Thread(target=self.reap, args=(proc,), daemon=True).start()
        threading.Thread(target=self.duck, daemon=True).start()
        self.down = None
        self.starting = [time.time(), name, 0.0]

    def hit(self, x, y, w, h, what, value=None):
        self.hits.append((self.S.Rect(int(x), int(y), int(w), int(h)),
                          what, value))
        return self.down == (what, value)

    def text(self, s, px, col, x, y, h, w=0, align="left"):
        self.txt.draw(s, "SemiBold", int(px), col, x,
                      int(y + (h - px * 1.2) / 2), w, align, 255)

    def draw(self, ren, txt, L, top, now):
        S, u = self.S, L.u
        self.ren, self.txt = ren, txt
        self.hits = []
        side, head = int(3 * u), int(15 * u)
        W = L.W - 2 * side
        if self.starting:
            self.text("Opening " + self.starting[1] + "...", 6.5 * u,
                      S.WHITE, 0, 0, L.H, L.W, "center")
            return
        self.text("Apps", 6.5 * u, S.WHITE, side * 2, 0, head)
        b = int(9.5 * u)
        x, y = L.W - side - b, int(2.6 * u)
        if self.hit(x, y, b, b, "close"):
            S.rounded(ren, self.SOFT, x, y, b, b, b // 2)
        self.text("\u00d7", b * 0.8, S.WHITE, x, y, b, b, "center")
        n = len(self.items)
        y0 = head + side
        if not n:
            self.text("No apps in " + APPS_DIR, 4.5 * u, self.DIM,
                      side, y0, int(12 * u), W, "center")
            return
        h = min(int(34 * u), (L.H - y0 - side - side * (n - 1)) // n)
        for i, (name, desc, script) in enumerate(self.items):
            y = y0 + i * (h + side)
            lit = self.hit(side, y, W, h, "app", i)
            S.rounded(ren, self.LIT if lit else self.SOFT,
                      side, y, W, h, int(h * 0.18))
            pad = int(4 * u)
            self.text(name, h * 0.3, S.WHITE, side + pad, y,
                      int(h * 0.55), W - 2 * pad)
            if desc:
                w = W - 2 * pad
                px = h * 0.15
                while len(desc) > 1 and txt.width(desc, "SemiBold",
                                                  int(px)) > w:
                    desc = desc[:-2].rstrip() + "\u2026"
                self.text(desc, px, self.DIM, side + pad, y + int(h * 0.45),
                          int(h * 0.45), w)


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


_convert = bind(SDL, "SDL_ConvertSurfaceFormat", c_ptr, c_ptr,
                ctypes.c_uint32, ctypes.c_uint32)


def trim_border(surf, dark=26, most=0.22):
    """The part of a picture inside a solid black (or empty) border, as a
    Rect, or None if it has none: tool icons and some covers come with a
    black frame drawn in. Never trims more than `most` of a side."""
    try:
        c = _convert(surf, ARGB8888, 0)
        if not c:
            return None
        p = _SurfPix.from_address(c)
        w, h, pitch = p.w, p.h, p.pitch
        if w < 8 or h < 8:
            surf_free(c)
            return None
        raw = ctypes.string_at(p.pixels, pitch * h)
        surf_free(c)

        def blank(px):   # BGRA bytes: all near black, or all clear
            if max(px[3::4]) < 16:
                return True
            return max(px[0::4]) <= dark and max(px[1::4]) <= dark and \
                max(px[2::4]) <= dark

        def row(y):
            return raw[y * pitch:y * pitch + w * 4]

        def col(x):
            return b"".join(raw[y * pitch + x * 4:y * pitch + x * 4 + 4]
                            for y in range(0, h, max(1, h // 160)))
        top, bot, left, right = 0, h - 1, 0, w - 1
        while top < h * most and blank(row(top)):
            top += 1
        while bot > h * (1 - most) and blank(row(bot)):
            bot -= 1
        while left < w * most and blank(col(left)):
            left += 1
        while right > w * (1 - most) and blank(col(right)):
            right -= 1
        if top == 0 and left == 0 and bot == h - 1 and right == w - 1:
            return None
        if top >= bot or left >= right:
            return None
        return Rect(left, top, right - left + 1, bot - top + 1)
    except Exception:
        return None


def blur_rgb(surf, radius, passes=3):
    """Box-blurs a small ARGB surface's colours in place (a soft, out of
    focus copy of a picture). Pure Python: tiny pictures only."""
    p = _SurfPix.from_address(surf)
    w, h, pitch = p.w, p.h, p.pitch
    raw = bytearray(ctypes.string_at(p.pixels, pitch * h))
    r = max(1, int(radius))
    win = 2 * r + 1
    for ch in (0, 1, 2):
        a = [raw[y * pitch + x * 4 + ch] for y in range(h) for x in range(w)]
        for _ in range(passes):
            for line, n, step in ((range(0, w * h, w), w, 1),
                                  (range(w), h, w)):
                for start in line:
                    vals = [a[start + i * step] for i in range(n)]
                    acc = vals[0] * (r + 1) + sum(vals[1:r + 1]) \
                        if n > r else sum(vals) + vals[0] * (win - n)
                    out = [0] * n
                    for i in range(n):
                        out[i] = acc // win
                        acc += vals[min(n - 1, i + r + 1)] - vals[max(0, i - r)]
                    for i in range(n):
                        a[start + i * step] = out[i]
        for y in range(h):
            row = y * pitch
            for x in range(w):
                raw[row + x * 4 + ch] = a[y * w + x]
    ctypes.memmove(p.pixels, bytes(raw), pitch * h)


def blur_alpha(surf, radius, passes=3):
    """Softens a small ARGB surface's alpha with a few box blurs (close
    to a gaussian) and makes it white: a glow with no hard edge. Pure
    Python, so only for small pictures (a few thousand pixels)."""
    p = _SurfPix.from_address(surf)
    w, h, pitch = p.w, p.h, p.pitch
    raw = bytearray(ctypes.string_at(p.pixels, pitch * h))
    a = [raw[y * pitch + x * 4 + 3] for y in range(h) for x in range(w)]
    r = max(1, int(radius))
    for _ in range(passes):
        for line, n, step in ((range(0, w * h, w), w, 1),
                              (range(w), h, w)):
            for start in line:
                vals = [a[start + i * step] for i in range(n)]
                acc = 0
                out = [0] * n
                win = 2 * r + 1
                for i in range(-r, n + r):
                    if i + r < n:
                        acc += vals[i + r] if i + r >= 0 else 0
                    if i - r - 1 >= 0:
                        acc -= vals[i - r - 1]
                    if 0 <= i < n:
                        out[i] = acc // win
                for i in range(n):
                    a[start + i * step] = out[i]
    for y in range(h):
        for x in range(w):
            o = y * pitch + x * 4
            raw[o:o + 4] = bytes((255, 255, 255, a[y * w + x]))
    ctypes.memmove(p.pixels, bytes(raw), pitch * h)


TOOL_GLOW = os.environ.get("DUO_TOOL_GLOW", "box")   # or "letter"


def _glow_colour():
    """The glow's colour: soft blue, or DUO_GLOW=r,g,b."""
    try:
        r, g, b = (int(v) for v in os.environ.get("DUO_GLOW", "").split(","))
        return (r, g, b)
    except ValueError:
        return (140, 195, 255)


BASE_GLOW = _glow_colour()
GLOW = BASE_GLOW                 # the colour in use (Duo Gothic: red)
_BLOB = {}


def soft_blob(ren):
    """A soft round light (blurred box), white; tinted when drawn."""
    if ren not in _BLOB:
        t = None
        s = surf_new(0, 40, 40, 32, ARGB8888)
        if s:
            fill_surf = bind(SDL, "SDL_FillRect", c_int, c_ptr, c_ptr,
                             ctypes.c_uint32)
            fill_surf(s, ctypes.byref(Rect(12, 12, 16, 16)), 0xFFFFFFFF)
            blur_alpha(s, 4)
            t = tex_from_surface(ren, s)
            surf_free(s)
            if t:
                _tex_blend(t, 2)
        _BLOB[ren] = t
    return _BLOB[ren]


def focus_of(i, L, sel_y):
    """How much row i is the selected one, 0..1. Follows the gliding
    selector, so the glow fades from one game to the next."""
    return max(0.0, 1.0 - abs(i * L.row - sel_y) / float(L.row))


def draw_glow_text(txt, s, weight, px, col, x, y, maxw, light, amount):
    """The game's name; the selected one glows: the letters themselves
    shine in the system's light colour, tight to their shape (a light
    bloom within a pixel or two, not a halo round them)."""
    a = min(max(amount, 0.0), 1.15)
    if a > 0.02:
        r = max(1, int(px * 0.03))
        for dx, dy in ((-r, 0), (r, 0), (0, -r), (0, r)):
            txt.draw(s, weight, px, GLOW, x + dx, y + dy,
                     maxw, alpha=int(min(255, 150 * a)))
    shade = mix(col, WHITE, min(a, 1.0))
    return txt.draw(s, weight, px, shade, x, y, maxw,
                    alpha=int(min(255, 150 + 105 * a)))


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
        # every cover glows softly; the selected one pulses bright
        pulse = 0.5 + 0.5 * math.sin(now * 1.6)   # a slow breath, ~4 s
        shine = 0.45 + f * (0.55 + 0.25 * pulse) \
            + (tap if i == flash[0] else 0.0) * 0.5
        bloom = covers.glow_for(g.art) if (e and use_covers and g.art) \
            else None
        if bloom and f < 0.98:   # the others: a faint light round them
            bt, px_, py_ = bloom
            spread = 1.14 + 0.36 * f               # reaches further when on
            bw_ = int(dw * spread * (1 + 2 * px_))
            bh_ = int(dh * spread * (1 + 2 * py_))
            bx_ = dx + (dw - bw_) // 2
            by_ = dy + (dh - bh_) // 2
            tint = GLOW
            _tex_color(bt, int(tint[0]), int(tint[1]), int(tint[2]))
            a_ = max(0, min(255, int(190 * (1 - f) * min(shine, 1.25))))
            _tex_alpha(bt, a_)
            render_copy(ren, bt, None, ctypes.byref(Rect(bx_, by_, bw_, bh_)))
        if e and f > 0.02:   # the selected one: a halo round its outline
            hcol = GLOW
            ha = max(0, min(255, int(235 * f * min(shine, 1.2))))
            halo = covers.halo_for(g.art) if (use_covers and g.art) else None
            if halo:
                ht, fx, fy = halo
                grow_h = 1.0 + 0.04 * f
                hw = int(dw * (1 + 2 * fx) * grow_h)
                hh = int(dh * (1 + 2 * fy) * grow_h)
                _tex_color(ht, int(hcol[0]), int(hcol[1]), int(hcol[2]))
                _tex_alpha(ht, ha)
                render_copy(ren, ht, None, ctypes.byref(Rect(
                    dx + (dw - hw) // 2, dy + (dh - hh) // 2, hw, hh)))
                _tex_alpha(ht, 255)
            else:
                glow(ren, hcol, dx, dy, dw, dh, max(2, int(L.u * 0.4)),
                     max(4, int(3.6 * u)), ha)
        if e:
            render_copy(ren, t, None, ctypes.byref(Rect(dx, dy, dw, dh)))
        else:  # no cover: just its first letter, no box, glowing like one
            letter = g.name[:1].upper()
            lpx = int(dw * 0.45)
            small = txt.glow_texture(letter, "Bold", lpx) \
                if letter.strip() else None
            tint = GLOW
            if TOOL_GLOW == "box":
                # a soft light the size of a cover behind it, like the
                # games' glow, fading out with no edge
                bt = soft_blob(ren)
                if bt:
                    sp = 1.5 + 0.35 * f
                    w2, h2 = int(dw * sp), int(dh * sp)
                    _tex_color(bt, int(tint[0]), int(tint[1]), int(tint[2]))
                    _tex_alpha(bt, max(0, min(255, int(130 * shine))))
                    render_copy(ren, bt, None, ctypes.byref(Rect(
                        dx + (dw - w2) // 2, dy + (dh - h2) // 2, w2, h2)))
                    _tex_alpha(bt, 255)
            elif small:  # light round the letter's own shape, soft
                st_, fw_, fh_, sw_, sh_, sp_ = small
                k_ = fw_ / float(max(sw_, 1))
                cx_ = dx + dw // 2                     # the letter's centre:
                cy_ = dy + int(dh * 0.22) + fh_ // 2   # where it's drawn
                _tex_color(st_, int(tint[0]), int(tint[1]), int(tint[2]))
                for grow_, k2 in ((1.0, 1.0), (1.35, 0.5 * f)):
                    w2 = int((sw_ + 2 * sp_) * k_ * grow_)
                    h2 = int((sh_ + 2 * sp_) * k_ * grow_)
                    _tex_alpha(st_, max(0, min(255, int(255 * shine * k2))))
                    render_copy(ren, st_, None, ctypes.byref(Rect(
                        cx_ - w2 // 2, cy_ - h2 // 2, w2, h2)))
                _tex_alpha(st_, 255)
            txt.draw(letter, "Bold", lpx,
                     WHITE, dx, dy + int(dh * 0.22), dw,
                     align="center", alpha=int(150 + 105 * f))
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


# ---------------------------------------------------------- carousel

TILES_THEME = "es-theme-duo-tiles"
GOTHIC_THEME = "es-theme-duo-gothic"
GOTHIC_DIR = os.environ.get("DUO_GOTHIC_DIR",
                            "/usr/share/themes/" + GOTHIC_THEME)
GOTHIC_GLOW = (205, 42, 54)     # Duo Gothic's blood red, a little lit

# Our own top-screen themes besides Duo Tiles, and how the drawer follows
# each: its glow, its fonts (regular, bold), the backdrop it draws behind
# the list (in the theme's art/) and how dark it lays over it, and where
# duo-shelf --logo-tiles puts the installed console logos on its tiles.
THEME_LOOKS = {
    GOTHIC_THEME: dict(
        glow=GOTHIC_GLOW, fonts=("PirataOne-Regular.ttf",) * 2,
        shelf="shelf.jpg", dim=105, cache="duo-gothic",
        logo=dict(centre=0.265, box=(0.44, 0.16), tint=(236, 226, 212),
                  on="logo", lead=True)),
    "es-theme-duo-quest": dict(
        glow=(240, 196, 96), fonts=("Cardo-Regular.ttf", "Cardo-Bold.ttf"),
        shelf="shelf.jpg", dim=70, cache="duo-quest",
        logo=dict(centre=0.40, box=(0.50, 0.14), tint=(247, 238, 214),
                  on="logo", lead=True)),
    "es-theme-duo-jump": dict(
        glow=(255, 214, 60),
        fonts=("FiraSans-SemiBold.ttf", "ArchivoBlack-Regular.ttf"),
        shelf="shelf.jpg", dim=80, cache="duo-jump",
        logo=dict(centre=0.40, box=(0.62, 0.30), tint=(255, 255, 255),
                  on="logo", lead=True)),
    "es-theme-duo-trainer": dict(
        glow=(120, 224, 130), fonts=("DuoPixel.ttf",) * 2,
        shelf="shelf.png", dim=40, cache="duo-trainer",
        logo=dict(centre=0.469, box=(0.74, 0.40), tint=(40, 40, 56),
                  on="logo")),
}


def look_dir(theme):
    """Where one of THEME_LOOKS' themes is installed."""
    if theme == GOTHIC_THEME:
        return GOTHIC_DIR
    return "/usr/share/themes/" + theme
CAROUSEL_FLAG = RUN + "/carousel"
TILE_BG = (30, 31, 35)          # the Duo Tiles theme's background
TILE_ACCENT = (52, 205, 235)    # its highlight colour
TILE_ART = os.environ.get("DUO_TILES_ART",
                          "/usr/share/themes/" + TILES_THEME + "/art")


class Carousel:
    """Where things go in the carousel layout: one row of covers across
    the middle, the selected one in the centre."""

    def __init__(self, L):
        W, H, u = L.W, L.H, L.u
        self.W, self.H, self.u = W, H, u
        self.head = int(H * 0.105)
        self.tile = int(min(H * 0.36, W * 0.29))        # a cover's box
        self.gap = int(self.tile * 0.16)
        self.step = self.tile + self.gap
        self.row_y = int(H * 0.47)                       # row's centre
        self.name_y = self.row_y - int(self.tile * 0.66) - int(6.4 * u)
        self.info_y = self.row_y + int(self.tile * 0.66) + int(2.2 * u)
        self.foot = int(H * 0.085)

    def index_at(self, x, y, sel_x, n):
        if abs(y - self.row_y) > self.tile * 0.6 or not n:
            return -1
        i = int(round(sel_x + (x - self.W / 2.0) / self.step))
        return i if 0 <= i < n else -1


def draw_bloom(ren, covers, url, dx, dy, dw, dh, f, shine, light):
    """The soft light round a cover (see Covers._bloom), no edge drawn."""
    bloom = covers.glow_for(url) if url else None
    if not bloom:
        return
    bt, px_, py_ = bloom
    spread = 1.12 + 0.25 * f
    bw_ = int(dw * spread * (1 + 2 * px_))
    bh_ = int(dh * spread * (1 + 2 * py_))
    tint = GLOW
    _tex_color(bt, int(tint[0]), int(tint[1]), int(tint[2]))
    a_ = max(0, min(255, int(210 * min(shine, 1.2))))
    _tex_alpha(bt, a_)
    render_copy(ren, bt, None, ctypes.byref(Rect(
        dx + (dw - bw_) // 2, dy + (dh - bh_) // 2, bw_, bh_)))
    if f > 0.02:   # a second, wider pass for the selected one
        cw2, ch2 = int(bw_ * 1.25), int(bh_ * 1.25)
        _tex_alpha(bt, int(a_ * 0.6 * f))
        render_copy(ren, bt, None, ctypes.byref(Rect(
            dx + (dw - cw2) // 2, dy + (dh - ch2) // 2, cw2, ch2)))


def draw_carousel(ren, txt, tiles, L, C, games, sel, sel_x, flash, now,
                  title, light):
    u = L.u
    n = len(games)
    # header: the system's name, and where you are in it
    hp = int(3.8 * u)
    txt.draw(title, "Bold", hp, WHITE, int(3.0 * u),
             (C.head - int(hp * 1.2)) // 2, int(L.W * 0.7))
    if n:
        cp = int(2.9 * u)
        txt.draw("%d / %d" % (min(sel, n - 1) + 1, n), "Medium", cp,
                 (170, 174, 186), 0, (C.head - int(cp * 1.2)) // 2,
                 L.W - int(3.0 * u), align="right")
    fill(ren, (255, 255, 255, 28), int(3.0 * u), C.head,
         L.W - int(6.0 * u), max(1, int(0.15 * u)))
    if not n:
        return
    pulse = 0.5 + 0.5 * math.sin(now * 1.6)   # a slow breath, ~4 s
    tap = 0.0
    if flash[0] >= 0:
        tap = max(0.0, 1.0 - (now - flash[1]) / 0.6)
    lo = max(0, int(sel_x - (L.W / 2.0) / C.step) - 2)
    hi = min(n - 1, int(sel_x + (L.W / 2.0) / C.step) + 2)
    for i in range(max(0, lo - 3), min(n, hi + 4)):
        tiles.want(games[i].art)
    # draw the far ones first, the selected one last (on top)
    order = sorted(range(lo, hi + 1), key=lambda i: -abs(i - sel_x))
    for i in order:
        g = games[i]
        f = max(0.0, 1.0 - abs(i - sel_x))
        f = f * f * (3 - 2 * f)
        grow = 1.0 + 0.14 * f
        box = int(C.tile * grow)
        cx = int(L.W / 2.0 + (i - sel_x) * C.step)
        shine = 0.45 + f * (0.55 + 0.25 * pulse) \
            + (tap if i == flash[0] else 0.0) * 0.5
        e = tiles.get(g.art) if g.art else None
        if e:
            t, tw, th = e
            k = min(box / float(max(tw, 1)), box / float(max(th, 1)))
            dw, dh = int(tw * k), int(th * k)
            dx, dy = cx - dw // 2, C.row_y - dh // 2
            bt = soft_blob(ren)
            if bt:   # a smooth light in the cover's own colour round it
                col = tiles.average(g.art) or light
                col = mix(mix(col, WHITE, 0.25), GLOW, 0.45 * f)
                gw = int(dw * (2.3 + 0.35 * f))
                gh = int(dh * (2.0 + 0.3 * f))
                _tex_color(bt, int(col[0]), int(col[1]), int(col[2]))
                _tex_alpha(bt, max(0, min(255, int((110 + 90 * f) * shine))))
                render_copy(ren, bt, None, ctypes.byref(Rect(
                    cx - gw // 2, C.row_y - gh // 2, gw, gh)))
                _tex_alpha(bt, 255)
                _tex_color(bt, 255, 255, 255)
            render_copy(ren, t, None, ctypes.byref(Rect(dx, dy, dw, dh)))
        else:   # no cover: its first letter in a soft round light
            bt = soft_blob(ren)
            if bt:
                w2 = h2 = int(box * (1.25 + 0.3 * f))
                tint = GLOW
                _tex_color(bt, int(tint[0]), int(tint[1]), int(tint[2]))
                _tex_alpha(bt, max(0, min(255, int(120 * shine))))
                render_copy(ren, bt, None, ctypes.byref(Rect(
                    cx - w2 // 2, C.row_y - h2 // 2, w2, h2)))
                _tex_alpha(bt, 255)
            lp = int(box * 0.42)
            txt.draw(g.name[:1].upper(), "Bold", lp, WHITE, cx - box // 2,
                     C.row_y - int(lp * 0.62), box, align="center",
                     alpha=int(150 + 105 * f))
    # the selected game's name above the row, its details below
    g = games[min(sel, n - 1)]
    np_ = int(4.6 * u)
    lines = wrap(txt, g.name, "Bold", np_, int(L.W * 0.9), 1)
    if lines:
        txt.draw(lines[0], "Bold", np_, light, int(L.W * 0.05), C.name_y,
                 int(L.W * 0.9), align="center")
    m = g.meta
    year = m.get("releasedate", "")[:4]
    bits = [v for v in (m.get("genre", ""), year) if v]
    if m.get("players"):
        bits.append(m["players"] + (" player" if m["players"] == "1"
                                    else " players"))
    st = stars(m.get("rating"))
    y = C.info_y
    ip = int(3.0 * u)
    if bits or st:
        line = "   ·   ".join(bits + ([st] if st else []))
        txt.draw(line, "Medium", ip, (200, 205, 216), int(L.W * 0.05), y,
                 int(L.W * 0.9), align="center")
        y += int(ip * 1.7)
    desc = " ".join(m.get("desc", "").split())
    dp = int(2.7 * u)
    room = max(0, (L.H - C.foot - y - int(1.0 * u)) // int(dp * 1.4))
    if desc and room:
        for ln in wrap(txt, desc, "Regular", dp, int(L.W * 0.82),
                       min(3, room)):
            txt.draw(ln, "Regular", dp, (160, 165, 178), int(L.W * 0.09), y,
                     int(L.W * 0.82), align="center")
            y += int(dp * 1.4)
    # what the buttons do, along the bottom
    fy = L.H - C.foot
    fill(ren, (255, 255, 255, 28), int(3.0 * u), fy,
         L.W - int(6.0 * u), max(1, int(0.15 * u)))
    kp = int(2.5 * u)
    x = L.W - int(3.0 * u)
    for key, what in (("L / R", "System"), ("SELECT", "Options"),
                      ("A", "Play")):
        ww = txt.width(what, "Medium", kp)
        kw = txt.width(key, "Bold", int(kp * 0.85)) + int(2.4 * u)
        x -= ww
        cy = fy + (C.foot - int(kp * 1.2)) // 2
        txt.draw(what, "Medium", kp, (190, 195, 206), x, cy)
        x -= int(1.0 * u) + kw
        rounded(ren, (255, 255, 255, 34), x, cy - int(0.3 * u), kw,
                int(kp * 1.2) + int(0.6 * u), int(kp * 0.6) + int(0.3 * u))
        txt.draw(key, "Bold", int(kp * 0.85), WHITE, x,
                 cy + int(kp * 0.1), kw, align="center")
        x -= int(3.0 * u)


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
    for f in (ACTIVE_FILE, RUN + "/carousel"):
        try:
            os.remove(f)
        except OSError:
            pass


def load_panel(name, cls):
    """The controls of an app for this screen, if it is installed."""
    for d in (HERE, "/usr/share/duo-shelf"):
        path = os.path.join(d, name + ".py")
        if not os.path.exists(path):
            continue
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location(name, path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return getattr(mod, cls)(sys.modules[__name__])
        except Exception as e:
            sys.stderr.write("duo-shelf: %s: %r\n" % (name, e))
            return None
    return None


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
        self.panels = [p for p in (
            load_panel("browser_panel", "BrowserPanel"),
            load_panel("youtube_panel", "YouTubePanel")) if p]
        self.apps = AppsPanel(sys.modules[__name__])
        self.panels.insert(0, self.apps)
        self.panel = self.panels[0] if self.panels else None
        self.pal = Palette()
        self.lib = Library()
        self.pad = Gamepad()
        self.sc = Scroll()
        self.covers = None
        self.big = None
        self.logos = None
        self.tiles = None        # covers for the carousel layout
        self.tiles_for = 0
        self.backs = None        # tiny game pictures for the backdrop
        self.back_pick = {}      # system -> (url, since, previous url)
        self.sel_x = 0.0         # the carousel's gliding position
        self.mode = None         # "list" or "carousel"
        self.drag = None         # carousel touch: (x0, sel_x0, moved)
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

    # -------------------------------------------------- browser

    @property
    def browsing(self):
        return (self.panel is not None and self.panel.open and
                (self.panel is self.apps or
                 not os.path.exists(RUN + "/bottom-app")))

    def browser(self, what, *args):
        """Calls the panel; if it ever fails, the drawer goes on without
        it and the browser shows its own bar again."""
        try:
            return getattr(self.panel, what)(*args)
        except Exception as e:
            sys.stderr.write("duo-shelf: %s: %s: %r\n" % (
                type(self.panel).__name__, what, e))
            clip_rect(self.ren, None)
            self.panel.close()
            self.panels.remove(self.panel)
            self.panel = self.panels[0] if self.panels else None
            return None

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
        if now - self.last_awake > 3 and not self.browsing:  # touches keep the screensaver away
            self.last_awake = now
            threading.Thread(target=es_awake, daemon=True).start()
        if self.kb.open:
            self.kb.touch(kind, x, y, L, now)
            return
        if self.browsing:
            self.browser("touch", kind, x, y, L, now)
            return
        if os.path.exists(MENU_FILE):
            return
        if self.mode == "carousel":
            self.touch_carousel(kind, x, y, L, now)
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

    def touch_carousel(self, kind, x, y, L, now):
        """Swipe sideways to move along; tap a cover to pick it, tap the
        picked one to play."""
        C = Carousel(L)
        n = len(self.games())
        if kind in (EV_FDOWN, EV_MDOWN):
            self.drag = (x, self.sel_x, False)
        elif kind in (EV_FMOTION, EV_MOTION) and self.drag:
            x0, s0, moved = self.drag
            if moved or abs(x - x0) > 3 * L.u:
                self.drag = (x0, s0, True)
                if n:
                    self.sel_x = min(max(s0 - (x - x0) / float(C.step), 0.0),
                                     n - 1.0)
                    self.sel = int(round(self.sel_x))
        elif self.drag:
            x0, s0, moved = self.drag
            self.drag = None
            if moved:
                return
            i = C.index_at(x, y, self.sel_x, n)
            if i < 0:
                return
            if i == self.sel:
                self.flash = (i, now)
                self.start(i)
            else:
                self.sel = i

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
            if key == "apps":
                self.apps.toggle()
                continue
            if self.apps.open or self.apps.running():
                if key in ("home", "return"):
                    if self.apps.open:
                        self.apps.shut()
                    else:
                        self.apps.stop_app()
                continue
            if self.dark:              # the screensaver: just wake up
                threading.Thread(target=es_awake, daemon=True).start()
                continue
            if self.browsing and key != "home":  # Return: one step back
                if self.kb.open:
                    self.kb.send("cancel")
                else:
                    self.browser("send", "return")
                continue
            if self.browsing or self.hidden or os.path.exists(GAME_FILE):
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

    def layout_mode(self):
        """'list' (the default, with every theme), or 'carousel' with
        DUO_LAYOUT=carousel (auto: carousel with the Duo Tiles theme). In
        the carousel the top screen's ES moves between systems with L1/R1
        while the carousel has left and right."""
        want = os.environ.get("DUO_LAYOUT", "list")
        if want in ("list", "carousel"):
            mode = want
        else:
            theme = self.look.theme_of(self.system) if self.system else ""
            mode = "carousel" if theme.startswith(TILES_THEME) else "list"
        if mode != self.mode:
            self.mode = mode
            try:
                if mode == "carousel":
                    open(CAROUSEL_FLAG, "w").close()
                elif os.path.exists(CAROUSEL_FLAG):
                    os.remove(CAROUSEL_FLAG)
            except OSError:
                pass
        return mode

    def gamepad(self, L, now):
        acts = self.pad.take()
        if self.hidden or self.dark:   # in a game, or ES is waking up
            self.hold = 0
            return
        if self.kb.open:
            self.hold = 0
            self.kb.pad(acts, L, now)
            return
        if self.browsing:              # the browser reads the pad itself
            self.hold = 0
            return
        if os.path.exists(MENU_FILE):  # the top screen's menu has the pad
            self.hold = 0
            self.pressed = None
            return
        opt = int(os.environ.get("DUO_OPTIONS", "0x13a"), 0)
        if self.mode == "carousel":
            for act in acts:
                if act[0] == "btn" and act[1] == opt and act[2] == 1:
                    self.options(self.sel)
                elif act[0] == "hmove":
                    self.hold = act[1]
                    if self.hold:
                        self.select(self.sel + self.hold, L)
                        self.hold_t = now
                elif act[0] == "start":
                    self.flash = (self.sel, now)
                    self.start(min(self.sel, len(self.games()) - 1))
                # up/down: nothing; L1/R1: ES changes system
            if self.hold and now - self.hold_t > self.REPEAT_DELAY:
                self.hold_t = now - self.REPEAT_DELAY + self.REPEAT_EVERY
                self.select(self.sel + self.hold, L)
            return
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
            self.sel_x = 0.0
            self.sc.reset()
        if self.system:
            self.lib.request(self.system)
            self.look.request(self.system)
        for p in list(self.panels):    # the one whose app runs is shown
            self.panel = p
            self.browser("poll")
            if self.browsing:
                break
        saver = (os.path.exists(SAVER_FILE) and not self.hidden and
                 not self.browsing)
        if saver != self.dark:
            self.dark = saver
            threading.Thread(target=second_screen,
                             args=("off" if saver else "on",),
                             daemon=True).start()
            self.hold = 0
        running = os.path.exists(GAME_FILE) and not self.browsing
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
        elif system and self.own_theme(system):
            # the same soft, near-white light as with Art Book Next (its
            # grey highlight), not the system's colour
            top = (0x44, 0x44, 0x44)
            bot = mix(top, (0, 0, 0), 0.8)
        return top, bot, label, look

    def own_theme(self, system):
        """Duo Tiles or one of THEME_LOOKS on top (our own themes)."""
        t = self.look.theme_of(system)
        return t.startswith(TILES_THEME) or bool(self.decor(system))

    def decor(self, system):
        """(theme, its THEME_LOOKS entry) when one of those is on top."""
        if not system:
            return None
        t = self.look.theme_of(system)
        for name, look in THEME_LOOKS.items():
            if t.startswith(name):
                return name, look
        return None

    def gothic(self, system):
        return bool(system) and \
            self.look.theme_of(system).startswith(GOTHIC_THEME)

    def draw_back(self, system, L, ox=0):
        """The backdrop: plain black (DUO_MIRROR=1 brings back the top
        screen's own picture behind the list); with the Duo Tiles theme
        on top, its background and a picture from the system's games."""
        dec = self.decor(system)
        if dec:
            # its own backdrop for this screen (Gothic: the stone wall with
            # two tall windows; Quest: a map...), dimmed under the list
            name, look = dec
            fill(self.ren, (0, 0, 0, 255), ox, 0, L.W, L.H)
            path = os.path.join(look_dir(name), "art", look["shelf"])
            pic = self.pics.file(path, 0, 0) if os.path.exists(path) else None
            if pic:
                draw_cover(self.ren, pic, L.W, L.H, ox)
                fill(self.ren, (0, 0, 0, look["dim"]), ox, 0, L.W, L.H)
            return
        if system and self.own_theme(system):
            # Duo Tiles: the same scene as the top screen, dimmed
            fill(self.ren, (0, 0, 0, 255), ox, 0, L.W, L.H)
            self.tile_back(system, L, ox)
            fill(self.ren, (0, 0, 0, 95), ox, 0, L.W, L.H)
            return
        mirror = self.mirror.get(system) if self.mirror.on else None
        if mirror:
            draw_cover(self.ren, mirror, L.W, L.H, ox)
            fill(self.ren, (0, 0, 0, 135), ox, 0, L.W, L.H)
            draw_shade(self.ren, L, ox)
        else:
            fill(self.ren, (0, 0, 0, 255), ox, 0, L.W, L.H)
        # the system's logo, big and soft in the middle behind the list,
        # the way the theme shows it on the top screen
        logo = self.logo_for(system, L, int(L.H * 0.34))
        if logo:
            t, w, h = logo
            k = min(L.W * 0.8 / max(w, 1), L.H * 0.34 / max(h, 1))
            dw, dh = int(w * k), int(h * k)
            x = ox + (L.W - dw) // 2          # the middle of the screen
            y = (L.H - dh) // 2
            tex_alpha(t, 90)
            render_copy(self.ren, t, None,
                        ctypes.byref(Rect(int(x), int(y), dw, dh)))
            tex_alpha(t, 255)

    def logo_for(self, system, L, height):
        """The system's logo from the top screen's theme: its logo
        element, else ES's own logo for the system (unless that's the
        theme's artwork, as in Art Book Next); None if there's none."""
        if not system:
            return None
        look = self.colours(system)[3]
        if look and look.logo:
            return self.pics.file(look.logo, 0, height)
        if look and look.art:
            return None
        url = "/systems/" + urllib.parse.quote(system) + "/logo"
        if self.logos is None:
            self.logos = Covers(self.ren, int(L.W * 0.6), limit=40)
        self.logos.upload()
        self.logos.want(url)
        return self.logos.get(url)

    def sliding(self, now):
        return bool(self.slide) and now - self.slide[1] < self.SLIDE

    def style(self, L):
        """(top colour, bottom colour, label, logo) and draws the backdrop;
        while the system changes, the old one slides out and the new one
        slides in, the way the top screen's carousel moves."""
        top, bot, label, look = self.colours(self.system)
        global GLOW
        dec = self.decor(self.system)
        if dec:          # our themes: their light and their lettering
            name, look_ = dec
            GLOW = look_["glow"]
            fonts = os.path.join(look_dir(name), "fonts")
            reg = os.path.join(fonts, look_["fonts"][0])
            bold = os.path.join(fonts, look_["fonts"][1])
            if os.path.exists(reg) and os.path.exists(bold):
                self.txt.use(reg, bold)
            else:
                self.txt.use(None, None)
        else:
            GLOW = BASE_GLOW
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
        # the logo sits behind the list now; the header keeps the name
        return top, bot, label, None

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
            if self.panel is not None:
                self.panel.seen = None    # draw it all again afterwards
            return
        if self.browsing:
            if self.browser("changed", L, now):
                top = self.colours(self.system)[0]
                self.draw_back(self.system, L)
                self.txt.use(None, None)   # page titles need a plain font
                self.browser("draw", self.ren, self.txt, L, top, now)
                self.screenshot(L, now)
                present(self.ren)
            return

        if self.layout_mode() == "carousel":
            self.frame_carousel(L, now)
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
        icon = None                       # the theme's logo instead
        label = ""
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

    BACK_EVERY = 14.0    # s between backdrop pictures
    BACK_FADE = 1.2      # s the crossfade takes

    def game_back(self, system, L, ox, now):
        """A picture from one of the system's games behind the carousel:
        fanart or a screenshot, loaded tiny and stretched so it's soft,
        darkened; a new one fades in every so often."""
        games = self.lib.games(system) if system else None
        urls = [g.meta["_back"] for g in games or () if g.meta.get("_back")]
        if not urls:
            return
        if self.backs is None:
            self.backs = Covers(self.ren, 64, limit=24, soft=2)  # soft
        self.backs.upload()
        cur = self.back_pick.get(system)
        if cur is None or (now - cur[1] > self.BACK_EVERY and len(urls) > 1
                           and not self.sliding(now)):
            nxt = random.choice(urls)
            for _ in range(4):
                if not cur or nxt != cur[0]:
                    break
                nxt = random.choice(urls)
            self.backs.want(nxt)
            if self.backs.get(nxt) is not None or cur is None:
                self.back_pick[system] = (nxt, now, cur[0] if cur else None)
                cur = self.back_pick[system]
        url, t0, prev = cur
        self.backs.want(url)
        if self.backs.get(url) is None and self.backs.state.get(url) != "none":
            t0 = now                     # not loaded yet: fade in once it is
            self.back_pick[system] = (url, t0, prev)
        fade = min(1.0, (now - t0) / self.BACK_FADE)
        for u, a in ((prev, 1.0), (url, fade)):
            e = self.backs.get(u) if u else None
            if e and a > 0:
                tex_alpha(e[0], int(255 * a))
                draw_cover(self.ren, e, L.W, L.H, ox)
                tex_alpha(e[0], 255)
        # darkened, so the covers and text stand out
        fill(self.ren, TILE_BG + (160,), int(ox), 0, L.W, L.H)

    def fading(self, now):
        cur = self.back_pick.get(self.system) if self.system else None
        return bool(cur and now - cur[1] < self.BACK_FADE)

    def tile_back(self, system, L, ox):
        """The Duo Tiles background for a system (its own, or the plain
        one), cropped to fill the bottom screen, shifted ox sideways."""
        for name in (system, "_default"):
            if not name:
                continue
            path = os.path.join(TILE_ART, "bg", name + ".jpg")
            if os.path.exists(path):
                pic = self.pics.file(path, 0, 0)
                if pic:
                    draw_cover(self.ren, pic, L.W, L.H, ox)
                    return

    def frame_carousel(self, L, now):
        C = Carousel(L)
        if self.tiles is None or self.tiles_for != C.tile:
            self.tiles = Covers(self.ren, int(C.tile * 1.14))  # room to grow
            self.tiles_for = C.tile
        self.tiles.upload()
        games = self.lib.games(self.system) if self.system else None
        n = len(games) if games else 0
        if self.flash[0] >= 0 and now - self.flash[1] > 0.6:
            self.flash = (-1, 0.0)
        goal = float(min(self.sel, max(n - 1, 0)))
        if self.drag is None or not self.drag[2]:   # glide unless dragged
            d = goal - self.sel_x
            if abs(d) > 8 or abs(d) < 0.002:
                self.sel_x = goal
            else:
                self.sel_x += d * min(1.0, (now - self.last_frame) * 14)
        look = self.look.get(self.system) if self.system else None
        own = self.look.theme_of(self.system).startswith(TILES_THEME) \
            if self.system else False
        bg = TILE_BG if own or not look else (0, 0, 0)
        fill(self.ren, bg + (255,), 0, 0, L.W, L.H)
        if own:   # the system's background, the same one as on top
            if self.sliding(now):
                old, t0, d = self.slide
                p = (now - t0) / self.SLIDE
                p = 1 - (1 - p) ** 3
                self.tile_back(old, L, -d * p * L.W)
                self.game_back(old, L, -d * p * L.W, now)
                self.tile_back(self.system, L, d * (1 - p) * L.W)
                self.game_back(self.system, L, d * (1 - p) * L.W, now)
            else:
                self.slide = None
                self.tile_back(self.system, L, 0)
                self.game_back(self.system, L, 0, now)
        top = self.colours(self.system)[0] if self.system else WHITE
        light = TILE_ACCENT if own else mix(top, WHITE, 0.55)
        self.txt.use(look.font if look else None,
                     look.title_font if look else None)
        title = self.lib.names.get(self.system, self.system) or "Games"
        if games:
            draw_carousel(self.ren, self.txt, self.tiles, L, C, games,
                          self.sel, self.sel_x, self.flash, now, title,
                          light)
        elif not self.system:
            draw_message(self.ren, self.txt, L, "Waiting for EmulationStation…")
        elif self.lib.error and games is None:
            draw_message(self.ren, self.txt, L,
                         "Can't reach EmulationStation", self.lib.error)
        elif games is None:
            draw_message(self.ren, self.txt, L, "Loading…", "")
        else:
            draw_message(self.ren, self.txt, L, "No games here yet",
                         "Add some to the roms folder")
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
        if self.browsing and not self.kb.open:
            return bool(self.panel.busy)
        n = len(self.games())
        gliding = n and abs(min(self.sel, n - 1) * Layout(*size_of(
            self.ren)).row - self.sel_y) >= 0.5
        if self.mode == "carousel":
            gliding = n and abs(min(self.sel, n - 1) - self.sel_x) >= 0.002
        return bool(gliding or self.hold or self.pad.stick or
                    self.sliding(time.time()) or
                    self.sc.moving or
                    self.kb.open or
                    self.flash[0] >= 0 or self.pressed or
                    (self.covers and self.covers.busy()) or
                    (self.big and self.big.busy()) or
                    (self.tiles and self.tiles.busy()) or
                    self.fading(time.time()) or
                    (self.logos and self.logos.busy()))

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
                         self.browsing or os.path.exists(MENU_FILE))
            self.mirror.tick(self.system, now, quiet)
            if not self.hidden:
                self.frame(L, now)
            self.last_frame = now


# ------------------------------------------------- Duo Tiles + logos

LOGO_THEMES = os.environ.get(
    "DUO_LOGO_THEMES",
    "/usr/share/themes/es-theme-art-book-next/_inc/systems/logos")
TILE_CACHE = os.environ.get("DUO_TILE_CACHE", "/storage/.cache/duo-tiles")
GOTHIC_CACHE = os.environ.get("DUO_GOTHIC_CACHE",
                              "/storage/.cache/duo-gothic")


def make_all_logo_tiles():
    """Logo tiles for Duo Tiles (white, in the middle) and Duo Gothic
    (in pale leaded glass in the middle of the big rose window, the name
    still carved in the theme's font on the plaque below)."""
    made = make_logo_tiles(TILE_ART, TILE_CACHE, soft=True)
    for name, look in THEME_LOOKS.items():
        if name == GOTHIC_THEME:
            continue
        art = os.path.join(look_dir(name), "art")
        if os.path.isdir(art):
            made += make_logo_tiles(art, "/storage/.cache/" + look["cache"],
                                    **look["logo"])
    return (made +
            make_logo_tiles(os.path.join(GOTHIC_DIR, "art"), GOTHIC_CACHE,
                            centre=0.265, box=(0.44, 0.16),
                            tint=(236, 226, 212), on="logo", lead=True))


def make_logo_tiles(art=None, cache=None, centre=0.5, box=(0.74, 0.46),
                    tint=(255, 255, 255), carve=False, soft=False,
                    on=None, lead=False):
    """Puts the system logos of an installed theme (Art Book Next) on the
    Duo Tiles theme's plain tiles, in white, into TILE_CACHE, where the
    theme looks first. Nothing is copied into this package: the logos
    stay where that theme installed them. Only redoes a tile when its
    logo or plain tile changed. Run by the start-up script before ES."""
    if IMG is None or img_load_svg is None:
        return 0
    try:
        save_png = bind(IMG, "IMG_SavePNG", c_int, c_ptr, c_str)
    except AttributeError:
        return 0
    blit = bind(SDL, "SDL_UpperBlit", c_int, c_ptr, c_ptr, c_ptr, c_ptr)
    blend = bind(SDL, "SDL_SetSurfaceBlendMode", c_int, c_ptr, c_int)
    convert = bind(SDL, "SDL_ConvertSurfaceFormat", c_ptr, c_ptr,
                   ctypes.c_uint32, ctypes.c_uint32)
    art = art or TILE_ART
    TILE_CACHE_ = cache or TILE_CACHE
    plain_dir = os.path.join(art, "plain")
    if on and not os.path.isdir(plain_dir):    # themes with no plain set:
        plain_dir = os.path.join(art, on)      # every logo tile they have
    if not os.path.isdir(LOGO_THEMES) and os.path.isdir(TILE_CACHE_):
        import shutil   # that theme is gone: back to the name tiles
        shutil.rmtree(TILE_CACHE_, ignore_errors=True)
    if not os.path.isdir(plain_dir) or not os.path.isdir(LOGO_THEMES):
        return 0
    os.makedirs(TILE_CACHE_, exist_ok=True)
    # a logo box for a system that no longer gets one (it has a drawn
    # icon now, or its plain tile went): gone, so the theme's own shows
    keep = {f for f in os.listdir(plain_dir) if f.endswith(".png")}
    for f in os.listdir(TILE_CACHE_):
        if f not in keep and not f.startswith(".made-from"):
            try:
                os.remove(os.path.join(TILE_CACHE_, f))
            except OSError:
                pass
    made = 0
    stamps = _load_stamps(TILE_CACHE_)
    for fn in sorted(os.listdir(plain_dir)):
        name, ext = os.path.splitext(fn)
        if ext != ".png" or name.startswith("_"):
            continue
        logo = os.path.join(LOGO_THEMES, name + ".svg")
        out = os.path.join(TILE_CACHE_, name + ".png")
        # the tile it goes on: the plain one, or (on) the named one
        tile = os.path.join(art, on, fn) if on else os.path.join(
            plain_dir, fn)
        if not os.path.exists(tile):
            tile = os.path.join(plain_dir, fn)
        if not os.path.exists(logo):
            if os.path.exists(out):
                os.remove(out)          # its logo went: back to the name
            continue
        # redo it when the tile, the logo or the way it's drawn changed
        # (mtimes alone lie: an update's tiles keep the time they were made)
        sig = _logo_sig(tile, logo, centre, box, tint, carve, soft, on,
                        lead)
        if os.path.exists(out) and stamps.get(name) == sig:
            continue
        base = img_load_file(tile.encode())
        if not base:
            continue
        b = convert(base, ARGB8888, 0)
        surf_free(base)
        if not b:
            continue
        bw, bh = Surface.from_address(b).w, Surface.from_address(b).h
        box_w, box_h = int(bw * box[0]), int(bh * box[1])
        lg = None
        rw = rw_file(logo.encode(), b"rb")
        if rw:
            lg = img_load_svg(rw, box_w, 0)          # by width first
        if lg and Surface.from_address(lg).h > box_h:
            surf_free(lg)
            rw = rw_file(logo.encode(), b"rb")
            lg = img_load_svg(rw, 0, box_h) if rw else None
        if lg:
            l2 = convert(lg, ARGB8888, 0)
            surf_free(lg)
            lg = l2
        if not lg:
            surf_free(b)
            continue
        # one colour (white, or bone), keeping the logo's own shape
        px = _SurfPix.from_address(lg)
        size = px.pitch * px.h
        raw = bytearray(ctypes.string_at(px.pixels, size))
        n = len(raw[0::4])
        lw, lh = px.w, px.h
        x = (bw - lw) // 2
        y = int(bh * centre) - lh // 2
        if carve:   # a dark cut just under it first, so it looks carved
            dark = bytearray(raw)
            dark[0::4] = bytes([16]) * n
            dark[1::4] = bytes([12]) * n
            dark[2::4] = bytes([14]) * n
            ctypes.memmove(px.pixels, bytes(dark), size)
            blend(lg, 1)
            blit(lg, None, b, ctypes.byref(Rect(x, y + 3, 0, 0)))
        if lead:    # Duo Gothic: leaded round, like a pane in the window
            dark = bytearray(raw)
            dark[0::4] = bytes([18]) * n
            dark[1::4] = bytes([12]) * n
            dark[2::4] = bytes([14]) * n
            ctypes.memmove(px.pixels, bytes(dark), size)
            blend(lg, 1)
            r = max(2, bw // 100)
            for dx, dy in ((r, 0), (-r, 0), (0, r), (0, -r), (r, r), (-r, r),
                           (r, -r), (-r, -r), (0, r + 2)):
                blit(lg, None, b, ctypes.byref(Rect(x + dx, y + dy, 0, 0)))
        if soft:    # Duo Tiles: a soft shadow in the tile's deep colour
            bp = _SurfPix.from_address(b)
            def at(fx, fy):
                o = int(bh * fy) * bp.pitch + int(bw * fx) * 4
                c = ctypes.string_at(bp.pixels + o, 3)
                return (c[2], c[1], c[0])
            deep = tuple(int(v * 0.55) for v in at(0.5, 0.9))
            shadow = bytearray(raw)
            shadow[0::4] = bytes([deep[2]]) * n
            shadow[1::4] = bytes([deep[1]]) * n
            shadow[2::4] = bytes([deep[0]]) * n
            ctypes.memmove(px.pixels, bytes(shadow), size)
            blend(lg, 1)
            alpha_mod = bind(SDL, "SDL_SetSurfaceAlphaMod", c_int, c_ptr,
                             ctypes.c_uint8)
            alpha_mod(lg, 34)
            r = max(2, bh // 70)
            for dx, dy in ((0, 0), (r, 0), (-r, 0), (0, r), (0, -r),
                           (r, r), (-r, r), (r, -r), (-r, -r)):
                blit(lg, None, b, ctypes.byref(Rect(x + dx, y + r + dy, 0, 0)))
            alpha_mod(lg, 255)
            # the fill: white at the top, the tile's own light lower down
            lo = tuple(int(v + (255 - v) * 0.6) for v in at(0.5, 0.75))
            for row in range(lh):
                t = row / max(1, lh - 1)
                c = [int(255 + (lo[k] - 255) * t) for k in range(3)]
                o0, o1 = row * px.pitch, row * px.pitch + lw * 4
                k_ = len(raw[o0:o1:4])
                raw[o0:o1:4] = bytes([c[2]]) * k_
                raw[o0 + 1:o1:4] = bytes([c[1]]) * k_
                raw[o0 + 2:o1:4] = bytes([c[0]]) * k_
        else:
            raw[0::4] = bytes([tint[2]]) * n
            raw[1::4] = bytes([tint[1]]) * n
            raw[2::4] = bytes([tint[0]]) * n
        ctypes.memmove(px.pixels, bytes(raw), size)
        blend(lg, 1)
        blit(lg, None, b, ctypes.byref(Rect(x, y, 0, 0)))
        surf_free(lg)
        if save_png(b, (out + ".tmp").encode()) == 0:
            os.replace(out + ".tmp", out)
            stamps[name] = sig
            made += 1
            _save_stamps(TILE_CACHE_, stamps)   # a cut-off run keeps these
        surf_free(b)
    _save_stamps(TILE_CACHE_, stamps)
    return made


LOGO_STYLE = 4      # bump when the drawing of logo tiles changes


def _logo_sig(tile, logo, *style):
    st, sl = os.stat(tile), os.stat(logo)
    return "%d:%d:%d:%d:%d:%r" % (LOGO_STYLE, st.st_size, int(st.st_mtime),
                                   sl.st_size, int(sl.st_mtime), style)


def _load_stamps(cache):
    try:
        with open(os.path.join(cache, ".made-from.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_stamps(cache, stamps):
    try:
        tmp = os.path.join(cache, ".made-from.json.tmp")
        with open(tmp, "w") as f:
            json.dump(stamps, f)
        os.replace(tmp, os.path.join(cache, ".made-from.json"))
    except OSError:
        pass


if __name__ == "__main__" and sys.argv[1:2] == ["--logo-tiles"]:
    n = make_all_logo_tiles()
    sys.stderr.write("duo-shelf: %d logo tiles made\n" % n)
    sys.exit(0)

if __name__ == "__main__":
    shelf = None
    try:
        shelf = Shelf()
        shelf.run()
    finally:
        for p in shelf.panels if shelf else ():
            p.close()
        remove_active()
        sdl_quit()
