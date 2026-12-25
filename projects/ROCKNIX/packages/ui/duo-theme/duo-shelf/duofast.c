/* duofast: whole rounded shapes in one SDL call (duo-shelf helper).
 * SDL is not linked: the drawer hands over two SDL function pointers. */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>

typedef struct { int x, y, w, h; } Rect;
typedef int (*set_col_fn)(void *, uint8_t, uint8_t, uint8_t, uint8_t);
typedef int (*fill_fn)(void *, const Rect *, int);

static set_col_fn set_col;
static fill_fn fill_rects;
static Rect *buf;
static int cap, cnt;

int duo_init(void *set_col_ptr, void *fill_rects_ptr)
{
    set_col = (set_col_fn)set_col_ptr;
    fill_rects = (fill_fn)fill_rects_ptr;
    return set_col != NULL && fill_rects != NULL;
}

static int room(int need)
{
    if (need > cap) {
        Rect *b = realloc(buf, sizeof(Rect) * (size_t)need);
        if (!b)
            return 0;
        buf = b;
        cap = need;
    }
    return 1;
}

static void add(int x, int y, int w, int h)
{
    if (w <= 0 || h <= 0)
        return;
    buf[cnt].x = x; buf[cnt].y = y; buf[cnt].w = w; buf[cnt].h = h;
    cnt++;
}

/* like add, but grows the rectangle at *last when it continues it */
static void add_run(int x, int y, int w, int h, int *last)
{
    if (w <= 0 || h <= 0)
        return;
    if (*last >= 0) {
        Rect *p = &buf[*last];
        if (p->x == x && p->w == w && p->y + p->h == y) {
            p->h += h;
            return;
        }
    }
    add(x, y, w, h);
    *last = cnt - 1;
}

static void flush(void *ren, int r, int g, int b, int a)
{
    if (cnt > 0) {
        set_col(ren, (uint8_t)r, (uint8_t)g, (uint8_t)b, (uint8_t)a);
        fill_rects(ren, buf, cnt);
    }
    cnt = 0;
}

static int inset(int r, int k)
{
    if (k >= r)
        return 0;
    double dy = r - k - 0.5;
    return r - (int)lrint(sqrt((double)r * r - dy * dy));
}

static int clamp_r(int r, int w, int h)
{
    int m = w / 2 < h / 2 ? w / 2 : h / 2;
    if (r > m)
        r = m;
    return r < 0 ? 0 : r;
}

static void rounded_core(void *ren, int r, int g, int b, int a,
                         int x, int y, int w, int h, int rad)
{
    rad = clamp_r(rad, w, h);
    if (!room(2 * rad + 4))
        return;
    cnt = 0;
    if (rad == 0) {
        add(x, y, w, h);
    } else {
        add(x, y + rad, w, h - 2 * rad);
        for (int k = 0; k < rad; k++) {
            int in = inset(rad, k);
            add(x + in, y + k, w - 2 * in, 1);
            add(x + in, y + h - 1 - k, w - 2 * in, 1);
        }
    }
    flush(ren, r, g, b, a);
}

static void outline_core(void *ren, int r, int g, int b, int a,
                         int x, int y, int w, int h, int rad, int t)
{
    if (t < 1)
        t = 1;
    rad = clamp_r(rad, w, h);
    int ri = rad - t > 0 ? rad - t : 0;
    if (h <= 0 || !room(2 * h + 8))
        return;
    cnt = 0;
    int lf = -1, ll = -1, lr = -1;
    for (int k = 0; k < h; k++) {
        int kk = k < h - 1 - k ? k : h - 1 - k;
        int ia = inset(rad, kk);
        if (kk < t) {
            add_run(x + ia, y + k, w - 2 * ia, 1, &lf);
            continue;
        }
        int ib = t + inset(ri, kk - t);
        add_run(x + ia, y + k, ib - ia, 1, &ll);
        add_run(x + w - ib, y + k, ib - ia, 1, &lr);
    }
    flush(ren, r, g, b, a);
}

void duo_rounded(void *ren, int r, int g, int b, int a,
                 int x, int y, int w, int h, int rad)
{
    rounded_core(ren, r, g, b, a, x, y, w, h, rad);
}

