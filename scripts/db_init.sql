-- Least-privilege PostgreSQL role initialization for LexShield (LEX-010)
-- Executed on fresh database initialization via docker-entrypoint-initdb.d.
-- Note: Do NOT commit real passwords. Set LEXSHIELD_APP_PASSWORD via container environment.

\getenv app_password LEXSHIELD_APP_PASSWORD

SELECT format(
    'CREATE ROLE lexshield_app LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT',
    :'app_password'
)
WHERE NOT EXISTS (
    SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'lexshield_app'
) \gexec

GRANT CONNECT ON DATABASE lexshield TO lexshield_app;
GRANT USAGE ON SCHEMA public TO lexshield_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO lexshield_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO lexshield_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO lexshield_app;
-- Note: Alembic DDL migrations run under lexshield_admin, NOT lexshield_app.
