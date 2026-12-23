// SPDX-License-Identifier: GPL-2.0
/*
 * Boot splash for the Retroid Pocket Duo.
 *
 * /dev/fb0 is one framebuffer shared by both panels, so it cannot show a
 * different picture on each. This talks to KMS directly: one buffer pair per
 * panel. The bottom panel runs in command mode and only refreshes on a commit,
 * hence real page flips instead of drawing into the visible buffer.
 *
 * The caller gets its prompt back at once. A child plays the intro, then the
 * finished picture for as long as the boot takes. Just before the compositor
 * starts, kwin.service runs handover.sh, which creates
 * /run/rocknix-splash/stop: the child then gives up DRM master, answers with
 * "free", and keeps its last frame up until the compositor replaces it.
 *
 * Sound cannot start before the main system runs, and the logo should not
 * come without its music. So the scene opens without the logo. sound.sh reads
 * the style from "sound" and creates "cue" when the music starts, and the logo
 * follows it. "pos" then says over and over which second of which track is
 * coming out of the speakers right now; the picture keeps to that and not to
 * its own clock, because nobody can say how long audio takes to get going in
 * the middle of a boot. If that takes too long the logo comes in silence, and "late"
 * tells sound.sh to skip the logo's part of the music. An update that
 * went well or badly has its own sound ("updated", "failed"), also from there:
 * nothing touches the audio hardware while the system is being written.
 *
 * With an update waiting, the same scene becomes the update screen: see
 * update.c for where it gets its facts. If anything about it goes wrong it
 * just ends, and the kernel puts the text console back, where init has been
 * writing all along.
 *
 * init moves /run, /storage and /proc under us and switches the root, so
 * everything needed later is opened as a directory before that.
 */
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <glob.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <drm/drm_mode.h>
#include "scene.h"
#include "update.h"

#define HOLD_MAX 90             /* s; then the text console comes back */
#define HOLD_MAX_FIRST 240      /* the first start also sets up the storage */
#define SOUND_WAIT 9.0f         /* s; the logo waits this long for the music */
#define SYSTEM_CFG "/storage/.config/system/configs/system.cfg"

#ifndef DEFAULT_STYLE
#define DEFAULT_STYLE "retro"
#endif

typedef struct {
    uint32_t w, h, conn, crtc, pitch, fb[2];
    size_t size;
    uint8_t *map[2];
    struct drm_mode_modeinfo mode;
    int back, pending;
} Panel;

static Panel panel[2] = { { .w = TOP_NW, .h = TOP_NH }, { .w = BOT_W, .h = BOT_H } };
int splash_hops;
const char *splash_note;
static const Style *style;
static uint8_t *bottom;         /* cached copy; panel memory is slow to read */
static uint8_t *spare;          /* stands in for a missing top panel */

static int xioctl(int fd, unsigned long rq, void *arg)
{
    int r;
    do r = ioctl(fd, rq, arg); while (r == -1 && (errno == EINTR || errno == EAGAIN));
    return r;
}

static float now(void)
{
    static struct timespec t0;
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    if (!t0.tv_sec) t0 = t;
    return (t.tv_sec - t0.tv_sec) + (t.tv_nsec - t0.tv_nsec) / 1e9f;
}

static int make_buffer(int fd, Panel *p, int i)
{
    struct drm_mode_create_dumb c = { .width = p->w, .height = p->h, .bpp = 32 };
    if (xioctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &c)) return -1;
    struct drm_mode_fb_cmd2 f = { .width = p->w, .height = p->h, .pixel_format = DRM_FORMAT_XRGB8888,
                                  .handles = { c.handle }, .pitches = { c.pitch } };
    struct drm_mode_map_dumb m = { .handle = c.handle };
    if (xioctl(fd, DRM_IOCTL_MODE_ADDFB2, &f) || xioctl(fd, DRM_IOCTL_MODE_MAP_DUMB, &m)) return -1;
    void *q = mmap(NULL, c.size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, m.offset);
    if (q == MAP_FAILED) return -1;
    memset(q, 0, c.size);
    p->map[i] = q; p->fb[i] = f.fb_id; p->pitch = c.pitch; p->size = c.size;
    return 0;
}

