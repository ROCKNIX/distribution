# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2026-present ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="hexagonrpc"
PKG_VERSION="da7a3742ab8d5273a281b70ee11f16fb2cb6a690"
PKG_SHA256="651ab53dcf92a2766ba6ec42cac2ccdbd67382da5211b14c5fa33b618153c435"
PKG_LICENSE="GPL-3.0-or-later"
PKG_SITE="https://github.com/linux-msm/hexagonrpc"
PKG_URL="https://github.com/linux-msm/hexagonrpc/archive/${PKG_VERSION}.tar.gz"
PKG_DEPENDS_TARGET="toolchain systemd"
PKG_LONGDESC="FastRPC reverse tunnel serving files to Qualcomm DSPs"

post_makeinstall_target() {
  rm -rf ${INSTALL}/usr/lib/systemd ${INSTALL}/usr/lib/hexagonrpc
  mkdir -p ${INSTALL}/usr/bin
  cp ${PKG_DIR}/scripts/* ${INSTALL}/usr/bin
  chmod 0755 ${INSTALL}/usr/bin/*
}

post_install() {
  enable_service hexagonrpcd-sensors.service
}
