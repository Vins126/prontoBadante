#!/usr/bin/env bash
# pull-images.sh FILE...: downloads the public.ecr.aws images named in compose files and Dockerfiles.
# For CI: that registry often refuses anonymous downloads ("Rate exceeded"). It tries three times,
# then takes the same official image from Google's Docker Hub mirror and gives it the usual name.
set -euo pipefail
library=public.ecr.aws/docker/library
images=$(grep -hoE "$library/[a-z]+:[a-z0-9.-]+" "$@" | sort -u)
for image in $images; do
  for wait in ${PULL_WAITS:-10 30} last; do
    if docker pull -q "$image"; then continue 2; fi
    [ "$wait" = last ] || sleep "$wait"
  done
  mirror="mirror.gcr.io/library/${image#"$library/"}"
  echo "$image refused: taking $mirror" >&2
  docker pull -q "$mirror"
  docker tag "$mirror" "$image"
done
