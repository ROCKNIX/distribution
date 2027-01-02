// SPDX-License-Identifier: GPL-2.0
/*
 * The moment before the last fight: two rivals on two cliffs, both of them
 * glowing, and the title slammed in between, letter by letter. The canyon goes
 * on below, where the ground splits and the stones begin to rise, all the way
 * up through the hinge.
 */
#include "pix.h"
#define WORD_PUNCH
#include "words.h"

#define LX 86
#define LY 17
#define GROUND 228                  /* where they stand */
#define AX 70
#define DX 408

struct Scene {
    uint32_t sky[TW * TH], land[TW * TH], ground[BW * BH];
    uint32_t who[TW * TH];          /* the two of them, 0 elsewhere */
    uint8_t split[BW * BH];         /* the crack in the ground */
    uint32_t top[TW * TH], bot[BW * BH];
    int first;
};

static const uint32_t c_sky[] = { 0x2a1040, 0x4d1a55, 0x86295c, 0xc4434f, 0xf07a42, 0xffb84e, 0xffe58a };
static const uint32_t c_rock[] = { 0x1c0f24, 0x38203a, 0x603648, 0x925a50, 0xc58a5e, 0xf0c07c };
static const uint32_t c_blue[] = { 0x1646b8, 0x2b86f0, 0x68c8ff, 0xc4f2ff, 0xffffff };
static const uint32_t c_rose[] = { 0x9a1450, 0xe02c5c, 0xff6a6a, 0xffc0a0, 0xffffff };
static const uint32_t c_word[] = { 0xb01020, 0xe4281c, 0xff5a18, 0xff9a1c, 0xffd23c, 0xfff48c };

/* ---- the two of them ----
 * Built from rounded limbs with three hard tones each, as in a cartoon, and
 * drawn anew for every frame, so that hair and cloth can move. */
#define LINE 0x140a20
static const uint32_t t_skin[] = { 0xa85c50, 0xe0966c, 0xffd0a0 }, t_dark[] = { 0x141832, 0x26305c, 0x44588e }, t_white[] = { 0x7c7ca4, 0xccd0e4, 0xffffff },
    t_teal[] = { 0x0c4a78, 0x1690b8, 0x58dcec }, t_wrap[] = { 0x8c7c84, 0xd4c4b4, 0xfff4dc }, t_hair[] = { 0x10183c, 0x20367c, 0x4c84d8 }, t_boot[] = { 0x3c1c28, 0x74342c, 0xb8603c },
    t_brawn[] = { 0x6a2c3c, 0xac5848, 0xe49468 }, t_iron[] = { 0x282436, 0x5a5268, 0xaca4b0 }, t_mane[] = { 0x8c7898, 0xd4c4d0, 0xffffff }, t_red[] = { 0x4a0c24, 0x981c34, 0xe04840 },
    t_gold[] = { 0x8a4818, 0xd89030, 0xffe078 };

typedef struct { Pic p; float ox, oy, lx, ly; } Fig;        /* where, and where the light is */

/* From one joint to the next */
static void limb(const Fig *g, float x0, float y0, float r0, float x1, float y1, float r1, const uint32_t t[3])
{
    float dx = x1 - x0, dy = y1 - y0, q = dx * dx + dy * dy, m = r0 > r1 ? r0 : r1;
    int ax = (int)(g->ox + fminf(x0, x1) - m - 1), bx = (int)(g->ox + fmaxf(x0, x1) + m + 2), ay = (int)(g->oy + fminf(y0, y1) - m - 1), by = (int)(g->oy + fmaxf(y0, y1) + m + 2);
    for (int y = ay; y <= by; y++) for (int x = ax; x <= bx; x++) {
        float px = x - g->ox - x0, py = y - g->oy - y0, k = q > 0 ? (px * dx + py * dy) / q : 0;
        k = k < 0 ? 0 : k > 1 ? 1 : k;
        float ex = px - k * dx, ey = py - k * dy, r = r0 + (r1 - r0) * k, d = sqrtf(ex * ex + ey * ey);
        if (d > r + .3f) continue;
        float l = (ex * g->lx + ey * g->ly) / (r + .01f);
        dab(&g->p, x, y, d > r - .75f && r > 2 ? LINE : l > .30f ? t[2] : l > -.28f ? t[1] : t[0]);
    }
}
/* A flat piece with an outline */
static void flat(const Fig *g, const Pt *q, int n, uint32_t c) { poly(&g->p, q, n, (int)roundf(g->ox), (int)roundf(g->oy), 0, &c, 1, 0, 0, 0, LINE); }
static void tone(const Fig *g, const Pt *q, int n, uint32_t c) { poly(&g->p, q, n, (int)roundf(g->ox), (int)roundf(g->oy), 0, &c, 1, 0, 0, 0, 0); }
static void stroke(const Fig *g, float x0, float y0, float x1, float y1, int w, uint32_t c) { line(&g->p, g->ox + x0, g->oy + y0, g->ox + x1, g->oy + y1, w, c); }
#define FLAT(c, ...) do { static const Pt q_[] = { __VA_ARGS__ }; flat(g, q_, LEN(q_), c); } while (0)
#define TONE(c, ...) do { static const Pt q_[] = { __VA_ARGS__ }; tone(g, q_, LEN(q_), c); } while (0)

/* Hair or cloth: a strand that starts in direction a and is pulled about by
 * the wind; w0 wide at the root, pointed at the end */
static void strand(const Fig *g, float x, float y, float a, float len, float w0, float bend, float t, float ph, const uint32_t c[3])
{
    int n = (int)(len * 1.4f);
    for (int pass = 0; pass < 2; pass++) {
        float X = x, Y = y, b = a;
        for (int i = 0; i < n; i++) {
            float k = (float)i / n, w = w0 * (k < .25f ? .75f + k : 1 - (k - .25f) / .75f) + .4f;
            b = a + bend * k + .42f * k * sinf(t * 8 + ph - k * 5);
            float nx = -sinf(b), ny = cosf(b);
            for (float v = -w - (pass ? 0 : 1); v <= w + (pass ? 0 : 1); v += .5f)
                dab(&g->p, (int)roundf(g->ox + X + nx * v), (int)roundf(g->oy + Y + ny * v), !pass ? LINE : v * (nx * g->lx + ny * g->ly) > w * .35f ? c[2] : v * (nx * g->lx + ny * g->ly) > -w * .35f ? c[1] : c[0]);
            X += cosf(b) * len / n; Y += sinf(b) * len / n;
        }
    }
}

