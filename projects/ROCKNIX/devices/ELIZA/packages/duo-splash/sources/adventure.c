// SPDX-License-Identifier: GPL-2.0
/*
 * The opening of a 16-bit adventure that never was. On top, a wide valley with
 * an old tower and a waterfall; the water falls on through the hinge into a
 * pool on the bottom screen, which is the same place seen from above, the way
 * the game itself would show it. Pebble comes up the path to have a look.
 *
 * Real pixels: 480x270 above, 320x240 below, both times 4.
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "scene.h"
#include "update.h"
#include "story.h"

#define TW 480
#define TH 270
#define BW 320
#define BH 240
#define Z 4
#define NL 7
#define LX ((TW - STORY_W) / 2)
#define LY 40
#define FALL_W 60               /* the waterfall */
#define LIP 188                 /* where it goes over the edge on top */
#define WALL 58                 /* foot of the cliff on the bottom screen */
#define POOL_X 160
#define POOL_Y 104

struct Scene {
    uint32_t sky[TW * TH], land[TW * TH], ground[BW * BH];  /* land: 0 = sky */
    uint8_t water[BW * BH];     /* 0 none, else distance to the shore + 1 */
    uint32_t art[TW * TH], bot[BW * BH];
    int first;
};

static const uint8_t bayer[4][4] = { { 0, 8, 2, 10 }, { 12, 4, 14, 6 }, { 3, 11, 1, 9 }, { 15, 7, 13, 5 } };

static uint32_t rng;
static int rnd(int n)
{
    rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5;
    return (int)((rng >> 8) % (uint32_t)n);
}

static uint32_t hash(int x, int y)
{
    uint32_t h = (uint32_t)x * 374761393u + (uint32_t)y * 668265263u;
    h = (h ^ (h >> 13)) * 1274126177u;
    return h ^ (h >> 16);
}

static uint32_t scale(uint32_t c, int k)
{
    return ((c >> 16 & 255) * k >> 8) << 16 | ((c >> 8 & 255) * k >> 8) << 8 | ((c & 255) * k >> 8);
}

static uint32_t ramp(const uint32_t *p, int n, int v, int x, int y)
{
    int i = (v + bayer[y & 3][x & 3]) >> 4;
    return p[i < 0 ? 0 : i >= n ? n - 1 : i];
}

/* ---- colours, dark to light ---- */

static const uint32_t c_sky[] = { 0x17406f, 0x1f5a8c, 0x2f7ba6, 0x4f9dba, 0x84c0c6, 0xbfdcc8, 0xf0ecc6 };
static const uint32_t c_leaf[] = { 0x0c2b2c, 0x144238, 0x1f5f3c, 0x37823f, 0x63a644, 0xa3cc58 };
static const uint32_t c_rock[] = { 0x1f2338, 0x343a50, 0x525867, 0x787c80, 0xa19f94, 0xcdc6ac };
static const uint32_t c_wet[] = { 0x1b4f86, 0x2a78ae, 0x4aa5cb, 0x8dd3df, 0xd9f5ee, 0xffffff };
static const uint32_t c_path[] = { 0x7a5a3c, 0xa98352, 0xcfae72, 0xe6cd92 };
static const uint32_t c_gold[] = { 0x7a3410, 0xb55e14, 0xe59424, 0xffc944, 0xfff08e, 0xffffe0 };

/* ---- the valley ---- */

typedef struct { uint32_t *px; int w, h; } Pic;

static void dab(const Pic *p, int x, int y, uint32_t c) { if (x >= 0 && y >= 0 && x < p->w && y < p->h) p->px[y * p->w + x] = c; }

/* A round clump of leaves, lit from the upper left */
static void clump(const Pic *p, int cx, int cy, int r, int lift, int outline)
{
    for (int y = -r; y <= r; y++)
        for (int x = -r; x <= r; x++) {
            int d = x * x + y * y, wob = (int)(hash(cx + x / 3, cy + y / 3) % (unsigned)(r * 2 + 1));
            if (d + wob > r * r) continue;
            int v = 40 - (x + 2 * y) * 26 / r + lift + (int)(hash(cx + x / 2, cy * 3 + y / 2) & 15) - 7;
            uint32_t c = ramp(c_leaf, 6, v, cx + x, cy + y);
            if (outline && d + wob > (r - 1) * (r - 1) - 2 && x + 2 * y > -r / 2) c = c_leaf[0];
            dab(p, cx + x, cy + y, c);
        }
}

