// SPDX-License-Identifier: GPL-2.0
/*
 * A tiny island in the sky that puts itself together cube by cube, with a mill,
 * a lit house and pink trees. The logo stacks up over it. Its stream drops off
 * the edge, through the hinge, into the crystal cave inside the island.
 */
#include "pix.h"

#define N 24                        /* the island is N x N */
#define DEEP 9                      /* and this deep below the grass */
#define HIGH 16
#define M 20                        /* the cave */
#define MH 15

typedef struct { uint8_t x, y; int8_t z; uint8_t kind, when; } Cube;
struct Scene {
    Cube isle[4000], cave[4000];
    int n, m;
    uint32_t sky[TW * TH], dark[BW * BH];
    float lit[4000][3];             /* how much each crystal lights a cube */
    uint32_t top[TW * TH], bot[BW * BH];
    int first;
};

enum { NONE, GRASS, SOIL, ROCK, SAND, WATER, TRUNK, PINK, WALLS, ROOF, GLASS, BEAM, PATH, FLOWER, CYAN, ROSE, GOLD, DARK, MOSS, KINDS };
/* top, left and right side of each */
static const uint32_t skin[KINDS][3] = {
    { 0, 0, 0 }, { 0x7ee0b0, 0x3fae94, 0x2c8a84 }, { 0xc49ac8, 0x9a6cae, 0x744c90 }, { 0xa8a4d0, 0x7a74ac, 0x565088 },
    { 0xffeac0, 0xe8c49a, 0xc89c84 }, { 0x8cecff, 0x54c0f0, 0x3a94d8 }, { 0x9a6a7c, 0x7c4c66, 0x5c3450 }, { 0xffb0c8, 0xf4809c, 0xd05c88 },
    { 0xfff8ec, 0xecdcd8, 0xc4b4c4 }, { 0xff9468, 0xe86c54, 0xb84c50 }, { 0xfff4b0, 0xffe27c, 0xffc85c }, { 0xb88a8c, 0x946472, 0x6c445c },
    { 0xf4dcd0, 0xd0b0b0, 0xa88a98 }, { 0xfff078, 0xffd048, 0xe8a040 },
    { 0xc8ffff, 0x5ce4f4, 0x34b0e0 }, { 0xffd4f8, 0xff80d8, 0xcc50c0 }, { 0xfff8c0, 0xffd45c, 0xf09c3c }, { 0x6c649c, 0x4c447c, 0x383062 }, { 0x64a8a0, 0x3c7c80, 0x2c5c6c },
};

/* One cube: hw = half its width; the top is a hw x 2 wide, hw tall lozenge */
static void cube(const Pic *p, int sx, int sy, int hw, int hh, const uint32_t c[3])
{
    for (int x = -hw; x < hw; x++) {
        int a = x < 0 ? -x - 1 : x, d = (hw - a) / 2 + ((hw - a) & 1), X = sx + x;      /* half the height of the top here */
        if (X < 0 || X >= p->w) continue;
        for (int y = -d; y < d + hh; y++) {
            int Y = sy + y;
            if (Y < 0 || Y >= p->h) continue;
            uint32_t o = y < d ? c[0] : x < 0 ? c[1] : c[2];
            if (y == -d || (y == d && x < 0)) o = mix(o, 0xffffff, 3);
            else if (y == d + hh - 1) o = scale(o, 226);
            p->px[Y * p->w + X] = o;
        }
    }
}

static uint8_t box3[N + 2][N + 2][DEEP + HIGH + 2];         /* only while building */
#define AT(x, y, z) box3[(x) + 1][(y) + 1][(z) + DEEP + 1]
static void set(int x, int y, int z, int k) { if (x >= 0 && y >= 0 && x < N && y < N && z >= -DEEP && z < HIGH) AT(x, y, z) = (uint8_t)k; }

