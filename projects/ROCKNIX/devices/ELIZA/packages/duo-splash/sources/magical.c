// SPDX-License-Identifier: GPL-2.0
/*
 * Above the clouds at night. A wand on the bottom screen wakes up its circle,
 * the sparks rise through the hinge, and up there a light writes the logo in
 * sugar colours between two ribbons.
 */
#include "pix.h"
#define WORD_CANDY
#include "words.h"

#define LX ((TW - 358) / 2)
#define LY 92

struct Scene {
    uint32_t sky[TW * TH], low[BW * BH];
    uint32_t top[TW * TH], bot[BW * BH];
    int first;
};

static const uint32_t c_night[] = { 0x1a1450, 0x2c1e70, 0x4a2c90, 0x7a40a8, 0xb25cb8, 0xe888c0, 0xffc0cc };
static const uint32_t c_cloud[] = { 0x7048a8, 0xa468c0, 0xdc94d0, 0xffc4dc, 0xffe8ee, 0xffffff };
static const uint32_t c_pink[] = { 0xb42878, 0xe84898, 0xff80b8, 0xffb8d8, 0xffeaf4 };
static const uint32_t c_mint[] = { 0x1c7898, 0x34b0bc, 0x70dcd0, 0xb4f6e4, 0xf0fffa };
static const uint32_t c_lemon[] = { 0xc07820, 0xf0a834, 0xffd058, 0xffec98, 0xfffbe0 };
static const uint32_t c_violet[] = { 0x5030a8, 0x7c50d8, 0xa884f8, 0xd4bcff, 0xf6f0ff };
static const uint32_t *const sugar[4] = { c_pink, c_lemon, c_mint, c_violet };

static void puffs(const Pic *p, int y0, int seed, int size, int shade, int rise)
{
    for (int x = -size; x < p->w + size; x += size * 2 / 3) {
        int r = size * 2 / 3 + rnd(x, seed, size / 2), off = abs(x - p->w / 2), cy = y0 + rnd(x, seed + 1, size / 2) - off * rise / p->w;
        for (int y = cy - r; y < p->h; y++) for (int u = -r; u <= r; u++) {
            int v = y - cy;
            if (v < 0 && u * u + v * v > r * r) continue;
            if (v >= 0 && abs(u) > r) continue;
            int l = shade - v * 34 / r - u * 12 / r;
            if (v > 0) l = shade - v * 2;
            if (x + u >= 0 && x + u < p->w && y >= 0) p->px[y * p->w + x + u] = ramp(c_cloud, 6, l, x + u, y);
        }
    }
}

static Scene *create(int first_boot)
{
    Scene *s = calloc(1, sizeof(*s));
    if (!s) return NULL;
    s->first = first_boot;
    Pic p = { s->sky, TW, TH }, q = { s->low, BW, BH };
    for (int y = 0; y < TH; y++) for (int x = 0; x < TW; x++) {
        float band = mist(x * .008f + y * .012f, y * .02f) * 26;
        s->sky[y * TW + x] = ramp(c_night, 7, (int)(y * 104 / TH + band - 14), x, y);
    }
    for (int i = 0; i < 150; i++) dab(&p, rnd(i, 1, TW), rnd(i, 2, 200), i % 3 ? 0x9c7cd8 : 0xf0dcff);
    /* a small planet with a ring */
    int cx = 398, cy = 46;
    for (int pass = 0; pass < 2; pass++) {
        for (int y = -30; y <= 30; y++) for (int x = -52; x <= 52; x++) {
            float u = x * .95f + y * .3f, v = -x * .3f + y * .95f, d = sqrtf(u * u + v * v * 14);
            if (d > 34 && d < 48 && (v > 0) == pass && !(d > 40 && d < 42)) dab(&p, cx + x, cy + y, d < 41 ? 0xffd890 : 0xe8a0c8);
        }
        if (!pass) for (int y = -22; y <= 22; y++) for (int x = -22; x <= 22; x++) if (x * x + y * y <= 22 * 22) {
            int l = 50 - (x + y) * 14 / 10 + (((y * 3 + x + 60) / 11) & 1) * 9;
            dab(&p, cx + x, cy + y, ramp(c_mint, 5, l, x + 40, y + 40));
        }
    }
    puffs(&p, 236, 3, 30, 34, 60); puffs(&p, 258, 8, 26, 58, 70); puffs(&p, 276, 5, 22, 84, 50);

    for (int y = 0; y < BH; y++) for (int x = 0; x < BW; x++) {
        float d = hypotf(x - 160, (y - 150) * 1.7f);
        q.px[y * BW + x] = ramp(c_night, 7, (int)(98 - d * .34f + mist(x * .03f, y * .06f) * 20), x, y);
    }
    /* the clouds of the upper screen hang in from above, others rise from below */
    for (int x = 0; x < BW; x++) {
        int h = 8 + (int)(12 * mist(x * .06f, 2)) + abs(x - 160) / 9;
        for (int y = 0; y < h; y++) dab(&q, x, y, ramp(c_cloud, 6, 66 - y * 34 / h - (y > h - 3 ? 18 : 0), x, y));
    }
    puffs(&q, 206, 21, 24, 40, 110); puffs(&q, 226, 25, 22, 64, 90); puffs(&q, 244, 28, 18, 86, 50);
    return s;
}
static void destroy(Scene *s) { free(s); }

