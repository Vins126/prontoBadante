# Test switchboard for the phone line (ADR 0011): two test phones, no public number.
# Asterisk is GPL-2.0 and runs as its own service. Before 22.x AudioSocket does not pass the keys.
FROM public.ecr.aws/docker/library/ubuntu:26.04
RUN apt-get update \
  && apt-get install -y --no-install-recommends asterisk asterisk-modules \
  && rm -rf /var/lib/apt/lists/*
COPY --chown=asterisk:asterisk *.conf /etc/asterisk/
COPY start.sh /usr/local/bin/start-switchboard
RUN install -d -o asterisk -g asterisk /run/asterisk && chown asterisk:asterisk /etc/asterisk
USER asterisk
CMD ["sh", "/usr/local/bin/start-switchboard"]