static int by_place(const void *a, const void *b)
{
    const Cube *p = a, *q = b;
    int i = p->x + p->y + p->z, j = q->x + q->y + q->z;      /* back to front, bottom to top */
    return i != j ? i - j : p->z != q->z ? p->z - q->z : p->x - q->x;
}

static int collect(Cube *out, int size, int zmax, int cave)
{
    int n = 0;
    for (int x = 0; x < size; x++) for (int y = 0; y < size; y++) for (int z = -DEEP; z < zmax; z++) {
        int k = AT(x, y, z);
        if (!k || (AT(x + 1, y, z) && AT(x, y + 1, z) && AT(x, y, z + 1)) || n >= 4000) continue;
        float r = hypotf(x - size / 2, y - size / 2);
        int w = cave ? 0 : (int)(z < 0 ? (DEEP + z) * 5 + r * 1.5f : z < 3 ? 48 + r * 2.4f : 78 + z * 3 + r) + rnd(x * 31 + z, y, 14);
        out[n++] = (Cube){ (uint8_t)x, (uint8_t)y, (int8_t)z, (uint8_t)k, (uint8_t)w };
    }
    qsort(out, (size_t)n, sizeof(*out), by_place);
    return n;
}

static void tree(int x, int y, int z, int h, int r)
{
    for (int k = 0; k < h; k++) set(x, y, z + k, TRUNK);
    for (int a = -r; a <= r; a++) for (int b = -r; b <= r; b++) for (int k = -1; k <= r; k++)
        if (a * a + b * b + k * k * 1.6f <= r * r + .8f && rnd(x + a, y * 7 + b + k * 13, 9)) set(x + a, y + b, z + h + k, PINK);
}

static void island(Scene *s)
{
    memset(box3, 0, sizeof(box3));
    for (int x = 0; x < N; x++) for (int y = 0; y < N; y++) {
        float r = hypotf(x - 11.5f, y - 11.5f) + (mist(x * .3f, y * .3f) - .5f) * 3.4f;
        if (r > 11.4f) continue;
        int h = 1 + (int)(2.6f * mist(x * .16f + 5, y * .16f)) + (x + y < 15 ? 1 : 0), stream = abs(x - y) < 2 && x + y > 20;
        if (hypotf(x - 11, y - 10) < 3.2f) stream = 1;
        if (stream) h = 1;
        for (int z = -DEEP; z <= h; z++) {
            float in = 11.6f * powf((z + DEEP + 1.6f) / (DEEP + 1.6f), .62f);
            if (z < 0 && r > in + mist(x * .5f, y * .5f + z) * 2 - 1.2f) continue;
            AT(x, y, z) = z == h ? (stream ? WATER : r > 10 && rnd(x, y, 3) ? SAND : GRASS) : z > -2 ? SOIL : (z + x * 3 + y) % 11 == 0 ? DARK : ROCK;
        }
        if (!stream && r < 10 && rnd(x, y, 17) == 0) set(x, y, h + 1, FLOWER);
    }
#define GROUND(x, y, v) int v = HIGH - 1; while (v > -DEEP && !AT(x, y, v)) v--
    /* a house, on its own even spot */
    for (int x = 16; x < 21; x++) for (int y = 9; y < 14; y++) {
        for (int z = 4; z < HIGH; z++) set(x, y, z, NONE);
        for (int z = 1; z < 3; z++) set(x, y, z, SOIL);
        set(x, y, 3, PATH);
        for (int z = 4; z < 7; z++) if (x == 16 || x == 20 || y == 9 || y == 13) set(x, y, z, (y == 13 && x == 18 && z < 6) ? BEAM : (z == 5 && ((x + y) & 1) && !(x == 16 && y == 9)) ? GLASS : WALLS);
    }
    for (int k = 0; k < 4; k++) for (int x = 15 + k; x < 22 - k; x++) for (int y = 8; y < 15; y++) set(x, y, 7 + k, ROOF);
    /* the tower of the mill; the sails are drawn on their own */
    for (int z = 2; z < 12; z++) for (int x = 3; x < 8; x++) for (int y = 9; y < 14; y++) {
        int in = z < 6 ? 0 : 1;
        if (x >= 3 + in && x < 8 - in && y >= 9 + in && y < 14 - in) set(x, y, z, z == 6 && x == 7 - in && y == 11 ? GLASS : z == 5 ? BEAM : WALLS);
    }
    for (int k = 0; k < 3; k++) for (int x = 3 + k; x < 8 - k; x++) for (int y = 9 + k; y < 14 - k; y++) set(x, y, 12 + k, ROOF);
    { GROUND(16, 4, z); tree(16, 4, z + 1, 4, 3); }
    { GROUND(7, 4, z); tree(7, 4, z + 1, 3, 2); }
    { GROUND(6, 18, z); tree(6, 18, z + 1, 3, 2); }
    { GROUND(12, 19, z); tree(12, 19, z + 1, 2, 2); }
    s->n = collect(s->isle, N, HIGH, 0);
}

