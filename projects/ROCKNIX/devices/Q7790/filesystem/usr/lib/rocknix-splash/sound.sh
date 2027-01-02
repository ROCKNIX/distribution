#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Music and sounds for the boot splash. The splash runs long before there is
# any audio, so its logo waits for this script to start the music and keeps in
# step with it. It plays until EmulationStation is up.

RUN=/run/rocknix-splash
SHARE=/usr/share/rocknix-splash
FUNCTIONS=/etc/profile.d/001-functions

[ -s ${RUN}/sound ] || exit 0
SOUNDS=${SHARE}/$(cat ${RUN}/sound)
[ -d "${SOUNDS}" ] || exit 0
. ${FUNCTIONS}
export LC_ALL=C

menu_up() { pidof emulationstation >/dev/null; }

# A real sink, not the placeholder PipeWire offers without a sound card
i=0
until pactl list short sinks 2>/dev/null | grep -v auto_null | grep -q .; do
  i=$((i + 1))
  [ ${i} -gt 300 ] && exit 0
  sleep 0.1
done
menu_up && exit 0

# autostart sets this too, but maybe only after the first note
VOLUME=$(get_setting audio.volume)
pactl set-sink-volume @DEFAULT_SINK@ "${VOLUME:-60}%" 2>/dev/null

play() { exec paplay --latency-msec=50 "${SOUNDS}/${1}.ogg" 2>/dev/null; }

# paplay -v reports 20 times a second which moment of the file is being heard.
# Hand that to the splash, with the time it was true.
follow() {
  local line up
  while IFS= read -r -d $'\r' line; do
    [[ ${line} =~ Time:\ ([0-9]+\.[0-9]+)\ sec ]] || continue
    [ "${BASH_REMATCH[1]}" = "0.000" ] && continue
    read -r up _ < /proc/uptime
    echo "${up} ${BASH_REMATCH[1]} ${1}" > ${RUN}/pos
  done
}
play_music() { exec paplay -v --latency-msec=200 "${SOUNDS}/${1}.ogg" 2> >(follow ${1}); }

# An update that did not work out: its screen is still up, so just the sound
if [ -e ${RUN}/failed ]; then
  play failed
fi

# After an update that did, the start ends with its own fanfare
ENDING=ready
[ -e ${RUN}/updated ] && ENDING=updated

# The closing sound waits inside the sound server, ready to go at once
pactl upload-sample "${SOUNDS}/${ENDING}.ogg" splash-end 2>/dev/null
strike() { pactl play-sample splash-end 2>/dev/null || play ${ENDING}; }

# logo: the notes for the logo animation, running on into the tune
# music: the tune alone, for repeats and when the logo could not wait
TRACK=logo
if [ -e ${RUN}/late ] || [ -e ${RUN}/stop ]; then TRACK=music; fi
(
  trap 'kill ${P} 2>/dev/null; exit' TERM
  while :; do
    play_music ${TRACK} &
    P=$!
    echo ${P} > ${RUN}/music
    wait ${P} || exit
    TRACK=music
  done
) &
MUSIC=$!
# Only if there are no reports: a guess has to do
(
  sleep 2.5
  [ -e ${RUN}/pos ] || touch ${RUN}/cue
) &

# Also covers the black moment between the splash and the menu
i=0
until menu_up || [ ${i} -gt 900 ]; do
  i=$((i + 1))
  sleep 0.1
done
[ ${i} -gt 900 ] || sleep 0.8

strike &
READY=$!
ID=$(pactl list sink-inputs 2>/dev/null | awk -v p="\"$(cat ${RUN}/music)\"" \
  '/^Sink Input #/ { id = substr($3, 2) } /application.process.id/ && $3 == p { print id; exit }')
if [ -n "${ID}" ]; then
  for v in 82 66 52 39 27 16 7; do
    pactl set-sink-input-volume ${ID} ${v}% 2>/dev/null
    sleep 0.09
  done
fi
kill ${MUSIC} 2>/dev/null
wait ${READY}
sleep 8      # a cached sound rings on without us; then clear up
pactl remove-sample splash-end 2>/dev/null
exit 0
