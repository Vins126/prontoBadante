#!/bin/sh
# Runs a command every day at a UTC time, once, forever:  nightly.sh HH:MM command [args]
set -u
at=$1
shift
hour=${at%:*}
minute=${at#*:}
while :; do
  now=$(date -u +%s)
  next=$((now - now % 86400 + ${hour#0} * 3600 + ${minute#0} * 60))
  [ "$next" -gt "$now" ] || next=$((next + 86400))
  sleep $((next - now))
  "$@" || echo "nightly: '$*' failed" >&2
done
