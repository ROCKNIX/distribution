#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Installs YouTube (VacuumTube), or updates it when run again.

source /etc/profile

BASE="/storage"
APP="${BASE}/vacuumtube"
WORK="${BASE}/.vacuumtube-new"
LAUNCHER="${BASE}/roms/ports/YouTube.sh"
API="https://api.github.com/repos/shy1132/VacuumTube/releases/latest"
ASSET="VacuumTube-arm64.tar.gz"
BUSY=""

busy() {
  [ -n "${BUSY}" ] && kill "${BUSY}" 2>/dev/null
  text_viewer -w -t "YouTube" -m "$1" >/dev/null 2>&1 &
  BUSY=$!
}
cleanup() {
  [ -n "${BUSY}" ] && kill "${BUSY}" 2>/dev/null
  BUSY=""
  rm -rf "${WORK}"
}
fail() {
  echo "YouTube: $1" >&2
  cleanup
  text_viewer -e -w -t "YouTube" -m "$1"
  exit 1
}
trap cleanup EXIT

cd "${BASE}" || exit 1
if pidof vacuumtube >/dev/null; then
  fail "YouTube is running. Close it first."
fi
[ "$(df -Pk "${BASE}" | awk 'NR==2{print $4}')" -gt 800000 ] || fail "Not enough space. About 800 MB must be free."

rm -rf "${WORK}"
mkdir -p "${WORK}/app" "${BASE}/roms/ports"
busy "Checking for the latest version..."
curl -fsSL "${API}" -o "${WORK}/release.json" || fail "Could not reach GitHub. Check Wi-Fi and try again."
INFO="$(python3 - "${WORK}/release.json" "${ASSET}" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
a = next(x for x in r["assets"] if x["name"] == sys.argv[2])
print(r["tag_name"], a["browser_download_url"], a["digest"].split("sha256:")[1])
PY
)" || fail "The latest release has no usable download."
read -r TAG URL SHA <<<"${INFO}"

if [ "$(cat "${APP}/.version" 2>/dev/null)" = "${TAG}" ]; then
  RESULT="YouTube is already up to date (${TAG})."
else
  busy "Downloading YouTube ${TAG} (about 120 MB). This can take a few minutes."
  curl -fsSL "${URL}" -o "${WORK}/app.tar.gz" || fail "The download failed. Try again."
  [ "$(sha256sum "${WORK}/app.tar.gz" | cut -d' ' -f1)" = "${SHA}" ] || fail "The download is damaged. Try again."
  busy "Installing YouTube ${TAG}..."
  tar xzf "${WORK}/app.tar.gz" -C "${WORK}/app" --strip-components=1 || fail "Could not unpack the download."
  [ -x "${WORK}/app/vacuumtube" ] || fail "The download does not contain the program."
  echo "${TAG}" >"${WORK}/app/.version"
  rm -rf "${APP}"
  mv "${WORK}/app" "${APP}" || fail "Could not install the new version."
  RESULT="YouTube ${TAG} is installed. Update the games list, then open it from Ports."
fi

cat >"${LAUNCHER}" <<'EOF'
#!/bin/bash
exec /usr/bin/start_youtube.sh
EOF
chmod 0755 "${LAUNCHER}"

cleanup
text_viewer -w -t "YouTube" -m "${RESULT}"
exit 0
