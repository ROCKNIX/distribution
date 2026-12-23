// SPDX-License-Identifier: GPL-2.0
/*
 * The update screen's data. init does the update; device.init writes one line
 * to /run/rocknix-splash/update for every step it takes. This follows that
 * file and measures how far the slow steps are:
 *
 *   checking    the read position of md5sum, from /proc/<pid>/fdinfo
 *   installing  the size of the new file and how much of it is on the card
 *
 * It only ever looks. The update neither waits for this nor depends on it.
 */
#include <ctype.h>
#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "scene.h"
#include "raster.h"
#include "sans.h"
#include "update.h"

#define QUIET_MAX 600           /* s without any news; then show the console */

static Update up;
const Update *splash_update;

static int feed = -1, procfd = -1;
static char line[256];
static unsigned fill_at;
static float lo, hi, part, began, news, looked;
static char watch[16], target[128], versions[40];
static long long target_size;
static int leave, restart;      /* seconds init counts down after a failure */
static float left_at;

/* ---- measuring ---- */

static int read_at(const char *name, char *buf, size_t n)
{
    int f = openat(procfd, name, O_RDONLY | O_CLOEXEC);
    if (f < 0) return -1;
    ssize_t r = read(f, buf, n - 1);
    close(f);
    buf[r > 0 ? r : 0] = 0;
    return r > 0 ? 0 : -1;
}

