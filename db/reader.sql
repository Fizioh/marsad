-- Read-only role used by the Marsad MCP server.
--
-- Run by db/create-reader.sh with two psql variables:
--   reader : role name (MARSAD_READER_USER, default marsad_reader)
--   owner  : the role that owns the marsad schema and runs the loaders (POSTGRES_USER)
-- The password is read from the MARSAD_READER_PASSWORD environment variable (set in .env,
-- never committed), so it does not appear on a command line.
-- Safe to run again: it updates the role instead of failing.
\set ON_ERROR_STOP on
\getenv password MARSAD_READER_PASSWORD

SELECT format('CREATE ROLE %I', :'reader')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'reader')
\gexec

-- Login only: no superuser, no role or database creation, no replication, no RLS bypass.
ALTER ROLE :"reader" WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT
    NOREPLICATION NOBYPASSRLS PASSWORD :'password';

-- Backstops if a client forgets to set them: every transaction is read-only and every
-- statement is cancelled after 5 s. The server sets both again when it connects.
ALTER ROLE :"reader" SET default_transaction_read_only = on;
ALTER ROLE :"reader" SET statement_timeout = '5s';

-- Connect, read the marsad schema, nothing else.
SELECT format('GRANT CONNECT ON DATABASE %I TO %I', current_database(), :'reader')
\gexec
GRANT USAGE ON SCHEMA marsad TO :"reader";
GRANT SELECT ON ALL TABLES IN SCHEMA marsad TO :"reader";
-- Tables the loaders create later (as the owner) are readable too.
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner" IN SCHEMA marsad
    GRANT SELECT ON TABLES TO :"reader";