/* Match connectors to the two panels by their native size */
static int find_panels(int fd)
{
    uint32_t crtcs[16], conns[16], used = 0;
    struct drm_mode_card_res r = { 0 };
    int found = 0;

    if (xioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &r)) return 0;
    if (!r.count_connectors || !r.count_crtcs || r.count_connectors > 16 || r.count_crtcs > 16) return 0;
    struct drm_mode_card_res g = { .count_crtcs = r.count_crtcs, .count_connectors = r.count_connectors,
        .crtc_id_ptr = (uintptr_t)crtcs, .connector_id_ptr = (uintptr_t)conns };
    if (xioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &g)) return 0;

    for (uint32_t i = 0; i < r.count_connectors; i++) {
        struct drm_mode_modeinfo modes[32];
        uint32_t encs[8];
        struct drm_mode_get_connector n = { .connector_id = conns[i] };
        if (xioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &n)) continue;
        if (n.connection != 1 || !n.count_modes || n.count_modes > 32 || !n.count_encoders || n.count_encoders > 8)
            continue;
        struct drm_mode_get_connector c = { .connector_id = conns[i], .count_modes = n.count_modes,
            .count_encoders = n.count_encoders, .modes_ptr = (uintptr_t)modes, .encoders_ptr = (uintptr_t)encs };
        if (xioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &c)) continue;
        if (c.connector_type != DRM_MODE_CONNECTOR_DSI) continue;

        for (int k = 0; k < 2; k++) {
            Panel *p = &panel[k];
            uint32_t m = 0;
            if (p->conn) continue;
            while (m < n.count_modes && (modes[m].hdisplay != p->w || modes[m].vdisplay != p->h)) m++;
            if (m == n.count_modes) continue;
            p->mode = modes[m];

            struct drm_mode_get_encoder e = { .encoder_id = c.encoder_id ? c.encoder_id : encs[0] };
            if (xioctl(fd, DRM_IOCTL_MODE_GETENCODER, &e)) continue;
            /* Keep the CRTC and refresh rate the console already runs, if any */
            int at = -1;
            for (uint32_t j = 0; j < r.count_crtcs; j++)
                if (e.crtc_id && crtcs[j] == e.crtc_id && !(used >> j & 1)) at = j;
            if (at >= 0) {
                struct drm_mode_crtc cur = { .crtc_id = crtcs[at] };
                if (!xioctl(fd, DRM_IOCTL_MODE_GETCRTC, &cur) && cur.mode_valid &&
                    cur.mode.hdisplay == p->w && cur.mode.vdisplay == p->h)
                    p->mode = cur.mode;
            }
            for (uint32_t j = 0; at < 0 && j < r.count_crtcs; j++)
                if ((e.possible_crtcs >> j & 1) && !(used >> j & 1)) at = j;
            if (at < 0) continue;
            used |= 1u << at;
            p->crtc = crtcs[at];
            p->conn = conns[i];
            found++;
            break;
        }
    }
    return found;
}

static int show(int fd, Panel *p, int i)
{
    struct drm_mode_crtc c = { .crtc_id = p->crtc, .fb_id = p->fb[i], .mode = p->mode, .mode_valid = 1,
        .set_connectors_ptr = (uintptr_t)&p->conn, .count_connectors = 1 };
    return xioctl(fd, DRM_IOCTL_MODE_SETCRTC, &c);
}

static int open_card(void)
{
    for (int i = 0; i < 8; i++) {
        char name[32];
        snprintf(name, sizeof(name), "/dev/dri/card%d", i);
        int fd = open(name, O_RDWR | O_CLOEXEC);
        if (fd < 0) continue;
        panel[0].conn = panel[1].conn = 0;
        if (find_panels(fd) && !xioctl(fd, DRM_IOCTL_SET_MASTER, NULL)) return fd;
        close(fd);
    }
    return -1;
}

