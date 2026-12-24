# infra

Production on one small server: the public demo is meant for an Oracle Cloud Always Free Ampere A1
VM (arm64, EU region). Any x86 or arm64 Linux with Docker and Compose works.

| File | What |
|---|---|
| `compose.prod.yml` | nginx, certbot, database, API, worker, web, backups. `demo`, `maps`, `documents` and `monitor` are optional profiles |
| `env.prod.example` | the settings, to copy to `.env` on the server |
| `nginx/` | HTTPS and the only public door. The access log has no query string: email links carry a token there |
| `backup/`, `nightly.sh` | daily encrypted copy, restore, nightly jobs |
| `deploy.sh` | puts a version online and goes back to the previous one if it does not answer |
| `smoke-test.sh` | starts all of this with a self-signed certificate and checks it (CI: `infra.yml`, on arm64) |

## First start on a clean server

1. Point the DNS name to the server. Open ports 80 and 443 in the cloud network rules **and** in the
   firewall of the machine (Oracle images block them with iptables). Nothing else but SSH.
2. Install Docker with the Compose plugin, then `git clone` this repository.
3. **On your computer**, not on the server: `age-keygen -o prontobadante-backup.key`. Keep that file
   in a password manager: without it no backup can be read. The server gets only the `age1...` line.
4. On the server: `cp infra/env.prod.example .env && chmod 600 .env`, then fill it in.
5. Ask for the first certificate, while port 80 is free:

   ```bash
   alias pb='docker compose -f infra/compose.prod.yml --env-file .env'
   pb run --rm --no-deps -p 80:80 --entrypoint certbot certbot \
     certonly --standalone --non-interactive --agree-tos -d YOUR.DOMAIN -m YOUR@EMAIL
   ```

6. `pb up --build --detach --wait`. Later starts and updates are this command too, after `git pull`.
   certbot renews the certificate by itself.

The demo staff accounts are the ones in `AGENTS.md`, with `DEMO_PASSWORD`. **Sign in as soon as the
demo starts, and again after each night**: the reset wipes the 2FA too, and whoever has the
password sets it up first. Keep that password private.

Emails of the demo stay in Mailpit, which only the server can open:
`ssh -L 8025:localhost:8025 SERVER`, then <http://localhost:8025>.

## Backups

Every day at 01:30 UTC: `pg_dump`, encrypted with the public key, 14 copies kept (`BACKUP_KEEP_DAYS`).
A failed copy never deletes the old ones. The container becomes `unhealthy` after 26 hours without one.

- One now: `pb exec backup backup.sh`
- A copy outside the server: set `BACKUP_UPLOAD_URL` to a write-only address, such as a
  pre-authenticated request on OCI Object Storage, and give the bucket the same expiry of 14 days.
  Without it, losing the server loses the backups too.
- Data erased from the application stays in the encrypted copies until they expire.

Restore, always into an empty database. Tables already there are never overwritten:

```bash
scp prontobadante-backup.key SERVER:/dev/shm/key && ssh SERVER chmod 644 /dev/shm/key # memory, not disk
pb exec backup ls /backups
pb run --rm --no-deps -v /dev/shm/key:/key:ro backup restore.sh /backups/FILE /key restored
pb stop api worker demo
pb exec db psql -U pb -d postgres -c 'alter database prontobadante rename to before_restore' \
  -c 'alter database restored rename to prontobadante'
pb up --detach --wait && rm /dev/shm/key
```

Drop `before_restore` only after checking the result.
A restored copy also brings back people erased after it was made: the nightly job erases again what is
too old, but the erasures asked by a person (`privacy.*_erased` in the audit log of `before_restore`)
have to be repeated by hand, before dropping it.

## Automatic releases

`release.yml` does nothing until it is switched on. Then every merge into `main` updates a release
pull request (version and `CHANGELOG.md`, from the commit titles). Merging that one publishes the
arm64 images on GHCR and runs `deploy.sh` on the server.

1. GitHub, Settings > Actions > General: allow Actions to create pull requests. Then Settings >
   Secrets and variables > Actions > Variables: `RELEASES` = `on`.
