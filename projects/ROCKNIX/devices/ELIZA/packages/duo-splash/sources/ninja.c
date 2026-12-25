// SPDX-License-Identifier: GPL-2.0
/*
 * A full moon over the rooftops. A shadow crosses from roof to roof while an
 * unseen brush paints the logo over the moon. Below is the garden behind the
 * houses: the same moon in the pond, two lanterns, the carp, and Pebble on
 * watch. The maple leaves fall through both screens.
 */
#include "pix.h"
#define WORD_BRUSH
#include "words.h"

#define LX ((TW - 345) / 2)
#define LY 74
#define MX 240
#define MY 104
#define MR 82

struct Scene {
    uint32_t sky[TW * TH], roofs[TW * TH], yard[BW * BH];
    uint8_t moon[TW * TH], pond[BW * BH];
    uint32_t top[TW * TH], bot[BW * BH];
    int first;
};

static const uint32_t c_sky[] = { 0x0a1026, 0x101a3a, 0x1a2a54, 0x284272, 0x3e6090, 0x6488aa };
static const uint32_t c_moon[] = { 0xb89a78, 0xdcc498, 0xf4e4b8, 0xfff6da, 0xffffff };
static const uint32_t c_tile[] = { 0x0a0e1e, 0x141c34, 0x20304e, 0x34496c, 0x567092, 0x8aa4b8 };
static const uint32_t c_grass[] = { 0x0c1a26, 0x122a32, 0x1c3f3e, 0x2c5a48, 0x4a7c54 };
static const uint32_t c_stone[] = { 0x141a2a, 0x283246, 0x445266, 0x6a7a88, 0x9cacb0 };
static const uint32_t c_wood[] = { 0x2a1420, 0x55222a, 0x8c3630, 0xc05038, 0xe88a58 };
static const uint32_t c_leaf[] = { 0x6a1824, 0xa82a28, 0xe04c2c, 0xff8a3c };
static const uint32_t c_water[] = { 0x0a1430, 0x10204a, 0x1a3466, 0x2c5488, 0x5a8cb4 };

/* A tiled roof seen from the front: ridge from x0 to x1 at y, eaves h lower
 * and "out" wider, curling up at the ends */
static void roof(Scene *s, int x0, int x1, int y, int h, int out, int lit, int walls)
{
    Pic p = { s->roofs, TW, TH };
    int mid = (x0 + x1) / 2;
    for (int x = x0 - out; x <= x1 + out; x++) {
        float u = x < x0 ? (float)(x0 - x) / out : x > x1 ? (float)(x - x1) / out : 0;
        int t = y + (int)(h * powf(u, .55f)), curl = (int)(9 * powf(u, 5)), b = y + h + 5 - curl;
        t -= curl;
        for (int v = t; v <= b; v++) {
            int d = v - t, row = (v - y + curl) % 6, col = (int)((x - mid) * (1 - .25f * (float)(v - y) / h) + 600) % 8;
            int l = lit + (col < 3 ? 12 : col > 5 ? -10 : 0) - (row == 0 ? 14 : 0) - abs(x - 240) / 14 + (d < 2 ? 34 : 0) - (v - y) / 3;
            if (v > b - 4) l = v == b - 3 ? 4 : lit + (col < 4 ? 16 : -6);
            dab(&p, x, v, ramp(c_tile, 6, l, x, v));
        }
    }
    for (int x = x0 - 3; x <= x1 + 3; x++) for (int v = -5; v < 1; v++) dab(&p, x, y + v, ramp(c_tile, 6, v == -5 ? lit + 40 : v == 0 ? 6 : lit + 6 - (x % 7 == 0 ? 12 : 0), x, y + v));
    for (int m = -1; m <= 1; m += 2) {                          /* the ends of the ridge */
        int x = m < 0 ? x0 - 4 : x1 + 4;
        for (int k = 0; k < 9; k++) box(&p, x + m * (k / 3) - 2, y - 4 - k, x + m * (k / 3) + 2, y - 3 - k, k > 6 ? 0x8aa4b8 : 0x20304e);
    }
    if (walls) for (int v = y + h + 5; v < TH; v++) for (int x = x0 - out / 2; x <= x1 + out / 2; x++) {
        int bay = (x - x0 + out) % 34, d = v - y - h - 5;
        uint32_t c = 0x141424;
        if (bay > 3 && d > 7) c = (bay - 4) % 10 == 0 || (d - 8) % 11 == 0 ? 0x5a3424 : ramp((const uint32_t[]){ 0xc87838, 0xf0a850, 0xffd080, 0xffe8b0 }, 4, 40 - abs(bay - 19) - d / 2 + (int)(hash(x0, (x - x0 + out) / 34) % 3 == 0) * -60, x, v);
        if (d < 4) c = 0x0a0e1e;
        dab(&p, x, v, c);
    }
}