static void make_valley(Scene *s)
{
    Pic a = { s->sky, TW, TH }, l = { s->land, TW, TH };

    for (int y = 0; y < TH; y++)
        for (int x = 0; x < TW; x++)
            s->sky[y * TW + x] = ramp(c_sky, 7, y * 16 * 7 / 190, x, y);

    /* two ranges of mountains in the haze */
    for (int m = 0; m < 2; m++)
        for (int x = 0; x < TW; x++) {
            float f = x * (m ? 0.031f : 0.021f) + m * 2;
            float h = 0;
            for (int o = 0; o < 4; o++) h += (fabsf(fmodf(f * (1 << o) + o * 0.37f, 2) - 1) - 0.5f) / (1 << o);
            int yt = (int)((m ? 158 : 138) - 34 * h);
            for (int y = yt; y < 215; y++) {
                int snow = !m && y < yt + 5 + (int)(hash(x / 2, 3) % 5) && yt < 130;
                static const uint32_t far[2][3] = { { 0x5d93ae, 0x78abb8, 0x98c3c0 }, { 0x3c7488, 0x4f8b8c, 0x74aa92 } };
                float fold = fabsf(fmodf((x + (y - yt) * 0.8f) * 0.09f, 2) - 1);
                dab(&a, x, y, snow ? 0xe4f1e0 : ramp(far[m], 3, (int)((y - yt) * 0.5f + fold * 12), x, y));
            }
        }
    /* woods, rank behind rank */
    rng = 0x51a7;
    for (int r = 0; r < 3; r++)
        for (int x = -6; x < TW + 6; x += 5 + rnd(4)) {
            int off = abs(x - TW / 2), y = 186 + r * 7 - off * (10 + r * 4) / 240 + rnd(6);
            clump(&l, x, y, 7 + r + rnd(3), -26 + r * 9, 0);
            for (int k = y; k < TH; k++) for (int i = -4; i < 5; i++)
                if (x + i >= 0 && x + i < TW && !s->land[k * TW + x + i]) s->land[k * TW + x + i] = c_leaf[k > y + 20 ? 0 : 1];
        }

    /* the cliffs on either side of the fall, grass on top */
    for (int x = 0; x < TW; x++) {
        int off = abs(x - TW / 2), side = off - FALL_W / 2;
        if (side < 0) continue;
        int edge = LIP - (side < 14 ? 0 : side < 90 ? 7 : side < 168 ? 20 : 38);
        edge += (int)(hash(x / 9, 5) % 3);
        for (int y = edge; y < TH; y++) {
            int d = y - edge, col = x / 7 + (int)(hash(y / 13, 1) & 1), jag = (int)(hash(col, y / 13) & 31);
            int v = 52 + jag - d * 2 / 3 - ((x + (y / 13) * 3) % 7 == 0 ? 22 : 0) - (y % 13 == 0 ? 14 : 0) - (side < 4 ? 20 : 0);
            uint32_t c = ramp(c_rock, 6, v, x, y);
            int moss = 5 + (int)(hash(x / 3, 9) % 6);
            if (d < moss) c = ramp(c_leaf, 6, 76 - d * 6 + (int)(hash(x, y) & 7), x, y);
            else if (d == moss) c = c_leaf[0];
            s->land[y * TW + x] = c;
        }
    }
    /* the river before it falls */
    for (int y = LIP - 7; y < TH; y++)
        for (int x = TW / 2 - FALL_W / 2; x < TW / 2 + FALL_W / 2; x++) s->land[y * TW + x] = c_wet[1];

    /* an old round tower on the left, part of it gone */
    for (int y = 92; y < 171; y++)
        for (int x = 62; x < 98; x++) {
            int e = x < 80 ? x - 62 : 97 - x, gone = 92 + (x > 82 ? (x - 82) * 2 : 0) + (int)(hash(x / 4, 2) % 5);
            int wide = y < 104 ? 0 : 4;
            if (y < gone || e < wide) continue;
            if (y < 98 && (x - 62) / 5 % 2) continue;                   /* battlements */
            int v = 74 - (x - 62) * 2 + (int)(hash((x + (y / 6 & 1) * 5) / 10, y / 6) & 15);
            uint32_t c = ramp(c_rock, 6, v, x, y);
            if (y % 6 == 0 || (x + (y / 6 & 1) * 5) % 10 == 0) c = ramp(c_rock, 6, v - 20, x, y);
            if (e == wide || y == gone || y == 104) c = c_rock[1];
            if (x > 76 && x < 83 && y > 118 && y < 132 && !(y == 119 && (x == 77 || x == 82))) c = y > 129 ? c_rock[2] : 0xffd76a;
            if (hash(x / 2, y / 3) % 11 == 0 && y > 128) c = c_leaf[3];
            dab(&l, x, y, c);
        }
    /* a big old tree on the right */
    for (int y = 104; y < 173; y++)
        for (int x = 418; x < 442; x++) {
            int w = 4 + (y > 160 ? (y - 160) / 3 : 0);
            if (abs(x - 430) <= w) dab(&l, x, y, x < 428 ? 0x8a6238 : x < 432 ? 0x64431f : 0x3f2a1c);
        }
    static const int8_t crown[][3] = { { -26, 8, 17 }, { 26, 8, 17 }, { -14, -10, 18 }, { 14, -10, 18 }, { 0, 12, 18 }, { 0, -20, 16 }, { -34, 18, 11 }, { 34, 18, 11 } };
    for (int i = 0; i < 8; i++) clump(&l, 430 + crown[i][0], 98 + crown[i][1], crown[i][2], 4 - crown[i][1] / 3, 1);
    rng = 0x77;
    for (int i = 0; i < 26; i++) {
        int x = rnd(TW), off = abs(x - TW / 2);
        if (off < 60) continue;
        clump(&l, x, LIP - (off - 30 < 90 ? 8 : off - 30 < 168 ? 21 : 39) + 2, 4 + rnd(4), 6, 1);
    }
}