static void draw(Scene *s, const Clock *c)
{
    if (panel[0].conn) style->top(s, c, panel[0].map[panel[0].back], panel[0].pitch);
    else style->top(s, c, spare, TOP_NW * 4);     /* the water needs it */
    if (panel[1].conn) {
        Panel *p = &panel[1];
        style->bottom(s, c, bottom, BOT_W * 4);
        for (int y = 0; y < BOT_H; y++)
            memcpy(p->map[p->back] + (size_t)y * p->pitch, bottom + (size_t)y * BOT_W * 4, BOT_W * 4);
    }
}

/* Put the back buffers up on both panels and wait until they are */
static int flip(int fd)
{
    for (int k = 0; k < 2; k++) {
        Panel *p = &panel[k];
        if (!p->conn) continue;
        struct drm_mode_crtc_page_flip f = { .crtc_id = p->crtc, .fb_id = p->fb[p->back],
            .flags = DRM_MODE_PAGE_FLIP_EVENT, .user_data = k };
        if (xioctl(fd, DRM_IOCTL_MODE_PAGE_FLIP, &f)) return -1;
        p->pending = 1;
    }
    while (panel[0].pending || panel[1].pending) {
        struct pollfd pf = { .fd = fd, .events = POLLIN };
        char buf[1024];
        if (poll(&pf, 1, 500) <= 0) return -1;
        ssize_t n = read(fd, buf, sizeof(buf));
        for (ssize_t o = 0; o + (ssize_t)sizeof(struct drm_event) <= n;) {
            struct drm_event ev;
            memcpy(&ev, buf + o, sizeof(ev));
            if (ev.length < sizeof(ev)) return -1;
            if (ev.type == DRM_EVENT_FLIP_COMPLETE) {
                struct drm_event_vblank v;
                memcpy(&v, buf + o, sizeof(v));
                if (v.user_data < 2) panel[v.user_data].pending = 0;
            }
            o += ev.length;
        }
    }
    panel[0].back ^= 1; panel[1].back ^= 1;
    return 0;
}

static int still_ours(int fd)
{
    for (int k = 0; k < 2; k++) {
        struct drm_mode_crtc c = { .crtc_id = panel[k].crtc };
        if (panel[k].conn && !xioctl(fd, DRM_IOCTL_MODE_GETCRTC, &c) && c.fb_id &&
            (c.fb_id == panel[k].fb[0] || c.fb_id == panel[k].fb[1]))
            return 1;
    }
    return 0;
}

/* Text has to stay readable while debugging the boot */
static int want_console(void)
{
    char cmd[4096] = " ";
    int fd = open("/proc/cmdline", O_RDONLY);
    if (fd >= 0) {
        ssize_t n = read(fd, cmd + 1, sizeof(cmd) - 2);
        if (n > 0) cmd[n + 1] = 0;
        close(fd);
    }
    if (strstr(cmd, " nosplash") || strstr(cmd, " debugging") || strstr(cmd, " textmode") || strstr(cmd, " break="))
        return 1;
    return 0;
}

/* The same test as check_update in init */
static int update_waiting(void)
{
    glob_t g;
    static const char *const pending[] = { "/storage/.update/*.tar", "/storage/.update/*.img",
        "/storage/.update/*.img.gz" };
    for (unsigned i = 0; i < sizeof(pending) / sizeof(*pending); i++)
        if (!glob(pending[i], 0, NULL, &g)) {
            globfree(&g);
            return 1;
        }
    return !access("/storage/.update/SYSTEM", F_OK) && !access("/storage/.update/KERNEL", F_OK);
}

/* rocknix.splash.style, .random (the styles random picks from) and .sound from
 * the settings menu */
