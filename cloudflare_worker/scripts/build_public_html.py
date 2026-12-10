#!/usr/bin/env python3
"""Build decoupled cloudflare_worker/public/index.html from cloudflare_deploy/index.html."""

from pathlib import Path
import re

WORKER_DIR = Path(__file__).resolve().parent.parent
SRC_HTML = WORKER_DIR.parent / "cloudflare_deploy" / "index.html"
OUT_HTML = WORKER_DIR / "public" / "index.html"

BRIEF_CSS = """
    /* Live IESO Telemetry & Daily Grid Brief Card (Pass 2) */
    .grid-brief-card {
      position: fixed;
      top: 12px;
      right: 86px;
      width: 344px;
      max-width: calc(100vw - 110px);
      z-index: 8400;
      background: rgba(15, 23, 42, 0.94);
      border: 1px solid rgba(148, 163, 184, 0.35);
      border-radius: 12px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.72);
      backdrop-filter: blur(16px);
      color: #f8fafc;
      font-size: 12px;
      overflow: hidden;
    }
    .grid-brief-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 8px 11px;
      border-bottom: 1px solid rgba(148, 163, 184, 0.18);
      background: rgba(15, 23, 42, 0.98);
    }
    .grid-brief-toggle {
      width: 100%;
      min-block-size: 30px;
      background: transparent;
      border: 0;
      color: #f8fafc;
      font: inherit;
      font-weight: 700;
      font-size: 12.5px;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      text-align: left;
      padding: 0;
    }
    .grid-brief-badge {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-size: 10.5px;
      font-weight: 700;
      color: #38bdf8;
      letter-spacing: 0.3px;
      text-transform: uppercase;
    }
    .grid-brief-stale {
      background: rgba(148, 163, 184, 0.18);
      color: #cbd5e1;
      border: 1px solid rgba(148, 163, 184, 0.35);
      border-radius: 999px;
      padding: 1px 6px;
      font-size: 10px;
      font-weight: 600;
      text-transform: none;
    }
    .grid-brief-body {
      padding: 10px 12px;
      display: flex;
      flex-direction: column;
      gap: 8px;
      max-height: 58vh;
      overflow-y: auto;
    }
    .grid-brief-body[hidden] { display: none; }
    .brief-kpis {
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 6px;
    }
    .brief-kpi-box {
      background: rgba(30, 41, 59, 0.78);
      border: 1px solid rgba(148, 163, 184, 0.24);
      border-radius: 8px;
      padding: 6px 8px;
    }
    .brief-kpi-val {
      font-size: 14px;
      font-weight: 800;
      color: #38bdf8;
      font-variant-numeric: tabular-nums;
    }
    .brief-kpi-lbl {
      font-size: 10.5px;
      color: #cbd5e1;
    }
    .brief-interties {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 4px;
    }
    .brief-tie-pill {
      background: rgba(30, 41, 59, 0.65);
      border: 1px solid rgba(148, 163, 184, 0.22);
      border-radius: 6px;
      padding: 4px 5px;
      text-align: center;
      font-size: 10.5px;
      font-variant-numeric: tabular-nums;
      color: #e2e8f0;
    }
    .brief-tie-pill strong { display: block; color: #cbd5e1; font-size: 10px; }
    .brief-headline {
      font-size: 12.5px;
      font-weight: 700;
      color: #f8fafc;
      line-height: 1.35;
      margin: 0;
    }
    .brief-row {
      font-size: 11.5px;
      color: #e2e8f0;
      line-height: 1.4;
      border-top: 1px solid rgba(148, 163, 184, 0.14);
      padding-top: 6px;
    }
    .brief-row-lbl {
      font-size: 10.5px;
      font-weight: 700;
      color: #94a3b8;
      text-transform: uppercase;
      letter-spacing: 0.3px;
      display: block;
      margin-bottom: 2px;
    }
    .brief-footer {
      font-size: 10.5px;
      color: #94a3b8;
      border-top: 1px solid rgba(148, 163, 184, 0.16);
      padding-top: 6px;
      display: flex;
      justify-content: space-between;
      gap: 6px;
    }
    .facility-actions {
      margin-top: 9px;
      padding-top: 8px;
      border-top: 1px solid rgba(148, 163, 184, 0.22);
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 5px;
    }
    .facility-act-btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 4px;
      min-block-size: 26px;
      padding: 4px 7px;
      border-radius: 6px;
      background: rgba(30, 41, 59, 0.92);
      border: 1px solid rgba(148, 163, 184, 0.42);
      color: #f8fafc !important;
      font-size: 11px;
      font-weight: 600;
      text-decoration: none !important;
      white-space: nowrap;
    }
    .facility-act-btn:hover {
      border-color: #38bdf8;
      background: rgba(3, 105, 161, 0.45);
      color: #ffffff !important;
    }
    @media (max-width: 768px) {
      .grid-brief-card {
        top: 58px;
        left: 10px;
        right: 54px;
        width: auto;
        max-width: none;
      }
      .map-legend {
        bottom: 78px;
        right: 10px;
        max-width: 220px;
      }
    }
"""

