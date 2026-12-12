CREATE TABLE IF NOT EXISTS future_projects (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  stage TEXT NOT NULL,
  mw_delta REAL,
  capacity_note TEXT,
  target_year INTEGER,
  corridor TEXT NOT NULL,
  region TEXT NOT NULL,
  lat REAL NOT NULL,
  lon REAL NOT NULL,
  geometry_json TEXT NOT NULL,
  proponent TEXT NOT NULL,
  owners TEXT,
  tickers TEXT,
  source_url TEXT NOT NULL,
  milestone_notes TEXT,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_fp_category ON future_projects (category);
CREATE INDEX IF NOT EXISTS idx_fp_stage ON future_projects (stage);
CREATE INDEX IF NOT EXISTS idx_fp_corridor ON future_projects (corridor);
CREATE INDEX IF NOT EXISTS idx_fp_tickers ON future_projects (tickers);

ALTER TABLE telemetry_daily ADD COLUMN fuel_mix_json TEXT;