/* ---- the pool from above ---- */

static float shore(int x, int y)        /* below 0: water */
{
    float dx = (x - POOL_X) / 92.0f, dy = (y - POOL_Y) / 46.0f, a = atan2f(dy, dx);
    return (sqrtf(dx * dx + dy * dy) - 1 - 0.05f * sinf(a * 5 + 1) - 0.03f * sinf(a * 9)) * 50;
}

static void bush(const Pic *g, int x, int y, int r)
{
    for (int v = -r / 2; v <= r / 2; v++)                               /* shadow */
        for (int u = -r; u <= r; u++)
            if (u * u + 4 * v * v < r * r && x + u + 3 >= 0 && x + u + 3 < BW && y + r - 2 + v < BH && y + r - 2 + v >= 0) {
                uint32_t *o = &g->px[(y + r - 2 + v) * BW + x + u + 3];
                *o = scale(*o, 150);
            }
    for (int t = 0; t < 3; t++) for (int u = -1; u < 2; u++) dab(g, x + u, y + r - 1 + t, 0x5a3d22);
    clump(g, x, y, r, 2, 1);
}

static void make_ground(Scene *s)
{
    Pic g = { s->ground, BW, BH };
    for (int y = 0; y < BH; y++)
        for (int x = 0; x < BW; x++) {
            uint32_t h = hash(x / 16, y / 16), c = 0x5fa548;
            int tx = x & 15, ty = y & 15;
            if (h % 3 == 0 && ((ty == 5 && (tx == 4 || tx == 6)) || (ty == 6 && tx == 5) || (ty == 11 && (tx == 10 || tx == 12)) || (ty == 12 && tx == 11))) c = 0x3f8a3f;
            else if (h % 5 == 1 && ty > 2 && ty < 6 && tx > 8 && tx < 12) c = tx == 10 && ty == 4 ? 0xffd84a : (tx == 10) != (ty == 4) ? (h & 64 ? 0xfff6e8 : 0xf27f8c) : c;
            else if ((x / 16 + y / 16) & 1) c = 0x66ad4b;

            /* the path, with a soft edge */
            float px = 160 + 13 * sinf(y / 26.0f + 0.6f), pd = fabsf(x - px) + (hash(x / 2, y / 2) & 3);
            if (y > 128 && pd < 15) c = pd > 13 ? c_path[0] : ramp(c_path + 1, 3, 20 + (int)(hash(x / 3, y / 3) & 15) - 6, x, y);

            float d = shore(x, y);
            if (d < 7 && d >= 0) c = d < 1.5f ? 0x3d3a34 : d < 5 ? ramp(c_path + 1, 3, (int)(d * 7), x, y) : c_path[0];
            s->ground[y * BW + x] = c;
            if (d < 0 && y >= WALL - 2) s->water[y * BW + x] = (uint8_t)(d < -200 ? 201 : 1 - d);
        }

    /* the cliff it comes down; the fall itself is drawn every frame */
    for (int y = 0; y < WALL + 5; y++)
        for (int x = 0; x < BW; x++) {
            int foot = WALL - 5 + (int)(hash(x / 11, 4) % 5);
            if (y > foot + 4) continue;
            if (y > foot) {
                if (!s->water[y * BW + x]) s->ground[y * BW + x] = scale(s->ground[y * BW + x], 160);
                continue;
            }
            int col = x / 9 + (int)(hash(y / 14, 1) & 1), v = 30 + (int)(hash(col, y / 14) & 31) + y / 3;
            if ((x + (y / 14) * 4) % 9 == 0) v -= 22;
            if (y % 14 == 0) v -= 14;
            uint32_t c = ramp(c_rock, 6, v, x, y);
            if (y == foot) c = c_rock[0];
            if (hash(x / 5, y / 9) % 9 == 0 && hash(x, y) % 3) c = c_leaf[2 + (hash(x, y / 2) & 1)];
            s->ground[y * BW + x] = c;
            s->water[y * BW + x] = 0;
        }

    /* broken columns, bushes and stones */
    for (int k = 0; k < 2; k++) {
        int cx = k ? 268 : 52, h = k ? 20 : 34, base = 88;
        for (int y = 0; y < 6; y++) for (int x = -10; x < 14; x++) if ((x - 2) * (x - 2) + (y - 3) * (y - 3) * 12 < 150) {
            uint32_t *o = &s->ground[(base + y) * BW + cx + x]; *o = scale(*o, 150);
        }
        for (int y = base - h; y < base + 3; y++)
            for (int x = -8; x <= 8; x++) {
                int cap = y < base - h + 5 || y > base - 3, r = cap ? 8 : 6;
                if (abs(x) > r || (!cap && !k && y < base - h + 5)) continue;
                int v = 78 - (x + 8) * 4 + (int)(hash(x / 2 + k * 9, y / 4) & 7);
                uint32_t c = ramp(c_rock, 6, v - (!cap && (x & 3) == 0 ? 16 : 0), x + 8, y);
                if (abs(x) == r || y == base + 2 || y == base - h || (cap && y == base - h + 4)) c = c_rock[0];
                if (y == base - h + 1 && abs(x) < r) c = c_rock[5];
                if (hash(x + k * 40, y / 2) % 8 == 0 && y > base - 14) c = c_leaf[3];
                dab(&g, cx + x, y, c);
            }
    }
    static const short bushes[][3] = { { 18, 74, 13 }, { 300, 78, 14 }, { 8, 112, 15 }, { 312, 118, 15 }, { 26, 150, 14 }, { 296, 156, 13 },
        { 8, 186, 15 }, { 40, 196, 13 }, { 312, 192, 15 }, { 280, 204, 13 }, { 14, 226, 15 }, { 72, 226, 14 }, { 246, 230, 13 }, { 304, 232, 15 }, { 106, 240, 12 } };
    for (unsigned i = 0; i < sizeof(bushes) / sizeof(*bushes); i++) bush(&g, bushes[i][0], bushes[i][1], bushes[i][2]);
}

