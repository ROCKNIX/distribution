# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2024-present ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="puae2021-lr"
PKG_VERSION="7cb57adb4b83f7d00c02c34f84a400afd4d0613e"
PKG_SHA256="9a1ac4b9f5e173fb847e032ff4a252f7ec31222cc6631faf44a60a3ccde16f2b"
PKG_LICENSE="GPL-2.0-or-later"
PKG_SITE="https://github.com/libretro/libretro-uae"
PKG_URL="${PKG_SITE}/archive/${PKG_VERSION}.tar.gz"
PKG_DEPENDS_TARGET="toolchain retroarch"
PKG_LONGDESC="PUAE 2021 libretro port of UAE"

makeinstall_target() {
  mkdir -p ${INSTALL}/usr/lib/libretro
    cp -a puae2021_libretro.so ${INSTALL}/usr/lib/libretro
}
