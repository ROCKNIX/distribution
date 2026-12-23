# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2026-present ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="evtest"
PKG_VERSION="96e6cb5ae90726883be095a3e467e847c06225f7" # 1.36
PKG_LICENSE="GPL-2.0-or-later"
PKG_SITE="https://gitlab.freedesktop.org/libevdev/evtest/"
PKG_URL="https://gitlab.freedesktop.org/libevdev/evtest.git"
PKG_DEPENDS_TARGET="toolchain libxml2"
PKG_LONGDESC="A simple tool for input event debugging."
PKG_TOOLCHAIN="autotools"
PKG_BUILD_FLAGS="-sysroot -cfg-libs"
