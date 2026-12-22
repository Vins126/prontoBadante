# Photon street search with OpenStreetMap data for Italy (ADR 0007). Multi-arch: Java only.
FROM public.ecr.aws/docker/library/eclipse-temurin:21-jre
RUN apt-get update && apt-get install -y --no-install-recommends curl zstd \
    && rm -rf /var/lib/apt/lists/*
ADD --checksum=sha256:a89707c0045e4807b2a1180e132e68e108d998709f48b6c94b98a6e281f571a5 --chmod=444 \
    https://github.com/komoot/photon/releases/download/1.3.0/photon-1.3.0.jar /photon/photon.jar
COPY --chmod=555 entrypoint.sh /photon/entrypoint.sh
RUN useradd --create-home --uid 10001 photon && mkdir /data && chown photon /data
USER photon
VOLUME /data
EXPOSE 2322
# The first start downloads and imports the maps: allow it an hour.
HEALTHCHECK --interval=30s --timeout=5s --start-period=60m \
    CMD curl -fsS http://localhost:2322/status || exit 1
ENTRYPOINT ["/photon/entrypoint.sh"]
CMD ["serve"]
