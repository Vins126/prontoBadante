# infra

Deployment of the public demo on an Oracle Cloud Always Free Ampere A1 VM (arm64, EU region).

- `nginx/` reverse proxy with HTTPS (certbot).
- Production compose, backup (`pg_dump` encrypted to Object Storage), nightly demo reset and
  automatic deploy on release (GHCR + SSH) are tracked in the deploy issue (days 5-10).
