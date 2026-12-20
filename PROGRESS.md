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

### Step 3 — Split Topology/Live Endpoints & 0.5-Degree Cached HIFLD GIS Proxy (2026-12-11)
- **Split Authenticated Endpoints (`src/index.js`, Worker Version `52dde0ce-b92d-49de-bede-cad3b23a38b2`):**
  - `GET /api/topology` (authenticated via `ps_session` or Bearer, `Cache-Control: private, max-age=86400, must-revalidate`, deterministic ETag `"topo-b16afc53a80a822a76589e8e"`): returns `plants` (`1,837`), `transmission_lines` (`190`), `substations` (`43`), `datacenters` (`30`), plus separate `enbridge` (`14`) and `tc_mainline` (`16`) GeoJSON FeatureCollections (`1,460,390` bytes on `200`, `0` bytes on `304 Not Modified`).
  - `GET /api/live` (authenticated, `Cache-Control: private, max-age=60`): returns lightweight telemetry, `daily_brief`, `swarm_scores`, `counts`, `ai_status`, and `generated_at` (**`2,047` bytes**, zero static plant/geometry table scans or arrays).
  - `GET /api/snapshot`: preserved backward-compatible JSON contract untouched for live HUD continuity (`1 837` / `344.8 GW` / `190` / `43` / `30` / `30`, `0` `pageerror`s in Playwright).
- **0.5-Degree Cached HIFLD Proxy (`src/gis.js` -> `GET /api/gis/hv-lines`):**
  - Enforces auth before `caches.default` lookup, validates bbox bounds (`<= 4.0°` span -> HTTP `400` otherwise) + optional `min_voltage`, snaps requests onto canonical `0.5°` grid cells cached 7 days (`max-age=604800`) on zone origin keys, deduplicates line features across tiles, and emits `X-Tile-Cache`.
  - Live checks: unauthenticated `/api/topology`, `/api/live`, `/api/gis/hv-lines` -> all HTTP `401`; Ottawa `0.5°` cell miss->hit (`hits=0,misses=1` -> `hits=1,misses=0`); Niagara–Ontario cell (`89` HIFLD lines) miss->hit (`hits=0,misses=1` -> `hits=1,misses=0`); `> 4°` bbox -> HTTP `400`.

### Step 4 — Weekday 08:15 UTC Cron, 120h Fallback, LKG Telemetry & Future Projects (2026-12-11)
- **Weekday Cron & Migration (`wrangler.jsonc`, `migrations/0004_future_projects_and_fuel_mix.sql`):**
  - Switched single Worker Cron trigger to `15 8 * * MON-FRI`; applied `0004` locally & remotely (`future_projects` indexed table + nullable `telemetry_daily.fuel_mix_json`).
- **Offline `future_projects` Seed (`scripts/fetch_future_projects.py`):**
  - Validated & seeded `20` curated projects across 4 buckets (`nuclear: 6`, `gas_pipeline: 4`, `generation_storage: 3`, `transmission: 3`, `datacenter_load: 4`) carrying regulatory stages, GeoJSON geometries, `https://` source URLs, and tickers (`TRP.TO`, `ENB.TO`, `H.TO`, `CCO.TO`, `GEV`, `CPX.TO`).
- **IESO Fuel Mix, LKG Retention & 120h Window (`src/ieso.js`, `src/brief.js`, `src/index.js`):**
  - Added `fetchIesoFuelMix()` against `PUB_GenOutputbyFuelHourly.xml` (latest `2026-12-10` 24h average: `nuclear: 39.5%`, `gas: 33.2%`, `hydro: 23.9%`, `wind: 3.1%`, `solar: 0.2%`, `biofuel: 0%`, `99.9%` sum).
  - Verified `mergeLastKnownGoodTelemetry()` preserves prior valid feeds with `carried_forward: true` and original `as_of` on single-feed failure, and `isWithinFreshnessWindow()` (`120h`) keeps Friday runs fresh across weekends and 3-day holidays. *(Note: remote `POST /api/admin/refresh` pending local `ADMIN_REFRESH_TOKEN` or manual Dashboard Cron trigger).*