static const uint8_t gems[][4] = { { 4, 4, 9, CYAN }, { 13, 3, 6, ROSE }, { 3, 12, 7, GOLD }, { 16, 9, 4, CYAN }, { 9, 2, 4, GOLD }, { 2, 8, 4, ROSE }, { 5, 16, 3, CYAN }, { 17, 15, 3, ROSE } };

static void cave(Scene *s)
{
    memset(box3, 0, sizeof(box3));
    for (int x = 0; x < M; x++) for (int y = 0; y < M; y++) {
        float r = hypotf(x - 11, y - 11);
        int pool = r < 4.6f + mist(x * .6f, y * .6f), h = pool ? -1 : (int)(1.7f * mist(x * .3f, y * .3f + 4));
        for (int z = -3; z <= h; z++) AT(x, y, z) = z == h ? (pool ? WATER : rnd(x, y, 6) == 0 ? MOSS : ROCK) : DARK;
        if (x < 1 || y < 1) {
            int t = MH - (int)(3 * mist((x + y) * .4f, x < 1)) - (x + y) / 5;
            for (int z = 0; z < t; z++) AT(x, y, z) = rnd(x + y * 3, z, 8) == 0 ? ROCK : rnd(x + y, z / 2, 9) == 0 ? MOSS : DARK;
        } else if ((x < 3 || y < 3) && mist(x * .5f, y * .5f) > .45f) set(x, y, 1, ROCK);
    }
    for (int i = 0; i < LEN(gems); i++) {                       /* crystals: a tall one and its children */
        int x = gems[i][0], y = gems[i][1], h = gems[i][2], k = gems[i][3];
        for (int z = 0; z < h; z++) set(x, y, z + 1, k);
        for (int z = 0; z < h * 2 / 3; z++) { set(x + 1, y, z + 1, k); if (z < h / 2) set(x, y + 1, z + 1, k); }
        if (h > 5) for (int z = 0; z < h / 3; z++) { set(x + 1, y + 1, z + 1, k); set(x + 2, y, z + 1, k); }
    }
    s->m = collect(s->cave, M, HIGH, 1);
    for (int i = 0; i < s->m; i++) for (int g = 0; g < LEN(gems); g++) {
        const Cube *q = &s->cave[i];
        float a = q->x - gems[g][0], b = q->y - gems[g][1], z = q->z - gems[g][2] * .5f, d = a * a + b * b + z * z * .5f;
        s->lit[i][gems[g][3] - CYAN] += gems[g][2] * 1.5f / (5 + d);
    }
}

