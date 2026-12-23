// SPDX-License-Identifier: GPL-2.0
/*
 * 16-bit title screen across both Pocket Duo screens.
 *
 * Drawn as real pixel art: 480x270 on top and 320x240 below, both scaled by
 * exactly 4. The sun sits on the hinge, half in the sky and half in the water.
 * The water is the top picture upside down with a per-line scroll, the way
 * consoles of the time did it.
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "scene.h"
#include "update.h"

#define TW 480
#define TH 270
#define BW 320
#define BH 240
#define Z 4
#define SCANLINE 214            /* brightness of every 4th line, of 256 */

#define LH 46                   /* letter height */
#define LY 66                   /* letter top */
#define SUN_R 50
#define NL 7

struct Scene {
    uint32_t sky[TW * TH], rock[TW * TH];   /* rock: 0 = see-through */
    uint32_t art[TW * TH], bot[BW * BH];
    uint8_t shape[NL][LH + 8][48];          /* 0 empty, else shade class */
    int lx[NL], first;
    int stopx[24], stopy[24], stops;        /* column tops to hop along */
    Hopper hop;
    float landed;
};

static const uint8_t bayer[4][4] = { { 0, 8, 2, 10 }, { 12, 4, 14, 6 }, { 3, 11, 1, 9 }, { 15, 7, 13, 5 } };

static uint32_t rng;
static int rnd(int n)
{
    rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5;
    return (rng >> 8) % n;
}

static uint32_t scale(uint32_t c, int r, int g, int b)
{
    return ((c >> 16 & 255) * r >> 8) << 16 | ((c >> 8 & 255) * g >> 8) << 8 | ((c & 255) * b >> 8);
}

/* Pick from a ramp with ordered dithering; v in ramp steps * 16 */
static uint32_t ramp(const uint32_t *p, int n, int v, int x, int y)
{
    int i = (v + bayer[y & 3][x & 3]) >> 4;
    return p[i < 0 ? 0 : i >= n ? n - 1 : i];
}

/* ---- background ---- */

static const uint32_t sky_pal[] = { 0x000000, 0x070512, 0x120b28, 0x24123f, 0x431a55, 0x6f2459, 0xa33352, 0xd5503f };
static const uint32_t sun_pal[] = { 0xfff2b0, 0xffdc74, 0xffb84e, 0xff8f43, 0xf96a42 };

static void make_sky(Scene *s)
{
    for (int y = 0; y < TH; y++)
        for (int x = 0; x < TW; x++) {
            float dx = (x - TW / 2 + 0.5f) / 250.0f, up = (TH - y) / 200.0f;
            float v = 7.4f * (1 - powf(up < 1 ? up : 1, 0.62f)) - 1.5f * dx * dx;
            uint32_t c = ramp(sky_pal, 8, (int)(v * 16), x, y);
            float sx = x - TW / 2 + 0.5f, sy = TH - y - 0.5f;
            if (sx * sx + sy * sy < SUN_R * SUN_R)
                c = ramp(sun_pal, 5, (int)((SUN_R - sy) * 16 * 4.6f / SUN_R) - 8, x, y);
            s->sky[y * TW + x] = c;
        }
}

/* Basalt columns: a six-sided top, three faces, lit from the sun side */
static void column(Scene *s, int x0, int top, int row)
{
    static const uint32_t pal[3][6] = {
        { 0x160d2b, 0x21133b, 0x331c4c, 0x4d2758, 0x7a3a5c, 0xb35a58 },
        { 0x100a22, 0x1c1136, 0x301b4c, 0x532c60, 0x934862, 0xdb7758 },
        { 0x08060f, 0x140d25, 0x27173f, 0x4a2959, 0xa14f5e, 0xffa35c },
    };
    static const int cap[5][2] = { { 4, 12 }, { 2, 14 }, { 0, 16 }, { 2, 14 }, { 4, 12 } };
    const uint32_t *p = pal[row];
    int sun = x0 + 8 < TW / 2 ? 1 : -1;     /* which side the light comes from */
    int dist = abs(x0 + 8 - TW / 2), streak = rnd(16);

    for (int y = top + 2; y < TH; y++)
        for (int x = 0; x < 16; x++) {
            int X = x0 + x, d = y - top;
            if (X < 0 || X >= TW || y < 0) continue;
            int edge = x < 4 || x >= 12;
            int lit = sun > 0 ? x >= 12 : x < 4, dark = sun > 0 ? x < 4 : x >= 12;
            int v = lit ? 58 - dist / 8 : dark ? 4 : 26 - dist / 20;
            v -= d / (edge ? 3 : 4);
            if (x == streak && !(d / 7 & 1)) v -= 14;
            uint32_t c = ramp(p, 5, v, X, y);
            if (x == 0 || x == 15) c = p[0];
            s->rock[y * TW + X] = c | 0xff000000;
        }
    for (int i = 0; i < 5; i++)
        for (int x = cap[i][0]; x < cap[i][1]; x++) {
            int X = x0 + x, y = top + i;
            if (X < 0 || X >= TW || y < 0 || y >= TH) continue;
            int near = sun > 0 ? x : 15 - x;
            int v = 66 - dist / 5 + near;
            uint32_t c = ramp(p + 1, 5, v, X, y);
            if (i == 4 || x == cap[i][0] || x == cap[i][1] - 1) c = near > 9 && dist < 170 ? p[5] : p[3];
            s->rock[y * TW + X] = c | 0xff000000;
        }
}

