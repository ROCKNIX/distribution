/* SPDX-License-Identifier: GPL-2.0 */
#ifndef SCENE_H
#define SCENE_H
#include <stdint.h>

/* Panels, in the panel's own (native) pixel order */
#define TOP_NW 1080
#define TOP_NH 1920
#define BOT_W  1280
#define BOT_H  960

/* The logo animation takes this long; after it, the picture stays */
#define SCENE_END 4.2f
/* and from here on nothing is missing any more */
#define LOGO_DONE 3.0f

typedef struct {
    float t;            /* seconds since the first frame */
    float logo;         /* the same for the logo; below 0 it has yet to come */
    float load;         /* 0..1 how far an update is, or -1 when booting */
    float cue;          /* place in the main tune in seconds, or -1 */
} Clock;

typedef struct Scene Scene;

/* Frames are XRGB8888 with a stride in bytes; draw the top before the bottom */
typedef struct {
    const char *name;   /* value of rocknix.splash.style */
    int load_fps;       /* after the logo: leave the CPU to the boot */
    Scene *(*create)(int first_boot);
    void (*top)(Scene *, const Clock *, uint8_t *dst, uint32_t stride);
    void (*bottom)(Scene *, const Clock *, uint8_t *dst, uint32_t stride);
    void (*destroy)(Scene *);
} Style;

extern const Style style_retro, style_8bit, style_smooth, style_plain, style_classic, style_adventure,
    style_mecha, style_shonen, style_magical, style_ninja, style_voxel;

/* A line for the bottom screen, or NULL */
extern const char *splash_note;

/* Counts the hops */
extern int splash_hops;

/* Something that hops from stop to stop as the boot goes on. Every hop takes
 * the same time however slow the boot is. */
typedef struct { int at, from, beat; float since; } Hopper;

/* A hop is announced this long before it shows, so that its sound is there in
 * time, and it starts on the beat of the tune when there is one. */
#define HOP_LEAD 0.06f

static inline float hop(Hopper *h, const Clock *c, int stops, float secs, float beat)
{
    int want = (int)(c->load * (stops - 1));
    if (c->load < 0) { h->at = h->from = 0; h->since = c->t; return 1; }
    int now = c->cue < 0 ? h->beat + 1 : (int)((c->cue + HOP_LEAD) / beat);
    if (want > h->at && c->t - h->since >= secs && now != h->beat) {
        h->from = h->at++;
        splash_hops++;
        h->since = c->t + HOP_LEAD;
    }
    h->beat = now;
    float f = (c->t - h->since) / secs;
    if (h->from == h->at || f >= 1) return 1;                  /* standing */
    if (f < 0) return 0;
    return f;
}
#endif