### Step 5 — Team-Ready Single-Pass HUD Upgrade (2026-12-11)
- **Decoupled Topology + Live Loader & Proxy GIS (`scripts/build_public_html.py` -> `public/index.html`, `432.6 KB`, Worker Version `43ca021f-4755-48c1-b55e-c733284a43e6`):**
  - Zero baked JSON, zero PIN hashes, zero `setInterval` timers; post-PIN unlock performs one parallel `GET /api/topology` + `GET /api/live` fetch, manual `↻ Refresh` re-fetches only `GET /api/live`, and zoom `>= 8` transmission lines stream via authenticated `GET /api/gis/hv-lines` (`0` direct `services1.arcgis.com` browser requests).
- **Quick-View Presets, `Ctrl+K` Search, Dark Halos, Ranked Future Projects & Swarm Drivers:**
  - Top bar provides 4 synchronized presets (`Live Grid` default, `Future Projects (2027–2032)` dimming active plants to `40%` while holding live KPI at `344.8 GW`, `Gas–Electric Links` showing `30` pipeline/interconnect features, `Corridor Watch` opening Swarm Drivers) plus `Ctrl+K` search (`Bruce C`, `Wesleyville`, `Dawn Hub`, `TRP.TO` all verified opening enriched popups).
  - Added dark outer halo casings behind HV/gas/future polylines, clickable WCAG-compliant `#map-legend` toggles, `As of YYYY-MM-DD` + Fuel Mix bar on `#grid-brief-card`, `unit_count`/`owners`/`tickers`/`source_url` popups, and non-overlapping `#intel-side-drawer`.
- **Headless Chromium Verification (`1920x1080` & `1200x800`):**
  - `0` `pageerror`s, `0` post-unlock `console.error`s, `0` interactive targets `< 24x24px` across topbar/brief/legend, clean non-overlapping drawer geometry at `1200x800`.

### Step 6 — Deterministic Quant Market-Signals Bridge & `/api/snapshot` Retirement (2026-12-11)
- **Zero-LLM Signals Bridge (`src/signals.js` -> `GET /api/market-signals`, Worker Version `0989a8c2-81db-410f-a70f-acd4dacedce9`):**
  - Enforces dual auth (`ps_session` cookie or Bearer `ADMIN_REFRESH_TOKEN`, HTTP `401` unauthenticated) with `Cache-Control: private, max-age=300` and scalar-only D1 reads (`0` Workers AI calls; `ai_invoked: false`, `deterministic: true`).
  - Separates `risk_veto` (`swarm_scores.risk_score >= 75` or `stance === "caution"`, or `future_projects.stage === "paused"`), `tactical_daily` (trailing 5-weekday Ontario gas share / demand / intertie baseline vs. latest, auto-suppressed when `freshness.stale === true`), and `structural_capex` (active MW + `future_projects` MW delta & pipeline milestones, always preserved during staleness) across `43` canonicalized public equity tickers (`TRP.TO`, `ENB.TO`, `H.TO`, `CPX.TO`, `FTS.TO`, `CCO.TO`, `GEV`, `CEG`, `VST`, etc.).
  - Top-level `freshness` exposes `obs_date`, `brief_date`, `age_hours` (`14.1h` at deploy), `freshness_window_hours: 120`, `weekend_hold: true`, and `stale: false`.
- **`/api/snapshot` Retirement & Caller Audit (`src/index.js`):**
  - Audited repo callers: `0` remaining active Worker/HUD/walkthrough callers of `/api/snapshot` (Flask local desktop `web_server.py` / `src/injector.js` / `src/ui.html` untouched).
  - Retired Worker `GET /api/snapshot` (returns `401` unauthenticated, HTTP `410 Gone` `endpoint_retired` with `/api/topology`, `/api/live`, `/api/market-signals` pointers when authenticated).
- **Verification (Unit + Live Cloudflare + Playwright):**
  - Node unit suite (`test_signals_unit.mjs`): verified `canonicalizeTicker`, weekend hold & `>120h` stale `tactical_daily` suppression, paused/high-risk `risk_veto` isolation, `5`-weekday gas-share tailwinds, and Worker `fetch()` Bearer + `ps_session` cookie HTTP `200` + `410` retirement.
  - Live `https://pierrepowerscraper.ca`: unauthenticated `/api/market-signals` -> `401`, invalid Bearer -> `401`, unauthenticated `/api/snapshot` -> `401`; cookie-authenticated `GET /api/market-signals` -> HTTP `200` (`225.0 ms` cold / `203.9 ms` warm, `43` tickers, `ai_invoked: false`), `GET /api/snapshot` -> HTTP `410`. *(Note: live Bearer token round-trip on prod unexercised because `ADMIN_REFRESH_TOKEN` lives only in Cloudflare Secrets, not local `.env`.)*
  - Playwright Chromium (`https://pierrepowerscraper.ca`): PIN unlock + all `4` `#team-topbar .preset-pill` clicks succeeded with `0` `pageerror`s, `0` post-unlock `console.error`s, and `0` `/api/snapshot` requests.

