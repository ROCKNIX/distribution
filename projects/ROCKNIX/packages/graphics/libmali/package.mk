# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2019-present Team LibreELEC (https://libreelec.tv)
# Copyright (C) 2023 JELOS (https://github.com/JustEnoughLinuxOS)
# Copyright (C) 2024 ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="libmali"
PKG_LICENSE="LES-PRE-20769"
PKG_SITE="https://github.com/ROCKNIX/libmali"
PKG_VERSION="0fe30426b822699f0a660268a6040fdafce229d1"
PKG_SHA256="b2d0b4904577aa1cf737f1402052a6651f84fcbc94aca0601b782ff63cc9167b"
# zip format makes extract very fast (<1s). tgz takes 20 seconds to scan the whole file
PKG_URL="${PKG_SITE}/archive/${PKG_VERSION}.zip"
PKG_DEPENDS_TARGET="toolchain libdrm patchelf:host gpudriver SDL2_glesonly gl4es"
PKG_LONGDESC="OpenGL ES user-space binary for the ARM Mali GPU family"
PKG_TOOLCHAIN="meson"
PKG_PATCH_DIRS+=" ${DEVICE}"

# patchelf is incompatible with strip, but is needed to ensure apps call wrapped functions
PKG_BUILD_FLAGS="-strip"

case "${DEVICE}" in
  S922X)
    DRIVER_VERSION="r51p0"
    PKG_DEPENDS_TARGET+=" vulkan-wsi-layer vulkan-tools"
  ;;
esac

case "${DISPLAYSERVER}" in
  wl)
    PLATFORM="-wayland-gbm"
    PKG_DEPENDS_TARGET+=" wayland"
    ;;
  x11)
    PLATFORM="-x11-gbm"
    ;;
  *)
    PLATFORM="-gbm"
    ;;
esac

# new repo base from jeffycn mirror
case "${DEVICE}" in
  RK3326|RK3566|RK3576|H700)
    PKG_SITE="https://github.com/JeffyCN/mirrors"
    PKG_SHA256="54b8af924f582f7da7e120fbad4812a502cc7cc67f6d6ab061377cb403f3eb2d"
    PKG_VERSION="4233031d818e97a19e8a9cdbbd5c15795ededd93"
    # zip format makes extract very fast (<1s). tgz takes 20 seconds to scan the whole file
    PKG_URL="${PKG_SITE}/archive/${PKG_VERSION}.zip"
    PKG_DEPENDS_TARGET+=" mesa vulkan-tools vulkan-headers vulkan-wsi-layer"
    DRIVER_VERSION="g29p1"
    PLATFORM=""
    ZIPDIRNAME="mirrors"
    PKG_PATCH_DIRS+=" next"
    OPTS=" -Dwrappers=true "
  ;;
  RK3588)
    PKG_SITE="https://github.com/ginkage/libmali-rockchip"
    PKG_SHA256="1510b1fcd38726bbdc1058a8a6a126e90482220ffba4c9af4afb8745474d6167"
    PKG_VERSION="6c5fda905bd5bfc3d0e6f12c0e1f35de48342d3d"
    # zip format makes extract very fast (<1s). tgz takes 20 seconds to scan the whole file
    PKG_URL="${PKG_SITE}/archive/${PKG_VERSION}.zip"
    PKG_DEPENDS_TARGET+=" mesa vulkan-tools vulkan-headers vulkan-wsi-layer"
    DRIVER_VERSION="g29p1"
    PLATFORM=""
    ZIPDIRNAME="libmali"
    OPTS=" -Dwrappers=true "
  ;;
  *)
    OPTS=" -Dwrappers=enabled "
    ZIPDIRNAME="libmali"
  ;;
esac


PKG_MESON_OPTS_TARGET+=" -Darch=${ARCH} -Dgpu=${MALI_FAMILY} -Dversion=${DRIVER_VERSION} -Dplatform=${PLATFORM} \
                       -Dkhr-header=false -Dvendor-package=true -Dhooks=true ${OPTS}"


unpack() {
  mkdir -p "${PKG_BUILD}"
  cd "${PKG_BUILD}"
  pwd
  # Extract only what is needed
  LIBNAME="libmali-${MALI_FAMILY}-${DRIVER_VERSION}${PLATFORM}.so"
  unzip -q "${SOURCES}/${PKG_NAME}/${PKG_SOURCE_NAME}" "*/hook/*" "*/include/*" "*/scripts/*" "*/meson*" "*/data/*" "*/${LIBNAME}" \
        "*/END_USER_LICENCE_AGREEMENT.txt"
  mv ${ZIPDIRNAME}*/* .
  rmdir ${ZIPDIRNAME}-*
  if [ "${MALI_FAMILY}" = "meson" ]; then
    mv data/vulkan/mali_meson.json.in data/vulkan/mali.json.in
  fi
  ln -s lib optimize_3
}

post_makeinstall_target() {
  rm -rf "${SYSROOT_PREFIX}/usr/include"   # all needed headers are installed by glvnd, mesa and wayland
  rm -rf "${INSTALL}/etc/ld.so.conf.d" "${SYSROOT_PREFIX}/etc/ld.so.conf.d"  # upstream installs ld.so config and we don't need it

  mkdir -p "${INSTALL}/usr/share/licenses/libmali"
  cp "${PKG_BUILD}/END_USER_LICENCE_AGREEMENT.txt" "${INSTALL}/usr/share/licenses/libmali/"

  # IDK how libs in ubuntu package get these dependencies. Need to specify them manually here.
  for lib in "${INSTALL}"/usr/lib*/mali/lib*.so.*; do
    patchelf --add-needed libmali-hook.so.1 "${lib}"
  done
  patchelf --add-needed libmali.so.1 "${INSTALL}"/usr/lib*/libmali-hook.so.1

  # S922X - mali vulkan libs need moving
  if [[ "${DEVICE}" =~ S922X|RK3326|RK3566|RK3576|RK3588|H700 ]] && [ "${ARCH}" = "aarch64" ]; then
    mv "${INSTALL}"/usr/lib/mali/libMaliVulkan.* "${INSTALL}"/usr/lib/
  fi
  if [[ "${DEVICE}" =~ RK3326|RK3566|RK3576|RK3588|H700 ]] && [ "${ARCH}" = "arm" ]; then
    mv "${INSTALL}"/usr/lib32/mali/libMaliVulkan.* "${INSTALL}"/usr/lib32/
  fi
  if [[ "${DEVICE}" =~ RK3326|RK3566|RK3576|RK3588|H700 ]]; then
    rm -f "${INSTALL}"/etc/profile.d/mali-priority.sh
  fi

  # H700 Mali-G31 has no AFBC; must run after patchelf, the script checks the exact file
  if [ "${DEVICE}" = "H700" ] && [ "${ARCH}" = "aarch64" ]; then
    python3 "${PKG_DIR}/scripts/patch-libmali-noafbc.py" "${INSTALL}/usr/lib/libmali.so.1.10.0"
  fi
  if [ "${DEVICE}" = "H700" ] && [ "${ARCH}" = "arm" ]; then
    python3 "${PKG_DIR}/scripts/patch-libmali-noafbc.py" "${INSTALL}/usr/lib32/libmali.so.1.10.0"
  fi
}