static void destroy(Scene *s) { free(s); }
static Scene *create(int first_boot)
{
    static const uint32_t c_sky[] = { 0x5a78d8, 0x7c9cec, 0xa4c0f8, 0xccd8fc, 0xf0dcf4, 0xffdcdc, 0xffeccc };
    static const uint32_t c_dark[] = { 0x120e2a, 0x1c163c, 0x2a2050 };
    Scene *s = calloc(1, sizeof(*s));
    if (!s) return NULL;
    s->first = first_boot;
    for (int y = 0; y < TH; y++) for (int x = 0; x < TW; x++) s->sky[y * TW + x] = ramp(c_sky, 7, y * 112 / TH - 6, x, y);
    for (int y = 0; y < BH; y++) for (int x = 0; x < BW; x++) s->dark[y * BW + x] = ramp(c_dark, 3, 44 - (int)(hypotf(x - 160, y - 120) * .26f), x, y);
    island(s);
    cave(s);
    return s;
}

/* ---- the logo: 7 rows of blocks ---- */
static const char *const glyph[NL][7] = {
    { "####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#" }, { ".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###." },
    { ".###.", "#...#", "#....", "#....", "#....", "#...#", ".###." }, { "#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#" },
    { "#...#", "##..#", "#.#.#", "#.#.#", "#.#.#", "#..##", "#...#" }, { "###", ".#.", ".#.", ".#.", ".#.", ".#.", "###" },
    { "#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#" },
};
#define CELL 9
static void letters(const Pic *p, int lf, int gf, float t)
{
    static const uint32_t tint[7] = { 0xff6f91, 0xff8c78, 0xffb45c, 0xffd85c, 0x8ce09c, 0x54d0d0, 0x7aa0ff };
    int x0 = (TW - 40 * CELL) / 2 + 2, y0 = 20;
    /* the shadow first, so that no block has one on top of it */
    for (int pass = 0; pass < 2; pass++) for (int i = 0, gx = 0; i < NL; gx += (int)strlen(glyph[i][0]) + 1, i++)
        for (int r = 6; r >= 0; r--) for (int k = (int)strlen(glyph[i][0]) - 1; k >= 0; k--) {
            if (glyph[i][r][k] != '#') continue;
            int due = land(i) - 4 + (6 - r) + rnd(k, r + i * 9, 3), age = lf - due;     /* stacks from the bottom */
            if (age < -16) continue;
            int x = x0 + (gx + k) * CELL, y = y0 + r * CELL, up = age < 0 ? age * age / 2 + 2 * -age : age < 3 ? -1 : 0;
            if (age > 60) { float w = sinf(t * 2.4f - (gx + k) * .16f); up = w > .93f ? 1 : 0; }
            y -= up;
            if (y < -14) continue;
            if (!pass) { box(p, x - 1, y - 6, x + CELL + 5, y + CELL + 1, 0x4a3c80); continue; }
            uint32_t c = tint[r];
            for (int d = 4; d > 0; d--) {                                                /* top and side, going back */
                box(p, x + d, y - d, x + CELL + d, y - d + 1, mix(c, 0xffffff, 8));
                box(p, x + CELL + d - 1, y - d, x + CELL + d, y + CELL - d, scale(c, 170));
            }
            int g = x - x0 + r * CELL - (gf - CHORD) * 10, shine = gf >= CHORD && g > -20 && g < 0;
            box(p, x, y, x + CELL, y + CELL, shine ? 0xffffff : c);
            box(p, x, y, x + CELL, y + 1, mix(c, 0xffffff, 11)); box(p, x, y, x + 1, y + CELL, mix(c, 0xffffff, 7));
            box(p, x + 1, y + CELL - 1, x + CELL, y + CELL, scale(c, 200)); box(p, x + CELL - 1, y + 1, x + CELL, y + CELL, scale(c, 210));
        }
}

static void cloud(const Pic *p, int cx, int cy, int seed, int w)
{
    for (int y = 0; y < 3; y++) for (int x = 0; x < w; x++) {       /* made of squares, like everything here */
        int in = y == 2 ? 1 : y == 1 ? x > 0 && x < w - 1 && rnd(x, seed, 6) : x > 1 && x < w - 2 && rnd(x, seed + 1, 3) == 0;
        if (in) box(p, cx + x * 10, cy + y * 8, cx + x * 10 + 10, cy + y * 8 + 8, y == 2 ? 0xe8e8ff : 0xffffff);
        if (in && y == 2) box(p, cx + x * 10, cy + 22, cx + x * 10 + 10, cy + 25, 0xc0c4f0);
    }
}

