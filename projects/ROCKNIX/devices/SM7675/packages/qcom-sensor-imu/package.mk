# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2026-present ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="qcom-sensor-imu"
PKG_VERSION=""
PKG_LICENSE="GPL"
PKG_SITE="https://rocknix.org"
PKG_URL=""
PKG_DEPENDS_TARGET="toolchain linux hexagonrpc"
PKG_LONGDESC="Publishes the Qualcomm sensor hub IMU as an evdev motion sensor device"
PKG_TOOLCHAIN="manual"

make_target() {
  mkdir -p ${PKG_BUILD}
  ${CC} ${CFLAGS} ${PKG_DIR}/sources/qcom-sensor-imu.c ${LDFLAGS} -lm -o ${PKG_BUILD}/qcom-sensor-imu
}

makeinstall_target() {
  mkdir -p ${INSTALL}/usr/bin
  cp ${PKG_BUILD}/qcom-sensor-imu ${INSTALL}/usr/bin
}

post_install() {
  enable_service qcom-sensor-imu.service
}
