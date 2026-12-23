// SPDX-License-Identifier: GPL-2.0
/*
 * A hangar before the launch. The lamps come on one after the other, the
 * letters lock into place across the machine's chest, and on the last chord
 * its visor lights up. Below: the launch deck, with Pebble on the light wands.
 */
#include "pix.h"
#define WORD_STEEL
#include "words.h"

#define LX ((TW - 365) / 2)
#define LY 202

struct Scene {
    uint32_t wall[TW * TH], bot0[BW * BH];
    uint8_t lamp[5][TW * TH];               /* light from each lamp */
    uint8_t bright[TW * TH];                /* parts that shine by themselves */
    uint32_t top[TW * TH], bot[BW * BH];
    int first;
};

static const uint32_t c_cream[] = { 0x3b3550, 0x6e6679, 0xa79c9f, 0xd8cdbe, 0xf6eeda, 0xffffff };
static const uint32_t c_teal[] = { 0x0c2036, 0x134158, 0x1c6b7c, 0x2f9a9c, 0x66cbbb, 0xb6f0d8 };
static const uint32_t c_steel[] = { 0x121626, 0x1f2639, 0x343e54, 0x525f76, 0x7f8d9f, 0xb4c0c8 };
static const uint32_t c_red[] = { 0x571a24, 0x93282a, 0xd1462c, 0xf47c38, 0xffb868 };
static const uint32_t c_wall[] = { 0x0d1322, 0x151e33, 0x20304a, 0x30465f, 0x486479 };
static const uint32_t c_plate[] = { 0x2b3247, 0x566179, 0x8f9db0, 0xc6d1d8, 0xf2f7f7, 0xffffff };

#define HALF(P, pal, v, vx, vy) do { \
    poly(&p, P, LEN(P), 240, oy, 0, pal, LEN(pal), (v) - 14, -(vx), vy, 0x0b0d1a); \
    poly(&p, P, LEN(P), 240, oy, 240, pal, LEN(pal), (v) + 6, -(vx), vy, 0x0b0d1a); } while (0)

