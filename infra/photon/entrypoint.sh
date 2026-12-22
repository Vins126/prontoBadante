#!/usr/bin/env bash
# serve   start the server; the first time, download and import the maps
# update  replace the maps with this week's (then restart the server to use them)
set -euo pipefail

DATA="${PHOTON_DATA:-/data}"
JAR="${PHOTON_JAR:-/photon/photon.jar}"
DUMP_URL="${PHOTON_DUMP_URL:-https://download1.graphhopper.com/public/europe/italy/photon-dump-italy-1.0-latest.jsonl.zst}"

import_maps() {
  rm -rf "$DATA/new" "$DATA/dump.zst"
  mkdir -p "$DATA/new"
  curl -fsSL --retry 3 -o "$DATA/dump.zst" "$DUMP_URL"
  curl -fsSL --retry 3 "$DUMP_URL.md5" | awk -v file="$DATA/dump.zst" '{print $1 "  " file}' \
    | md5sum --check --quiet
  zstd -dc "$DATA/dump.zst" \
    | java "-Xmx${PHOTON_IMPORT_MEMORY:-2g}" -jar "$JAR" import -import-file - \
      -data-dir "$DATA/new" -languages it -country-codes it
  rm "$DATA/dump.zst"
  # Swap whole directories: a failed import never touches the maps in use.
  rm -rf "$DATA/old"
  if [ -d "$DATA/current" ]; then mv "$DATA/current" "$DATA/old"; fi
  mv "$DATA/new" "$DATA/current"
  rm -rf "$DATA/old"
}

case "${1:-serve}" in
  serve)
    if [ ! -d "$DATA/current" ]; then import_maps; fi
    exec java "-Xmx${PHOTON_MEMORY:-1g}" -jar "$JAR" serve -data-dir "$DATA/current" \
      -listen-ip 0.0.0.0 -languages it
    ;;
  update) import_maps ;;
  *) echo "usage: entrypoint.sh serve|update" >&2; exit 2 ;;
esac
