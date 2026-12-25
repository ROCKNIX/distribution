#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 ROCKNIX contributors
#
# Write a display calibration LUT into the vcgt tag of a minimal sRGB ICC
# profile, for KWin to apply per output. Prints the profile path.
# Formula mirrors libretro Image Adjustment (minus saturation, which needs CTM).
#
# The profile describes an sRGB panel (BT.709 primaries, D65, gamma 2.2), the
# same as KWin's default, so the vcgt LUT is the only change to the image and
# KWin can offload it to the CRTC gamma LUT.

from __future__ import annotations

import argparse
import hashlib
import math
import os
import struct
import sys
from typing import List, Optional, Tuple

LUT_SIZE = 1024

# BT.709 primaries and D65 white as KWin defines them (Colorimetry::BT709).
PRIMARIES_XY = ((0.64, 0.33), (0.30, 0.60), (0.15, 0.06))
WHITE_XY = (0.3127, 0.3290)
D50_XYZ = (0.9642, 1.0, 0.8249)

BRADFORD = (
    (0.8951, 0.2664, -0.1614),
    (-0.7502, 1.7135, 0.0367),
    (0.0389, -0.0685, 1.0296),
)
BRADFORD_INV = (
    (0.9869929, -0.1470543, 0.1599627),
    (0.4323053, 0.5183603, 0.0492912),
    (-0.0085287, 0.0400428, 0.9684867),
)


def clamp01(v: float) -> float:
    if v < 0.0:
        return 0.0
    if v > 1.0:
        return 1.0
    return v


def sample_channel(
    x: float,
    *,
    target_gamma: float,
    monitor_gamma: float,
    contrast: float,
    black_level: float,
    bright_boost: float,
    gain: float,
) -> float:
    # Image Adjustment fragment path without saturation/luminance/HSV.
    y = (x - 0.5) * contrast + 0.5 + bright_boost
    y = y - black_level
    denom = 1.0 - black_level
    if denom != 0.0:
        y = y / denom
    y = clamp01(y)
    # shader: gamma = monitor/target; pow(y, 1/gamma) == pow(y, target/monitor)
    if y > 0.0:
        y = math.pow(y, target_gamma / monitor_gamma)
    return clamp01(y * gain)


def build_ramps(args: argparse.Namespace, size: int = LUT_SIZE) -> List[List[int]]:
    return [
        [
            round(
                65535.0
                * sample_channel(
                    i / (size - 1),
                    target_gamma=args.target_gamma,
                    monitor_gamma=args.monitor_gamma,
                    contrast=args.contrast,
                    black_level=args.black_level,
                    bright_boost=args.bright_boost,
                    gain=gain,
                )
            )
            for i in range(size)
        ]
        for gain in (args.red, args.green, args.blue)
    ]


def xy_to_xyz(x: float, y: float) -> Tuple[float, float, float]:
    return (x / y, 1.0, (1.0 - x - y) / y)


def mat_vec(m, v) -> Tuple[float, float, float]:
    return tuple(sum(m[i][j] * v[j] for j in range(3)) for i in range(3))


