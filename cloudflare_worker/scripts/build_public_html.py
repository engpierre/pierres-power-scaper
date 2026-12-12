#!/usr/bin/env python3
"""Build decoupled cloudflare_worker/public/index.html (Step 5 Team-Ready HUD).

Transforms the legacy shell into a zero-leakage Worker HUD hydrated via:
  - GET /api/topology (one-shot ETag-cached topology + future_projects)
  - GET /api/live (one-shot IESO telemetry + fuel_mix + daily_brief + swarm_scores)
  - GET /api/gis/hv-lines (0.5-deg Worker-cached HIFLD transmission proxy at zoom >= 8)
with zero setInterval polling, top Quick-View presets, Ctrl+K fly-to search, dark-halo satellite
polylines, ranked Future Projects drawer, Swarm Corridor badges, and equity/regulatory popups.
"""

from __future__ import annotations

from pathlib import Path
import re

WORKER_DIR = Path(__file__).resolve().parent.parent
ARCHIVE_SRC_HTML = WORKER_DIR.parent / "archive" / "legacy_pages_deploy" / "cloudflare_deploy" / "index.html"
LEGACY_SRC_HTML = WORKER_DIR.parent / "cloudflare_deploy" / "index.html"
SRC_HTML = ARCHIVE_SRC_HTML if ARCHIVE_SRC_HTML.exists() else LEGACY_SRC_HTML
OUT_HTML = WORKER_DIR / "public" / "index.html"

TEAM_HUD_CSS = """
    /* === Step 5 Team-Ready HUD Extensions (WCAG 2.2 AA High-Contrast) === */
    .drawer-tab-panels > [role="tabpanel"][hidden] {
      pointer-events: none;
      z-index: 0;
    }
    .drawer-tab-panels > [role="tabpanel"]:not([hidden]) {
      position: relative;
      z-index: 2;
    }
    .team-topbar {
      position: fixed;
      top: 12px;
      left: 50%;
      transform: translateX(-50%);
      z-index: 8650;
      display: flex;
      align-items: center;
      gap: 8px;
      max-width: calc(100vw - 260px);
      padding: 5px 8px;
      background: rgba(15, 23, 42, 0.94);
      border: 1px solid rgba(148, 163, 184, 0.38);
      border-radius: 12px;
      box-shadow: 0 10px 28px rgba(0, 0, 0, 0.72);
      backdrop-filter: blur(16px);
      color: #f8fafc;
    }
    .team-topbar[hidden] { display: none; }
    .preset-group {
      display: flex;
      align-items: center;
      gap: 4px;
      flex-wrap: nowrap;
      overflow-x: auto;
      scrollbar-width: none;
    }
    .preset-group::-webkit-scrollbar { display: none; }
    .preset-pill {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      min-block-size: 30px;
      padding: 4px 10px;
      border-radius: 8px;
      border: 1px solid rgba(148, 163, 184, 0.34);
      background: rgba(30, 41, 59, 0.85);
      color: #e2e8f0;
      font: inherit;
      font-size: 11.5px;
      font-weight: 700;
      cursor: pointer;
      white-space: nowrap;
      transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
    }
    .preset-pill:hover {
      border-color: #38bdf8;
      color: #ffffff;
      background: rgba(14, 116, 144, 0.35);
    }
    .preset-pill.active {
      background: #0284c7;
      border-color: #7dd3fc;
      color: #ffffff;
      box-shadow: 0 0 0 1px rgba(125, 211, 252, 0.45);
    }
    .preset-pill:focus-visible,
    .global-search-item:focus-visible,
    .brief-refresh-btn:focus-visible,
    .legend-row:focus-visible,
    .fp-cat-chip:focus-visible,
    .fp-card:focus-visible,
    .intel-close-btn:focus-visible {
      outline: 2px solid #38bdf8;
      outline-offset: 2px;
    }
    .global-search-wrap {
      position: relative;
      flex: 0 1 250px;
      min-width: 175px;
    }
    .global-search-input {
      width: 100%;
      min-block-size: 30px;
      padding: 4px 44px 4px 28px;
      border-radius: 8px;
      border: 1px solid rgba(148, 163, 184, 0.45);
      background: rgba(2, 6, 23, 0.85);
      color: #f8fafc;
      font: inherit;
      font-size: 12px;
    }
    .global-search-input::placeholder { color: #94a3b8; }
    .global-search-icon {
      position: absolute;
      left: 8px;
      top: 50%;
      transform: translateY(-50%);
      font-size: 12px;
      pointer-events: none;
    }
    .global-search-kbd {
      position: absolute;
      right: 7px;
      top: 50%;
      transform: translateY(-50%);
      padding: 1px 5px;
      border-radius: 4px;
      border: 1px solid rgba(148, 163, 184, 0.42);
      background: rgba(30, 41, 59, 0.9);
      color: #cbd5e1;
      font-size: 10px;
      font-weight: 700;
      pointer-events: none;
    }
    .global-search-results {
      position: absolute;
      top: calc(100% + 6px);
      right: 0;
      width: min(390px, 92vw);
      max-height: 360px;
      overflow-y: auto;
      background: rgba(15, 23, 42, 0.98);
      border: 1px solid rgba(148, 163, 184, 0.48);
      border-radius: 10px;
      box-shadow: 0 16px 36px rgba(0, 0, 0, 0.85);
      padding: 5px;
      z-index: 9200;
    }
    .global-search-results[hidden] { display: none; }
    .global-search-item {
      width: 100%;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      text-align: left;
      padding: 7px 9px;
      border-radius: 7px;
      border: 1px solid transparent;
      background: transparent;
      color: #f8fafc;
      font: inherit;
      font-size: 12px;
      cursor: pointer;
      min-block-size: 36px;
    }
    .global-search-item:hover,
    .global-search-item.kb-active {
      background: rgba(56, 189, 248, 0.18);
      border-color: rgba(56, 189, 248, 0.45);
    }
    .search-kind-badge {
      display: inline-block;
      font-size: 9.5px;
      font-weight: 800;
      letter-spacing: 0.3px;
      padding: 1px 5px;
      border-radius: 4px;
      text-transform: uppercase;
      margin-right: 5px;
      background: rgba(56, 189, 248, 0.18);
      color: #7dd3fc;
      border: 1px solid rgba(56, 189, 248, 0.35);
    }
    .search-kind-badge.future { background: rgba(244, 63, 94, 0.2); color: #fda4af; border-color: rgba(244, 63, 94, 0.42); }
    .search-kind-badge.tc { background: rgba(245, 158, 11, 0.22); color: #fde047; border-color: rgba(245, 158, 11, 0.45); }
    .search-kind-badge.enbridge { background: rgba(16, 185, 129, 0.2); color: #6ee7b7; border-color: rgba(16, 185, 129, 0.45); }

    /* Live IESO Telemetry & Daily Grid Brief Card */
    .grid-brief-card {
      position: fixed;
      top: 66px;
      right: 12px;
      width: 344px;
      max-width: calc(100vw - 24px);
      max-height: calc(100vh - 156px);
      z-index: 8400;
      background: rgba(15, 23, 42, 0.94);
      border: 1px solid rgba(148, 163, 184, 0.38);
      border-radius: 12px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.72);
      backdrop-filter: blur(16px);
      color: #f8fafc;
      font-size: 12px;
      overflow-y: auto;
      overflow-x: hidden;
    }
    body, .leaflet-container {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif !important;
    }
    #filter-drawer {
      max-height: calc(100vh - 96px);
    }
    .leaflet-popup-content {
      max-height: min(320px, 44vh);
      overflow-y: auto;
      padding-right: 4px;
    }
    .grid-brief-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      padding: 7px 10px;
      border-bottom: 1px solid rgba(148, 163, 184, 0.18);
      background: rgba(15, 23, 42, 0.98);
    }
    .grid-brief-toggle {
      flex: 1 1 auto;
      min-block-size: 28px;
      background: transparent;
      border: 0;
      color: #f8fafc;
      font: inherit;
      font-weight: 700;
      font-size: 12px;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      text-align: left;
      padding: 0;
    }
    .grid-brief-badge {
      display: inline-flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 5px;
      font-size: 10.5px;
      font-weight: 700;
      color: #38bdf8;
      letter-spacing: 0.25px;
      text-transform: uppercase;
    }
    .brief-asof-badge {
      background: rgba(16, 185, 129, 0.16);
      color: #6ee7b7;
      border: 1px solid rgba(16, 185, 129, 0.42);
      border-radius: 999px;
      padding: 1px 6px;
      font-size: 10px;
      font-weight: 700;
      text-transform: none;
    }
    .grid-brief-stale {
      background: rgba(245, 158, 11, 0.18);
      color: #fde68a;
      border: 1px solid rgba(245, 158, 11, 0.45);
      border-radius: 999px;
      padding: 1px 6px;
      font-size: 10px;
      font-weight: 700;
      text-transform: none;
    }
    .brief-refresh-btn {
      flex: 0 0 auto;
      min-block-size: 26px;
      min-inline-size: 26px;
      padding: 2px 8px;
      border-radius: 6px;
      border: 1px solid rgba(148, 163, 184, 0.42);
      background: rgba(30, 41, 59, 0.9);
      color: #e2e8f0;
      font: inherit;
      font-size: 10.5px;
      font-weight: 700;
      cursor: pointer;
    }
    .brief-refresh-btn:hover { border-color: #38bdf8; color: #ffffff; background: rgba(2, 132, 199, 0.35); }
    .grid-brief-body {
      padding: 10px 12px;
      display: flex;
      flex-direction: column;
      gap: 8px;
      max-height: 55vh;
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
    .brief-kpi-lbl { font-size: 10.5px; color: #cbd5e1; }
    .brief-fuel-mix-wrap {
      background: rgba(30, 41, 59, 0.58);
      border: 1px solid rgba(148, 163, 184, 0.22);
      border-radius: 8px;
      padding: 6px 8px;
    }
    .brief-fuel-mix-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 10.5px;
      font-weight: 700;
      color: #cbd5e1;
      margin-bottom: 4px;
    }
    .brief-fuel-bar {
      display: flex;
      height: 8px;
      border-radius: 999px;
      overflow: hidden;
      background: rgba(2, 6, 23, 0.8);
      gap: 1px;
      margin-bottom: 5px;
    }
    .brief-fuel-seg { height: 100%; }
    .brief-fuel-labels {
      display: flex;
      flex-wrap: wrap;
      gap: 6px 8px;
      font-size: 10.5px;
      color: #e2e8f0;
      font-variant-numeric: tabular-nums;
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

    /* Ranked Future Projects & Swarm Drivers Side Drawer */
    .intel-side-drawer {
      position: fixed;
      top: 66px;
      right: 368px;
      width: min(380px, calc(100vw - 388px));
      max-height: calc(100vh - 156px);
      z-index: 8550;
      background: rgba(15, 23, 42, 0.96);
      border: 1px solid rgba(148, 163, 184, 0.42);
      border-radius: 12px;
      box-shadow: 0 16px 40px rgba(0, 0, 0, 0.82);
      backdrop-filter: blur(18px);
      color: #f8fafc;
      display: flex;
      flex-direction: column;
      overflow: hidden;
    }
    .intel-side-drawer[hidden] { display: none; }
    .intel-drawer-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 10px 12px;
      border-bottom: 1px solid rgba(148, 163, 184, 0.22);
      background: rgba(2, 6, 23, 0.65);
    }
    .intel-drawer-title { font-size: 13px; font-weight: 800; color: #f8fafc; margin: 0; }
    .intel-close-btn {
      min-block-size: 28px;
      min-inline-size: 28px;
      padding: 2px 8px;
      border-radius: 6px;
      border: 1px solid rgba(148, 163, 184, 0.42);
      background: rgba(30, 41, 59, 0.9);
      color: #f8fafc;
      font: inherit;
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
    }
    .intel-drawer-body {
      padding: 10px 12px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .fp-cat-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 5px;
    }
    .fp-cat-chip {
      min-block-size: 26px;
      padding: 3px 9px;
      border-radius: 999px;
      border: 1px solid rgba(148, 163, 184, 0.36);
      background: rgba(30, 41, 59, 0.85);
      color: #cbd5e1;
      font: inherit;
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
    }
    .fp-cat-chip.active {
      background: #e11d48;
      border-color: #fda4af;
      color: #ffffff;
    }
    .fp-card {
      width: 100%;
      text-align: left;
      display: flex;
      flex-direction: column;
      gap: 5px;
      padding: 9px 10px;
      border-radius: 9px;
      border: 1px solid rgba(148, 163, 184, 0.28);
      background: rgba(30, 41, 59, 0.72);
      color: #f8fafc;
      font: inherit;
      cursor: pointer;
    }
    .fp-card:hover {
      border-color: #fb7185;
      background: rgba(51, 65, 85, 0.85);
    }
    .fp-card-top {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 8px;
    }
    .fp-card-name { font-size: 12px; font-weight: 700; color: #ffffff; line-height: 1.3; }
    .fp-mw-pill {
      flex: 0 0 auto;
      font-size: 10.5px;
      font-weight: 800;
      padding: 2px 6px;
      border-radius: 5px;
      font-variant-numeric: tabular-nums;
      background: rgba(56, 189, 248, 0.18);
      color: #7dd3fc;
      border: 1px solid rgba(56, 189, 248, 0.4);
    }
    .fp-mw-pill.load {
      background: rgba(244, 63, 94, 0.2);
      color: #fda4af;
      border-color: rgba(244, 63, 94, 0.45);
    }
    .fp-meta-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 5px;
      font-size: 10.5px;
      color: #cbd5e1;
    }
    .ticker-pill {
      display: inline-block;
      padding: 1px 6px;
      border-radius: 4px;
      font-size: 10px;
      font-weight: 800;
      background: rgba(245, 158, 11, 0.2);
      color: #fde047;
      border: 1px solid rgba(245, 158, 11, 0.45);
      letter-spacing: 0.2px;
    }
    .stage-pill {
      display: inline-block;
      padding: 1px 6px;
      border-radius: 4px;
      font-size: 10px;
      font-weight: 700;
      text-transform: uppercase;
      background: rgba(16, 185, 129, 0.18);
      color: #6ee7b7;
      border: 1px solid rgba(16, 185, 129, 0.38);
    }
    .stage-pill.paused {
      background: rgba(239, 68, 68, 0.22);
      color: #fca5a5;
      border-color: rgba(239, 68, 68, 0.55);
    }
    .swarm-stance-pill {
      display: inline-block;
      padding: 1px 5px;
      border-radius: 4px;
      font-size: 9.5px;
      font-weight: 800;
      text-transform: uppercase;
      margin-left: 4px;
    }
    .swarm-stance-pill.stable { background: rgba(16, 185, 129, 0.26); color: #6ee7b7; border: 1px solid rgba(16, 185, 129, 0.55); }
    .swarm-stance-pill.elevated { background: rgba(245, 158, 11, 0.24); color: #fde047; border: 1px solid rgba(245, 158, 11, 0.55); }
    .swarm-stance-pill.constraint { background: rgba(239, 68, 68, 0.24); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.55); }
    .swarm-stance-pill.monitor { background: rgba(148, 163, 184, 0.22); color: #e2e8f0; border: 1px solid rgba(148, 163, 184, 0.45); }
    .dep-callout {
      margin-top: 8px;
      padding: 7px 9px;
      border-radius: 7px;
      background: rgba(15, 23, 42, 0.85);
      border: 1px solid rgba(56, 189, 248, 0.32);
      border-left: 3px solid #38bdf8;
      font-size: 11px;
      color: #e2e8f0;
      line-height: 1.4;
    }
    .dep-callout.gas {
      border-color: rgba(245, 158, 11, 0.35);
      border-left-color: #f59e0b;
    }
    .dep-callout-title {
      font-size: 10px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.45px;
      color: #7dd3fc;
      margin-bottom: 3px;
    }
    .dep-callout.gas .dep-callout-title {
      color: #fde047;
    }
    .fp-statutory-box {
      margin-top: 4px;
      padding: 5px 7px;
      border-radius: 6px;
      background: rgba(15, 23, 42, 0.82);
      border: 1px solid rgba(148, 163, 184, 0.25);
      font-size: 10.8px;
      color: #f1f5f9;
      line-height: 1.35;
    }
    .gas-share-pill {
      position: fixed;
      top: 62px;
      left: 50%;
      transform: translateX(-50%);
      z-index: 8640;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 5px 12px;
      border-radius: 999px;
      background: rgba(15, 23, 42, 0.94);
      border: 1px solid rgba(245, 158, 11, 0.65);
      box-shadow: 0 8px 20px rgba(0, 0, 0, 0.65);
      color: #fde047;
      font-size: 11.5px;
      font-weight: 800;
      white-space: nowrap;
    }
    .gas-share-pill[hidden] { display: none; }

    /* Hollow double-ring Future Project map markers */
    .fp-marker-wrap {
      display: flex;
      flex-direction: column;
      align-items: center;
      pointer-events: auto;
    }
    .fp-ring-outer {
      width: 22px;
      height: 22px;
      border-radius: 50%;
      border: 2.5px dashed #fb7185;
      background: rgba(2, 6, 23, 0.88);
      box-shadow: 0 0 0 2px rgba(2, 6, 23, 0.95), 0 0 10px rgba(251, 113, 133, 0.55);
      display: flex;
      align-items: center;
      justify-content: center;
    }
    .fp-ring-inner {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      border: 2px solid #f8fafc;
      background: transparent;
    }
    .fp-ring-paused {
      border-color: #ef4444;
      background: rgba(127, 29, 29, 0.95);
      font-size: 11px;
      line-height: 1;
    }
    .fp-marker-pill {
      margin-top: 2px;
      padding: 1px 5px;
      border-radius: 4px;
      background: rgba(2, 6, 23, 0.92);
      border: 1px solid rgba(248, 250, 252, 0.42);
      color: #f8fafc;
      font-size: 9.5px;
      font-weight: 800;
      white-space: nowrap;
      box-shadow: 0 2px 6px rgba(0, 0, 0, 0.75);
    }

    /* Clickable Legend Buttons */
    .legend-row {
      width: 100%;
      min-block-size: 24px;
      padding: 2px 5px;
      border-radius: 5px;
      border: 1px solid transparent;
      background: transparent;
      color: #e2e8f0;
      font: inherit;
      font-size: 11px;
      text-align: left;
      cursor: pointer;
      display: flex;
      align-items: center;
      gap: 7px;
    }
    .legend-row:hover {
      background: rgba(56, 189, 248, 0.14);
      border-color: rgba(56, 189, 248, 0.35);
    }
    .legend-row.dimmed { opacity: 0.45; }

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

    @media (max-width: 1280px) {
      .team-topbar {
        max-width: calc(100vw - 210px);
        gap: 6px;
      }
      .global-search-wrap { min-width: 145px; flex: 0 1 190px; }
      .grid-brief-card { width: 310px; }
      .intel-side-drawer {
        top: 114px;
        right: 12px;
        width: min(350px, calc(100vw - 24px));
        max-height: calc(100vh - 196px);
      }
    }
    @media (max-width: 768px) {
      .team-topbar {
        top: 8px;
        left: 8px;
        right: 52px;
        transform: none;
        max-width: none;
        flex-wrap: wrap;
      }
      .global-search-wrap { flex: 1 1 100%; }
      .grid-brief-card {
        top: 102px;
        left: 8px;
        right: 8px;
        width: auto;
        max-width: none;
      }
      .intel-side-drawer {
        top: 102px;
        left: 8px;
        right: 8px;
        width: auto;
        max-height: calc(100vh - 180px);
      }
      .map-legend {
        bottom: 78px;
        right: 10px;
        max-width: 225px;
      }
    }
"""

