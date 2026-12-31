#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""
Disable AFBC in the Rockchip libmali bifrost-g31 g29p1 blob for SoCs whose
Mali-G31 is configured without AFBC (Allwinner H616/H700: GPU register
AFBC_FEATURES = 0x00010001). The blob assumes every G31 supports AFBC and
places render targets in AFBC layout, which makes fragment jobs fault with
DATA_INVALID_FAULT. Also stops the blob unmapping Wayland windows on EGL
surface teardown, and gives 64-bit programs a 4 GB JIT address zone instead
of 1 GB (see the entries).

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
        # JIT address zone: 1 GB -> 4 GB. Context setup asks for a 1 GB JIT zone
        # (KBASE_IOCTL_MEM_JIT_INIT va_pages, "mov w5, #0x40000000; lsr w5, w5, w1",
        # w1 = page shift). mali_kbase r54p2 creates exactly that, carved from
        # SAME_VA; Rockchip's g29p1 kernel driver makes it 4 GB for the same request.
        # Heavy Vulkan scenes reserve more than 1 GB of JIT address space (a large
        # game port turning the camera: 1104-1184 MB, ~30-45 MB of it backed), and
        # every allocation that no longer fits fails with "Failed to map memory on
        # GPU" in the kernel log (~150-350/s) and stalls. 4 GB matches the g29p1
        # layout: SAME_VA 3840 MB + JIT 4096 MB + EXEC_VA 256 MB.
        # "mov w5, #0x40000000" -> "mov x5, #0x100000000"; "lsr w5, w5, w1" -> "lsr x5, x5, x1"
        # (32-bit programs are unaffected: in compat mode the kernel ignores the
        # size and JIT uses the existing 4 GB CUSTOM_VA zone.)
        (0x4C1E68, (0x52A80005,), (0xD2C00025,)),
        (0x4C1E70, (0x1AC124A5,), (0x9AC124A5,)),
    ],
    # armhf libmali-bifrost-g31-g29p1.so after patchelf: the same first five patches
    # (the JIT zone entry is 64-bit only)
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
