// SPDX-License-Identifier: GPL-2.0
/*
 * 8-bit title screen across both Pocket Duo screens: 240x135 on top, 160x120
 * below, both scaled by exactly 8. Everything is an index into one small
 * palette; the water is the top picture mirrored through a second, darker
 * palette. No blending, no dithering, motion in coarse steps.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "scene.h"
#include "update.h"

#define TW 240
#define TH 135
#define BW 160
#define BH 120
#define Z 8
#define LY 33                   /* letter top */
#define NL 7
#define SUN_R 27

enum { BLACK, PLUM, WINE, RUST, SUN, SUNHI, ROCKD, ROCKM, ROCKL, LIT, RED, PINK, DRED, WHITE, GREY, DGREY,
       W_PLUM, W_WINE, W_SUN, W_ROCK, W_RED, W_NIX, NCOL };

static const uint32_t pal[NCOL] = {
    0x000000, 0x2c0050, 0x6c0060, 0xa81000, 0xfca044, 0xfce0a8, 0x180048, 0x3c18a0, 0x6844fc, 0xf87858,
    0xf83800, 0xfcb890, 0x881400, 0xfcfcfc, 0xbcbcbc, 0x585858,
    0x140030, 0x400048, 0xc86020, 0x240c70, 0xa01c10, 0x9890c0 };

/* What each colour turns into in the water */
static const uint8_t wet[NCOL] = { BLACK, W_PLUM, W_WINE, W_WINE, W_SUN, W_SUN, BLACK, ROCKD, W_ROCK, W_WINE,
    W_RED, W_RED, W_WINE, W_NIX, W_NIX, W_ROCK, W_PLUM, W_WINE, W_SUN, W_ROCK, W_RED, W_NIX };

struct Scene {
    uint8_t rock[TW * TH], art[TW * TH], bot[BW * BH];  /* rock: 255 = see-through */
    int lx[NL], first;
    int stopx[16], stopy[16], stops;        /* column tops to hop along */
    Hopper hop;
};

/* 9 x 11 cells, each 2 x 2 pixels */
static const char *const glyphs[NL][11] = {
    { "########.", "#########", "###...###", "###...###", "###..####", "########.", "#######..", "###.###..", "###..###.", "###...###", "###...###" },
    { ".#######.", "#########", "###...###", "###...###", "###...###", "###...###", "###...###", "###...###", "###...###", "#########", ".#######." },
    { ".#######.", "#########", "###...###", "###......", "###......", "###......", "###......", "###......", "###...###", "#########", ".#######." },
    { "###...###", "###..####", "###.####.", "#######..", "######...", "#####....", "######...", "#######..", "###.####.", "###..####", "###...###" },
    { "###...###", "####..###", "####..###", "#####.###", "#####.###", "#########", "###.#####", "###.#####", "###..####", "###..####", "###...###" },
    { "###", "###", "###", "###", "###", "###", "###", "###", "###", "###", "###" },
    { "###...###", "###...###", "####.####", ".#######.", "..#####..", "...###...", "..#####..", ".#######.", "####.####", "###...###", "###...###" },
};

static uint32_t rng;
static int rnd(int n)
{
    rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5;
    return (rng >> 8) % n;
}

static void make_rocks(Scene *s)
{
    memset(s->rock, 255, sizeof(s->rock));
    for (int row = 0; row < 2; row++)
        for (int i = 0; i < TW / 10 + 1; i++) {
            int x0 = i * 10 - row * 5, off = abs(x0 + 5 - TW / 2);
            if (off < 34 && !row) continue;
            int h = row ? 4 + off * off / 330 : 10 + off * off / 235;
            h = (h + rnd(3 + off / 9)) / 3 * 3 + 2;
            if (row && i % 2 == 1 && s->stops < 16) {
                s->stopx[s->stops] = x0 + 5;
                s->stopy[s->stops++] = TH - h;
            }
            int left = x0 + 5 < TW / 2;             /* sun is to the right */
            for (int y = TH - h; y < TH; y++)
                for (int x = 0; x < 10; x++) {
                    int X = x0 + x, d = y - (TH - h);
                    if (X < 0 || X >= TW) continue;
                    if (d == 0 && (x < 2 || x > 7)) continue;
                    int in = left ? 9 - x : x, c;
                    if (d < 3) c = d == 2 && (x < 2 || x > 7) ? ROCKD : off < 84 ? LIT : ROCKL;
                    else if (in == 9) c = BLACK;
                    else if (in < 2) c = off < 84 && d < 12 ? RUST : row ? ROCKM : ROCKD;
                    else if (in < 7) c = row ? ROCKD : BLACK;
                    else c = BLACK;
                    /* joints in the stone */
                    if (d > 4 && in >= 2 && in < 7 && (d + i * 5) % 11 == 0) c = row ? ROCKM : ROCKD;
                    s->rock[y * TW + X] = c;
                }
        }
}