static void make_rocks(Scene *s)
{
    for (int r = 0; r < 3; r++)
        for (int pass = 0; pass < 2; pass++)
            for (int i = -1; i < TW / 12 + 1; i++) {
                if ((i & 1) != pass) continue;
                int x0 = i * 12 - 2 + r * 5;
                float u = fabsf(x0 + 8 - TW / 2.0f) / (TW / 2.0f);
                float rise = (118 - 30 * r) * powf(u, 1.9f) + (u > 0.2f ? rnd(6 + (int)(26 * u)) : rnd(4));
                if (r < 2 && u < 0.24f) continue;    /* leave the sun free */
                int h = 6 + (int)rise / 4 * 4 + (pass ? 0 : 3);
                column(s, x0, TH - h, r);
                if (r == 2 && pass == 0 && i >= 0 && s->stops < 20) {
                    s->stopx[s->stops] = x0 + 8;
                    s->stopy[s->stops++] = TH - h;
                }
            }
}

/* ---- wordmark ---- */

/* Letters as polygons on a 40 x 46 grid; -1 closes one, holes by even-odd */
static const signed char glyphs[NL][60] = {
    /* R */ { 0,0, 30,0, 38,8, 38,22, 31,29, 39,46, 26,46, 20,31, 12,31, 12,46, 0,46, -1, 12,11, 12,20, 23,20, 26,17, 26,14, 23,11, -1, -2 },
    /* O */ { 9,0, 30,0, 39,9, 39,37, 30,46, 9,46, 0,37, 0,9, -1, 15,11, 12,14, 12,32, 15,35, 24,35, 27,32, 27,14, 24,11, -1, -2 },
    /* C */ { 9,0, 30,0, 38,8, 38,16, 27,16, 24,11, 15,11, 12,14, 12,32, 15,35, 24,35, 27,30, 38,30, 38,38, 30,46, 9,46, 0,37, 0,9, -1, -2 },
    /* K */ { 0,0, 12,0, 12,17, 25,0, 39,0, 22,22, 39,46, 25,46, 12,28, 12,46, 0,46, -1, -2 },
    /* N */ { 0,0, 12,0, 27,25, 27,0, 39,0, 39,46, 27,46, 12,21, 12,46, 0,46, -1, -2 },
    /* I */ { 0,0, 12,0, 12,46, 0,46, -1, -2 },
    /* X */ { 0,0, 13,0, 20,14, 27,0, 40,0, 27,23, 40,46, 27,46, 20,32, 13,46, 0,46, 13,23, -1, -2 },
};
static const int widths[NL] = { 39, 39, 38, 39, 39, 12, 40 };

static int inside(const signed char *g, float px, float py)
{
    int in = 0;
    while (*g != -2) {
        const signed char *a = g;
        int n = 0;
        while (a[n * 2] != -1) n++;
        for (int i = 0, j = n - 1; i < n; j = i++) {
            float x0 = a[i*2], y0 = a[i*2+1], x1 = a[j*2], y1 = a[j*2+1];
            if ((y0 > py) != (y1 > py) && px < (x1 - x0) * (py - y0) / (y1 - y0) + x0) in ^= 1;
        }
        g = a + n * 2 + 1;
    }
    return in;
}

enum { OUTLINE = 1, SIDE, FACE, HI, LO };