static void machine(uint32_t *px)
{
    Pic p = { px, TW, TH };
    int oy = 2;
    static const Pt pack[] = { { 34, 96 }, { 78, 44 }, { 96, 40 }, { 104, 58 }, { 92, 120 }, { 40, 130 } };
    static const Pt nozzle[] = { { 80, 26 }, { 100, 20 }, { 108, 46 }, { 88, 54 } };
    static const Pt arm[] = { { 92, 160 }, { 138, 164 }, { 142, 226 }, { 132, 270 }, { 98, 270 }, { 90, 226 } };
    static const Pt neck[] = { { 0, 88 }, { 20, 88 }, { 28, 122 }, { 0, 124 } };
    static const Pt torso[] = { { 0, 128 }, { 24, 122 }, { 34, 108 }, { 62, 114 }, { 82, 136 }, { 78, 196 }, { 58, 236 }, { 52, 270 }, { 0, 270 } };
    static const Pt chest[] = { { 8, 134 }, { 30, 128 }, { 60, 126 }, { 72, 142 }, { 68, 176 }, { 40, 190 }, { 12, 182 } };
    static const Pt vent[] = { { 30, 140 }, { 60, 138 }, { 60, 162 }, { 34, 168 } };
    static const Pt pad[] = { { 66, 116 }, { 80, 96 }, { 122, 88 }, { 152, 108 }, { 160, 142 }, { 148, 176 }, { 116, 170 }, { 84, 158 } };
    static const Pt rim[] = { { 84, 158 }, { 116, 170 }, { 148, 176 }, { 160, 142 }, { 153, 140 }, { 142, 164 }, { 118, 159 }, { 84, 147 } };
    static const Pt plate[] = { { 90, 106 }, { 120, 99 }, { 138, 112 }, { 142, 134 }, { 112, 142 }, { 88, 134 } };
    static const Pt helm[] = { { 0, 26 }, { 16, 28 }, { 30, 40 }, { 35, 60 }, { 32, 82 }, { 18, 96 }, { 0, 98 } };
    static const Pt cheek[] = { { 14, 74 }, { 34, 68 }, { 31, 88 }, { 18, 104 }, { 10, 100 } };
    static const Pt face[] = { { 0, 58 }, { 27, 53 }, { 28, 70 }, { 14, 78 }, { 9, 92 }, { 0, 93 } };
    static const Pt ear[] = { { 33, 50 }, { 44, 46 }, { 50, 60 }, { 46, 80 }, { 35, 78 } };
    static const Pt fin[] = { { 40, 47 }, { 47, 46 }, { 58, 12 }, { 54, 10 } };
    static const Pt crest[] = { { 0, 12 }, { 5, 18 }, { 8, 40 }, { 5, 52 }, { 0, 54 } };

    HALF(pack, c_steel, 40, .3f, .1f);
    HALF(nozzle, c_red, 40, .6f, .2f);
    HALF(arm, c_steel, 60, .5f, .1f);
    HALF(neck, c_steel, 30, .6f, -.3f);
    HALF(torso, c_teal, 56, .4f, -.1f);
    HALF(chest, c_cream, 72, .5f, -.4f);
    HALF(vent, c_steel, 14, 0, 0);
    HALF(pad, c_teal, 62, .35f, -.35f);
    HALF(rim, c_red, 40, .3f, .2f);
    HALF(plate, c_cream, 74, .5f, -.4f);
    static const Pt stub[] = { { 40, 47 }, { 47, 46 }, { 50, 34 }, { 45, 33 } };
    poly(&p, fin, 4, 240, oy, 0, c_cream, 6, 60, 0, .2f, 0x0b0d1a);     /* one long aerial, one short */
    poly(&p, stub, 4, 240, oy, 240, c_red, 5, 50, 0, .2f, 0x0b0d1a);
    HALF(ear, c_teal, 62, .9f, -.5f);
    HALF(helm, c_cream, 84, .9f, -.45f);
    HALF(face, c_steel, 16, .3f, .1f);
    HALF(cheek, c_teal, 58, .8f, -.6f);
    HALF(crest, c_red, 52, 1.2f, -.2f);
    for (int m = -1; m <= 1; m += 2) {
        for (int k = 0; k < 4; k++) line(&p, 240 + m * 34, oy + 144 + k * 6, 240 + m * 57, oy + 142 + k * 6, 2, k & 1 ? 0xd48a2c : 0xffc24a);
        for (int k = 0; k < 3; k++) line(&p, 240 + m * 3, oy + 80 + k * 4, 240 + m * 8, oy + 79 + k * 4, 1, 0x6f7d90);
        for (int k = 0; k < 4; k++) disc(&p, 240 + m * (97 + (k & 1) * 32), oy + 110 + (k / 2) * 21, 1, 0x6e6679);
        for (int k = 0; k < 5; k++) line(&p, 240 + m * 95, oy + 186 + k * 9, 240 + m * 138, oy + 189 + k * 9, 1, 0x121626);
        line(&p, 240 + m * 72, oy + 142, 240 + m * 68, oy + 176, 1, 0x6e6679);
        box(&p, 240 + m * 116 - 6, oy + 116, 240 + m * 116 + 6, oy + 119, 0xd1462c);
        box(&p, 240 + m * 116 - 6, oy + 122, 240 + m * 116 + 6, oy + 125, 0xd1462c);
    }
}

