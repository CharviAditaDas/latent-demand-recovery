-- 002_app_role: least-privilege application role for Streamlit (contains no secrets).
-- The role is created with SQL so it is NOT a member of neon_superuser. Its login password is set
-- separately and locally by scripts/create_app_role.py and is never stored in the repository.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ldr_app') THEN
        CREATE ROLE ldr_app NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    END IF;
END
$$;

GRANT CONNECT ON DATABASE ldr TO ldr_app;
GRANT USAGE ON SCHEMA public TO ldr_app;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO ldr_app;
GRANT INSERT, UPDATE ON users, manager_decisions, decision_history TO ldr_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO ldr_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO ldr_app;

INSERT INTO schema_migrations (version) VALUES ('002_app_role') ON CONFLICT DO NOTHING;