static void make_letters(Scene *s)
{
    int x = 0;
    for (int i = 0; i < NL; i++) x += widths[i] + 5;
    x = (TW - x + 5) / 2;
    for (int i = 0; i < NL; i++) {
        uint8_t f[LH + 8][48] = { { 0 } };
        s->lx[i] = x - 2;
        x += widths[i] + 5;
        for (int v = 0; v < LH; v++)
            for (int u = 0; u < widths[i]; u++)
                f[v + 2][u + 2] = inside(glyphs[i], u + 0.5f, v + 0.5f);
#define F(v, u) ((v) >= 0 && (v) < LH + 8 && (u) >= 0 && (u) < 48 && f[v][u])
        for (int v = 0; v < LH + 8; v++)
            for (int u = 0; u < 48; u++) {
                uint8_t *o = &s->shape[i][v][u];
                if (f[v][u])
                    *o = !F(v - 1, u) || !F(v, u - 1) ? HI : !F(v + 1, u) || !F(v, u + 1) ? LO : FACE;
                else if (F(v - 1, u) || F(v - 2, u) || F(v - 3, u)) *o = SIDE;
                else {
                    for (int dv = -4; dv <= 1; dv++)
                        for (int du = -1; du <= 1; du++)
                            if (F(v + dv, u + du)) *o = OUTLINE;
                }
            }
#undef F
    }
}

/* Metal: bright sky above, dark horizon line, warm ground below */
static uint32_t metal(int white, int v, int x, int y)
{
    static const uint32_t up[2][5] = { { 0xffe9c4, 0xffb27a, 0xff7a55, 0xf04a48, 0xb8283f },
                                       { 0xffffff, 0xffffff, 0xf6f6f8, 0xe4e4ea, 0xc6c6d0 } };
    static const uint32_t lo[2][5] = { { 0x5a1030, 0x8e1b38, 0xcc3340, 0xff6a4e, 0xffb070 },
                                       { 0xa4a4b2, 0xcacad4, 0xe8e8ee, 0xfafafc, 0xffffff } };
    if (v < 25) return ramp(up[white], 5, v * 64 / 24, x, y);
    return ramp(lo[white], 5, (v - 25) * 64 / 20, x, y);
}

static int land(int i) { return 50 + i * 9; }       /* frame each letter hits */

static int drop(int i, int f)                       /* offset from its place */
{
    int d = f - land(i);
    if (d < 0) return -(d * d * 3 / 4 - d);
    if (d < 10) return -(d * (10 - d) / 5);         /* one small bounce */
    return 0;
}

static void draw_letters(Scene *s, int f, int gf)
{
    for (int i = 0; i < NL; i++) {
        int oy = LY - 2 + drop(i, f), hit = f - land(i);
        if (oy < -LH - 8) continue;
        for (int v = 0; v < LH + 8; v++)
            for (int u = 0; u < 48; u++) {
                int k = s->shape[i][v][u], x = s->lx[i] + u, y = oy + v, white = i > 3;
                uint32_t c;
                if (!k || y < 0 || y >= TH) continue;
                if (k == OUTLINE) c = 0x0a0518;
                else if (k == SIDE) c = white ? 0x5a5866 : 0x5c1238;
                else if (k == HI) c = white ? 0xffffff : 0xfff0cf;
                else if (k == LO) c = white ? 0x9a98a8 : 0x7d1737;
                else c = metal(white, v - 2, x, y);
                /* flash on impact, then one glint across the whole word */
                int g = x + v - ((gf - 132) * 9 + 60);
                if (k > SIDE && ((hit >= 0 && hit < 3) || (gf >= 132 && ((g > -12 && g < 0) || (g > 4 && g < 8)))))
                    c = 0xffffff;
                s->art[y * TW + x] = c;
            }
    }
    /* sparkle left behind by the glint */
    static const uint8_t arm[] = { 1, 3, 5, 7, 6, 4, 2, 1 };
    int a = (gf - 172) / 3;
    if (gf >= 172 && a < 8) {
        int cx = s->lx[6] + 38, cy = LY + 3;
        for (int d = -arm[a]; d <= arm[a]; d++) {
            s->art[cy * TW + cx + d] = s->art[(cy + d) * TW + cx] = 0xffffff;
            if (abs(d) <= arm[a] / 3) s->art[(cy + 1) * TW + cx + d] = s->art[(cy - 1) * TW + cx + d] = 0xfff0cf;
        }
    }
}

/* ---- small text ---- */