static void hangar(Scene *s)
{
    Pic p = { s->wall, TW, TH };
    for (int y = 0; y < TH; y++) for (int x = 0; x < TW; x++) {
        int rib = x % 60, v = 26 + rnd(x / 30, y / 22, 12) - (y % 22 == 0 ? 14 : 0) - (x % 30 == 0 ? 10 : 0);
        if (rib < 10) v = rib == 0 || rib == 9 ? 6 : 50 - rib * 3 - (y % 16 < 2 ? 16 : 0);
        s->wall[y * TW + x] = ramp(c_wall, 5, v, x, y);
    }
    /* cross beam with the lamps, and cable loops */
    for (int y = 0; y < 14; y++) for (int x = 0; x < TW; x++) dab(&p, x, y, ramp(c_steel, 6, y == 0 || y == 13 ? 4 : abs((x + y) % 24 - 12) < 2 ? 50 : 26, x, y));
    /* gantries on both sides, with railings and a ladder */
    for (int m = 0; m < 2; m++) {
        int x0 = m ? TW - 84 : 0, x1 = m ? TW : 84;
        for (int k = 0; k < 2; k++) {
            int y = 96 + k * 84;
            for (int v = 0; v < 9; v++) for (int x = x0; x < x1; x++)
                dab(&p, x, y + v, v < 2 ? 0x7f8d9f : v == 8 ? 0x0b0d1a : (x + v) % 12 < 6 ? 0xe2a52c : 0x1f2639);
            for (int x = x0 + 4; x < x1; x += 13) box(&p, x, y - 16, x + 2, y, 0x525f76);
            box(&p, x0, y - 17, x1, y - 15, 0x7f8d9f); box(&p, x0, y - 9, x1, y - 8, 0x525f76);
            /* the clamp that holds the arm */
            int c = m ? x0 - 12 : x1;
            box(&p, c, y + 1, c + 12, y + 7, 0x525f76); box(&p, m ? c - 4 : c + 10, y - 3, m ? c + 2 : c + 16, y + 11, 0xd1462c);
        }
        int l = m ? TW - 30 : 18;
        for (int y = 14; y < TH; y++) { dab(&p, l, y, 0x7f8d9f); dab(&p, l + 11, y, 0x525f76); if (y % 7 == 0) box(&p, l, y, l + 12, y + 1, 0x7f8d9f); }
    }
    machine(s->wall);
    for (int k = 0; k < 5; k++) {
        int cx = 48 + k * 96;
        for (int y = 0; y < TH; y++) for (int x = 0; x < TW; x++) {
            float w = 16 + y * 0.42f, d = 1 - abs(x - cx) / w, e = 1 - y / 420.0f;
            float a = 1 - hypotf(x - cx, (y - 40) * 0.8f) / 260;
            s->lamp[k][y * TW + x] = (uint8_t)((d > 0 ? sqrtf(d) * 62 * e : 0) + (a > 0 ? a * a * 58 : 0));
        }
    }
}

/* ---- launch deck, seen along its length ---- */

#define EYE 46                      /* how far the horizon is above the screen */
static float half_at(int y) { return (y + EYE) * 0.40f; }

static void deck(Scene *s)
{
    Pic p = { s->bot0, BW, BH };
    for (int y = 0; y < BH; y++) for (int x = 0; x < BW; x++) {
        float z = 9000.0f / (y + EYE), w = half_at(y), u = (x - 160) / w, a = fabsf(u);
        uint32_t c;
        int row = (int)floorf(z / 9);
        if (a < 1) {
            int col = (int)floorf(u * 4 + 8), seam = fabsf(u * 4 + 8 - roundf(u * 4 + 8)) * w / 4 < 0.6f;
            int v = 38 + rnd(col, row, 12) + y / 14 - (seam ? 18 : 0) - (z / 9 - row < 0.012f * (y + EYE) / 60 + 0.05f ? 14 : 0);
            c = ramp(c_steel, 6, v, x, y);
            if (a > .86f) c = ((int)floorf(z / 4 + u * 6) & 1) ? 0xe0a030 : 0x1a1c28;
            if (a > .30f && a < .36f) c = a < .32f ? 0x8d9bab : 0x0b0d1a;
        } else if (a < 1.12f) c = ramp(c_steel, 6, 34 - (int)((a - 1) * 150), x, y);
        else {
            int v = 26 - (int)((a - 1.12f) * 16) + rnd((int)(a * 5), row, 9) - (z / 9 - row < .1f ? 9 : 0);
            c = ramp(c_wall, 5, v, x, y);
        }
        dab(&p, x, y, c);
    }
    /* crates, a barrel and pipes at the sides */
    static const short crate[][4] = { { 16, 150, 34, 0 }, { 44, 170, 22, 1 }, { 270, 128, 26, 1 }, { 286, 168, 36, 0 } };
    for (int i = 0; i < 4; i++) {
        int x = crate[i][0], y = crate[i][1], w = crate[i][2];
        box(&p, x + 3, y + w - 2, x + w + 5, y + w + 3, 0x0b0d1a);
        for (int v = 0; v < w; v++) for (int u = 0; u < w; u++) {
            int e = u < 2 || v < 2 || u >= w - 2 || v >= w - 2, top = v < w / 4;
            uint32_t c = ramp(crate[i][3] ? c_red : c_teal, crate[i][3] ? 5 : 6, (top ? 54 : 34) - u / 3 + (e ? 12 : 0), x + u, y + v);
            if (u == 0 || v == 0 || u == w - 1 || v == w - 1 || v == w / 4) c = 0x0b0d1a;
            else if (!top && !e && abs(u - v) < 2) c = scale(c, 330);
            dab(&p, x + u, y + v, c);
        }
    }
}

