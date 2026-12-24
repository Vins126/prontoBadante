#!/usr/bin/env bash
# Starts the production stack on this machine with a self-signed certificate and checks what
# matters: HTTPS, nothing else reachable, client address, backup and restore, a deployment that
# goes wrong and one that goes well. SMOKE_BUILD=0 uses the prontobadante-*:local images.
# Uses its own project name and volumes, removed at the end. Needs ports 80 and 443 of 127.0.0.1 free.
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
export ROOT="$work/server" IMAGE_PREFIX=prontobadante COMPOSE_PROJECT_NAME=pb-smoke
export PULL=0 CHECK_INSECURE=1 # deploy.sh: images made here, certificate signed by ourselves
chmod 755 "$work"
[ ! -e ../.env ] || { echo "a .env is already there: this test writes its own" >&2; exit 1; }
age-keygen -o "$work/key.txt" 2>/dev/null
chmod 644 "$work/key.txt" # read by the postgres user of the container
sed -e 's/^DOMAIN=.*/DOMAIN=demo.example.org/' \
  -e "s/^SECRET_KEY=.*/SECRET_KEY=$(openssl rand -hex 32)/" \
  -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 16)/" \
  -e "s/^DEMO_PASSWORD=.*/DEMO_PASSWORD=$(openssl rand -hex 16)/" \
  -e "s/^BACKUP_AGE_RECIPIENT=.*/BACKUP_AGE_RECIPIENT=$(age-keygen -y "$work/key.txt")/" \
  env.prod.example >../.env
echo "PUBLISH_ON=127.0.0.1:" >>../.env
dc() {
  VERSION=$(basename "$(readlink "$ROOT/current")") \
    docker compose -f "$ROOT/current/infra/compose.prod.yml" --env-file "$ROOT/.env" "$@"
}
# release VERSION: what the Release workflow puts on the server
release() {
  mkdir -p "$ROOT/releases/$1"
  cp -r . "$ROOT/releases/$1/infra"
  for image in api web backup; do docker tag "prontobadante-$image:local" "prontobadante-$image:$1"; done
}
# Who holds the two ports of nginx.
ports() { sudo -n ss -tanp '( sport = :80 or sport = :443 )' || true; }
finish() {
  code=$?
  [ $code = 0 ] || { dc ps -a; dc logs --no-color --tail 40; ports; }
  dc down --volumes --remove-orphans >/dev/null 2>&1 || true
  rm -rf ../.env "$work"
  docker image rm prontobadante-{api,web,backup}:{1.0.0,1.0.1,1.0.2} >/dev/null 2>&1 || true
  exit $code
}
trap finish EXIT
ok() { echo "ok: $*"; }
fail() { echo "FAILED: $*" >&2; exit 1; }

ports
./pull-images.sh compose.prod.yml backup/Dockerfile ../api/Dockerfile ../web/Dockerfile
[ "${SMOKE_BUILD:-1}" = 0 ] || docker compose -f compose.prod.yml --env-file ../.env build
release 1.0.0
cp ../.env "$ROOT/.env"
ln -s releases/1.0.0 "$ROOT/current" # only for the next command, before the first deployment
ln -s ../../.env "$ROOT/releases/1.0.0/.env"

# In place of the first certbot request.
dc run --rm --no-deps --entrypoint sh certbot -c '
  d=/etc/letsencrypt/live/demo.example.org && mkdir -p "$d"
  openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=demo.example.org \
    -addext subjectAltName=DNS:demo.example.org -keyout "$d/privkey.pem" -out "$d/fullchain.pem"' 2>/dev/null
rm "$ROOT/current"
WAIT=420 ./deploy.sh 1.0.0

site() { curl --noproxy '*' -ksS --max-time 15 --resolve demo.example.org:443:127.0.0.1 "$@"; }
[ "$(site -o /dev/null -w '%{http_code}' https://demo.example.org/)" = 200 ] || fail "home page"
site https://demo.example.org/ | grep -q "dati inventati" || fail "demo notice"
site https://demo.example.org/api/health | grep -q ok || fail "API behind nginx"
ok "site and API over HTTPS"
[ "$(curl --noproxy '*' -sS -o /dev/null -w '%{http_code} %{redirect_url}' -H 'Host: other.example.org' http://127.0.0.1/x)" = \
  "301 https://demo.example.org/x" ] || fail "redirect to HTTPS"
