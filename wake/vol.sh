#!/bin/bash
# vol.sh N : set TV volume to N (0-100) by zeroing then stepping up
C="cec-ctl -d /dev/cec1 --to 0"
for i in $(seq 1 105); do $C --user-control-pressed ui-cmd=volume-down; $C --user-control-released; done >/dev/null 2>&1
for i in $(seq 1 $1); do $C --user-control-pressed ui-cmd=volume-up; $C --user-control-released; done >/dev/null 2>&1
