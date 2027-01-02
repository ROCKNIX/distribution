# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2026 ROCKNIX (https://github.com/ROCKNIX)

# Dual-screen boot splash for the Retroid Pocket Duo. The initramfs takes this
# in place of rocknix-splash; init runs it under the same program name.

PKG_NAME="duo-splash"
PKG_VERSION="2.5"
PKG_LICENSE="GPL-2.0"
PKG_SITE="https://rocknix.org"
PKG_URL=""
PKG_DEPENDS_INIT="toolchain"
PKG_LONGDESC="ROCKNIX splash screen for the Retroid Pocket Duo"
PKG_TOOLCHAIN="manual"

# Style until one is chosen in System Settings: retro, 8bit, smooth, adventure,
# mecha, shonen, magical, ninja, voxel, classic, plain or random
SPLASH_STYLE="retro"

make_init() {
  ${CC} ${CFLAGS} -O3 -Wall -DDEFAULT_STYLE="\"${SPLASH_STYLE}\"" \
    main.c retro.c 8bit.c smooth.c plain.c classic.c adventure.c mecha.c shonen.c magical.c ninja.c \
    voxel.c update.c -o rocknix-splash ${LDFLAGS} -lm
}

makeinstall_init() {
  mkdir -p ${INSTALL}/usr/bin
    cp rocknix-splash ${INSTALL}/usr/bin
}