static void night(Scene *s)
{
    Pic p = { s->sky, TW, TH };
    for (int y = 0; y < TH; y++) for (int x = 0; x < TW; x++) {
        float d = hypotf(x - MX, y - MY);
        int v = (int)(y * 70 / TH + 46 * expf(-(d - MR) / 60) * (d > MR));
        s->sky[y * TW + x] = ramp(c_sky, 6, v, x, y);
        if (d < MR + .5f) {
            float n = mist(x * .035f + 3, y * .035f + 7) * .65f + mist(x * .09f, y * .09f) * .35f;
            int l = 58 - (int)((n > .55f ? n - .55f : 0) * 150) - (int)(d * d / MR / MR * 12);
            for (int k = 0; k < 7; k++) {                       /* craters */
                float cx = MX - 60 + rnd(k, 1, 120), cy = MY - 60 + rnd(k, 2, 120), r = 4 + rnd(k, 3, 9), e = hypotf(x - cx, y - cy);
                if (e < r) l -= 10 - (e > r - 1.5f && x + y > cx + cy ? 18 : 0);
            }
            s->sky[y * TW + x] = ramp(c_moon, 5, l, x, y);
            s->moon[y * TW + x] = 1;
        }
    }
    for (int i = 0; i < 90; i++) { int x = rnd(i, 4, TW), y = rnd(i, 5, 170); if (!s->moon[y * TW + x]) dab(&p, x, y, i % 4 ? 0x5a78a8 : 0xdce8ff); }
    for (int x = 0; x < TW; x++) {                              /* hills and the far town */
        int h = 196 - (int)(26 * mist(x * .012f, 4)) - abs(x - 240) / 14;
        for (int y = h; y < TH; y++) dab(&p, x, y, ramp(c_sky, 6, 44 - (y - h), x, y));
    }
    for (int i = 0; i < 15; i++) {
        int x = i * 34 + rnd(i, 6, 14) - 8, w = 12 + rnd(i, 7, 12), y = 204 + rnd(i, 8, 12);
        for (int v = 0; v < 8; v++) for (int u = -w - v; u <= w + v; u++) dab(&p, x + u, y + v - (abs(u) > w + v - 3 ? 1 : 0), v == 0 ? 0x34496c : 0x141c34);
        for (int v = 8; v < 60; v++) for (int u = -w; u <= w; u++) dab(&p, x + u, y + v, (u + 40) % 7 < 3 && v > 10 && v < 15 && rnd(i, u / 7 + 30, 3) == 0 ? 0xf0a850 : 0x101a3a);
    }
}

/* where the shadow lands, and when (in logo frames) */
static const short hopx[] = { -30, 66, 178, 300, 404 }, hopy[] = { 170, 183, 212, 212, 178 };
static const short hopt[] = { -8, 26, 64, 98, 132 };

