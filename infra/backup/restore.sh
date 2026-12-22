#!/bin/sh
# restore.sh FILE PRIVATE_KEY [DATABASE]: decrypt a copy into an EMPTY database, all or nothing.
# A database that does not exist is created. One with tables is refused, never overwritten.
set -eu
set -o pipefail
file=$1
key=$2
database=${3:-$PGDATABASE}
case $database in *[!a-z0-9_]*) echo "restore: bad database name" >&2; exit 2 ;; esac
sql() { psql -v ON_ERROR_STOP=1 -Atqc "$2" "$1"; }
[ -n "$(sql postgres "select 1 from pg_database where datname = '$database'")" ] ||
  createdb "$database"
tables=$(sql "$database" "select count(*) from information_schema.tables where table_schema = 'public'")
if [ "$tables" != 0 ]; then
  echo "restore: $database has $tables tables, refused. Use an empty database." >&2
  exit 1
fi
age --decrypt --identity "$key" "$file" |
  pg_restore --no-owner --exit-on-error --single-transaction --dbname "$database"
echo "restore: $file restored into $database"
