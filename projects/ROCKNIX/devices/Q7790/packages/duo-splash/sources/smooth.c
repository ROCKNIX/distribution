// SPDX-License-Identifier: GPL-2.0
/*
 * One picture across both Pocket Duo screens. The wordmark lights up above
 * basalt columns on the top screen; the bottom screen is the water in front
 * of them, with the hinge as the waterline.
 *
 * Everything is drawn once into 16-bit layers. A frame is then only
 * "layer * light(x, t)" plus, on the bottom screen, a wave lookup.
 */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include "scene.h"
#include "raster.h"
#include "logo.h"
#include "caption.h"
#include "update.h"

#define TW 1920                 /* top screen as you look at it */
#define TH 1080
#define PX (TW * TH)
/* Pixel density of the bottom panel relative to the top one (14.0 / 15.8 per
 * mm), so the reflection has the same physical size as the thing itself. */
#define DENS 0.888f
#define LOGO_W 1100.0f
#define LOGO_X ((TW - LOGO_W) / 2)
#define LOGO_Y 440.0f           /* centre line of the wordmark */
#define FP 32                   /* layer units per 8-bit step */

typedef struct { float r, g, b; } V3;

struct Scene {
    uint16_t *top_a, *top_b;    /* wordmark + glow, rock; native, 4/px */
    uint16_t *bot_a, *bot_b;    /* the same, mirrored for the bottom */
    uint16_t *mix;              /* mirrored picture with this frame's light */
    uint16_t *ph1, *ph2;        /* wave phase per bottom pixel */
    uint8_t *cap;               /* caption coverage or NULL */
    int first;
    uint8_t *still;             /* the finished top picture, native */
    uint16_t *calm;             /* the finished mirror picture */
    int stopx[24], stopy[24], stops;    /* column tops the ember visits */
    Hopper hop;
    float ex, ey, ek;           /* ember place and strength this frame */
    int16_t sine[1024];
    uint8_t dither[64][256];
};

static inline float smooth(float a, float b, float v)
{
    v = clampf((v - a) / (b - a), 0, 1);
    return v * v * (3 - 2 * v);
}

static uint32_t rng = 0x9e3779b9;
static float rnd(void)
{
    rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5;
    return (rng >> 8) / 16777216.0f;
}

/* ---- painting ---- */

typedef struct { V3 *a, *b; V3 c; float x0, y0, x1, y1, fade; int tex; } Paint;

static float grain(int x, int y)
{
    uint32_t h = x * 374761393u + y * 668265263u;
    h = (h ^ (h >> 13)) * 1274126177u;
    return ((h ^ (h >> 16)) & 1023) / 1023.0f;
}

static void put_logo(void *ctx, int x, int y, float cov)
{
    Paint *p = ctx;
    V3 *d = &p->a[y * TW + x];
    d->r += (p->c.r - d->r) * cov;
    d->g += (p->c.g - d->g) * cov;
    d->b += (p->c.b - d->b) * cov;
}

/* Rock hides the glow behind it; faces darken towards their foot */
static void put_rock(void *ctx, int x, int y, float cov)
{
    Paint *p = ctx;
    V3 *a = &p->a[y * TW + x], *b = &p->b[y * TW + x];
    float k = 1;
    if (p->tex) {
        k = expf(-(y - p->y0) / p->fade);
        /* slow vertical streaks, as on weathered basalt */
        k *= 0.82f + 0.18f * grain(x / 3, y / 90) + 0.08f * grain(x, y / 7);
    } else
        k *= 0.92f + 0.10f * grain(x / 2, y);
    a->r *= 1 - cov; a->g *= 1 - cov; a->b *= 1 - cov;
    b->r += (p->c.r * k - b->r) * cov;
    b->g += (p->c.g * k - b->g) * cov;
    b->b += (p->c.b * k - b->b) * cov;
}

static void poly(Paint *p, const float (*v)[2], int n)
{
    Shape s = { 0 };
    for (int i = 0; i < n; i++)
        edge(&s, v[i][0], v[i][1], v[(i + 1) % n][0], v[(i + 1) % n][1]);
    fill(&s, TW, TH, put_rock, p);
    free(s.e);
}