static void garden(Scene *s)
{
    Pic p = { s->yard, BW, BH };
    for (int y = 0; y < BH; y++) for (int x = 0; x < BW; x++) {
        float g = atan2f((y - 118) * 1.7f, x - 160), d = hypotf(x - 160, (y - 118) * 1.75f) / (112 + 9 * sinf(g * 3 + 1) + 5 * sinf(g * 7));
        int i = y * BW + x;
        if (d < 1) { s->pond[i] = (uint8_t)(1 + (1 - d) * 60); continue; }
        int l = 34 + (int)(mist(x * .12f, y * .16f) * 26) - (rnd(x, y / 2, 7) == 0 ? 12 : 0) + (rnd(x, y, 23) == 0 ? 16 : 0) - (int)(d * 6);
        /* raked sand on both sides in front, in rings around two rocks */
        if (y > 166) {
            float r = fminf(hypotf(x - 52, (y - 214) * 1.7f), hypotf(x - 268, (y - 214) * 1.7f));
            if (r < 62) { s->yard[i] = r > 60 ? 0x283246 : (int)r % 6 == 0 ? 0x54627a : (int)r % 6 == 1 ? 0x9aa6b4 : 0x7886a0; continue; }
        }
        s->yard[i] = ramp(c_grass, 5, l, x, y);
    }
    for (int k = 0; k < 44; k++) {                              /* stones along the water */
        float g = k * .1428f, r = 112 + 9 * sinf(g * 3 + 1) + 5 * sinf(g * 7) + 3;
        int cx = 160 + (int)(cosf(g) * r), cy = 118 + (int)(sinf(g) * r / 1.75f), a = 6 + rnd(k, 1, 4), b = 4 + rnd(k, 2, 3);
        for (int v = -b; v <= b; v++) for (int u = -a; u <= a; u++) {
            float d = (float)(u * u) / (a * a) + (float)(v * v) / (b * b);
            if (d <= 1.05f) dab(&p, cx + u, cy + v, d > .78f && u + v * 2 > -3 ? 0x141a2a : ramp(c_stone, 5, 52 - (u + v * 3) * 4 + rnd(cx + u, cy + v, 6), cx + u, cy + v));
        }
    }
    for (int k = 0; k < 2; k++) {                               /* rocks in the sand */
        int cx = k ? 268 : 52;
        for (int v = -13; v <= 7; v++) for (int u = -15; u <= 15; u++) if ((float)(u * u) / 225 + (float)(v * v) / (v < 0 ? 169 : 49) < .8f + mist(u * .3f + k * 9, v * .3f) * .25f)
            dab(&p, cx + u, 214 + v, ramp(c_stone, 5, 48 - (u + v * 2) * 2 + rnd((u + 20) / 5, v / 4 + k, 14), cx + u, 214 + v));
    }
    for (int k = 0; k < 2; k++) {                               /* stone lanterns */
        int cx = k ? 288 : 32, y = 92;
        box(&p, cx - 9, y - 4, cx + 10, y, 0x283246); box(&p, cx - 4, y - 24, cx + 5, y - 4, 0x445266); box(&p, cx - 4, y - 24, cx - 1, y - 4, 0x6a7a88);
        box(&p, cx - 9, y - 28, cx + 10, y - 24, 0x6a7a88); box(&p, cx - 7, y - 42, cx + 8, y - 28, 0x445266); box(&p, cx - 4, y - 40, cx + 5, y - 30, 0xffd080);
        for (int v = 0; v < 8; v++) for (int u = -5 - v * 3 / 2; u <= 5 + v * 3 / 2; u++) dab(&p, cx + u, y - 50 + v - (abs(u) > 13 ? 2 : 0), v == 0 ? 0x9cacb0 : v == 7 ? 0x141a2a : u < 0 ? 0x6a7a88 : 0x445266);
        disc(&p, cx, y - 53, 3, 0x6a7a88);
    }
}

