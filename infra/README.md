# infra

Deployment of the public demo on an Oracle Cloud Always Free Ampere A1 VM (arm64, EU region).

- `nginx/` reverse proxy with HTTPS (certbot).
- Production compose, backup (`pg_dump` encrypted to Object Storage), nightly demo reset and
  automatic deploy on release (GHCR + SSH) are tracked in the deploy issue (days 5-10).

## Client IP behind nginx (#32)

The API trusts `X-Forwarded-For` only from the addresses in `FORWARDED_ALLOW_IPS` (uvicorn runs
with `--proxy-headers`). In the production compose:

- give nginx a fixed address on the internal network and set `FORWARDED_ALLOW_IPS` to it;
- do not publish the API port (`ports:`): only nginx is reachable from outside.

Otherwise every family shares the proxy's rate-limit bucket, or a client can forge its IP.
Checked with uvicorn: a forwarded IP from a trusted peer is recorded in `audit_logs.ip`, the
same header from any other peer is ignored.

## Street search (ADR 0007)

`docker compose --profile maps up --build` also starts Photon with the OpenStreetMap streets of
Italy. Without the profile the forms ask only for the municipality.

- The first start downloads the maps (about 600 MB) and imports them. The import took 16 minutes
  on a 4-core x86 machine with a 2 GB heap; until it ends the forms use the municipality.
- Disk: 2.7 GB, up to 5 GB during the import; an update needs room for the old and new maps
  together, about 8 GB. Memory: about 1.1 GB with the default 1 GB heap (`PHOTON_MEMORY`).
- Monthly update: `docker compose --profile maps run --rm photon update && docker compose
  --profile maps restart photon`. The maps in use are replaced only if the import succeeds.
- In production do not publish port 2322: only the API may call Photon.
- Browsers share the position only over HTTPS (or on `localhost`).