/* She: a low lunge, both hands round the light */
static void runner(const Fig *g0, float t, float beat, float charge)
{
    Fig up = *g0; const Fig *g = &up;
    float br = sinf(t * 3.2f) * .9f - beat * 1.2f;           /* breath moves everything above the hips */
    /* behind: the far arm, long jacket tails and the back leg */
    up.oy += br;
    strand(g, -4, -54, 2.75f, 58, 7, .25f, t, 0, t_white); strand(g, -3, -51, 2.45f, 50, 6, .35f, t, 1.4f, t_teal);
    up.oy -= br;
    limb(g, -3, -48, 10, -25, -30, 7.5f, t_dark); limb(g, -25, -30, 7, -43, -9, 4.5f, t_dark);
    limb(g, -38, -16, 5, -45, -7, 4.5f, t_wrap); FLAT(t_boot[1], { -52, -8 }, { -42, -10 }, { -37, -3 }, { -34, 0 }, { -53, 0 });
    /* the front leg takes the weight */
    limb(g, 3, -48, 11, 27, -37, 9, t_dark); limb(g, 27, -37, 8.5f, 26, -14, 5.5f, t_dark);
    limb(g, 26, -18, 5.5f, 26, -7, 4.8f, t_wrap); stroke(g, 22, -16, 30, -14, 1, t_wrap[0]); stroke(g, 22, -11, 30, -9, 1, t_wrap[0]);
    FLAT(t_boot[1], { 21, -8 }, { 31, -8 }, { 35, -4 }, { 43, -2 }, { 43, 0 }, { 21, 0 }); TONE(t_boot[2], { 25, -6 }, { 31, -6 }, { 34, -3 }, { 28, -3 });
    stroke(g, 12, -40, 21, -34, 1, t_dark[0]); stroke(g, 10, -50, 22, -44, 1, t_dark[2]);
    up.oy += br;
    limb(g, 16, -84, 5.6f, 35, -90, 4.8f, t_skin); limb(g, 35, -90, 4.8f, 50, -95, 3.8f, t_wrap);
    stroke(g, 39, -95, 40, -88, 1, t_wrap[0]); stroke(g, 45, -97, 46, -90, 1, t_wrap[0]);
    FLAT(t_skin[1], { 49, -99 }, { 54, -102 }, { 60, -101 }, { 63, -98 }, { 58, -97 }, { 57, -92 }, { 53, -91 }, { 49, -92 });
    /* ponytail, blown back and up by the fire */
    strand(g, 8, -106, -2.75f, 56, 6, .55f, t, 2.2f, t_hair); strand(g, 8, -108, -2.45f, 44, 4.5f, .5f, t, 3.4f, t_hair); strand(g, 7, -103, -3.05f, 40, 4, .4f, t, .6f, t_hair);
    /* body, leaning in */
    FLAT(t_white[1], { -9, -52 }, { -7, -70 }, { -5, -84 }, { 4, -91 }, { 17, -89 }, { 23, -78 }, { 18, -62 }, { 14, -48 });
    TONE(t_white[0], { -8, -53 }, { -6, -70 }, { -4, -83 }, { 1, -87 }, { 0, -70 }, { 3, -53 });
    TONE(t_white[2], { 12, -86 }, { 17, -87 }, { 21, -78 }, { 16, -63 }, { 11, -64 }, { 15, -76 });
    TONE(t_dark[1], { 6, -90 }, { 13, -90 }, { 12, -72 }, { 9, -62 }, { 6, -74 }); stroke(g, 4, -90, 8, -62, 1, t_teal[1]); stroke(g, 15, -89, 10, -62, 1, t_teal[2]);
    FLAT(t_teal[1], { -10, -56 }, { 16, -57 }, { 15, -48 }, { -9, -46 }); stroke(g, -8, -52, 14, -54, 1, t_teal[2]); stroke(g, -8, -48, 13, -50, 1, t_teal[0]);
    /* neck, head, face */
    limb(g, 11, -90, 4, 14, -97, 4, t_skin);
    FLAT(t_skin[1], { 8, -112 }, { 24, -113 }, { 27, -106 }, { 27, -102 }, { 24, -96 }, { 19, -93 }, { 12, -96 }, { 8, -103 });
    TONE(t_skin[2], { 17, -110 }, { 24, -110 }, { 26, -104 }, { 23, -98 }, { 19, -96 }, { 20, -103 }); stroke(g, 27, -104, 28, -103, 1, t_skin[1]);
    stroke(g, 19, -106, 25, -104, 2, LINE); stroke(g, 20, -104, 24, -103, 2, charge > .6f ? 0xffffff : 0x58dcec); dab(&g->p, (int)(g->ox + 23), (int)(g->oy - 103), charge > .6f ? 0x58dcec : LINE);
    stroke(g, 22, -98, 25, -98, 1, 0x7c2c34); stroke(g, 13, -100, 17, -99, 1, 0xd8483c);
    /* fringe */
    FLAT(t_hair[1], { 5, -101 }, { 4, -112 }, { 9, -120 }, { 18, -122 }, { 26, -118 }, { 30, -110 }, { 25, -112 }, { 26, -107 }, { 20, -112 }, { 18, -106 }, { 14, -111 }, { 13, -102 }, { 10, -106 }, { 9, -97 });
    TONE(t_hair[2], { 12, -118 }, { 19, -120 }, { 25, -117 }, { 27, -113 }, { 20, -115 }, { 15, -114 });
    limb(g, 6, -109, 3, 7, -106, 3, t_teal);
    strand(g, 17, -120, -1.9f, 13, 2.6f, -.4f, t, 5, t_hair); strand(g, 11, -119, -2.2f, 15, 2.6f, -.3f, t, 4, t_hair);
    /* the arm that matters */
    limb(g, 14, -83, 6.4f, 33, -76, 5.2f, t_skin); limb(g, 33, -76, 5.2f, 50, -78, 4, t_wrap);
    stroke(g, 37, -81, 38, -72, 1, t_wrap[0]); stroke(g, 42, -82, 43, -73, 1, t_wrap[0]); stroke(g, 47, -82, 48, -74, 1, t_wrap[0]);
    FLAT(t_teal[1], { 9, -90 }, { 18, -90 }, { 23, -84 }, { 19, -77 }, { 11, -78 }); TONE(t_teal[2], { 14, -88 }, { 18, -88 }, { 21, -84 }, { 16, -84 });
    FLAT(t_skin[2], { 50, -82 }, { 54, -82 }, { 57, -78 }, { 62, -76 }, { 63, -73 }, { 57, -72 }, { 52, -73 }, { 49, -76 });
}