static void destroy(Scene *s) { free(s); }
static Scene *create(int first_boot)
{
    Scene *s = calloc(1, sizeof(*s));
    if (!s) return NULL;
    s->first = first_boot;
    night(s);
    roof(s, 158, 322, 216, 26, 34, 26, 1);
    roof(s, 14, 92, 188, 34, 40, 34, 1);
    roof(s, 388, 474, 183, 36, 40, 34, 1);
    garden(s);
    return s;
}

/* ---- the shadow ---- */
static void shadow(const Pic *p, const Clock *c, int lf)
{
    float x, y, vx = 1; int k = 0, fly = 0;
    if (lf < hopt[0]) return;
    while (k < 4 && lf >= hopt[k + 1]) k++;
    if (k == 4) { x = hopx[4]; y = hopy[4]; }
    else {
        float u = (float)(lf - hopt[k]) / (hopt[k + 1] - hopt[k]);
        int run = k > 0 && u < .3f;                             /* a few steps, then off */
        fly = !run;
        if (run) { x = hopx[k] + u * 40; y = hopy[k]; }
        else {
            float w = k ? (u - .3f) / .7f : u, x0 = hopx[k] + (k ? 12 : 0);
            x = x0 + (hopx[k + 1] - x0) * w; y = hopy[k] + (hopy[k + 1] - hopy[k]) * w - 150 * w * (1 - w); vx = .5f - w;
        }
    }
    int X = (int)x, Y = (int)y, still = k == 4;
    const uint32_t D = 0x060814, E = 0x5a7cb0;
    /* the long sash behind */
    float px = X - 2, py = Y - 17;
    for (int i = 0; i < 24; i++) {
        float nx = px - (still ? 1.5f : 1.9f), ny = py + (still ? .15f + .9f * sinf(c->t * 6 - i * .45f) * i / 20 : (fly ? vx * -1.2f : 0) + .8f * sinf(lf * .5f - i * .6f));
        line(p, px, py, nx, ny, i < 16 ? 3 : 2, i % 9 == 8 ? 0x8c2430 : 0xd83a34);
        px = nx; py = ny;
    }
    static const Pt body[] = { { -5, -20 }, { 4, -21 }, { 6, -14 }, { 3, -8 }, { -5, -8 }, { -6, -14 } };
    static const Pt crouch[] = { { -6, -12 }, { 5, -12 }, { 9, -5 }, { 8, 0 }, { 2, 0 }, { 0, -5 }, { -5, -4 }, { -9, 0 }, { -14, 0 }, { -10, -7 } };
    static const Pt leap[] = { { -5, -10 }, { 3, -11 }, { 11, -9 }, { 15, -2 }, { 11, -2 }, { 6, -6 }, { -3, -5 }, { -11, 0 }, { -18, -1 }, { -12, -5 } };
    static const Pt run1[] = { { -5, -10 }, { 4, -10 }, { 10, -6 }, { 9, 0 }, { 5, 0 }, { 4, -4 }, { -2, -5 }, { -9, -3 }, { -14, -6 }, { -12, -8 } };
#define P(q) poly(p, q, LEN(q), X, Y, 0, &D, 1, 0, 0, 0, D)
    P(body);
    if (still) P(crouch); else if (fly) P(leap); else if (lf / 3 & 1) P(run1); else P(crouch);
#undef P
    disc(p, X + 2, Y - 25, 5, D); box(p, X - 5, Y - 28, X - 2, Y - 25, D);
    box(p, X + 3, Y - 26, X + 7, Y - 24, 0xf0d0a8); dab(p, X + 5, Y - 26, D);
    line(p, X + 3, Y - 18, X + (still ? 9 : 10), Y - (still ? 9 : 17), 3, D); line(p, X - 4, Y - 18, X - 11, Y - (still ? 11 : 15), 3, D);
    line(p, X - 9, Y - 27, X + 4, Y - 13, 1, 0x8aa4b8);        /* what it carries on its back */
    for (int i = -4; i <= 3; i++) dab(p, X + 2 + i, Y - 30 + abs(i) / 2, E);
}

