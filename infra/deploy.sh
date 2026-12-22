#!/usr/bin/env bash
# Runs on the server: deploy.sh VERSION. Starts that version and, if it does not answer, puts the
# previous one back. Called by the Release workflow, or by hand to return to a version still here.
#   ~/prontobadante/.env                      settings, shared by every version
#   ~/prontobadante/releases/VERSION/infra    this folder, one copy per version
#   ~/prontobadante/current                   link to the version that works
set -euo pipefail
version=${1:?usage: deploy.sh VERSION}
[[ $version =~ ^[0-9A-Za-z._-]+$ ]] || { echo "bad version" >&2; exit 2; }
cd "${ROOT:-$HOME/prontobadante}"
export IMAGE_PREFIX=${IMAGE_PREFIX:-ghcr.io/vins126/prontobadante}
exec 9>.deploy.lock
flock --nonblock 9 || { echo "another deployment is running" >&2; exit 1; }

dc() {
  local v=$1
  shift
  VERSION=$v docker compose -f "releases/$v/infra/compose.prod.yml" --env-file .env "$@"
}
domain=$(sed -n 's/^DOMAIN=//p' .env)
answers() {
  local path
  for path in /api/health /; do
    curl --noproxy '*' -fsS ${CHECK_INSECURE:+--insecure} --max-time 10 --retry 5 --retry-delay 2 \
      --retry-all-errors --resolve "$domain:443:127.0.0.1" -o /dev/null "https://$domain$path" || return 1
  done
}

previous=$(basename "$(readlink current || true)")
ln -sfn ../../.env "releases/$version/.env"
[ "${PULL:-1}" = 0 ] || dc "$version" pull --quiet
# No copy, no deployment: the new version may change the database.
[ -z "$previous" ] || dc "$previous" exec -T backup backup.sh

if dc "$version" up --detach --no-build --wait --wait-timeout "${WAIT:-300}" --remove-orphans && answers; then
  ln -sfn "releases/$version" current
  echo "deploy: $version is online"
  for old in releases/*/; do # keep this one and the previous one
    old=$(basename "$old")
    [ "$old" = "$version" ] || [ "$old" = "$previous" ] && continue
    docker image rm "$IMAGE_PREFIX"-{api,web,backup,photon}:"$old" >/dev/null 2>&1 || true
    rm -rf "releases/${old:?}"
  done
  exit 0
fi

echo "deploy: $version does not work" >&2
dc "$version" logs --no-color --tail 50 migrate api worker web >&2 || true
[ -n "$previous" ] && [ "$previous" != "$version" ] || { echo "deploy: nothing to go back to" >&2; exit 1; }
# Without `migrate`: the old code does not know the new migrations and would stop there. They only
# add things, so the old version runs on the new tables. If one does not: infra/README.md, Restore.
services=$(dc "$previous" config --services | grep -vx migrate)
# shellcheck disable=SC2086 # one word per service
dc "$previous" up --detach --no-build --no-deps --wait --wait-timeout "${WAIT:-300}" $services && answers ||
  { echo "deploy: $previous does not answer either, look at the server NOW" >&2; exit 3; }
echo "deploy: back to $previous" >&2
exit 1