2. On the server, as a user in the `docker` group: put `.env` in `~/prontobadante/` instead of a
   clone, and ask for the first certificate from a temporary clone (first start, step 5).
3. Make an SSH key for this use only. The public half goes in `~/.ssh/authorized_keys` of that user.
4. GitHub, Settings > Environments > `production`: secrets `DEPLOY_SSH_KEY` and
   `DEPLOY_KNOWN_HOSTS` (from `ssh-keyscan`, compared with the server's own keys).
   Repository variables: `DEPLOY_HOST`, `DEPLOY_USER`.

Whoever can merge into `main` can then change the server: the `docker` group equals root.

`deploy.sh` makes a backup, starts the new version and asks nginx for the home page and
`/api/health`. If they do not answer it starts the previous version, and the workflow fails. The
database is not taken back: migrations only add things, so the old version keeps working. If one
does not, restore the backup made just before. To go back by hand, on the server:
`PULL=0 prontobadante/releases/VERSION/infra/deploy.sh VERSION` (the last two versions are kept).
A migration that breaks the old version must be released in two steps.

The pull request made by the workflow does not start the CI by itself (a GitHub rule): close and
reopen it, or push to it, before merging.

## Alerts

`monitor` in `COMPOSE_PROFILES` starts Uptime Kuma. `ssh -L 3001:localhost:3001 SERVER`, open
<http://localhost:3001>, make the account, add a notification (email, Telegram...) and:

| Monitor | Type | Address |
|---|---|---|
| Site | HTTP | `https://YOUR.DOMAIN/`, with the certificate expiry notice |
| API and database | HTTP | `http://api:8000/health` |
| Worker | Push, every 180 seconds | put its address in `WORKER_HEARTBEAT_URL`, as `http://kuma:3001/api/push/TOKEN`, then start again |

The worker calls that address every minute from its main loop: when it stops or hangs, Kuma alerts.
Kuma lives on the same server, so nobody alerts when the whole server is down: for that add a free
external check of the home page.

## Client IP behind nginx (#32)

nginx has a fixed address on the internal network and `FORWARDED_ALLOW_IPS` is that address only.
It replaces `X-Forwarded-For`, so a client cannot choose the address used for rate limits and audit.
The API port is not published. The smoke test checks all three.

## Files of the qualifications (ADR 0010)

Off until both are set in `.env`: the `documents` profile, which starts ClamAV, and
`DOCUMENT_SCANNER=clamav:3310`. It needs about 1.5 GB of memory, and downloads new signatures by itself.
While it starts or is stopped the upload answers "try later": no file is kept unchecked. Never publish
port 3310: clamd has no password.

## Phone line, for tests only (ADR 0011)

No real number: that needs a provider, a budget and the DPIA first. It is not in `compose.prod.yml`.

**From the browser.** Set `PHONE_DEMO_URL=ws://localhost:8090` in `.env`, then
`docker compose --profile phone up --build`. The home page has a link to `/telefonata`: the assistant
"calls", and you talk through the microphone. Browsers give it only to `localhost` or HTTPS pages.
The first build takes some minutes and about 4 GB of disk.

**From a test switchboard.** Set `PHONE_TEST_PASSWORD` (12 characters or more) and add
`--profile switchboard`. In a softphone on the same computer: user `prova`, that password, server
`127.0.0.1`, UDP, and call `100`. A second softphone as `operatore` takes the calls passed to a
person, in the hours of `PHONE_PERSON_HOURS`.

Either way the answers are in the operator's area, as a draft or a request to be called back.

| Service | What | License |
|---|---|---|
| `switchboard` | Asterisk 22: the phones, the keys, the passage to a person | GPL-2.0 |
| `phone` | our program: `api/app/phone/line.py`, with faster-whisper | Apache-2.0, MIT |
| `voice` | Piper: says what no person recorded | GPL-3.0 |

Never publish ports 9092, 4573 and 5000: those services trust whoever calls them. Port 8090 accepts
only pages of `WEB_BASE_URL`, but anyone who opens one can call: it is for this computer only.

To record the questions with a real voice, make one WAV file for each fixed sentence, named as its
clip (`fixed_sentences()` in `questionnaire.py`), and set `PHONE_CLIPS_DIR`.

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
