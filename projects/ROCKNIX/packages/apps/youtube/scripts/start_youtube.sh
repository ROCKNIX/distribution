#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later

source /etc/profile
set_kill set "-9 vacuumtube"

APP="/storage/vacuumtube"
RES="${APP}/resources"

if [ ! -x "${APP}/vacuumtube" ]; then
  text_viewer -e -w -t "YouTube" -m "YouTube is not installed. Run Install YouTube from Tools first."
  exit 1
fi

# Our button layout and bottom-screen keyboard wrap the untouched app.
[ -f "${RES}/app.asar" ] && mv -f "${RES}/app.asar" "${RES}/youtube.asar"
mkdir -p "${RES}/app"
cp -f "${YOUTUBE_SRC:-/usr/share/youtube}"/* "${RES}/app/"

export LD_LIBRARY_PATH="${APP}:/storage/vacuumtube-libs"
cd "${APP}" || exit 1

# Electron refuses to run as root without --no-sandbox.
./vacuumtube --no-sandbox --ozone-platform=wayland --fullscreen "$@" >/storage/youtube.log 2>&1

# The exit hotkey can't tidy up: don't leave the keyboard open.
rm -f /run/duo-ui/keyboard /run/duo-ui/youtube
rm -rf /run/duo-ui/youtube-thumbs