static const char font_set[] = "FIRSTAHKEMNULODG.";
static const uint8_t font[][7] = {
    { 31,16,16,30,16,16,16 }, { 14,4,4,4,4,4,14 }, { 30,17,17,30,20,18,17 }, { 15,16,16,14,1,1,30 },
    { 31,4,4,4,4,4,4 }, { 14,17,17,31,17,17,17 }, { 17,17,17,31,17,17,17 }, { 17,18,20,24,20,18,17 },
    { 31,16,16,30,16,16,31 }, { 17,27,21,21,17,17,17 }, { 17,25,21,19,17,17,17 }, { 17,17,17,17,17,17,14 },
    { 16,16,16,16,16,16,31 }, { 14,17,17,17,17,17,14 }, { 30,17,17,17,17,17,30 }, { 15,16,16,19,17,17,15 },
    { 0,0,0,0,0,12,12 },
};

static void text(uint32_t *dst, const char *t, int y, uint32_t c)
{
    int x = (BW - (int)strlen(t) * 6) / 2;
    for (; *t; t++, x += 6) {
        const char *p = strchr(font_set, *t);
        if (*t == ' ' || !p) continue;
        for (int v = 0; v < 7; v++)
            for (int u = 0; u < 5; u++)
                if (font[p - font_set][v] >> (4 - u) & 1) {
                    dst[(y + v + 1) * BW + x + u + 1] = 0;
                    dst[(y + v) * BW + x + u] = c;
                }
    }
}

/* ---- frame ---- */

static Scene *create(int first_boot)
{
    Scene *s = calloc(1, sizeof(*s));
    if (!s) return NULL;
    rng = 0x2f6e2b1;
    s->first = first_boot;
    make_sky(s);
    make_rocks(s);
    make_letters(s);
    return s;
}

static void destroy(Scene *s) { free(s); }


static int frame(float t) { return (int)(t * 60 + 0.01f); }
static int logo_frame(const Clock *c) { return c->logo < 0 ? -1000 : frame(c->logo); }

/* Pebble, who crosses the rocks while the system loads */
static const char *const pebble[] = {
    "....ooooooo.....",
    "..oohhhhhhmoo...",
    ".ohhhhhmmmmmdo..",
    ".ohhmmmmmmmmdo..",
    "ohhmmmwwmmwwmdo.",
    "ohmmmmwkmmwkmdo.",
    "ohmmmmwkmmwkmdo.",
    "ommmmmmmmmmmmdo.",
    "ommmmmmmkkkmddo.",
    ".ommmmmmmmmmddo.",
    ".oodmmmmmmmddo..",
    "...ooodddddoo...",
    "....rro..rro....",
    "....rrro.rrro...",
};
static const char *const leap[] = { "...rro....rro...", "..rro......rro.." };

static void draw_pebble(Scene *s, const Clock *c)
{
    int from = s->hop.from, was = s->hop.at;
    float f = hop(&s->hop, c, s->stops, 0.34f, 60 / 112.0f / 2);
    if (c->load < 0) return;
    if (s->hop.at != was) from = s->hop.from;
    int to = s->hop.at, up = f < 1;
    float in = (c->logo - SCENE_END) / 0.5f;           /* drops in after the intro */
    int x = s->stopx[to], y = s->stopy[to];
    if (up) {
        x = s->stopx[from] + (int)((x - s->stopx[from]) * f);
        y = s->stopy[from] + (int)((y - s->stopy[from]) * f - 64 * f * (1 - f));
    } else if (in < 1) {
        y = (int)(y * (in < 0 ? 0 : in * in));
        up = 1;
    } else if (c->t - s->hop.since < 0.42f) y += 1;  /* knees give a little */
    if (!up && s->landed < s->hop.since) s->landed = c->t;
    int blink = (int)(c->t * 10) % 27 == 0;

    for (int v = 0; v < 14; v++)
        for (int u = 0; u < 16; u++) {
            char p = up && v > 11 ? leap[v - 12][u] : pebble[v][u];
            int X = x - 8 + u, Y = y - 12 + v;
            if (blink && v >= 4 && v <= 6 && (p == 'w' || p == 'k')) p = v == 6 ? 'k' : 'm';
            if (p == '.' || X < 0 || X >= TW || Y < 0 || Y >= TH) continue;
            s->art[Y * TW + X] = p == 'o' ? 0x0a0518 : p == 'h' ? 0xfff0dc : p == 'm' ? 0xbdb2d8 :
                p == 'd' ? 0x71659c : p == 'w' ? 0xffffff : p == 'r' ? 0xf04a48 : 0x140a26;
        }
}