BRIEF_HTML = """    <section id="grid-brief-card" class="grid-brief-card" aria-label="Live IESO Telemetry and Daily Grid Brief" hidden>
      <div class="grid-brief-head">
        <button type="button" id="grid-brief-toggle-btn" class="grid-brief-toggle" aria-expanded="true" aria-controls="grid-brief-body" onclick="toggleGridBrief()">
          <span class="grid-brief-badge">
            <span>IESO Live + AI Grid Brief</span>
            <span id="grid-brief-stale-badge" class="grid-brief-stale" hidden>Previous Brief</span>
          </span>
          <span id="grid-brief-arrow" aria-hidden="true">&#9662;</span>
        </button>
      </div>
      <div id="grid-brief-body" class="grid-brief-body">
        <div class="brief-kpis">
          <div class="brief-kpi-box">
            <div class="brief-kpi-val" id="brief-ontario-mw">-- MW</div>
            <div class="brief-kpi-lbl">Ontario Demand</div>
          </div>
          <div class="brief-kpi-box">
            <div class="brief-kpi-val" id="brief-peak-mw">-- MW</div>
            <div class="brief-kpi-lbl">24h Peak Demand</div>
          </div>
        </div>
        <div class="brief-interties" id="brief-interties-grid"></div>
        <div id="brief-ai-section">
          <p class="brief-headline" id="brief-headline"></p>
          <div class="brief-row"><span class="brief-row-lbl">Demand Signal</span><span id="brief-demand-signal"></span></div>
          <div class="brief-row"><span class="brief-row-lbl">Intertie Corridor Watch</span><span id="brief-intertie-watch"></span></div>
          <div class="brief-row"><span class="brief-row-lbl">Infrastructure Note</span><span id="brief-infra-note"></span></div>
        </div>
        <div class="brief-footer">
          <span id="brief-synced-footer">Synced --</span>
          <span>IESO + Workers AI</span>
        </div>
      </div>
    </section>"""

