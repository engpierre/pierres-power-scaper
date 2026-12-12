# Pierre's Power Scraper — Progress Log

- **Live Deployment:** https://pierrepowerscraper.ca (`power-scraper-worker`, `pierre-power-scraper.pages.dev` retired)
- **Repository:** https://github.com/engpierre/pierres-power-scaper

## Completed Milestones

### Pass 1 — Visual Hierarchy, Security, Responsive Layout & WCAG 2.2 AA
- **Build-Time SHA-256 PIN Gate:** Reads `POWER_SCRAPER_PIN` from gitignored `.env` via `_read_pin_from_env()` into `PIN_SHA256`, verifies via Web Crypto `sha256Hex`, supports paste-friendly PIN input, and eliminates plaintext PINs from both `build_cloudflare.py` and `cloudflare_deploy/index.html`.
- **Distinct Semantic Layer Palette & Collapsible Legend:**
  - Gas Plants: orange (`#f97316`) reserved exclusively for Gas
  - HV Lines: blue-to-ice voltage ramp (`#bae6fd` / `#38bdf8` / `#60a5fa` / `#818cf8` / `#94a3b8`)
  - HVDC Interconnectors: magenta dashed (`#e879f9`)
  - Pipelines / Enbridge: emerald dashed (`#10b981`)
  - Collapsible bottom-right `#map-legend`
- **Map Readability & Marker Hierarchy:** Added Leaflet `labelsPane` (`zIndex: 650`, `pointerEvents: 'none'`) above markers so city/country labels stay legible, sorted plants by descending MW draw order, and applied capped `sqrt(MW)` radius scaling (`3.5–11.5px`).
- **Sidebar Typography & Empty State Clarity:** Enforced `>= 11px` legible typography, 3-column `.volt-pills` and `.mw-presets` grids, and muted dashed `0 · none` treatment for zero-count fuel chips (`Wind`, `Solar`).
- **Scrollable Bottom Corridor Dock & MacBook Responsive Mode:** Added `‹`/`›` scroll controls, `flex-shrink: 0` `.pierre-pill` sizing, pinned utility buttons (`↺ Reset`, `📥 Export`, `🔒 Lock`, `LIVE`), and automatic drawer + legend collapse at `<= 1280px` viewport widths.
- **WCAG 2.2 Level AA Compliance:** Added `<main>`, `<h1>`, skip link, single-click non-drag map pan buttons, explicit `<label>` associations (`#drawer-search`, `#mw-slider`, etc.), native `<button type="button">` toggles with `aria-pressed`, `>= 24×24px` interactive targets (including Leaflet attribution links), `:focus-visible` outlines, `prefers-reduced-motion` support, `@media (forced-colors: active)`, and `#live-announcer`.

### Pass 2 — Fuel-Donut Clustering, Accessible 3-Tab Sidebar & Corridor Spotlight
- **Low-Zoom Fuel-Donut Clustering:** Pure-JS `64px` grid clustering for `zoom < 7` (`#sw-cluster`, `34–46px` interactive SVG badges showing proportional fuel mix & plant counts, MW/GW hover tooltip, and click `fitBounds` zoom-in).
- **Accessible 3-Tab Drawer (`Layers` · `Filters` · `Regions`):** Built with `focusgroup="tablist nomemory"`, `aria-selected`, roving `tabindex` + `focusgroupstart`, `hidden="until-found"` + `beforematch`, live `#region-summary`, and `<label>`-linked `#region-search`.
- **Corridor Hover/Focus Spotlight:** Added `applyCorridorSpotlight` / `clearCorridorSpotlight` to dim out-of-corridor map features when hovering or focusing `.pierre-pill` corridor selectors.
- **Default Satellite Hybrid Basemap:** Set **Satellite Hybrid** (`World_Imagery` + `World_Boundaries_and_Places` on `labelsPane`) as the default basemap on initial open.
- **Verification & Live Deployment:** Audited via headless Chromium across `1920×1080` and `1280×800` viewports (`0` unlabeled controls across all 3 tabs, `0` targets `< 24×24px`, `0` dock pill overlap, `0` console/page errors) and deployed live to Cloudflare Pages (`https://dd2edfba.pierre-power-scraper.pages.dev` / `https://pierrepowerscraper.ca`).