static const Style *pick_style(int *sound, int *sync)
{
    enum { LOUD = 9, ALL = 11 };    /* the two quiet ones come last */
    static const Style *const all[ALL] = { &style_retro, &style_8bit, &style_smooth, &style_adventure, &style_mecha,
        &style_shonen, &style_magical, &style_ninja, &style_voxel, &style_plain, &style_classic };
    char want[32] = DEFAULT_STYLE, line[512], picks[256] = "";
    *sound = 1;
    FILE *f = fopen(SYSTEM_CFG, "r");
    if (f) {
        while (fgets(line, sizeof(line), f)) {
            sscanf(line, "rocknix.splash.style=%31[a-z0-9]", want);
            sscanf(line, "rocknix.splash.random=%255[a-z0-9,]", picks);
            sscanf(line, "rocknix.splash.sound=%d", sound);
            sscanf(line, "rocknix.splash.sync=%d", sync);
        }
        fclose(f);
    }
    if (!strcmp(want, "random")) {
        unsigned char n = 0;
        if (getrandom(&n, 1, GRND_NONBLOCK) != 1) n = (unsigned char)(time(NULL) ^ getpid());
        const Style *from[ALL];
        int k = 0;
        for (char *save, *t = strtok_r(picks, ",", &save); t; t = strtok_r(NULL, ",", &save))
            for (int i = 0; i < ALL && k < ALL; i++) if (!strcmp(t, all[i]->name)) from[k++] = all[i];
        return k ? from[n % k] : all[n % LOUD];
    }
    for (int i = 0; i < ALL; i++) if (!strcmp(want, all[i]->name)) return all[i];
    return all[0];
}

/* Where the music is. up and at come from sound.sh: at "up" seconds after
 * power-on, second "at" of the track was heard. */
typedef struct {
    double start[12];           /* when the track began, by the last reports */
    double last_up;
    int n, tune;                /* tune: the track has no logo part */
} Music;