AUTH_JS_BLOCK = """    // =========================================================================
    // DECOUPLED WORKER DATA & SERVER-SIDE PIN AUTH
    // =========================================================================
    let PLANTS_DATA = { type: 'FeatureCollection', features: [] };
    let LINES_DATA = { type: 'FeatureCollection', features: [] };
    let SUBSTATIONS_DATA = { type: 'FeatureCollection', features: [] };
    let DATACENTERS_DATA = { type: 'FeatureCollection', features: [] };
    let ENBRIDGE_DATA = { type: 'FeatureCollection', features: [] };
    let SNAPSHOT_META = null;

    const CA_PROVINCES = new Set(['QC', 'ON', 'AB', 'BC', 'MB', 'SK', 'NB', 'NS', 'NL', 'PE', 'NT', 'NU', 'YT']);

    function escHtml(val) {
      return String(val ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }

    function buildFacilityActionsHtml(lat, lon, name, operator) {
      const latNum = Number(lat);
      const lonNum = Number(lon);
      if (!Number.isFinite(latNum) || !Number.isFinite(lonNum)) return '';
      const latS = latNum.toFixed(6);
      const lonS = lonNum.toFixed(6);
      const queryText = [name || '', operator || ''].filter(Boolean).join(' ').trim() || `${latS},${lonS}`;
      const satUrl = `https://www.google.com/maps/@?api=1&map_action=map&center=${latS},${lonS}&zoom=17&basemap=satellite`;
      const panoUrl = `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${latS},${lonS}`;
      const infoUrl = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(queryText)}`;
      const osmUrl = `https://www.openstreetmap.org/?mlat=${latS}&mlon=${lonS}#map=16/${latS}/${lonS}`;
      return `
        <div class="facility-actions">
          <a class="facility-act-btn" href="${satUrl}" target="_blank" rel="noopener noreferrer">Satellite</a>
          <a class="facility-act-btn" href="${panoUrl}" target="_blank" rel="noopener noreferrer">Street View</a>
          <a class="facility-act-btn" href="${infoUrl}" target="_blank" rel="noopener noreferrer">Facility Info</a>
          <a class="facility-act-btn" href="${osmUrl}" target="_blank" rel="noopener noreferrer">OSM</a>
        </div>`;
    }

    function hydrateSnapshot(snap) {
      SNAPSHOT_META = snap || null;
      const rows = Array.isArray(snap?.plants) ? snap.plants : [];
      PLANTS_DATA = {
        type: 'FeatureCollection',
        features: rows.map((r) => {
          const region = String(r.region || 'OTHER').toUpperCase();
          const country = (CA_PROVINCES.has(region) || region === 'OTHER') ? 'Canada' : 'US';
          return {
            type: 'Feature',
            geometry: { type: 'Point', coordinates: [Number(r.lon || 0), Number(r.lat || 0)] },
            properties: {
              id: r.id,
              name: r.name || 'Power Facility',
              capacity_mw: Number(r.mw || 0),
              fuel: r.fuel || 'other',
              status: r.status || 'operating',
              operator: r.operator || '',
              state: region,
              state_name: region,
              country: country,
              corridor: r.corridor || 'NA-GRID'
            }
          };
        })
      };
      const enr = snap?.enrichment || {};
      LINES_DATA = { type: 'FeatureCollection', features: Array.isArray(enr.transmission_lines) ? enr.transmission_lines : [] };
      SUBSTATIONS_DATA = { type: 'FeatureCollection', features: Array.isArray(enr.substations) ? enr.substations : [] };
      DATACENTERS_DATA = { type: 'FeatureCollection', features: Array.isArray(enr.datacenters) ? enr.datacenters : [] };
      ENBRIDGE_DATA = snap?.enbridge && Array.isArray(snap.enbridge.features)
        ? snap.enbridge
        : { type: 'FeatureCollection', features: [] };
    }

    function toggleGridBrief(forceOpen = null) {
      const body = document.getElementById('grid-brief-body');
      const btn = document.getElementById('grid-brief-toggle-btn');
      const arrow = document.getElementById('grid-brief-arrow');
      if (!body || !btn) return;
      const open = forceOpen === null ? body.hidden : !!forceOpen;
      body.hidden = !open;
      btn.setAttribute('aria-expanded', String(open));
      if (arrow) arrow.innerHTML = open ? '&#9662;' : '&#9656;';
    }

    function formatSignedMw(val) {
      const n = Number(val);
      if (!Number.isFinite(n)) return '--';
      const rounded = Math.round(n);
      return (rounded > 0 ? `+${rounded}` : String(rounded)) + ' MW';
    }

    function renderGridBriefCard(snap) {
      const card = document.getElementById('grid-brief-card');
      if (!card || !snap) return;

      const tel = snap.telemetry || {};
      const ontMw = Number(tel.ontario_demand_mw);
      const peakMw = Number(tel.peak_demand_mw);
      const elOnt = document.getElementById('brief-ontario-mw');
      const elPeak = document.getElementById('brief-peak-mw');
      if (elOnt) elOnt.textContent = Number.isFinite(ontMw) ? `${Math.round(ontMw).toLocaleString()} MW` : '-- MW';
      if (elPeak) elPeak.textContent = Number.isFinite(peakMw) ? `${Math.round(peakMw).toLocaleString()} MW` : '-- MW';

      const ties = tel.interties || {};
      const tieGrid = document.getElementById('brief-interties-grid');
      if (tieGrid) {
        tieGrid.innerHTML = [
          ['QC', ties.quebec_mw],
          ['NY', ties.new_york_mw],
          ['MI', ties.michigan_mw],
          ['MB', ties.manitoba_mw],
        ].map(([lbl, mw]) => `<div class="brief-tie-pill"><strong>${lbl}</strong><span>${escHtml(formatSignedMw(mw))}</span></div>`).join('');
      }

      const brief = snap.daily_brief;
      const aiSection = document.getElementById('brief-ai-section');
      const staleBadge = document.getElementById('grid-brief-stale-badge');
      if (brief && aiSection) {
        aiSection.hidden = false;
        if (staleBadge) staleBadge.hidden = !brief.stale;
        const setTxt = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = String(v || ''); };
        setTxt('brief-headline', brief.headline);
        setTxt('brief-demand-signal', brief.demand_signal);
        setTxt('brief-intertie-watch', brief.intertie_corridor_watch);
        setTxt('brief-infra-note', brief.infrastructure_note);
      } else if (aiSection) {
        aiSection.hidden = true;
      }

      const footerEl = document.getElementById('brief-synced-footer');
      if (footerEl) {
        const ts = String(snap.updated_at || tel.obs_date || '').replace('T', ' ').slice(0, 16);
        footerEl.textContent = ts ? `Synced ${ts} UTC` : 'Synced';
      }

      card.hidden = false;
      if (window.innerWidth <= 1024) {
        toggleGridBrief(false);
      } else {
        toggleGridBrief(true);
      }
    }

    let enteredPin = "";
    const overlay = document.getElementById('pin-overlay');
    const feedback = document.getElementById('pin-feedback');
    const pinCard = document.getElementById('pin-card');

    function updateDots() {
      for (let i = 0; i < 6; i++) {
        const dot = document.getElementById(`dot-${i}`);
        if (i < enteredPin.length) dot.classList.add('filled');
        else dot.classList.remove('filled', 'error');
      }
    }

    function enterDigit(d) {
      if (enteredPin.length >= 6) return;
      enteredPin += d;
      updateDots();
      feedback.textContent = "";
      if (enteredPin.length === 6) verifyPin();
    }

    function deleteDigit() {
      if (enteredPin.length > 0) {
        enteredPin = enteredPin.slice(0, -1);
        updateDots();
        feedback.textContent = "";
      }
    }

    function clearPin() {
      enteredPin = "";
      updateDots();
      feedback.textContent = "";
    }

    async function loadProtectedSnapshot() {
      const res = await fetch('/api/snapshot', { credentials: 'same-origin' });
      if (res.status === 401) return false;
      if (!res.ok) throw new Error(`snapshot_http_${res.status}`);
      const snap = await res.json();
      hydrateSnapshot(snap);
      overlay.classList.add('unlocked');
      if (overlay.close) {
        try { overlay.close(); } catch(e) {}
      }
      initMap();
      renderGridBriefCard(snap);
      return true;
    }

    async function verifyPin() {
      try {
        const res = await fetch('/api/auth', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ pin: enteredPin })
        });
        if (res.ok) {
          feedback.style.color = "var(--emerald)";
          feedback.textContent = "✓ ACCESS GRANTED • LOADING D1 TELEMETRY...";
          const ok = await loadProtectedSnapshot();
          if (ok) {
            clearPin();
            return;
          }
        }
      } catch (e) {}

      pinCard.classList.add('shake');
      for (let i = 0; i < 6; i++) document.getElementById(`dot-${i}`).classList.add('error');
      feedback.style.color = "var(--danger)";
      feedback.textContent = "ACCESS DENIED — INVALID PIN";
      setTimeout(() => {
        pinCard.classList.remove('shake');
        clearPin();
      }, 800);
    }

    async function lockHUD() {
      try {
        await fetch('/api/logout', { method: 'POST', credentials: 'same-origin' });
      } catch (e) {}
      PLANTS_DATA = { type: 'FeatureCollection', features: [] };
      LINES_DATA = { type: 'FeatureCollection', features: [] };
      SUBSTATIONS_DATA = { type: 'FeatureCollection', features: [] };
      DATACENTERS_DATA = { type: 'FeatureCollection', features: [] };
      ENBRIDGE_DATA = { type: 'FeatureCollection', features: [] };
      SNAPSHOT_META = null;
      const briefCard = document.getElementById('grid-brief-card');
      if (briefCard) briefCard.hidden = true;
      clearPin();
      overlay.classList.remove('unlocked');
      if (overlay.showModal && !overlay.open) {
        try { overlay.showModal(); } catch(e) {}
      }
    }

    window.addEventListener('keydown', (e) => {
      if (overlay.classList.contains('unlocked') || !overlay.open) return;
      if (e.key >= '0' && e.key <= '9') enterDigit(e.key);
      else if (e.key === 'Backspace') deleteDigit();
      else if (e.key === 'Escape') clearPin();
    });

    window.addEventListener('paste', (e) => {
      if (overlay.classList.contains('unlocked') || !overlay.open) return;
      const pasted = (e.clipboardData || window.clipboardData).getData('text').replace(/\\D/g, '').slice(0, 6);
      if (!pasted) return;
      enteredPin = "";
      for (const ch of pasted) enterDigit(ch);
    });

    window.addEventListener('DOMContentLoaded', async () => {
      try {
        const authed = await loadProtectedSnapshot();
        if (!authed && overlay.showModal && !overlay.open) {
          try { overlay.showModal(); } catch(e) {}
        }
      } catch (e) {
        if (overlay.showModal && !overlay.open) {
          try { overlay.showModal(); } catch(err) {}
        }
      }
    });"""