TOPBAR_HTML = """  <header id="team-topbar" class="team-topbar" aria-label="Quick views and global search" hidden>
    <div class="preset-group" role="group" aria-label="Team Quick-View Presets">
      <button type="button" class="preset-pill active" id="preset-live_grid" aria-pressed="true" onclick="applyQuickViewPreset('live_grid')">⚡ Live Grid</button>
      <button type="button" class="preset-pill" id="preset-future_projects" aria-pressed="false" onclick="applyQuickViewPreset('future_projects')">🚧 Future Projects (2027–2032)</button>
      <button type="button" class="preset-pill" id="preset-gas_electric" aria-pressed="false" onclick="applyQuickViewPreset('gas_electric')">🔥 Gas–Electric Links</button>
      <button type="button" class="preset-pill" id="preset-corridor_watch" aria-pressed="false" onclick="applyQuickViewPreset('corridor_watch')">🛰️ Corridor Watch</button>
    </div>
    <div class="global-search-wrap">
      <label for="hud-global-search" class="visually-hidden">Search active stations, future projects, gas gates, and licensees</label>
      <span class="global-search-icon" aria-hidden="true">🔍</span>
      <input type="search" id="hud-global-search" class="global-search-input" placeholder="Search station, project, gate..." autocomplete="off" aria-expanded="false" aria-controls="hud-global-search-results" />
      <span id="global-search-kbd" class="global-search-kbd" aria-hidden="true">Ctrl+K</span>
      <div id="hud-global-search-results" class="global-search-results" role="listbox" aria-label="Global search results" hidden></div>
    </div>
  </header>
  <div id="gas-share-pill" class="gas-share-pill" hidden></div>"""

BRIEF_AND_DRAWER_HTML = """    <section id="grid-brief-card" class="grid-brief-card" aria-label="Live IESO Telemetry and Daily Grid Brief" hidden>
      <div class="grid-brief-head">
        <button type="button" id="grid-brief-toggle-btn" class="grid-brief-toggle" aria-expanded="true" aria-controls="grid-brief-body" onclick="toggleGridBrief()">
          <span class="grid-brief-badge">
            <span>IESO Live + AI Brief</span>
            <span id="brief-asof-badge" class="brief-asof-badge">As of --</span>
            <span id="grid-brief-stale-badge" class="grid-brief-stale" hidden>Fallback Brief</span>
          </span>
          <span id="grid-brief-arrow" aria-hidden="true">&#9662;</span>
        </button>
        <button type="button" id="brief-refresh-btn" class="brief-refresh-btn" onclick="refreshLiveBrief()" aria-label="Refresh live telemetry and daily brief">↻ Refresh</button>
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
        <div class="brief-fuel-mix-wrap" id="brief-fuel-mix-wrap">
          <div class="brief-fuel-mix-head">
            <span>Ontario Fuel Mix Share (24h Avg)</span>
            <span id="brief-fuel-asof">--</span>
          </div>
          <div class="brief-fuel-bar" id="brief-fuel-bar" aria-hidden="true"></div>
          <div class="brief-fuel-labels" id="brief-fuel-labels">Awaiting weekday 08:15 UTC fuel-mix ingest</div>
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
          <span>MON-FRI 08:15 UTC • Workers AI</span>
        </div>
      </div>
    </section>

    <aside id="intel-side-drawer" class="intel-side-drawer" aria-label="Future Projects and Corridor Operational Drivers Drawer" hidden>
      <div class="intel-drawer-head">
        <h2 id="intel-drawer-title" class="intel-drawer-title">Future Projects</h2>
        <button type="button" id="intel-drawer-close" class="intel-close-btn" onclick="closeIntelDrawer()" aria-label="Close intelligence drawer">✕ Close</button>
      </div>
      <div id="intel-drawer-body" class="intel-drawer-body"></div>
    </aside>"""

LEGEND_HTML = """    <section id="map-legend" class="map-legend" aria-label="Interactive map legend">
      <button type="button" id="legend-toggle-btn" class="legend-toggle-btn" aria-expanded="true" aria-controls="legend-body" onclick="toggleLegend()">
        <span>Map Legend (Click to Toggle)</span>
        <span id="legend-arrow" aria-hidden="true">&#9662;</span>
      </button>
      <div id="legend-body" class="legend-body">
        <div class="legend-group-title">Lines &amp; Corridors</div>
        <button type="button" class="legend-row" data-legend-key="lines" aria-pressed="true" onclick="handleLegendClick('lines', this)"><span class="legend-swatch"><span class="legend-line" style="border-color:#bae6fd;"></span></span><span>765 / 735 / 500 kV HV Spine</span></button>
        <button type="button" class="legend-row" data-legend-key="hvdc" aria-pressed="true" onclick="handleLegendClick('hvdc', this)"><span class="legend-swatch"><span class="legend-line" style="border-color:#e879f9; border-top-style:dashed;"></span></span><span>HVDC Intertie</span></button>
        <button type="button" class="legend-row" data-legend-key="tcMainline" aria-pressed="false" onclick="handleLegendClick('tcMainline', this)"><span class="legend-swatch"><span class="legend-line" style="border-color:#f59e0b;"></span></span><span>TC Canadian Mainline (14,123 km)</span></button>
        <button type="button" class="legend-row" data-legend-key="enbridge" aria-pressed="false" onclick="handleLegendClick('enbridge', this)"><span class="legend-swatch"><span class="legend-line" style="border-color:#10b981; border-top-style:dashed;"></span></span><span>Enbridge Gas Corridors</span></button>
        <button type="button" class="legend-row" data-legend-key="futureProjects" aria-pressed="false" onclick="handleLegendClick('futureProjects', this)"><span class="legend-swatch"><span class="legend-line" style="border-color:#fb7185; border-top-style:dashed;"></span></span><span>Future Projects (2027–2032)</span></button>
        <div class="legend-group-title">Assets</div>
        <button type="button" class="legend-row" data-legend-key="gas" aria-pressed="true" onclick="handleLegendClick('gas', this)"><span class="legend-swatch"><span class="legend-dot" style="background:#f97316;"></span></span><span>Gas Plant (Orange)</span></button>
        <button type="button" class="legend-row" data-legend-key="hydroNuclear" aria-pressed="true" onclick="handleLegendClick('hydroNuclear', this)"><span class="legend-swatch"><span class="legend-dot" style="background:#06b6d4;"></span></span><span>Hydro / <span style="color:#c084fc;">Nuclear</span> Plant</span></button>
        <button type="button" class="legend-row" data-legend-key="substations" aria-pressed="true" onclick="handleLegendClick('substations', this)"><span class="legend-swatch"><span class="legend-diamond"></span></span><span>Bulk Substation</span></button>
        <button type="button" class="legend-row" data-legend-key="datacenters" aria-pressed="true" onclick="handleLegendClick('datacenters', this)"><span class="legend-swatch" aria-hidden="true">🖥️</span><span>Hyperscale Datacenter</span></button>
      </div>
    </section>"""