static void destroy(Scene *s) { free(s); }
static Scene *create(int first_boot)
{
    Scene *s = calloc(1, sizeof(*s));
    if (!s) return NULL;
    s->first = first_boot;
    hangar(s);
    deck(s);
    return s;
}

static void letters(const Pic *p, int lf, int gf)
{
    if (lf < 20) return;
    /* the rail they lock into */
    int w = (lf - 20) * 12;
    for (int y = LY - 9; y < LY + 64; y++) for (int x = 0; x < TW; x++) {
        if (abs(x - 240) > w) continue;
        int e = y < LY - 6 || y > LY + 60;
        dab(p, x, y, e ? ((x + y) % 16 < 8 ? 0xe2a52c : 0x181a26) : mix(p->px[y * TW + x], 0x0a0e1c, 12));
    }
    for (int i = 0; i < NL; i++) {
        int age = lf - land(i), drop = age < 0 ? age * 9 : 0;
        if (age < -26) continue;
        for (int y = -3; y < steel.h + 5; y++) for (int x = -3; x < steel.lw[i] + 5; x++) {
            int X = LX + steel.x[i] + x, Y = LY + y + drop;
            uint32_t c;
            if (Y < 14) continue;
            if (ink(&steel, i, x, y)) {
                int up = y < 26;
                c = i < 4 ? ramp(c_red + 1, 4, up ? 58 - y : 34 - (y - 26) / 2, X, Y) : ramp(c_plate, 6, up ? 84 - y : 56 - (y - 26), X, Y);
                if (!ink(&steel, i, x - 1, y) || !ink(&steel, i, x, y - 1)) c = i < 4 ? 0xffe2ae : 0xffffff;
                else if (!ink(&steel, i, x + 1, y) || !ink(&steel, i, x, y + 1)) c = i < 4 ? 0x7a2026 : 0x47526a;
                else if (y == 26 || y == 27) c = scale(c, 150);
                int g = X - LX + y - (gf - CHORD) * 10;
                if (gf >= CHORD && ((g > -12 && g < 0) || (g > 5 && g < 9))) c = 0xffffff;
            } else if (near_ink(&steel, i, x, y, 1)) c = 0x05070f;
            else if (ink(&steel, i, x - 2, y - 3) || ink(&steel, i, x - 1, y - 2)) c = 0x05070f;
            else continue;
            dab(p, X, Y, age >= 0 && age < 7 ? mix(0xffffff, c, age * 2 + 2) : c);
        }
        if (age >= 0 && age < 16) for (int k = 0; k < 14; k++) {        /* sparks where it locks */
            float a = -(float)rnd(k, i, 314) / 100, v = 1 + rnd(k, i + 9, 30) / 10.0f;
            int x = LX + steel.x[i] + steel.lw[i] / 2 + (k % 2 ? 1 : -1) * steel.lw[i] / 2 + (int)(cosf(a) * v * age), y = LY + 56 + (int)(sinf(a) * v * age + age * age * .12f);
            dab(p, x, y, age < 6 ? 0xffffff : 0xffc24a); dab(p, x + 1, y, 0xff8a30);
        }
    }
}

