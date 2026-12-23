#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reads every gamepad and prints changes, one per line, for main.js:
     b <evdev code> <0|1>        a button (d-pad and triggers included)
     a <lx> <ly> <rx> <ry>       the sticks, -1..1, dead zone removed
Several devices can show the same pad (InputPlumber): they are merged."""
import fcntl, os, select, struct, sys, time

SYS = os.environ.get("DUO_SYS", "/sys/class/input")
DEV = os.environ.get("DUO_DEV", "/dev/input")
EVENT = struct.Struct("llHHi")
EV_KEY, EV_ABS = 1, 3
X, Y, Z, RX, RY, RZ, HX, HY = 0, 1, 2, 3, 4, 5, 16, 17
L2, R2, UP, DOWN, LEFT, RIGHT = 0x138, 0x139, 0x220, 0x221, 0x222, 0x223
DEAD = 0.15


def bits(path):
    try:
        with open(path) as f:
            words = f.read().split()
    except OSError:
        return set()
    out = set()
    for i, w in enumerate(reversed(words)):
        v = int(w, 16)
        out |= {i * 64 + b for b in range(64) if v >> b & 1}
    return out


def absinfo(fd, code):
    buf = bytearray(24)
    try:
        fcntl.ioctl(fd, 0x80184540 + code, buf)  # EVIOCGABS
        value, lo, hi = struct.unpack("6i", buf)[:3]
    except OSError:
        value, lo, hi = 0, -32768, 32767
    return (value, lo, hi) if hi > lo else (0, -32768, 32767)


class Pad:
    def __init__(self, fd, axes):
        self.fd, self.rest = fd, b""
        self.right = (RX, RY) if RX in axes else (Z, RZ)
        self.trig = {Z: L2, RZ: R2} if RX in axes else {}
        self.range = {c: absinfo(fd, c) for c in axes if c in (X, Y, Z, RX, RY, RZ)}
        self.down, self.axis = set(), {}

    def key(self, code, on):
        (self.down.add if on else self.down.discard)(code)

    def event(self, kind, code, value):
        if kind == EV_KEY:
            if value != 2:
                self.key(code, value)
        elif kind != EV_ABS:
            return
        elif code in (HX, HY):
            neg, pos = (LEFT, RIGHT) if code == HX else (UP, DOWN)
            self.key(neg, value < 0)
            self.key(pos, value > 0)
        elif code in self.range:
            _, lo, hi = self.range[code]
            part = (value - lo) / (hi - lo)
            if code in self.trig:
                self.key(self.trig[code], part > 0.5)
            else:
                self.axis[code] = part * 2 - 1

    def sticks(self):
        out = []
        for a, b in ((X, Y), self.right):
            x, y = self.axis.get(a, 0), self.axis.get(b, 0)
            r = (x * x + y * y) ** 0.5
            k = 0 if r < DEAD else min(1, (r - DEAD) / (1 - DEAD)) / r
            out += [x * k, y * k]
        return out


def scan(pads):
    try:
        names = sorted(n for n in os.listdir(SYS) if n.startswith("event"))
    except OSError:
        return
    for n in names:
        if n in pads:
            continue
        cap = f"{SYS}/{n}/device/capabilities"
        axes = bits(cap + "/abs")
        if 0x130 not in bits(cap + "/key") or not {X, Y} <= axes:
            continue
        try:
            pads[n] = Pad(os.open(f"{DEV}/{n}", os.O_RDONLY | os.O_NONBLOCK), axes)
            print("pad:", n, file=sys.stderr, flush=True)
        except OSError:
            pass


def main():
    pads, down, sticks, last = {}, set(), None, -9
    while True:
        if time.monotonic() - last > 2:
            last = time.monotonic()
            scan(pads)
        ready = select.select([p.fd for p in pads.values()], [], [], 1)[0]
        for name, p in list(pads.items()):
            if p.fd not in ready:
                continue
            try:
                data = os.read(p.fd, EVENT.size * 64)
                if not data:
                    raise OSError
            except BlockingIOError:
                continue
            except OSError:  # unplugged
                os.close(p.fd)
                del pads[name]
                continue
            data = p.rest + data
            n = len(data) // EVENT.size * EVENT.size
            p.rest = data[n:]
            for _, _, kind, code, value in EVENT.iter_unpack(data[:n]):
                p.event(kind, code, value)
        now = set().union(*(p.down for p in pads.values())) if pads else set()
        lines = [f"b {c} {int(c in now)}" for c in sorted(now ^ down)]
        down = now
        s = [0.0] * 4
        for p in pads.values():
            s = [a if abs(a) >= abs(b) else b for a, b in zip(s, p.sticks())]
        s = [round(v, 2) for v in s]
        if s != sticks:
            sticks = s
            lines.append("a " + " ".join(map(str, s)))
        if lines:
            print("\n".join(lines), flush=True)


try:
    main()
except (BrokenPipeError, KeyboardInterrupt):
    pass
