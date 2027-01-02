#!/bin/bash
# Puts the browser on a running Duo, without building a new image.
#   bash try-on-duo.sh <the Duo's IP address>
# To remove it again:  bash try-on-duo.sh <IP> remove
#
# The bottom-screen controls need the new duo-shelf, so the one from this
# source tree runs instead of the image's, but only until the next restart of
# the Duo. Run this again after a restart to get the controls back; without
# them the browser shows its own bar on top.
set -e
[ -n "$1" ] || { echo "Usage: bash $0 <the Duo's IP address> [remove]"; exit 1; }
HERE="$(cd "$(dirname "$0")/.." && pwd)"
SHELF="${HERE}/../../ui/duo-theme/duo-shelf"
DUO="root@$1"

if [ "$2" = "remove" ]; then
  ssh "${DUO}" '
    rm -rf /run/systemd/system/duo-shelf.service.d
    systemctl daemon-reload
    systemctl restart duo-shelf
    rm -f /storage/roms/ports/Browser.sh
    [ -f /storage/duo-browser-test/listing/listing.py ] && python3 /storage/duo-browser-test/listing/listing.py /storage/roms/ports remove
    rm -rf /storage/duo-browser-test /storage/.duo-browser /storage/roms/ports/Browser.sh /storage/browser.log'
  echo "Removed. Bookmarks, sign-ins and settings are still in /storage/.config/duo-browser on the Duo."
  exit 0
fi

[ -f "${SHELF}/duo-shelf.py" ] || { echo "duo-shelf.py not found in ${SHELF}"; exit 1; }
tar -czf - -C "${HERE}" app scripts shelf listing -C "${SHELF}" duo-shelf.py | ssh "${DUO}" '
  set -e
  if pidof duo-browser >/dev/null; then echo "Close the browser on the Duo first, then run this again."; exit 1; fi
  T=/storage/duo-browser-test
  rm -rf $T; mkdir -p $T /storage/roms/ports
  tar -xzf - -C $T
  mv $T/duo-shelf.py $T/shelf/duo-shelf
  chmod 0755 $T/scripts/*.sh $T/shelf/duo-shelf
  printf "#!/bin/bash\nexport BROWSER_SRC=$T/app\nexec $T/scripts/start_browser.sh\n" > /storage/roms/ports/Browser.sh
  chmod 0755 /storage/roms/ports/Browser.sh
  python3 $T/listing/listing.py /storage/roms/ports || true
  D=/run/systemd/system/duo-shelf.service.d
  mkdir -p $D
  printf "[Service]\nExecStart=\nExecStart=/bin/sh -c \". /etc/profile; exec $T/shelf/duo-shelf\"\n" > $D/browser-test.conf
  systemctl daemon-reload
  systemctl restart duo-shelf
  sleep 4
  if [ -e /run/duo-ui/browser-panel ]; then echo "Bottom-screen controls: ready"
  else echo "Bottom-screen controls: did not start. Please send the output of: journalctl -u duo-shelf -n 30"; fi
  [ -x /storage/vacuumtube/vacuumtube ] || echo "Note: YouTube is not installed on the Duo. Run Install YouTube from Tools first."'
echo "Done. On the Duo: open Space Rabbit from Ports."
