# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2024-present ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="extra-firmware"
PKG_VERSION="8703322be52ab3ff8639d5ba593a202b31d089a2"
PKG_SHA256="c15377d73151b986b26ea561c2204ac21dd2ab328818aa05716b5c3a28117b8d"
PKG_LICENSE="proprietary"
PKG_SITE="https://github.com/ROCKNIX/extra-firmware"
PKG_URL="https://github.com/ROCKNIX/extra-firmware/archive/${PKG_VERSION}.tar.gz"
PKG_LONGDESC="extra-firmware: Extra kernel firmware needed for ROCKNIX devices"
PKG_TOOLCHAIN="manual"

makeinstall_target() {
  mkdir -p ${INSTALL}/$(get_full_firmware_dir)

  # msm-firmware-loader serves qcom/ and qca/ from the Android partitions
  case "${DEVICE}" in
    "SM4450")
      cp -a SM4450/* ${INSTALL}/$(get_full_firmware_dir)
      rm -r ${INSTALL}/$(get_full_firmware_dir)/qca ${INSTALL}/$(get_full_firmware_dir)/qcom/sm4450
      ;;
    "SM6115")
      cp -a SM6115/* ${INSTALL}/$(get_full_firmware_dir)
      rm -r ${INSTALL}/$(get_full_firmware_dir)/qcom/sm6115 ${INSTALL}/$(get_full_firmware_dir)/aw88261_acf.bin
      ;;
    "SM6450")
      cp -a SM6450/* ${INSTALL}/$(get_full_firmware_dir)
      rm -r ${INSTALL}/$(get_full_firmware_dir)/qca ${INSTALL}/$(get_full_firmware_dir)/qcom/{a710_sqe.fw,gmu_gen70000.bin,sm6450}
      ;;
    "SM7675")
      cp -a SM7675/* ${INSTALL}/$(get_full_firmware_dir)
      rm -r ${INSTALL}/$(get_full_firmware_dir)/{ath11k,qca} ${INSTALL}/$(get_full_firmware_dir)/qcom/{gen71100_gmu.bin,gen71100_sqe.fw}
      rm ${INSTALL}/$(get_full_firmware_dir)/qcom/sm7675/anbernic/rgdds/*.{mbn,bin}
      ;;
    "SM8550")
      cp -a SM8550/* ${INSTALL}/$(get_full_firmware_dir)
      rm -r ${INSTALL}/$(get_full_firmware_dir)/qcom/sm8550/{ayaneo,ayn}
      ;;
    "SM8650")
      cp -a SM8650/* ${INSTALL}/$(get_full_firmware_dir)
      rm -r ${INSTALL}/$(get_full_firmware_dir)/qcom/{gen70900_aqe.fw,gen70900_sqe.fw,gmu_gen70900.bin,sm8650/ayaneo}
      ;;
    "SM8750")
      cp -a SM8750/* ${INSTALL}/$(get_full_firmware_dir)
      rm -r ${INSTALL}/$(get_full_firmware_dir)/qca ${INSTALL}/$(get_full_firmware_dir)/qcom/sm8750/{gen80000_zap.mbn,ayn,konkr}
      ;;
    "RK3566") cp -a RK3566/* ${INSTALL}/$(get_full_firmware_dir) ;;
  esac
}