### Micro-Patch — 2026 Nuclear Ground Truth & Gas-Electric Upstream Links (2026-12-11)
- **Nuclear & Ontario Gas Dependency Metadata (`cloudflare_worker/scripts/seed_d1.py`):**
  - Enriched Bruce Nuclear (`8` CANDU reactors, `6,550 MW`, `~30% of Ontario electricity supply`, `MCR` active, `TRP.TO,TRP`), Darlington Nuclear (`4` CANDU units, `~20% of Ontario electricity`, March 2026 Unit 4 return), and Pickering Nuclear (`4` units / `2,064 MW`, `refurbishment`, Pickering A Units 1–4 permanently retired, Pickering B Units 5–8 offline since September 2026).
  - Tagged all `9` major Ontario gas stations (`Goreway`, `Halton Hills`, `York Energy Centre`, `Portlands Energy Centre`, `Napanee`, `Lennox`, `Greenfield`, `St. Clair`, `Brighton Beach`) with upstream TC Canadian Mainline / Dawn–Parkway / Enbridge gate dependency notes, and attached `downstream_power_plants` / `gas_electric_links` across `10` core Enbridge and TC Mainline `gas_infrastructure` records.
- **D1 Re-Seed & Production Verification (`power-scraper-db`):**
  - Verified all `5` LineStrings in `tc_mainline.geojson` stay overland; re-generated `seed.sql` (`41` queries, max `43,973 B`) and applied to both local and remote D1 (`12,812` rows written, `1.76 MB`).
  - Verified remote D1 + live `https://pierrepowerscraper.ca`: `/api/topology` (`200`, `1,837` plants, `10` downstream-linked gas records), `/api/market-signals` (`200`, `ai_invoked: false`, `43` tickers), `/api/snapshot` (`410 endpoint_retired`), and Playwright PIN unlock + preset switches (`0` `pageerror`s, `0` post-unlock `console.error`s).

### Micro-Patch — December 2026 CNSC Statutory Pipeline & Regulator-Safe Neutral Brief (2026-12-11)
- **Statutory `future_projects` Migration & Seed (`migrations/0005_statutory_future_projects.sql`, `scripts/fetch_future_projects.py`):**
  - Applied additive D1 migration `0005` locally & remotely adding `statutory_status` and `regulator_name` columns to `future_projects`.
  - Standardized all `20` projects onto statutory stage codes (`planning`, `impact_statement`, `application_review`, `hearing_complete_decision_pending`, `licensed_construction`, `paused`) with verified December 2026 CNSC/IAAC/CER/OEB/IESO wording (zero premature `"Approved"` labels on pending Commission/Board decisions) and seeded local + remote `power-scraper-db`.
- **Neutral Infrastructure-Governance Brief & Topology Sync (`src/brief.js`, `src/index.js`, `src/signals.js` -> Worker Version `06978dad-3f34-4280-9677-09db518abc67`):**
  - Updated `SYSTEM_PROMPT` and added `FORBIDDEN_FINANCE_RE` in `validateBriefPayload()` to reject financial/trading jargon and ticker symbols while grounding briefs on Nuclear-vs-Gas share, `nuclear_refurbishment_context` (Pickering Units 5–8 shut down Sept 2026; Bruce Unit 5 MCR initiated Nov 2026), and upstream gas/corridor links (`tickers` stripped from AI digest `future_projects_summary`).
  - Exposed `statutory_status` + `regulator_name` on `GET /api/topology` and updated `ACTIVE_PIPELINE_STAGES` in `src/signals.js` for `licensed_construction`.
  - Verified: `test_statutory_brief.mjs` + `test_signals_unit.mjs` pass, remote D1 shows all `6` CNSC statutory statuses cleanly, and live `https://pierrepowerscraper.ca` passes `/api/topology` (`200`, `361.0 ms`), `/api/live` (`200`, `187.2 ms`), `/api/market-signals` (`200`, `205.1 ms`), `/api/snapshot` (`410`), and Playwright UI (`0` `pageerror`s, `0` post-unlock `console.error`s). *(Note: live `POST /api/admin/refresh` trigger unexercised locally because `ADMIN_REFRESH_TOKEN` resides only in Cloudflare Secrets.)*

