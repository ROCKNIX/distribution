# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2024-present ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="xwayland"
#PKG_VERSION="c5a47fda896aeefbf1d06a73e392a294344f9e1a" #24.1.13
PKG_VERSION="24.1.13"
PKG_SHA256="173aea3d6f79609164c04528e1c8e4c9b60fcd59391c3c9dad4667297d727fb6"
PKG_LICENSE="OSS"
PKG_SITE="https://gitlab.freedesktop.org/xorg/xserver"
#PKG_URL="${PKG_SITE}.git"
#PKG_GIT_CLONE_BRANCH="xwayland-24.1"
PKG_URL="https://www.x.org/releases/individual/xserver/${PKG_NAME}-${PKG_VERSION}.tar.xz"
PKG_DEPENDS_TARGET="toolchain util-macros font-util xorgproto libpciaccess libX11 libXfont2 libXinerama libxcvt libxshmfence libxkbfile libdrm openssl freetype pixman systemd xorg-launch-helper wayland libglvnd"
PKG_NEED_UNPACK="$(get_pkg_directory xf86-video-nvidia)"
PKG_LONGDESC="X.Org Server is the free and open-source implementation of the X Window System display server."

get_graphicdrivers

pre_configure_target() {
export TARGET_CFLAGS="${TARGET_CFLAGS} -Wno-error=incompatible-pointer-types"
  if [ "${ARCH}" = "aarch64" ] && [[ "${ADDITIONAL_PACKAGES}" =~ libmali ]] && [ "${WINDOWMANAGER}" = "kwin-env" ]; then
    export TARGET_LDFLAGS="${TARGET_LDFLAGS} -Wl,-rpath,/usr/lib/xwayland"
  fi
}

PKG_MESON_OPTS_TARGET+=" -Dxvfb=false \
                       -Dbuilder_addr=${BUILDER_NAME} \
                       -Ddefault_font_path="/usr/share/fonts/misc,built-ins" \
                       -Dxdmcp=false \
                       -Dxdm-auth-1=false \
                       -Dsecure-rpc=false \
                       -Dipv6=false \
                       -Dinput_thread=true \
                       -Dxkb_dir=${XORG_PATH_XKB} \
                       -Dxkb_output_dir="/var/cache/xkb" \
                       -Dvendor_name="ROCKNIX" \
                       -Dvendor_name_short="ROCKNIX" \
                       -Dvendor_web="https://rocknix.org" \
                       -Dlisten_tcp=false \
                       -Dlisten_unix=true \
                       -Dlisten_local=false \
                       -Ddpms=true \
                       -Dxf86bigfont=false \
                       -Dscreensaver=false \
                       -Dxres=true \
                       -Dxace=true \
                       -Dxselinux=false \
                       -Dxinerama=true \
                       -Dxcsecurity=false \
                       -Dxv=true \
                       -Dmitshm=true \
                       -Dsha1="libcrypto" \
                       -Ddri3=true \
                       -Ddrm=true \
                       -Dlibunwind=false \
                       -Ddocs=false \
                       -Ddevel-docs=false"

if [ ! "${OPENGL}" = "no" ]; then
  PKG_DEPENDS_TARGET+=" ${OPENGL} libepoxy"
  PKG_MESON_OPTS_TARGET+=" -Dglx=true \
                           -Dglamor=true"
else
  PKG_MESON_OPTS_TARGET+=" -Dglx=false \
                           -Dglamor=false"
fi

if [ "${COMPOSITE_SUPPORT}" = "yes" ]; then
  PKG_DEPENDS_TARGET+=" libXcomposite"
fi

post_makeinstall_target() {
  rm -rf ${INSTALL}/var/cache/xkb

  if [ "${ARCH}" = "aarch64" ] && [[ "${ADDITIONAL_PACKAGES}" =~ libmali ]] && [ "${WINDOWMANAGER}" = "kwin-env" ]; then
    mkdir -p ${INSTALL}/usr/lib/xwayland
    cp -L $(get_install_dir libglvnd)/usr/lib/libGL.so.1 ${INSTALL}/usr/lib/xwayland
  fi
}