def main() -> None:
    html = SRC_HTML.read_text(encoding="utf-8")

    # 1. Inject CSS before closing </style>
    assert "</style>" in html
    html = html.replace("  </style>", BRIEF_CSS + "\n  </style>", 1)

    # 2. Inject Live IESO + Daily Grid Brief card right after map-pan-controls
    pan_marker = """      <button type="button" class="map-pan-btn" aria-label="Pan map right" onclick="panMapBy(180, 0)">&rarr;</button>
    </div>"""
    assert pan_marker in html, "pan_marker missing"
    html = html.replace(pan_marker, pan_marker + "\n" + BRIEF_HTML, 1)

    # 3. Replace baked datasets + client PIN gate with decoupled D1 + server auth
    start_marker = "    // =========================================================================\n    // INGESTED DATASETS"
    end_marker = "\n    // =========================================================================\n    // MAP & FILTER STATE"
    # Handle CRLF if present
    if start_marker not in html:
        start_marker = start_marker.replace("\n", "\r\n")
    if end_marker not in html:
        end_marker = end_marker.replace("\n", "\r\n")
    s_idx = html.find(start_marker)
    e_idx = html.find(end_marker)
    assert s_idx != -1 and e_idx != -1 and e_idx > s_idx, f"dataset markers not found: {s_idx}, {e_idx}"
    html = html[:s_idx] + AUTH_JS_BLOCK + html[e_idx:]

    # 4. Ensure initMap() refreshes filters/layers when map already exists after re-unlock
    old_init_guard = "    function initMap() {\n      if (map) return;"
    if old_init_guard not in html:
        old_init_guard = old_init_guard.replace("\n", "\r\n")
    new_init_guard = """    function initMap() {
      if (map) {
        initRegionFilters();
        updateBadgeCounts();
        renderAllLayers();
        return;
      }"""
    assert old_init_guard in html, "initMap guard missing"
    html = html.replace(old_init_guard, new_init_guard, 1)

    # 5. Add 4-button Google Maps / OSM action bar to Plant popups
    old_plant_popup = """    function bindPlantPopup(f, layer) {
      const p = f.properties || {};
      const color = getFuelColor(p.fuel);
      layer.bindPopup(`"""
    new_plant_popup = """    function bindPlantPopup(f, layer) {
      const p = f.properties || {};
      const coords = f.geometry?.coordinates || [];
      const actionsHtml = buildFacilityActionsHtml(coords[1], coords[0], p.name, p.operator);
      const color = getFuelColor(p.fuel);
      layer.bindPopup(`"""
    if old_plant_popup not in html:
        old_plant_popup = old_plant_popup.replace("\n", "\r\n")
    assert old_plant_popup in html, "bindPlantPopup missing"
    html = html.replace(old_plant_popup, new_plant_popup, 1)

    old_plant_end = """            <span style="color:#10b981; font-weight:700;">● ${p.status || 'Operating'}</span>
          </div>
        </div>
      `);"""
    new_plant_end = """            <span style="color:#10b981; font-weight:700;">● ${p.status || 'Operating'}</span>
          </div>
          ${actionsHtml}
        </div>
      `);"""
    if old_plant_end not in html:
        old_plant_end = old_plant_end.replace("\n", "\r\n")
    assert old_plant_end in html, "plant popup end missing"
    html = html.replace(old_plant_end, new_plant_end, 1)

    # 6. Add 4-button Google Maps / OSM action bar to Substation popups
    old_sub_head = """        onEachFeature: function(f, layer) {
          const p = f.properties || {};
          const st = getVoltageStyle(parseInt(p.voltage_kv || 0), !!p.is_hvdc);
          layer._baseStyle = {
            color: st.color,
            weight: st.weight,
            opacity: 0.88,
            dashArray: st.dashArray
          };
          layer.bindPopup(`
            <div style="font-family: inherit;">
              <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                <span style="font-size:14px;">🔌</span>"""
    new_sub_head = """        onEachFeature: function(f, layer) {
          const p = f.properties || {};
          const coords = f.geometry?.coordinates || [];
          const actionsHtml = buildFacilityActionsHtml(coords[1], coords[0], p.name, p.operator);
          const st = getVoltageStyle(parseInt(p.voltage_kv || 0), !!p.is_hvdc);
          layer._baseStyle = {
            color: st.color,
            weight: st.weight,
            opacity: 0.88,
            dashArray: st.dashArray
          };
          layer.bindPopup(`
            <div style="font-family: inherit;">
              <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                <span style="font-size:14px;">🔌</span>"""
    if old_sub_head not in html:
        old_sub_head = old_sub_head.replace("\n", "\r\n")
    assert old_sub_head in html, "substation popup head missing"
    html = html.replace(old_sub_head, new_sub_head, 1)

    old_sub_end = """                <span style="color:#94a3b8;">Status:</span><span style="color:#10b981; font-weight:700;">● ${p.status || 'Operational'}</span>
              </div>
            </div>
          `);"""
    new_sub_end = """                <span style="color:#94a3b8;">Status:</span><span style="color:#10b981; font-weight:700;">● ${p.status || 'Operational'}</span>
              </div>
              ${actionsHtml}
            </div>
          `);"""
    if old_sub_end not in html:
        old_sub_end = old_sub_end.replace("\n", "\r\n")
    assert html.count(old_sub_end) == 2, f"expected 2 occurrences (substation + datacenter), found {html.count(old_sub_end)}"
    # Inject actionsHtml into datacenter head too
    old_dc_head = """        onEachFeature: function(f, layer) {
          const p = f.properties || {};
          const st = getVoltageStyle(parseInt(p.voltage_kv || 0), !!p.is_hvdc);
          layer._baseStyle = {
            color: st.color,
            weight: st.weight,
            opacity: 0.88,
            dashArray: st.dashArray
          };
          layer.bindPopup(`
            <div style="font-family: inherit;">
              <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                <span style="font-size:14px;">🖥️</span>"""
    new_dc_head = """        onEachFeature: function(f, layer) {
          const p = f.properties || {};
          const coords = f.geometry?.coordinates || [];
          const actionsHtml = buildFacilityActionsHtml(coords[1], coords[0], p.name, p.operator);
          const st = getVoltageStyle(parseInt(p.voltage_kv || 0), !!p.is_hvdc);
          layer._baseStyle = {
            color: st.color,
            weight: st.weight,
            opacity: 0.88,
            dashArray: st.dashArray
          };
          layer.bindPopup(`
            <div style="font-family: inherit;">
              <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                <span style="font-size:14px;">🖥️</span>"""
    if old_dc_head not in html:
        old_dc_head = old_dc_head.replace("\n", "\r\n")
    assert old_dc_head in html, "datacenter popup head missing"
    html = html.replace(old_dc_head, new_dc_head, 1)
    html = html.replace(old_sub_end, new_sub_end, 2)

    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(html, encoding="utf-8")

    # Sanity assertions: zero baked data / PIN hashes
    assert "PIN_SHA256" not in html, "PIN_SHA256 leaked!"
    assert "b83d949e27" not in html, "hash literal leaked!"
    assert "La Grande" not in html and "Bruce Nuclear" not in html, "baked asset leaked!"
    assert "loadProtectedSnapshot" in html
    assert html.count("${actionsHtml}") == 3

    kb = round(OUT_HTML.stat().st_size / 1024, 1)
    print(f"Built {OUT_HTML} ({kb} KB) | 0 leaked datasets/hashes | 3 popup action bars injected")


if __name__ == "__main__":
    main()