def mat_mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def mat_inv(m):
    (a, b, c), (d, e, f), (g, h, i) = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    return (
        ((e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det),
        ((f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det),
        ((d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det),
    )


def srgb_colorants_d50() -> List[Tuple[float, float, float]]:
    # RGB->XYZ for BT.709/D65, then Bradford-adapted to the D50 PCS.
    white = xy_to_xyz(*WHITE_XY)
    prim = [xy_to_xyz(*p) for p in PRIMARIES_XY]
    p = tuple(tuple(prim[j][i] for j in range(3)) for i in range(3))
    s = mat_vec(mat_inv(p), white)
    src, dst = mat_vec(BRADFORD, white), mat_vec(BRADFORD, D50_XYZ)
    scale = tuple(tuple(dst[i] / src[i] if i == j else 0.0 for j in range(3)) for i in range(3))
    adapt = mat_mul(BRADFORD_INV, mat_mul(scale, BRADFORD))
    return [mat_vec(adapt, tuple(prim[c][i] * s[c] for i in range(3))) for c in range(3)]


def s15f16(v: float) -> bytes:
    return struct.pack(">i", round(v * 65536.0))


def u16f16(v: float) -> bytes:
    return struct.pack(">I", round(v * 65536.0))


def xyz_tag(xyz) -> bytes:
    return b"XYZ \0\0\0\0" + b"".join(s15f16(c) for c in xyz)


def desc_tag(text: str) -> bytes:
    # ICC v2 textDescriptionType: ASCII part, empty Unicode and ScriptCode parts.
    ascii_ = text.encode("ascii") + b"\0"
    return b"desc\0\0\0\0" + struct.pack(">I", len(ascii_)) + ascii_ + struct.pack(">IIHB", 0, 0, 0, 0) + bytes(67)


def text_tag(text: str) -> bytes:
    return b"text\0\0\0\0" + text.encode("ascii") + b"\0"


def chrm_tag() -> bytes:
    # phosphor/colorant type 1 = ITU-R BT.709
    return b"chrm\0\0\0\0" + struct.pack(">HH", 3, 1) + b"".join(u16f16(x) + u16f16(y) for x, y in PRIMARIES_XY)


def gamma_tag(gamma: float) -> bytes:
    # curveType with one entry: u8Fixed8Number gamma
    return b"curv\0\0\0\0" + struct.pack(">IH", 1, round(gamma * 256.0))


def vcgt_tag(ramps: List[List[int]]) -> bytes:
    # Apple vcgt, table form: type 0, 3 channels, N entries of 2 bytes each.
    head = b"vcgt\0\0\0\0" + struct.pack(">IHHH", 0, 3, len(ramps[0]), 2)
    return head + b"".join(struct.pack(f">{len(r)}H", *r) for r in ramps)


def build_profile(ramps: List[List[int]]) -> bytes:
    trc = gamma_tag(2.2)
    r, g, b = srgb_colorants_d50()
    tags = [
        (b"desc", desc_tag("ROCKNIX panel calibration")),
        (b"cprt", text_tag("No copyright, use freely")),
        (b"wtpt", xyz_tag(xy_to_xyz(*WHITE_XY))),
        (b"chrm", chrm_tag()),
        (b"rXYZ", xyz_tag(r)),
        (b"gXYZ", xyz_tag(g)),
        (b"bXYZ", xyz_tag(b)),
        (b"rTRC", trc),
        (b"gTRC", trc),
        (b"bTRC", trc),
        (b"vcgt", vcgt_tag(ramps)),
    ]

    table = struct.pack(">I", len(tags))
    data = b""
    offset = 128 + 4 + 12 * len(tags)
    shared = {}
    for sig, body in tags:
        if body not in shared:
            shared[body] = offset + len(data)
            data += body + bytes(-len(body) % 4)
        table += sig + struct.pack(">II", shared[body], len(body))

    size = 128 + len(table) + len(data)
    header = (
        struct.pack(">I", size)
        + b"\0\0\0\0"  # preferred CMM
        + bytes((2, 0x40, 0, 0))  # version 2.4
        + b"mntrRGB XYZ "
        + bytes(12)  # date/time
        + b"acsp"
        + bytes(4)  # platform
        + bytes(4)  # flags
        + bytes(4)  # manufacturer
        + bytes(4)  # model
        + bytes(8)  # attributes
        + struct.pack(">I", 0)  # perceptual intent
        + b"".join(s15f16(c) for c in D50_XYZ)  # PCS illuminant
        + bytes(4)  # creator
    )
    header += bytes(128 - len(header))
    return header + table + data


def write_profile(args: argparse.Namespace) -> str:
    profile = build_profile(build_ramps(args))
    # KWin caches profiles by path; a content hash makes every change a new path.
    path = os.path.join(args.out_dir, f"panelcalib-{hashlib.sha1(profile).hexdigest()[:12]}.icc")
    if not os.path.exists(path):
        os.makedirs(args.out_dir, exist_ok=True)
        tmp = f"{path}.tmp"
        with open(tmp, "wb") as f:
            f.write(profile)
        os.replace(tmp, path)
    return path


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="ROCKNIX panel calibration ICC profile writer")
    p.add_argument("--out-dir", default="/run/rocknix")
    p.add_argument("--target-gamma", type=float, default=2.2)
    p.add_argument("--monitor-gamma", type=float, default=2.2)
    p.add_argument("--contrast", type=float, default=1.0)
    p.add_argument("--black-level", type=float, default=0.0)
    p.add_argument("--bright-boost", type=float, default=0.0)
    p.add_argument("--red", type=float, default=1.0)
    p.add_argument("--green", type=float, default=1.0)
    p.add_argument("--blue", type=float, default=1.0)
    return p.parse_args(argv)


def main() -> int:
    print(write_profile(parse_args()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