### Updated Step 5 — Regulator-Safe Team HUD Upgrade (2026-12-11)
- **Neutral Operational & Regulatory HUD (`scripts/build_public_html.py` -> `public/index.html`, `437.2 KB`, Worker Version `90b47397-8f8f-4a4b-9239-6714f9b8593e`):**
  - Stripped all stock ticker pills/symbols and trading terminology from popups, search results, drawers, and bottom corridor dock (`Grid Status`: `Stable` / `Monitor` / `Elevated Risk` / `Constraint`; `Corridor Stress` / `System Resilience`; `Licensee / Operator` & `Corporate Ownership`; `Official Regulatory / Operator Record`).
  - Added highlighted `Grid Role & Upstream Dependency` boxes on plant popups (`CANDU Units` count for nuclear, sanitized upstream fuel dependency notes), `Downstream Gas–Electric Links` boxes on TC Mainline/Enbridge popups, exact `statutory_status` + `regulator_name` + `Data As Of` cards/popups, `⏸` pause markers/icons, and floating `#gas-share-pill` surfacing live Ontario Gas share `%` under `Gas–Electric Links`.
- **Headless Chromium Verification (`verify_step5_recheck.py`):**
  - Verified `0` forbidden DOM ticker/trading terms across presets/drawers/popups/body, `/api/gis/hv-lines` zoom-9 proxy streaming (`2` calls, `0` direct `services1.arcgis.com` calls, `0` `/api/snapshot` calls), clickable legend toggles, `1200x800` responsive non-overlap, all `6` searches (`Bruce nuclear`, `Bruce C`, `Wesleyville`, `Pickering nuclear/NGS`, `Port Hope`, `Parkway Gate`), `0` `pageerror`s, and `0` post-unlock `console.error`s.
- **MacBook Viewport & Safari WebKit Safeguards (`build_public_html.py`, Worker Version `6373b767-c093-498e-a8d5-35332fba92b6`):**
  - Auto-detected shortcut badge (`⌘K` on Apple UA/platform, `Ctrl+K` on Windows/Linux), paired `-webkit-backdrop-filter` across CSS backdrop rules, enforced native system font stack, constrained drawer/brief/popup heights (`max-height: calc(100vh - 156px)` / `min(320px, 44vh)`), and tuned Leaflet wheel/pinch-zoom (`wheelDebounceTime: 100`, `wheelPxPerZoomLevel: 120`, `zoomSnap: 0.5`).
  - Dual Playwright verification (`verify_cross_browser.py`): both Chromium (Windows -> `Ctrl+K`) and WebKit (macOS Safari -> `⌘K`) passed at `1440x900` and `1280x800` with zero vertical overlap (`drawer_clears_dock`, `brief_clears_dock`, `overflowX: false`), `0` `pageerror`s, and `0` post-unlock `console.error`s.

### Final Step 6A — Retina & QuickTime-Safe Synced English Video (2026-12-11)
- **Audio-First 2x Retina Pipeline (`video_studio/team_walkthrough/render_walkthrough.py`):**
  - Switched target to `https://pierrepowerscraper.ca`, removed watermark overlays and equity tickers, and added sequential Qwen3-TTS (`cuda:1`, `atempo=1.04`, 2-pass EBU R128 loudnorm, `48 kHz` stereo, `1.5s` lead/tail silence -> `92.36s`), native `--force-device-scale-factor=2` `2880x1620` CDP Retina capture (`206` frames, `<= ±0.02s` cue drift across `4` beats covering Live Grid/Fuel Mix, Bruce `6,550 MW · 8 CANDU Units` + Pickering refurbs, `Gas–Electric Links` TC Mainline/Dawn/Parkway -> Goreway, and `Future Projects` Bruce C / Darlington SMR / Cameco Port Hope), sequential MuseTalk lip-sync (`170x170` upper-right `10%` right / `11%` top, speech-gated matte crushed `<= 22` -> transparent), and QuickTime-safe captions (`y ~ 0.85`).