/* ---- things that move ---- */

/* Falling water; y counts on from the top screen to the bottom one */
static uint32_t fall(int x, int y, int f)
{
    int e = x < FALL_W / 2 ? x : FALL_W - 1 - x, run = f * 3;
    int lane = x / 2, speed = 1 + (int)(hash(lane, 7) & 1);
    int v = (int)(hash(lane, (y - run * speed + 9000) / 26) & 63) * 3 / 4 + (int)(hash(x, (y - run * speed + 9000) / 11) & 31) + 4;
    if (e < 3) v = 70 + (int)(hash(x, (y - run + 9000) / 9) & 31);
    return ramp(c_wet, 6, v, x, y);
}

static void cloud(uint32_t *art, const Scene *s, int cx, int cy, int size)
{
    static const int8_t puff[][3] = { { 0, 0, 10 }, { -13, 3, 7 }, { 13, 2, 8 }, { -24, 6, 4 }, { 25, 5, 5 }, { 5, -5, 8 }, { -7, -3, 7 } };
    for (int y = -14; y <= 7; y++)
        for (int x = -32; x <= 32; x++) {
            int in = 0;
            for (int i = 0; i < 7 && !in; i++) {
                int dx = x - puff[i][0], dy = y - puff[i][1];
                in = dx * dx + dy * dy < puff[i][2] * puff[i][2];
            }
            if (!in || y > 5) continue;
            int X = cx + x * size / 8, Y = cy + y * size / 8;
            for (int v = 0; v <= size / 8; v++) for (int u = 0; u <= size / 8; u++)
                if (X + u >= 0 && X + u < TW && Y + v >= 0 && Y + v < TH && !s->land[(Y + v) * TW + X + u])
                    art[(Y + v) * TW + X + u] = y > 3 ? 0xa9d3d6 : y > -1 - x / 8 ? 0xdcefe6 : 0xfffef2;
        }
}

static int land(int i) { return 50 + i * 9; }       /* frame each letter arrives, with its note */

static uint32_t mix(uint32_t a, uint32_t b, int k)  /* k of 16 */
{
    uint32_t o = 0;
    for (int i = 0; i < 24; i += 8) o |= ((a >> i & 255) * (uint32_t)(16 - k) + (b >> i & 255) * (uint32_t)k) / 16 << i;
    return o;
}