#define IX 240
#define IY 132
static void at(float x, float y, float z, int *sx, int *sy) { *sx = IX + (int)((x - y) * 4); *sy = IY + (int)((x + y) * 2 - z * 4); }

static void sails(const Pic *p, float t, int f)
{
    int cx, cy;
    at(8, 11, 10, &cx, &cy);
    if (f < 118) return;
    for (int k = 0; k < 4; k++) {
        float a = t * 1.1f + k * 1.5708f;
        for (int r = 3; r < 25; r++) for (int w = 0; w < (r > 7 ? 6 : 2); w++) {
            float u = cosf(a) * r - sinf(a) * w, v = sinf(a) * r + cosf(a) * w;         /* turns in the plane y, z */
            int X = cx - (int)(u * .9f), Y = cy + (int)(-u * .45f * -1 + v);
            box(p, X, Y, X + 2, Y + 2, w < 1 ? 0x6c445c : r % 6 < 2 ? 0xe0c8d0 : 0xfffaf0);
        }
    }
    box(p, cx - 2, cy - 2, cx + 3, cy + 3, 0x6c445c); box(p, cx - 1, cy - 1, cx + 1, cy + 1, 0xff9468);
}

static uint32_t fall(int x, int y, int f)
{
    int v = rnd(x / 3, (y - f * 2 + 9000) / 9, 4);
    return v == 0 ? 0xe8ffff : v == 1 ? 0x8cecff : v == 2 ? 0x6cd0f8 : 0x54c0f0;
}

static void top(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    Pic p = { s->top, TW, TH };
    int f = frame(c->t), lf = logo_frame(c), hit = lf - CHORD;
    memcpy(s->top, s->sky, sizeof(s->top));
    static const short sky[][4] = { { 20, 96, 1, 7 }, { 330, 118, 2, 6 }, { 150, 226, 3, 8 }, { 420, 208, 4, 7 }, { 500, 60, 5, 5 }, { 60, 176, 6, 5 } };
    for (int i = 0; i < 6; i++) cloud(&p, (sky[i][0] + (int)(c->t * (3 + i % 3 * 2))) % 600 - 90, sky[i][1], sky[i][2], sky[i][3]);

    int bob = f < 140 ? 0 : (int)roundf(1.5f * sinf((c->t - 2.3f) * 1.3f));
    for (int i = 0; i < s->n; i++) {
        const Cube *q = &s->isle[i];
        int age = f - q->when - 6, sx, sy;
        if (age < 0) continue;
        int off = age < 14 ? (14 - age) * (14 - age) * (q->z < 0 ? 1 : -1) / 2 : 0;     /* grass from above, rock from below */
        at(q->x, q->y, q->z, &sx, &sy);
        uint32_t k[3]; memcpy(k, skin[q->kind], sizeof(k));
        if (q->kind == GRASS || q->kind == PINK) { int e = 244 + rnd(q->x, q->y * 5 + q->z, 24); for (int j = 0; j < 3; j++) k[j] = scale(k[j], e); }
        if (q->kind == WATER && (q->x * 2 + q->y * 3 - f / 7 + 900) % 11 == 0) k[0] = 0xe8ffff;
        if (hit >= 0 && hit < 40 && abs(q->x + q->y - hit * 2) < 3) for (int j = 0; j < 3; j++) k[j] = mix(k[j], 0xffffff, 9);     /* a wave of light */
        if (age < 14) for (int j = 0; j < 3; j++) k[j] = mix(k[j], 0xffffff, 8 - age / 2);
        cube(&p, sx, sy + off + bob, 4, 4, k);
    }
    sails(&(Pic){ s->top + bob * TW, TW, TH - (bob > 0 ? bob : 0) }, c->t, f);
    if (f > 110) {                                                   /* the stream goes over the edge */
        int sx, sy;
        at(20, 20, 1, &sx, &sy);
        int end = sy + (f - 110) * 5;
        for (int y = sy + 1 + bob; y < TH && y < end; y++) for (int x = 0; x < 13; x++) dab(&p, sx - 5 + x, y, x == 0 || x == 12 ? 0xe8ffff : fall(x, y, f));
    }
    for (int i = 0; i < 12; i++) {                                   /* petals */
        float a = fmodf(c->t * 14 + i * 21, 150);
        if (f > 150) box(&p, 330 - i * 14 - (int)(a * .9f), 96 + (int)a + (int)(4 * sinf(c->t * 2 + i)), 332 - i * 14 - (int)(a * .9f), 98 + (int)a + (int)(4 * sinf(c->t * 2 + i)), i & 1 ? 0xff9cb8 : 0xffd0e0);
    }
    fade_in(&p, c->t);
    letters(&p, lf, c->cue >= 0 ? CHORD + frame(c->cue) : lf, c->t);
    put_top(s->top, dst, stride);
}

