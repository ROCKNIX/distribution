# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2024-present ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="hexagonrpcd"
PKG_VERSION="0.5.0"
PKG_SHA256="2173985932ab68d8ac593f9954357123bdbbbe9ba5f1b17a098d9cbcec22c5d5"
PKG_LICENSE="GPL-3.0-or-later"
PKG_SITE="https://github.com/linux-msm/hexagonrpc"
PKG_URL="${PKG_SITE}/archive/refs/tags/v${PKG_VERSION}.tar.gz"
PKG_SOURCE_DIR="hexagonrpc-${PKG_VERSION}"
PKG_DEPENDS_TARGET="toolchain msm-firmware-loader"
PKG_LONGDESC="FastRPC server for the file requests of Qualcomm Hexagon DSPs"

post_install() {
  # The SM7675 ADSP crashes if the sensors PD attaches before the sound card is up
  if [ "${DEVICE}" = "SM7675" ]; then
    sed -i 's/^WantedBy=.*/WantedBy=sound.target/' ${INSTALL}/usr/lib/systemd/system/hexagonrpcd-adsp-sensorspd.service
  fi
  enable_service hexagonrpcd-adsp-sensorspd.service
  enable_service hexagonrpcd-sdsp.service
}
