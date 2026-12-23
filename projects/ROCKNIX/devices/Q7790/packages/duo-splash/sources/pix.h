/* SPDX-License-Identifier: GPL-2.0 */
/* What the pixel scenes share: 480x270 above, 320x240 below, both times 4 */
#ifndef PIX_H
#define PIX_H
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
#define NL 7
#define FN static __attribute__((unused))
#define LEN(a) ((int)(sizeof(a) / sizeof(*(a))))

typedef struct { uint32_t *px; int w, h; } Pic;
typedef struct { int w, h; short x[NL]; uint8_t lw[NL]; const unsigned long long *rows; } Word;

static const uint8_t bayer[4][4] = { { 0, 8, 2, 10 }, { 12, 4, 14, 6 }, { 3, 11, 1, 9 }, { 15, 7, 13, 5 } };

FN uint32_t hash(int x, int y)
{
    uint32_t h = (uint32_t)x * 374761393u + (uint32_t)y * 668265263u;
    h = (h ^ (h >> 13)) * 1274126177u;
    return h ^ (h >> 16);
}
FN int rnd(int x, int y, int n) { return (int)(hash(x, y) % (uint32_t)n); }

/* Smooth noise, 0..1 */
FN float mist(float x, float y)
{
    int i = (int)floorf(x), j = (int)floorf(y);
    float u = x - i, v = y - j;
    u = u * u * (3 - 2 * u); v = v * v * (3 - 2 * v);
#define H(a, b) ((hash(a, b) & 255) / 255.0f)
    return (H(i, j) * (1 - u) + H(i + 1, j) * u) * (1 - v) + (H(i, j + 1) * (1 - u) + H(i + 1, j + 1) * u) * v;
#undef H
}

/* k of 256; more than 256 brightens */
FN uint32_t scale(uint32_t c, int k)
{
    uint32_t o = 0;
    for (int i = 0; i < 24; i += 8) { int v = (int)(c >> i & 255) * k >> 8; o |= (uint32_t)(v > 255 ? 255 : v < 0 ? 0 : v) << i; }
    return o;
}
FN uint32_t mix(uint32_t a, uint32_t b, int k)      /* k of 16 */
{
    uint32_t o = 0;
    k = k < 0 ? 0 : k > 16 ? 16 : k;
    for (int i = 0; i < 24; i += 8) o |= ((a >> i & 255) * (uint32_t)(16 - k) + (b >> i & 255) * (uint32_t)k) / 16 << i;
    return o;
}
/* 16 steps of v per colour, dithered in between */
FN uint32_t ramp(const uint32_t *p, int n, int v, int x, int y)
{
    int i = (v + bayer[y & 3][x & 3]) >> 4;
    return p[i < 0 ? 0 : i >= n ? n - 1 : i];
}

FN void dab(const Pic *p, int x, int y, uint32_t c) { if (x >= 0 && y >= 0 && x < p->w && y < p->h) p->px[y * p->w + x] = c; }
FN void blend(const Pic *p, int x, int y, uint32_t c, int k)
{
    if (x >= 0 && y >= 0 && x < p->w && y < p->h) p->px[y * p->w + x] = mix(p->px[y * p->w + x], c, k);
}
FN void box(const Pic *p, int x0, int y0, int x1, int y1, uint32_t c) { for (int y = y0; y < y1; y++) for (int x = x0; x < x1; x++) dab(p, x, y, c); }
FN void line(const Pic *p, float x0, float y0, float x1, float y1, int w, uint32_t c)
{
    float d = fmaxf(fabsf(x1 - x0), fabsf(y1 - y0));
    int n = (int)d + 1;
    for (int i = 0; i <= n; i++) {
        int x = (int)floorf(x0 + (x1 - x0) * i / n + 0.5f), y = (int)floorf(y0 + (y1 - y0) * i / n + 0.5f);
        for (int v = 0; v < w; v++) for (int u = 0; u < w; u++) dab(p, x + u - w / 2, y + v - w / 2, c);
    }
}
FN void disc(const Pic *p, int cx, int cy, int r, uint32_t c) { for (int y = -r; y <= r; y++) for (int x = -r; x <= r; x++) if (x * x + y * y <= r * r + r / 2) dab(p, cx + x, cy + y, c); }
/* A soft light, dithered */
FN void glow(const Pic *p, int cx, int cy, int rx, int ry, uint32_t c, int k)
{
    for (int y = -ry; y <= ry; y++) for (int x = -rx; x <= rx; x++) {
        float d = 1 - sqrtf((float)(x * x) / (rx * rx) + (float)(y * y) / (ry * ry));
        if (d > 0) blend(p, cx + x, cy + y, c, (int)(d * d * k + bayer[(cy + y) & 3][(cx + x) & 3] / 16.0f));
    }
}

