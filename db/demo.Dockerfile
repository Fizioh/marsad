# PostGIS with the demonstration area already loaded: GEBCO bathymetry and Marine Regions
# zones over lon 54 to 60 E, lat 22 to 27 N. Built by the Live data check workflow from a
# fresh load, and published as ghcr.io/fizioh/marsad-db:demo.
#
#   docker compose -f docker-compose.yml -f docker-compose.demo.yml up -d --wait
#
# The data is restored when the container starts on an empty volume (a few seconds), so no
# download or loader run is needed. Passwords still come from the environment (.env).
FROM postgis/postgis:17-3.5

LABEL org.opencontainers.image.title="marsad-db" \
      org.opencontainers.image.description="PostGIS with Marsad's demonstration data (GEBCO_2026, Marine Regions)" \
      org.opencontainers.image.source="https://github.com/Fizioh/marsad" \
      org.opencontainers.image.licenses="Apache-2.0"

COPY db/init.sql /docker-entrypoint-initdb.d/20_marsad.sql
COPY db/restore-demo-data.sh /docker-entrypoint-initdb.d/25_marsad_demo_data.sh
COPY db/create-reader.sh /docker-entrypoint-initdb.d/30_marsad_reader.sh
COPY db/reader.sql /opt/marsad/reader.sql
COPY build/demo-data.dump /opt/marsad/demo-data.dump