static int ink(int i, int x, int y)
{
    return i >= 0 && x >= 0 && x < story_w[i] && y >= 0 && y < STORY_H && (story[i][y] >> x & 1);
}

static void draw_letters(Scene *s, int lf, int gf)
{
    for (int i = 0; i < NL; i++) {
        int age = lf - land(i);
        if (age < -8) continue;
        for (int y = -2; y < STORY_H + 5; y++)
            for (int x = -2; x < story_w[i] + 4; x++) {
                int X = LX + story_x[i] + x, Y = LY + y, in = ink(i, x, y), near = 0;
                uint32_t *o = &s->art[Y * TW + X], c;
                if (age < 0) {                              /* sparks gather first */
                    if (in && (int)(hash(X, Y + lf) & 15) > 6 - age) *o = 0xfffce0;
                    continue;
                }
                if (in) {
                    c = ramp(c_gold + 1, 5, 70 - y * 58 / STORY_H, X, Y);
                    if (y > STORY_H * 5 / 9) c = ramp(c_gold, 4, 6 + (y - STORY_H * 5 / 9) * 40 / (STORY_H * 4 / 9), X, Y);
                    if (!ink(i, x, y - 1) || !ink(i, x - 1, y)) c = c_gold[5];
                    else if (!ink(i, x, y + 1) || !ink(i, x + 1, y)) c = c_gold[0];
                    int g = X - LX + y - ((gf - 132) * 9 + 10);
                    if (gf >= 132 && ((g > -12 && g < 0) || (g > 4 && g < 8))) c = 0xffffff;
                } else {
                    for (int v = -1; v <= 1; v++) for (int u = -1; u <= 1; u++) near |= ink(i, x + u, y + v);
                    int deep = ink(i, x - 1, y - 2) || ink(i, x - 2, y - 3) || ink(i, x - 2, y - 4) || ink(i, x - 1, y - 3);
                    if (!near && !deep) continue;
                    c = near ? 0x2a1220 : 0x1c2c50;
                }
                *o = age < 8 ? mix(0xffffff, c, age * 2) : c;
            }
    }
    /* one star where the glint leaves the word */
    static const uint8_t arm[] = { 1, 3, 5, 7, 6, 4, 2, 1 };
    int a = (gf - 172) / 3;
    if (gf >= 172 && a < 8) {
        int cx = LX + STORY_W - 5, cy = LY + 4;
        for (int d = -arm[a]; d <= arm[a]; d++) s->art[cy * TW + cx + d] = s->art[(cy + d) * TW + cx] = 0xffffff;
    }
}

/* Pebble from behind and from the front, with a scarf for the journey */
static const char *const back[] = {
    "....ooooooo.....", "..oohhhhhhmoo...", ".ohhhhhmmmmmdo..", ".ohhmmmmmmmmdo..", "ohhmmmmmmmmmmdo.", "ohmmmmmmmmmmmdo.",
    "ohmmmmmmmmmmmdo.", "ommmmmmmmmmmddo.", "obbbbbbbbbbbbbo.", ".obbbBbbbbbBbo..", ".oodbBmmmmmddo..", "...ooodddddoo...",
};
static const char *const face[] = {
    "....ooooooo.....", "..oohhhhhhmoo...", ".ohhhhhmmmmmdo..", ".ohhmmmmmmmmdo..", "ohhmwwmmmwwmmdo.", "ohmmwkmmmkwmmdo.",
    "ohmmwkmmmkwmmdo.", "ommmmmkkkmmmddo.", "obbbbbbbbbbbbbo.", ".obbbbbbbbBbbo..", ".oodmmmmmmBbdo..", "...ooodddddoo...",
};
static const char *const feet[] = { "....rro..rro....", "....rrro.rro....", "....ooo..rro....", ".........rro....", "....rro..ooo....", "....rro........." };

static void draw_pebble(Scene *s, float walk, float t)
{
    if (walk <= 0) return;
    float w = walk < 1 ? walk : 1;
    int there = walk >= 1, y = (int)(BH + 14 - w * 72), x = (int)(160 + 13 * sinf(y / 26.0f + 0.6f));
    const char *const *p = there ? face : back;
    int st = there ? 0 : 1 + ((int)(t * 7) & 1), bob = there ? (int)(t * 1.6f) & 1 : (int)(t * 7) & 1;
    int blink = (int)(t * 10) % 31 == 0;
    for (int u = -7; u <= 7; u++) for (int v = -2; v <= 2; v++)
        if (u * u + 9 * v * v < 49 && y + 1 + v < BH) { uint32_t *o = &s->bot[(y + 1 + v) * BW + x + u]; *o = scale(*o, 160); }
    for (int v = 0; v < 14; v++)
        for (int u = 0; u < 16; u++) {
            char c = v < 12 ? p[v][u] : feet[st * 2 + v - 12][u];
            int Y = y - 13 + v + (v < 11 ? bob : 0), X = x - 8 + u;
            if (blink && v > 3 && v < 7 && (c == 'w' || c == 'k')) c = v == 6 ? 'k' : 'm';
            if (c == '.' || Y < 0 || Y >= BH) continue;
            s->bot[Y * BW + X] = c == 'o' ? 0x1a1428 : c == 'h' ? 0xfff0dc : c == 'm' ? 0xbdb2b8 : c == 'd' ? 0x7c6f80 : c == 'w' ? 0xffffff :
                c == 'r' ? 0xc8442e : c == 'b' ? 0x2f6fd0 : c == 'B' ? 0x1d4690 : 0x1a1428;
        }
}

