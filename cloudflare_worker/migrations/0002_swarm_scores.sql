CREATE TABLE IF NOT EXISTS swarm_scores (
  corridor_id TEXT PRIMARY KEY,
  corridor_name TEXT NOT NULL,
  risk_score REAL NOT NULL,
  opportunity_score REAL NOT NULL,
  stance TEXT NOT NULL,
  summary TEXT NOT NULL,
  drivers_json TEXT NOT NULL,
  agent_run_id TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_swarm_scores_risk ON swarm_scores (risk_score DESC);