static void letters(const Pic *p, int lf, int gf)
{
    for (int i = 0; i < NL; i++) {
        int age = lf - land(i) + 6;
        if (age < 0) continue;
        for (int y = -4; y < brush.h + 4; y++) for (int x = -4; x < brush.lw[i] + 4; x++) {
            /* painted from the upper left, with a ragged front */
            int due = (x * 3 + y * 2) / 24 + rnd(y / 2, i, 3), X = LX + brush.x[i] + x, Y = LY + y;
            uint32_t c;
            if (age < due) continue;
            if (ink(&brush, i, x, y)) {
                c = ramp((const uint32_t[]){ 0x7a1020, 0xb01c24, 0xd8302a, 0xf45a3a }, 4, 56 - y * 34 / brush.h - rnd(y / 2, x / 9 + i, 12), X, Y);
                if (!ink(&brush, i, x, y - 1)) c = 0xff8a64;
                int g = X - LX + y - (gf - CHORD) * 10;
                if (gf >= CHORD && g > -16 && g < 0) c = 0xffe8c8;
                if (age < due + 5) c = mix(0x2a0810, c, (age - due) * 3);         /* wet at first */
            } else if (near_ink(&brush, i, x, y, 1)) c = 0x1a0a18;
            else if (near_ink(&brush, i, x, y, 3)) c = 0xfff6e0;
            else if (near_ink(&brush, i, x - 1, y - 2, 3)) c = 0x1a1430;
            else continue;
            dab(p, X, Y, c);
        }
        if (age < 30) for (int k = 0; k < 9; k++) {             /* drops off the brush */
            float a = rnd(k, i, 628) / 100.0f, r = 14 + (1 - expf(-age * .2f)) * (14 + rnd(k, i + 5, 26));
            if (age > 16 + k) continue;
            disc(p, LX + brush.x[i] + brush.lw[i] / 2 + (int)(cosf(a) * r), LY + 37 + (int)(sinf(a) * r + age * age * .03f), rnd(k, i + 8, 3) / 2 + (k % 4 == 0), 0xb01c24);
        }
    }
}

/* Maple leaves; one place across both screens */
static void leaves(const Pic *p, int lower, float t)
{
    static const char *const shape[3][5] = { { "..o..", "oo+oo", ".o+o.", "oo+oo", "..+.." }, { ".oo..", "oo+o.", ".++oo", "o+oo.", "+...." }, { ".....", "ooooo", ".+++.", "o...o", "....." } };
    for (int i = 0; i < 26; i++) {
        float sp = 20 + rnd(i, 21, 16), a = fmodf(rnd(i, 22, 540) + t * sp, 540), x = 80 + rnd(i, 23, 420) - a * .32f + 14 * sinf(t * 1.6f + i * 2);
        int X = (int)x - (lower ? 80 : 0), Y = (int)a - 20 - (lower ? TH : 0), k = (int)(t * 4 + i) % 3;
        for (int v = 0; v < 5; v++) for (int u = 0; u < 5; u++) if (shape[k][v][u] != '.') dab(p, X + u, Y + v, shape[k][v][u] == '+' ? c_leaf[1 + i % 2] : c_leaf[2 + i % 2]);
    }
}

