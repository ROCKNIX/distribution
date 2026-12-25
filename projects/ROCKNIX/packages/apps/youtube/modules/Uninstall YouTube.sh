#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later

source /etc/profile

killall vacuumtube 2>/dev/null
rm -rf /storage/vacuumtube /storage/.vacuumtube-new
rm -f /storage/roms/ports/YouTube.sh /storage/youtube.log
text_viewer -w -t "YouTube" -m "YouTube was removed. Your settings and sign-in were kept in /storage/.config/VacuumTube."
exit 0
