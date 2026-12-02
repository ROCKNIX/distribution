# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2024-present ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="extra-firmware"
PKG_VERSION="3e94f9e4442618a4d17634095281ebf82482a6d4"
PKG_SHA256="0350b37d09ff4fea1b1ebef5dd2b4b2482cee97df5d1bd729d1248caf3cfb3c7"
PKG_LICENSE="proprietary"
PKG_SITE="https://github.com/ROCKNIX/extra-firmware"
PKG_URL="https://github.com/ROCKNIX/extra-firmware/archive/${PKG_VERSION}.tar.gz"
PKG_LONGDESC="extra-firmware: Extra kernel firmware needed for ROCKNIX devices"
PKG_TOOLCHAIN="manual"

makeinstall_target() {
  mkdir -p ${INSTALL}/$(get_full_firmware_dir)

  case "${DEVICE}" in
    "SM4450") cp -a SM4450/* ${INSTALL}/$(get_full_firmware_dir) ;;
    "SM6115") cp -a SM6115/* ${INSTALL}/$(get_full_firmware_dir) ;;
    "SM6450") cp -a SM6450/* ${INSTALL}/$(get_full_firmware_dir) ;;
    "SM8250") cp -a SM8250/* ${INSTALL}/$(get_full_firmware_dir) ;;
    "SM8550") cp -a SM8550/* ${INSTALL}/$(get_full_firmware_dir) ;;
    "SM8650") cp -a SM8650/* ${INSTALL}/$(get_full_firmware_dir) ;;
    "SM8750") cp -a SM8750/* ${INSTALL}/$(get_full_firmware_dir) ;;
    "RK3566") cp -a RK3566/* ${INSTALL}/$(get_full_firmware_dir) ;;
  esac

  # The WCN7860 firmware supports MLO, but does not report it in the QMI
  # phy capabilities ath12k reads. Advertise it through a firmware-2.bin
  # that carries only a timestamp IE and a features IE with
  # ATH12K_FW_FEATURE_MLO set; the images still load from their own files.
  if [ "${DEVICE}" = "SM8750" ]; then
    printf 'QCOM-ATH12K-FW\000\000\000\000\000\000\004\000\000\000\060\204\225\152\001\000\000\000\001\000\000\000\002\000\000\000' \
      > ${INSTALL}/$(get_full_firmware_dir)/ath12k/WCN7860/hw2.0/firmware-2.bin
  fi
}