/* He: a wall of a man, mask of iron, one burning fist up; push 0..1 turns that
 * into an open hand held against her */
static void giant(const Fig *g0, float t, float beat, float charge, float push)
{
    Fig up = *g0; const Fig *g = &up;
    float br = sinf(t * 2.3f + 1) * 1.1f - beat * 1.2f;
    up.oy += br;
    /* the cape, torn at the end */
    for (int k = 0; k < 7; k++) strand(g, 4 + k * 3.5f, -98 + k * 2, 1.25f - k * .07f, 100 - k * 4, 10, -.62f + k * .03f, t * .8f, k * .55f, t_red);
    /* the far arm hangs with the fist closed */
    limb(g, 25, -99, 10.5f, 42, -80, 8.5f, t_brawn); limb(g, 42, -80, 8, 39, -60, 7.5f, t_iron);
    stroke(g, 35, -74, 48, -72, 2, t_gold[1]); limb(g, 38, -54, 8, 36, -53, 8, t_iron); stroke(g, 31, -52, 40, -49, 1, LINE); stroke(g, 33, -56, 42, -54, 1, LINE);
    up.oy -= br;
    limb(g, 6, -56, 13, 24, -34, 10.5f, t_dark); limb(g, 24, -34, 10, 29, -10, 7.5f, t_dark); limb(g, 27, -22, 8.5f, 30, -8, 7.5f, t_iron);
    FLAT(t_iron[1], { 21, -8 }, { 37, -9 }, { 42, 0 }, { 14, 0 }, { 15, -4 }); stroke(g, 20, -20, 35, -18, 2, t_gold[1]);
    limb(g, -7, -56, 13, -21, -35, 10.5f, t_dark); limb(g, -21, -35, 10, -23, -10, 7.5f, t_dark); limb(g, -22, -23, 8.5f, -23, -8, 7.5f, t_iron);
    FLAT(t_iron[1], { -31, -9 }, { -15, -8 }, { -12, 0 }, { -42, 0 }, { -40, -5 }); stroke(g, -30, -20, -15, -20, 2, t_gold[1]); limb(g, -22, -34, 6, -22, -33, 6, t_iron);
    stroke(g, -14, -52, -20, -42, 1, t_dark[2]);
    up.oy += br;
    /* loincloth, belt */
    strand(g, -4, -56, 1.75f, 36, 8, -.5f, t, 2, t_red);
    /* trunk */
    FLAT(t_brawn[1], { -17, -56 }, { -19, -70 }, { -29, -88 }, { -30, -102 }, { -14, -110 }, { 14, -112 }, { 30, -104 }, { 30, -88 }, { 20, -70 }, { 18, -56 });
    TONE(t_brawn[0], { 17, -57 }, { 19, -70 }, { 29, -88 }, { 29, -103 }, { 18, -109 }, { 16, -92 }, { 9, -74 }, { 8, -57 });
    TONE(t_brawn[2], { -26, -90 }, { -27, -101 }, { -14, -107 }, { -4, -106 }, { -5, -92 }, { -14, -87 });
    TONE(t_brawn[2], { 0, -106 }, { 12, -108 }, { 14, -96 }, { 6, -90 }, { 0, -93 });
    stroke(g, -28, -89, -14, -85, 1, LINE); stroke(g, -14, -85, -3, -90, 1, LINE); stroke(g, -3, -90, 8, -87, 1, LINE); stroke(g, 8, -87, 22, -92, 1, t_brawn[0]); stroke(g, -2, -106, -2, -60, 1, t_brawn[0]);
    for (int k = 0; k < 3; k++) { stroke(g, -12, -80 + k * 8, -4, -78 + k * 8, 1, t_brawn[0]); stroke(g, 0, -78 + k * 8, 8, -80 + k * 8, 1, t_brawn[0]); TONE(t_brawn[2], { -11, -78 }, { -5, -76 }, { -5, -73 }, { -11, -74 }); }
    stroke(g, -20, -98, -8, -76, 2, 0xffb890); stroke(g, -16, -100, -10, -88, 1, 0xffb890);                /* an old scar */
    stroke(g, 26, -104, -16, -62, 5, LINE); stroke(g, 26, -104, -16, -62, 3, t_boot[1]); stroke(g, 25, -105, -17, -63, 1, t_boot[2]);
    FLAT(t_iron[1], { -20, -62 }, { 20, -63 }, { 20, -53 }, { -19, -52 }); stroke(g, -18, -60, 18, -61, 1, t_iron[2]); limb(g, -5, -57, 7, -4, -57, 7, t_gold); limb(g, -5, -57, 3, -4, -57, 3, t_red);
    /* mane, neck, mask */
    strand(g, 3, -126, -.75f, 48, 7, .95f, t, 0, t_mane); strand(g, 5, -121, -.35f, 50, 7, .85f, t, 1.2f, t_mane); strand(g, 5, -115, .1f, 42, 6, .6f, t, 2.4f, t_mane); strand(g, -1, -129, -1.15f, 34, 5, .9f, t, 3.1f, t_mane);
    limb(g, 0, -108, 8.5f, -4, -114, 8, t_brawn);
    FLAT(t_iron[1], { -16, -129 }, { -7, -134 }, { 4, -132 }, { 8, -123 }, { 6, -112 }, { -2, -105 }, { -12, -106 }, { -17, -114 }, { -18, -122 });
    TONE(t_iron[2], { -14, -128 }, { -7, -132 }, { 0, -131 }, { -4, -125 }, { -13, -122 }); TONE(t_iron[0], { 2, -130 }, { 7, -123 }, { 5, -112 }, { -1, -107 }, { 0, -118 });
    FLAT(t_gold[1], { -10, -135 }, { -5, -135 }, { -6, -119 }, { -10, -112 }, { -12, -119 });
    stroke(g, -17, -122, -11, -119, 3, LINE); stroke(g, -5, -119, 3, -122, 3, LINE);
    uint32_t eye = charge > .6f ? 0xffffff : 0xffb040;
    stroke(g, -16, -121, -12, -119, 1, eye); stroke(g, -4, -119, 1, -121, 1, eye); if (charge > .3f) { stroke(g, -16, -122, -12, -120, 1, 0xff5a3c); stroke(g, -4, -120, 1, -122, 1, 0xff5a3c); }
    for (int k = 0; k < 4; k++) stroke(g, -14 + k * 4, -111, -13 + k * 4, -107, 1, LINE);
    /* horns that sweep back */
    FLAT(t_mane[1], { -15, -127 }, { -21, -134 }, { -20, -146 }, { -16, -152 }, { -16, -141 }, { -10, -132 }); FLAT(t_mane[1], { 2, -130 }, { 9, -136 }, { 11, -147 }, { 18, -153 }, { 16, -139 }, { 7, -126 });
    stroke(g, -18, -135, -17, -146, 1, t_mane[2]); stroke(g, 10, -135, 14, -147, 1, t_mane[2]);
    /* shoulder plate with spikes on the far side */
    FLAT(t_iron[1], { 14, -108 }, { 20, -116 }, { 34, -114 }, { 42, -103 }, { 41, -92 }, { 30, -96 }, { 18, -98 }); TONE(t_iron[2], { 19, -110 }, { 22, -114 }, { 32, -112 }, { 36, -106 }, { 26, -107 });
    FLAT(t_mane[1], { 22, -115 }, { 27, -127 }, { 30, -114 }); FLAT(t_mane[1], { 33, -113 }, { 42, -121 }, { 40, -106 }); stroke(g, 17, -99, 40, -94, 2, t_gold[1]);
    /* the raised arm */
    if (push < .5f) {
        limb(g, -27, -99, 11.5f, -45, -84, 9.5f, t_brawn); stroke(g, -36, -100, -46, -90, 1, t_brawn[0]);
        limb(g, -45, -84, 9.5f, -47, -104, 8.5f, t_iron); stroke(g, -54, -90, -37, -89, 2, t_gold[1]); stroke(g, -54, -100, -40, -100, 2, t_gold[1]); stroke(g, -50, -97, -51, -93, 2, 0xff5a3c);
        FLAT(t_iron[1], { -57, -109 }, { -56, -121 }, { -50, -125 }, { -40, -123 }, { -36, -114 }, { -38, -106 }, { -48, -104 }); TONE(t_iron[2], { -54, -118 }, { -49, -123 }, { -42, -121 }, { -44, -117 }, { -53, -114 });
        for (int k = 0; k < 3; k++) stroke(g, -52 + k * 4, -122 + k, -53 + k * 5, -114, 1, LINE);
        stroke(g, -55, -112, -44, -110, 2, LINE);
    } else {
        limb(g, -27, -99, 11.5f, -46, -91, 9.5f, t_brawn); stroke(g, -34, -103, -44, -99, 1, t_brawn[2]);
        limb(g, -46, -91, 9.5f, -62, -87, 8, t_iron); stroke(g, -49, -100, -47, -83, 2, t_gold[1]); stroke(g, -59, -96, -57, -80, 2, t_gold[1]); stroke(g, -55, -91, -52, -92, 2, 0xff5a3c);
        FLAT(t_iron[1], { -62, -95 }, { -68, -102 }, { -72, -101 }, { -70, -95 }, { -75, -97 }, { -76, -94 }, { -71, -90 }, { -77, -89 }, { -77, -85 }, { -71, -84 }, { -74, -79 }, { -71, -77 }, { -65, -80 }, { -61, -80 });
        TONE(t_iron[2], { -64, -94 }, { -68, -99 }, { -68, -92 }, { -70, -87 }, { -66, -86 });
    }
    FLAT(t_iron[1], { -39, -107 }, { -30, -113 }, { -17, -108 }, { -17, -98 }, { -26, -92 }, { -37, -96 }); TONE(t_iron[2], { -36, -106 }, { -30, -111 }, { -22, -108 }, { -27, -104 }); stroke(g, -36, -97, -25, -93, 2, t_gold[1]);
}

