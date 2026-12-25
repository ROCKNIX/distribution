# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2024-present ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="openabl"
PKG_VERSION="1.4"
PKG_SHA256="19ed2167f325a7434a4e409f758a96790b21e5dda30f6d44b0a43f54c921498c"
PKG_SITE="https://github.com/OpenHandheldCollective/OpenABL"
PKG_URL="https://github.com/OpenHandheldCollective/OpenABL/releases/download/v${PKG_VERSION}/openabl-v${PKG_VERSION}.tar.gz"
PKG_LONGDESC="OpenABL: an open-source alternative boot loader for Qualcomm devices"
PKG_TOOLCHAIN="manual"

makeinstall_target() {
  ABL_SRC="${DEVICE}"
  [ "${DEVICE}" = "ELIZA" ] && ABL_SRC="Q7790"
  DST=${INSTALL}/usr/share/bootloader/openabl
  mkdir -p ${DST}
  cp -a ${PKG_BUILD}/${ABL_SRC}/abl_signed-${ABL_SRC}.elf ${DST}/abl_signed-${DEVICE}.elf
  (cd ${DST} && sha256sum abl_signed-${DEVICE}.elf > abl_signed-${DEVICE}.elf.sha256)
  cp -a ${PKG_DIR}/sources/{backup_abl.sh,flash_abl.sh.template,restore_backup_abl.sh} ${DST}
  mv ${DST}/flash_abl.sh.template ${DST}/flash_abl.sh
  sed -i "s/%DEVICE%/${DEVICE}/g" ${DST}/flash_abl.sh
}