/* ---- update screen: a scroll ---- */

typedef struct { uint32_t *px, c; } Ink;
static void dot(void *ctx, int x, int y)
{
    const Ink *k = ctx;
    if (x >= 0 && x < BW && y >= 0 && y < BH) k->px[y * BW + x] = k->c;
}

static void centred(Scene *s, const char *t, int y, int zoom, uint32_t c, uint32_t under)
{
    int x = (BW - dots_width(t, zoom)) / 2;
    if (under) dots_text(t, x + 1, y + 1, zoom, dot, &(Ink){ s->bot, under });
    dots_text(t, x, y, zoom, dot, &(Ink){ s->bot, c });
}

static void draw_update(Scene *s, const Update *u, float t)
{
    enum { X0 = 24, X1 = BW - 24, MID = 122, CELLS = 28 };
    static const uint32_t paper[] = { 0xc9a86a, 0xe2c88e, 0xf0dcae, 0xf7e9c6 };
    int half = (int)((t - 0.5f) * 170);
    char b[64];
    if (half <= 0) return;
    if (half > 94) half = 94;
    for (int y = MID - half; y < MID + half; y++)
        for (int x = X0; x < X1; x++) {
            int e = x - X0 < X1 - 1 - x ? x - X0 : X1 - 1 - x;
            if (e < (int)(hash(y / 3, x < BW / 2) % 3)) continue;
            s->bot[y * BW + x] = e < 4 ? paper[0] : ramp(paper + 1, 3, 26 + (int)(hash(x / 5, y / 4) & 15) - 8, x, y);
        }
    for (int k = -1; k <= 1; k += 2)                        /* the rolls */
        for (int v = 0; v < 12; v++)
            for (int x = X0 - 8; x < X1 + 8; x++) {
                int y = MID + k * half - 6 + v, end = x < X0 - 2 || x >= X1 + 2;
                if (end && (v < 3 || v > 8)) continue;
                s->bot[y * BW + x] = v == 0 || v == 11 || x == X0 - 8 || x == X1 + 7 ? 0x4a2d1a : end ? c_gold[2 + (v < 6)] : paper[v < 3 ? 3 : v < 7 ? 1 : 0];
            }
    if (half < 94) return;

    if (u->state == UP_FAIL) {
        centred(s, u->head, 52, 2, 0xa32a20, 0);
        centred(s, u->what, 96, 1, 0x3a2416, 0);
        centred(s, u->foot, 122, 1, 0x3a2416, 0);
        centred(s, u->info, 184, 1, 0x7a4a22, 0);
        return;
    }
    centred(s, u->head, 44, 1, 0x7a4a22, 0);
    snprintf(b, sizeof(b), "%d%%", (int)(u->pct * 100 + 0.01f));
    centred(s, b, 60, 5, 0x3a2416, 0xd9b878);
    int bx = (BW - CELLS * 8) / 2, by = 108, on = (int)(u->pct * CELLS + 0.01f);
    for (int y = -2; y < 12; y++)
        for (int x = -2; x < CELLS * 8 + 1; x++)
            s->bot[(by + y) * BW + bx + x] = y == -2 || y == 11 || x == -2 || x == CELLS * 8 ? 0x4a2d1a : 0xb08a52;
    for (int i = 0; i < CELLS; i++) {
        if (i >= on && !(i == on && u->state == UP_RUN && (int)(t * 3) & 1)) continue;
        for (int y = 0; y < 10; y++)
            for (int x = 0; x < 7; x++) s->bot[(by + y) * BW + bx + i * 8 + x] = ramp(c_leaf + 2, 4, 56 - y * 5, x, y);
    }
    centred(s, u->what, 134, 1, 0x3a2416, 0);
    if (u->state == UP_RUN) {
        snprintf(b, sizeof(b), "STEP %d OF %d", u->step, UP_STEPS);
        centred(s, b, 150, 1, 0x7a4a22, 0);
    }
    centred(s, u->info, 166, 1, 0x7a4a22, 0);
    centred(s, u->foot, 190, 1, (int)(t * 1.5f) & 1 ? 0xa32a20 : 0x3a2416, 0);
}