/* A filled shape, shaded along vx, vy (per pixel, 16 a colour) from its first
 * point; mir != 0 mirrors it around that x. edge: outline colour or 0 */
typedef short Pt[2];
FN void poly(const Pic *p, const Pt *q, int n, int ox, int oy, int mir, const uint32_t *pal, int np, int v0, float vx, float vy, uint32_t edge)
{
    int y0 = 9999, y1 = -9999;
#define PX(i) (mir ? 2 * mir - (q[i][0] + ox) : q[i][0] + ox)
#define PY(i) (q[i][1] + oy)
    for (int i = 0; i < n; i++) { if (PY(i) < y0) y0 = PY(i); if (PY(i) > y1) y1 = PY(i); }
    for (int y = y0 < 0 ? 0 : y0; y <= y1 && y < p->h; y++) {
        float xs[24]; int k = 0;
        for (int i = 0; i < n && k < 23; i++) {
            int j = (i + 1) % n; float a = PY(i), b = PY(j), t = y + 0.5f;
            if ((a <= t) != (b <= t)) xs[k++] = PX(i) + (t - a) / (b - a) * (PX(j) - PX(i));
        }
        for (int a = 1; a < k; a++) for (int b = a; b > 0 && xs[b] < xs[b - 1]; b--) { float t = xs[b]; xs[b] = xs[b - 1]; xs[b - 1] = t; }
        for (int a = 0; a + 1 < k; a += 2)
            for (int x = (int)ceilf(xs[a] - 0.5f); x < (int)ceilf(xs[a + 1] - 0.5f); x++)
                dab(p, x, y, ramp(pal, np, v0 + (int)((x - PX(0)) * vx + (y - PY(0)) * vy), x, y));
    }
    if (edge) for (int i = 0; i < n; i++) line(p, PX(i), PY(i), PX((i + 1) % n), PY((i + 1) % n), 1, edge);
#undef PX
#undef PY
}

FN int ink(const Word *w, int i, int x, int y) { return x >= 0 && x < w->lw[i] && y >= 0 && y < w->h && (w->rows[i * w->h + y] >> x & 1); }
/* Is there ink within r (up to 4) pixels? Worked out once; a scene has one word. */
FN int near_ink(const Word *w, int i, int x, int y, int r)
{
    enum { E = 8, MW = 64 + 2 * E, MH = 84 + 2 * E };
    static uint8_t far[NL][MH][MW], ready;
    if (!ready) {
        for (int n = 0; n < NL; n++) for (int b = 0; b < MH; b++) for (int a = 0; a < MW; a++) {
            int best = 9;
            for (int v = -4; v <= 4; v++) for (int u = -4; u <= 4; u++) for (int q = 1; q < 5 && q < best; q++)
                if (u * u + v * v <= q * q + 1 && ink(w, n, a - E + u, b - E + v)) best = q;
            far[n][b][a] = (uint8_t)best;
        }
        ready = 1;
    }
    x += E; y += E;
    return x >= 0 && y >= 0 && x < MW && y < MH && far[i][y][x] <= r;
}