### Pass 3 — Native Cloudflare Worker Backend, Server PIN Auth, Official Site Links, Swarm API & 16:9 Walkthrough
- **Worker & D1 Database (`cloudflare_worker/`):** Provisioned D1 `power-scraper-db` and deployed `power-scraper-worker` (`https://power-scraper-worker.engpierre.workers.dev`) with compacted schema (`plants`: `1,876` rows, `enrichment`: `190` HV lines / `43` substations / `30` datacenters, `enbridge`: `14` corridors).
- **Daily IESO Telemetry & Workers AI Brief:** Added `15 11 * * *` cron fetching `PUB_Demand.csv` and `PUB_IntertieScheduleFlow.xml` (`14` intertie zones), paired with `@cf/zai-org/glm-4.7-flash` Daily Grid Brief + 72h D1 fallback.
- **Workers Static Assets & Server-Side PIN Auth:** Decoupled `cloudflare_worker/public/index.html` (`367.5 KB`, zero baked datasets or PIN hashes) behind `ps_session` HMAC-SHA256 cookie auth (`POST /api/auth`, `POST /api/logout`, protected `GET /api/snapshot`, public `GET /api/health`), Live IESO + Daily Grid Brief card, and 4-button popup bar (`Satellite`, `Street View`, `Official Site` 3-tier operator waterfall, `OSM`) across plants, substations, datacenters, and Enbridge corridors.
- **Swarm Ingest API (`0002_swarm_scores.sql`):** Added Bearer-protected `POST /api/admin/ingest`, `GET /api/snapshot` `swarm_scores` array, `GET /api/health` `swarm_scores_count`, and local push helper `cloudflare_worker/scripts/push_swarm_scores.py`.
- **16:9 Team Walkthrough Pipeline (`video_studio/team_walkthrough/`):** Added `render_walkthrough.py` (2x High-DPI Playwright captures, sequential `cuda:1` voice-clone TTS + MuseTalk speech-gated `170x170` upper-right avatar, lower-third subtitles, 1080p FFmpeg export) and `send_walkthrough_email.py`.

### Step 1 — Domain Cutover & Edge Auth Hardening (2026-12-11)
- **Custom Domain Cutover (`wrangler.jsonc`):** Detached `pierrepowerscraper.ca` and `www.pierrepowerscraper.ca` from legacy Pages, deleted legacy CNAME DNS records, attached both as `custom_domain: true` routes on `power-scraper-worker` (deployed version `080cc419-5679-4d86-8306-052902c070e4`), and added a Cloudflare Single Redirect rule (`301`) from `www.pierrepowerscraper.ca` to `https://pierrepowerscraper.ca`.
- **Legacy Pages Retirement & Local Archival:** Deleted the `pierre-power-scraper` Cloudflare Pages project (`pierre-power-scraper.pages.dev` no longer resolves) and moved `build_cloudflare.py` + `cloudflare_deploy/` to `archive/legacy_pages_deploy/`.
- **Brute-Force Rate Limiting (`src/auth.js`, `src/index.js`, `wrangler.jsonc`, Cloudflare WAF):** Added `AUTH_RATE_LIMITER` Workers Rate Limiting binding (`5 requests / 60s` per client IP via `CF-Connecting-IP`) checked before PIN hashing on `POST /api/auth`, paired with a zone `http_ratelimit` WAF rule (`5 requests / 10s` per `cf.colo.id + ip.src`, `10s` mitigation timeout).
- **Live Verification Results:**
  - `GET https://pierrepowerscraper.ca/api/health` -> HTTP `200` (`ok: true`, `status: "healthy"`, `plants_count: 1876`, `swarm_scores_count: 1`, `feeds_ok_count: 2`, `ai_status: "ok"`).
  - `GET https://www.pierrepowerscraper.ca/` -> HTTP `301` -> `https://pierrepowerscraper.ca/`.
  - `GET https://pierrepowerscraper.ca/` -> HTTP `200` (`379,901` bytes zero-data HUD shell; `PIN_SHA256`, `na_grid_enrichment`, and inline facility JSON absent).
  - `GET https://pierre-power-scraper.pages.dev/` -> unreachable (`getaddrinfo failed`, legacy static bundle retired).
  - `POST https://pierrepowerscraper.ca/api/auth` (7 sequential bad-PIN attempts) -> attempts 1–5 HTTP `401`, attempts 6–7 HTTP `429` (`Retry-After: 10`), zero `ps_session` cookies issued.