/* Light reaching a point from the wordmark: red from ROCK, white from NIX */
static V3 light(float x, float y, float nx, float ny)
{
    static const struct { float x, r, g, b; } src[] = {
        { 0.10f, 255, 64, 58 }, { 0.30f, 255, 64, 58 }, { 0.52f, 255, 64, 58 },
        { 0.72f, 190, 196, 214 }, { 0.93f, 190, 196, 214 },
    };
    V3 o = { 0, 0, 0 };
    for (unsigned i = 0; i < 5; i++) {
        float dx = LOGO_X + src[i].x * LOGO_W - x, dy = LOGO_Y - y;
        float d = sqrtf(dx * dx + dy * dy) + 1;
        float f = fmaxf((dx * nx + dy * ny) / d, 0) + 0.05f;
        f *= 1 / (1 + (d / 330) * (d / 330));
        o.r += src[i].r * f; o.g += src[i].g * f; o.b += src[i].b * f;
    }
    return o;
}

/* A six-sided column seen slightly from above */
static void column(V3 *a, V3 *b, float cx, float top, float w, float haze)
{
    float q = w / 4, h = w * 0.15f, bot = TH + 4;
    float tilt = (rnd() - 0.5f) * h * 0.7f;
    float yl = top - tilt, yr = top + tilt;
    float x0 = cx - w / 2 + 1, x1 = cx - q, x2 = cx + q, x3 = cx + w / 2 - 1;
    float tone = (0.72f + 0.45f * rnd()) * haze;
    Paint p = { .a = a, .b = b, .tex = 1, .y0 = top, .fade = 230 };
    V3 l;
#define COL(m) p.c = (V3){ l.r * tone * (m), l.g * tone * (m), l.b * tone * (m) }

    l = light(cx - w / 2, top, -0.87f, -0.12f); COL(0.62f);
    poly(&p, (const float[][2]){ { x0, yl }, { x1, yl + h }, { x1, bot }, { x0, bot } }, 4);
    l = light(cx, top, 0, -0.22f); COL(0.85f);
    poly(&p, (const float[][2]){ { x1, yl + h }, { x2, yr + h }, { x2, bot }, { x1, bot } }, 4);
    l = light(cx + w / 2, top, 0.87f, -0.12f); COL(0.62f);
    poly(&p, (const float[][2]){ { x2, yr + h }, { x3, yr }, { x3, bot }, { x2, bot } }, 4);
    p.tex = 0;
    l = light(cx, top, 0, -1); COL(1.05f);
    poly(&p, (const float[][2]){ { x0, yl }, { x1, yl - h }, { x2, yr - h },
                                 { x3, yr }, { x2, yr + h }, { x1, yl + h } }, 6);
#undef COL
}

static void rocks(Scene *s, V3 *a, V3 *b)
{
    enum { ROWS = 6 };
    for (int r = 0; r < ROWS; r++) {
        float w = 62 + r * 9, step = w * 0.75f, haze = 0.42f + 0.58f * r / (ROWS - 1);
        for (int i = -1; i * step < TW + w; i++) {
            float cx = i * step + (r & 1 ? step / 2 : 0) + 8 * r;
            float u = fabsf(cx - TW / 2.0f) / (TW / 2.0f);
            /* open in the middle, climbing to both sides, lower in front */
            float rise = 46 + 470 * powf(u, 2.1f);
            rise *= 1.12f - 0.155f * r;
            rise += (rnd() - 0.5f) * (34 + 120 * u) * (1 - 0.1f * r);
            /* columns broke off at joints, so tops share levels */
            rise = roundf(rise / 17) * 17;
            if (rise < 14) rise = 14;
            column(a, b, cx, TH - rise - 10, w, haze);
            if (r == ROWS - 1 && cx > 0 && cx < TW && s->stops < 24) {
                s->stopx[s->stops] = (int)cx;
                s->stopy[s->stops++] = (int)(TH - rise - 10);
            }
        }
    }
}

