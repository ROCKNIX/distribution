# SPDX-License-Identifier: GPL-2.0
# Space Rabbit, a gamepad web browser. It runs on the Electron engine that the youtube
# package installs to /storage, so the image only holds our own files.

PKG_NAME="duo-browser"
PKG_VERSION="0.1"
PKG_LICENSE="GPL"
PKG_DEPENDS_TARGET="toolchain youtube Python3"
PKG_LONGDESC="Space Rabbit: web browser for the Pocket Duo with gamepad and bottom-screen keyboard"
PKG_TOOLCHAIN="manual"

makeinstall_target() {
  mkdir -p ${INSTALL}/usr/bin
    install -m 0755 ${PKG_DIR}/scripts/start_browser.sh ${INSTALL}/usr/bin/

  mkdir -p ${INSTALL}/usr/share/duo-browser
    install -m 0644 ${PKG_DIR}/app/* ${INSTALL}/usr/share/duo-browser/

  # its controls on the bottom screen, loaded by duo-shelf (duo-theme)
  mkdir -p ${INSTALL}/usr/share/duo-shelf
    install -m 0644 ${PKG_DIR}/shelf/browser_panel.py ${INSTALL}/usr/share/duo-shelf/

  mkdir -p ${INSTALL}/usr/config/modules
    install -m 0755 ${PKG_DIR}/scripts/Browser.sh ${INSTALL}/usr/config/modules/
}
