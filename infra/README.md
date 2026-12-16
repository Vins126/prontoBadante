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