/* Wide soft glow, at quarter size: three box blurs each way */
static void blur(V3 *p, V3 *tmp, int w, int h, int r)
{
    for (int pass = 0; pass < 6; pass++) {
        int vert = pass & 1, n = vert ? h : w, m = vert ? w : h, st = vert ? w : 1;
        for (int j = 0; j < m; j++) {
            V3 *s = p + (vert ? j : j * w), *d = tmp + (vert ? j : j * w);
            V3 sum = { 0, 0, 0 };
            for (int i = -r; i < n; i++) {
                if (i + r < n) { V3 v = s[(i + r) * st]; sum.r += v.r; sum.g += v.g; sum.b += v.b; }
                if (i - r - 1 >= 0) { V3 v = s[(i - r - 1) * st]; sum.r -= v.r; sum.g -= v.g; sum.b -= v.b; }
                if (i >= 0) d[i * st] = (V3){ sum.r / (2*r+1), sum.g / (2*r+1), sum.b / (2*r+1) };
            }
        }
        V3 *t = p; p = tmp; tmp = t;
    }
}

static V3 bilerp(const V3 *p, int w, int h, float x, float y)
{
    x = clampf(x, 0, w - 1.001f); y = clampf(y, 0, h - 1.001f);
    int ix = (int)x, iy = (int)y;
    float fx = x - ix, fy = y - iy;
    const V3 *a = &p[iy * w + ix], *b = a + w;
    float k0 = (1-fx)*(1-fy), k1 = fx*(1-fy), k2 = (1-fx)*fy, k3 = fx*fy;
    return (V3){ a[0].r*k0 + a[1].r*k1 + b[0].r*k2 + b[1].r*k3,
                 a[0].g*k0 + a[1].g*k1 + b[0].g*k2 + b[1].g*k3,
                 a[0].b*k0 + a[1].b*k1 + b[0].b*k2 + b[1].b*k3 };
}

static void glow(V3 *a)
{
    enum { W = TW / 4, H = TH / 4 };
    V3 *near = calloc(W * H, sizeof(V3)), *far = malloc(W * H * sizeof(V3));
    V3 *tmp = malloc(W * H * sizeof(V3));
    if (!near || !far || !tmp) abort();
    for (int y = 0; y < TH; y++)
        for (int x = 0; x < TW; x++) {
            V3 *d = &near[y / 4 * W + x / 4], s = a[y * TW + x];
            d->r += s.r / 16; d->g += s.g / 16; d->b += s.b / 16;
        }
    memcpy(far, near, W * H * sizeof(V3));
    blur(near, tmp, W, H, 5);
    blur(far, tmp, W, H, 26);
    for (int y = 0; y < TH; y++)
        for (int x = 0; x < TW; x++) {
            V3 n = bilerp(near, W, H, (x - 1.5f) / 4, (y - 1.5f) / 4);
            V3 f = bilerp(far, W, H, (x - 1.5f) / 4, (y - 1.5f) / 4);
            V3 *d = &a[y * TW + x];
            d->r += n.r * 0.30f + f.r * 0.42f;
            d->g += n.g * 0.24f + f.g * 0.26f;
            d->b += n.b * 0.26f + f.b * 0.30f;
        }
    free(near); free(far); free(tmp);
}

static uint16_t q(float v) { return (uint16_t)(clampf(v, 0, 255) * FP + 0.5f); }

static void put_cap(void *ctx, int x, int y, float cov)
{
    ((uint8_t *)ctx)[y * BOT_W + x] = (uint8_t)(cov * 255);
}

static void destroy(Scene *s)
{
    if (!s) return;
    free(s->top_a); free(s->top_b); free(s->bot_a); free(s->bot_b); free(s->still); free(s->calm);
    free(s->mix); free(s->ph1); free(s->ph2); free(s->cap); free(s);
}

