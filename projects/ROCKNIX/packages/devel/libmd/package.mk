# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2024-present ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="libmd"
PKG_VERSION="1.2.0"
PKG_SHA256="dec67452b79e37b595fd0d28054b3f4b9006572d5037b1a167679e42cbbb366c"
PKG_LICENSE="BSD-3-Clause"
PKG_SITE="https://github.com/guillemj/libmd"
PKG_URL="${PKG_SITE}/archive/refs/tags/${PKG_VERSION}.tar.gz"
PKG_DEPENDS_TARGET="toolchain"
PKG_LONGDESC="Message digest functions from BSD systems"
PKG_TOOLCHAIN="autotools"

PKG_CONFIGURE_OPTS_TARGET="--enable-static --disable-shared --with-pic"

post_unpack() {
  echo "${PKG_VERSION}" > ${PKG_BUILD}/.dist-version
}
