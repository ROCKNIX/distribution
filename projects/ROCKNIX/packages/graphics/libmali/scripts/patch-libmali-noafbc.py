#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""
Disable AFBC in the Rockchip libmali bifrost-g31 g29p1 blob for SoCs whose
Mali-G31 is configured without AFBC (Allwinner H616/H700: GPU register
AFBC_FEATURES = 0x00010001). The blob assumes every G31 supports AFBC and
places render targets in AFBC layout, which makes fragment jobs fault with
DATA_INVALID_FAULT. Also stops the blob unmapping Wayland windows on EGL
surface teardown (see the last entries).

Each patch entry is (file offset, expected original words, replacement words).
The script refuses to modify anything unless the input matches a known blob
exactly, so a libmali version bump fails the build loudly instead of silently
producing a broken library.

usage: patch-libmali-noafbc.py <libmali.so>   (patched in place)
"""
import hashlib
import struct
import sys

# aarch64
MOV_W0_0 = 0x52800000
RET = 0xD65F03C0
NOP = 0xD503201F

# armhf (Thumb-2), little-endian halfword pairs
T_NOP_W = 0x8000F3AF  # nop.w

BLOBS = {
    # aarch64 libmali-bifrost-g31-g29p1.so after patchelf
    "9a931238bf5dd65d58e30bc92d6ab4e8417f858b5778dc2fb7fb6430dc7d3b83": [
        # Per-format "AFBC supported" switch (HAL): used by Vulkan image creation.
        # Make it always return false.
        (0x19BB8C0, (0x12003C01, 0x7100D83F), (MOV_W0_0, RET)),
        # GLES/EGL surface format-word builder: its 6th argument (w5) requests
        # AFBC layout (callers pass width > 15 && height > 15). Force it to 0, the
        # same path the driver already takes for small surfaces.
        # "and w5, w5, #0xff" -> "mov w5, #0"
        (0x425FE4, (0x12001CA5,), (0x52800005,)),
        # Default of the WAYLAND_AFBC config option (Wayland window buffers):
        # true -> false. "strb w0, [x8, #8]" -> "strb wzr, [x8, #8]"
        (0x1C70C68, (0x39002100,), (0x3900211F,)),
        # Wayland window surface teardown attaches a NULL buffer and commits,
        # which unmaps the app's xdg_toplevel. A window kept across a video
        # reinit (RetroArch) then gets "xdg_surface has never been configured".
        # Mesa does not do this; drop the attach and commit.
        (0x45B4E8, (0x9401B082,), (NOP,)),
        (0x45B4F4, (0x9401B07F,), (NOP,)),
    ],
    # armhf libmali-bifrost-g31-g29p1.so after patchelf: the same five patches
    "82e89b347b59c75005d3b206367564032eb50c0386f3963dee09ba09a31ae289": [
        # "cmp r0, #0x36; bls" -> "movs r0, #0; bx lr"
        (0x1249BA0, (0xD90C2836,), (0x47702000,)),
        # "ldrb.w r5, [sp, #0x58]" (AFBC request) -> "movs r5, #0; nop"
        (0x238E86, (0x5058F89D,), (0xBF002500,)),
        # WAYLAND_AFBC default: "movs r2,#1; str r2,[r0]; strb r2,[r0,#8]; bx lr"
        # -> "movs r2,#1; str r2,[r0]; movs r2,#0; strb r2,[r0,#8]; bx lr"
        # (bx lr moves into the zero padding before the next function)
        (0x144EAC0, (0x60022201, 0x47707202, 0x00000000), (0x60022201, 0x72022200, 0x00004770)),
        # teardown "bl wl_proxy_marshal(surface, attach, NULL)" / "(surface, commit)"
        (0x262114, (0xF817F050,), (T_NOP_W,)),
        (0x26211C, (0xF813F050,), (T_NOP_W,)),
    ],
}


def main():
    path = sys.argv[1]
    data = bytearray(open(path, "rb").read())
    digest = hashlib.sha256(data).hexdigest()
    patches = BLOBS.get(digest)
    if patches is None:
        sys.exit(f"{path}: unexpected sha256 {digest}; refusing to patch")
    for off, orig, new in patches:
        cur = struct.unpack_from(f"<{len(orig)}I", data, off)
        if cur != orig:
            sys.exit(f"{path}: unexpected code at {off:#x}: {[hex(w) for w in cur]}")
        struct.pack_into(f"<{len(new)}I", data, off, *new)
    open(path, "wb").write(data)
    print(f"{path}: applied {len(patches)} patch(es)")


if __name__ == "__main__":
    main()