/* ---- frame: everything moves on a 15 Hz tick ---- */

static int tick(float t) { return (int)(t * 15 + 0.01f); }
static int logo_tick(const Clock *c) { return c->logo < 0 ? -1000 : tick(c->logo); }

static int land(int i) { return 14 + i * 3; }

static void draw_top(Scene *s, int f, int lf, int gf)
{
    int rise = f * 3 < SUN_R ? SUN_R - f * 3 : 0;       /* sunrise */

    for (int y = 0; y < TH; y++) {
        int up = TH - y + rise, c = up < 14 ? RUST : up < 28 ? WINE : up < 46 ? PLUM : BLACK;
        /* one broken line where two flat colours meet */
        int seam = up == 14 ? WINE : up == 28 ? PLUM : up == 46 ? BLACK : c;
        for (int x = 0; x < TW; x++) s->art[y * TW + x] = x & 2 ? seam : c;
    }
    rng = 0x3d1f5;
    for (int i = 0; i < 44; i++) {
        int x = rnd(TW), y = rnd(80), p = rnd(24);
        if ((f + p) % 24 > 2) s->art[y * TW + x] = i % 3 ? DGREY : i % 2 ? GREY : WHITE;
    }
    for (int y = TH - SUN_R + rise; y < TH; y++)
        for (int x = -SUN_R; x < SUN_R; x++) {
            int v = 2 * (TH + rise - y) - 1, u = 2 * x + 1;
            if (u * u + v * v < 4 * SUN_R * SUN_R) s->art[y * TW + TW / 2 + x] = v > 30 ? SUNHI : SUN;
        }
    for (int i = 0; i < TW * TH; i++)
        if (s->rock[i] != 255) s->art[i] = f < 3 ? BLACK : s->rock[i];

    /* once all letters stand, colours run through the word and settle */
    static const uint8_t run[] = { RED, LIT, SUN, SUNHI, WHITE, SUNHI, SUN, LIT };
    for (int i = 0; i < NL; i++) {
        int d = land(i) - lf, w = (int)strlen(glyphs[i][0]) * 2, white = i > 3;
        int oy = LY - (d > 0 ? d * 14 : d == -1 ? 2 : 0);
        int face = white ? WHITE : RED, hi = white ? WHITE : PINK, lo = white ? GREY : DRED;
        int cyc = gf - 38 - i;
        if (d == 0) face = hi = white ? GREY : WHITE;
        if (cyc >= 0 && cyc < 8) face = hi = run[(cyc + i) & 7];
        for (int pass = 0; pass < 2; pass++)            /* shadow, then face */
            for (int v = 0; v < 22; v++)
                for (int u = 0; u < w; u++) {
                    const char *const *g = glyphs[i];
                    if (g[v / 2][u / 2] != '#') continue;
                    int y = oy + v + (pass ? 0 : 2), x = s->lx[i] + u + (pass ? 0 : 1);
                    if (y < 0 || y >= TH) continue;
                    int top = v == 0 || g[(v - 1) / 2][u / 2] != '#';
                    int bottom = v == 21 || g[(v + 1) / 2][u / 2] != '#';
                    s->art[y * TW + x] = !pass ? (white ? DGREY : DRED) : top ? hi : bottom ? lo : face;
                }
    }
}

/* Pebble, who crosses the rocks while the system loads */
static const char *const pebble[] = {
    "...ggggg...", "..gwwgggg..", ".gwwgggggd.", ".gwggkggkd.", ".ggggkggkd.", ".ggggggggd.",
    ".gggggggdd.", "..gggggdd..", "...ddddd...", "..rr..rr...", "..rrr.rrr..",
};
static const char *const leap[] = { ".rr....rr..", "rr......rr." };

