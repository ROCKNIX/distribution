// SPDX-License-Identifier: GPL-2.0
/* Just the name on black, and a quiet loading screen below it */
#include <string.h>
#include "scene.h"
#include "raster.h"
#include "logo.h"
#include "caption.h"
#include "update.h"

#define LOGO_W 1100.0f

struct Scene {
    uint8_t *logo;              /* 4 bytes per pixel, native */
    uint8_t *text;              /* coverage */
};

typedef struct { uint8_t *px; uint8_t r, g, b; } Ink;

static void put_logo(void *ctx, int x, int y, float cov)
{
    const Ink *k = ctx;
    /* turned 270 degrees, as "rotation = <270>" in the Duo's device tree */
    uint8_t *o = k->px + ((size_t)(TOP_NH - 1 - x) * TOP_NW + y) * 4;
    o[0] = (uint8_t)(k->b * cov); o[1] = (uint8_t)(k->g * cov); o[2] = (uint8_t)(k->r * cov);
}

static void put_text(void *ctx, int x, int y, float cov) { ((uint8_t *)ctx)[y * BOT_W + x] = (uint8_t)(cov * 255); }

static void destroy(Scene *s)
{
    if (!s) return;
    free(s->logo); free(s->text); free(s);
}

static Scene *create(int first_boot)
{
    Scene *s = calloc(1, sizeof(*s));
    if (!s) return NULL;
    s->logo = calloc(TOP_NW * TOP_NH, 4);
    s->text = calloc(BOT_W * BOT_H, 1);
    if (!s->logo || !s->text) { destroy(s); return NULL; }

    float k = LOGO_W / 1284;
    for (int i = 0; i < 7; i++) {
        Shape sh = { 0 };
        Ink ink = i < 4 ? (Ink){ s->logo, 255, 85, 85 } : (Ink){ s->logo, 255, 255, 255 };
        path(&sh, logo_paths[i], k, (TOP_NH - LOGO_W) / 2, TOP_NW / 2 - 250 * k);
        fill(&sh, TOP_NH, TOP_NW, put_logo, &ink);
        free(sh.e);
    }
    Shape sh = { 0 };
    path(&sh, first_boot ? caption_path : loading_path, 1,
         (BOT_W - (first_boot ? CAPTION_W : LOADING_W)) / 2, BOT_H / 2 - 22);
    fill(&sh, BOT_W, BOT_H, put_text, s->text);
    free(sh.e);
    return s;
}

static int fade(float t, float from) { return (int)(256 * clampf((t - from) / 0.6f, 0, 1)); }

static void top(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    int k = fade(c->t, 0.1f);
    for (int y = 0; y < TOP_NH; y++) {
        const uint8_t *a = s->logo + (size_t)y * TOP_NW * 4;
        uint8_t *o = dst + (size_t)y * stride;
        for (int i = 0; i < TOP_NW * 4; i++) o[i] = (uint8_t)(a[i] * k >> 8);
    }
}

static void bottom(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    if (splash_update) {
        for (int y = 0; y < BOT_H; y++) memset(dst + (size_t)y * stride, 0, BOT_W * 4);
        sans_screen(splash_update, c->t, dst, stride);
        return;
    }
    int k = fade(c->t, 0.7f);
    for (int y = 0; y < BOT_H; y++) {
        const uint8_t *a = s->text + y * BOT_W;
        uint8_t *o = dst + (size_t)y * stride;
        for (int x = 0; x < BOT_W; x++) o[x * 4] = o[x * 4 + 1] = o[x * 4 + 2] = (uint8_t)(a[x] * k * 200 >> 16);
    }
    /* three dots that take turns */
    for (int i = 0; i < 3; i++) {
        float cx = BOT_W / 2 + (i - 1) * 34, cy = BOT_H / 2 + 34;
        float on = 0.22f + 0.78f * powf(0.5f + 0.5f * cosf(c->t * 4.6f - i * 1.1f), 2);
        for (int y = (int)cy - 9; y < cy + 9; y++)
            for (int x = (int)cx - 9; x < cx + 9; x++) {
                float d = hypotf(x + 0.5f - cx, y + 0.5f - cy);
                uint8_t v = (uint8_t)(clampf(7 - d, 0, 1) * on * k * 235 / 256);
                uint8_t *o = dst + (size_t)y * stride + x * 4;
                o[0] = o[1] = o[2] = v;
            }
    }
    if (splash_note) sans_note(splash_note, c->t, dst, stride);
}

const Style style_plain = { "plain", 20, create, top, bottom, destroy };
