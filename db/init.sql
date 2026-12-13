-- Marsad database initialisation.
-- Runs once, when the PostGIS container starts on an empty volume.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_raster;

-- All Marsad tables live in their own schema.
CREATE SCHEMA IF NOT EXISTS marsad;
COMMENT ON SCHEMA marsad IS 'Marsad: bathymetry, maritime zones and satellite data';
