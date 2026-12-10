CREATE TABLE IF NOT EXISTS plants (
  id TEXT PRIMARY KEY,
  name TEXT,
  fuel TEXT,
  mw REAL,
  status TEXT,
  operator TEXT,
  region TEXT,
  lat REAL,
  lon REAL,
  corridor TEXT
);

CREATE TABLE IF NOT EXISTS grid_layers (
  key TEXT PRIMARY KEY,
  payload_json TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS telemetry_daily (
  obs_date TEXT PRIMARY KEY,
  ontario_demand_mw REAL,
  peak_demand_mw REAL,
  interties_json TEXT NOT NULL,
  raw_summary_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS daily_briefs (
  brief_date TEXT PRIMARY KEY,
  model_id TEXT,
  payload_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ingest_runs (
  run_id TEXT PRIMARY KEY,
  started_at TEXT NOT NULL,
  duration_ms INTEGER NOT NULL,
  feeds_ok_json TEXT NOT NULL,
  feeds_failed_json TEXT NOT NULL,
  ai_status TEXT
);

CREATE INDEX IF NOT EXISTS idx_plants_fuel ON plants (fuel);
CREATE INDEX IF NOT EXISTS idx_plants_region ON plants (region);
CREATE INDEX IF NOT EXISTS idx_ingest_runs_started ON ingest_runs (started_at DESC);