/* ---- a ribbon that turns over as it goes ---- */
static void ribbon(const Pic *p, float t, float base, float amp, float ph, const uint32_t *pal, int upto)
{
    for (int x = 0; x < TW && x < upto; x++) {
        float a = x * .017f + ph + t * .7f, y = base + amp * sinf(a) + 7 * sinf(x * .041f - t * 1.1f + ph);
        float turn = cosf(x * .034f + t * .9f + ph * 2), w = 2.5f + 7.5f * fabsf(turn);
        for (int v = (int)-w; v <= (int)w; v++) {
            int l = turn > 0 ? 52 - v * 3 : 22 - v * 2;
            uint32_t c = ramp(pal, 5, l, x, (int)y + v);
            if (abs(v) >= (int)w) c = pal[0];
            else if (abs(v) == (int)w - 2 && w > 6) c = pal[4];
            dab(p, x, (int)y + v, c);
        }
    }
}

static void letters(const Pic *p, const Clock *c, int lf, int gf)
{
    for (int i = 0; i < NL; i++) {
        int age = lf - land(i);
        if (age < 0) continue;
        const uint32_t *pal = sugar[i & 3];
        /* pops up a little too big and settles, then keeps swaying */
        float k = age < 5 ? .45f + age * .15f : age < 12 ? 1.2f - (age - 5) * .028f : 1, wave = age > 60 ? 2.4f * sinf(c->t * 2.6f - i * .7f) : 0;
        int cx = LX + candy.x[i] + candy.lw[i] / 2, cy = LY + candy.h / 2 + (int)roundf(wave) + (i & 1 ? 3 : -3), rx = (int)((candy.lw[i] / 2 + 7) * k), ry = (int)((candy.h / 2 + 8) * k);
        for (int y = -ry; y <= ry; y++) for (int x = -rx; x <= rx; x++) {
            int u = (int)floorf(x / k + candy.lw[i] / 2 + .5f), v = (int)floorf(y / k + candy.h / 2 + .5f), X = cx + x, Y = cy + y;
            uint32_t o;
            if (ink(&candy, i, u, v)) {
                o = ramp(pal, 5, 74 - v * 62 / candy.h, X, Y);
                if (v < candy.h / 2 && ink(&candy, i, u, v - 4) && !ink(&candy, i, u, v - 8) && ink(&candy, i, u - 4, v)) o = 0xffffff;   /* glaze */
                if (!ink(&candy, i, u, v + 2)) o = pal[0];
                int g = X - LX + (Y - LY) - (gf - CHORD) * 9;
                if (gf >= CHORD && ((g > -14 && g < 0) || (g > 5 && g < 9))) o = 0xffffff;
            } else if (near_ink(&candy, i, u, v, 2)) o = 0xffffff;
            else if (near_ink(&candy, i, u, v, 4) || near_ink(&candy, i, u - 2, v - 4, 2)) o = 0x5a2494;
            else continue;
            dab(p, X, Y, age < 5 ? mix(0xffffff, o, age * 3) : o);
        }
        if (age < 26) for (int a = 0; a < 8; a++) {                 /* a ring of little stars */
            float g = a * .7854f + i, r = 22 + age * 1.6f;
            star(p, cx + (int)(cosf(g) * r), cy + (int)(sinf(g) * r), age < 14 ? 2 : 1, sugar[(a + i) & 3][3], 0xffffff);
        }
    }
    /* the light that writes them */
    if (lf >= land(0) - 34 && lf < land(6) + 30) {
        for (int k = 14; k >= 0; k--) {
            float q = (lf - k * 1.3f - land(0)) / 9.0f, x = LX + 26 + q * 51.5f, y = LY + 26 + 30 * sinf(q * 3.1416f + 1.6f);
            if (q < 0) { x += q * 14; y += q * q * 14; }
            if (k) star(p, (int)x + rnd(k, lf / 3, 7) - 3, (int)y + rnd(k, lf / 3 + 5, 7) - 3, k < 6 ? 2 : 1, k & 1 ? 0xffec98 : 0xffb8d8, 0xffffff);
            else { glow(p, (int)x, (int)y, 26, 26, 0xfff4c0, 13); star(p, (int)x, (int)y, 11, 0xfffbe0, 0xffffff); disc(p, (int)x, (int)y, 3, 0xffffff); }
        }
    }
}