/* ---- frame ---- */

static void destroy(Scene *s) { free(s); }

static Scene *create(int first_boot)
{
    Scene *s = calloc(1, sizeof(*s));
    if (!s) return NULL;
    s->first = first_boot;
    make_valley(s);
    make_ground(s);
    return s;
}

static int frame(float t) { return (int)(t * 60 + 0.01f); }
static int fade(int f) { int k = f / 5 * 36; return k > 256 ? 256 : k; }

static void draw_top(Scene *s, const Clock *c)
{
    int f = frame(c->t), lf = c->logo < 0 ? -1000 : frame(c->logo), k = fade(f);

    memcpy(s->art, s->sky, sizeof(s->art));
    static const short clouds[][4] = { { 70, 24, 12, 5 }, { 300, 118, 8, 3 }, { 420, 40, 14, 6 }, { 190, 134, 7, 2 }, { 10, 108, 9, 3 } };
    for (int i = 0; i < 5; i++) {
        int x = (clouds[i][0] + (int)(c->t * clouds[i][3])) % (TW + 120) - 60;
        cloud(s->art, s, x, clouds[i][1], clouds[i][2]);
    }
    for (int i = 0; i < 5; i++) {                           /* a few birds */
        int x = (int)(c->t * 17) + 60 + i * 13 + (i & 1) * 5, y = 128 - (int)(c->t * 1.5f) + (i * 7) % 12 + (int)(3 * sinf(c->t + i));
        int up = (int)(c->t * 5 + i * 1.7f) & 1;
        if (x < 3 || x > TW - 4 || y < 3) continue;
        for (int d = -2; d <= 2; d++) if (!s->land[(y - (up ? abs(d) : -abs(d) / 2)) * TW + x + d]) s->art[(y - (up ? abs(d) : -abs(d) / 2)) * TW + x + d] = 0x24405e;
    }
    for (int i = 0; i < TW * TH; i++) if (s->land[i]) s->art[i] = s->land[i];

    for (int y = LIP - 7; y < TH; y++)
        for (int x = 0; x < FALL_W; x++) {
            uint32_t w = y < LIP ? ramp(c_wet, 6, 24 + (int)(hash((x + f / 6) / 6, y) & 31), x, y) : fall(x, y, f);
            if (y == LIP || y == LIP + 1) w = c_wet[4];
            s->art[y * TW + TW / 2 - FALL_W / 2 + x] = w;
        }
    /* spray and a piece of rainbow */
    for (int i = 0; i < 40; i++) {
        int life = (f + (int)(hash(i, 1) & 63)) & 63, side = i & 1 ? 1 : -1;
        int x = TW / 2 + side * (FALL_W / 2 + life / 5 + (int)(hash(i, 2) & 7) - 5), y = TH - 4 - life / 3 - (int)(hash(i, 3) & 31);
        if (hash(i, life / 8) & 1) s->art[y * TW + x] = c_wet[4];
    }
    if (k < 256) for (int i = 0; i < TW * TH; i++) s->art[i] = scale(s->art[i], k);
    draw_letters(s, lf, c->cue >= 0 ? 132 + frame(c->cue) : lf);
}

