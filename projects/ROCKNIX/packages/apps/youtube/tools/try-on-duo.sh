#!/bin/bash
# Puts YouTube's bottom-screen controls on a running Duo, without a new image.
#   bash try-on-duo.sh <the Duo's IP address>
# To go back:  bash try-on-duo.sh <IP> remove
#
# They need the new duo-shelf, which runs instead of the image's until the
# next restart of the Duo. Run this again after a restart. Space Rabbit's
# controls keep working.
set -e
[ -n "$1" ] || { echo "Usage: bash $0 <the Duo's IP address> [remove]"; exit 1; }
HERE="$(cd "$(dirname "$0")/.." && pwd)"
SHELF="${HERE}/../../ui/duo-theme/duo-shelf"
BROWSER="${HERE}/../duo-browser/shelf"
DUO="root@$1"

if [ "$2" = "remove" ]; then
  ssh "${DUO}" '
    rm -f /run/systemd/system/duo-shelf.service.d/youtube-test.conf
    systemctl daemon-reload
    systemctl restart duo-shelf
    rm -rf /storage/youtube-test
    if [ -x /usr/bin/start_youtube.sh ]; then
      printf "#!/bin/bash\nexec /usr/bin/start_youtube.sh\n" > /storage/roms/ports/YouTube.sh
    fi'
  echo "Removed. YouTube itself, your sign-in and settings are still there."
  exit 0
fi

tar -czf - -C "${HERE}" shim scripts shelf -C "${BROWSER}" browser_panel.py -C "${SHELF}" duo-shelf.py | ssh "${DUO}" '
  set -e
  if pidof vacuumtube duo-browser >/dev/null; then echo "Close YouTube and Space Rabbit on the Duo first, then run this again."; exit 1; fi
  [ -x /storage/vacuumtube/vacuumtube ] || { echo "YouTube is not installed on the Duo. Run Install YouTube from Tools first."; exit 1; }
  T=/storage/youtube-test
  rm -rf $T; mkdir -p $T /storage/roms/ports
  tar -xzf - -C $T
  mv $T/browser_panel.py $T/shelf/
  mv $T/duo-shelf.py $T/shelf/duo-shelf
  chmod 0755 $T/scripts/*.sh $T/shelf/duo-shelf
  printf "#!/bin/bash\nexport YOUTUBE_SRC=$T/shim\nexec $T/scripts/start_youtube.sh\n" > /storage/roms/ports/YouTube.sh
  chmod 0755 /storage/roms/ports/YouTube.sh
  D=/run/systemd/system/duo-shelf.service.d
  mkdir -p $D
  printf "[Service]\nExecStart=\nExecStart=/bin/sh -c \". /etc/profile; exec $T/shelf/duo-shelf\"\n" > $D/youtube-test.conf
  systemctl daemon-reload
  systemctl restart duo-shelf
  sleep 4
  if [ -e /run/duo-ui/youtube-panel ]; then echo "Bottom-screen controls: ready. Open YouTube from Ports."
  else echo "Bottom-screen controls: did not start. Please send the output of: journalctl -u duo-shelf -n 30"; exit 1; fi'