static double uptime(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

static void listen(Music *m, int run)
{
    char buf[64] = "", track[8] = "";
    double up, at;
    int fd = openat(run, "pos", O_RDONLY | O_CLOEXEC);
    if (fd < 0) return;
    ssize_t n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    /* half-written reports have no line end */
    if (n < 5 || buf[n - 1] != '\n' || sscanf(buf, "%lf %lf %7s", &up, &at, track) != 3 || up == m->last_up) return;
    m->last_up = up;
    int tune = !strcmp(track, "music");
    if (tune != m->tune || (m->n && up - at > m->start[(m->n - 1) % 12] + 5)) m->n = 0;   /* another track */
    m->tune = tune;
    m->start[m->n++ % 12] = up - at;
}

/* Second of the track that is heard now. A report can only be late, never
 * early, so the earliest of the last half second is the true one. */
static float heard_at(const Music *m, int sync)
{
    double s = m->start[0];
    for (int i = 1; i < m->n && i < 12; i++) if (m->start[i] < s) s = m->start[i];
    return (float)(uptime() - s - sync / 1000.0);
}

/* init leaves this behind after an update; autostart takes it away */
static int just_updated(void)
{
    char hint[8] = "";
    FILE *f = fopen("/storage/.boot.hint", "r");
    if (!f) return 0;
    if (!fgets(hint, sizeof(hint), f)) hint[0] = 0;
    fclose(f);
    return !strncmp(hint, "UPDATE", 6);
}

/* Leaves word for sound.sh, which runs when there is a system to run it */
static void tell_sound(int run, const char *name, const char *what)
{
    int f = openat(run, name, O_CREAT | O_WRONLY | O_TRUNC | O_CLOEXEC, 0644);
    if (f < 0) return;
    dprintf(f, "%s\n", what);
    close(f);
}

/* Safety net in case the handover script is not there: never keep the
 * display from a compositor that is starting. */
static int compositor_starting(int proc)
{
    int found = 0, fd = proc < 0 ? -1 : openat(proc, ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    DIR *d = fd < 0 ? NULL : fdopendir(fd);
    struct dirent *e;
    if (!d) {
        if (fd >= 0) close(fd);
        return 0;
    }
    while (!found && (e = readdir(d))) {
        char name[288], comm[32] = "";
        if (!isdigit((unsigned char)e->d_name[0])) continue;
        snprintf(name, sizeof(name), "%s/comm", e->d_name);
        int c = openat(proc, name, O_RDONLY | O_CLOEXEC);
        if (c < 0) continue;
        if (read(c, comm, sizeof(comm) - 1) > 0) found = !strncmp(comm, "kwin", 4);
        close(c);
    }
    closedir(d);
    return found;
}

/* Hand the display over without a gap */
static void let_go(int fd, int run)
{
    xioctl(fd, DRM_IOCTL_DROP_MASTER, NULL);
    int f = openat(run, "free.tmp", O_CREAT | O_WRONLY | O_TRUNC | O_CLOEXEC, 0644);
    if (f >= 0) {
        close(f);
        renameat(run, "free.tmp", run, "free");
    }
}

/* Runs until init restarts the device. After a failure the system starts
 * normally, and then this ends like the boot splash does. */
static int run_update(int fd, int run, int proc, Scene *s, int sound)
{
    Clock c = { 0, 0, -1, -1 };
    float looked = 0;
    if (nice(10) == -1) { /* fine either way */ }
    now();
    for (;;) {
        c.t = c.logo = now();
        if (update_poll(c.t)) return 1;
        const Update *u = splash_update;
        if (sound && u->state == UP_FAIL) {     /* heard if the system starts now */
            tell_sound(run, "failed", "");
            tell_sound(run, "sound", style->name);
            sound = 0;
        }
        c.load = c.logo < SCENE_END ? -1 : u->pct;
        /* the word lights up once more when all is well */
        c.cue = u->state == UP_DONE && c.load >= 0 ? c.t - u->since : -1;
        draw(s, &c);
        if (flip(fd)) return 1;
        if (!faccessat(run, "stop", F_OK, 0)) break;
        if (c.t - looked > 0.1f) {
            looked = c.t;
            if (compositor_starting(proc)) break;
        }
        float left = c.t + 1.0f / style->load_fps - now();
        if (left > 0) usleep((useconds_t)(1e6f * left));
    }
    let_go(fd, run);
    for (float end = now() + 30; now() < end && still_ours(fd);) usleep(100000);
    return 0;
}

int main(void)
{
    if (want_console()) return 0;
    int update = update_waiting();
    /* nobody to tell us how it goes */
    if (update && access("/run/rocknix-splash/update", F_OK)) return 0;

    int sound, sync = 0;
    style = pick_style(&sound, &sync);
    if (style == &style_plain || style == &style_classic) sound = 0;
    int first = 0;
    if (!update) {
        first = access("/storage/.configured", F_OK) != 0 || access("/storage/.please_resize_me", F_OK) == 0;
        if (just_updated()) splash_note = "Update complete";
    }
    int hold = first ? HOLD_MAX_FIRST : HOLD_MAX;

    int fd = open_card();
    if (fd < 0) {
        fprintf(stderr, "rocknix-splash: no Duo panels found\n");
        return 1;
    }

    mkdir("/run/rocknix-splash", 0755);
    int run = open("/run/rocknix-splash", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    int proc = open("/proc", O_RDONLY | O_DIRECTORY | O_CLOEXEC);

    pid_t pid = fork();
    if (pid) return pid < 0;

    /* init's log pipe must not wait for us */
    setsid();
    signal(SIGPIPE, SIG_IGN);
    int nul = open("/dev/null", O_RDWR);
    if (nul >= 0) { dup2(nul, 0); dup2(nul, 1); dup2(nul, 2); if (nul > 2) close(nul); }
    if (chdir("/")) return 1;

    if (update && update_begin(run, proc)) return 1;
    Scene *s = style->create(first);
    bottom = malloc(BOT_W * BOT_H * 4);
    if (!panel[0].conn) spare = malloc(TOP_NW * TOP_NH * 4);
    if (!s || !bottom || (!panel[0].conn && !spare)) return 1;
    for (int k = 0; k < 2; k++) {
        Panel *p = &panel[k];
        if (!p->conn) continue;
        if (make_buffer(fd, p, 0) || make_buffer(fd, p, 1)) return 1;
        if (show(fd, p, 0)) return 1;
        p->back = 1;
    }
    /* tells the handover script that there is somebody to wait for */
    int on = openat(run, "on", O_CREAT | O_WRONLY | O_CLOEXEC, 0644);
    if (on >= 0) close(on);
    if (update) return run_update(fd, run, proc, s, sound);
    if (sound) {
        if (splash_note) tell_sound(run, "updated", "");
        tell_sound(run, "sound", style->name);
    }

    Clock c = { 0, -1, -1, -1 };
    Music music = { .n = 0 };
    float looked = 0, cued = -1, logo_at = sound ? -1 : 0;
    int asked = 0, late = 0, flips = 1, calm = style == &style_classic;   /* a still picture */
    now();
    /* once the logo has begun, it may finish; the boot waits 3 s at most */
    while ((!asked || (asked == 1 && flips && c.logo >= 0 && c.logo < LOGO_DONE)) && now() < hold) {
        if (flips) {
            float before = c.t;
            c.t = now();
            if (sound) listen(&music, run);
            if (music.n && cued < 0) cued = c.t;
            if (sound && cued < 0 && !faccessat(run, "cue", F_OK, 0)) cued = c.t;
            if (logo_at < 0 && cued >= 0) logo_at = c.t;
            else if (logo_at < 0 && c.t > SOUND_WAIT) {
                int f = openat(run, "late", O_CREAT | O_WRONLY | O_CLOEXEC, 0644);
                if (f >= 0) close(f);
                logo_at = c.t;
                late = 1;
            }
            if (logo_at < 0) c.logo = -1;
            else if (!music.n || music.tune || late) c.logo = c.t - logo_at;
            else {
                /* go a little faster or slower until picture and music meet */
                float want = heard_at(&music, sync), off;
                if (c.logo < 0) c.logo = want > 0 ? want : 0;
                else c.logo += c.t - before;
                off = want - c.logo;
                float most = 0.6f * (c.t - before);
                if (off > 1) c.logo = want;
                else c.logo += off > most ? most : off < -most ? -most : off;
                logo_at = c.t - c.logo;
            }
            /* the tune proper starts when the logo is through */
            c.cue = cued < 0 ? -1 : music.n && (late || music.tune) ? heard_at(&music, sync) :
                late ? c.t - cued : c.logo - SCENE_END;
#ifdef SPLASH_TRACE
            trace(&c);
#endif
            /* the logo is through: the picture stays, the boot gets the CPU */
            if (c.logo >= SCENE_END && !calm) calm = nice(10) != -2;
            draw(s, &c);
            if (flip(fd)) {             /* no flips here: one still picture */
                flips = 0;
                c.t = c.logo = SCENE_END - 0.01f;
                c.cue = -1;
                draw(s, &c);
                for (int k = 0; k < 2; k++)
                    if (panel[k].conn) show(fd, &panel[k], panel[k].back);
            }
        }
        /* wait for the next frame, or for the end of the boot */
        float next = !flips ? now() + 0.05f : !calm ? 0 : c.t + 1.0f / style->load_fps;
        for (;;) {
            if (!asked) asked = !faccessat(run, "stop", F_OK, 0);
            if (asked != 2 && now() - looked > 0.1f) {
                looked = now();
                if (compositor_starting(proc)) asked = 2;
            }
            float left = next - now();
            if (asked == 2 || left <= 0 || (asked && c.logo < 0)) break;
            usleep((useconds_t)(1e6f * (left < 0.02f ? left : 0.02f)));
        }
    }
    /* Never leave half a logo behind */
    if (asked && flips && c.logo < LOGO_DONE) {
        c.t = c.logo = SCENE_END - 0.01f;
        c.cue = -1;
        draw(s, &c);
        flip(fd);
    }

    let_go(fd, run);
    style->destroy(s);
    free(bottom);
    free(spare);

    /* The last frame stays until the compositor puts up its own */
    for (float end = now() + 30; asked && now() < end && still_ours(fd);)
        usleep(100000);
    return 0;
}
