#!/bin/sh
# Encrypted copy of the database, made with the public key only: whoever enters the server cannot
# read the old copies. Connection from PGHOST, PGUSER, PGPASSWORD, PGDATABASE.
set -eu
set -o pipefail
umask 077
name="$PGDATABASE-$(date -u +%Y%m%dT%H%M%SZ).dump.age"
partial="/backups/.$name.partial"
trap 'rm -f "$partial"' EXIT
pg_dump --format=custom --no-owner | age --recipient "$BACKUP_AGE_RECIPIENT" >"$partial"
mv "$partial" "/backups/$name"
if [ -n "${BACKUP_UPLOAD_URL:-}" ]; then
  # Errors must not print the address: it is a secret that allows writing.
  curl -fsS --retry 3 --upload-file "/backups/$name" "${BACKUP_UPLOAD_URL%/}/$name" 2>/dev/null ||
    { echo "backup: $name saved here, upload FAILED" >&2; exit 1; }
fi
# Only after a good copy, so a broken backup never deletes the last good ones.
find /backups -name '*.dump.age' -mtime "+$((${BACKUP_KEEP_DAYS:-14} - 1))" -delete
echo "backup: $name ($(wc -c <"/backups/$name") bytes)"
