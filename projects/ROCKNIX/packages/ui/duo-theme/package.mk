# SPDX-License-Identifier: GPL-2.0
# Retroid Pocket Duo (ELIZA) bottom-screen game drawer (duo-shelf).
# Works with any EmulationStation theme on the top screen; also ships the
# Duo Tiles, Duo Gothic, Duo Quest, Duo Jump and Duo Trainer themes
# (es-theme-duo-*), which the drawer follows.
# duo-shelf needs SDL2_ttf (text) and SDL2_image (covers, screenshots,
# backdrops). The generated pictures live in art.tar.gz (tools/gen.py).

PKG_NAME="duo-theme"
PKG_VERSION="2.5"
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

  # the Duo Tiles top-screen theme (tiles made by tools/tiles.py)
  T=${INSTALL}/usr/share/themes/es-theme-duo-tiles
  mkdir -p ${T}/art ${T}/fonts ${T}/icons
    cp -f ${PKG_DIR}/es-theme-duo-tiles/theme.xml ${T}/
    cp -f ${PKG_DIR}/es-theme-duo-tiles/icons/*.svg ${T}/icons/
    tar -xzf ${PKG_DIR}/es-theme-duo-tiles/tiles.tar.gz -C ${T}/art
    cp -f ${PKG_DIR}/duo-shelf/fonts/* ${T}/fonts/

  # the Duo Gothic top-screen theme (art made by tools/gothic.py)
  G=${INSTALL}/usr/share/themes/es-theme-duo-gothic
  mkdir -p ${G}/art ${G}/fonts ${G}/icons
    cp -f ${PKG_DIR}/es-theme-duo-gothic/theme.xml ${G}/
    cp -f ${PKG_DIR}/es-theme-duo-gothic/icons/*.svg ${G}/icons/
    tar -xzf ${PKG_DIR}/es-theme-duo-gothic/gothic.tar.gz -C ${G}/art
    cp -f ${PKG_DIR}/es-theme-duo-gothic/fonts/* ${G}/fonts/

  # Duo Quest, Duo Jump, Duo Trainer (art made by tools/quest.py,
  # tools/jump.py, tools/trainer.py; icons by tools/theme_icons.py)
  for X in quest jump trainer; do
    D=${INSTALL}/usr/share/themes/es-theme-duo-${X}
    mkdir -p ${D}/art ${D}/fonts ${D}/icons
      cp -f ${PKG_DIR}/es-theme-duo-${X}/theme.xml ${D}/
      tar -xzf ${PKG_DIR}/es-theme-duo-${X}/${X}.tar.gz -C ${D}/art
      cp -f ${PKG_DIR}/es-theme-duo-${X}/fonts/* ${D}/fonts/
      cp -f ${PKG_DIR}/es-theme-duo-${X}/icons/*.svg ${D}/icons/
  done

  mkdir -p ${INSTALL}/usr/lib/autostart/common
    install -m 0755 ${PKG_DIR}/sources/060-duo-ui ${INSTALL}/usr/lib/autostart/common/

  mkdir -p ${INSTALL}/usr/lib/systemd/system
    cp -f ${PKG_DIR}/system.d/duo-shelf.service ${INSTALL}/usr/lib/systemd/system/
}

post_install() {
  enable_service duo-shelf.service
}