static void draw_pebble(Scene *s, const Clock *c)
{
    float f = hop(&s->hop, c, s->stops, 0.4f, 60 / 150.0f / 2);
    if (c->load < 0) return;
    int a = s->hop.from, b = s->hop.at, up = f < 1, x = s->stopx[b], y = s->stopy[b];
    float in = (c->logo - SCENE_END) / 0.5f;
    if (up) {
        f = (int)(f * 6) / 6.0f;
        x = s->stopx[a] + (int)((x - s->stopx[a]) * f);
        y = s->stopy[a] + (int)((y - s->stopy[a]) * f - 44 * f * (1 - f));
    } else if (in < 1) {
        y = y * (int)(in * 6) / 6;
        up = 1;
    }
    int blink = (int)(c->t * 7.5f) % 19 == 0;
    for (int v = 0; v < 11; v++)
        for (int u = 0; u < 11; u++) {
            char p = up && v > 8 ? leap[v - 9][u] : pebble[v][u];
            int X = x - 5 + u, Y = y - 10 + v;
            if (p == '.' || X < 0 || X >= TW || Y < 0 || Y >= TH) continue;
            if (p == 'k' && blink && v == 3) p = 'g';
            s->art[Y * TW + X] = p == 'g' ? GREY : p == 'w' ? WHITE : p == 'd' ? DGREY : p == 'r' ? RED : BLACK;
        }
}

static const char font_set[] = "FIRSTAMNUEPLW-ODG.";
static const uint8_t font[][7] = {
    { 31,16,16,30,16,16,16 }, { 14,4,4,4,4,4,14 }, { 30,17,17,30,20,18,17 }, { 15,16,16,14,1,1,30 },
    { 31,4,4,4,4,4,4 }, { 14,17,17,31,17,17,17 }, { 17,27,21,21,17,17,17 }, { 17,25,21,19,17,17,17 },
    { 17,17,17,17,17,17,14 }, { 31,16,16,30,16,16,31 }, { 30,17,17,30,16,16,16 }, { 16,16,16,16,16,16,31 },
    { 17,17,17,21,21,27,17 }, { 0,0,0,14,0,0,0 },
    { 14,17,17,17,17,17,14 }, { 30,17,17,17,17,17,30 }, { 15,16,16,19,17,17,15 }, { 0,0,0,0,0,12,12 },
};

/* ---- update screen: one black box, everything in whole tiles ---- */

typedef struct { uint8_t *px; int c; } Ink;
static void dot(void *ctx, int x, int y)
{
    const Ink *k = ctx;
    if (x >= 0 && x < BW && y >= 0 && y < BH) k->px[y * BW + x] = k->c;
}

/* Breaks into two lines where one is too long for this few pixels */
static void centred(Scene *s, const char *t, int y, int zoom, int c)
{
    char b[64];
    snprintf(b, sizeof(b), "%s", t);
    if (dots_width(b, zoom) > BW - 18) {
        char *cut = b + strlen(b) / 2 + 3;
        while (cut > b && *cut != ' ') cut--;
        if (cut > b) {
            *cut = 0;
            centred(s, cut + 1, y + 9 * zoom, zoom, c);
        }
    }
    dots_text(b, (BW - dots_width(b, zoom)) / 2, y, zoom, dot, &(Ink){ s->bot, c });
}

static void draw_update(Scene *s, const Update *u, int f)
{
    enum { X0 = 4, X1 = BW - 4, Y0 = 6, Y1 = BH - 6, CELLS = 16 };
    char b[64];
    if (f < 8) return;
    for (int y = Y0; y < Y1; y++)
        for (int x = X0; x < X1; x++) {
            int d = x - X0 < X1 - 1 - x ? x - X0 : X1 - 1 - x, h = y - Y0 < Y1 - 1 - y ? y - Y0 : Y1 - 1 - y;
            int m = d < h ? d : h;
            if (d + h) s->bot[y * BW + x] = m == 1 ? WHITE : BLACK;
        }
    if (u->state == UP_FAIL) {
        centred(s, u->head, 18, 1, RED);
        centred(s, u->what, 38, 1, WHITE);
        centred(s, u->foot, 64, 1, GREY);
        centred(s, u->info, 89, 1, SUN);
        return;
    }
    centred(s, u->head, 13, 1, SUN);
    snprintf(b, sizeof(b), "%d%%", (int)(u->pct * 100 + 0.01f));
    centred(s, b, 25, 3, WHITE);
    int on = (int)(u->pct * CELLS + 0.01f), bx = (BW - CELLS * 8) / 2 + 1;
    for (int i = 0; i < CELLS; i++) {
        int lit = i < on || (i == on && u->state == UP_RUN && f / 5 & 1);
        for (int y = 0; y < 7; y++)
            for (int x = 0; x < 6; x++)
                s->bot[(52 + y) * BW + bx + i * 8 + x] = !lit ? W_PLUM : y < 2 ? PINK : y > 5 ? DRED : RED;
    }
    centred(s, u->what, 65, 1, WHITE);
    centred(s, u->info, 77, 1, GREY);
    centred(s, u->foot, 92, 1, f / 10 & 1 ? SUN : LIT);
}

