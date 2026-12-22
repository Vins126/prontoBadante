# Same major version as the database: pg_dump must not be older than the server.
FROM public.ecr.aws/docker/library/postgres:16-alpine
RUN apk add --no-cache age curl && mkdir /backups && chown postgres /backups
COPY --chmod=555 nightly.sh backup/backup.sh backup/restore.sh /usr/local/bin/
USER postgres
VOLUME /backups
# 26 hours without a new file, or since the start when there is none yet, is a failure.
HEALTHCHECK --interval=10m --start-period=1m --start-interval=2s --retries=1 \
    CMD find /tmp/started /backups -type f -mmin -1560 | grep -v partial | grep -q .
ENTRYPOINT []
CMD ["sh", "-c", "touch /tmp/started && exec nightly.sh \"${BACKUP_AT:-01:30}\" backup.sh"]
