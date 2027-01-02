/* SPDX-License-Identifier: GPL-2.0 */
/* Anti-aliased polygons and the bit of SVG that logo.h and caption.h use */
#ifndef RASTER_H
#define RASTER_H
#include <ctype.h>
#include <math.h>
#include <stdlib.h>
#include "scene.h"

static inline float clampf(float v, float a, float b) { return v < a ? a : v > b ? b : v; }

/* ---- polygon fill: 4 sub-scanlines, exact horizontal coverage, even-odd ---- */

typedef struct { float x0, y0, x1, y1; } Edge;
typedef struct { Edge *e; int n, cap; } Shape;

static void edge(Shape *s, float x0, float y0, float x1, float y1)
{
    if (s->n == s->cap) {
        s->cap = s->cap ? s->cap * 2 : 256;
        s->e = realloc(s->e, s->cap * sizeof(Edge));
        if (!s->e) abort();
    }
    s->e[s->n++] = (Edge){ x0, y0, x1, y1 };
}

static int cmpf(const void *a, const void *b)
{
    float d = *(const float *)a - *(const float *)b;
    return (d > 0) - (d < 0);
}

/* Calls put() for every touched pixel with its coverage */
typedef void (*Put)(void *ctx, int x, int y, float cov);

static void fill(const Shape *s, int w, int h, Put put, void *ctx)
{
    static float cov[TOP_NH + 2], xs[256];
    float y0 = 1e9f, y1 = -1e9f;

    for (int i = 0; i < s->n; i++) {
        y0 = fminf(y0, fminf(s->e[i].y0, s->e[i].y1));
        y1 = fmaxf(y1, fmaxf(s->e[i].y0, s->e[i].y1));
    }
    for (int y = (int)clampf(floorf(y0), 0, h); y < (int)clampf(ceilf(y1), 0, h); y++) {
        int lo = w, hi = -1;
        for (int k = 0; k < 4; k++) {
            float sy = y + (k + 0.5f) / 4;
            int n = 0;
            for (int i = 0; i < s->n && n < 256; i++) {
                const Edge *e = &s->e[i];
                if ((e->y0 <= sy) != (e->y1 <= sy))
                    xs[n++] = e->x0 + (sy - e->y0) * (e->x1 - e->x0) / (e->y1 - e->y0);
            }
            qsort(xs, n, sizeof(float), cmpf);
            for (int i = 0; i + 1 < n; i += 2) {
                float a = clampf(xs[i], 0, w), b = clampf(xs[i + 1], 0, w);
                if (b <= a) continue;
                int ia = (int)a, ib = (int)b;
                if (ib >= w) ib = w - 1;
                if (ia >= w) ia = w - 1;
                if (ia < lo) lo = ia;
                if (ib > hi) hi = ib;
                for (int x = ia; x <= ib; x++)
                    cov[x] += (fminf(b, x + 1) - fmaxf(a, x)) / 4;
            }
        }
        for (int x = lo; x <= hi; x++) {
            if (cov[x] > 0.002f) put(ctx, x, y, fminf(cov[x], 1));
            cov[x] = 0;
        }
    }
}

/* SVG path subset used by logo.h and caption.h: M L H V C Z, absolute */
static void path(Shape *s, const char *p, float k, float ox, float oy)
{
    float x = 0, y = 0, sx = 0, sy = 0, v[6];
    char c = 'M';

    for (;;) {
        while (isspace((unsigned char)*p) || *p == ',') p++;
        if (!*p) break;
        if (isalpha((unsigned char)*p)) c = *p++;
        if (c == 'Z' || c == 'z') {
            edge(s, x, y, sx, sy);
            x = sx; y = sy;
            continue;
        }
        int n = c == 'C' ? 6 : (c == 'H' || c == 'V') ? 1 : 2;
        for (int i = 0; i < n; i++) {
            char *end;
            while (isspace((unsigned char)*p) || *p == ',') p++;
            v[i] = strtof(p, &end);
            if (end == p) return;
            p = end;
        }
        if (c == 'H') { v[1] = y; v[0] = v[0] * k + ox; }
        else if (c == 'V') { v[1] = v[0] * k + oy; v[0] = x; }
        else for (int i = 0; i < n; i++) v[i] = v[i] * k + (i & 1 ? oy : ox);

        if (c == 'M') { sx = v[0]; sy = v[1]; c = 'L'; }
        else if (c == 'C') {
            float px = x, py = y;
            for (int i = 1; i <= 16; i++) {
                float t = i / 16.0f, m = 1 - t;
                float qx = m*m*m*x + 3*m*m*t*v[0] + 3*m*t*t*v[2] + t*t*t*v[4];
                float qy = m*m*m*y + 3*m*m*t*v[1] + 3*m*t*t*v[3] + t*t*t*v[5];
                edge(s, px, py, qx, qy);
                px = qx; py = qy;
            }
            v[0] = v[4]; v[1] = v[5];
        } else edge(s, x, y, v[0], v[1]);
        x = v[0]; y = v[1];
    }
}
#endif