static void draw_bottom(Scene *s, const Clock *c, int f)
{
    int lf = logo_tick(c), rough = lf >= land(0) && lf < land(NL - 1) + 5 ? 2 : 1;

    for (int y = 0; y < BH; y++) {
        /* rows slide against each other; wider bands towards you */
        static const int8_t step[8] = { 0, 1, 1, 0, 0, -1, -1, 0 };
        int band = y < 24 ? y / 2 : y < 60 ? 12 + (y - 24) / 3 : 24 + (y - 60) / 4;
        int dx = step[(band * 3 + f / 2) & 7] * rough, dark = (band + f / 6) % 5 == 0 && y < 74;
        for (int x = 0; x < BW; x++) {
            int p = wet[s->art[(TH - 1 - y) * TW + x + (TW - BW) / 2 + dx]];
            if (dark && p != W_SUN) p = p == W_WINE ? W_PLUM : p == W_PLUM ? BLACK : p;
            else if (dark) p = W_WINE;
            s->bot[y * BW + x] = p;
        }
    }
    rng = 0x9b17;
    for (int i = 0; i < 26; i++) {
        int y = 3 + rnd(68), w = 2 + rnd(3) + y / 12, x = BW / 2 + (rnd(100) - 50) * (24 + y / 2) / 50, p = rnd(12);
        if (f > 8 && (f / 2 + p) % 12 < 5)
            memset(&s->bot[y * BW + x - w / 2], y < 24 ? SUNHI : y < 46 ? SUN : RUST, w);
    }
    if (splash_update) draw_update(s, splash_update, f);
    else if (splash_note) { if (f > 10) centred(s, splash_note, BH - 11, 1, SUN); }
    else if (s->first ? f > 32 : c->load >= 0) {
        static const char *const dots[] = { "LOADING   ", "LOADING.  ", "LOADING.. ", "LOADING..." };
        const char *t = s->first ? "FIRST START - PLEASE WAIT" : dots[(lf - 63) / 6 & 3];
        int x = (BW - (int)strlen(t) * 6) / 2;
        for (const char *q = t; *q; q++, x += 6) {
            const char *p = strchr(font_set, *q);
            for (int v = 0; p && v < 7; v++)
                for (int u = 0; u < 5; u++)
                    if (font[p - font_set][v] >> (4 - u) & 1) s->bot[(BH - 11 + v) * BW + x + u] = WHITE;
        }
    }
}

static Scene *create(int first_boot)
{
    Scene *s = calloc(1, sizeof(*s));
    int x = 0;
    if (!s) return NULL;
    s->first = first_boot;
    rng = 0x1d872b41;
    make_rocks(s);
    for (int i = 0; i < NL; i++) x += (int)strlen(glyphs[i][0]) * 2 + 3;
    x = (TW - x + 3) / 2;
    for (int i = 0; i < NL; i++) {
        s->lx[i] = x;
        x += (int)strlen(glyphs[i][0]) * 2 + 3;
    }
    return s;
}

static void destroy(Scene *s) { free(s); }


/* Last line of every pixel row a little darker, like a tube */
static uint32_t dim(uint32_t c) { return c - (c >> 2 & 0x3f3f3f); }

static void top(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    /* the colours run again on the first beat of the tune */
    int lf = logo_tick(c);
    draw_top(s, tick(c->t), lf, c->cue >= 0 ? 38 + tick(c->cue) : lf);
    draw_pebble(s, c);
    /* turned 270 degrees, as "rotation = <270>" in the Duo's device tree */
    for (int ax = 0; ax < TW; ax++) {
        uint8_t *line = dst + (size_t)(TW - 1 - ax) * Z * stride;
        uint32_t *o = (uint32_t *)line;
        for (int y = 0; y < TH; y++) {
            uint32_t p = pal[s->art[y * TW + ax]];
            for (int i = 0; i < Z - 1; i++) *o++ = p;
            *o++ = dim(p);
        }
        for (int i = 1; i < Z; i++) memcpy(line + i * stride, line, TH * Z * 4);
    }
}

static void bottom(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    draw_bottom(s, c, tick(c->t));
    for (int y = 0; y < BH * Z; y++) {
        uint32_t *o = (uint32_t *)(dst + (size_t)y * stride);
        const uint8_t *a = s->bot + y / Z * BW;
        for (int x = 0; x < BW; x++) {
            uint32_t p = pal[a[x]];
            if (y % Z == Z - 1) p = dim(p);
            for (int i = 0; i < Z; i++) *o++ = p;
        }
    }
}

const Style style_8bit = { "8bit", 15, create, top, bottom, destroy };
