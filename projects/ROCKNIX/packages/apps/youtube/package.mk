# SPDX-License-Identifier: GPL-2.0
# YouTube (VacuumTube) support. The app itself is downloaded to /storage
# from its official GitHub releases, so it can be updated without a new image.

PKG_NAME="youtube"
PKG_VERSION="1.0"
PKG_LICENSE="GPL"
PKG_SITE="https://github.com/shy1132/VacuumTube"
# Libraries the prebuilt Electron program links against.
PKG_DEPENDS_TARGET="toolchain gtk3 nss nspr cups libXcomposite libXdamage libXrandr"
PKG_LONGDESC="YouTube TV interface with ad block (installer and launcher)"
PKG_TOOLCHAIN="manual"

makeinstall_target() {
  mkdir -p ${INSTALL}/usr/bin
    install -m 0755 ${PKG_DIR}/scripts/start_youtube.sh ${INSTALL}/usr/bin/

  mkdir -p ${INSTALL}/usr/share/youtube
    install -m 0644 ${PKG_DIR}/shim/* ${INSTALL}/usr/share/youtube/

  # its controls on the bottom screen, loaded by duo-shelf (duo-theme); they
  # are drawn with the browser's, so a copy of those comes along
  mkdir -p ${INSTALL}/usr/share/duo-shelf
    install -m 0644 ${PKG_DIR}/shelf/youtube_panel.py ${INSTALL}/usr/share/duo-shelf/
    install -m 0644 ${PKG_DIR}/../duo-browser/shelf/browser_panel.py ${INSTALL}/usr/share/duo-shelf/youtube_panel_base.py

  mkdir -p ${INSTALL}/usr/config/modules
    install -m 0755 ${PKG_DIR}/modules/*.sh ${INSTALL}/usr/config/modules/
}
