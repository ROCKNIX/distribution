# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2026-present ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="cornerstone"
PKG_VERSION="13781494959bc00fad69825e2d6820892cdfed4e"
PKG_SHA256="42e1b5c04ca57d76c3ebe0b3df661720a9de048a5092e1d3258a5ac94b45112a"
PKG_LICENSE="GPL-2.0-or-later"
PKG_SITE="https://github.com/beebono/cornerstone"
PKG_URL="${PKG_SITE}/archive/${PKG_VERSION}.tar.gz"
PKG_DEPENDS_TARGET="toolchain SDL2 SDL2_ttf SDL2_image poppler mpv wayland"
PKG_LONGDESC="Touch control center for the second screen of dual-screen handhelds."
PKG_TOOLCHAIN="make"
PKG_MAKE_OPTS_TARGET="WAYLAND_SCANNER=${TOOLCHAIN}/bin/wayland-scanner"

makeinstall_target() {
  mkdir -p ${INSTALL}/usr/bin
    cp ${PKG_BUILD}/cornerstone ${PKG_BUILD}/scripts/cornerstone-helper ${INSTALL}/usr/bin
    cp ${PKG_DIR}/scripts/start_cornerstone.sh ${PKG_DIR}/scripts/cornerstone-overlay-cleanup ${INSTALL}/usr/bin
    chmod 0755 ${INSTALL}/usr/bin/cornerstone-helper ${INSTALL}/usr/bin/start_cornerstone.sh ${INSTALL}/usr/bin/cornerstone-overlay-cleanup

  mkdir -p ${INSTALL}/usr/share/cornerstone
    cp ${PKG_BUILD}/scripts/cornerstone-overlay.lua ${INSTALL}/usr/share/cornerstone/overlay.lua
}