- **Exports, Metadata & Visual Verification:**
  - Exported `power_scraper_team_walkthrough.mp4` (`15.48 MB`, `92.37s`) and `power_scraper_team_walkthrough_no_avatar.mp4` (`15.37 MB`, `92.37s`); `ffprobe` verified `1920x1080`, `h264(avc1)`, `yuv420p/tv/bt709/bt709/bt709`, `aac 48000Hz 2ch`, and stripped container tags (`-map_metadata -1`).
  - Inspected `4` QC frames confirming full-bleed Retina sharpness, zero gray padding, QuickTime scrubber clearance, visible `Bruce nuclear` (`6,550 MW · 8 CANDU Units`) + `Goreway` + `Bruce C` (`Nov 27, 2026`), and `GPU1_VRAM_AFTER=(0, 16050)`.

### Step 6A-Team — Physical Security, Canadian Industry Risk & AI Triage Video (2026-12-12)
- **Audio-First 2x Retina Pipeline (`video_studio/team_walkthrough/render_security_ai.py`):**
  - Built dedicated colleague-to-colleague English physical-security & critical-infrastructure walkthrough targeting `https://pierrepowerscraper.ca` (`4` beats: National AI Triage + Weekday Brief, Corridor Watch + `Milton 500 kV Switching Station`, `Gas–Electric Links` + TC Mainline / Dawn / Parkway -> `Goreway power station` `Grid Role & Upstream Dependency`, and `Future Projects` 2027–2032 chip taps + Montreal `-450 MW` / `Waasigan` / `Bowmanville-GTA 500 kV`), while leaving existing `power_scraper_team_walkthrough*.mp4` untouched.
  - Sequential `cuda:1` Qwen3-TTS (`atempo=1.04`, 2-pass EBU R128 loudnorm, `48 kHz` stereo, `1.5s` lead-in/tail-out -> `89.42s`) + CPU `faster-whisper` (`base.en` int8) word alignment driving `38` live Playwright cues (`MAX_CUE_DRIFT=0.013s`, max inter-cue gap `3.328s`) at `1440x810` Retina 2x (`2880x1620` CDP downsampled via Lanczos to `1920x1080`), session-only DOM sanitization (`Grid Intel HUD`, zero personal names or stock tickers), upper-right speech-gated MuseTalk avatar (`170x170` at `10%` right / `11%` top), and QuickTime-safe captions (`y ~ 0.855`).
- **Exports, Metadata & Visual Verification:**
  - Exported `power_scraper_team_security_ai.mp4` (`22.23 MB`, `89.42s`) and `power_scraper_team_security_ai_clean.mp4` (`22.04 MB`, `89.42s`); `ffprobe` verified `1920x1080`, `h264(avc1)`, `yuv420p/tv/bt709/bt709/bt709`, `aac 48000Hz 2ch`, and stripped metadata (`-map_metadata -1`).
  - Visually inspected `5` QC frames (`qc/security_ai/`) confirming zero lead-in avatar bleed, left-docked AI brief/drawers clearing upper-right avatar sky space, full `Goreway power station` clearance below `#gas-share-pill`, sharp 2x Retina popups, QuickTime scrubber caption clearance, and `GPU1_VRAM_AFTER=(0, 16050)`.
  - *(Note: Live remote D1 `swarm_scores` currently contains `1` seeded corridor [`qc-ny-chpe`], preserved untouched per subsystem isolation rules; seeding `5–6` additional Canadian corridors makes Beat 2 light up even further on a `~2 min` `--reuse-audio --reuse-avatar` re-capture.)*

### Pass 6 — AI Grid Analyst, Auditable Risk Rubric, Fail-Closed D1 Grounding & Area/Capability BLUF (2026-12-19)
- **Stage 1 & 1B — AI Grid Analyst (`POST /api/ask`, `src/brief.js`, `src/index.js`, `public/index.html`):**
  - Added `✦ Ask AI` in `#team-topbar` and slide-over `#ask-ai-drawer` querying D1 (`plants`, `substations`, `datacenters`, `transmission_lines`, `future_projects`, `gas_infrastructure`, `telemetry_daily`, `swarm_scores`) via `@cf/zai-org/glm-4.7-flash` (`ASK_JSON_SCHEMA`) with clickable `[id]` map fly-to citations and `Apply Filters`.
  - Added **`✦ Ask AI Brief`** inside `.facility-actions` on every facility popup (`Satellite` / `Street View` / `Official Site` / `OSM`), computing Haversine spatial proximity (`<= 220 km`), **100% deterministic 5-pillar 100-pt Risk Rubric** (`Baseline`, `Scale & Voltage`, `Baseload / Coupling`, `Redundancy N-1`, `Nearby Critical Load`, `Corridor Swarm Risk`) with itemized **Score Breakdown**, **Outage Impact**, and **Protection Posture**.
  - Added **Fail-Closed D1 Grounding & Provenance** (`✓ VERIFIED D1 GROUNDED` vs. `⚠ VERIFIED D1 ONLY` fallback if any `[id]` or `MW`/`kV`/`km` number is unverified) plus a separate **Verified D1 Topology & Sources** list (`source` + `updated_at`).