AUTH_JS_BLOCK = """    // =========================================================================
    // DECOUPLED WORKER DATA & SERVER-SIDE PIN AUTH (Step 5: Topology + Live)
    // =========================================================================
    let PLANTS_DATA = { type: 'FeatureCollection', features: [] };
    let LINES_DATA = { type: 'FeatureCollection', features: [] };
    let SUBSTATIONS_DATA = { type: 'FeatureCollection', features: [] };
    let DATACENTERS_DATA = { type: 'FeatureCollection', features: [] };
    let ENBRIDGE_DATA = { type: 'FeatureCollection', features: [] };
    let TC_MAINLINE_DATA = { type: 'FeatureCollection', features: [] };
    let FUTURE_PROJECTS_DATA = { type: 'FeatureCollection', features: [] };
    let LIVE_STATE = null;
    let SNAPSHOT_META = null;
    const FEATURE_LAYER_REFS = new Map();

    const CA_PROVINCES = new Set(['QC', 'ON', 'AB', 'BC', 'MB', 'SK', 'NB', 'NS', 'NL', 'PE', 'NT', 'NU', 'YT']);

    function escHtml(val) {
      return String(val ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }

    const OPERATOR_SITE_RULES = [
      [/hydro[-\\s]quebec/, 'https://www.hydroquebec.com/generation/generating-stations.html'],
      [/ontario power generation|\\bopg\\b|atura power/, 'https://www.opg.com/'],
      [/hydro one/, 'https://www.hydroone.com/'],
      [/bruce power/, 'https://www.brucepower.com/'],
      [/enbridge/, 'https://www.enbridge.com/'],
      [/tc energy|transcanada/, 'https://www.tcenergy.com/'],
      [/cameco/, 'https://www.cameco.com/'],
      [/new york power authority|\\bnypa\\b/, 'https://www.nypa.gov/'],
      [/con\\s*edison|consolidated edison/, 'https://www.coned.com/'],
      [/national grid/, 'https://www.nationalgridus.com/'],
      [/constellation/, 'https://www.constellationenergy.com/'],
      [/nextera/, 'https://www.nexteraenergy.com/'],
      [/brookfield/, 'https://bep.brookfield.com/'],
      [/boralex/, 'https://www.boralex.com/'],
      [/innergex/, 'https://www.innergex.com/'],
      [/northland power/, 'https://www.northlandpower.com/'],
      [/transalta/, 'https://transalta.com/'],
      [/capital power/, 'https://www.capitalpower.com/'],
      [/eversource/, 'https://www.eversource.com/'],
      [/avangrid/, 'https://www.avangrid.com/'],
      [/\\bpseg\\b/, 'https://corporate.pseg.com/'],
      [/dominion/, 'https://www.dominionenergy.com/'],
      [/duke energy/, 'https://www.duke-energy.com/'],
      [/bc hydro/, 'https://www.bchydro.com/'],
      [/manitoba hydro/, 'https://www.hydro.mb.ca/'],
      [/nb power/, 'https://www.nbpower.com/'],
      [/\\baws\\b|amazon/, 'https://aws.amazon.com/about-aws/global-infrastructure/'],
      [/microsoft|azure/, 'https://datacenters.microsoft.com/'],
      [/google/, 'https://www.google.com/about/datacenters/'],
      [/\\bmeta\\b/, 'https://datacenters.atmeta.com/'],
      [/equinix/, 'https://www.equinix.com/data-centers'],
      [/digital realty/, 'https://www.digitalrealty.com/data-centers']
    ];

    function getOfficialSiteUrl(asset) {
      const direct = [asset?.source_url, asset?.website, asset?.url]
        .map(v => typeof v === 'string' ? v.trim() : '')
        .find(v => /^https?:\\/\\//i.test(v));
      if (direct) return direct;

      const targetRaw = String(asset?.operator || asset?.proponent || asset?.name || '').trim();
      const targetNorm = targetRaw.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase();
      if (targetNorm) {
        for (const [re, siteUrl] of OPERATOR_SITE_RULES) {
          if (re.test(targetNorm)) return siteUrl;
        }
      }

      const query = [asset?.name, asset?.operator || asset?.proponent, 'official']
        .map(v => String(v || '').trim())
        .filter(Boolean)
        .join(' ');
      return `https://www.google.com/search?q=${encodeURIComponent(query)}`;
    }

    function sanitizeGovText(raw) {
      let s = String(raw || '').replace(/\\s+/g, ' ').trim();
      if (!s) return '';
      s = s.replace(/\\s*\\((?:[A-Z0-9]{1,5}(?:\\.[A-Z]{1,3})?)(?:\\s*[,;/]\\s*[A-Z0-9]{1,5}(?:\\.[A-Z]{1,3})?)*\\)/g, '');
      s = s.replace(/,\\s*(?:TRP\\.TO|ENB\\.TO|CPX\\.TO|FTS\\.TO|CCO\\.TO|H\\.TO|TA\\.TO|NPI\\.TO|8031\\.T|GEV|CEG|VST|CCJ|TRP|ENB)\\b/g, '');
      s = s.replace(/\\b(?:TRP\\.TO|ENB\\.TO|CPX\\.TO|FTS\\.TO|CCO\\.TO|H\\.TO|TA\\.TO|NPI\\.TO|8031\\.T)\\b/g, '');
      return s.replace(/\\s{2,}/g, ' ').replace(/\\(\\s*\\)/g, '').trim();
    }

    function translateGridStatus(rawStance) {
      const k = String(rawStance || 'neutral').toLowerCase();
      if (k === 'bullish') return { cls: 'stable', label: 'Stable' };
      if (k === 'watch') return { cls: 'elevated', label: 'Elevated Risk' };
      if (k === 'caution') return { cls: 'constraint', label: 'Constraint' };
      return { cls: 'monitor', label: 'Monitor' };
    }

    function buildDownstreamLinksHtml(p) {
      const list = Array.isArray(p?.downstream_power_plants) ? p.downstream_power_plants : [];
      const summary = sanitizeGovText(p?.gas_electric_links || '');
      if (!list.length && !summary) return '';
      const cleanItems = list.map(item => `<li>${escHtml(sanitizeGovText(item))}</li>`).join('');
      return `
        <div class="dep-callout gas">
          <div class="dep-callout-title">Downstream Gas–Electric Links</div>
          ${summary ? `<div style="margin-bottom:4px;">${escHtml(summary)}</div>` : ''}
          ${cleanItems ? `<ul style="margin:2px 0 0 15px; padding:0; color:#cbd5e1;">${cleanItems}</ul>` : ''}
        </div>`;
    }

    function buildFacilityActionsHtml(lat, lon, assetOrName, operatorOpt) {
      const latNum = Number(lat);
      const lonNum = Number(lon);
      if (!Number.isFinite(latNum) || !Number.isFinite(lonNum)) return '';
      const asset = (assetOrName && typeof assetOrName === 'object')
        ? assetOrName
        : { name: assetOrName || '', operator: operatorOpt || '' };
      const latS = latNum.toFixed(6);
      const lonS = lonNum.toFixed(6);
      const satUrl = `https://www.google.com/maps/@?api=1&map_action=map&center=${latS},${lonS}&zoom=17&basemap=satellite`;
      const panoUrl = `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${latS},${lonS}`;
      const officialUrl = getOfficialSiteUrl(asset);
      const officialLabel = asset?.source_url ? 'Official Regulatory Record' : 'Official Site';
      const osmUrl = `https://www.openstreetmap.org/?mlat=${latS}&mlon=${lonS}#map=16/${latS}/${lonS}`;
      return `
        <div class="facility-actions">
          <a class="facility-act-btn" href="${satUrl}" target="_blank" rel="noopener noreferrer">Satellite</a>
          <a class="facility-act-btn" href="${panoUrl}" target="_blank" rel="noopener noreferrer">Street View</a>
          <a class="facility-act-btn" href="${officialUrl}" target="_blank" rel="noopener noreferrer">${officialLabel}</a>
          <a class="facility-act-btn" href="${osmUrl}" target="_blank" rel="noopener noreferrer">OSM</a>
        </div>`;
    }

    function hydrateSplitPayloads(topo, live) {
      LIVE_STATE = live || {};
      SNAPSHOT_META = {
        updated_at: live?.generated_at || topo?.generated_at,
        counts: { ...(topo?.counts || {}), ...(live?.counts || {}) },
        telemetry: live?.telemetry || null,
        daily_brief: live?.daily_brief || null,
        swarm_scores: Array.isArray(live?.swarm_scores) ? live.swarm_scores : []
      };

      const rows = Array.isArray(topo?.plants) ? topo.plants : [];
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
              unit_count: Number(r.unit_count || 1),
              fuel: r.fuel || 'other',
              status: r.status || 'operating',
              operator: r.operator || '',
              owners: r.owners || '',
              tickers: r.tickers || '',
              notes: r.notes || '',
              state: region,
              state_name: region,
              country: country,
              corridor: r.corridor || 'NA-GRID'
            }
          };
        })
      };
      LINES_DATA = { type: 'FeatureCollection', features: Array.isArray(topo?.transmission_lines) ? topo.transmission_lines : [] };
      SUBSTATIONS_DATA = { type: 'FeatureCollection', features: Array.isArray(topo?.substations) ? topo.substations : [] };
      DATACENTERS_DATA = { type: 'FeatureCollection', features: Array.isArray(topo?.datacenters) ? topo.datacenters : [] };
      ENBRIDGE_DATA = topo?.enbridge && Array.isArray(topo.enbridge.features)
        ? topo.enbridge
        : { type: 'FeatureCollection', features: [] };
      TC_MAINLINE_DATA = topo?.tc_mainline && Array.isArray(topo.tc_mainline.features)
        ? topo.tc_mainline
        : { type: 'FeatureCollection', features: [] };
      FUTURE_PROJECTS_DATA = topo?.future_projects && Array.isArray(topo.future_projects.features)
        ? topo.future_projects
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

    function renderGridBriefCard(live) {
      const card = document.getElementById('grid-brief-card');
      if (!card || !live) return;

      const tel = live.telemetry || {};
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

      const fm = tel.fuel_mix || null;
      const fmBar = document.getElementById('brief-fuel-bar');
      const fmLabels = document.getElementById('brief-fuel-labels');
      const fmAsof = document.getElementById('brief-fuel-asof');
      if (fm && fm.share_pct && fmBar && fmLabels) {
        const parts = [
          { key: 'nuclear', label: 'Nuclear', col: '#a855f7' },
          { key: 'gas', label: 'Gas', col: '#f97316' },
          { key: 'hydro', label: 'Hydro', col: '#06b6d4' },
          { key: 'wind', label: 'Wind', col: '#14b8a6' },
          { key: 'solar', label: 'Solar', col: '#eab308' }
        ];
        fmBar.innerHTML = parts
          .filter(p => Number(fm.share_pct[p.key] || 0) > 0)
          .map(p => `<div class="brief-fuel-seg" style="width:${Number(fm.share_pct[p.key])}%; background:${p.col};" title="${p.label}: ${fm.share_pct[p.key]}%"></div>`)
          .join('');
        fmLabels.innerHTML = parts.slice(0, 4)
          .map(p => `<span><span style="color:${p.col}; font-weight:800;">●</span> ${p.label} <strong>${Number(fm.share_pct[p.key] || 0).toFixed(1)}%</strong></span>`)
          .join('');
        if (fmAsof) fmAsof.textContent = fm.obs_date ? `${fm.obs_date}${fm.carried_forward ? ' (LKG)' : ''}` : '--';
      } else if (fmLabels) {
        if (fmBar) fmBar.innerHTML = '<div class="brief-fuel-seg" style="width:100%; background:rgba(148,163,184,0.28);"></div>';
        fmLabels.textContent = 'Fuel mix updates on next weekday 08:15 UTC run.';
        if (fmAsof) fmAsof.textContent = tel.obs_date || '--';
      }

      const brief = live.daily_brief;
      const aiSection = document.getElementById('brief-ai-section');
      const staleBadge = document.getElementById('grid-brief-stale-badge');
      const asofBadge = document.getElementById('brief-asof-badge');
      const obsDate = tel.obs_date || brief?.brief_date || String(live.generated_at || '').slice(0, 10) || '--';
      if (asofBadge) asofBadge.textContent = `As of ${obsDate}`;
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
        const ts = String(live.generated_at || tel.obs_date || '').replace('T', ' ').slice(0, 16);
        footerEl.textContent = ts ? `Synced ${ts} UTC` : 'Synced';
      }

      card.hidden = false;
      if (window.innerWidth <= 1024) {
        toggleGridBrief(false);
      } else {
        toggleGridBrief(true);
      }
    }

    async function refreshLiveBrief() {
      const btn = document.getElementById('brief-refresh-btn');
      if (btn) {
        btn.disabled = true;
        btn.textContent = '↻ Syncing...';
      }
      try {
        const res = await fetch('/api/live', { credentials: 'same-origin' });
        if (res.status === 401) {
          await lockHUD();
          return;
        }
        if (!res.ok) throw new Error(`live_http_${res.status}`);
        const live = await res.json();
        LIVE_STATE = live;
        if (SNAPSHOT_META) {
          SNAPSHOT_META.updated_at = live.generated_at;
          SNAPSHOT_META.telemetry = live.telemetry;
          SNAPSHOT_META.daily_brief = live.daily_brief;
          SNAPSHOT_META.swarm_scores = live.swarm_scores || [];
        }
        renderGridBriefCard(live);
        renderSwarmDockBadges();
        if (typeof currentIntelMode !== 'undefined' && currentIntelMode === 'swarm') {
          openSwarmDriversDrawer(activeSwarmCorridorId || null);
        }
        if (typeof announceStatus === 'function') {
          announceStatus('Live IESO telemetry and daily grid brief refreshed');
        }
      } catch (e) {
        if (typeof announceStatus === 'function') {
          announceStatus('Failed to refresh live grid brief');
        }
      } finally {
        if (btn) {
          btn.disabled = false;
          btn.textContent = '↻ Refresh';
        }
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

    async function loadProtectedHudData() {
      const [topoRes, liveRes] = await Promise.all([
        fetch('/api/topology', { credentials: 'same-origin' }),
        fetch('/api/live', { credentials: 'same-origin' })
      ]);
      if (topoRes.status === 401 || liveRes.status === 401) return false;
      if (!topoRes.ok) throw new Error(`topology_http_${topoRes.status}`);
      if (!liveRes.ok) throw new Error(`live_http_${liveRes.status}`);
      const [topo, live] = await Promise.all([topoRes.json(), liveRes.json()]);
      hydrateSplitPayloads(topo, live);

      overlay.classList.add('unlocked');
      if (overlay.close) {
        try { overlay.close(); } catch(e) {}
      }
      const topbar = document.getElementById('team-topbar');
      if (topbar) topbar.hidden = false;

      initMap();
      applyQuickViewPreset('live_grid');
      renderGridBriefCard(live);
      renderSwarmDockBadges();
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
          feedback.textContent = "✓ ACCESS GRANTED • LOADING TOPOLOGY + LIVE STATE...";
          const ok = await loadProtectedHudData();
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
      TC_MAINLINE_DATA = { type: 'FeatureCollection', features: [] };
      FUTURE_PROJECTS_DATA = { type: 'FeatureCollection', features: [] };
      LIVE_STATE = null;
      SNAPSHOT_META = null;
      FEATURE_LAYER_REFS.clear();
      const topbar = document.getElementById('team-topbar');
      if (topbar) topbar.hidden = true;
      const briefCard = document.getElementById('grid-brief-card');
      if (briefCard) briefCard.hidden = true;
      const intelDrawer = document.getElementById('intel-side-drawer');
      if (intelDrawer) intelDrawer.hidden = true;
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
        const authed = await loadProtectedHudData();
        if (!authed && overlay.showModal && !overlay.open) {
          try { overlay.showModal(); } catch(e) {}
        }
      } catch (e) {
        if (overlay.showModal && !overlay.open) {
          try { overlay.showModal(); } catch(err) {}
        }
      }
    });"""

