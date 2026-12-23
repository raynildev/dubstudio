CREATE TABLE projects (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL
);
CREATE TABLE media_assets (
    id TEXT PRIMARY KEY, project_id TEXT NOT NULL UNIQUE REFERENCES projects,
    extension TEXT NOT NULL, size INTEGER NOT NULL CHECK(size>0), sha256 TEXT NOT NULL,
    metadata TEXT NOT NULL CHECK(json_valid(metadata)), created_at REAL NOT NULL
);
CREATE TABLE workers (id TEXT PRIMARY KEY, heartbeat REAL NOT NULL, expires REAL NOT NULL);
CREATE TABLE jobs (
    id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects, task_type TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('QUEUED','RUNNING','SUCCEEDED','CANCEL_REQUESTED','CANCELLED','FAILED')),
    progress INTEGER NOT NULL DEFAULT 0 CHECK(progress BETWEEN 0 AND 100), current_step TEXT NOT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL CHECK(max_attempts>0),
    created_at REAL NOT NULL, started_at REAL, updated_at REAL NOT NULL, finished_at REAL,
    error_code TEXT, error_message TEXT, worker_id TEXT, heartbeat REAL, lease_until REAL,
    token TEXT, available_at REAL NOT NULL,
    CHECK((status IN ('RUNNING','CANCEL_REQUESTED')) = (token IS NOT NULL AND lease_until IS NOT NULL))
);
CREATE INDEX ready ON jobs(status,available_at);
CREATE UNIQUE INDEX active_project ON jobs(project_id)
    WHERE status IN ('QUEUED','RUNNING','CANCEL_REQUESTED');
CREATE TABLE job_attempts (
    id TEXT PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs, number INTEGER NOT NULL,
    worker_id TEXT NOT NULL, started_at REAL NOT NULL, ended_at REAL, outcome TEXT,
    UNIQUE(job_id,number)
);
CREATE TABLE job_events (
    id INTEGER PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs, status TEXT NOT NULL,
    step TEXT NOT NULL, created_at REAL NOT NULL, code TEXT
);
CREATE INDEX event_history ON job_events(job_id,id);
CREATE TABLE artifacts (
    id TEXT PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs, role TEXT NOT NULL,
    size INTEGER NOT NULL CHECK(size>0), sha256 TEXT NOT NULL,
    metadata TEXT NOT NULL CHECK(json_valid(metadata)), created_at REAL NOT NULL,
    UNIQUE(job_id,role)
);
CREATE TABLE checkpoints (
    job_id TEXT NOT NULL REFERENCES jobs, step TEXT NOT NULL, status TEXT NOT NULL CHECK(status='SUCCEEDED'),
    fingerprint TEXT NOT NULL, artifact_id TEXT REFERENCES artifacts,
    sha256 TEXT NOT NULL, completed_at REAL NOT NULL, version TEXT NOT NULL,
    PRIMARY KEY(job_id,step)
);
PRAGMA user_version=1;
