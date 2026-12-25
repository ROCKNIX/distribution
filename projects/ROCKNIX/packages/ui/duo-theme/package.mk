# SPDX-License-Identifier: GPL-2.0
# Retroid Pocket Duo (ELIZA) bottom-screen game drawer (duo-shelf).
# Works with any EmulationStation theme on the top screen.
# duo-shelf needs SDL2_ttf (text) and SDL2_image (covers, screenshots,
# backdrops). The generated pictures live in art.tar.gz (tools/gen.py).

PKG_NAME="duo-theme"
PKG_VERSION="2.1"
PKG_LICENSE="GPL"
PKG_DEPENDS_TARGET="toolchain SDL2 SDL2_image SDL2_ttf Python3"
PKG_LONGDESC="Bottom-screen game drawer for the Pocket Duo"
PKG_TOOLCHAIN="manual"

makeinstall_target() {
  mkdir -p ${INSTALL}/usr/bin
    install -m 0755 ${PKG_DIR}/duo-shelf/duo-shelf.py ${INSTALL}/usr/bin/duo-shelf

 mkdir -p ${INSTALL}/usr/lib
   ${CC} ${CFLAGS} -O2 -fPIC -shared \
     -o ${INSTALL}/usr/lib/libduofast.so \
     ${PKG_DIR}/duo-shelf/duofast.c -lm

  mkdir -p ${INSTALL}/usr/share/duo-shelf/fonts
    cp -f ${PKG_DIR}/duo-shelf/palette.json ${INSTALL}/usr/share/duo-shelf/
    cp -f ${PKG_DIR}/duo-shelf/fonts/* ${INSTALL}/usr/share/duo-shelf/fonts/
    tar -xzf ${PKG_DIR}/art.tar.gz -C ${INSTALL}/usr/share/duo-shelf

  mkdir -p ${INSTALL}/usr/lib/autostart/common
    install -m 0755 ${PKG_DIR}/sources/060-duo-ui ${INSTALL}/usr/lib/autostart/common/

  mkdir -p ${INSTALL}/usr/lib/systemd/system
    cp -f ${PKG_DIR}/system.d/duo-shelf.service ${INSTALL}/usr/lib/systemd/system/
}

post_install() {
  enable_service duo-shelf.service
}
