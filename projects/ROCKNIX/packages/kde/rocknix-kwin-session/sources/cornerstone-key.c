// SPDX-License-Identifier: GPL-2.0
// Copyright (C) 2026-present ROCKNIX (https://github.com/ROCKNIX)

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/input.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define DEVNAME "InputPlumber Keyboard"
#define MAX_DEVICES 4

struct keyname {
    const char *name;
    int code;
};

static const struct keyname keynames[] = {
#include "keynames.h"
};

static int keycode = KEY_HOME;
static const char *devname = DEVNAME;

static int parse_key(const char *name)
{
    char *end;
    long value;

    for (size_t i = 0; i < sizeof(keynames) / sizeof(keynames[0]); i++)
        if (!strcmp(name, keynames[i].name))
            return keynames[i].code;
    value = strtol(name, &end, 0);
    if (!*name || *end || value < 1 || value > KEY_MAX)
        return -1;
    return value;
}

struct device {
    int fd;
    char path[PATH_MAX];
};

static volatile sig_atomic_t running = 1;

static void stop(int sig)
{
    (void)sig;
    running = 0;
}

static int keyboard(int fd)
{
    char name[256] = "";

    return ioctl(fd, EVIOCGNAME(sizeof(name)), name) >= 0 && !strcmp(name, devname);
}

static int scan(struct device *devs, int count)
{
    struct dirent *entry;
    DIR *dir = opendir("/dev/input");

    if (!dir)
        return count;
    while ((entry = readdir(dir)) && count < MAX_DEVICES) {
        char path[PATH_MAX];
        int fd, known = 0;

        if (strncmp(entry->d_name, "event", 5))
            continue;
        snprintf(path, sizeof(path), "/dev/input/%s", entry->d_name);
        for (int i = 0; i < count; i++)
            if (!strcmp(devs[i].path, path))
                known = 1;
        if (known)
            continue;
        fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0)
            continue;
        if (!keyboard(fd)) {
            close(fd);
            continue;
        }
        devs[count].fd = fd;
        snprintf(devs[count].path, sizeof(devs[count].path), "%s", path);
        count++;
    }
    closedir(dir);
    return count;
}

static void drop(struct device *devs, int *count, int index)
{
    close(devs[index].fd);
    devs[index] = devs[--*count];
}

static void toggle(void)
{
    pid_t pid = fork();

    if (pid == 0) {
        execl("/usr/bin/cornerstone-toggle", "cornerstone-toggle", (char *)NULL);
        _exit(127);
    }
}

int main(int argc, char **argv)
{
    struct device devs[MAX_DEVICES];
    struct sigaction sa = { .sa_handler = stop };
    int count = 0;

    if (argc > 1) {
        keycode = parse_key(argv[1]);
        if (keycode < 0) {
            fprintf(stderr, "Usage: %s [KEY_NAME|keycode [device]]\n", argv[0]);
            return 1;
        }
    }
    if (argc > 2)
        devname = argv[2];

    sigaction(SIGTERM, &sa, NULL);
    sigaction(SIGINT, &sa, NULL);
    signal(SIGCHLD, SIG_IGN);

    while (running) {
        struct pollfd fds[MAX_DEVICES];
        int ready;

        count = scan(devs, count);
        if (count <= 0) {
            count = 0;
            sleep(1);
            continue;
        }
        if (count > MAX_DEVICES)
            count = MAX_DEVICES;
        for (int i = 0; i < count; i++) {
            fds[i].fd = devs[i].fd;
            fds[i].events = POLLIN;
            fds[i].revents = 0;
        }
        ready = poll(fds, count, 1000);
        if (ready < 0) {
            if (errno == EINTR)
                continue;
            break;
        }
        for (int i = count - 1; i >= 0; i--) {
            struct input_event ev[64];
            ssize_t n;

            if (!fds[i].revents)
                continue;
            if (fds[i].revents & (POLLERR | POLLHUP | POLLNVAL)) {
                drop(devs, &count, i);
                continue;
            }
            if (!(fds[i].revents & POLLIN))
                continue;
            while ((n = read(devs[i].fd, ev, sizeof(ev))) > 0) {
                for (size_t j = 0; j < (size_t)n / sizeof(ev[0]); j++)
                    if (ev[j].type == EV_KEY && ev[j].code == keycode && ev[j].value == 1)
                        toggle();
            }
            if (n < 0 && errno != EAGAIN && errno != EINTR)
                drop(devs, &count, i);
        }
    }
    for (int i = 0; i < count; i++)
        close(devs[i].fd);
    return 0;
}