TEAM_JS_HELPERS = """
    // =========================================================================
    // STEP 5: QUICK-VIEW PRESETS, CTRL+K SEARCH, DARK-HALO RENDERERS, DRAWERS & SWARM
    // =========================================================================
    let activeQuickViewPreset = 'live_grid';
    let plantDimFactor = 1.0;
    let gasHighlightMode = false;
    let currentIntelMode = null;
    let currentFutureCategory = 'all';
    let activeSwarmCorridorId = null;
    let hifldAbortCtrl = null;
    let hifldMoveTimer = null;

    const CORRIDOR_TO_SWARM_IDS = {
      enb: ['enbridge-mainline', 'enb-mainline', 'dawn-parkway'],
      qc_ny: ['qc-ny-chpe', 'qc-ny'],
      on_nyiso: ['ontario-nuclear', 'on-nyiso'],
      midwest: ['midwest-miso', 'midwest'],
      west: ['west-intertie', 'ab-bc'],
      atlantic: ['atlantic-maritime', 'atlantic']
    };

    function findSwarmScoreForCorridor(corridorKey) {
      const scores = Array.isArray(LIVE_STATE?.swarm_scores) ? LIVE_STATE.swarm_scores : [];
      if (!scores.length) return null;
      const aliases = CORRIDOR_TO_SWARM_IDS[corridorKey] || [corridorKey];
      for (const sc of scores) {
        const id = String(sc.corridor_id || '').toLowerCase();
        if (aliases.some(a => id === a || id.includes(a) || a.includes(id))) return sc;
      }
      return null;
    }

    function renderSwarmDockBadges() {
      const strip = document.getElementById('pierre-pills-strip');
      if (!strip) return;
      strip.querySelectorAll('.swarm-dock-badge').forEach(el => el.remove());

      const pills = strip.querySelectorAll('.pierre-pill');
      pills.forEach(btn => {
        const onclickAttr = btn.getAttribute('onclick') || '';
        const m = onclickAttr.match(/navigateCorridor\\(this,\\s*'([^']+)'\\)/);
        if (!m) return;
        const cKey = m[1];
        const sc = findSwarmScoreForCorridor(cKey);
        if (!sc) return;

        const span = document.createElement('span');
        span.className = 'swarm-dock-badge';
        const gs = translateGridStatus(sc.stance);
        const stressIdx = Math.round(Number(sc.risk_score || 0));
        const resIdx = Math.round(Number(sc.opportunity_score || 0));
        span.innerHTML = `<span class="swarm-stance-pill ${gs.cls}">${escHtml(gs.label)} · Stress ${stressIdx} · Resilience ${resIdx}</span>`;
        btn.appendChild(span);
      });
    }

    function syncSidebarLayerSwitches() {
      const mapIds = [
        ['plants', 'sw-plants'],
        ['lines', 'sw-lines'],
        ['substations', 'sw-substations'],
        ['datacenters', 'sw-datacenters'],
        ['enbridge', 'sw-enbridge'],
        ['tcMainline', 'sw-tc-mainline'],
        ['futureProjects', 'sw-future-projects'],
        ['liveHifld', 'sw-live-hifld']
      ];
      for (const [key, id] of mapIds) {
        const el = document.getElementById(id);
        if (!el) continue;
        const on = !!filterState.master[key];
        el.classList.toggle('active', on);
        el.setAttribute('aria-pressed', String(on));
        const lbl = el.querySelector('span:last-child');
        if (lbl) lbl.textContent = on ? 'ON' : 'OFF';
      }

      document.querySelectorAll('#legend-body .legend-row').forEach(btn => {
        const k = btn.getAttribute('data-legend-key');
        let on = true;
        if (k === 'lines') on = !!filterState.master.lines;
        else if (k === 'hvdc') on = !!filterState.master.lines && !!filterState.voltages.hvdc;
        else if (k === 'tcMainline') on = !!filterState.master.tcMainline;
        else if (k === 'enbridge') on = !!filterState.master.enbridge;
        else if (k === 'futureProjects') on = !!filterState.master.futureProjects;
        else if (k === 'gas') on = !!filterState.master.plants && !!filterState.fuels.gas;
        else if (k === 'hydroNuclear') on = !!filterState.master.plants && (!!filterState.fuels.hydro || !!filterState.fuels.nuclear);
        else if (k === 'substations') on = !!filterState.master.substations;
        else if (k === 'datacenters') on = !!filterState.master.datacenters;
        btn.setAttribute('aria-pressed', String(on));
        btn.classList.toggle('dimmed', !on);
      });
    }

    function closeIntelDrawer() {
      currentIntelMode = null;
      const drawer = document.getElementById('intel-side-drawer');
      if (drawer) drawer.hidden = true;
    }

    function applyQuickViewPreset(presetKey) {
      activeQuickViewPreset = presetKey;
      document.querySelectorAll('.preset-pill').forEach(btn => {
        const act = btn.id === `preset-${presetKey}`;
        btn.classList.toggle('active', act);
        btn.setAttribute('aria-pressed', String(act));
      });

      clearCorridorSpotlight();
      gasHighlightMode = false;
      plantDimFactor = 1.0;

      if (presetKey === 'live_grid') {
        filterState.master.plants = true;
        filterState.master.lines = true;
        filterState.master.substations = true;
        filterState.master.datacenters = true;
        filterState.master.enbridge = false;
        filterState.master.tcMainline = false;
        filterState.master.futureProjects = false;
        closeIntelDrawer();
      } else if (presetKey === 'future_projects') {
        filterState.master.plants = true;
        filterState.master.lines = true;
        filterState.master.substations = false;
        filterState.master.datacenters = false;
        filterState.master.enbridge = false;
        filterState.master.tcMainline = false;
        filterState.master.futureProjects = true;
        plantDimFactor = 0.40;
        openFutureProjectsDrawer('all');
      } else if (presetKey === 'gas_electric') {
        filterState.master.plants = true;
        filterState.master.lines = true;
        filterState.master.substations = false;
        filterState.master.datacenters = false;
        filterState.master.enbridge = true;
        filterState.master.tcMainline = true;
        filterState.master.futureProjects = false;
        gasHighlightMode = true;
        closeIntelDrawer();
      } else if (presetKey === 'corridor_watch') {
        filterState.master.plants = true;
        filterState.master.lines = true;
        filterState.master.substations = true;
        filterState.master.datacenters = true;
        filterState.master.enbridge = true;
        filterState.master.tcMainline = true;
        filterState.master.futureProjects = false;
        if (LIVE_STATE) renderGridBriefCard(LIVE_STATE);
        openSwarmDriversDrawer(null);
      }

      const gasPill = document.getElementById('gas-share-pill');
      if (gasPill) {
        if (presetKey === 'gas_electric') {
          const gShare = LIVE_STATE?.telemetry?.fuel_mix?.share_pct?.gas;
          gasPill.textContent = Number.isFinite(Number(gShare))
            ? `🔥 Ontario Gas Share: ${Number(gShare).toFixed(1)}%`
            : '🔥 Ontario Gas Share: Awaiting 08:15 UTC Ingest';
          gasPill.hidden = false;
        } else {
          gasPill.hidden = true;
        }
      }

      syncSidebarLayerSwitches();
      renderAllLayers();
      if (presetKey === 'corridor_watch') {
        const firstScore = (LIVE_STATE?.swarm_scores || [])[0];
        const cid = String(firstScore?.corridor_id || '').toLowerCase();
        if (cid.includes('enbridge')) applyCorridorSpotlight('enb');
        else if (cid.includes('qc')) applyCorridorSpotlight('qc_ny');
        else applyCorridorSpotlight('on_nyiso');
      }
      announceStatus(`Activated quick-view preset ${presetKey.replace('_', ' ')}`);
    }

    function openFutureProjectsDrawer(cat = 'all') {
      currentIntelMode = 'future';
      currentFutureCategory = cat;
      const drawer = document.getElementById('intel-side-drawer');
      const title = document.getElementById('intel-drawer-title');
      const body = document.getElementById('intel-drawer-body');
      const briefCard = document.getElementById('grid-brief-card');
      if (briefCard && !briefCard.hidden && window.innerWidth <= 1280) toggleGridBrief(false);
      if (!drawer || !body) return;

      const feats = Array.isArray(FUTURE_PROJECTS_DATA?.features) ? FUTURE_PROJECTS_DATA.features : [];
      const catMatch = (f) => {
        const c = f?.properties?.category || '';
        if (cat === 'all') return true;
        if (cat === 'nuclear') return c === 'nuclear';
        if (cat === 'gas') return c === 'gas_pipeline';
        if (cat === 'grid') return c === 'transmission' || c === 'generation_storage';
        if (cat === 'datacenters') return c === 'datacenter_load';
        return true;
      };

      const sorted = feats
        .filter(catMatch)
        .slice()
        .sort((a, b) => Math.abs(Number(b?.properties?.mw_delta || 0)) - Math.abs(Number(a?.properties?.mw_delta || 0)));

      if (title) title.textContent = `Future Projects (${sorted.length}) • 2027–2032`;

      const chips = [
        ['all', 'All'],
        ['nuclear', 'Nuclear'],
        ['gas', 'Gas'],
        ['grid', 'Grid'],
        ['datacenters', 'Datacenters']
      ].map(([k, lbl]) =>
        `<button type="button" class="fp-cat-chip ${cat === k ? 'active' : ''}" aria-pressed="${cat === k}" onclick="openFutureProjectsDrawer('${k}')">${lbl}</button>`
      ).join('');

      const cardsHtml = sorted.map((f) => {
        const p = f.properties || {};
        const mwDelta = Number(p.mw_delta || 0);
        const isLoad = mwDelta < 0;
        const mwTag = mwDelta !== 0
          ? `${mwDelta > 0 ? '+' : ''}${Math.round(mwDelta).toLocaleString()} MW`
          : (p.capacity_note ? p.capacity_note.slice(0, 24) : 'Gas Capacity');
        const pausedCls = p.stage === 'paused' ? 'paused' : '';
        const warnIcon = p.stage === 'paused' ? '⏸ ' : '';
        const statText = p.statutory_status || String(p.stage || '').replace(/_/g, ' ');
        const asOfDate = String(p.updated_at || '').slice(0, 10) || '--';
        return `
          <div class="fp-card" role="button" tabindex="0" onclick="focusMapFeature('future', '${escHtml(p.id)}')" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();focusMapFeature('future','${escHtml(p.id)}');}">
            <div class="fp-card-top">
              <span class="fp-card-name">${warnIcon}${escHtml(p.name)}</span>
              <span class="fp-mw-pill ${isLoad ? 'load' : ''}">${escHtml(mwTag)}</span>
            </div>
            <div class="fp-meta-row">
              <span class="stage-pill ${pausedCls}">${escHtml(String(p.stage || '').replace(/_/g, ' '))}</span>
              ${p.regulator_name ? `<span>${escHtml(p.regulator_name)}</span>` : ''}
              <span>• Target ${escHtml(p.target_year || 'TBD')}</span>
            </div>
            <div class="fp-statutory-box">${escHtml(statText)}</div>
            <div class="fp-meta-row">
              <span>Licensee: ${escHtml(p.proponent)}</span>
              <span style="color:#94a3b8;">Data As Of ${escHtml(asOfDate)}</span>
              <a href="${escHtml(p.source_url)}" target="_blank" rel="noopener noreferrer" onclick="event.stopPropagation()" style="color:#7dd3fc; font-weight:700; margin-left:auto;">Official Regulatory / Operator Record ↗</a>
            </div>
          </div>`;
      }).join('');

      body.innerHTML = `<div class="fp-cat-bar" role="group" aria-label="Future project categories">${chips}</div>${cardsHtml || '<div style="color:#94a3b8; font-size:12px;">No projects in category.</div>'}`;
      drawer.hidden = false;
    }

    function openSwarmDriversDrawer(focusCorridorId = null) {
      currentIntelMode = 'swarm';
      activeSwarmCorridorId = focusCorridorId;
      const drawer = document.getElementById('intel-side-drawer');
      const title = document.getElementById('intel-drawer-title');
      const body = document.getElementById('intel-drawer-body');
      if (!drawer || !body) return;

      const scores = Array.isArray(LIVE_STATE?.swarm_scores) ? LIVE_STATE.swarm_scores : [];
      if (title) title.textContent = `Corridor Operational Drivers (${scores.length})`;

      const brief = LIVE_STATE?.daily_brief;
      const briefSummaryHtml = brief ? `
        <div class="fp-card" style="cursor:default; border-color:rgba(56,189,248,0.42);">
          <div style="font-size:10.5px; font-weight:800; color:#38bdf8; text-transform:uppercase;">Weekday Grid Brief • Data As Of ${escHtml(LIVE_STATE?.telemetry?.obs_date || brief.brief_date || '--')}</div>
          <div style="font-size:12px; font-weight:700; color:#fff;">${escHtml(brief.headline)}</div>
          <div style="font-size:11px; color:#cbd5e1;">${escHtml(brief.intertie_corridor_watch)}</div>
        </div>` : '';

      const cardsHtml = scores.map(sc => {
        const gs = translateGridStatus(sc.stance);
        const drivers = Array.isArray(sc.drivers) ? sc.drivers : [];
        const focused = focusCorridorId && sc.corridor_id === focusCorridorId;
        return `
          <div class="fp-card" style="cursor:default; ${focused ? 'border-color:#38bdf8; background:rgba(3,105,161,0.22);' : ''}">
            <div class="fp-card-top">
              <span class="fp-card-name">${escHtml(sc.corridor_name || sc.corridor_id)}</span>
              <span class="swarm-stance-pill ${gs.cls}">${escHtml(gs.label)}</span>
            </div>
            <div class="fp-meta-row">
              <span style="color:#fda4af; font-weight:800;">Corridor Stress ${Math.round(Number(sc.risk_score || 0))}/100</span>
              <span>•</span>
              <span style="color:#6ee7b7; font-weight:800;">System Resilience ${Math.round(Number(sc.opportunity_score || 0))}/100</span>
              <span style="margin-left:auto; color:#94a3b8;">As of ${escHtml(String(sc.updated_at || '').slice(0, 10))}</span>
            </div>
            <div style="font-size:11.5px; color:#e2e8f0; line-height:1.35;">${escHtml(sc.summary)}</div>
            ${drivers.length ? `<ul style="margin:2px 0 0 16px; padding:0; font-size:11px; color:#cbd5e1; line-height:1.35;">${drivers.map(d => `<li>${escHtml(sanitizeGovText(d))}</li>`).join('')}</ul>` : ''}
          </div>`;
      }).join('');

      body.innerHTML = `${briefSummaryHtml}${cardsHtml || '<div style="color:#94a3b8; font-size:12px;">No corridor operational assessments published yet.</div>'}`;
      drawer.hidden = false;
    }

    function handleLegendClick(key, btnEl) {
      if (key === 'lines') {
        filterState.master.lines = !filterState.master.lines;
      } else if (key === 'hvdc') {
        filterState.voltages.hvdc = !filterState.voltages.hvdc;
        if (filterState.voltages.hvdc) filterState.master.lines = true;
      } else if (key === 'tcMainline') {
        filterState.master.tcMainline = !filterState.master.tcMainline;
      } else if (key === 'enbridge') {
        filterState.master.enbridge = !filterState.master.enbridge;
      } else if (key === 'futureProjects') {
        filterState.master.futureProjects = !filterState.master.futureProjects;
        plantDimFactor = filterState.master.futureProjects ? 0.40 : 1.0;
      } else if (key === 'gas') {
        filterState.fuels.gas = !filterState.fuels.gas;
        if (filterState.fuels.gas) filterState.master.plants = true;
      } else if (key === 'hydroNuclear') {
        const target = !(filterState.fuels.hydro && filterState.fuels.nuclear);
        filterState.fuels.hydro = target;
        filterState.fuels.nuclear = target;
        if (target) filterState.master.plants = true;
      } else if (key === 'substations') {
        filterState.master.substations = !filterState.master.substations;
      } else if (key === 'datacenters') {
        filterState.master.datacenters = !filterState.master.datacenters;
      }

      syncSidebarLayerSwitches();
      renderAllLayers();
      announceStatus(`Toggled legend item ${key}`);
    }

    function renderTcMainline() {
      if (!layers.tcMainlineLines || !layers.tcMainlineHubs) return;
      layers.tcMainlineLines.clearLayers();
      layers.tcMainlineHubs.clearLayers();
      if (!filterState.master.tcMainline || !TC_MAINLINE_DATA || !TC_MAINLINE_DATA.features) return;

      const lines = TC_MAINLINE_DATA.features.filter(f => f.geometry && f.geometry.type !== 'Point');
      if (lines.length) {
        L.geoJSON({ type: 'FeatureCollection', features: lines }, {
          style: f => ({
            color: '#020617',
            weight: Number(f.properties?.stroke_width || 3.4) + 3.8,
            opacity: 0.9,
            interactive: false
          })
        }).addTo(layers.tcMainlineLines);

        L.geoJSON({ type: 'FeatureCollection', features: lines }, {
          style: f => ({
            color: f.properties?.stroke || '#f59e0b',
            weight: Number(f.properties?.stroke_width || 3.4),
            opacity: 0.95,
            lineCap: 'round',
            lineJoin: 'round'
          }),
          onEachFeature: (f, layer) => {
            const p = f.properties || {};
            const coords = f.geometry?.coordinates || [];
            const mid = coords.length ? coords[Math.floor(coords.length / 2)] : [0, 0];
            FEATURE_LAYER_REFS.set(`tc:${p.id}`, { layer, latlng: [mid[1], mid[0]] });
            const actionsHtml = buildFacilityActionsHtml(mid[1], mid[0], p);
            layer.bindPopup(`
              <div style="font-family:inherit;">
                <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                  <span>🔥</span><strong style="font-size:13px; color:#fff;">${escHtml(p.name)}</strong>
                </div>
                <div style="display:grid; grid-template-columns:auto 1fr; gap:4px 8px; font-size:11px;">
                  <span style="color:#94a3b8;">System:</span><span style="color:#fde047; font-weight:700;">${escHtml(p.system)}</span>
                  <span style="color:#94a3b8;">Licensee / Operator:</span><span style="color:#f1f5f9;">${escHtml(p.operator || p.owners)}</span>
                  ${p.owners ? `<span style="color:#94a3b8;">Corporate Ownership:</span><span style="color:#cbd5e1;">${escHtml(p.owners)}</span>` : ''}
                  <span style="color:#94a3b8;">Capacity:</span><span style="color:#38bdf8; font-weight:700;">${escHtml(p.capacity || 'CER Group 1')}</span>
                  <span style="color:#94a3b8;">Status:</span><span style="color:#10b981; font-weight:700;">● ${escHtml(p.status || 'Operational')}</span>
                </div>
                ${p.description ? `<p style="margin-top:7px; font-size:11px; color:#cbd5e1; border-top:1px solid rgba(255,255,255,0.08); padding-top:5px;">${escHtml(sanitizeGovText(p.description))}</p>` : ''}
                ${buildDownstreamLinksHtml(p)}
                ${actionsHtml}
              </div>`);
          }
        }).addTo(layers.tcMainlineLines);
      }

      const nodes = TC_MAINLINE_DATA.features.filter(f => f.geometry && f.geometry.type === 'Point');
      if (nodes.length) {
        L.geoJSON({ type: 'FeatureCollection', features: nodes }, {
          pointToLayer: (f, latlng) => L.circleMarker(latlng, {
            radius: 6.5,
            fillColor: '#f59e0b',
            color: '#020617',
            weight: 2.4,
            opacity: 1,
            fillOpacity: 0.92
          }),
          onEachFeature: (f, layer) => {
            const p = f.properties || {};
            const c = f.geometry.coordinates;
            FEATURE_LAYER_REFS.set(`tc:${p.id}`, { layer, latlng: [c[1], c[0]] });
            const actionsHtml = buildFacilityActionsHtml(c[1], c[0], p);
            layer.bindPopup(`
              <div style="font-family:inherit;">
                <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                  <span>🔥</span><strong style="font-size:13px; color:#fff;">${escHtml(p.name)}</strong>
                </div>
                <div style="display:grid; grid-template-columns:auto 1fr; gap:4px 8px; font-size:11px;">
                  <span style="color:#94a3b8;">Kind:</span><span style="color:#fde047; font-weight:700;">${escHtml(String(p.asset_kind || 'interconnect').replace(/_/g, ' '))}</span>
                  <span style="color:#94a3b8;">Licensee / Operator:</span><span style="color:#f1f5f9;">${escHtml(p.operator || p.owners)}</span>
                  ${p.owners ? `<span style="color:#94a3b8;">Corporate Ownership:</span><span style="color:#cbd5e1;">${escHtml(p.owners)}</span>` : ''}
                  <span style="color:#94a3b8;">Capacity:</span><span style="color:#38bdf8; font-weight:700;">${escHtml(p.capacity)}</span>
                </div>
                ${p.description ? `<p style="margin-top:7px; font-size:11px; color:#cbd5e1; border-top:1px solid rgba(255,255,255,0.08); padding-top:5px;">${escHtml(sanitizeGovText(p.description))}</p>` : ''}
                ${buildDownstreamLinksHtml(p)}
                ${actionsHtml}
              </div>`);
          }
        }).addTo(layers.tcMainlineHubs);
      }
    }

    function renderFutureProjects() {
      if (!layers.futureProjects) return;
      layers.futureProjects.clearLayers();
      if (!filterState.master.futureProjects || !FUTURE_PROJECTS_DATA || !FUTURE_PROJECTS_DATA.features) return;

      const feats = FUTURE_PROJECTS_DATA.features;
      const lines = feats.filter(f => f.geometry && f.geometry.type !== 'Point');
      if (lines.length) {
        L.geoJSON({ type: 'FeatureCollection', features: lines }, {
          style: { color: '#020617', weight: 8.0, opacity: 0.92, interactive: false }
        }).addTo(layers.futureProjects);

        L.geoJSON({ type: 'FeatureCollection', features: lines }, {
          style: f => ({
            color: f.properties?.stage === 'paused' ? '#ef4444' : '#fb7185',
            weight: 4.2,
            opacity: 0.96,
            dashArray: '10, 7',
            lineCap: 'round'
          }),
          onEachFeature: (f, layer) => bindFutureProjectPopup(f, layer)
        }).addTo(layers.futureProjects);
      }

      const pts = feats.filter(f => f.geometry && f.geometry.type === 'Point');
      if (pts.length) {
        L.geoJSON({ type: 'FeatureCollection', features: pts }, {
          pointToLayer: (f, latlng) => {
            const p = f.properties || {};
            const paused = p.stage === 'paused';
            const mw = Number(p.mw_delta || 0);
            const mwShort = mw !== 0 ? `${mw > 0 ? '+' : ''}${Math.round(mw)} MW` : String(p.category || '').replace('_', ' ');
            const icon = L.divIcon({
              className: 'fp-custom-icon',
              html: `<div class="fp-marker-wrap" title="${escHtml(p.name)}"><div class="fp-ring-outer ${paused ? 'fp-ring-paused' : ''}">${paused ? '⏸' : '<div class="fp-ring-inner"></div>'}</div><span class="fp-marker-pill">${escHtml(mwShort)}</span></div>`,
              iconSize: [72, 42],
              iconAnchor: [36, 13]
            });
            return L.marker(latlng, { icon });
          },
          onEachFeature: (f, layer) => bindFutureProjectPopup(f, layer)
        }).addTo(layers.futureProjects);
      }
    }

    function bindFutureProjectPopup(f, layer) {
      const p = f.properties || {};
      const coords = f.geometry?.type === 'Point'
        ? f.geometry.coordinates
        : (f.geometry?.coordinates?.[Math.floor((f.geometry?.coordinates?.length || 1) / 2)] || [p.lon, p.lat]);
      FEATURE_LAYER_REFS.set(`future:${p.id}`, { layer, latlng: [coords[1], coords[0]] });
      const actionsHtml = buildFacilityActionsHtml(coords[1], coords[0], p);
      const paused = p.stage === 'paused';
      const statText = p.statutory_status || String(p.stage || '').replace(/_/g, ' ');
      const asOfDate = String(p.updated_at || '').slice(0, 10) || '--';
      layer.bindPopup(`
        <div style="font-family:inherit;">
          <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
            <span>${paused ? '⏸' : '🚧'}</span>
            <strong style="font-size:13px; color:#fff;">${escHtml(p.name)}</strong>
          </div>
          <div style="display:grid; grid-template-columns:auto 1fr; gap:4px 8px; font-size:11px;">
            <span style="color:#94a3b8;">Regulatory Stage:</span>
            <span><span class="stage-pill ${paused ? 'paused' : ''}">${escHtml(String(p.stage || '').replace(/_/g, ' '))}</span>${p.regulator_name ? ` <span style="color:#cbd5e1; font-weight:700;">• ${escHtml(p.regulator_name)}</span>` : ''}</span>
            <span style="color:#94a3b8;">Statutory Status:</span>
            <span style="color:#fde047; font-weight:700;">${escHtml(statText)}</span>
            <span style="color:#94a3b8;">Capacity / Delta:</span>
            <span style="color:#38bdf8; font-weight:700;">${escHtml(p.capacity_note || (p.mw_delta ? p.mw_delta + ' MW' : 'Expansion'))}</span>
            <span style="color:#94a3b8;">Target Window:</span>
            <span style="color:#f1f5f9; font-weight:700;">${escHtml(p.target_year || 'TBD')} (${escHtml(p.corridor)})</span>
            <span style="color:#94a3b8;">Licensee / Proponent:</span>
            <span style="color:#f1f5f9;">${escHtml(p.proponent)}</span>
            <span style="color:#94a3b8;">Corporate Ownership:</span>
            <span style="color:#cbd5e1;">${escHtml(p.owners || p.proponent)}</span>
            <span style="color:#94a3b8;">Data As Of:</span>
            <span style="color:#94a3b8;">${escHtml(asOfDate)}</span>
          </div>
          ${p.milestone_notes ? `<div class="dep-callout"><div class="dep-callout-title">Regulatory Record &amp; Milestones</div><div>${escHtml(sanitizeGovText(p.milestone_notes))}</div></div>` : ''}
          ${actionsHtml}
        </div>`);
    }

    function ensureFeatureLayerEnabled(kind) {
      let changed = false;
      if (kind === 'plant' && !filterState.master.plants) { filterState.master.plants = true; changed = true; }
      if (kind === 'future' && !filterState.master.futureProjects) { filterState.master.futureProjects = true; changed = true; }
      if (kind === 'tc' && !filterState.master.tcMainline) { filterState.master.tcMainline = true; changed = true; }
      if (kind === 'enbridge' && !filterState.master.enbridge) { filterState.master.enbridge = true; changed = true; }
      if (kind === 'sub' && !filterState.master.substations) { filterState.master.substations = true; changed = true; }
      if (kind === 'dc' && !filterState.master.datacenters) { filterState.master.datacenters = true; changed = true; }
      if (kind === 'plant' && plantDimFactor < 1.0) { plantDimFactor = 1.0; changed = true; }
      if (changed) {
        syncSidebarLayerSwitches();
        renderAllLayers();
      }
    }

    async function focusMapFeature(kind, featureId, latOpt = null, lngOpt = null) {
      const resBox = document.getElementById('hud-global-search-results');
      const inputEl = document.getElementById('hud-global-search');
      if (resBox) resBox.hidden = true;
      if (inputEl) inputEl.setAttribute('aria-expanded', 'false');

      ensureFeatureLayerEnabled(kind);
      const refKey = `${kind}:${featureId}`;
      let entry = FEATURE_LAYER_REFS.get(refKey);
      const targetLat = entry?.latlng?.[0] ?? Number(latOpt);
      const targetLng = entry?.latlng?.[1] ?? Number(lngOpt);

      if (map && Number.isFinite(targetLat) && Number.isFinite(targetLng)) {
        const dur = animSec(0.9);
        map.flyTo([targetLat, targetLng], Math.max(map.getZoom(), 9.5), {
          animate: dur > 0,
          duration: dur
        });
        setTimeout(async () => {
          if (kind === 'plant') await renderPlants();
          const refreshed = FEATURE_LAYER_REFS.get(refKey);
          if (refreshed?.layer?.openPopup) {
            refreshed.layer.openPopup();
          }
        }, dur > 0 ? 1050 : 120);
      }
    }

    function buildSearchIndex() {
      const items = [];
      for (const f of FUTURE_PROJECTS_DATA?.features || []) {
        const p = f.properties || {};
        const c = f.geometry?.type === 'Point' ? f.geometry.coordinates : (f.geometry?.coordinates?.[0] || [p.lon, p.lat]);
        items.push({
          kind: 'future',
          badgeCls: 'future',
          badgeLbl: 'FUTURE',
          id: p.id,
          name: p.name,
          sub: `${p.regulator_name || p.stage} • ${p.capacity_note || ''} • ${p.proponent}`,
          haystack: `${p.name} ${p.proponent} ${p.owners} ${p.statutory_status || ''} ${p.regulator_name || ''} ${p.category} ${p.corridor}`.toLowerCase(),
          lat: c[1], lon: c[0]
        });
      }
      for (const f of TC_MAINLINE_DATA?.features || []) {
        const p = f.properties || {};
        const c = f.geometry?.type === 'Point' ? f.geometry.coordinates : (f.geometry?.coordinates?.[Math.floor((f.geometry?.coordinates?.length || 1) / 2)] || [0, 0]);
        items.push({
          kind: 'tc',
          badgeCls: 'tc',
          badgeLbl: 'TC GAS',
          id: p.id,
          name: p.name,
          sub: `${p.system} • ${p.operator || 'TC Energy'} • ${p.capacity || ''}`,
          haystack: `${p.name} ${p.system} ${p.operator} ${p.owners} ${p.region} ${p.gas_electric_links || ''}`.toLowerCase(),
          lat: c[1], lon: c[0]
        });
      }
      for (const f of ENBRIDGE_DATA?.features || []) {
        const p = f.properties || {};
        const c = f.geometry?.type === 'Point' ? f.geometry.coordinates : (f.geometry?.coordinates?.[Math.floor((f.geometry?.coordinates?.length || 1) / 2)] || [0, 0]);
        items.push({
          kind: 'enbridge',
          badgeCls: 'enbridge',
          badgeLbl: 'ENBRIDGE',
          id: p.id,
          name: p.name,
          sub: `${p.system || 'Enbridge'} • ${p.operator || 'Enbridge Inc.'}`,
          haystack: `${p.name} ${p.system} ${p.operator} ${p.owners} ${p.type || ''} ${p.gas_electric_links || ''}`.toLowerCase(),
          lat: c[1], lon: c[0]
        });
      }
      for (const f of PLANTS_DATA?.features || []) {
        const p = f.properties || {};
        const c = f.geometry?.coordinates || [0, 0];
        items.push({
          kind: 'plant',
          badgeCls: 'plant',
          badgeLbl: 'PLANT',
          id: p.id,
          name: p.name,
          sub: `${p.capacity_mw ? p.capacity_mw + ' MW' : ''} • ${p.fuel} • ${p.operator || p.state}`,
          haystack: `${p.name} ${p.operator} ${p.owners} ${p.fuel} ${p.state} ${p.notes || ''}`.toLowerCase(),
          lat: c[1], lon: c[0]
        });
      }
      for (const f of SUBSTATIONS_DATA?.features || []) {
        const p = f.properties || {};
        const c = f.geometry?.coordinates || [0, 0];
        items.push({
          kind: 'sub',
          badgeCls: 'sub',
          badgeLbl: 'SUB',
          id: p.id,
          name: p.name,
          sub: `${p.voltage_kv || ''} kV • ${p.operator || p.state}`,
          haystack: `${p.name} ${p.operator} ${p.owners} ${p.state}`.toLowerCase(),
          lat: c[1], lon: c[0]
        });
      }
      for (const f of DATACENTERS_DATA?.features || []) {
        const p = f.properties || {};
        const c = f.geometry?.coordinates || [0, 0];
        items.push({
          kind: 'dc',
          badgeCls: 'dc',
          badgeLbl: 'DC',
          id: p.id,
          name: p.name,
          sub: `${p.operator} • ${p.metro}`,
          haystack: `${p.name} ${p.operator} ${p.owners} ${p.metro}`.toLowerCase(),
          lat: c[1], lon: c[0]
        });
      }
      return items;
    }

    let kbSearchIndex = -1;
    let lastGlobalMatches = [];

    function runGlobalSearch(rawQuery) {
      const box = document.getElementById('hud-global-search-results');
      const input = document.getElementById('hud-global-search');
      if (!box || !input) return;
      const q = String(rawQuery || '').trim().toLowerCase();
      if (q.length < 2) {
        box.hidden = true;
        box.innerHTML = '';
        input.setAttribute('aria-expanded', 'false');
        kbSearchIndex = -1;
        lastGlobalMatches = [];
        return;
      }

      const tokens = q.split(/\\s+/).filter(Boolean);
      const index = buildSearchIndex();
      lastGlobalMatches = index.filter(it => tokens.every(tok => it.haystack.includes(tok))).slice(0, 10);
      kbSearchIndex = lastGlobalMatches.length ? 0 : -1;

      if (!lastGlobalMatches.length) {
        box.innerHTML = '<div style="padding:8px 10px; font-size:11.5px; color:#94a3b8;">No matching stations, future projects, or gas nodes.</div>';
        box.hidden = false;
        input.setAttribute('aria-expanded', 'true');
        return;
      }

      box.innerHTML = lastGlobalMatches.map((m, idx) => `
        <button type="button" role="option" class="global-search-item ${idx === 0 ? 'kb-active' : ''}" data-idx="${idx}" onclick="focusMapFeature('${escHtml(m.kind)}','${escHtml(m.id)}',${m.lat},${m.lon})">
          <span style="min-width:0;">
            <span style="display:block; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
              <span class="search-kind-badge ${escHtml(m.badgeCls)}">${escHtml(m.badgeLbl)}</span>
              <strong>${escHtml(m.name)}</strong>
            </span>
            <span style="display:block; font-size:10.5px; color:#cbd5e1; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${escHtml(m.sub)}</span>
          </span>
          <span style="color:#38bdf8;" aria-hidden="true">➔</span>
        </button>`).join('');
      box.hidden = false;
      input.setAttribute('aria-expanded', 'true');
    }

    (function wireGlobalSearchControls() {
      const kbdBadge = document.getElementById('global-search-kbd');
      if (kbdBadge) {
        const isApple =
          /Mac|iPhone|iPad|iPod/i.test(navigator.platform || '') ||
          /Macintosh|Mac OS X|iPhone|iPad|iPod/i.test(navigator.userAgent || '');
        kbdBadge.textContent = isApple ? '⌘K' : 'Ctrl+K';
      }
      const input = document.getElementById('hud-global-search');
      const box = document.getElementById('hud-global-search-results');
      if (input) {
        input.addEventListener('input', (e) => runGlobalSearch(e.target.value));
        input.addEventListener('keydown', (e) => {
          if (e.key === 'Escape') {
            if (box) box.hidden = true;
            input.setAttribute('aria-expanded', 'false');
            input.blur();
            return;
          }
          if (!lastGlobalMatches.length) return;
          if (e.key === 'ArrowDown') {
            e.preventDefault();
            kbSearchIndex = (kbSearchIndex + 1) % lastGlobalMatches.length;
          } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            kbSearchIndex = (kbSearchIndex - 1 + lastGlobalMatches.length) % lastGlobalMatches.length;
          } else if (e.key === 'Enter' && kbSearchIndex >= 0) {
            e.preventDefault();
            const pick = lastGlobalMatches[kbSearchIndex];
            focusMapFeature(pick.kind, pick.id, pick.lat, pick.lon);
            return;
          }
          if (box) {
            box.querySelectorAll('.global-search-item').forEach((el, i) => el.classList.toggle('kb-active', i === kbSearchIndex));
          }
        });
      }
      window.addEventListener('keydown', (e) => {
        if (!overlay || !overlay.classList.contains('unlocked')) return;
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
          e.preventDefault();
          if (input) {
            input.focus();
            input.select();
          }
        }
      });
    })();
"""