static void top(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    Pic p = { s->top, TW, TH };
    int f = frame(c->t), lf = logo_frame(c), hit = lf - CHORD;
    memcpy(s->top, s->sky, sizeof(s->top));
    for (int i = 0; i < 34; i++) {                                  /* the bigger stars twinkle */
        float a = sinf(c->t * (1.2f + rnd(i, 5, 20) / 10.0f) + i);
        int x = rnd(i, 6, TW), y = rnd(i, 7, 190), r = a > .7f ? 4 : a > .2f ? 2 : a > -.4f ? 1 : 0;
        if (hypotf(x - 398, y - 46) > 56) star(&p, x, y, r, i & 1 ? 0xffd8f0 : 0xc8d8ff, 0xffffff);
    }
    int fall = f % 200;                                             /* and one falls */
    if (fall < 34) for (int k = 0; k < 20; k++) blend(&p, 60 + rnd(f / 200, 1, 260) + (fall * 5 - k * 2), 12 + rnd(f / 200, 2, 30) + (fall * 5 - k * 2) / 2, 0xffffff, 15 - k * 3 / 4);
    int in = lf < 0 ? 0 : lf * 7;
    ribbon(&p, c->t, 74, 24, 0, c_pink, in);
    ribbon(&p, c->t, 172, 22, 2.2f, c_mint, in);
    /* sparks that come up through the hinge */
    for (int i = 0; i < 60; i++) {
        float a = fmodf(c->t * (44 + rnd(i, 1, 40)) + rnd(i, 2, 200), 200);
        int y = TH - (int)a, x = 240 + (int)((rnd(i, 3, 100) - 50) * (.3f + a / 120) + 5 * sinf(c->t * 4 + i));
        if (c->t < 1 || (lf < 0 && i > 12)) continue;
        star(&p, x, y, a < 120 ? 1 + (i % 5 == 0) : 0, sugar[i & 3][3], 0xffffff);
    }
    if (hit >= 0 && hit < 60) {                                     /* everything opens on the chord */
        for (int a = 0; a < 40; a++) {
            float g = a * .157f, r = 30 + hit * (3.4f + (a % 3)); 
            star(&p, 240 + (int)(cosf(g) * r), 118 + (int)(sinf(g) * r * .7f), a % 3 ? 2 : 4, sugar[a & 3][3], 0xffffff);
        }
        glow(&p, 240, 118, 230, 100, 0xfff0f8, 12 - hit / 5);
    }
    fade_in(&p, c->t);
    letters(&p, c, lf, c->cue >= 0 ? CHORD + frame(c->cue) : lf);
    put_top(s->top, dst, stride);
}

/* ---- the wand and its circle ---- */
#define CX 160
#define CY 172

static void ring(const Pic *p, float r, int w, uint32_t c, int k)
{
    int n = (int)(r * 7);
    for (int i = 0; i < n; i++) for (int v = 0; v < w; v++) blend(p, CX + (int)roundf(cosf(i * 6.2832f / n) * (r + v)), CY + (int)roundf(sinf(i * 6.2832f / n) * (r + v) * .42f), c, k);
}