static void draw_top(Scene *s, int f, int lf, int gf)
{
    /* palette fade-in, in steps: the sun first, then the rest */
    int k = f / 5 * 32, sun = k + 96;
    k = k > 256 ? 256 : k;
    sun = sun > 256 ? 256 : f < 5 ? 0 : sun;

    for (int i = 0; i < TW * TH; i++) {
        uint32_t c = s->rock[i];
        if (c) s->art[i] = scale(c, k, k, k);
        else s->art[i] = scale(s->sky[i], sun, k, k);
    }
    /* stars, a few of them twinkling */
    rng = 0x51f15e;
    for (int i = 0; i < 90; i++) {
        int x = rnd(TW), y = rnd(135), b = rnd(3), tw = rnd(100), p = y * TW + x;
        if (s->rock[p]) continue;
        if (i % 5 == 0 && (f + tw) / 12 % 5 == 0) b = (b + 1) % 3;
        s->art[p] = scale(b == 0 ? 0x4a4580 : b == 1 ? 0x8f86c8 : 0xf4ecff, k, k, k);
    }
    draw_letters(s, lf, gf);
}

/* ---- update screen: a window like in the role-playing games of the time ---- */

typedef struct { uint32_t *px, c; } Ink;
static void dot(void *ctx, int x, int y)
{
    const Ink *k = ctx;
    if (x >= 0 && x < BW && y >= 0 && y < BH) k->px[y * BW + x] = k->c;
}

static void centred(Scene *s, const char *t, int y, int zoom, uint32_t c)
{
    int x = (BW - dots_width(t, zoom)) / 2;
    dots_text(t, x + zoom, y + zoom, zoom, dot, &(Ink){ s->bot, 0x0a0518 });
    dots_text(t, x, y, zoom, dot, &(Ink){ s->bot, c });
}

static void draw_update(Scene *s, const Update *u, float t)
{
    enum { X0 = 16, X1 = BW - 16, Y0 = 16, Y1 = 224, CELLS = 32 };
    int open = (int)((t - 0.5f) * 6) * 20, mid = (Y0 + Y1) / 2, half = (Y1 - Y0) / 2;
    if (open <= 0) return;
    if (open > half) open = half;
    for (int y = mid - open; y < mid + open; y++)
        for (int x = X0; x < X1; x++) {
            int e = x - X0, g = X1 - 1 - x, v = y - (mid - open), w = mid + open - 1 - y;
            int d = e < g ? e : g, h = v < w ? v : w;
            uint32_t *o = &s->bot[y * BW + x];
            if (d + h < 3) continue;                            /* cut corners */
            int m = d < h ? d : h;
            if (d + h < 5) m = d + h - 3;
            *o = m == 0 ? 0x0a0518 : m == 1 ? 0xffe9c4 : m == 2 ? 0xffb27a : m == 3 ? 0x0a0518 :
                ramp(sky_pal + 1, 4, (y - Y0) * 40 / (Y1 - Y0), x, y);
        }
    if (open < half) return;

    if (u->state == UP_FAIL) {
        centred(s, u->head, 52, 2, 0xff7a55);
        centred(s, u->what, 96, 1, 0xffffff);
        centred(s, u->foot, 122, 1, 0xc6c6d0);
        centred(s, u->info, 188, 1, 0xffdc74);
        return;
    }
    char b[64];
    centred(s, u->head, 32, 1, 0xffdc74);
    snprintf(b, sizeof(b), "%d%%", (int)(u->pct * 100 + 0.01f));
    centred(s, b, 54, 5, 0xffffff);

    int bx = (BW - CELLS * 8) / 2, by = 106, on = (int)(u->pct * CELLS + 0.01f);
    for (int y = -2; y < 14; y++)
        for (int x = -2; x < CELLS * 8 + 1; x++)
            s->bot[(by + y) * BW + bx + x] = y == -2 || y == 13 || x == -2 || x == CELLS * 8 ? 0xffb27a : 0x0a0518;
    for (int i = 0; i < CELLS; i++) {
        int lit = i < on || (i == on && u->state == UP_RUN && (int)(t * 3) & 1);
        if (!lit) continue;
        for (int y = 0; y < 12; y++)
            for (int x = 0; x < 7; x++) s->bot[(by + y) * BW + bx + i * 8 + x] = metal(0, y * 2, i * 8 + x, y);
    }
    centred(s, u->what, 134, 2, 0xffffff);
    if (u->state == UP_RUN) {
        snprintf(b, sizeof(b), "STEP %d OF %d", u->step, UP_STEPS);
        centred(s, b, 156, 1, 0xa49cc8);
    }
    centred(s, u->info, 172, 1, 0xa49cc8);
    centred(s, u->foot, 200, 1, (int)(t * 1.5f) & 1 ? 0xffb27a : 0xff7a55);
}