static void top(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    Pic p = { s->top, TW, TH };
    int lf = logo_frame(c), hit = lf - CHORD;
    memcpy(s->top, s->sky, sizeof(s->top));
    for (int k = 0; k < 4; k++) {                               /* thin clouds pass the moon */
        int cx = (int)(rnd(k, 31, 600) + c->t * (6 + k * 3)) % 720 - 120, cy = 48 + k * 36;
        for (int y = -7; y <= 7; y++) for (int x = -110; x <= 110; x++) {
            float n = mist((x + k * 300) * .04f, (y + k * 40) * .22f) - abs(x) / 230.0f - abs(y) / 22.0f;
            if (n > .1f) blend(&p, cx + x, cy + y, 0x2c4270, n > .3f ? 12 : 7);
        }
    }
    if (hit >= 0 && hit < 60) glow(&p, MX, MY, 190, 130, 0xfff0c8, 12 - hit / 5);
    fade_in(&p, c->t);
    letters(&p, lf, c->cue >= 0 ? CHORD + frame(c->cue) : lf);
    int k = frame(c->t) / 5 * 36;
    for (int i = 0; i < TW * TH; i++) if (s->roofs[i]) s->top[i] = k < 256 ? scale(s->roofs[i], k) : s->roofs[i];
    shadow(&p, c, lf);
    if (c->t > .8f) leaves(&p, 0, c->t);
    put_top(s->top, dst, stride);
}

static void carp(const Pic *p, float x, float y, float a, float t, uint32_t c, uint32_t d)
{
    for (int i = -9; i <= 9; i++) {
        float w = i > 0 ? 3.2f * sqrtf(1 - i * i / 81.0f) : 3.2f * (1 + i / 10.0f), b = i < 0 ? sinf(t * 7 + i * .4f) * -i * .22f : 0;
        if (i < -6) w = (-i - 5) * .9f;
        for (float v = -w; v <= w; v += .7f) dab(p, (int)(x + cosf(a) * i - sinf(a) * (v + b)), (int)(y + (sinf(a) * i + cosf(a) * (v + b)) * .75f), (i + 9) % 7 < 3 && fabsf(v) < w * .8f ? d : c);
    }
}

