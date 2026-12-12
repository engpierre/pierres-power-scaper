ALTER TABLE plants ADD COLUMN unit_count INTEGER NOT NULL DEFAULT 1;
ALTER TABLE plants ADD COLUMN owners TEXT;
ALTER TABLE plants ADD COLUMN tickers TEXT;
ALTER TABLE plants ADD COLUMN notes TEXT;
ALTER TABLE plants ADD COLUMN source TEXT DEFAULT 'gem_snapshot';
ALTER TABLE plants ADD COLUMN updated_at TEXT;

CREATE INDEX IF NOT EXISTS idx_plants_tickers ON plants (tickers);

CREATE TABLE IF NOT EXISTS transmission_lines (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  voltage_kv REAL,
  volt_class TEXT,
  is_hvdc INTEGER NOT NULL DEFAULT 0,
  line_type TEXT,
  capacity_mw REAL,
  operator TEXT,
  owners TEXT,
  tickers TEXT,
  status TEXT NOT NULL DEFAULT 'Operational',
  description TEXT,
  geometry_json TEXT NOT NULL,
  properties_json TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'na_grid_enrichment',
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tx_voltage ON transmission_lines (voltage_kv);
CREATE INDEX IF NOT EXISTS idx_tx_operator ON transmission_lines (operator);
CREATE INDEX IF NOT EXISTS idx_tx_status ON transmission_lines (status);

CREATE TABLE IF NOT EXISTS substations (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  voltage_kv REAL,
  volt_class TEXT,
  operator TEXT,
  owners TEXT,
  tickers TEXT,
  substation_type TEXT,
  circuits INTEGER,
  region TEXT,
  country TEXT,
  lat REAL NOT NULL,
  lon REAL NOT NULL,
  status TEXT NOT NULL DEFAULT 'Operational',
  geometry_json TEXT NOT NULL,
  properties_json TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'na_grid_enrichment',
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_subs_region ON substations (region);
CREATE INDEX IF NOT EXISTS idx_subs_voltage ON substations (voltage_kv);
CREATE INDEX IF NOT EXISTS idx_subs_status ON substations (status);

CREATE TABLE IF NOT EXISTS datacenters (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  operator TEXT,
  owners TEXT,
  tickers TEXT,
  capacity_mw REAL,
  metro TEXT,
  region TEXT,
  country TEXT,
  dc_type TEXT,
  lat REAL NOT NULL,
  lon REAL NOT NULL,
  status TEXT NOT NULL DEFAULT 'Operational',
  geometry_json TEXT NOT NULL,
  properties_json TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'na_grid_enrichment',
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_dc_region ON datacenters (region);
CREATE INDEX IF NOT EXISTS idx_dc_operator ON datacenters (operator);
CREATE INDEX IF NOT EXISTS idx_dc_status ON datacenters (status);

CREATE TABLE IF NOT EXISTS gas_infrastructure (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  system TEXT NOT NULL,
  asset_kind TEXT NOT NULL,
  operator TEXT,
  owners TEXT,
  tickers TEXT,
  commodity TEXT DEFAULT 'Natural Gas',
  capacity TEXT,
  length_km REAL,
  region TEXT,
  status TEXT NOT NULL DEFAULT 'Operational',
  stroke TEXT,
  stroke_width REAL,
  description TEXT,
  geometry_json TEXT NOT NULL,
  properties_json TEXT NOT NULL,
  source TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_gas_system ON gas_infrastructure (system);
CREATE INDEX IF NOT EXISTS idx_gas_kind ON gas_infrastructure (asset_kind);
CREATE INDEX IF NOT EXISTS idx_gas_tickers ON gas_infrastructure (tickers);
CREATE INDEX IF NOT EXISTS idx_gas_status ON gas_infrastructure (status);