/* What they hold: a ball of light for her, fire round the fist for him */
static void powers(Scene *s, float t, float beat, float charge)
{
    Pic p = { s->top, TW, TH };
    int r = 4 + (int)(5 * charge + 2 * beat), x = AX + 66, y = GROUND - 86;
    glow(&p, x, y, r * 5, r * 5, 0x68c8ff, 13);
    disc(&p, x, y, r + 2, 0x2b86f0); disc(&p, x, y, r, 0x9ce8ff); disc(&p, x, y, r - 2, 0xffffff);
    for (int k = 0; k < 3; k++) {                               /* two bright bands turn round it */
        float a = t * 7 + k * 2.1f;
        for (int i = 0; i < 26; i++) { float b = i * .12f, R = r + 5; dab(&p, x + (int)(cosf(a + b) * R), y + (int)(sinf(a + b) * R * (k == 1 ? .4f : .85f)), i > 19 ? 0xffffff : 0x68c8ff); }
    }
    x = DX - 47; y = GROUND - 116;
    for (int v = -34; v <= 12; v++) for (int u = -20; u <= 20; u++) {
        float w = 13 + 4 * charge, n = mist((x + u) * .16f, v * .12f + t * 8), d = 1 - hypotf(u / w, (v < 0 ? v / (1.9f + charge * .5f) : v) / w) + (n - .5f) * .9f;
        if (d > 0 && (d < .42f || (rnd(u, v + (int)(t * 12), 5) == 0 && v < -6))) blend(&p, x + u, y + v, d < .14f ? 0xe02c5c : d < .28f ? 0xff8a50 : 0xffe8a0, 13);
    }
}