static Scene *create(int first_boot)
{
    Scene *s = calloc(1, sizeof(*s));
    V3 *a = calloc(PX, sizeof(V3)), *b = calloc(PX, sizeof(V3));
    const size_t bot = BOT_W * BOT_H;

    if (!s || !a || !b) goto fail;
    s->top_a = malloc(PX * 8); s->top_b = malloc(PX * 8);
    s->bot_a = malloc(bot * 8); s->bot_b = malloc(bot * 8);
    s->mix = malloc(bot * 8);
    s->ph1 = malloc(bot * 2); s->ph2 = malloc(bot * 2);
    if (!s->top_a || !s->top_b || !s->bot_a || !s->bot_b || !s->mix || !s->ph1 || !s->ph2)
        goto fail;

    float k = LOGO_W / 1284;
    for (int i = 0; i < 7; i++) {
        Shape sh = { 0 };
        Paint p = { .a = a, .c = i < 4 ? (V3){ 255, 78, 74 } : (V3){ 214, 216, 224 } };
        path(&sh, logo_paths[i], k, LOGO_X, LOGO_Y - 250 * k);
        fill(&sh, TW, TH, put_logo, &p);
        free(sh.e);
    }
    glow(a);
    rocks(s, a, b);

    /* Top: turn 270 degrees, as "rotation = <270>" in the Duo's device tree */
    for (int by = 0; by < TOP_NH; by += 32)
        for (int ny = by; ny < by + 32; ny++)
            for (int nx = 0; nx < TOP_NW; nx++) {
                int i = nx * TW + (TW - 1 - ny), o = (ny * TOP_NW + nx) * 4;
                uint16_t *da = s->top_a + o, *db = s->top_b + o;
                da[0] = q(a[i].b); da[1] = q(a[i].g); da[2] = q(a[i].r); da[3] = 0;
                db[0] = q(b[i].b); db[1] = q(b[i].g); db[2] = q(b[i].r); db[3] = 0;
            }

    /* Bottom: the mirror image, dimmer and cooler with distance from the hinge */
    for (int y = 0; y < BOT_H; y++) {
        float d = y / (float)BOT_H;
        float m = 0.66f - 0.30f * d;
        for (int x = 0; x < BOT_W; x++) {
            float sx = TW / 2.0f + (x + 0.5f - BOT_W / 2.0f) / DENS - 0.5f;
            float sy = TH - 1 - y / DENS;
            V3 va = bilerp(a, TW, TH, sx, sy), vb = bilerp(b, TW, TH, sx, sy);
            uint16_t *da = s->bot_a + (y * BOT_W + x) * 4, *db = s->bot_b + (y * BOT_W + x) * 4;
            da[0] = q(va.b * m * 1.06f); da[1] = q(va.g * m); da[2] = q(va.r * m); da[3] = 0;
            db[0] = q(vb.b * m * 1.06f); db[1] = q(vb.g * m); db[2] = q(vb.r * m); db[3] = 0;

            /* waves: short and flat at the hinge, longer towards you */
            float c = x - BOT_W / 2.0f, z = logf(1 + y / 150.0f), n = 1 + y / 260.0f;
            float w1 = 150 * z + 2.6f * sinf(c / (105 * n) + 3 * z) + 1.7f * sinf(c / (37 * n) + 11 * z);
            float w2 = 71 * z + 3.0f * sinf(c / (71 * n) + 4 + 7 * z) + 1.5f * sinf(c / (24 * n) - 13 * z);
            s->ph1[y * BOT_W + x] = (uint16_t)(int)(w1 * 163);
            s->ph2[y * BOT_W + x] = (uint16_t)(int)(w2 * 163);
        }
    }

    for (int i = 0; i < 1024; i++) s->sine[i] = (int16_t)(sinf(i * 6.2831853f / 1024) * 1024);
    for (int y = 0; y < 64; y++)
        for (int x = 0; x < 256; x++) s->dither[y][x] = (uint8_t)(rnd() * FP);

    s->first = first_boot;
    s->still = calloc(PX, 4); s->calm = calloc(bot, 8);
    if (!s->still || !s->calm) goto fail;
    if ((s->cap = calloc(bot, 1))) {
        Shape sh = { 0 };
        path(&sh, first_boot ? caption_path : loading_path, 1,
             (BOT_W - (first_boot ? CAPTION_W : LOADING_W)) / 2, BOT_H - 84);
        fill(&sh, BOT_W, BOT_H, put_cap, s->cap);
        free(sh.e);
    }
    free(a); free(b);
    return s;
fail:
    free(a); free(b); destroy(s);
    return NULL;
}

