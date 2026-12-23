#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Uses the browser engine (Electron) of the installed YouTube app. The files
# are hard links: no extra space, and YouTube itself is not changed.

source /etc/profile
set_kill set "-9 duo-browser"

SRC="${BROWSER_SRC:-/usr/share/duo-browser}"
ENGINE="/storage/vacuumtube"
APP="/storage/.duo-browser"
NEW="${APP}.new"
LOG="/storage/browser.log"

fail() {
  text_viewer -e -w -t "Space Rabbit" -m "$1"
  exit 1
}

# First start, or YouTube was updated: take over its engine.
if [ -x "${ENGINE}/vacuumtube" ] && { [ ! -x "${APP}/duo-browser" ] ||
   [ "$(cat "${APP}/.version" 2>/dev/null)" != "$(cat "${ENGINE}/.version" 2>/dev/null)" ]; }; then
  rm -rf "${NEW}"
  cp -al "${ENGINE}" "${NEW}" 2>/dev/null || { rm -rf "${NEW}"; cp -a "${ENGINE}" "${NEW}"; } ||
    { rm -rf "${NEW}"; fail "Could not set up the browser. Is the storage full?"; }
  rm -rf "${NEW}/resources/app" "${NEW}/resources/"*.asar "${NEW}/resources/"*.asar.unpacked
  mv "${NEW}/vacuumtube" "${NEW}/duo-browser" && rm -rf "${APP}" && mv "${NEW}" "${APP}" ||
    fail "Could not set up the browser."
fi
[ -x "${APP}/duo-browser" ] || fail "Space Rabbit needs the YouTube app's engine. Run Install YouTube from Tools first."

rm -rf "${APP}/resources/app"
mkdir -p "${APP}/resources/app"
cp -f "${SRC}"/* "${APP}/resources/app/" || fail "The browser's files are missing."

export LD_LIBRARY_PATH="${APP}:/storage/vacuumtube-libs"
cd "${APP}" || exit 1

# Electron refuses to run as root without --no-sandbox.
./duo-browser --no-sandbox --ozone-platform=wayland "$@" 2>&1 |
  grep --line-buffered -v ':ERROR:dbus/' >"${LOG}" # no desktop bus here: only noise

# The exit hotkey can't tidy up: don't leave the keyboard open.
rm -f /run/duo-ui/keyboard /run/duo-ui/browser
rm -rf /run/duo-ui/thumbs
