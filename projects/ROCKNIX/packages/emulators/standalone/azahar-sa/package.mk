# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2024-present ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="azahar-sa"
PKG_VERSION="b354888d38e94d3d0df487ffa8be5759b1741ff4" # tag 2127.1
PKG_LICENSE="GPL-2.0-or-later"
PKG_SITE="https://github.com/azahar-emu/azahar"
PKG_URL="${PKG_SITE}.git"
PKG_DEPENDS_TARGET="toolchain mesa SDL2 boost zlib libusb zstd control-gen spirv-tools qt6"
PKG_LONGDESC="Azahar - Nintendo 3DS emulator"

if [ ! "${OPENGL}" = "no" ]; then
  PKG_DEPENDS_TARGET+=" ${OPENGL} glu libglvnd"
fi

if [ "${OPENGLES_SUPPORT}" = "yes" ]; then
  PKG_DEPENDS_TARGET+=" ${OPENGLES}"

  if [ "${PREFER_GLES}" = "yes" ]; then
    PKG_PATCH_DIRS+=" prefer_gles"
  fi
fi

if [ "${VULKAN_SUPPORT}" = "yes" ]; then
  PKG_DEPENDS_TARGET+=" ${VULKAN}"
fi

PKG_CMAKE_OPTS_TARGET+=" -DENABLE_FFMPEG=OFF \
                         -DENABLE_OPENGL=ON \
                         -DENABLE_QT=ON \
                         -DENABLE_QT_TRANSLATION=OFF \
                         -DENABLE_ROOM=OFF \
                         -DENABLE_SDL2=ON \
                         -DENABLE_TESTS=OFF \
                         -DENABLE_VULKAN=ON \
                         -DUSE_DISCORD_PRESENCE=OFF"

pre_configure_target() {
  export CXXFLAGS+=-fpch-preprocess
  export CFLAGS="${CFLAGS} -Wno-error=incompatible-pointer-types"
}

makeinstall_target() {
  mkdir -p ${INSTALL}/usr/bin
    cp -a ${PKG_BUILD}/.${TARGET_NAME}/bin/Release/azahar ${INSTALL}/usr/bin
    cp -a ${PKG_DIR}/scripts/start_azahar.sh ${INSTALL}/usr/bin

  # Create config dir
  mkdir -p ${INSTALL}/usr/config/azahar

  # Shared gptokeyb config
  cp -a ${PKG_DIR}/config/common/gptokeyb/* ${INSTALL}/usr/config/azahar

  # Concat common pre-controls, controls and post-controls config file sections
  # to build qt-config.ini. The <(echo) command just inserts a newline between
  # concatenated files nicely.
  case ${DEVICE} in
    RK3588)
      # RK3588 has per-device config for controls and some platform-specific fix-ups
      for RK3588_DEVICE in "ACE" "CM5"; do
        cat "${PKG_DIR}/config/common/qt-config/qt-config.ini.pre-controls" \
          <(echo) "${PKG_DIR}/config/${DEVICE}/qt-config.ini.controls.${RK3588_DEVICE}" \
          <(echo) "${PKG_DIR}/config/common/qt-config/qt-config.ini.post-controls" \
          > "${INSTALL}/usr/config/azahar/qt-config_${RK3588_DEVICE}.ini"
        
        sed -i '/^async_presentation\\default=/c\async_presentation\\default=false' "${INSTALL}/usr/config/azahar/qt-config_${RK3588_DEVICE}.ini"
        sed -i '/^async_presentation=/c\async_presentation=false' "${INSTALL}/usr/config/azahar/qt-config_${RK3588_DEVICE}.ini"
      done      
      ;;
    *)
      cat "${PKG_DIR}/config/common/qt-config/qt-config.ini.pre-controls" \
        <(echo) "${PKG_DIR}/config/${DEVICE}/qt-config.ini.controls" \
        <(echo) "${PKG_DIR}/config/common/qt-config/qt-config.ini.post-controls" \
        > "${INSTALL}/usr/config/azahar/qt-config.ini"
      ;;
  esac
}