/* ---- per frame ---- */

/* Brightness at column x (top screen pixels): strikes, overshoots, settles */
static uint32_t gain(float x, float t, float lag, float over)
{
    float at = 0.30f + lag + 0.95f * clampf((x - 200) / 1520, 0, 1);
    float u = t - at;
    if (u <= 0) return 0;
    float g = smooth(0, 0.16f + lag, u) * (1 + over * expf(-u * 4.2f));
    return (uint32_t)(g * 4096);
}

static inline __attribute__((always_inline)) uint32_t sat8(uint32_t v) { return v > 255 ? 255 : v; }

/*
 * While loading, an ember drifts from column to column and lights the rock
 * around it. Only its surroundings are redrawn; the rest is a kept picture.
 */
#define REACH 300
static const float ember_col[3] = { 70, 168, 255 };     /* b g r */

static float ember_glow(float d) { return 1.25f * expf(-d * d / 70) + 0.34f * expf(-d / 22) + 0.07f * expf(-d / 75); }

/* the same by table, a quarter pixel fine, fading out at REACH */
static float glow_lut[REACH * 4 + 1];
static float ember_core(float d) { return glow_lut[(int)(d * 4)]; }

static void place_ember(Scene *s, const Clock *c)
{
    if (!glow_lut[0])
        for (int i = 0; i < REACH * 4; i++) glow_lut[i] = ember_glow(i / 4.0f) * (1 - i / 4.0f / REACH);
    float f = hop(&s->hop, c, s->stops, 0.55f, 60 / 72.0f / 2);
    int a = s->hop.from, b = s->hop.at;
    f = smooth(0, 1, f);
    s->ex = s->stopx[a] + (s->stopx[b] - s->stopx[a]) * f;
    s->ey = s->stopy[a] + (s->stopy[b] - s->stopy[a]) * f - 26 - 190 * f * (1 - f) + 5 * sinf(c->t * 3.1f);
    s->ek = smooth(0, 0.7f, c->logo - SCENE_END) * (0.93f + 0.07f * sinf(c->t * 9.7f) * sinf(c->t * 5.3f));
}

/* Before the logo, the rocks are only just there, breathing in the dark */
static uint32_t dusk(float t) { return (uint32_t)(4096 * smooth(0, 1.6f, t) * (0.13f + 0.035f * sinf(t * 1.9f))); }
static uint32_t max32(uint32_t a, uint32_t b) { return a > b ? a : b; }

static void intro_top(Scene *s, float t, uint32_t low, uint8_t *dst, uint32_t stride)
{
    for (int ny = 0; ny < TOP_NH; ny++) {
        uint32_t ga = gain(TW - 1 - ny, t, 0, 0.9f), gb = max32(low, gain(TW - 1 - ny, t, 0.12f, 0.7f));
        const uint16_t *a = s->top_a + (size_t)ny * TOP_NW * 4, *b = s->top_b + (size_t)ny * TOP_NW * 4;
        const uint8_t *d = s->dither[ny & 63];
        uint8_t *o = dst + (size_t)ny * stride;
        if (!ga && !gb) { memset(o, 0, TOP_NW * 4); continue; }
        for (int i = 0; i < TOP_NW * 4; i++)
            o[i] = sat8((((a[i] * ga + b[i] * gb) >> 12) + d[(i >> 2) & 255]) / FP);
    }
}