static void draw_bottom(Scene *s, const Clock *c)
{
    int f = frame(c->t), lf = logo_frame(c);
    /* every letter that lands shakes the water; it is calm at the end */
    float amp = 1.0f;
    for (int i = 0; i < NL; i++)
        if (lf >= land(i)) amp += 2.6f * expf(-(lf - land(i)) / 26.0f);
    if (c->load >= 0 && s->landed > 0) amp += 1.3f * expf(-(c->t - s->landed) * 5);
    /* quick at first, then an easy swell that never stops */
    float ph = 6.2f * (1 - expf(-c->t / 1.3f)) + 0.75f * c->t;

    for (int y = 0; y < BH; y++) {
        float far = y / (float)BH, z = 26 * logf(1 + y / 34.0f);
        int dx = (int)roundf(sinf(z - ph * 1.7f) * amp * (0.5f + 1.7f * far));
        int sy = TH - 1 - y + (int)roundf(sinf(z * 0.61f + ph) * amp * (0.2f + 1.3f * far));
        int band = sinf(z * 0.83f - ph * 1.2f) > 0.45f;
        sy = sy < 0 ? 0 : sy >= TH ? TH - 1 : sy;
        for (int x = 0; x < BW; x++) {
            uint32_t p = s->art[sy * TW + x + (TW - BW) / 2 + dx];
            s->bot[y * BW + x] = band ? scale(p, 128, 112, 160) : scale(p, 180, 156, 204);
        }
    }
    /* sunlight breaking up on the wave tops */
    rng = 0x7a11;
    for (int i = 0; i < 60; i++) {
        int y = 4 + rnd(120), w = 2 + rnd(4) + y / 14, x = BW / 2 + (rnd(200) - 100) * (30 + y / 4) / 100, p = rnd(60);
        int on = (int)(ph * 9 + p) % 12 < 5 && f > 30;
        if (on) for (int k = -w / 2; k < w / 2; k++)
            s->bot[y * BW + x + k] = y < 40 ? 0xffd27a : y < 80 ? 0xf57d4a : 0xa33352;
    }
    if (splash_update) draw_update(s, splash_update, c->t);
    else if (splash_note && f > 40) centred(s, splash_note, BH - 24, 1, 0xffdc74);
    else if (s->first && f > 100) text(s->bot, "FIRST START   THIS TAKES A MINUTE", BH - 22, 0xf4ecff);
    else if (!s->first && c->load >= 0) {
        /* fixed width, so the word stands still while the dots count */
        static const char *const dots[] = { "LOADING   ", "LOADING.  ", "LOADING.. ", "LOADING..." };
        text(s->bot, dots[(int)((c->logo - SCENE_END) * 2.5f) & 3], BH - 22, 0xf4ecff);
    }
}

static void top(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    /* the glint comes back on the first beat of the tune */
    int lf = logo_frame(c);
    draw_top(s, frame(c->t), lf, c->cue >= 0 ? 132 + frame(c->cue) : lf);
    draw_pebble(s, c);
    /* turned 270 degrees, as "rotation = <270>" in the Duo's device tree */
    for (int ax = 0; ax < TW; ax++) {
        uint8_t *line = dst + (size_t)(TW - 1 - ax) * Z * stride;
        uint32_t *o = (uint32_t *)line;
        for (int y = 0; y < TH; y++) {
            uint32_t p = s->art[y * TW + ax];
            *o++ = p; *o++ = p; *o++ = p;
            *o++ = scale(p, SCANLINE, SCANLINE, SCANLINE);
        }
        for (int i = 1; i < Z; i++) memcpy(line + i * stride, line, TH * Z * 4);
    }
}

static void bottom(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    draw_bottom(s, c);
    for (int y = 0; y < BH * Z; y++) {
        uint32_t *o = (uint32_t *)(dst + (size_t)y * stride);
        const uint32_t *a = s->bot + y / Z * BW;
        int k = y % Z == Z - 1 ? SCANLINE : 256;
        for (int x = 0; x < BW; x++) {
            uint32_t p = scale(a[x], k, k, k);
            for (int i = 0; i < Z; i++) *o++ = p;
        }
    }
}

const Style style_retro = { "retro", 30, create, top, bottom, destroy };