/* The two waves. They leave on the last chord, meet and push each other to and
 * fro for as long as it takes. */
#define WY (GROUND - 86)
#define WX0 (AX + 68)
#define WX1 (DX - 78)
static void waves(Scene *s, float t, float beat, int fired)
{
    Pic p = { s->top, TW, TH };
    if (fired < 0) return;
    float meet = (WX0 + WX1) / 2.0f + 13 * sinf(t * 1.15f) + 5 * sinf(t * 3.7f), go = fired * 17.0f;
    int hit = WX0 + go >= meet, x0 = (int)fminf(WX0 + go, meet), x1 = (int)fmaxf(WX1 - go, meet);
    float open = fminf(fired / 7.0f, 1), swell = (fired < 24 ? 1.35f - fired * .0146f : 1) + beat * .22f;
    for (int side = 0; side < 2; side++) {
        const uint32_t *c = side ? c_rose : c_blue;
        int a = side ? x1 : WX0, b = side ? WX1 : x0;
        for (int x = a; x <= b; x++) {
            float d = side ? WX1 - x : x - WX0, run = side ? x + t * 460 : x - t * 460;     /* from the hand; the stream runs */
            float w = 10.5f * swell * open * (.55f + .45f * fminf(d / 26, 1)) + 1.5f * sinf(run * .11f) + 2.6f * (mist(run * .07f, side * 9.0f) - .5f);
            float tip = side ? x - x1 : x0 - x;
            if (!hit && tip < 12) w *= sqrtf(tip / 12 + .02f) * 1.25f;                      /* round in front while it flies */
            for (int v = (int)-w - 9; v <= (int)w + 9; v++) {
                float e = abs(v) / w; int y = WY + v;
                if (e < .46f) dab(&p, x, y, 0xffffff);
                else if (e < .72f) dab(&p, x, y, c[3]);
                else if (e < 1) dab(&p, x, y, mist(run * .06f, v * .4f + side * 40) > .62f ? c[3] : c[2]);
                else blend(&p, x, y, c[1], (int)(11 - (abs(v) - w) * 1.15f + (bayer[y & 3][x & 3] > 7)));
            }
        }
        for (int k = 0; k < 2; k++) for (int x = a; x <= b; x++) {                          /* a thread winds round it */
            float d = side ? WX1 - x : x - WX0, u = d * .115f - t * 21 + k * 3.14f;
            if (cosf(u) > 0) { int y = WY + (int)roundf(sinf(u) * 15 * open * swell); dab(&p, x, y, 0xffffff); dab(&p, x, y + 1, c[2]); }
        }
        int hx = side ? WX1 : WX0;                                                          /* the light at the hand */
        glow(&p, hx, WY, 26, 24, c[2], 12); disc(&p, hx, WY, (int)(8 + 2 * beat), c[3]); disc(&p, hx, WY, (int)(6 + 2 * beat), 0xffffff);
    }
    if (!hit) return;
    int mx = (int)meet, f = (int)(t * 30), r = (int)(17 + 4 * beat + (f & 1) * 2 + (fired < 30 ? (30 - fired) / 2 : 0));
    glow(&p, mx, WY, 88, 62, 0xfff0c0, 12);
    for (int i = 0; i < 16; i++) {                                                          /* rays, new every other frame */
        float a = i * .3927f + rnd(i, f / 2, 30) * .01f, l = r + 10 + rnd(i, f / 2 + 9, 24);
        for (float q = r - 4; q < l; q += .8f) { float w = (l - q) / (l - r + 4) * 2.4f; for (float v = -w; v <= w; v += .8f) dab(&p, (int)(mx + cosf(a) * q - sinf(a) * v), (int)(WY + sinf(a) * q * .86f + cosf(a) * v), i % 3 ? 0xfff6d0 : i & 1 ? 0x9ce8ff : 0xffa890); }
    }
    for (int y = -r - 4; y <= r + 4; y++) for (int x = -r - 4; x <= r + 4; x++) {
        float d = hypotf(x, y) - r - 3 * (mist(atan2f(y, x) * 3 + 20, t * 14) - .5f) * 2;
        if (d < 2) dab(&p, mx + x, WY + y, d > 0 ? (x < 0 ? 0x2b86f0 : 0xe02c5c) : d > -3 ? (x < 0 ? 0x9ce8ff : 0xffb0a0) : d > -6 ? 0xfff6d0 : 0xffffff);
    }
    for (int i = 0; i < 34; i++) {                                                          /* sparks thrown off */
        float life = fmodf(t * (1.5f + rnd(i, 1, 10) * .1f) + rnd(i, 2, 100) * .01f, 1), a = rnd(i, 3 + (int)(t * 1.5f), 628) * .01f, q = r + life * (40 + rnd(i, 4, 50));
        int x = mx + (int)(cosf(a) * q), y = WY + (int)(sinf(a) * q * .75f + life * life * 26);
        uint32_t c = i % 3 ? 0xfff0b0 : i & 1 ? 0x9ce8ff : 0xff9a80;
        dab(&p, x, y, c); if (life < .6f) { dab(&p, x + 1, y, c); dab(&p, x, y + 1, c); dab(&p, x + 1, y + 1, 0xffffff); }
    }
}

