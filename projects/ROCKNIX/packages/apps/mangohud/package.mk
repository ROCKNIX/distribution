# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2025-present ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="mangohud"
PKG_VERSION="992103e4fb744897826de04ea00a2f71e7018214" # v0.8.4
PKG_SHA256="edd61f4716710681a9e3b535556831ee0c6187b7b6f90d29f8d8ac234448f4a5"
PKG_LICENSE="GPL"
PKG_SITE="https://github.com/flightlessmango/MangoHud"
PKG_URL="${PKG_SITE}/archive/${PKG_VERSION}.tar.gz"
PKG_DEPENDS_TARGET="toolchain glslang mesa Python3 wayland libxcb dbus"
PKG_LONGDESC="A Vulkan and OpenGL overlay for monitoring FPS, temperatures, CPU/GPU load and more."

PKG_PATCH_DIRS+=" common"

case ${DEVICE} in
  SM4450|SM6450|SM6115|SM8250|ELIZA|SM8550|SM8650|SM8750|SDM845)
    PKG_PATCH_DIRS+=" qualcomm"
  ;;
esac

[ "${BATTERYPLUS_SUPPORT}" = "yes" ] && PKG_PATCH_DIRS+=" batteryplus"

PKG_PATCH_DIRS+=" ${DEVICE}"

if [ "${OPENGL_SUPPORT}" = "yes" ]; then
  PKG_DEPENDS_TARGET+=" ${OPENGL}"
fi

if [ "${VULKAN_SUPPORT}" = "yes" ]
then
  PKG_DEPENDS_TARGET+=" ${VULKAN}"
fi

pre_configure_target() {
  PKG_MESON_OPTS_TARGET+=" -Dwith_xnvctrl=disabled \
                           -Dwith_x11=enabled \
                           -Dmangoplot=disabled \
                           -Dwith_wayland=enabled \
                           -Dmangoapp=true \
                           -Dwith_fex=true"

  # Download Sub Modules
  mkdir -p ${PKG_BUILD}/subprojects/

  ### vulkan-headers
  curl -Lo ${PKG_BUILD}/subprojects/vulkan-headers.tar.gz https://github.com/KhronosGroup/Vulkan-Headers/archive/v1.3.283.tar.gz
  tar -xvf ${PKG_BUILD}/subprojects/vulkan-headers.tar.gz -C ${PKG_BUILD}/subprojects/
  #curl -Lo ${PKG_BUILD}/subprojects/vulkan-headers_patch_1.3.283-1.zip https://wrapdb.mesonbuild.com/v2/vulkan-headers_1.3.283-1/get_patch
  #unzip -o ${PKG_BUILD}/subprojects/vulkan-headers_patch_1.3.283-1.zip -d ${PKG_BUILD}/subprojects
  unzip -o ${PKG_DIR}/meson-patches/vulkan-headers_patch_1.3.283-1.zip -d ${PKG_BUILD}/subprojects
  rm -rf ${PKG_BUILD}/subprojects/vulkan-headers.tar.gz
  rm -rf ${PKG_BUILD}/subprojects/vulkan-headers_patch_1.3.283-1.zip

  ### imgui
  curl -Lo ${PKG_BUILD}/subprojects/imgui.tar.gz https://github.com/ocornut/imgui/archive/refs/tags/v1.91.6.tar.gz
  tar -xvf ${PKG_BUILD}/subprojects/imgui.tar.gz -C ${PKG_BUILD}/subprojects/
  #curl -Lo ${PKG_BUILD}/subprojects/imgui_patch_1.91.6-3.zip https://wrapdb.mesonbuild.com/v2/imgui_1.91.6-3/get_patch
  #unzip -o ${PKG_BUILD}/subprojects/imgui_patch_1.91.6-3.zip -d ${PKG_BUILD}/subprojects
  unzip -o ${PKG_DIR}/meson-patches/imgui_patch_1.91.6-3.zip -d ${PKG_BUILD}/subprojects
  rm -rf ${PKG_BUILD}/subprojects/imgui.tar.gz
  rm -rf ${PKG_BUILD}/subprojects/imgui_patch_1.91.6-3.zip

  ### implot
  curl -Lo ${PKG_BUILD}/subprojects/implot.zip https://github.com/epezent/implot/archive/refs/tags/v0.16.zip
  unzip -o ${PKG_BUILD}/subprojects/implot.zip -d ${PKG_BUILD}/subprojects
  #curl -Lo ${PKG_BUILD}/subprojects/implot_patch_0.16-1.zip https://wrapdb.mesonbuild.com/v2/implot_0.16-1/get_patch
  #unzip -o ${PKG_BUILD}/subprojects/implot_patch_0.16-1.zip -d ${PKG_BUILD}/subprojects
  unzip -o ${PKG_DIR}/meson-patches/implot_patch_0.16-1.zip -d ${PKG_BUILD}/subprojects
  rm -rf ${PKG_BUILD}/subprojects/implot.zip
  rm -rf ${PKG_BUILD}/subprojects/implot_patch_0.16-1.zip

  ### spdlog
  curl -Lo ${PKG_BUILD}/subprojects/spdlog.tar.gz https://github.com/gabime/spdlog/archive/refs/tags/v1.14.1.tar.gz
  tar -xvf ${PKG_BUILD}/subprojects/spdlog.tar.gz -C ${PKG_BUILD}/subprojects/
  #curl -Lo ${PKG_BUILD}/subprojects/spdlog_patch_1.14.1-1.zip https://wrapdb.mesonbuild.com/v2/spdlog_1.14.1-1/get_patch
  #unzip -o ${PKG_BUILD}/subprojects/spdlog_patch_1.14.1-1.zip -d ${PKG_BUILD}/subprojects
  unzip -o ${PKG_DIR}/meson-patches/spdlog_patch_1.14.1-1.zip -d ${PKG_BUILD}/subprojects
  rm -rf ${PKG_BUILD}/subprojects/spdlog.tar.gz
  rm -rf ${PKG_BUILD}/subprojects/spdlog_patch_1.14.1-1.zip
}