static void top(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    Pic p = { s->top, TW, TH };
    int f = frame(c->t), lf = logo_frame(c), k[5], live = lf - CHORD;
    static const int order[5] = { 0, 4, 1, 3, 2 };
    for (int i = 0; i < 5; i++) {
        int on = f - 8 - order[i] * 9;
        k[i] = on < 0 ? 0 : on < 3 ? 256 : on < 6 ? 60 : 256;
        if (i == 1 && (f / 6) % 37 == 0) k[i] = 150;                    /* one of them flickers */
    }
    for (int i = 0; i < TW * TH; i++) {
        int l = 52;
        for (int j = 0; j < 5; j++) l += s->lamp[j][i] * k[j] >> 7;
        s->top[i] = scale(s->wall[i], l > 300 ? 300 : l);
    }
    for (int i = 0; i < 5; i++) {                                       /* lamps and dust in the light */
        int x = 48 + i * 96;
        box(&p, x - 14, 12, x + 14, 17, 0x0b0d1a); box(&p, x - 12, 14, x + 12, 18, k[i] > 100 ? 0xfff8dc : 0x39445a);
        if (k[i] > 100) glow(&p, x, 20, 40, 16, 0xfff0c0, 9);
    }
    for (int i = 0; i < 40; i++) {
        int x = (rnd(i, 1, TW) + (int)(c->t * (3 + rnd(i, 3, 5)))) % TW, y = (rnd(i, 2, 190) + (int)(c->t * (4 + rnd(i, 4, 6)))) % 190;
        if (f > 50) blend(&p, x, y, 0xfff4d0, 7);
    }
    /* core and visor */
    int beat = c->cue >= 0 ? (int)(16 - fmodf(c->cue, 60 / 132.0f) * 30) : 8;
    if (beat < 4) beat = 4;
    int e = live < 0 ? 0 : live < 4 ? 16 : live < 8 ? 3 : 16;
    disc(&p, 240, 160, 11, 0x0b0d1a); disc(&p, 240, 160, 9, 0x343e54);
    disc(&p, 240, 160, 7, live < 0 ? 0x1c3a50 : 0x3fd8e8); 
    if (live >= 0) { disc(&p, 239, 159, 3, 0xe8ffff); glow(&p, 240, 160, 34, 30, 0x4fe6f2, beat); }
    static const Pt visor[] = { { 0, 63 }, { 26, 57 }, { 26, 67 }, { 0, 72 } };
    static const uint32_t off[] = { 0x1a2a40, 0x24405a }, on[] = { 0xffc24a, 0xffe98a, 0xffffff };
    for (int m = 0; m < 2; m++) {
        if (e > 8) poly(&p, visor, 4, 240, 2, m * 240, on, 3, 40, 0, -2.2f, 0);
        else poly(&p, visor, 4, 240, 2, m * 240, off, 2, 20, 0, -1, 0);
    }
    if (e > 8) {
        int r = live < 30 ? 190 - live * 4 : 70;
        glow(&p, 240, 67, r, live < 30 ? 26 : 18, 0xffe08a, live < 30 ? 15 : 9);
        for (int x = -r; x <= r; x++) if (live < 40) blend(&p, 240 + x, 67, 0xffffff, 16 - abs(x) * 16 / r);
    }
    /* steam lets go on the chord, and now and then */
    int puff = live >= 0 ? live % 260 : 999;
    if (puff < 70) for (int i = 0; i < 44; i++) {
        int m = i & 1 ? 1 : -1, a = puff - rnd(i, 5, 22);
        if (a < 0) continue;
        float d = 60 * (1 - expf(-a * .05f));
        int x = 240 + m * (82 + (int)(d * (.6f + rnd(i, 6, 50) / 60.0f))), y = 112 - (int)(d * rnd(i, 7, 60) / 90.0f) - a / 6, r = 3 + a / 7;
        if (a < 48) for (int v = -r; v <= r; v++) for (int u = -r; u <= r; u++) if (u * u + v * v <= r * r) blend(&p, x + u, y + v, 0xdfe9ee, (48 - a) / 7);
    }
    fade_in(&p, c->t);
    letters(&p, lf, c->cue >= 0 ? CHORD + frame(c->cue) : lf);
    put_top(s->top, dst, stride);
}