- **Stage 2 — Area & Capability BLUF (`POST /api/area-bluf`), `Live/Cached` Pill & New-Window `Print BLUF` (Worker Version `d837547e-649c-4351-ae08-5f978b4f9635`):**
  - Added **`⊞ Area BLUF`** with capability filter (`All`, `Nuclear`, `Gas & Pipelines`, `Hydro`, `HV Substations / Lines`, `Datacenters`, `Future Projects`), interactive **`Draw Box`** rectangle tool (`interactive: false`), 1-click **`Clear Box`** + auto-clear on drawer close, and WCAG single-click **`Brief Current View`** generating a 5-part Commander BLUF (`1. BLUF`, `2. Capacity & Fuel Mix`, `3. Dependencies & Station Risks`, `4. Affected Operators & Regions`, `5. Watch Posture`).
  - Added **`Live` / `Cached`** pill (`#brief-cache-pill`) on `#grid-brief-card` and updated **`Print BLUF`** / **`Print`** (`printActiveBluf`) to open a dedicated printable window (`window.open` with `.html` download fallback) so the main `pierrepowerscraper.ca` map tab stays intact.
  - Verified live in headless Playwright (`1440x900`) across `Williston 500 kV Substation`, `Pickering`, `Brief Current View`, `Draw Box` (`nuclear` + `Clear Box`), and popup `Print BLUF` (`0` `pageerror`s, `0` post-unlock `console.error`s).

- **Stage 3 — Filtered Asset Export (`CSV / GeoJSON`) & Export `Draw Box` (2026-12-20, Worker Version `e81fc2a2-a783-4bf7-ba26-3c7740e50180`):**
  - Replaced the single raw JSON dump with `#export-popover` above/below `📥 Export`, offering **Scope** (`All Filtered Map`, `Current View Only`, `Drawn Box Only`), **Asset Type** (`All Active Types`, `Power Plants`, `Substations`, `Datacenters`, `HV Transmission Lines`, `Gas Pipelines`, `Future Projects`), live asset count preview, **`Download CSV`** (RFC-4180 escaped with `unit_count`, `owners`, `tickers`, `statutory_status`, `regulator_name`, `source`, `updated_at`), **`Download GeoJSON`** (`FeatureCollection`), and **`Full JSON Snapshot`**.
  - Added **`Draw Box`** (`#export-draw-box-btn`) and **`Clear Box`** (`#export-clear-box-btn`) directly inside `#export-popover` (auto-syncing with `Drawn Box Only` without triggering unnecessary AI calls) plus quick **`CSV`** / **`GeoJSON`** buttons inside the Area BLUF bar.
- **Stage 4 — Flat Tactical Console Polish, Unified 2-Row Top Header & On-Demand `IESO BLUF` (2026-12-20, Worker Version `af8f99d5-19a8-4776-97a0-62d0b5ede37f`):**
  - Anchored `#filter-drawer` flush top-to-bottom on the left (`336px` wide, `100vh`, `border-radius: 0`) and docked `#map-legend` inside `#filter-drawer` below `↺ Reset All Filters & View`.
  - Consolidated the top command bar (`#team-topbar` with prominent `#ask-ai-btn`, `⊞ Area BLUF`, `↺ Reset`, `📥 Export`, `🔒 Lock`, `● LIVE`) and corridor strip (`#pierre-floating-dock` with all 7 corridors + **`📊 IESO BLUF`** live MW toggle pill) into a unified 2-row top header, freeing the entire bottom and right side of the map.
  - Set `#grid-brief-card` (`336px` flush right panel) to start hidden on load and toggle on demand via `#ieso-bluf-dock-btn`.
  - Verified live across `1440x900` and `1920x1080` in headless Playwright (`0` `pageerror`s, `0` post-unlock `console.error`s).

## Optional Next Ideas
- Selected asset detail card/drawer when clicking a plant, HV line, or pipeline
- MW capacity density heatmap toggle for high-level grid bottleneck analysis
- Desktop HUD sync enhancements