post_makeinstall_target() {
  mkdir -p ${INSTALL}/usr/bin
  cp -rf ${PKG_DIR}/sources/* ${INSTALL}/usr/bin
  chmod +x ${INSTALL}/usr/bin/*

  mkdir -p ${INSTALL}/usr/config/MangoHud
  cp -rf ${PKG_DIR}/config/* ${INSTALL}/usr/config/MangoHud

  # Customize config per platform, eg set font size for display resolution
  case ${DEVICE} in
    RK3326)
      sed -e "s/@FONT_SIZE@/30/g" -i ${INSTALL}/usr/config/MangoHud/MangoHud.conf
    ;;
    S922X)
      # Compact, horizontal display with smaller font works well
      sed -e "s/@FONT_SIZE@/15/g" -i ${INSTALL}/usr/config/MangoHud/MangoHud.conf
      sed -i 's/^\# hud_no_margin/\hud_no_margin/g' ${INSTALL}/usr/config/MangoHud/MangoHud.conf
      sed -i 's/^\# hud_compact/\hud_compact/g' ${INSTALL}/usr/config/MangoHud/MangoHud.conf
      sed -i 's/^\# horizontal/\horizontal/g' ${INSTALL}/usr/config/MangoHud/MangoHud.conf

      # No GPU temperature sensor or battery life estimate available
      sed -i 's/^gpu_temp/\# gpu_temp/g' ${INSTALL}/usr/config/MangoHud/MangoHud.conf
      sed -i 's/^battery_time/\# battery_time/g' ${INSTALL}/usr/config/MangoHud/MangoHud.conf
    ;;
    SM8250)
      sed -e "s/@FONT_SIZE@/40/g" -i ${INSTALL}/usr/config/MangoHud/MangoHud.conf
      
      # No battery life estimate available
      sed -i 's/^battery_time/\# battery_time/g' ${INSTALL}/usr/config/MangoHud/MangoHud.conf
    ;;
    *)
      sed -e "s/@FONT_SIZE@/40/g" -i ${INSTALL}/usr/config/MangoHud/MangoHud.conf
    ;;
  esac
}