curl --noproxy '*' -ksS --max-time 5 https://127.0.0.1/ >/dev/null 2>&1 && fail "answers without the domain name"
ok "plain HTTP and other names lead nowhere else"

published=$(docker ps --filter label=com.docker.compose.project=pb-smoke --format '{{.Ports}}' |
  tr ',' '\n' | grep -- '->' | grep -v '127.0.0.1:8025->' | sed 's/.*:\([0-9]*\)->.*/\1/' | sort -un | xargs)
[ "$published" = "80 443" ] || fail "published ports: $published"
curl --noproxy '*' -sS --max-time 3 http://127.0.0.1:8000/health >/dev/null 2>&1 && fail "API without the proxy"
ok "only nginx is reachable"

query() { dc exec -T db psql -U pb -d "${2:-prontobadante}" -Atc "$1"; }
site -o /dev/null -H 'X-Forwarded-For: 203.0.113.9' -H 'Content-Type: application/json' \
  -d '{"email":"nobody@example.org","password":"wrong-password"}' https://demo.example.org/api/auth/login
[ "$(query "select count(*) from audit_logs where host(ip) = '203.0.113.9'")" = 0 ] || fail "forged address"
[ "$(query "select count(*) from audit_logs where ip is not null and host(ip) <> '172.30.94.2'")" -gt 0 ] ||
  fail "client address lost"
site -o /dev/null 'https://demo.example.org/richiesta/stato?token=secret-token'
dc logs nginx | grep -q secret-token && fail "token in the logs"
ok "client address kept, no token in the logs"

counts='select (select count(*) from caregivers), (select count(*) from care_requests), (select version_num from alembic_version)'
dc exec -T backup backup.sh
file=$(dc exec -T backup sh -c 'ls /backups/*.dump.age')
dc exec -T backup head -c 21 "$file" | grep -q age-encryption.org || fail "backup not encrypted"
dc run --rm --no-deps -T -v "$work/key.txt:/key.txt:ro" backup restore.sh "$file" /key.txt restored
[ "$(query "$counts")" = "$(query "$counts" restored)" ] || fail "restored data differ"
dc run --rm --no-deps -T -v "$work/key.txt:/key.txt:ro" backup restore.sh "$file" /key.txt 2>/dev/null &&
  fail "restore over existing data"
ok "encrypted backup restored on an empty database: $(query "$counts" restored)"

dc exec -T demo python -m app.synthetic.generate --seed 42 --reset --no-fixtures
[ "$(query "select count(*) from audit_logs where action like 'auth.%'")" = 0 ] || fail "reset kept old data"
ok "demo reset"

release 1.0.1
printf 'FROM prontobadante-api:local\nCMD ["python", "-c", "raise SystemExit(1)"]\n' |
  docker build --quiet --tag prontobadante-api:1.0.1 - >/dev/null
WAIT=45 ./deploy.sh 1.0.1 >"$work/broken.log" 2>&1 && fail "a broken version went online"
grep -q "back to 1.0.0" "$work/broken.log" || { cat "$work/broken.log"; fail "no return to 1.0.0"; }
[ "$(readlink "$ROOT/current")" = releases/1.0.0 ] || fail "wrong current version"
site https://demo.example.org/api/health | grep -q ok || fail "1.0.0 is not back"
ok "a version that does not start is replaced by the previous one"
release 1.0.2
./deploy.sh 1.0.2
[ "$(dc ps api --format '{{.Image}}')" = prontobadante-api:1.0.2 ] || fail "1.0.2 is not running"
[ ! -e "$ROOT/releases/1.0.1" ] || fail "old releases kept"
[ "$(query "$counts")" = "$(query "$counts" restored)" ] || fail "data lost in the update"
ok "update to a good version, data kept"