static void draw_bottom(Scene *s, const Clock *c)
{
    int f = frame(c->t), k = fade(f);

    memcpy(s->bot, s->ground, sizeof(s->bot));
    for (int y = WALL - 6; y < BH; y++)
        for (int x = 0; x < BW; x++) {
            int d = s->water[y * BW + x];
            if (!d) continue;
            /* rings run out from where the water comes down */
            float dx = x - POOL_X, dy = (y - WALL) * 1.7f, r = sqrtf(dx * dx + dy * dy);
            float ring = sinf(r * 0.42f - c->t * 5.5f + (hash(x / 6, y / 4) & 3) * 0.35f);
            int v = 24 + (int)(10 * ring) - (d > 14 ? 10 : 0) + (r < 46 ? (int)(46 - r) : 0);
            uint32_t w = ramp(c_wet, 6, v, x, y);
            if (ring > 0.93f && r > 40 && (hash(x / 9, y / 3) & 3) == 0) w = c_wet[3];
            if (d < 3 + ((int)(c->t * 2 + (hash(x / 12, y / 12) & 3)) & 1)) w = c_wet[4];     /* the edge */
            s->bot[y * BW + x] = w;
        }
    for (int y = 0; y < WALL + 6; y++)
        for (int x = 0; x < FALL_W; x++) s->bot[y * BW + BW / 2 - FALL_W / 2 + x] = fall(x, y + TH, f);
    for (int i = 0; i < 46; i++) {                          /* foam at the foot */
        int b = (f / 4 + i * 5) % 12, x = BW / 2 + (int)(hash(i, 4) % (FALL_W + 14)) - (FALL_W + 14) / 2, y = WALL + 5 + (int)(hash(i, 5) % 7) - b / 4, r = 2 + (b < 6);
        for (int v = -r; v <= r; v++) for (int u = -r; u <= r; u++) if (u * u + v * v <= r * r) s->bot[(y + v) * BW + x + u] = v > 0 ? c_wet[4] : c_wet[5];
    }
    /* lily pads bob on the quiet side */
    static const short pads[][3] = { { 92, 112, 6 }, { 104, 124, 5 }, { 224, 118, 6 }, { 212, 130, 4 }, { 82, 100, 4 } };
    for (int i = 0; i < 5; i++) {
        int px = pads[i][0], py = pads[i][1] + ((int)(c->t * 1.4f + i * 0.6f) & 1), r = pads[i][2];
        for (int v = -r; v <= r; v++) for (int u = -r; u <= r; u++) {
            int q = u * u + v * v * 3;
            if (q > r * r || (u > 0 && abs(v) * 3 < u)) continue;
            s->bot[(py + v) * BW + px + u] = q > (r - 1) * (r - 1) ? c_leaf[1] : v < 0 ? c_leaf[4] : c_leaf[3];
        }
        if (i % 3 == 0) for (int u = -1; u <= 1; u++) { s->bot[(py - 2) * BW + px + u - 1] = 0xf6a5bd; s->bot[(py - 3 + abs(u)) * BW + px - 1] = 0xffe1ea; }
    }
    if (!splash_update) draw_pebble(s, c->logo < 0 ? 0 : (c->logo - 1.2f) / 2.6f, c->t);

    /* lights in the air, more of them once the word is there */
    for (int i = 0; i < 16; i++) {
        float a = c->t * (0.4f + (hash(i, 6) & 7) * 0.05f) + i * 2.4f;
        int x = (int)(20 + hash(i, 7) % 280 + 14 * sinf(a)), y = (int)(70 + hash(i, 8) % 150 + 9 * cosf(a * 1.3f));
        if (sinf(a * 3) < 0.1f || (i > 5 && c->logo < 2.2f)) continue;
        s->bot[y * BW + x] = 0xfffbd0;
        if (sinf(a * 3) > 0.8f) s->bot[y * BW + x - 1] = s->bot[y * BW + x + 1] = s->bot[(y - 1) * BW + x] = s->bot[(y + 1) * BW + x] = 0xffe57a;
    }
    if (k < 256) for (int i = 0; i < BW * BH; i++) s->bot[i] = scale(s->bot[i], k);
    if (splash_update) draw_update(s, splash_update, c->t);
    else if (f > 60 && (s->first || splash_note)) {
        const char *t = splash_note ? splash_note : "First start, this takes a minute";
        int w = dots_width(t, 1) / 2 + 9;
        for (int y = BH - 27; y < BH - 9; y++)
            for (int x = BW / 2 - w; x < BW / 2 + w; x++) {
                int e = y == BH - 27 || y == BH - 10 || x == BW / 2 - w || x == BW / 2 + w - 1;
                s->bot[y * BW + x] = e ? 0x4a2d1a : 0xf0dcae;
            }
        centred(s, t, BH - 21, 1, 0x3a2416, 0);
    }
}

static void top(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    draw_top(s, c);
    /* turned 270 degrees, as "rotation = <270>" in the Duo's device tree */
    for (int ax = 0; ax < TW; ax++) {
        uint8_t *line = dst + (size_t)(TW - 1 - ax) * Z * stride;
        uint32_t *o = (uint32_t *)line;
        for (int y = 0; y < TH; y++) for (int i = 0; i < Z; i++) *o++ = s->art[y * TW + ax];
        for (int i = 1; i < Z; i++) memcpy(line + i * stride, line, TH * Z * 4);
    }
}

static void bottom(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    draw_bottom(s, c);
    for (int y = 0; y < BH; y++) {
        uint8_t *line = dst + (size_t)y * Z * stride;
        uint32_t *o = (uint32_t *)line;
        for (int x = 0; x < BW; x++) for (int i = 0; i < Z; i++) *o++ = s->bot[y * BW + x];
        for (int i = 1; i < Z; i++) memcpy(line + i * stride, line, BW * Z * 4);
    }
}

const Style style_adventure = { "adventure", 30, create, top, bottom, destroy };
