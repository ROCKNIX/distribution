// SPDX-License-Identifier: GPL-2.0
/*
 * The original ROCKNIX splash, on both screens: the logo in the middle at 60%
 * of the width, and what init writes to the console in the lower left corner,
 * in the console's own font. Nothing moves and nothing sounds.
 */
#include <stdio.h>
#include <string.h>
#include "scene.h"
#include "update.h"
#include "raster.h"
#include "logo.h"
#include "spleen.h"

#define ISSUE "/sysroot/etc/issue"
#define ROWS 6

struct Scene { uint32_t *top, *bot; };      /* finished pictures, native */

/* A screen as it is looked at; turned: 270 degrees, like the top panel */
typedef struct { uint32_t *px; int w, h, turned; uint32_t ink; } Page;

static void set(const Page *p, int x, int y, uint32_t c)
{
    if (x < 0 || y < 0 || x >= p->w || y >= p->h) return;
    if (p->turned) p->px[(size_t)(p->w - 1 - x) * p->h + y] = c;
    else p->px[(size_t)y * p->w + x] = c;
}

static void put(void *ctx, int x, int y, float cov)
{
    const Page *p = ctx;
    uint32_t c = p->ink;
    set(p, x, y, (uint32_t)((c >> 16) * cov) << 16 | (uint32_t)((c >> 8 & 255) * cov) << 8 | (uint32_t)((c & 255) * cov));
}

static void page(uint32_t *px, int w, int h, int turned, char rows[ROWS][96], int n)
{
    float k = w * 0.6f / 1284;
    for (int i = 0; i < 7; i++) {
        Shape s = { 0 };
        Page p = { px, w, h, turned, i < 4 ? 0xff5555 : 0x555555 };
        path(&s, logo_paths[i], k, (w - 1284 * k) / 2, (h - 500 * k) / 2);
        fill(&s, w, h, put, &p);
        free(s.e);
    }
    Page p = { px, w, h, turned, 0 };
    for (int r = 0; r < n; r++)
        for (int i = 0; rows[r][i]; i++) {
            int c = rows[r][i];
            if (c < 32 || c > 126) c = '?';
            for (int y = 0; y < 24; y++)
                for (int x = 0; x < 12; x++)
                    if (spleen[c - 32][y] >> (11 - x) & 1)
                        set(&p, i * 12 + x, h - (n - r) * 24 + y, 0xaaaaaa);
        }
}

static void destroy(Scene *s)
{
    if (!s) return;
    free(s->top); free(s->bot); free(s);
}

static Scene *create(int first_boot)
{
    char rows[ROWS][96] = { { 0 } };
    int n = 0;
    Scene *s = calloc(1, sizeof(*s));
    if (!s) return NULL;
    s->top = calloc(TOP_NW * TOP_NH, 4);
    s->bot = calloc(BOT_W * BOT_H, 4);
    if (!s->top || !s->bot) { destroy(s); return NULL; }

    if (!splash_update) {       /* the update has a screen of its own */
        FILE *f = fopen(ISSUE, "r");
        if (f) {
            while (n < ROWS - 3 && fgets(rows[n], sizeof(rows[n]), f)) {
                rows[n][strcspn(rows[n], "\r\n")] = 0;
                if (rows[n][0]) n++;
            }
            fclose(f);
        }
        if (splash_note) snprintf(rows[n++], sizeof(rows[0]), "... %s", splash_note);
        rows[n++][0] = 0;
        strcpy(rows[n++], first_boot ? "==> Initializing, please wait..." : "==> Loading, please wait...");
    }
    page(s->top, TOP_NH, TOP_NW, 1, rows, n);
    if (!splash_update) page(s->bot, BOT_W, BOT_H, 0, rows, n);
    return s;
}

static void copy(const uint32_t *px, int w, int h, uint8_t *dst, uint32_t stride)
{
    for (int y = 0; y < h; y++) memcpy(dst + (size_t)y * stride, px + (size_t)y * w, w * 4);
}

static void top(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    (void)c;
    copy(s->top, TOP_NW, TOP_NH, dst, stride);
}

static void bottom(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    copy(s->bot, BOT_W, BOT_H, dst, stride);
    if (splash_update) sans_screen(splash_update, c->t, dst, stride);
}

const Style style_classic = { "classic", 10, create, top, bottom, destroy };