/* The frame each letter arrives, with its note, and the last chord */
FN int land(int i) { return 50 + i * 9; }
#define CHORD 132
FN int frame(float t) { return (int)(t * 60 + 0.01f); }
FN int logo_frame(const Clock *c) { return c->logo < 0 ? -1000 : frame(c->logo); }
FN void fade_in(const Pic *p, float t)
{
    int k = frame(t) / 5 * 36;
    if (k < 256) for (int i = 0; i < p->w * p->h; i++) p->px[i] = scale(p->px[i], k);
}
/* A four-pointed star, r pixels long */
FN void star(const Pic *p, int x, int y, int r, uint32_t c, uint32_t mid)
{
    for (int d = -r; d <= r; d++) { dab(p, x + d, y, c); dab(p, x, y + d, c); }
    if (r > 3) for (int d = -1; d <= 1; d += 2) { dab(p, x + d, y + d, c); dab(p, x + d, y - d, c); }
    dab(p, x, y, mid);
}

/* Pebble, 16 x 14; b and B are the two colours of the scarf */
FN void pebble(const Pic *p, int x, int y, int front, int step, int blink, uint32_t b, uint32_t B)
{
    static const char *const body[2][12] = { {
        "....ooooooo.....", "..oohhhhhhmoo...", ".ohhhhhmmmmmdo..", ".ohhmmmmmmmmdo..", "ohhmmmmmmmmmmdo.", "ohmmmmmmmmmmmdo.",
        "ohmmmmmmmmmmmdo.", "ommmmmmmmmmmddo.", "obbbbbbbbbbbbbo.", ".obbbBbbbbbBbo..", ".oodbBmmmmmddo..", "...ooodddddoo...",
    }, {
        "....ooooooo.....", "..oohhhhhhmoo...", ".ohhhhhmmmmmdo..", ".ohhmmmmmmmmdo..", "ohhmwwmmmwwmmdo.", "ohmmwkmmmkwmmdo.",
        "ohmmwkmmmkwmmdo.", "ommmmmkkkmmmddo.", "obbbbbbbbbbbbbo.", ".obbbbbbbbBbbo..", ".oodmmmmmmBbdo..", "...ooodddddoo...",
    } };
    static const char *const feet[] = { "....rro..rro....", "....rrro.rro....", "....ooo..rro....", ".........rro....", "....rro..ooo....", "....rro........." };
    for (int v = 0; v < 14; v++) for (int u = 0; u < 16; u++) {
        char c = v < 12 ? body[front][v][u] : feet[step * 2 + v - 12][u];
        if (blink && v > 3 && v < 7 && (c == 'w' || c == 'k')) c = v == 6 ? 'k' : 'm';
        if (c != '.') dab(p, x - 8 + u, y - 13 + v, c == 'h' ? 0xfff0dc : c == 'm' ? 0xbdb2b8 : c == 'd' ? 0x7c6f80 : c == 'w' ? 0xffffff : c == 'r' ? 0xc8442e : c == 'b' ? b : c == 'B' ? B : 0x1a1428);
    }
}
FN int blinks(float t) { return (int)(t * 10) % 31 == 0; }

/* ---- text ---- */

typedef struct { const Pic *p; uint32_t c; } Ink;
FN void ink_dot(void *ctx, int x, int y) { const Ink *k = ctx; dab(k->p, x, y, k->c); }
FN void centred(const Pic *p, const char *t, int y, int zoom, uint32_t c, uint32_t under)
{
    int x = (p->w - dots_width(t, zoom)) / 2;
    if (under) dots_text(t, x + 1, y + 1, zoom, ink_dot, &(Ink){ p, under });
    dots_text(t, x, y, zoom, ink_dot, &(Ink){ p, c });
}