void duo_outline(void *ren, int r, int g, int b, int a,
                 int x, int y, int w, int h, int rad, int t)
{
    outline_core(ren, r, g, b, a, x, y, w, h, rad, t);
}

void duo_glow(void *ren, int r, int g, int b,
              int x, int y, int w, int h, int rad, int size, int strength)
{
    int steps = size < 1 ? 1 : size;
    for (int s = steps; s > 0; s--) {
        int a = (int)(strength * pow(1.0 - s / (steps + 1.0), 1.6));
        if (a > 0)
            outline_core(ren, r, g, b, a, x - s, y - s, w + 2 * s,
                         h + 2 * s, rad + s, 1);
    }
}

void duo_glow_in(void *ren, int r, int g, int b,
                 int x, int y, int w, int h, int rad, int size, int strength)
{
    int steps = size < 1 ? 1 : size;
    for (int s = 0; s < steps; s++) {
        int a = (int)(strength * pow(1.0 - s / (double)steps, 1.6));
        if (a > 0 && w - 2 * s > 2 && h - 2 * s > 2)
            outline_core(ren, r, g, b, a, x + s, y + s, w - 2 * s,
                         h - 2 * s, rad - s > 0 ? rad - s : 0, 1);
    }
}

/* ---- duo_edge_glow: a glow that follows the shape of the opaque pixels */
#include <stdint.h>
#include <stdlib.h>
#include <math.h>

int duo_edge_glow(const void *src, int sp, void *dst, int dp,
                  int w, int h, int ring)
{
    if (!src || !dst || w < 1 || h < 1 || ring < 1)
        return -1;
    int *d = malloc((size_t)w * (size_t)h * sizeof(int));
    int n = ring * 3 + 1;
    int *lut = malloc((size_t)n * sizeof(int));
    if (!d || !lut) {
        free(d);
        free(lut);
        return -1;
    }
    for (int k = 0; k < n; k++) {
        double dd = k / 3.0;
        lut[k] = dd >= ring ? 0 : (int)(255.0 * pow(1.0 - dd / ring, 1.6));
    }
    const int INF = 1 << 28;
    for (int y = 0; y < h; y++) {
        const uint32_t *s = (const uint32_t *)((const char *)src + (size_t)y * sp);
        for (int x = 0; x < w; x++)
            d[y * w + x] = (s[x] >> 24) >= 128 ? INF : 0;
    }
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            int i = y * w + x, v = d[i], t;
            if (!v)
                continue;
            t = (y > 0 ? d[i - w] : 0) + 3;
            if (t < v) v = t;
            t = (x > 0 ? d[i - 1] : 0) + 3;
            if (t < v) v = t;
            t = (y > 0 && x > 0 ? d[i - w - 1] : 0) + 4;
            if (t < v) v = t;
            t = (y > 0 && x < w - 1 ? d[i - w + 1] : 0) + 4;
            if (t < v) v = t;
            d[i] = v;
        }
    for (int y = h - 1; y >= 0; y--)
        for (int x = w - 1; x >= 0; x--) {
            int i = y * w + x, v = d[i], t;
            if (!v)
                continue;
            t = (y < h - 1 ? d[i + w] : 0) + 3;
            if (t < v) v = t;
            t = (x < w - 1 ? d[i + 1] : 0) + 3;
            if (t < v) v = t;
            t = (y < h - 1 && x < w - 1 ? d[i + w + 1] : 0) + 4;
            if (t < v) v = t;
            t = (y < h - 1 && x > 0 ? d[i + w - 1] : 0) + 4;
            if (t < v) v = t;
            d[i] = v;
        }
    for (int y = 0; y < h; y++) {
        uint32_t *o = (uint32_t *)((char *)dst + (size_t)y * dp);
        for (int x = 0; x < w; x++) {
            int v = d[y * w + x] - 3, a = 0;
            if (v >= 0 && v < n)
                a = lut[v];
            o[x] = a > 0 ? ((uint32_t)a << 24) | 0x00FFFFFFu : 0u;
        }
    }
    free(d);
    free(lut);
    return 0;
}