static void bottom(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    Pic p = { s->bot, BW, BH };
    int f = frame(c->t), lf = logo_frame(c);
    float pulse[3], wake = lf < 0 ? .5f : fminf(.5f + lf / 200.0f, 1.1f);
    for (int k = 0; k < 3; k++) pulse[k] = wake * (.82f + .18f * sinf(c->t * 1.7f + k * 2.1f)) + (lf >= CHORD && lf < CHORD + 40 ? (CHORD + 40 - lf) / 60.0f : 0);
    memcpy(s->bot, s->dark, sizeof(s->bot));
    static const uint32_t glowc[3] = { 0x5ce4f4, 0xff80d8, 0xffd45c };
#define CXY(x, y, z) 160 + ((x) - (y)) * 7, 100 + (int)(((x) + (y)) * 3.5f) - (z) * 7
    int px = 9, py = 17;                                             /* Pebble's place */
    for (int i = 0; i < s->m; i++) {
        const Cube *q = &s->cave[i];
        uint32_t k[3]; int own = q->kind >= CYAN && q->kind <= GOLD;
        for (int j = 0; j < 3; j++) {
            if (own) { k[j] = scale(skin[q->kind][j], 130 + (int)(130 * pulse[q->kind - CYAN])); continue; }
            uint32_t o = 0;
            for (int b = 0; b < 24; b += 8) {
                float l = .30f;
                for (int g = 0; g < 3; g++) l += s->lit[i][g] * pulse[g] * (float)(glowc[g] >> b & 255) / 255 * (j ? .8f : 1.1f);
                float v = (float)(skin[q->kind][j] >> b & 255) * l;
                o |= (uint32_t)(v > 255 ? 255 : v) << b;
            }
            k[j] = o;
        }
        if (q->kind == WATER) {
            float r = hypotf(q->x - 11, q->y - 11);
            int w = (int)(r * 2.2f - c->t * 5 + 900) % 5;
            k[0] = mix(k[0], w == 0 ? 0xe8ffff : 0x54c0f0, w == 0 ? 10 : 6);
        }
        cube(&p, CXY(q->x, q->y, q->z), 7, 7, k);
    }
    /* the water arrives in the pool */
    int hx = 160, foot = 100 + 77 + 7, from = 118;
    if (f > from) {
        int end = (f - from) * 6;
        for (int y = 0; y < foot && y < end; y++) for (int x = 0; x < 13; x++) blend(&p, hx - 5 + x, y, x == 0 || x == 12 ? 0xe8ffff : fall(x, y + TH, f), 13);
        if (end > foot) for (int i = 0; i < 12; i++) {
            int a = (f + i * 7) % 24, x = hx + 1 + (rnd(i, (f + i * 7) / 24, 30) - 15) * a / 18, y = foot - (int)(a * 1.3f - a * a * .055f);
            box(&p, x, y, x + 3, y + 3, i % 3 ? 0xe8ffff : 0x8cecff);
        }
    }
    for (int g = 0; g < LEN(gems); g++) {
        int k = gems[g][3] - CYAN, q[2] = { CXY(gems[g][0], gems[g][1], gems[g][2] / 2) };
        glow(&p, q[0], q[1], 22 + gems[g][2] * 4, 22 + gems[g][2] * 5, glowc[k], (int)(8 * pulse[k]));
        if ((f / 9 + g * 5) % 23 == 0) star(&p, q[0] - 2, q[1] - gems[g][2] * 3, 5, 0xffffff, 0xffffff);
    }
    for (int i = 0; i < 30; i++) {                                   /* dust that glows, square like the rest */
        float a = fmodf(c->t * (8 + rnd(i, 1, 9)) + rnd(i, 2, 200), 200);
        int x = 30 + rnd(i, 3, 260) + (int)(5 * sinf(c->t + i)), y = 226 - (int)a;
        box(&p, x, y, x + 2, y + 2, mix(s->bot[(y < 0 ? 0 : y) * BW + x], glowc[i % 3], (int)(12 * sinf(a * .0157f))));
    }
    if (!splash_update) {
        int q[2] = { CXY(px, py, 1) }, hop = lf > 0 && lf % 90 < 16 ? (int)(5 * sinf(lf % 90 * .196f)) : 0;
        for (int u = -8; u <= 8; u++) for (int v = -2; v <= 2; v++) if (u * u + 9 * v * v < 64) blend(&p, q[0] + u, q[1] + 6 + v, 0, 7);
        glow(&p, q[0] + 10, q[1] - 4 - hop, 34, 30, 0xffd890, 8);
        pebble(&p, q[0], q[1] + 5 - hop, 1, 0, blinks(c->t), 0xff9468, 0xb84c50);
        box(&p, q[0] + 8, q[1] - 3 - hop, q[0] + 13, q[1] + 3 - hop, 0x3a2440); box(&p, q[0] + 9, q[1] - 2 - hop, q[0] + 12, q[1] + 2 - hop, 0xfff4b0);   /* a lantern */
    }
    fade_in(&p, c->t);
    if (splash_update) {
        static const Tones k = { 0xffffff, 0xa8d8f4, 0xffd45c, 0x201848, 0xa8a4d0, 0x282050, { 0x2c8a84, 0x3fae94, 0x7ee0b0, 0xc8ffe0 } };
        int half = (int)((c->t - .5f) * 24);                          /* a frame of blocks */
        if (half > 0) {
            int bx0 = 20, bx1 = BW - 20, by0 = 32, by1 = 212;
            if (half > 14) for (int y = by0; y < by1; y++) for (int x = bx0; x < bx1; x++) blend(&p, x, y, 0x201848, 14);
            for (int i = 0; i < 28; i++) for (int m = 0; m < 4; m++) {
                int x = m < 2 ? bx0 + i * 10 : m == 2 ? bx0 : bx1 - 10, y = m == 0 ? by0 : m == 1 ? by1 - 10 : by0 + i * 10;
                if ((m > 1 && i > 17) || i > half) continue;
                uint32_t o = skin[(i + m) % 5 == 0 ? DARK : ROCK][1];
                box(&p, x, y, x + 10, y + 10, o); box(&p, x, y, x + 10, y + 2, mix(o, 0xffffff, 6)); box(&p, x, y + 8, x + 10, y + 10, scale(o, 180)); box(&p, x + 9, y, x + 10, y + 10, scale(o, 170));
            }
            if (half > 14) update_words(&p, splash_update, c->t, &k);
        }
    } else note(&p, s->first, c->t, 0x201848, 0xa8a4d0, 0xffffff);
    put_bottom(s->bot, dst, stride);
}

const Style style_voxel = { "voxel", 30, create, top, bottom, destroy };