static void bottom(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    Pic p = { s->bot, BW, BH };
    int lf = logo_frame(c), f = frame(c->t);
    float drum = c->cue >= 0 ? expf(-fmodf(c->cue, 60 / 96.0f) * 3) : 0;
    memcpy(s->bot, s->yard, sizeof(s->bot));
    /* the water: the sky again, upside down and broken by the waves */
    for (int y = 0; y < BH; y++) {
        float wob = sinf(y * .55f + c->t * 3) * (1.2f + drum * 3) + sinf(y * .21f - c->t * 1.7f) * 2.2f;
        for (int x = 0; x < BW; x++) {
            int d = s->pond[y * BW + x];
            if (!d) continue;
            float mx = x - 160 + wob, my = (y - 112) * 1.25f, r = hypotf(mx, my);
            uint32_t o;
            if (r < 40 && !(y % 5 == 0 && mist(x * .1f + c->t, y) > .45f)) o = ramp(c_moon, 5, 46 - (int)(r * r / 90) - (d < 5 ? 20 : 0), x, y);
            else o = ramp(c_water, 5, 40 - d / 3 + (r < 74 ? (int)(74 - r) / 2 : 0) + (sinf(x * .13f + y * .9f + c->t * 2.2f) > .93f ? 24 : 0) - (y < 84 ? 10 : 0), x, y);
            if (d < 3) o = c_water[4];
            s->bot[y * BW + x] = o;
        }
    }
    for (int k = 0; k < 3; k++) {
        float a = c->t * (.36f + k * .07f) + k * 2.1f, rx = 74 - k * 9, ry = 34 - k * 5;
        carp(&p, 160 + cosf(a) * rx, 118 + sinf(a) * ry, atan2f(cosf(a) * ry / .75f, -sinf(a) * rx), c->t + k, k == 1 ? 0xf0a030 : 0xfff0e4, k == 1 ? 0xffd070 : 0xe8482c);
    }
    for (int k = 0; k < 3; k++) {                               /* rings where a leaf touched down */
        float a = fmodf(c->t * .8f + k * .37f, 1); int n = (int)(c->t * .8f + k * .37f), cx = 100 + rnd(n, k, 120), cy = 92 + rnd(n, k + 5, 50), r = (int)(a * 20) + 2;
        for (int i = 0; i < 90; i++) { int X = cx + (int)(cosf(i * .07f) * r), Y = cy + (int)(sinf(i * .07f) * r * .55f); if (X >= 0 && X < BW && s->pond[Y * BW + X] > 2) blend(&p, X, Y, 0xa8ccdc, (int)(12 * (1 - a))); }
    }
    for (int k = 0; k < 2; k++) {                               /* light of the lanterns */
        int fl = 8 + (int)(2 * mist(c->t * 6, k * 9.0f));
        glow(&p, k ? 288 : 32, 57, 66, 52, 0xffb050, fl); glow(&p, k ? 288 : 32, 57, 12, 11, 0xffffff, 9);
    }
    /* a small arched bridge in front, and Pebble on it */
    for (int x = 96; x <= 224; x++) {
        float u = (x - 160) / 64.0f; int y = 178 + (int)(u * u * 16);
        for (int v = 0; v < 22; v++) dab(&p, x, y + v, v < 1 || v == 21 ? c_wood[0] : v > 16 ? ramp(c_wood, 5, 20, x, y) : ramp(c_wood, 5, (x % 9 == 0 ? 10 : 46) - v / 2 + rnd(x / 9, 3, 10), x, y + v));
    }
    if (!splash_update) {
        int x = 160, y = 183, duck = lf >= 0 && f % 300 < 14 ? 1 : 0;
        for (int u = -8; u <= 8; u++) for (int v = -2; v <= 2; v++) if (u * u + 9 * v * v < 64) blend(&p, x + u, y + 1 + v, 0, 8);
        pebble(&p, x, y + duck, lf < 26 || lf > 150, 0, blinks(c->t), 0x20263c, 0x0c1020);
        for (int v = 0; v < 6; v++) for (int u = -7; u <= 5; u++) {      /* a dark hood, eyes free */
            int e = (u + 1) * (u + 1) + (6 - v) * (6 - v) * 1.3f < 44;
            if (e) dab(&p, x + u, y + duck - 14 + v, v == 0 || u == -7 || u == 5 ? 0x080a14 : u < -2 ? 0x34406a : 0x20263c);
        }
        for (int k = 0; k < 7; k++) dab(&p, x - 8 - k, y + duck - 9 + (int)(1.5f * sinf(c->t * 5 - k * .7f)), 0x34406a);
    }
    for (int x = 92; x <= 228; x++) {                           /* its railing passes in front */
        float u = (x - 160) / 64.0f; int y = 190 + (int)(u * u * 16);
        for (int v = 0; v < 4; v++) dab(&p, x, y + v, v == 0 ? 0xe88a58 : v == 3 ? c_wood[0] : c_wood[3]);
        if ((x - 92) % 34 < 5) for (int v = -3; v < 16; v++) dab(&p, x, y + v, v == -3 ? 0xe88a58 : (x - 92) % 34 == 4 ? c_wood[1] : c_wood[3]);
    }
    leaves(&p, 1, c->t);
    fade_in(&p, c->t);
    if (splash_update) {
        static const Tones k = { 0x241820, 0x7a5a48, 0xb01c24, 0, 0x241820, 0xd8c8a8, { 0x7a1020, 0xb01c24, 0xd8302a, 0xf45a3a } };
        if (update_panel(&p, c->t, 0xf4ead0, 16, 0x241820, 0x8c3630)) {
            for (int y = 37; y < 208; y++) for (int x = PANEL_X + 5; x < BW - PANEL_X - 5; x++) if (rnd(x / 6, y, 13) == 0) blend(&p, x, y, 0xc8b48c, 4);
            update_words(&p, splash_update, c->t, &k);
        }
    } else note(&p, s->first, c->t, 0xf4ead0, 0x241820, 0x241820);
    put_bottom(s->bot, dst, stride);
}

const Style style_ninja = { "ninja", 30, create, top, bottom, destroy };
