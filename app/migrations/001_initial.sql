CREATE SEQUENCE IF NOT EXISTS hecs_case_number_seq;

CREATE TABLE IF NOT EXISTS hecs_schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS hecs_users (
    id UUID PRIMARY KEY,
    username VARCHAR(64) NOT NULL UNIQUE,
    display_name VARCHAR(120) NOT NULL,
    email VARCHAR(254),
    password_hash TEXT NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('admin', 'investigator', 'reviewer', 'viewer')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
    failed_login_attempts INTEGER NOT NULL DEFAULT 0 CHECK (failed_login_attempts >= 0),
    locked_until TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS hecs_sessions (
    token_hash CHAR(64) PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES hecs_users(id) ON DELETE CASCADE,
    csrf_token CHAR(43) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS hecs_sessions_user_idx ON hecs_sessions(user_id);
CREATE INDEX IF NOT EXISTS hecs_sessions_expiry_idx ON hecs_sessions(expires_at);

CREATE TABLE IF NOT EXISTS hecs_investigation_cases (
    id UUID PRIMARY KEY,
    case_number VARCHAR(32) NOT NULL UNIQUE,
    title VARCHAR(160) NOT NULL,
    incident_type VARCHAR(48) NOT NULL,
    priority VARCHAR(16) NOT NULL CHECK (priority IN ('low', 'normal', 'high', 'critical')),
    status VARCHAR(20) NOT NULL CHECK (status IN ('open', 'in_progress', 'under_review', 'closed')),
    summary TEXT NOT NULL DEFAULT '',
    location_code VARCHAR(100),
    incident_at TIMESTAMPTZ,
    tags TEXT[] NOT NULL DEFAULT '{}',
    review_note TEXT NOT NULL DEFAULT '',
    created_by UUID NOT NULL REFERENCES hecs_users(id) ON DELETE RESTRICT,
    assigned_to UUID REFERENCES hecs_users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    closed_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS hecs_cases_updated_idx ON hecs_investigation_cases(updated_at DESC);
CREATE INDEX IF NOT EXISTS hecs_cases_creator_idx ON hecs_investigation_cases(created_by);
CREATE INDEX IF NOT EXISTS hecs_cases_assignee_idx ON hecs_investigation_cases(assigned_to);
CREATE INDEX IF NOT EXISTS hecs_cases_status_idx ON hecs_investigation_cases(status);

CREATE TABLE IF NOT EXISTS hecs_case_events (
    id BIGSERIAL PRIMARY KEY,
    case_id UUID NOT NULL REFERENCES hecs_investigation_cases(id) ON DELETE CASCADE,
    actor_id UUID NOT NULL REFERENCES hecs_users(id) ON DELETE RESTRICT,
    event_type VARCHAR(40) NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS hecs_case_events_case_idx ON hecs_case_events(case_id, created_at DESC);

CREATE TABLE IF NOT EXISTS hecs_simulation_runs (
    id UUID PRIMARY KEY,
    case_id UUID NOT NULL REFERENCES hecs_investigation_cases(id) ON DELETE CASCADE,
    created_by UUID NOT NULL REFERENCES hecs_users(id) ON DELETE RESTRICT,
    scenario JSONB NOT NULL,
    result JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS hecs_simulation_runs_case_idx ON hecs_simulation_runs(case_id, created_at DESC);


-- Case-event history is append-only through normal database operations.
CREATE OR REPLACE FUNCTION hecs_reject_case_event_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'Investigation case events are append-only';
END;
$$;

DROP TRIGGER IF EXISTS hecs_case_events_immutable ON hecs_case_events;
CREATE TRIGGER hecs_case_events_immutable
BEFORE UPDATE OR DELETE ON hecs_case_events
FOR EACH ROW EXECUTE FUNCTION hecs_reject_case_event_mutation();
