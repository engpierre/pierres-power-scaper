# Pierre's Power Scraper — Progress Log

- **Live Deployment:** https://pierrepowerscraper.ca (`https://pierre-power-scraper.pages.dev`)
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

## Optional Next Ideas
- Selected asset detail card/drawer when clicking a plant, HV line, or pipeline
- MW capacity density heatmap toggle for high-level grid bottleneck analysis
- Desktop HUD sync enhancements