/* How far a program has read the file called name; -1 if none has it open */
static float read_part(const char *name)
{
    static char found[80];          /* "<pid>/fd/<n>" */
    float got = -1;
    for (int pass = found[0] ? 0 : 1; pass < 2 && got < 0; pass++) {
        if (pass) {
            int d = openat(procfd, ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
            DIR *p = d < 0 ? NULL : fdopendir(d);
            struct dirent *e, *g;
            found[0] = 0;
            if (!p) return -1;
            while (!found[0] && (e = readdir(p))) {
                char dir[32];
                if (!isdigit((unsigned char)e->d_name[0]) || strlen(e->d_name) > 12) continue;
                snprintf(dir, sizeof(dir), "%.12s/fd", e->d_name);
                int fd = openat(procfd, dir, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
                DIR *q = fd < 0 ? NULL : fdopendir(fd);
                if (!q) continue;
                while (!found[0] && (g = readdir(q))) {
                    char to[512];
                    ssize_t n = readlinkat(dirfd(q), g->d_name, to, sizeof(to) - 1);
                    if (n <= 0) continue;
                    to[n] = 0;
                    const char *base = strrchr(to, '/');
                    if (base && !strcmp(base + 1, name) && strncmp(to, "/flash/", 7))
                        snprintf(found, sizeof(found), "%.12s/fd/%.12s", e->d_name, g->d_name);
                }
                closedir(q);
            }
            closedir(p);
        }
        if (!found[0]) return -1;
        struct stat st;
        char info[96], buf[256], to[512];
        long long pos;
        ssize_t n = readlinkat(procfd, found, to, sizeof(to) - 1);
        to[n > 0 ? n : 0] = 0;
        const char *base = strrchr(to, '/'), *fd = strstr(found, "/fd/");
        snprintf(info, sizeof(info), "%.*s/fdinfo/%s", (int)(fd - found), found, fd + 4);
        if (base && !strcmp(base + 1, name) && !fstatat(procfd, found, &st, 0) && st.st_size > 0 &&
            !read_at(info, buf, sizeof(buf)) && sscanf(buf, "pos: %lld", &pos) == 1)
            got = (float)((double)pos / st.st_size);
        else found[0] = 0;
    }
    return got;
}

/* dd fills the page cache first and waits for the card at the very end. The
 * size alone would sit at 100% for a long time, and what has reached the card
 * alone would not move at first. Half of each moves all the time and is only
 * full when everything is really written. */
static float written_part(void)
{
    struct stat st;
    char buf[2048];
    long long wait = 0, kb;
    if (target_size <= 0 || stat(target, &st)) return -1;
    if (!read_at("meminfo", buf, sizeof(buf))) {
        const char *p = strstr(buf, "\nDirty:");
        if (p && sscanf(p + 7, "%lld", &kb) == 1) wait += kb * 1024;
        p = strstr(buf, "\nWriteback:");
        if (p && sscanf(p + 11, "%lld", &kb) == 1) wait += kb * 1024;
    }
    float all = (float)((double)st.st_size / target_size);
    float safe = clampf((float)((double)(st.st_size - wait) / target_size), 0, 1);
    return clampf((all + safe) / 2, 0, 1);
}

/* ---- the feed ---- */

static void say(char *dst, size_t n, const char *t) { snprintf(dst, n, "%s", t); }
#define SAY(field, t) say(up.field, sizeof(up.field), t)

static void step(int n, const char *what, float from, float to, float t)
{
    up.step = n;
    SAY(what, what);
    lo = from; hi = to; part = 0; began = t;
    watch[0] = target[0] = 0;
}

static void take(char *l, float t)
{
    char a[128] = "", b[64] = "";
    news = t;
    if (!strcmp(l, "text")) { leave = 1; return; }
    if (up.state == UP_DONE) return;
    if (sscanf(l, "fail %63s %d", b, &restart) == 2) {
        const char *why = strstr(l, " : ");
        if (up.state != UP_FAIL) up.since = t;
        up.state = UP_FAIL;
        left_at = t;
        SAY(head, "Update not installed");
        SAY(what, why ? why + 3 : "Something went wrong");
        SAY(foot, "Your current version is unchanged");
        restart = !strcmp(b, "reboot") ? -restart : restart;
        return;
    }
    if (up.state == UP_FAIL) return;
    if (!strcmp(l, "prepare")) step(1, "Opening the update", 0, 0.03f, t);
    else if (!strcmp(l, "clean")) step(up.step, "Cleaning up", up.pct, up.pct, t);
    else if (sscanf(l, "check %15s", b) == 1) {
        int sys = !strcmp(b, "SYSTEM");
        step(2, "Checking the update", sys ? 0.05f : 0.03f, sys ? 0.33f : 0.05f, t);
        say(watch, sizeof(watch), b);
    } else if (sscanf(l, "install %15s %lld %127s", b, &target_size, a) == 3) {
        int sys = !strcmp(b, "System");
        step(3, "Installing", sys ? 0.35f : 0.33f, sys ? 0.95f : 0.35f, t);
        say(target, sizeof(target), a);
    } else if (!strcmp(l, "boot")) step(4, "Updating boot files", 0.95f, 0.99f, t);
    else if (sscanf(l, "versions %18s %18s", a, b) == 2) {
        snprintf(versions, sizeof(versions), "%.18s > %.18s", a, b);
        SAY(info, versions);
    } else if (!strcmp(l, "done")) {
        up.state = UP_DONE;
        up.since = t;
        up.step = UP_STEPS;
        up.pct = 1;
        SAY(head, "Update complete");
        SAY(what, "Restarting");
        SAY(foot, "");
    }
}

int update_begin(int run, int proc)
{
    feed = openat(run, "update", O_RDONLY | O_CLOEXEC);
    procfd = proc;
    if (feed < 0) return -1;
    SAY(head, "Updating ROCKNIX");
    SAY(foot, "Do not turn off your Duo");
    step(1, "Getting ready", 0, 0.03f, 0);
    splash_update = &up;
    return 0;
}

int update_poll(float t)
{
    char ch[256];
    ssize_t n;
    static float was;
    float dt = clampf(t - was, 0, 0.5f);
    was = t;

    while ((n = read(feed, ch, sizeof(ch))) > 0)
        for (ssize_t i = 0; i < n; i++) {
            if (ch[i] != '\n') {
                if (fill_at < sizeof(line) - 1) line[fill_at++] = ch[i];
                continue;
            }
            line[fill_at] = 0;
            fill_at = 0;
            take(line, t);
        }

    if (up.state == UP_FAIL) {
        int s = abs(restart) - (int)(t - left_at);
        if (s > 0) snprintf(up.info, sizeof(up.info), "%s in %d seconds", restart < 0 ? "Restarting" : "Starting normally", s);
        else SAY(info, restart < 0 ? "Restarting" : "Starting normally");
    } else if (up.state == UP_RUN) {
        if (t - looked > 0.25f) {
            looked = t;
            float p = watch[0] ? read_part(watch) : target[0] ? written_part() : -1;
            if (p > part) { part = clampf(p, 0, 1); news = t; }
        }
        /* what cannot be measured creeps along and never arrives */
        float p = watch[0] || target[0] ? part : 1 - expf(-(t - began) / 6);
        float want = lo + (hi - lo) * p;
        if (want > up.pct) up.pct += (want - up.pct) * (1 - expf(-dt * 5));
    }
    return leave || (up.state == UP_RUN && t - news > QUIET_MAX) ? -1 : 0;
}

/* ---- capitals made of dots ---- */

static const char dot_set[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789%.,-+_:>'";
static const uint8_t dot_font[][7] = {
    { 14,17,17,31,17,17,17 }, { 30,17,17,30,17,17,30 }, { 14,17,16,16,16,17,14 }, { 30,17,17,17,17,17,30 },
    { 31,16,16,30,16,16,31 }, { 31,16,16,30,16,16,16 }, { 15,16,16,19,17,17,15 }, { 17,17,17,31,17,17,17 },
    { 14,4,4,4,4,4,14 }, { 7,2,2,2,2,18,12 }, { 17,18,20,24,20,18,17 }, { 16,16,16,16,16,16,31 },
    { 17,27,21,21,17,17,17 }, { 17,25,21,19,17,17,17 }, { 14,17,17,17,17,17,14 }, { 30,17,17,30,16,16,16 },
    { 14,17,17,17,21,18,13 }, { 30,17,17,30,20,18,17 }, { 15,16,16,14,1,1,30 }, { 31,4,4,4,4,4,4 },
    { 17,17,17,17,17,17,14 }, { 17,17,17,17,17,10,4 }, { 17,17,17,21,21,27,17 }, { 17,17,10,4,10,17,17 },
    { 17,17,10,4,4,4,4 }, { 31,1,2,4,8,16,31 },
    { 14,17,19,21,25,17,14 }, { 4,12,4,4,4,4,14 }, { 14,17,1,6,8,16,31 }, { 30,1,1,14,1,1,30 },
    { 2,6,10,18,31,2,2 }, { 31,16,30,1,1,17,14 }, { 14,16,16,30,17,17,14 }, { 31,1,2,4,8,8,8 },
    { 14,17,17,14,17,17,14 }, { 14,17,17,15,1,1,14 },
    { 25,25,2,4,8,19,19 }, { 0,0,0,0,0,12,12 }, { 0,0,0,0,4,4,8 }, { 0,0,0,14,0,0,0 }, { 0,4,4,31,4,4,0 },
    { 0,0,0,0,0,0,31 }, { 0,12,12,0,12,12,0 }, { 8,4,2,1,2,4,8 }, { 4,4,8,0,0,0,0 },
};

int dots_width(const char *t, int zoom) { return ((int)strlen(t) * 6 - 1) * zoom; }

void dots_text(const char *t, int x, int y, int zoom, Dot put, void *ctx)
{
    for (; *t; t++, x += 6 * zoom) {
        const char *p = strchr(dot_set, toupper((unsigned char)*t));
        if (!p) continue;
        for (int v = 0; v < 7 * zoom; v++)
            for (int u = 0; u < 5 * zoom; u++)
                if (dot_font[p - dot_set][v / zoom] >> (4 - u / zoom) & 1) put(ctx, x + u, y + v);
    }
}

/* ---- smooth letters ---- */

typedef struct { uint8_t *px; int lum; } Pen;

static void put_cov(void *ctx, int x, int y, float cov)
{
    const Pen *p = ctx;
    uint8_t *o = p->px + y * BOT_W + x, v = (uint8_t)(cov * p->lum);
    if (v > *o) *o = v;
}

static const Glyph *glyph(char c)
{
    for (unsigned i = 0; i < sizeof(sans) / sizeof(*sans); i++) if (sans[i].c == c) return &sans[i];
    return NULL;
}

static void write_line(uint8_t *px, const char *t, float size, int y, int lum)
{
    float k = size / 1000, w = 0;
    const Glyph *g;
    Pen pen = { px, lum };
    for (const char *p = t; *p; p++) if ((g = glyph(*p))) w += g->adv * k;
    float x = (BOT_W - w) / 2;
    for (const char *p = t; *p; p++) {
        if (!(g = glyph(*p))) continue;
        Shape s = { 0 };
        path(&s, g->d, k, x, y);
        fill(&s, BOT_W, BOT_H, put_cov, &pen);
        free(s.e);
        x += g->adv * k;
    }
}

void sans_note(const char *note, float t, uint8_t *dst, uint32_t stride)
{
    static uint8_t *px;
    uint32_t in = (uint32_t)(256 * clampf((t - 0.7f) / 0.8f, 0, 1));
    if (!px) {
        if (!(px = calloc(BOT_W * BOT_H, 1))) return;
        write_line(px, note, 36, BOT_H - 84, 235);
    }
    for (int y = BOT_H - 130; y < BOT_H - 60; y++)
        for (int x = 0; x < BOT_W; x++) {
            uint32_t k = px[y * BOT_W + x] * in >> 8;
            uint8_t *o = dst + (size_t)y * stride + x * 4;
            if (k) for (int i = 0; i < 3; i++) o[i] = (uint8_t)((o[i] * (255 - k) + 245 * k) / 255);
        }
}

#define BAR_W 820
#define BAR_H 16
#define BAR_Y 500

void sans_screen(const Update *u, float t, uint8_t *dst, uint32_t stride)
{
    static uint8_t *px;
    static char have[200];
    char want[200], num[8];
    uint32_t in = (uint32_t)(256 * clampf((t - 0.5f) / 0.6f, 0, 1));

    if (!px && !(px = malloc(BOT_W * BOT_H))) return;
    snprintf(num, sizeof(num), "%d%%", (int)(u->pct * 100 + 0.01f));
    snprintf(want, sizeof(want), "%d%d%s|%s|%s|%s|%s", u->state, u->step, num, u->head, u->what, u->info, u->foot);
    if (strcmp(want, have)) {           /* letters only when they change */
        char s[64];
        strcpy(have, want);
        memset(px, 0, BOT_W * BOT_H);
        if (u->state == UP_FAIL) {
            write_line(px, u->head, 76, 350, 255);
            write_line(px, u->what, 42, 450, 235);
            write_line(px, u->foot, 34, 560, 180);
            write_line(px, u->info, 34, 850, 180);
        } else {
            write_line(px, u->head, 44, 170, 235);
            write_line(px, num, 220, 430, 255);
            if (u->state == UP_DONE) say(s, sizeof(s), u->what);
            else snprintf(s, sizeof(s), "%d of %d:  %s", u->step, UP_STEPS, u->what);
            write_line(px, s, 40, 595, 235);
            write_line(px, u->info, 32, 660, 165);
            write_line(px, u->foot, 38, 850, 235);
        }
    }
    for (int y = 0; y < BOT_H; y++) {
        const uint8_t *a = px + y * BOT_W;
        uint8_t *o = dst + (size_t)y * stride;
        for (int x = 0; x < BOT_W; x++) {
            if (!a[x]) continue;
            uint32_t k = a[x] * in >> 8;
            for (int i = 0; i < 3; i++) o[x * 4 + i] = (uint8_t)((o[x * 4 + i] * (255 - k) + 245 * k) / 255);
        }
    }
    if (u->state == UP_FAIL) return;

    /* the bar, with round ends and a light that keeps moving along it */
    float r = BAR_H / 2.0f, x0 = (BOT_W - BAR_W) / 2.0f, end = x0 + BAR_H + (BAR_W - BAR_H) * u->pct;
    float sheen = x0 + fmodf(t * 420, BAR_W + 500) - 200;
    for (int y = BAR_Y - 1; y < BAR_Y + BAR_H + 1; y++)
        for (int x = (int)x0 - 1; x < x0 + BAR_W + 1; x++) {
            float px_ = x + 0.5f, dy = y + 0.5f - (BAR_Y + r);
            float all = clampf(r + 0.5f - hypotf(px_ - clampf(px_, x0 + r, x0 + BAR_W - r), dy), 0, 1);
            float on = clampf(r + 0.5f - hypotf(px_ - clampf(px_, x0 + r, end - r), dy), 0, 1);
            float s = u->state == UP_RUN ? expf(-(px_ - sheen) * (px_ - sheen) / 5000) : 0;
            uint8_t *o = dst + (size_t)y * stride + x * 4;
            const float full[3] = { 85 + 60 * s, 85 + 80 * s, 255 };
            for (int i = 0; i < 3; i++) {
                float v = o[i] + (70 - o[i]) * all * 0.8f * in / 256;
                o[i] = (uint8_t)(v + (full[i] - v) * on * in / 256);
            }
        }
}