static void cliffs(Scene *s)
{
    Pic p = { s->sky, TW, TH };
    for (int y = 0; y < TH; y++) for (int x = 0; x < TW; x++) {
        float d = hypotf(x - 240, (y - 112) * 1.35f), n = mist(x * .02f + 9, y * .05f) + .5f * mist(x * .05f, y * .12f);
        s->sky[y * TW + x] = ramp(c_sky, 7, (int)(112 - d * .40f + (n - .75f) * 34), x, y);
    }
    for (int r = 0; r < 2; r++) for (int x = 0; x < TW; x++) {                      /* far mesas */
        int o = abs(x - 240), h = (int)(mist(x * .03f + r * 40, r) * 34) / 9 * 9, y0 = 236 - r * -14 - h - (o > 90 ? (o - 90) / 6 : 0);
        for (int y = y0; y < TH; y++) dab(&p, x, y, ramp(r ? c_rock : c_sky, r ? 6 : 7, r ? 22 - (y - y0) / 5 : 40 - (y - y0) / 3, x, y));
    }
    for (int x = 0; x < TW; x++) {
        int in = x < 240 ? x : TW - 1 - x, reach = x < 240 ? 112 : 118;
        for (int y = GROUND; y < TH; y++) {
            int d = y - GROUND, edge = reach - d / 3 - rnd(y / 5, x < 240, 7) - (d < 5 ? 0 : 5);
            if (in > edge) continue;
            int col = in / 11 + rnd(y / 17, 3, 2), v = 38 + rnd(col, y / 17, 28) - d / 2 + (in > edge - 5 ? 22 : 0) - (in % 11 == 0 ? 16 : 0) - (y % 17 == 0 ? 12 : 0);
            if (d < 4) v = 86 - d * 8 + rnd(x, y, 8);
            s->land[y * TW + x] = in == edge || d == 0 ? c_rock[0] : ramp(c_rock, 6, v, x, y);
        }
    }
}

static float crack_at(int y) { return 160 + 26 * sinf(y * .035f + 1) + 9 * ((mist(y * .11f, 3) - .5f) * 2); }

static void canyon(Scene *s)
{
    for (int y = 0; y < BH; y++) for (int x = 0; x < BW; x++) {
        int side = x < BW / 2 ? x : BW - 1 - x, wall = 54 - y / 9 + rnd(y / 11, x < 160, 13);
        int i = y * BW + x;
        if (side < wall) {                                      /* the walls of the canyon, going down */
            int col = side / 9, v = 16 + rnd(col, y / 14, 22) + side / 3 - (side % 9 == 0 ? 12 : 0) - (y % 14 == 0 ? 9 : 0);
            if (side > wall - 4) v += 26;
            s->ground[i] = side == wall - 1 ? c_rock[0] : ramp(c_rock, 6, v, x, y);
            continue;
        }
        /* dry ground: the edges between scattered points are the cracks */
        float a = 1e9f, b = 1e9f; int id = 0;
        int gx = x / 22, gy = y / 16;
        for (int v = -1; v <= 1; v++) for (int u = -1; u <= 1; u++) {
            float qx = (gx + u) * 22 + rnd(gx + u, gy + v, 22), qy = (gy + v) * 16 + rnd(gx + u + 90, gy + v, 16);
            float d = hypotf(x - qx, (y - qy) * 1.3f);
            if (d < a) { b = a; a = d; id = rnd(gx + u, gy + v + 50, 18); } else if (d < b) b = d;
        }
        int v = 48 + id + (b - a > 1.4f && b - a < 3 ? 10 : 0) - (side < wall + 9 ? 18 : 0) + (int)(mist(x * .2f, y * .3f) * 8);
        s->ground[i] = b - a < 1.4f ? c_rock[1] : ramp(c_rock, 6, v, x, y);
        float c = fabsf(x - crack_at(y)), w = 5 + y * .035f + mist(y * .3f, 8) * 5;
        /* and two branches */
        if (y > 90) c = fminf(c, fabsf(x - (crack_at(90) - (y - 90) * .75f + 7 * mist(y * .2f, 1))) + 4);
        if (y > 140) c = fminf(c, fabsf(x - (crack_at(140) + (y - 140) * .95f + 7 * mist(y * .2f, 5))) + 4);
        if (c < w) s->split[i] = (uint8_t)(1 + (w - c) * 6 + .5f);
        else if (c < w + 2) s->ground[i] = c_rock[5];
        else if (c < w + 4) s->ground[i] = c_rock[2];
    }
}

static void destroy(Scene *s) { free(s); }
static Scene *create(int first_boot)
{
    Scene *s = calloc(1, sizeof(*s));
    if (!s) return NULL;
    s->first = first_boot;
    cliffs(s);
    canyon(s);
    return s;
}

/* Fire around somebody: x, y from the middle of the body */
static void aura(Scene *s, int who, int cx, int cy, float t, float power)
{
    const uint32_t *pal = who == 1 ? c_blue : c_rose;
    for (int y = cy - 150; y < GROUND + 5; y += 2) for (int x = cx - 100; x < cx + 100; x += 2) {
        if (x < 0 || x >= TW - 1 || y < 0) continue;
        float u = (x - cx) / (66.0f * power), v = (y - cy) / 78.0f;
        if (v < 0) { v = v / (1.35f * power); u *= 1 + v * v * .8f; }
        float n = mist(x * .09f, y * .055f + t * 5.5f) * .7f + mist(x * .2f, y * .12f + t * 9) * .3f;
        float d = 1 - sqrtf(u * u + v * v) + (n - .55f) * .95f;
        int k = (int)(d * 9 * power);
        if (d <= 0) continue;
        if (k > 11) k = 11;
        k += (bayer[y & 3][x & 3] > 7) - (d < .12f ? 0 : -3);
        uint32_t col = pal[d < .10f ? 1 : d < .24f ? 2 : d < .5f ? 1 : 0];
        for (int q = 0; q < 4; q++) {
            uint32_t *o = &s->top[(y + q / 2) * TW + x + q % 2];
            *o = mix(*o, col, d < .24f ? 13 : k);
        }
    }
}

/* Stones that rise; both screens are one place: y runs on from the top one */
static void stones(const Pic *p, int lower, float t, float force)
{
    for (int i = 0; i < 30; i++) {
        float sp = 14 + rnd(i, 1, 26), y = 500 - fmodf(rnd(i, 2, 420) + t * sp * force, 430);
        int x = 240 + (rnd(i, 3, 200) - 100), r = 2 + rnd(i, 4, 5), X = lower ? x - 80 : x, Y = (int)y - (lower ? TH : 0);
        if (y > 490 - rnd(i, 5, 90)) continue;
        if (!lower && y < 190) r = r > 3 ? 3 : r;
        float a = t * (1 + rnd(i, 6, 3)) + i;
        for (int v = -r; v <= r; v++) for (int u = -r; u <= r; u++) {
            float ang = atan2f(v, u) + a, e = r * (.82f + .18f * cosf(ang * 3)), d = hypotf(u, v);
            if (d <= e) dab(p, X + u, Y + v, d > e - 1 ? c_rock[0] : u + v < -r / 2 ? c_rock[5] : u + v < r / 2 ? c_rock[3] : c_rock[2]);
        }
    }
}