static void top(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    const uint32_t row = TOP_NW * 4;
    if (c->load < 0 && c->logo < SCENE_END) {
        intro_top(s, c->logo, dusk(c->t), dst, stride);
        return;
    }
    if (!s->still[3]) {                     /* the logo is through: keep the picture */
        intro_top(s, SCENE_END + 9, 0, s->still, row);
        s->still[3] = 1;                    /* unused fourth channel */
    }
    if (c->load >= 0) place_ember(s, c);    /* only the update screen has it */
    /* a wave of light runs through the word on the first beat of the music */
    float wave = c->cue >= 0 && c->cue < 1.6f ? 250 + c->cue * 1300 : -9999;
    for (int ny = 0; ny < TOP_NH; ny++) {
        uint8_t *o = dst + (size_t)ny * stride;
        const uint8_t *was = s->still + (size_t)ny * row;
        float u = (TW - 1 - ny - wave) / 130;
        int k = u > -3 && u < 3 ? (int)(230 * expf(-u * u)) : 0;
        if (k < 2) memcpy(o, was, row);
        else for (uint32_t i = 0; i < row; i++) o[i] = sat8(was[i] + (was[i] * k >> 8));
    }
    if (c->load < 0) return;
    for (int lx = (int)s->ex - REACH; lx < s->ex + REACH; lx++) {
        if (lx < 0 || lx >= TW) continue;
        size_t ny = TW - 1 - lx;
        for (int ly = (int)s->ey - REACH; ly < s->ey + REACH; ly++) {
            if (ly < 0 || ly >= TH) continue;
            float dx = lx - s->ex, dy = ly - s->ey, d = sqrtf(dx * dx + dy * dy);
            if (d >= REACH) continue;
            float edge = 1 - d / REACH, g = ember_core(d) * s->ek;
            const uint16_t *b = s->top_b + (ny * TOP_NW + ly) * 4;
            uint8_t *o = dst + ny * stride + ly * 4;
            /* the rock takes on the ember's colour */
            float rock = (b[0] + b[1] + b[2]) * 1.17f * edge * edge * s->ek / FP / 255;
            float n = s->dither[ly & 63][lx & 255] / (float)FP;
            for (int j = 0; j < 3; j++)
                o[j] = sat8((uint32_t)(o[j] + (g + rock) * ember_col[j] + (d < 9 ? g * 60 : 0) + n));
        }
    }
}

static void mirror(Scene *s, float t, uint32_t low, uint16_t *mix)
{
    static uint16_t ga[BOT_W * 4], gb[BOT_W * 4];

    for (int x = 0; x < BOT_W; x++) {
        float lx = TW / 2.0f + (x - BOT_W / 2) / DENS;
        for (int c = 0; c < 4; c++) {
            ga[x * 4 + c] = gain(lx, t, 0.05f, 0.8f);
            gb[x * 4 + c] = max32(low, gain(lx, t, 0.16f, 0.6f));
        }
    }
    for (int y = 0; y < BOT_H; y++) {
        const uint16_t *a = s->bot_a + y * BOT_W * 4, *b = s->bot_b + y * BOT_W * 4;
        uint16_t *m = mix + y * BOT_W * 4;
        for (int i = 0; i < BOT_W * 4; i++)
            m[i] = ((uint32_t)a[i] * ga[i] + (uint32_t)b[i] * gb[i]) >> 12;
    }
}

static void mirror_ember(Scene *s)
{
    float cx = BOT_W / 2 + (s->ex - TW / 2) * DENS, cy = (TH - s->ey) * DENS, reach = REACH * DENS;
    for (int y = cy > reach ? (int)(cy - reach) : 0; y < BOT_H && y < cy + reach; y++)
        for (int x = cx > reach ? (int)(cx - reach) : 0; x < BOT_W && x < cx + reach; x++) {
            float dx = x - cx, dy = y - cy, d = sqrtf(dx * dx + dy * dy) / DENS;
            if (d >= REACH) continue;
            float edge = 1 - d / REACH, g = ember_core(d) * s->ek * 0.62f;
            const uint16_t *b = s->bot_b + (y * BOT_W + x) * 4;
            uint16_t *m = s->mix + (y * BOT_W + x) * 4;
            float rock = (b[0] + b[1] + b[2]) * 1.17f * edge * edge * s->ek / 255;
            for (int j = 0; j < 3; j++) m[j] += (uint16_t)((g * FP + rock) * ember_col[j]);
        }
}

