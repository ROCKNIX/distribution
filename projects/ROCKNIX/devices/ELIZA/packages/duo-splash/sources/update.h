/* SPDX-License-Identifier: GPL-2.0 */
/* What the update screen has to say, and the ways to write it */
#ifndef UPDATE_H
#define UPDATE_H
#include <stdint.h>

enum { UP_RUN, UP_DONE, UP_FAIL };

typedef struct {
    int state;
    int step;               /* 1..UP_STEPS */
    float pct;              /* 0..1, never goes back */
    float since;            /* time the state last changed */
    char head[32];          /* "Updating ROCKNIX" */
    char what[40];          /* the current step, or what went wrong */
    char info[40];          /* the versions, or what happens next */
    char foot[40];
} Update;

#define UP_STEPS 4

/* NULL while booting normally */
extern const Update *splash_update;

/* 5 x 7 capitals for the pixel styles; put() is called for every dot */
typedef void (*Dot)(void *ctx, int x, int y);
int dots_width(const char *t, int zoom);
void dots_text(const char *t, int x, int y, int zoom, Dot put, void *ctx);

/* The whole screen in smooth letters over what is already in dst */
void sans_screen(const Update *u, float t, uint8_t *dst, uint32_t stride);

/* One quiet line near the bottom edge */
void sans_note(const char *note, float t, uint8_t *dst, uint32_t stride);

/* The feed from device.init. update_poll returns -1 when the text console
 * has to come back. */
int update_begin(int run, int proc);
int update_poll(float t);
#endif