static void bottom(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    Pic p = { s->bot, BW, BH };
    int f = frame(c->t), lf = logo_frame(c), go = lf >= CHORD;
    memcpy(s->bot, s->bot0, sizeof(s->bot));
    /* arrows and side lamps run up the deck, away to the machine above */
    float run = c->t * (go ? 5.0f : 1.6f);
    for (int y = 0; y < BH; y++) {
        float z = 9000.0f / (y + EYE), w = half_at(y);
        for (int x = (int)(160 - w * .24f); x <= 160 + w * .24f; x++) {
            float a = abs(x - 160) / w, k = z / 14 - a * 5 * (y + EYE) / 160 * z / 14 * .25f - run;
            k -= floorf(k);
            if (k > .55f) continue;
            blend(&p, x, y, go ? 0x5ff0e0 : 0xffb63c, 13);
        }
    }
    for (int m = -1; m <= 1; m += 2) for (int i = 0; i < 13; i++) {
        float z = 32 + i * 13.0f; int y = (int)(9000 / z - EYE), x = 160 + (int)(m * half_at(y) * 1.06f), r = y / 60 + 1;
        int lit = ((int)(run * 3) - i) % 5 == 0 || (go && ((f / 8) & 1) == 0);
        if (y < 0 || y >= BH) continue;
        disc(&p, x, y, r, lit ? 0xffffff : 0x8c3030);
        if (lit) glow(&p, x, y, r * 7, r * 5, go ? 0x63f0e4 : 0xff9a3c, 11);
    }
    /* light falls in from the hangar */
    for (int y = 0; y < 70; y++) for (int x = 0; x < BW; x++) {
        int k = (int)((70 - y) * (1 - abs(x - 160) / 190.0f) / 12 + bayer[y & 3][x & 3] / 16.0f);
        if (k > 0) blend(&p, x, y, go ? 0xffe6a8 : 0x9fc0d8, k);
    }
    /* Pebble shows the way */
    if (!splash_update) {
        int px = 92, py = 206, w = (int)(c->t * (go ? 7 : 3)) % 4, up = w == 1 || w == 2;
        for (int u = -8; u <= 8; u++) for (int v = -2; v <= 2; v++) if (u * u + 9 * v * v < 64) blend(&p, px + u, py + 1 + v, 0, 8);
        pebble(&p, px, py - (go && up), 1, 0, blinks(c->t), 0xf47c38, 0xb0481c);
        for (int u = -7; u < 7; u++) for (int v = 0; v < 5; v++) if (u * u + (5 - v) * (5 - v) * 2 < 52) dab(&p, px + u, py - 16 + v - (go && up), v == 4 ? 0x8a5a10 : u < -2 ? 0xfff0a0 : 0xf4c02c);
        for (int m = -1; m <= 1; m += 2) {
            float a = up ? -1.1f : -.15f;
            line(&p, px + m * 8, py - 5, px + m * (8 + 9 * cosf(a)), py - 5 + 9 * sinf(a), 2, 0xff5a3c);
            glow(&p, px + m * (int)(8 + 7 * cosf(a)), py - 5 + (int)(7 * sinf(a)), 9, 9, 0xff7a4c, 9);
        }
    }
    fade_in(&p, c->t);
    if (splash_update) {
        static const Tones k = { 0xeafcff, 0x7fd8dc, 0xffb63c, 0x06121e, 0x66cbbb, 0x0c2036, { 0x93282a, 0xd1462c, 0xf47c38, 0xffb868 } };
        if (update_panel(&p, c->t, 0x08182a, 14, 0x1c6b7c, 0x66cbbb)) {
            for (int y = 34; y < 210; y += 3) for (int x = PANEL_X + 5; x < BW - PANEL_X - 5; x++) blend(&p, x, y, 0x2f9a9c, 2);
            update_words(&p, splash_update, c->t, &k);
        }
    } else note(&p, s->first, c->t, 0x08182a, 0x66cbbb, 0xeafcff);
    put_bottom(s->bot, dst, stride);
}

const Style style_mecha = { "mecha", 30, create, top, bottom, destroy };