/* The words of the update screen, for a panel the style has drawn already */
typedef struct { uint32_t text, soft, warn, under, frame, empty, bar[4]; } Tones;
#define PANEL_X 24
#define PANEL_Y 28
FN void update_words(const Pic *p, const Update *u, float t, const Tones *k)
{
    enum { CELLS = 28 };
    char b[64];
    if (u->state == UP_FAIL) {
        centred(p, u->head, 52, 2, k->warn, k->under);
        centred(p, u->what, 96, 1, k->text, k->under);
        centred(p, u->foot, 122, 1, k->text, k->under);
        centred(p, u->info, 184, 1, k->soft, k->under);
        return;
    }
    centred(p, u->head, 44, 1, k->soft, k->under);
    snprintf(b, sizeof(b), "%d%%", (int)(u->pct * 100 + 0.01f));
    centred(p, b, 60, 5, k->text, k->under);
    int bx = (BW - CELLS * 8) / 2, by = 108, on = (int)(u->pct * CELLS + 0.01f);
    box(p, bx - 2, by - 2, bx + CELLS * 8 + 1, by + 12, k->frame);
    box(p, bx - 1, by - 1, bx + CELLS * 8, by + 11, k->empty);
    for (int i = 0; i < CELLS; i++) {
        if (i >= on && !(i == on && u->state == UP_RUN && (int)(t * 3) & 1)) continue;
        for (int y = 0; y < 10; y++) for (int x = 0; x < 7; x++) dab(p, bx + i * 8 + x, by + y, ramp(k->bar, 4, 56 - y * 5, x, y));
    }
    centred(p, u->what, 134, 1, k->text, k->under);
    if (u->state == UP_RUN) {
        snprintf(b, sizeof(b), "STEP %d OF %d", u->step, UP_STEPS);
        centred(p, b, 150, 1, k->soft, k->under);
    }
    centred(p, u->info, 166, 1, k->soft, k->under);
    centred(p, u->foot, 190, 1, (int)(t * 1.5f) & 1 ? k->warn : k->text, k->under);
}
/* The panel itself opens from the middle; returns 1 once it is all there */
FN int update_panel(const Pic *p, float t, uint32_t fill, int see, uint32_t edge, uint32_t edge2)
{
    int half = (int)((t - 0.5f) * 200);
    if (half <= 0) return 0;
    if (half > 90) half = 90;
    for (int y = 122 - half; y < 122 + half; y++) for (int x = PANEL_X; x < BW - PANEL_X; x++) {
        int ex = x - PANEL_X, ey = y - 122 + half, e;
        if (BW - PANEL_X - 1 - x < ex) ex = BW - PANEL_X - 1 - x;
        if (121 + half - y < ey) ey = 121 + half - y;
        e = ex < ey ? ex : ey;
        if (ex + ey < 3) continue;
        if (e < 1 || ex + ey == 3) dab(p, x, y, edge2);
        else if (e < 3) dab(p, x, y, edge);
        else if (e == 3) dab(p, x, y, edge2);
        else blend(p, x, y, fill, see);
    }
    return half == 90;
}
/* The line for a first start or a finished update */
FN void note(const Pic *p, int first, float t, uint32_t fill, uint32_t edge, uint32_t text)
{
    if (t < 1 || (!first && !splash_note)) return;
    const char *s = splash_note ? splash_note : "First start, this takes a minute";
    int w = dots_width(s, 1) / 2 + 9;
    box(p, BW / 2 - w, BH - 27, BW / 2 + w, BH - 9, edge);
    box(p, BW / 2 - w + 1, BH - 26, BW / 2 + w - 1, BH - 10, fill);
    centred(p, s, BH - 21, 1, text, 0);
}

/* ---- to the panels ---- */

/* turned 270 degrees, as "rotation = <270>" in the Duo's device tree */
FN void put_top(const uint32_t *art, uint8_t *dst, uint32_t stride)
{
    for (int ax = 0; ax < TW; ax++) {
        uint8_t *l = dst + (size_t)(TW - 1 - ax) * Z * stride;
        uint32_t *o = (uint32_t *)l;
        for (int y = 0; y < TH; y++) for (int i = 0; i < Z; i++) *o++ = art[y * TW + ax];
        for (int i = 1; i < Z; i++) memcpy(l + i * stride, l, TH * Z * 4);
    }
}
FN void put_bottom(const uint32_t *art, uint8_t *dst, uint32_t stride)
{
    for (int y = 0; y < BH; y++) {
        uint8_t *l = dst + (size_t)y * Z * stride;
        uint32_t *o = (uint32_t *)l;
        for (int x = 0; x < BW; x++) for (int i = 0; i < Z; i++) *o++ = art[y * BW + x];
        for (int i = 1; i < Z; i++) memcpy(l + i * stride, l, BW * Z * 4);
    }
}
#endif