static void bottom(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    Pic p = { s->bot, BW, BH };
    int f = frame(c->t), lf = logo_frame(c), hit = lf - CHORD;
    float beat = c->cue >= 0 ? expf(-fmodf(c->cue, 60 / 138.0f) * 6) : 0, wake = lf < 0 ? 0 : fminf(lf / 45.0f, 1);
    memcpy(s->bot, s->low, sizeof(s->bot));
    for (int i = 0; i < 22; i++) {
        float a = sinf(c->t * (1.5f + rnd(i, 15, 20) / 10.0f) + i);
        star(&p, rnd(i, 16, BW), 34 + rnd(i, 17, 110), a > .6f ? 3 : a > 0 ? 1 : 0, 0xe0c8ff, 0xffffff);
    }
    /* the circle: two rings, a flower of eight points between them, and marks */
    float R = 30 + 64 * wake + 3 * beat, spin = c->t * .55f;
    int bright = 6 + (int)(8 * wake + 2 * beat);
    glow(&p, CX, CY, (int)R + 34, (int)(R * .42f) + 22, 0xffb8e8, 4 + (int)(7 * wake));
    ring(&p, R, 2, 0xfff0a8, bright); ring(&p, R - 8, 1, 0xff9ccc, bright); ring(&p, R * .42f, 1, 0xfff0a8, bright);
    for (int i = 0; i < 8; i++) {
        float a = spin + i * .7854f, b = a + 2.3562f, r = R - 9;
        float x0 = CX + cosf(a) * r, y0 = CY + sinf(a) * r * .42f, x1 = CX + cosf(b) * r, y1 = CY + sinf(b) * r * .42f;
        int n = (int)hypotf(x1 - x0, y1 - y0) + 1;
        for (int k = 0; k < n; k++) blend(&p, (int)(x0 + (x1 - x0) * k / n), (int)(y0 + (y1 - y0) * k / n), 0xb4f6e4, bright - 2);
        float m = -spin * 1.6f + i * .7854f;
        star(&p, CX + (int)(cosf(m) * (R - 3)), CY + (int)(sinf(m) * (R - 3) * .42f), 2, sugar[i & 3][3], 0xffffff);
    }
    if (hit >= 0 && hit < 50) ring(&p, 94 + hit * 3, 3, 0xffffff, 14 - hit / 4);

    /* light goes up */
    for (int y = 0; y < CY - 40; y++) for (int x = -60; x <= 60; x++) {
        float w = 10 + (CY - y) * .20f * wake, d = 1 - abs(x) / w;
        if (d > 0 && wake > 0) blend(&p, CX + x, y, 0xfff2c8, (int)(d * (5 + 5 * beat) * wake + bayer[y & 3][(CX + x) & 3] / 16.0f));
    }
    for (int i = 0; i < 60; i++) {
        float a = fmodf(c->t * (44 + rnd(i, 21, 40)) + rnd(i, 22, 180), 180);
        int y = CY - 8 - (int)a, x = CX + (int)((rnd(i, 23, 120) - 60) * (1 - a / 260) + 5 * sinf(c->t * 4 + i));
        if (lf < 0 && i > 12) continue;
        star(&p, x, y, 1 + (i % 6 == 0), sugar[i & 3][3], 0xffffff);
    }

    /* the wand floats and swings; drawn in its own turned coordinates */
    float a = .22f * sinf(c->t * 1.5f) + (lf > 0 && lf < 120 ? .30f * sinf(lf * .1f) : 0), sa = sinf(a), ca = cosf(a);
    float ox = CX, oy = CY - 48 + 4 * sinf(c->t * 1.9f);
    glow(&p, (int)(ox + sa * 34), (int)(oy - ca * 34), 46, 46, 0xffe0f0, 7 + (int)(5 * wake + 3 * beat));
    for (int y = -76; y <= 62; y++) for (int x = -60; x <= 60; x++) {
        float u = x * ca + y * sa, v = -x * sa + y * ca, hx = u, hy = v + 34, d = hypotf(hx, hy), g = atan2f(hy, hx);
        uint32_t o = 0; int X = (int)ox + x, Y = (int)oy + y;
        float au = fabsf(u);
        /* grip */
        if (v > -14 && v < 46 && au < 3.6f) o = au > 2.6f ? 0x5a2494 : ((int)(v + u * 2 + 400) % 14 < 5) ? ramp(c_pink, 5, 50 - (int)(u * 7), X, Y) : ramp(c_cloud, 6, 80 - (int)(u * 9), X, Y);
        if (v > 44 && hypotf(u, v - 50) < 6.5f) o = hypotf(u, v - 50) > 5.4f ? 0x5a2494 : ramp(c_mint, 5, 50 - (int)((u + v - 50) * 5), X, Y);
        /* two leaves on a curl, further down */
        float wx = au - 3, wy = v + 2 + wx * .75f, lw = 5.4f * sinf((wx + 1) * .155f);
        if (wx > 0 && wx < 19 && fabsf(wy) < lw) o = fabsf(wy) > lw - 1.3f || wx > 17.6f ? 0x5a2494 : fabsf(wy) < .7f ? 0x34b0bc : ramp(c_mint, 5, 50 - (int)(wy * 6), X, Y);
        if (v > -17 && v < -9 && au < 8) o = v < -16 || v > -10 || au > 7 ? 0x5a2494 : ramp(c_lemon, 5, 50 - (int)(u * 4), X, Y);
        /* six petals round a stone */
        float pet = 16.5f + 5.5f * cosf(g * 6 + 1.57f);
        if (d < pet) o = d > pet - 1.4f ? 0x5a2494 : d > pet - 3.4f ? c_lemon[3] : ramp(c_lemon, 5, 46 - (int)((hx + hy) * 1.6f), X, Y);
        if (d < 9.5f) o = d > 8.4f ? 0x5a2494 : ramp(c_pink, 5, 44 - (int)((hx + hy) * 4) + (int)(beat * 20), X, Y);
        if (hypotf(hx + 3, hy + 3) < 2) o = 0xffffff;
        if (o) dab(&p, X, Y, o);
    }
    if ((f / 20) % 3 == 0) star(&p, (int)(ox + sa * 34) + 9, (int)(oy - ca * 34) - 9, 5, 0xffffff, 0xffffff);

    if (!splash_update) {
        int x = 52, hop = lf > 0 ? (int)(fabsf(sinf(c->cue >= 0 ? c->cue * 3.1416f * 138 / 60 / 2 : c->t * 5)) * 7) : 0, y = 200;
        for (int u = -8; u <= 8; u++) for (int v = -2; v <= 2; v++) if (u * u + 9 * v * v < 64) blend(&p, x + u, y + 1 + v, 0x5a2494, 7);
        pebble(&p, x, y - hop, 1, 0, blinks(c->t), 0xff80b8, 0xe84898);
        static const char *const bow[] = { "oo...oo", "opo.opo", "oppppPo", "opo.oPo", "oo...oo" };
        for (int v = 0; v < 5; v++) for (int u = 0; u < 7; u++) if (bow[v][u] != '.') dab(&p, x - 1 + u, y - hop - 17 + v, bow[v][u] == 'o' ? 0x5a2494 : bow[v][u] == 'p' ? 0xff80b8 : 0xe84898);
    }
    fade_in(&p, c->t);
    if (splash_update) {
        static const Tones k = { 0x6a2a98, 0xb058b0, 0xe03880, 0, 0x7c50d8, 0xecd4f4, { 0xb42878, 0xe84898, 0xff80b8, 0xffb8d8 } };
        if (update_panel(&p, c->t, 0xfff2fa, 15, 0xff9ccc, 0x7c50d8)) {
            for (int m = 0; m < 4; m++) star(&p, m & 1 ? BW - PANEL_X - 12 : PANEL_X + 11, m & 2 ? 200 : 43, 4, sugar[m][1], 0xffffff);
            update_words(&p, splash_update, c->t, &k);
        }
    } else note(&p, s->first, c->t, 0xfff2fa, 0x7c50d8, 0x6a2a98);
    put_bottom(s->bot, dst, stride);
}

const Style style_magical = { "magical", 30, create, top, bottom, destroy };
