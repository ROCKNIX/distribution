# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2023 JELOS (https://github.com/JustEnoughLinuxOS)

PKG_NAME="box64"
PKG_VERSION="e9f186d7d55bf3afdc257ddadd513a04674b92bb"
PKG_SHA256="d022ccb2ff67f62cb46a19f78f827c6782e2d9cc322de79fa32d7c427a54ba0d"
PKG_ARCH="aarch64"
PKG_LICENSE="MIT"
PKG_SITE="https://github.com/ptitSeb/box64"
PKG_URL="${PKG_SITE}/archive/${PKG_VERSION}.tar.gz"
PKG_DEPENDS_TARGET="toolchain ncurses SDL2 cabextract libxss libXdmcp libXft gtk2"
PKG_LONGDESC="Box64 lets you run x86_64 Linux programs (such as games) on non-x86_64 Linux systems, like ARM."
PKG_TOOLCHAIN="cmake"

# Dynarce is only enabled with OPT target is set,
# enable here so its enabled on all platforms
PKG_CMAKE_OPTS_TARGET="-DCMAKE_BUILD_TYPE=Release \
                       -DARM_DYNAREC=On \
                       -DBOX32=On \
                       -DBOX32_BINFMT=On"

case ${DEVICE} in
  RK3326)
    PKG_CMAKE_OPTS_TARGET+=" -DGOA_CLONE=On"
    ;;
  RK3399)
    PKG_CMAKE_OPTS_TARGET+=" -DRK3399=On"
    ;;
  RK3588)
    PKG_CMAKE_OPTS_TARGET+=" -DRK3588=On"
    ;;
  S922X|SM6115)
    PKG_CMAKE_OPTS_TARGET+=" -DODROIDN2=On"
    ;;
  SM4450|SM6450)
    PKG_CMAKE_OPTS_TARGET+=" -DSD888=On"
    ;;
  SM8250)
    PKG_CMAKE_OPTS_TARGET+=" -DSD865=On"
    ;;
  SDM845)
    PKG_CMAKE_OPTS_TARGET+=" -DSD845=On"
    ;;
  ELIZA|SM8550)
    PKG_CMAKE_OPTS_TARGET+=" -DSD8G2=On"
    ;;
esac

makeinstall_target() {
  mkdir -p ${INSTALL}/usr/share/box64/lib
    cp ${PKG_BUILD}/x64lib/* ${INSTALL}/usr/share/box64/lib

  mkdir -p ${INSTALL}/usr/share/box32/lib
    cp ${PKG_BUILD}/x86lib/* ${INSTALL}/usr/share/box32/lib

  mkdir -p ${INSTALL}/usr/bin
    cp ${PKG_BUILD}/.${TARGET_NAME}/box64 ${INSTALL}/usr/bin
    cp ${PKG_BUILD}/tests/box64-bash ${INSTALL}/usr/bin/bash-x64

  mkdir -p ${INSTALL}/usr/config
    cp ${PKG_BUILD}/system/box64.box64rc ${INSTALL}/usr/config/box64.box64rc

  mkdir -p ${INSTALL}/etc
    ln -sf /storage/.config/box64.box64rc ${INSTALL}/etc/box64.box64rc

  mkdir -p ${INSTALL}/etc/binfmt.d
    cp ${PKG_BUILD}/.${TARGET_NAME}/system/*.conf ${INSTALL}/etc/binfmt.d
}
