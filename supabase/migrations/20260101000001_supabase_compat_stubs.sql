-- 20260101000001_supabase_compat_stubs.sql
-- Dual-mode compatibility layer for local non-admin PostgreSQL 17.4 and Supabase CLI.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE SCHEMA IF NOT EXISTS auth;
CREATE SCHEMA IF NOT EXISTS storage;

-- Create auth.users only if it does not already exist (e.g., local PostgreSQL).
DO $$
BEGIN
  IF to_regclass('auth.users') IS NULL THEN
    CREATE TABLE auth.users (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      email TEXT UNIQUE NOT NULL,
      encrypted_password TEXT,
      email_confirmed_at TIMESTAMPTZ,
      raw_app_meta_data JSONB NOT NULL DEFAULT '{}'::jsonb,
      raw_user_meta_data JSONB NOT NULL DEFAULT '{}'::jsonb,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
  END IF;
END
$$;

-- Create auth.uid() and auth.role() only if missing; safely handle unset or empty JWT claims.
DO $$
BEGIN
  IF to_regprocedure('auth.uid()') IS NULL THEN
    EXECUTE $fn$
      CREATE FUNCTION auth.uid() RETURNS uuid
      LANGUAGE sql
      STABLE
      AS $body$
        SELECT NULLIF(
          COALESCE(NULLIF(current_setting('request.jwt.claims', true), ''), '{}')::jsonb ->> 'sub',
          ''
        )::uuid;
      $body$;
    $fn$;
  END IF;

  IF to_regprocedure('auth.role()') IS NULL THEN
    EXECUTE $fn$
      CREATE FUNCTION auth.role() RETURNS text
      LANGUAGE sql
      STABLE
      AS $body$
        SELECT NULLIF(
          COALESCE(NULLIF(current_setting('request.jwt.claims', true), ''), '{}')::jsonb ->> 'role',
          ''
        );
      $body$;
    $fn$;
  END IF;
END
$$;

-- Create Supabase-compatible roles and least-privilege runtime role if missing.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    CREATE ROLE anon NOLOGIN NOBYPASSRLS;
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    CREATE ROLE authenticated NOLOGIN NOBYPASSRLS;
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
    CREATE ROLE service_role NOLOGIN NOBYPASSRLS;
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'campuscore_app') THEN
    CREATE ROLE campuscore_app
      NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS
      LOGIN PASSWORD 'campuscore_app_dev';
  END IF;
END
$$;

GRANT anon, authenticated, service_role TO campuscore_app;

GRANT USAGE ON SCHEMA public, auth, storage TO anon, authenticated, service_role, campuscore_app;

DO $$
BEGIN
  GRANT EXECUTE ON FUNCTION auth.uid() TO anon, authenticated, service_role, campuscore_app;
  GRANT EXECUTE ON FUNCTION auth.role() TO anon, authenticated, service_role, campuscore_app;
  GRANT SELECT, INSERT, UPDATE, DELETE ON auth.users TO service_role;
EXCEPTION
  WHEN insufficient_privilege THEN
    NULL;
END
$$;