### Step 2 — Multi-Unit Capacity Fix, Equity Tickers & Upstream Gas D1 Schema (2026-12-11)
- **D1 Schema Normalization (`migrations/0003_normalized_assets_and_gas.sql`):**
  - Extended `plants` with `unit_count`, `owners`, `tickers` (indexed), `notes`, `source`, and `updated_at`.
  - Unpacked legacy `grid_layers` JSON blobs into 4 indexed tables (`transmission_lines`, `substations`, `datacenters`, `gas_infrastructure`), each carrying `owners`, `tickers`, `status`, `source`, and `updated_at` for delta updates, and cleared `grid_layers` (`0` rows).
- **Multi-Unit Consolidation & Equity Ownership (`scripts/seed_d1.py`):**
  - Deduplicated `1,876` raw generator records and aggregated co-located unit clusters (`<= 5 km`) into **`1,837` generation stations** (`346.0 GW` total). `159` stations (`67,806.4 MW`), `55` HV lines, `17` substations, `19` datacenters, and all `30` gas rows carry normalized `owners` and public `tickers` independent of `operator`.
  - **Ontario Station Audit (Remote D1 — Post Micro-Patch):**
    - `Bruce nuclear power plant`: **`6,550 MW`**, `unit_count = 8`, `status = "operating"`, `owners = "TC Energy (~48.4%), OMERS (~48.4%), Power Workers' Union & Society of United Professionals (~3.2%)"`, `tickers = "TRP.TO,TRP"`, noting Units 3 & 4 under active Major Component Replacement refurbishment.
    - `Darlington nuclear power plant`: **`3,736 MW`**, `unit_count = 4`, `status = "operating"`.
    - `Pickering nuclear power plant`: **`2,064 MW`**, `unit_count = 4`, `status = "refurbishment"`, `notes = "Pickering A (Units 1-4) permanently retired in safe storage; Pickering B (Units 5-8, 2,064 MW) offline entering refurbishment"`.
    - `Lennox generating station`: **`2,100 MW`**, `unit_count = 4`; `Sir Adam Beck 2` (`1,499 MW`), `Sir Adam Beck 1` (`446 MW`), `Sir Adam Beck Pump` (`174 MW`), `St. Clair Energy Centre` (`584 MW`, `2` units), `Greenfield Energy Centre` (`1,038 MW`, `8031.T`), `Goreway` (`915 MW`, `CPX.TO`).
    - **Retired-Unit Filter (`seed_d1.py`):** Excludes retired/decommissioned/cancelled units before consolidation; audited all 11 multi-unit clusters (`1,876` raw units -> `1,837` stations, `344.8 GW` total).
- **TC Canadian Mainline Upstream Gas (`scripts/fetch_tc_mainline.py` -> `scripts/tc_mainline.geojson`):**
  - Ingested `16` TC Canadian Mainline features (`5` corridor polylines spanning Prairie Spine `[8 pts]`, Northern Ontario overland north of Superior/Huron `[19 pts]`, Eastern Triangle overland east of Georgian Bay & north of Lake Ontario `[17 pts]`, Dawn–Niagara overland west of Lake Ontario `[11 pts]`, and TQM overland across southern QC `[6 pts]` + `11` interconnect & Enbridge gate nodes including Niagara, Chippawa, Iroquois, Parkway, Maple, Kirkwall, Dawn Hub, North Bay, Empress, Emerson, and East Hereford) with `TRP.TO,TRP` / `ENB.TO,ENB` equity attribution.
- **Remote D1 Row Counts & Final Step 1/2 Sign-Off:**
  - Remote tables: `plants = 1837`, `transmission_lines = 190`, `substations = 43`, `datacenters = 30`, `gas_infrastructure = 30` (`14` Enbridge corridors + `16` TC Mainline segments/nodes), `grid_layers = 0`.
  - `GET https://pierrepowerscraper.ca/api/health` -> HTTP `200`; authenticated `GET https://pierrepowerscraper.ca/api/snapshot` -> HTTP `200` (`Pickering = 2064 MW / 4 units`); `pierre-power-scraper.pages.dev` -> unreachable (`getaddrinfo failed`); `POST /api/auth` -> HTTP `429` throttle enforced; headless Chromium PIN unlock rendered `1 837` / `344.8 GW` / `190` / `43` / `30` / `30` with `0` page errors.
  - **Git Commit (Step 1 & Step 2):** `2a428eb` (`feat(worker): Step 1 & 2 domain cutover, auth rate limiting, multi-unit D1 normalization & TC Mainline`).

## Optional Next Ideas
- Selected asset detail card/drawer when clicking a plant, HV line, or pipeline
- MW capacity density heatmap toggle for high-level grid bottleneck analysis
- Desktop HUD sync enhancements