static void bottom(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    float t = c->t;
    if (c->load < 0 && c->logo < SCENE_END) mirror(s, c->logo, dusk(t), s->mix);
    else {
        if (!s->calm[3]) {                  /* first loading frame */
            mirror(s, SCENE_END + 9, 0, s->calm);
            s->calm[3] = 1;                 /* unused fourth channel */
        }
        memcpy(s->mix, s->calm, BOT_W * BOT_H * 8);
        if (c->load >= 0) mirror_ember(s);
    }

    /* The water starts restless and calms down to an easy swell */
    float travel = 1.5f * (1 - expf(-t / 1.5f)) + 0.22f * t;
    uint32_t t1 = (uint32_t)(int)(-travel * 2300), t2 = (uint32_t)(int)(travel * 1500);
    float rough = 0.34f + 2.0f * smooth(0.1f, 0.6f, c->logo) * (1 - smooth(0.8f, 3.6f, c->logo));
    uint32_t cap = (uint32_t)(150 * (s->first ? smooth(1.6f, 2.4f, t) :
        c->load < 0 ? 0 : smooth(0, 0.8f, c->logo - SCENE_END) * (0.72f + 0.28f * sinf(t * 2.6f))));

    /* the update screen writes on darker water */
    float dark = splash_update ? smooth(0.3f, 1.4f, t) : 0;
    if (splash_update || splash_note) cap = 0;

    for (int y = 0; y < BOT_H; y++) {
        uint32_t dim = (uint32_t)(256 * (1 - dark * (0.3f + 0.6f * smooth(60, 330, y))));
        const uint16_t *p1 = s->ph1 + y * BOT_W, *p2 = s->ph2 + y * BOT_W;
        const uint8_t *d = s->dither[y & 63];
        uint8_t *o = dst + (size_t)y * stride;
        float far = y / (float)BOT_H;
        int amp = (int)((1.2f + 17 * far) * rough * 64), side = (int)((0.5f + 3.2f * far) * rough * 64);
        for (int x = 0; x < BOT_W; x++) {
            int s1 = s->sine[(p1[x] + t1) & 1023], s2 = s->sine[(p2[x] + t2) & 1023];
            int sy = y + ((s1 * 5 + s2 * 6) / 8 * amp) / 65536;
            int sx = x + (s2 * side) / 65536;
            sy = sy < 0 ? -sy : sy >= BOT_H ? BOT_H - 1 : sy;
            sx = sx < 0 ? 0 : sx >= BOT_W ? BOT_W - 1 : sx;
            const uint16_t *m = s->mix + (sy * BOT_W + sx) * 4;
            uint32_t k = (256 + (s1 * 5 >> 7)) * dim >> 8;  /* wave faces catch or lose light */
            uint32_t n = d[x & 255];
            o[x * 4 + 0] = sat8(((m[0] * k >> 8) + n) / FP);
            o[x * 4 + 1] = sat8(((m[1] * k >> 8) + n) / FP);
            o[x * 4 + 2] = sat8(((m[2] * k >> 8) + n) / FP);
            o[x * 4 + 3] = 0;
        }
        if (s->cap && cap) {
            const uint8_t *cv = s->cap + y * BOT_W;
            for (int x = 0; x < BOT_W; x++)
                if (cv[x]) for (int i = 0; i < 3; i++) {
                    uint32_t al = cv[x] * cap / 255;
                    o[x * 4 + i] = (o[x * 4 + i] * (255 - al) + 235 * al) / 255;
                }
        }
    }
    if (splash_update) sans_screen(splash_update, t, dst, stride);
    else if (splash_note) sans_note(splash_note, t, dst, stride);
}

const Style style_smooth = { "smooth", 20, create, top, bottom, destroy };