static void letters(const Pic *p, int lf, int gf)
{
    for (int i = 0; i < NL; i++) {
        int age = lf - land(i);
        if (age < -7) continue;
        float k = age < 0 ? 1 - age * .34f : age < 5 ? .94f + age * .012f : 1;      /* flies in from the front */
        float cx = punch.x[i] + punch.lw[i] / 2.0f, cy = punch.h / 2.0f, up = (i - 3) * -2.0f + (i & 1 ? 3 : -2);
        int ox = LX + (int)cx, oy = LY + (int)(cy + up), rx = (int)((punch.lw[i] / 2 + 7) * k), ry = (int)((punch.h / 2 + 8) * k);
        for (int y = -ry; y <= ry; y++) for (int x = -rx; x <= rx; x++) {
            int u = (int)floorf(x / k + cx - punch.x[i] + .5f), v = (int)floorf(y / k + cy + .5f), X = ox + x, Y = oy + y;
            uint32_t c;
            if (ink(&punch, i, u, v)) {
                c = ramp(c_word, 6, 96 - v * 84 / punch.h, X, Y);
                if (!ink(&punch, i, u - 1, v - 1)) c = 0xffffff;
                /* cuts through the paint */
                if ((u * 2 + v * 3 + i * 31) % 67 < 3) c = v < 30 ? 0xffffff : 0x8a0c1c;
                int g = X - LX + (Y - LY) - (gf - CHORD) * 13;
                if (gf >= CHORD && g > -18 && g < 0) c = 0xffffff;
            } else if (near_ink(&punch, i, u, v, 2)) c = 0xffffff;
            else if (near_ink(&punch, i, u, v, 4) || near_ink(&punch, i, u - 3, v - 4, 2)) c = 0x1a0826;
            else continue;
            if (age < 0) blend(p, X, Y, c, 10 + age);
            else dab(p, X, Y, age < 5 ? mix(0xffffff, c, age * 3) : c);
        }
        if (age >= 0 && age < 12) for (int a = 0; a < 12; a++) {
            float g = a * .5236f + i, r0 = 30 + age * 5, r1 = r0 + 22 - age;
            line(p, ox + cosf(g) * r0, oy + sinf(g) * r0, ox + cosf(g) * r1, oy + sinf(g) * r1, age < 5 ? 2 : 1, 0xfff4c0);
        }
    }
}

static void top(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    Pic p = { s->top, TW, TH };
    int f = frame(c->t), lf = logo_frame(c), hit = lf - CHORD;
    float beat = c->cue >= 0 ? expf(-fmodf(c->cue, 60 / 156.0f) * 7) : 0;
    float power = .72f + (lf > 0 ? fminf(lf / 132.0f, 1) * .3f : 0) + .09f * beat + (hit >= 0 && hit < 40 ? (40 - hit) * .008f : 0);

    memcpy(s->top, s->sky, sizeof(s->top));
    /* speed lines, redrawn like on paper, at 12 frames a second */
    int draw = f / 5;
    for (int i = 0; i < 90; i++) {
        float a = i * .0698f + rnd(i, draw, 60) / 1000.0f, r0 = (hit >= 0 && hit < 50 ? 90 : 150) + rnd(i, draw + 7, 90), w = .004f + rnd(i, draw + 3, 10) * .0011f;
        for (float r = r0; r < 330; r += .7f) {
            float wide = (r - r0) * w * 1.6f, X = 240 + cosf(a) * r, Y = 100 + sinf(a) * r / 1.25f;
            for (float q = -wide; q <= wide; q += .8f) blend(&p, (int)(X - sinf(a) * q), (int)(Y + cosf(a) * q), i % 3 ? 0xfff0b4 : 0x2a1040, i % 3 ? 6 : 5);
        }
    }
    glow(&p, 240, 104, 170, 100, 0xfff2b0, 7 + (int)(beat * 4));
    aura(s, 1, AX, GROUND - 58, c->t, power);
    aura(s, 2, DX + 4, GROUND - 66, c->t + 50, power * 1.05f);
    stones(&p, 0, c->t, lf > 60 ? 2.4f : 1);
    for (int i = GROUND * TW; i < TW * TH; i++) if (s->land[i]) {
        uint32_t o = s->land[i];
        if (i / TW < GROUND + 30) {
            int d = abs(i % TW - (i % TW < 240 ? AX : DX)), k = (110 - d) / 10 - (i / TW - GROUND) / 4;
            if (k > 0) o = mix(o, i % TW < 240 ? 0x2b86f0 : 0xe02c5c, k + (bayer[i / TW & 3][i & 3] > 7));
        }
        s->top[i] = o;
    }
    float charge = lf < 0 ? .2f : fminf(.2f + lf / 165.0f, 1);
    memset(s->who, 0, sizeof(s->who));
    int fired = lf < 0 ? -1 : lf - CHORD, back = fired >= 0 && fired < 10 ? 3 - fired / 3 : fired >= 0 ? frame(c->t) / 3 & 1 : 0;    /* the push goes through them */
    runner(&(Fig){ { s->who, TW, TH }, AX - back, GROUND, .78f, -.62f }, c->t, beat, charge);
    giant(&(Fig){ { s->who, TW, TH }, DX + back, GROUND, -.78f, -.62f }, c->t, beat, charge, fired >= 0);
    for (int y = 1; y < TH - 1; y++) for (int x = 1; x < TW - 1; x++) {
        int i = y * TW + x; uint32_t o = s->who[i], fire = x < 240 ? 0x9ce8ff : 0xff9a80;
        if (o) {                                                /* rims lit by their own fire */
            int back = x < 240 ? !s->who[i - 1] : !s->who[i + 1];
            if (back || !s->who[i - TW]) o = fire;
            s->top[i] = o;
        } else if (s->who[i - 1] || s->who[i + 1] || s->who[i + TW] || s->who[i - TW]) s->top[i] = LINE;
    }
    if (fired < 0) powers(s, c->t, beat, charge);
    waves(s, c->t, beat, fired);
    for (int m = 0; m < 2; m++) for (int k = 0; k < 2; k++) {   /* little bolts jump around them */
        int seed = f / 4 * 2 + m + k * 77, cx = m ? DX : AX;
        if (rnd(seed, 1, 5) > 1 + (hit > 0)) continue;
        float x = cx + rnd(seed, 2, 130) - 65, y = GROUND - 10 - rnd(seed, 3, 130);
        for (int j = 0; j < 5; j++) { float X = x + rnd(seed, 10 + j, 21) - 10, Y = y + rnd(seed, 20 + j, 13) - 3; line(&p, x, y, X, Y, 1, 0xffffff); x = X; y = Y; }
    }
    fade_in(&p, c->t);
    letters(&p, lf, c->cue >= 0 ? CHORD + frame(c->cue) : lf);
    if (hit >= 0 && hit < 8) for (int i = 0; i < TW * TH; i++) s->top[i] = mix(s->top[i], 0xffffff, 14 - hit * 2);

    /* every letter that lands shakes the picture */
    int sh = 0, since = lf - land(0);
    if (since >= 0 && since < 9 * NL && since % 9 < 4) sh = 2 - since % 9 / 2;
    if (hit >= 0 && hit < 16) sh = 4 - hit / 4;
    if (sh) {
        int dy = f & 2 ? sh : -sh;
        if (dy > 0) memmove(s->top + dy * TW, s->top, (size_t)(TH - dy) * TW * 4);
        else memmove(s->top, s->top - dy * TW, (size_t)(TH + dy) * TW * 4);
    }
    put_top(s->top, dst, stride);
}