def main() -> None:
    assert SRC_HTML.exists(), f"Source HTML missing: {SRC_HTML}"
    html = SRC_HTML.read_text(encoding="utf-8").replace("\r\n", "\n")

    # 1. Inject Step 5 CSS before closing </style>
    assert "  </style>" in html
    html = html.replace("  </style>", TEAM_HUD_CSS + "\n  </style>", 1)

    # 2. Inject top floating preset + Ctrl+K search bar before <main id="map-main">
    main_marker = '  <!-- Interactive Map Landmark & Accessible Pan Controls -->\n  <main id="map-main" tabindex="-1">'
    assert main_marker in html, "main_marker missing"
    html = html.replace(main_marker, TOPBAR_HTML + "\n" + main_marker, 1)

    # 3. Inject Live Brief card + Intel side drawer right after map-pan-controls
    pan_marker = '      <button type="button" class="map-pan-btn" aria-label="Pan map right" onclick="panMapBy(180, 0)">&rarr;</button>\n    </div>'
    assert pan_marker in html, "pan_marker missing"
    html = html.replace(pan_marker, pan_marker + "\n" + BRIEF_AND_DRAWER_HTML, 1)

    # 4. Replace static legend with clickable legend buttons
    old_legend_start = '    <section id="map-legend" class="map-legend" aria-label="Map legend">'
    old_legend_end = '    </section>\n  </main>'
    ls = html.find(old_legend_start)
    le = html.find(old_legend_end, ls)
    assert ls != -1 and le != -1, "legend markers missing"
    html = html[:ls] + LEGEND_HTML + "\n  </main>" + html[le + len(old_legend_end):]

    # 5. Add TC Mainline and Future Projects switches to Sidebar Layers panel
    old_enb_switch = """                <button type="button" class="infra-toggle active" id="sw-enbridge" aria-pressed="true" onclick="toggleMasterLayer('enbridge', this)">
                  <span>🛢️ Pipelines</span>
                  <span style="font-size:11px;">ON</span>
                </button>"""
    new_enb_switch = """                <button type="button" class="infra-toggle" id="sw-enbridge" aria-pressed="false" onclick="toggleMasterLayer('enbridge', this)">
                  <span>🛢️ Enbridge Gas</span>
                  <span style="font-size:11px;">OFF</span>
                </button>
                <button type="button" class="infra-toggle" id="sw-tc-mainline" aria-pressed="false" onclick="toggleMasterLayer('tcMainline', this)">
                  <span>🔥 TC Mainline</span>
                  <span style="font-size:11px;">OFF</span>
                </button>
                <button type="button" class="infra-toggle" id="sw-future-projects" aria-pressed="false" onclick="toggleMasterLayer('futureProjects', this)">
                  <span>🚧 Future Projects</span>
                  <span style="font-size:11px;">OFF</span>
                </button>"""
    assert old_enb_switch in html, "old_enb_switch missing"
    html = html.replace(old_enb_switch, new_enb_switch, 1)

    # 6. Replace baked datasets + client PIN gate with Topology/Live decoupled loader
    ds_start = "    // =========================================================================\n    // INGESTED DATASETS"
    ds_end = "\n    // =========================================================================\n    // MAP & FILTER STATE"
    s_idx = html.find(ds_start)
    e_idx = html.find(ds_end)
    assert s_idx != -1 and e_idx != -1 and e_idx > s_idx, f"dataset markers not found: {s_idx}, {e_idx}"
    html = html[:s_idx] + AUTH_JS_BLOCK + html[e_idx:]

    # 7. Extend layers & filterState master defaults (Default = Live Grid)
    old_layers_obj = """    let layers = {
      plants: null,
      lines: null,
      substations: null,
      datacenters: null,
      enbridgeLines: null,
      enbridgeHubs: null
    };"""
    new_layers_obj = """    let layers = {
      plants: null,
      lines: null,
      substations: null,
      datacenters: null,
      enbridgeLines: null,
      enbridgeHubs: null,
      tcMainlineLines: null,
      tcMainlineHubs: null,
      futureProjects: null,
      liveHifld: null
    };"""
    assert old_layers_obj in html, "old_layers_obj missing"
    html = html.replace(old_layers_obj, new_layers_obj, 1)

    old_master = "master: { plants: true, lines: true, substations: true, datacenters: true, enbridge: true, liveHifld: false, clusterPlants: true },"
    new_master = "master: { plants: true, lines: true, substations: true, datacenters: true, enbridge: false, tcMainline: false, futureProjects: false, liveHifld: false, clusterPlants: true },"
    assert old_master in html, "old_master missing"
    html = html.replace(old_master, new_master, 1)

    # 8. Extend initMap() layers + zoom/moveend listener for Worker /api/gis/hv-lines
    old_l_map = """      map = L.map('map', {
        center: [49.5, -96.0],
        zoom: 4.2,
        minZoom: 3,
        maxZoom: 18,
        zoomControl: false
      });"""
    new_l_map = """      map = L.map('map', {
        center: [49.5, -96.0],
        zoom: 4.2,
        minZoom: 3,
        maxZoom: 18,
        zoomControl: false,
        wheelDebounceTime: 100,
        wheelPxPerZoomLevel: 120,
        zoomSnap: 0.5,
        zoomDelta: 0.5
      });"""
    assert old_l_map in html, "old_l_map missing"
    html = html.replace(old_l_map, new_l_map, 1)

    old_init_guard = "    function initMap() {\n      if (map) return;"
    new_init_guard = """    function initMap() {
      if (map) {
        initRegionFilters();
        updateBadgeCounts();
        renderAllLayers();
        return;
      }"""
    assert old_init_guard in html, "old_init_guard missing"
    html = html.replace(old_init_guard, new_init_guard, 1)

    old_layer_init = """      layers.enbridgeLines = L.layerGroup().addTo(map);
      layers.enbridgeHubs = L.layerGroup().addTo(map);"""
    new_layer_init = """      layers.enbridgeLines = L.layerGroup().addTo(map);
      layers.enbridgeHubs = L.layerGroup().addTo(map);
      layers.tcMainlineLines = L.layerGroup().addTo(map);
      layers.tcMainlineHubs = L.layerGroup().addTo(map);
      layers.futureProjects = L.layerGroup().addTo(map);
      layers.liveHifld = L.layerGroup().addTo(map);"""
    assert old_layer_init in html, "old_layer_init missing"
    html = html.replace(old_layer_init, new_layer_init, 1)

    old_zoom_end = """      let zoomTimer = null;
      map.on('zoomend', () => {
        if (!filterState.master.plants || !filterState.master.clusterPlants) return;
        clearTimeout(zoomTimer);
        zoomTimer = setTimeout(() => {
          renderPlants();
        }, 90);
      });"""
    new_zoom_end = """      let zoomTimer = null;
      map.on('zoomend moveend', () => {
        if (filterState.master.plants && filterState.master.clusterPlants) {
          clearTimeout(zoomTimer);
          zoomTimer = setTimeout(() => {
            renderPlants();
          }, 90);
        }
        if (filterState.master.liveHifld) {
          scheduleLiveHifldFetch();
        }
      });"""
    assert old_zoom_end in html, "old_zoom_end missing"
    html = html.replace(old_zoom_end, new_zoom_end, 1)

    # 9. Extend renderAllLayers() to also render TC Mainline & Future Projects
    old_render_all = """      renderEnbridge();
      updateDynamicKPIs();"""
    new_render_all = """      renderEnbridge();
      renderTcMainline();
      renderFutureProjects();
      syncSidebarLayerSwitches();
      updateDynamicKPIs();"""
    assert old_render_all in html, "old_render_all missing"
    html = html.replace(old_render_all, new_render_all, 1)

    # 10. Enrich plant marker opacity & popup (unit_count, owners, tickers, notes + FEATURE_LAYER_REFS)
    old_bind_plant = """    function bindPlantPopup(f, layer) {
      const p = f.properties || {};
      const color = getFuelColor(p.fuel);
      layer.bindPopup(`
        <div style="font-family: inherit;">
          <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
            <span style="font-size:14px;">⚡</span>
            <strong style="font-size:13px; color:#fff;">${p.name}</strong>
          </div>
          <div style="display:grid; grid-template-columns: auto 1fr; gap:4px 8px; font-size:11px;">
            <span style="color:#94a3b8;">Fuel Tech:</span>
            <span style="color:${color}; font-weight:700; text-transform:uppercase;">${p.fuel}</span>
            <span style="color:#94a3b8;">Capacity:</span>
            <span style="color:#38bdf8; font-weight:700;">${p.capacity_mw ? p.capacity_mw.toLocaleString() + ' MW' : 'N/A'}</span>
            <span style="color:#94a3b8;">Operator:</span>
            <span style="color:#f1f5f9; font-weight:600;">${p.operator || 'Independent'}</span>
            <span style="color:#94a3b8;">Jurisdiction:</span>
            <span>${p.state ? p.state + ', ' : ''}${p.country || 'Canada'}</span>
            <span style="color:#10b981; font-weight:700;">● ${p.status || 'Operating'}</span>
          </div>
        </div>
      `);
    }"""
    new_bind_plant = """    function bindPlantPopup(f, layer) {
      const p = f.properties || {};
      const coords = f.geometry?.coordinates || [];
      FEATURE_LAYER_REFS.set(`plant:${p.id}`, { layer, latlng: [coords[1], coords[0]] });
      const actionsHtml = buildFacilityActionsHtml(coords[1], coords[0], p);
      const color = getFuelColor(p.fuel);
      const unitCount = Number(p.unit_count || 1);
      const unitNoun = String(p.fuel || '').toLowerCase() === 'nuclear' ? 'CANDU Units' : 'Units';
      const capText = p.capacity_mw
        ? `${p.capacity_mw.toLocaleString()} MW${unitCount > 1 ? ` · ${unitCount} ${unitNoun}` : ''}`
        : 'N/A';
      const cleanNotes = sanitizeGovText(p.notes);
      layer.bindPopup(`
        <div style="font-family: inherit;">
          <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
            <span style="font-size:14px;">⚡</span>
            <strong style="font-size:13px; color:#fff;">${escHtml(p.name)}</strong>
          </div>
          <div style="display:grid; grid-template-columns: auto 1fr; gap:4px 8px; font-size:11px;">
            <span style="color:#94a3b8;">Fuel Tech:</span>
            <span style="color:${color}; font-weight:700; text-transform:uppercase;">${escHtml(p.fuel)}</span>
            <span style="color:#94a3b8;">Capacity:</span>
            <span style="color:#38bdf8; font-weight:700;">${escHtml(capText)}</span>
            <span style="color:#94a3b8;">Licensee / Operator:</span>
            <span style="color:#f1f5f9; font-weight:600;">${escHtml(p.operator || 'Independent')}</span>
            ${p.owners ? `<span style="color:#94a3b8;">Corporate Ownership:</span><span style="color:#cbd5e1;">${escHtml(p.owners)}</span>` : ''}
            <span style="color:#94a3b8;">Jurisdiction:</span>
            <span>${escHtml(p.state ? p.state + ', ' : '')}${escHtml(p.country || 'Canada')}</span>
            <span style="color:#94a3b8;">Status:</span>
            <span style="color:${p.status === 'refurbishment' ? '#fde047' : '#10b981'}; font-weight:700;">● ${escHtml(p.status || 'Operating')}</span>
          </div>
          ${cleanNotes ? `<div class="dep-callout"><div class="dep-callout-title">Grid Role &amp; Upstream Dependency</div><div>${escHtml(cleanNotes)}</div></div>` : ''}
          ${actionsHtml}
        </div>
      `);
    }"""
    assert old_bind_plant in html, "old_bind_plant missing"
    html = html.replace(old_bind_plant, new_bind_plant, 1)

    old_plant_style = """            const baseSt = {
              radius: radius,
              fillColor: color,
              color: 'rgba(255, 255, 255, 0.65)',
              weight: 0.9,
              opacity: 0.85,
              fillOpacity: 0.72
            };"""
    new_plant_style = """            const isGas = String(p.fuel || '').toLowerCase() === 'gas';
            const effFactor = gasHighlightMode ? (isGas ? 1.0 : 0.22) : plantDimFactor;
            const baseSt = {
              radius: gasHighlightMode && isGas ? Math.min(13, radius + 1.5) : radius,
              fillColor: color,
              color: gasHighlightMode && isGas ? '#ffffff' : 'rgba(255, 255, 255, 0.65)',
              weight: gasHighlightMode && isGas ? 1.6 : 0.9,
              opacity: 0.85 * effFactor,
              fillOpacity: 0.78 * effFactor
            };"""
    assert old_plant_style in html, "old_plant_style missing"
    html = html.replace(old_plant_style, new_plant_style, 1)

    # 11. Dark outer halo casings under Transmission Lines & Enbridge + Official Site actions
    old_tx_render = """      L.geoJSON({ type: 'FeatureCollection', features: filtered }, {
        style: function(f) {
          const p = f.properties || {};
          const st = getVoltageStyle(parseInt(p.voltage_kv || 0), !!p.is_hvdc);
          return {
            color: st.color,
            weight: st.weight,
            opacity: 0.88,
            dashArray: st.dashArray,
            lineCap: 'round',
            lineJoin: 'round'
          };
        },"""
    new_tx_render = """      L.geoJSON({ type: 'FeatureCollection', features: filtered }, {
        style: function(f) {
          const p = f.properties || {};
          const st = getVoltageStyle(parseInt(p.voltage_kv || 0), !!p.is_hvdc);
          return {
            color: '#020617',
            weight: st.weight + 3.4,
            opacity: 0.86,
            interactive: false
          };
        }
      }).addTo(layers.lines);

      L.geoJSON({ type: 'FeatureCollection', features: filtered }, {
        style: function(f) {
          const p = f.properties || {};
          const st = getVoltageStyle(parseInt(p.voltage_kv || 0), !!p.is_hvdc);
          return {
            color: st.color,
            weight: st.weight,
            opacity: 0.92,
            dashArray: st.dashArray,
            lineCap: 'round',
            lineJoin: 'round'
          };
        },"""
    assert old_tx_render in html, "old_tx_render missing"
    html = html.replace(old_tx_render, new_tx_render, 1)

    # 12. Inject actionsHtml + owners/tickers into Substations & Datacenters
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
          FEATURE_LAYER_REFS.set(`sub:${p.id}`, { layer, latlng: [coords[1], coords[0]] });
          const actionsHtml = buildFacilityActionsHtml(coords[1], coords[0], p);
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
    assert old_sub_head in html, "old_sub_head missing"
    html = html.replace(old_sub_head, new_sub_head, 1)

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
          FEATURE_LAYER_REFS.set(`dc:${p.id}`, { layer, latlng: [coords[1], coords[0]] });
          const actionsHtml = buildFacilityActionsHtml(coords[1], coords[0], p);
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
    assert old_dc_head in html, "old_dc_head missing"
    html = html.replace(old_dc_head, new_dc_head, 1)

    old_sub_dc_end = """                <span style="color:#94a3b8;">Status:</span><span style="color:#10b981; font-weight:700;">● ${p.status || 'Operational'}</span>
              </div>
            </div>
          `);"""
    new_sub_dc_end = """                ${p.owners ? `<span style="color:#94a3b8;">Corporate Ownership:</span><span style="color:#cbd5e1;">${escHtml(p.owners)}</span>` : ''}
                <span style="color:#94a3b8;">Status:</span><span style="color:#10b981; font-weight:700;">● ${escHtml(p.status || 'Operational')}</span>
              </div>
              ${actionsHtml}
            </div>
          `);"""
    assert html.count(old_sub_dc_end) == 2, f"expected 2 occurrences of sub/dc popup end, got {html.count(old_sub_dc_end)}"
    html = html.replace(old_sub_dc_end, new_sub_dc_end, 2)

    # 13. Enbridge dark halo + Official Site + FEATURE_LAYER_REFS
    old_enb_render = """        const lines = ENBRIDGE_DATA.features.filter(f => f.geometry.type !== 'Point');
        L.geoJSON({ type: 'FeatureCollection', features: lines }, {
          style: function(f) {"""
    new_enb_render = """        const lines = ENBRIDGE_DATA.features.filter(f => f.geometry.type !== 'Point');
        L.geoJSON({ type: 'FeatureCollection', features: lines }, {
          style: f => ({ color: '#020617', weight: Number(f.properties?.stroke_width || 3.6) + 3.8, opacity: 0.88, interactive: false })
        }).addTo(layers.enbridgeLines);
        L.geoJSON({ type: 'FeatureCollection', features: lines }, {
          style: function(f) {"""
    assert old_enb_render in html, "old_enb_render missing"
    html = html.replace(old_enb_render, new_enb_render, 1)

    old_enb_line_end = """                ${p.description ? `<p style="margin-top:8px; font-size:11px; color:#cbd5e1; line-height:1.35; border-top:1px solid rgba(255,255,255,0.08); padding-top:6px;">${p.description}</p>` : ''}
              </div>
            `);"""
    new_enb_line_end = """                ${p.description ? `<p style="margin-top:8px; font-size:11px; color:#cbd5e1; line-height:1.35; border-top:1px solid rgba(255,255,255,0.08); padding-top:6px;">${escHtml(sanitizeGovText(p.description))}</p>` : ''}
                ${buildDownstreamLinksHtml(p)}
                ${actionsHtml}
              </div>
            `);"""
    old_enb_line_head = """          onEachFeature: function(f, layer) {
            const p = f.properties || {};
            layer._baseStyle = {
              color: '#10b981',"""
    new_enb_line_head = """          onEachFeature: function(f, layer) {
            const p = f.properties || {};
            const pts = f.geometry?.coordinates || [];
            const mid = pts.length ? pts[Math.floor(pts.length / 2)] : [0, 0];
            FEATURE_LAYER_REFS.set(`enbridge:${p.id}`, { layer, latlng: [mid[1], mid[0]] });
            const actionsHtml = buildFacilityActionsHtml(mid[1], mid[0], { ...p, operator: p.operator || 'Enbridge' });
            layer._baseStyle = {
              color: '#10b981',"""
    assert old_enb_line_head in html, "old_enb_line_head missing"
    html = html.replace(old_enb_line_head, new_enb_line_head, 1)
    assert old_enb_line_end in html, "old_enb_line_end missing"
    html = html.replace(old_enb_line_end, new_enb_line_end, 1)

    old_enb_hub_head = """          onEachFeature: function(f, layer) {
            const p = f.properties || {};
            layer._baseStyle = {
              color: '#10b981',
              weight: p.stroke_width || 3.6,
              opacity: 0.9,
              dashArray: '10, 6'
            };
            layer.bindPopup(`
              <div style="font-family: inherit;">
                <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                  <span style="font-size:14px;">🏢</span>"""
    new_enb_hub_head = """          onEachFeature: function(f, layer) {
            const p = f.properties || {};
            const coords = f.geometry?.coordinates || [0, 0];
            FEATURE_LAYER_REFS.set(`enbridge:${p.id}`, { layer, latlng: [coords[1], coords[0]] });
            const actionsHtml = buildFacilityActionsHtml(coords[1], coords[0], { ...p, operator: p.operator || 'Enbridge' });
            layer._baseStyle = {
              color: '#10b981',
              weight: p.stroke_width || 3.6,
              opacity: 0.9,
              dashArray: '10, 6'
            };
            layer.bindPopup(`
              <div style="font-family: inherit;">
                <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                  <span style="font-size:14px;">🏢</span>"""
    old_enb_hub_end = """                  <span style="color:#94a3b8;">Status:</span><span style="color:#10b981; font-weight:700;">● Operational</span>
                </div>
              </div>
            `);"""
    new_enb_hub_end = """                  <span style="color:#94a3b8;">Status:</span><span style="color:#10b981; font-weight:700;">● Operational</span>
                </div>
                ${buildDownstreamLinksHtml(p)}
                ${actionsHtml}
              </div>
            `);"""
    assert old_enb_hub_head in html, "old_enb_hub_head missing"
    html = html.replace(old_enb_hub_head, new_enb_hub_head, 1)
    assert old_enb_hub_end in html, "old_enb_hub_end missing"
    html = html.replace(old_enb_hub_end, new_enb_hub_end, 1)

    # 14. Replace direct browser ArcGIS FeatureServer call in toggleLiveHifld with Worker /api/gis/hv-lines proxy
    old_hifld_fn = """    function toggleLiveHifld(active) {
      if (!map) return;
      if (active) {
        if (!liveHifldLayer) {
          if (typeof L.esri !== 'undefined' && L.esri.featureLayer) {
            liveHifldLayer = L.esri.featureLayer({
              url: 'https://services1.arcgis.com/Hp6G80Pky0om7QvQ/arcgis/rest/services/Electric_Power_Transmission_Lines/FeatureServer/0',
              minZoom: 8,
              style: function(f) {
                const st = getVoltageStyle(parseInt(f.properties?.VOLTAGE || 0), false);
                return { color: st.color, weight: Math.max(2.0, st.weight - 0.8), opacity: 0.82 };
              }
            });
            liveHifldLayer.bindPopup(function(layer) {
              const p = layer.feature.properties || {};
              return `
                <div style="font-family: inherit;">
                  <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                    <span style="font-size:14px;">⚡</span>
                    <strong style="font-size:13px; color:#fff;">${p.OWNER || 'Transmission Operator'}: ${p.SUB_1 || 'Bus 1'} ➔ ${p.SUB_2 || 'Bus 2'}</strong>
                  </div>
                  <div style="display:grid; grid-template-columns: auto 1fr; gap:4px 8px; font-size:11px;">
                    <span style="color:#94a3b8;">Voltage:</span><span style="color:#38bdf8; font-weight:700;">${p.VOLTAGE || 'N/A'} kV</span>
                    <span style="color:#94a3b8;">Type:</span><span style="color:#f1f5f9;">${p.TYPE || 'AC Transmission'}</span>
                    <span style="color:#94a3b8;">Status:</span><span style="color:#10b981; font-weight:700;">● ${p.STATUS || 'In Service'}</span>
                    <span style="color:#94a3b8;">Source:</span><span style="color:#a855f7;">HIFLD Live FeatureServer</span>
                  </div>
                </div>
              `;
            });
          }
        }
        if (liveHifldLayer && !map.hasLayer(liveHifldLayer)) {
          liveHifldLayer.addTo(map);
        }
      } else {
        if (liveHifldLayer && map.hasLayer(liveHifldLayer)) {
          map.removeLayer(liveHifldLayer);
        }
      }
    }"""
    new_hifld_fn = """    function scheduleLiveHifldFetch() {
      clearTimeout(hifldMoveTimer);
      hifldMoveTimer = setTimeout(() => fetchLiveHifldViaWorker(), 240);
    }

    async function fetchLiveHifldViaWorker() {
      if (!map || !layers.liveHifld || !filterState.master.liveHifld) return;
      if (map.getZoom() < 8) {
        layers.liveHifld.clearLayers();
        return;
      }
      const b = map.getBounds();
      const c = map.getCenter();
      const w = Math.max(b.getWest(), c.lng - 1.8).toFixed(4);
      const s = Math.max(b.getSouth(), c.lat - 1.8).toFixed(4);
      const e = Math.min(b.getEast(), c.lng + 1.8).toFixed(4);
      const n = Math.min(b.getNorth(), c.lat + 1.8).toFixed(4);

      if (hifldAbortCtrl) {
        try { hifldAbortCtrl.abort(); } catch {}
      }
      hifldAbortCtrl = new AbortController();
      try {
        const res = await fetch(`/api/gis/hv-lines?west=${w}&south=${s}&east=${e}&north=${n}`, {
          credentials: 'same-origin',
          signal: hifldAbortCtrl.signal
        });
        if (!res.ok) return;
        const fc = await res.json();
        if (!filterState.master.liveHifld || !layers.liveHifld) return;
        layers.liveHifld.clearLayers();
        L.geoJSON(fc, {
          style: f => ({
            color: '#020617',
            weight: Math.max(2.0, getVoltageStyle(parseInt(f.properties?.VOLTAGE || 0), false).weight - 0.6) + 3.0,
            opacity: 0.85,
            interactive: false
          })
        }).addTo(layers.liveHifld);
        L.geoJSON(fc, {
          style: f => {
            const st = getVoltageStyle(parseInt(f.properties?.VOLTAGE || 0), false);
            return { color: st.color, weight: Math.max(2.0, st.weight - 0.6), opacity: 0.9 };
          },
          onEachFeature: (f, layer) => {
            const p = f.properties || {};
            layer.bindPopup(`
              <div style="font-family:inherit;">
                <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px;">
                  <span>⚡</span>
                  <strong style="font-size:13px; color:#fff;">${escHtml(p.OWNER || 'Transmission Operator')}: ${escHtml(p.SUB_1 || 'Bus 1')} ➔ ${escHtml(p.SUB_2 || 'Bus 2')}</strong>
                </div>
                <div style="display:grid; grid-template-columns:auto 1fr; gap:4px 8px; font-size:11px;">
                  <span style="color:#94a3b8;">Voltage:</span><span style="color:#38bdf8; font-weight:700;">${escHtml(p.VOLTAGE || 'N/A')} kV</span>
                  <span style="color:#94a3b8;">Type:</span><span style="color:#f1f5f9;">${escHtml(p.TYPE || 'AC Transmission')}</span>
                  <span style="color:#94a3b8;">Status:</span><span style="color:#10b981; font-weight:700;">● ${escHtml(p.STATUS || 'In Service')}</span>
                  <span style="color:#94a3b8;">Source:</span><span style="color:#a855f7;">Worker /api/gis/hv-lines (0.5° Cache)</span>
                </div>
              </div>`);
          }
        }).addTo(layers.liveHifld);
      } catch (err) {
        if (err?.name !== 'AbortError') console.warn('HIFLD proxy error:', err);
      }
    }

    function toggleLiveHifld(active) {
      if (!map || !layers.liveHifld) return;
      if (active) {
        if (map.getZoom() < 8) {
          map.setZoom(8);
        }
        fetchLiveHifldViaWorker();
      } else {
        if (hifldAbortCtrl) {
          try { hifldAbortCtrl.abort(); } catch {}
        }
        layers.liveHifld.clearLayers();
      }
    }"""
    assert old_hifld_fn in html, "old_hifld_fn missing"
    html = html.replace(old_hifld_fn, new_hifld_fn, 1)

    # 15. Update KPI Pipelines card to reflect both Enbridge + TC Mainline when active & keep Future Projects strictly out of kpi-mw
    old_enb_kpi = """      let activeEnb = 0;
      if (ENBRIDGE_DATA && ENBRIDGE_DATA.features) {
        if (filterState.master.enbridge) activeEnb = ENBRIDGE_DATA.features.length;
      }"""
    new_enb_kpi = """      let activeEnb = 0;
      if (filterState.master.enbridge && ENBRIDGE_DATA?.features) activeEnb += ENBRIDGE_DATA.features.length;
      if (filterState.master.tcMainline && TC_MAINLINE_DATA?.features) activeEnb += TC_MAINLINE_DATA.features.length;"""
    assert old_enb_kpi in html, "old_enb_kpi missing"
    html = html.replace(old_enb_kpi, new_enb_kpi, 1)

    # 16. Update resetAllFilters & navigateCorridor so Swarm Drivers & preset sync behave smoothly
    old_reset = "filterState.master = { plants: true, lines: true, substations: true, datacenters: true, enbridge: true, liveHifld: false, clusterPlants: true };"
    new_reset = "filterState.master = { plants: true, lines: true, substations: true, datacenters: true, enbridge: false, tcMainline: false, futureProjects: false, liveHifld: false, clusterPlants: true }; plantDimFactor = 1.0; gasHighlightMode = false; closeIntelDrawer();"
    assert old_reset in html, "old_reset missing"
    html = html.replace(old_reset, new_reset, 1)

    old_nav = """      const preset = CORRIDOR_PRESETS[corridorKey];
      if (preset && map) {"""
    new_nav = """      const preset = CORRIDOR_PRESETS[corridorKey];
      if (corridorKey === 'enb') {
        filterState.master.enbridge = true;
        filterState.master.tcMainline = true;
        syncSidebarLayerSwitches();
        renderAllLayers();
      }
      const sc = findSwarmScoreForCorridor(corridorKey);
      if (sc) {
        openSwarmDriversDrawer(sc.corridor_id);
      }
      if (preset && map) {"""
    assert old_nav in html, "old_nav missing"
    html = html.replace(old_nav, new_nav, 1)

    # 17. Append Step 5 JS helpers + global search wiring cleanly before </script>
    end_script = "  </script>\n</body>"
    assert end_script in html, "end_script missing"
    html = html.replace(end_script, TEAM_JS_HELPERS + "\n  </script>\n</body>", 1)

    # 18. Ensure every backdrop-filter CSS rule has a matching -webkit-backdrop-filter for Safari WebKit
    html = re.sub(
        r"(?m)^([ \t]*)backdrop-filter:\s*([^;\n]+);(?!\s*-webkit-backdrop-filter)",
        r"\1-webkit-backdrop-filter: \2;\n\1backdrop-filter: \2;",
        html,
    )
    assert "-webkit--webkit-" not in html, "Double webkit prefix generated!"

    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(html, encoding="utf-8")

    # Strict Security & Cleanliness Verification
    assert "PIN_SHA256" not in html, "PIN_SHA256 leaked!"
    assert "b83d949e27" not in html, "hash literal leaked!"
    assert "La Grande" not in html and "Bruce Nuclear" not in html, "baked asset leaked!"
    assert "services1.arcgis.com" not in html, "direct HIFLD ArcGIS call still present!"
    assert "setInterval(" not in html, "setInterval background polling forbidden!"
    assert "formatTickersHtml" not in html, "ticker UI renderer still present!"
    assert "Grid Role &amp; Upstream Dependency" in html
    assert "Downstream Gas–Electric Links" in html
    assert "loadProtectedHudData" in html
    assert "/api/topology" in html and "/api/live" in html and "/api/gis/hv-lines" in html
    assert html.count("${actionsHtml}") >= 5

    kb = round(OUT_HTML.stat().st_size / 1024, 1)
    print(f"Built {OUT_HTML.name} ({kb} KB) | 0 baked datasets | 0 PIN hashes | 0 setInterval | /api/topology + /api/live + /api/gis/hv-lines wired")


if __name__ == "__main__":
    main()
