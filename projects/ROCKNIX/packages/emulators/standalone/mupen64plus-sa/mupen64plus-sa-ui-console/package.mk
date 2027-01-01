# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2024-present ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="mupen64plus-sa-ui-console"
PKG_VERSION="1340c4bdfc9ec53d3fccda5e085930dd79eb08b3"
PKG_SHA256="8ea9c5d7234d19080ba1f2792cbe61181270a530ce1f12bf146468f00cb7dbe4"
PKG_LICENSE="GPL-2.0-or-later"
PKG_SITE="https://github.com/mupen64plus/mupen64plus-ui-console"
PKG_URL="${PKG_SITE}/archive/${PKG_VERSION}.tar.gz"
PKG_DEPENDS_TARGET="toolchain libpng SDL2 SDL2_net zlib freetype nasm:host mupen64plus-sa-core"
PKG_DEPENDS_UNPACK="mupen64plus-sa-core"
PKG_LONGDESC="Mupen64Plus Standalone UI Console"
PKG_TOOLCHAIN="manual"

case ${DEVICE} in
  RK3588|S922X|RK3399|RK3566*|SM4450|SM6450|SM8250|Q7790|SM8550|SM7675|SM8650|SM8750|AMD64|SDM845)
    PKG_DEPENDS_TARGET+=" mupen64plus-sa-simplecore"
    PKG_DEPENDS_UNPACK+=" mupen64plus-sa-simplecore"
    ;;
esac

case ${DEVICE} in
  SM4450|SM6450|SM8250|Q7790|SM8550|SM7675|SM8650|SM8750|AMD64|SDM845)
    PKG_DEPENDS_TARGET+=" ${OPENGL} glu libglvnd"
    export USE_GLES=0
    ;;
  *)
    PKG_DEPENDS_TARGET+=" ${OPENGLES}"
    export USE_GLES=1
    ;;
esac

post_unpack() {
  sed -i 's/\-O[23]/-Ofast/' ${PKG_BUILD}/projects/unix/Makefile
}

configure_target() {
  export CFLAGS="${CFLAGS} -Wno-error=incompatible-pointer-types"
  export V=1 \
         VC=0
  export BINUTILS="$(get_build_dir binutils)/.${TARGET_NAME}"
  export APIDIR=$(get_build_dir mupen64plus-sa-core)/src/api
  export SDL_CFLAGS="-I${SYSROOT_PREFIX}/usr/include/SDL2 -pthread -D_REENTRANT"
  export SDL_LDLIBS="-lSDL2_net -lSDL2"
  export CROSS_COMPILE="${TARGET_PREFIX}"
}

make_target() {
  make -C projects/unix clean
  make -C projects/unix all ${PKG_MAKE_OPTS_TARGET}
  cp -a ${PKG_BUILD}/projects/unix/mupen64plus ${PKG_BUILD}/projects/unix/mupen64plus-base

  case ${DEVICE} in
    RK3588|S922X|RK3399|RK3566*|SM4450|SM6450|SM8250|Q7790|SM8550|SM7675|SM8650|SM8750|AMD64|SDM845)
      export APIDIR=$(get_build_dir mupen64plus-sa-simplecore)/src/api
      export CFLAGS="${CFLAGS} -DSIMPLECORE"
      make -C projects/unix all ${PKG_MAKE_OPTS_TARGET}
      cp -a ${PKG_BUILD}/projects/unix/mupen64plus ${PKG_BUILD}/projects/unix/mupen64plus-simple
      ;;
  esac
}

makeinstall_target() {
  mkdir -p ${INSTALL}/usr/local/bin
    cp -a ${PKG_BUILD}/projects/unix/mupen64plus-base ${INSTALL}/usr/local/bin/mupen64plus
    if [ -e "${PKG_BUILD}/projects/unix/mupen64plus-simple" ]; then
      cp -a ${PKG_BUILD}/projects/unix/mupen64plus-simple ${INSTALL}/usr/local/bin
    fi

  mkdir -p ${INSTALL}/usr/local/share/man/man6
    cp -a ${PKG_BUILD}/doc/mupen64plus.6 ${INSTALL}/usr/local/share/man/man6

  mkdir -p ${INSTALL}/usr/local/share/applications
    cp -a ${PKG_BUILD}/data/mupen64plus.desktop ${INSTALL}/usr/local/share/applications

  mkdir -p ${INSTALL}/usr/local/share/icons/hicolor/48x48/apps
    cp -a ${PKG_BUILD}/data/icons/48x48/apps/mupen64plus.png ${INSTALL}/usr/local/share/icons/hicolor/48x48/apps

  mkdir -p ${INSTALL}/usr/local/share/icons/hicolor/scalable/apps
    cp -a ${PKG_BUILD}/data/icons/scalable/apps/mupen64plus.svg ${INSTALL}/usr/local/share/icons/hicolor/scalable/apps
}