static void bottom(Scene *s, const Clock *c, uint8_t *dst, uint32_t stride)
{
    Pic p = { s->bot, BW, BH };
    int lf = logo_frame(c), hit = lf - CHORD;
    float beat = c->cue >= 0 ? expf(-fmodf(c->cue, 60 / 156.0f) * 6) : 0, open = lf < 0 ? .45f : fminf(.45f + lf / 240.0f, 1);
    static const uint32_t fire[] = { 0x6a1430, 0xc4303a, 0xff7a2c, 0xffc83c, 0xfff4a8, 0xffffff };

    for (int y = 0; y < BH; y++) { float mid = crack_at(y); for (int x = 0; x < BW; x++) {
        int i = y * BW + x, k = s->split[i];
        uint32_t o = s->ground[i];
        float d = fabsf(x - mid);
        if (k && k > (1 - open) * 40) o = ramp(fire, 6, (int)(k * 1.6f + mist(x * .13f, y * .09f + c->t * 3) * 44 + beat * 18 - 12), x, y);
        else {
            if (k) o = c_rock[0];
            int g = (int)((58 * open + beat * 14 - d) / 7);
            if (g > 0) o = mix(o, 0xff7a2c, (g > 9 ? 9 : g) + (bayer[y & 3][x & 3] > 7));
        }
        /* and the two colours from above */
        int up = (90 - y) / 12 + (bayer[y & 3][x & 3] > 7);
        if (up > 0) o = mix(o, x < 160 ? 0x2b86f0 : 0xe02c5c, up * abs(x - 160) / 160);
        if (hit >= 0 && hit < 44) {                             /* the blast rolls over the ground */
            float r = hypotf(x - 160, (y + 30) * 1.4f) - hit * 11;
            if (r > -16 && r < 0) o = mix(o, 0xfff0c8, 12 + (int)(r / 2));
        }
        s->bot[i] = o;
    } }
    if (!splash_update) {
        int y = 196, lean = hit >= 0 && hit < 50 ? 3 : 0;
        for (int u = -8; u <= 8; u++) for (int v = -2; v <= 2; v++) if (u * u + 9 * v * v < 64) blend(&p, 84 + u + lean, y + 1 + v, 0, 8);
        pebble(&p, 84 - lean, y - (int)(beat * 2.4f), 1, 0, blinks(c->t), 0xffc83c, 0xc47a1c);
        for (int k = 0; k < 12; k++) {                          /* the scarf blows away from it all */
            int w = (int)(2.2f * sinf(c->t * 13 - k * .8f) * k / 7);
            box(&p, 76 - lean - k, y - 6 + w, 77 - lean - k, y - 3 + w, k % 5 == 4 ? 0xc47a1c : 0xffc83c);
            dab(&p, 76 - lean - k, y - 7 + w, 0x1a1428); dab(&p, 76 - lean - k, y - 3 + w, 0x1a1428);
        }
    }
    stones(&p, 1, c->t, lf > 60 ? 2.4f : 1);
    for (int i = 0; i < 46; i++) {                              /* embers */
        float a = fmodf(c->t * (30 + rnd(i, 1, 50)) + rnd(i, 2, 260), 260);
        int y = BH + 10 - (int)a, x = (int)(crack_at(y < 0 ? 0 : y) + rnd(i, 3, 80) - 40 + 6 * sinf(c->t * 3 + i));
        dab(&p, x, y, i % 3 ? 0xffc83c : 0xfff4a8); if (i % 4 == 0) dab(&p, x, y - 1, 0xff7a2c);
    }
    fade_in(&p, c->t);
    if (splash_update) {
        static const Tones k = { 0xfff4d8, 0xffc04c, 0xff6a3c, 0x1a0826, 0xffd23c, 0x38203a, { 0xb01020, 0xff5a18, 0xffb02c, 0xfff48c } };
        if (update_panel(&p, c->t, 0x1c0a26, 14, 0xe4281c, 0xffd23c)) update_words(&p, splash_update, c->t, &k);
    } else note(&p, s->first, c->t, 0x1c0a26, 0xffd23c, 0xfff4d8);
    put_bottom(s->bot, dst, stride);
}

const Style style_shonen = { "shonen", 30, create, top, bottom, destroy };
