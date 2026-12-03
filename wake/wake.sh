#!/bin/bash
T=~/wallpanel/tv; C="cec-ctl -d /dev/cec1"
cp -n $T/off.html ~/wake/off.html.orig
cp ~/wake/wake.html $T/off.html
restore(){ cp ~/wake/off.html.orig $T/off.html; curl -s -XPOST localhost:8100/api/view -d "{\"view\":\"board\",\"hold\":0}" >/dev/null; }
vdown(){ ~/wake/vol.sh 10; }
trap "restore; vdown" EXIT
$C --playback --osd-name WallPanel
$C --to 0 --image-view-on
sleep 3
$C --to 0 --active-source phys-addr=3.0.0.0
~/wake/vol.sh 30
curl -s -XPOST localhost:8100/api/view -d "{\"view\":\"off\",\"hold\":1000}" >/dev/null
sleep 4
rm -f /tmp/wake-stop
for i in $(seq 1 150); do
  [ -f /tmp/wake-stop ] && exit 0
  aplay -q -D plughw:CARD=vc4hdmi1 ~/wake/alarm.wav
  sleep 1
done
