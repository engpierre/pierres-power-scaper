(function() {
  // =========================================================================
  // PIERRE'S POWER SCRAPER — ZERO-OCCLUSION FLOATING DOCK & VECTOR EXTRACTOR
  // =========================================================================

  // 1. Host Guard: Prevent entrapment on localhost / 127.0.0.1 static landing cards
  const currentHost = window.location.hostname;
  if (currentHost === 'localhost' || currentHost === '127.0.0.1') {
    window.location.replace(
      'https://opengridworks.com/power-plants?lat=49.5&lng=-96.0&z=3.8&layers=tx,datacenters,hpoints,rowTx,rowSubs'
    );
    return;
  }

  // 2. In-Window Navigation Lock: Keep 100% of interactions inside this single window
  window.open = function(url) {
    if (url) {
      window.location.assign(url);
    }
    return window;
  };

  document.addEventListener('click', function(e) {
    const anchor = e.target.closest('a[target="_blank"]');
    if (anchor && anchor.href) {
      e.preventDefault();
      window.location.assign(anchor.href);
    }
  }, true);

  // 3. Ultra-Resilient Auto-Accept "Interconnection Agreement" Modal Gate
  function autoAcceptAgreement() {
    try {
      let acted = false;

      // Find checkbox: standard input, role=checkbox, id, class, or adjacent to label
      const checkboxSelectors = [
        '#terms-gate-checkbox',
        '.terms-gate-checkbox',
        'input[type="checkbox"]',
        '[role="checkbox"]',
        'button[role="checkbox"]'
      ];

      let checkbox = null;
      for (const sel of checkboxSelectors) {
        const el = document.querySelector(sel);
        if (el) {
          checkbox = el;
          break;
        }
      }

      // Fallback: search by text "I agree to the Terms of Use"
      if (!checkbox) {
        const allElements = Array.from(document.querySelectorAll('label, div, p, span'));
        const labelEl = allElements.find(el => el.textContent && el.textContent.includes('I agree to the Terms of Use'));
        if (labelEl) {
          checkbox = labelEl.querySelector('input, [role="checkbox"], button') || labelEl.previousElementSibling || labelEl;
        }
      }

      if (checkbox) {
        const isChecked = checkbox.checked === true || 
                          checkbox.getAttribute('aria-checked') === 'true' || 
                          checkbox.getAttribute('data-state') === 'checked';
        if (!isChecked) {
          checkbox.click();
          if (checkbox.checked !== undefined) checkbox.checked = true;
          if (typeof checkbox.setAttribute === 'function') checkbox.setAttribute('aria-checked', 'true');
          checkbox.dispatchEvent(new Event('change', { bubbles: true }));
          checkbox.dispatchEvent(new Event('input', { bubbles: true }));
          acted = true;
        }
      }

      // Find Accept & continue button
      const buttonSelectors = ['.terms-gate-accept', 'button[type="submit"]'];
      let acceptBtn = null;
      for (const sel of buttonSelectors) {
        const b = document.querySelector(sel);
        if (b && b.textContent && b.textContent.includes('Accept')) {
          acceptBtn = b;
          break;
        }
      }

      if (!acceptBtn) {
        const buttons = Array.from(document.querySelectorAll('button'));
        acceptBtn = buttons.find(b => b.textContent && (b.textContent.includes('Accept & continue') || b.textContent.includes('Accept')));
      }

      if (acceptBtn) {
        if (acceptBtn.disabled) {
          acceptBtn.disabled = false;
          acceptBtn.removeAttribute('disabled');
        }
        acceptBtn.click();
        acted = true;
      }

      // Fallback: If modal dialog or terms gate overlay is lingering, hide it
      const modalElements = Array.from(document.querySelectorAll('div, section')).filter(el => {
        const txt = el.textContent || '';
        return txt.includes('Interconnection Agreement') && (
          el.getAttribute('role') === 'dialog' || 
          el.classList.contains('modal') || 
          (el.style && el.style.position === 'fixed')
        );
      });

      for (const m of modalElements) {
        if (m.style.display !== 'none') {
          m.style.setProperty('display', 'none', 'important');
          acted = true;
        }
      }

      // Remove any lingering black full-screen backdrop overlays that keep screen black
      const overlays = document.querySelectorAll('.modal-backdrop, [class*="overlay"], [class*="backdrop"]');
      overlays.forEach(o => {
        if (o.style && o.style.position === 'fixed' && !o.id.includes('pierre')) {
          o.style.setProperty('display', 'none', 'important');
        }
      });

      return acted;
    } catch (err) {
      console.warn('[Pierre HUD] Auto-accept agreement error:', err);
      return false;
    }
  }

  // Run immediately
  autoAcceptAgreement();

  // Long-lived polling loop for async hydration
  let agreementPollAttempts = 0;
  const agreementObserver = setInterval(() => {
    agreementPollAttempts++;
    autoAcceptAgreement();

    const canvas = document.querySelector('canvas.mapboxgl-canvas, canvas.maplibregl-canvas');
    const dialog = Array.from(document.querySelectorAll('*')).find(el => el.textContent && el.textContent.includes('Interconnection Agreement'));
    if ((canvas && !dialog && agreementPollAttempts > 15) || agreementPollAttempts > 80) {
      clearInterval(agreementObserver);
    }
  }, 250);

  // MutationObserver for instantaneous reaction when Next.js attaches the modal
  try {
    const domObserver = new MutationObserver((mutations) => {
      for (const m of mutations) {
        if (m.addedNodes && m.addedNodes.length > 0) {
          const hasDialog = Array.from(m.addedNodes).some(n => 
            n.nodeType === 1 && (
              (n.textContent && n.textContent.includes('Interconnection Agreement')) ||
              (typeof n.querySelector === 'function' && n.querySelector('[role="checkbox"], .terms-gate-checkbox, button'))
            )
          );
          if (hasDialog) {
            autoAcceptAgreement();
          }
        }
      }
    });
    domObserver.observe(document.documentElement, { childList: true, subtree: true });
    setTimeout(() => domObserver.disconnect(), 25000);
  } catch (e) {}

  // 4. Define Corridor Presets (Zero panel=closed override)
  const CORRIDORS = [
    { name: 'QC ➔ NY (CHPE)', label: 'QC ➔ NY', tag: 'CHPE', lat: 44.8, lng: -74.2, z: 7.0 },
    { name: 'ON ➔ NYISO (Nuclear)', label: 'ON ➔ NYISO', tag: 'Nuclear', lat: 43.8, lng: -78.8, z: 7.0 },
    { name: 'Midwest ➔ MISO', label: 'Midwest', tag: 'MISO', lat: 47.2, lng: -88.5, z: 6.2 },
    { name: 'Western Intertie', label: 'West Intertie', tag: 'AB/BC', lat: 50.8, lng: -114.5, z: 6.5 },
    { name: 'Atlantic Hub', label: 'Atlantic', tag: 'Maritime', lat: 45.2, lng: -66.5, z: 6.8 },
    { name: 'Macro CAN-US', label: 'Macro', tag: 'CAN-US', lat: 49.5, lng: -96.0, z: 3.8 }
  ];

  let activeCorridor = CORRIDORS[5]; // Default to Macro CAN-US

  // 5. Inject Non-Intrusive Floating Dock Styles
  function injectStyles() {
    if (document.getElementById('pierre-floating-dock-style')) return;

    const style = document.createElement('style');
    style.id = 'pierre-floating-dock-style';
    style.textContent = `
      #pierre-floating-dock {
        position: fixed;
        bottom: 18px;
        left: 50%;
        transform: translateX(-50%);
        z-index: 99999;
        background: rgba(15, 23, 42, 0.92);
        backdrop-filter: blur(14px);
        -webkit-backdrop-filter: blur(14px);
        border: 1px solid rgba(56, 189, 248, 0.28);
        border-radius: 12px;
        padding: 7px 12px;
        box-shadow: 0 10px 30px rgba(0, 0, 0, 0.65), 0 0 15px rgba(6, 182, 212, 0.15);
        display: flex;
        align-items: center;
        gap: 10px;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", sans-serif;
        user-select: none;
        transition: width 0.2s ease, padding 0.2s ease, opacity 0.2s ease;
        max-width: 96vw;
        box-sizing: border-box;
      }

      #pierre-floating-dock.minimized {
        padding: 6px 12px;
        width: auto !important;
        min-width: 140px;
        cursor: pointer;
      }

      #pierre-floating-dock.minimized .pierre-full-dock-content {
        display: none !important;
      }

      #pierre-floating-dock.minimized .pierre-mini-badge {
        display: flex !important;
      }

      .pierre-mini-badge {
        display: none;
        align-items: center;
        gap: 8px;
        font-size: 12px;
        font-weight: 700;
        color: #38bdf8;
        cursor: pointer;
      }

      .pierre-drag-handle {
        cursor: grab;
        color: #64748b;
        display: flex;
        align-items: center;
        padding: 2px 4px;
        border-radius: 4px;
        transition: color 0.15s;
      }
      .pierre-drag-handle:hover {
        color: #38bdf8;
        background: rgba(56, 189, 248, 0.1);
      }
      .pierre-drag-handle:active {
        cursor: grabbing;
      }

      .pierre-dock-brand {
        display: flex;
        align-items: center;
        gap: 6px;
        font-size: 12px;
        font-weight: 700;
        color: #f8fafc;
        letter-spacing: 0.3px;
        white-space: nowrap;
      }
      .pierre-dock-brand span {
        color: #06b6d4;
      }

      .pierre-toggle-btn {
        background: transparent;
        border: 1px solid rgba(148, 163, 184, 0.25);
        color: #94a3b8;
        font-size: 11px;
        font-weight: 700;
        border-radius: 4px;
        padding: 2px 6px;
        cursor: pointer;
        transition: all 0.15s ease;
        line-height: 1;
      }
      .pierre-toggle-btn:hover {
        background: rgba(255, 255, 255, 0.1);
        color: #f8fafc;
        border-color: #38bdf8;
      }

      .pierre-pills-strip {
        display: flex;
        align-items: center;
        gap: 6px;
        overflow-x: auto;
        scrollbar-width: none;
        -ms-overflow-style: none;
        padding: 2px 0;
      }
      .pierre-pills-strip::-webkit-scrollbar {
        display: none;
      }

      .pierre-pill {
        background: rgba(30, 41, 59, 0.85);
        border: 1px solid rgba(71, 85, 105, 0.6);
        color: #cbd5e1;
        padding: 5px 9px;
        border-radius: 7px;
        font-size: 11px;
        font-weight: 600;
        cursor: pointer;
        display: flex;
        align-items: center;
        gap: 5px;
        white-space: nowrap;
        transition: all 0.18s ease;
      }
      .pierre-pill:hover {
        background: #1e293b;
        border-color: #38bdf8;
        color: #f8fafc;
        transform: translateY(-1px);
      }
      .pierre-pill.active {
        background: #0284c7;
        border-color: #38bdf8;
        color: #ffffff;
        box-shadow: 0 0 10px rgba(6, 182, 212, 0.4);
      }
      .pierre-pill .pill-tag {
        font-size: 9.5px;
        background: rgba(0, 0, 0, 0.35);
        color: #7dd3fc;
        padding: 1px 4px;
        border-radius: 3px;
        font-weight: 500;
      }
      .pierre-pill.active .pill-tag {
        background: rgba(255, 255, 255, 0.22);
        color: #ffffff;
      }

      .pierre-login-btn {
        background: rgba(245, 158, 11, 0.15);
        border: 1px solid rgba(245, 158, 11, 0.4);
        color: #fbbf24;
        border-radius: 7px;
        padding: 5px 9px;
        font-size: 11px;
        font-weight: 600;
        cursor: pointer;
        display: flex;
        align-items: center;
        gap: 5px;
        white-space: nowrap;
        transition: all 0.18s ease;
      }
      .pierre-login-btn:hover {
        background: rgba(245, 158, 11, 0.25);
        color: #fef3c7;
        border-color: #f59e0b;
      }

      .pierre-export-btn {
        background: linear-gradient(135deg, #0284c7, #0369a1);
        border: 1px solid #38bdf8;
        color: #ffffff;
        border-radius: 7px;
        padding: 6px 13px;
        font-size: 11.5px;
        font-weight: 700;
        cursor: pointer;
        display: flex;
        align-items: center;
        gap: 6px;
        white-space: nowrap;
        box-shadow: 0 2px 8px rgba(2, 132, 199, 0.4);
        transition: all 0.2s ease;
      }
      .pierre-export-btn:hover {
        background: linear-gradient(135deg, #0369a1, #0284c7);
        box-shadow: 0 0 12px rgba(56, 189, 248, 0.7);
        transform: translateY(-1px);
      }
      .pierre-export-btn:active {
        transform: translateY(0);
      }
      .pierre-export-btn.saving {
        background: #334155;
        border-color: #64748b;
        color: #94a3b8;
        cursor: wait;
      }
      .pierre-export-btn.saved {
        background: linear-gradient(135deg, #059669, #047857) !important;
        border-color: #34d399 !important;
        color: #ffffff !important;
        box-shadow: 0 0 12px rgba(16, 185, 129, 0.6) !important;
      }

      .pierre-status-dot {
        width: 7px;
        height: 7px;
        background-color: #10b981;
        border-radius: 50%;
        box-shadow: 0 0 6px #10b981;
        animation: pierrePulse 2s infinite;
        display: inline-block;
      }
      @keyframes pierrePulse {
        0%, 100% { opacity: 1; transform: scale(1); }
        50% { opacity: 0.45; transform: scale(0.85); }
      }
    `;
    document.head.appendChild(style);
  }

  // 6. Construct & Render Floating Dock DOM
  function renderFloatingDock() {
    if (document.getElementById('pierre-floating-dock')) return;

    injectStyles();

    // Purge deprecated bars if present
    const oldTop = document.getElementById('pierre-top-bar');
    if (oldTop) oldTop.remove();
    const oldSide = document.getElementById('pierre-sidebar');
    if (oldSide) oldSide.remove();

    const dock = document.createElement('div');
    dock.id = 'pierre-floating-dock';

    dock.innerHTML = `
      <!-- Minimized compact badge -->
      <div class="pierre-mini-badge" id="pierre-mini-badge" title="Click to expand Pierre HUD">
        <div class="pierre-status-dot"></div>
        <span>⚡ Pierre HUD [+]</span>
      </div>

      <!-- Full expanded dock content -->
      <div class="pierre-full-dock-content" style="display: flex; align-items: center; gap: 10px; width: 100%;">
        <div class="pierre-drag-handle" id="pierre-drag-handle" title="Drag to reposition HUD">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor">
            <circle cx="8" cy="6" r="2"></circle>
            <circle cx="16" cy="6" r="2"></circle>
            <circle cx="8" cy="12" r="2"></circle>
            <circle cx="16" cy="12" r="2"></circle>
            <circle cx="8" cy="18" r="2"></circle>
            <circle cx="16" cy="18" r="2"></circle>
          </svg>
        </div>

        <div class="pierre-dock-brand">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#06b6d4" stroke-width="2.5">
            <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon>
          </svg>
          <span>⚡ Pierre HUD</span>
          <button class="pierre-toggle-btn" id="pierre-minimize-btn" title="Minimize to tiny badge">[–]</button>
        </div>

        <div class="pierre-pills-strip" id="pierre-pills-strip">
          ${CORRIDORS.map((c, idx) => `
            <button class="pierre-pill ${idx === 5 ? 'active' : ''}" data-index="${idx}" title="${c.name} (${c.lat}, ${c.lng})">
              <span>${c.label}</span>
              <span class="pill-tag">${c.tag}</span>
            </button>
          `).join('')}
        </div>

        <button id="pierre-login-btn" class="pierre-login-btn" title="OpenGridWorks Account / Sign In">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"></path>
            <polyline points="10 17 15 12 10 7"></polyline>
            <line x1="15" y1="12" x2="3" y2="12"></line>
          </svg>
          <span>Sign In</span>
        </button>

        <button id="pierre-export-btn" class="pierre-export-btn" title="Extract live Mapbox vector features and left-panel DOM summary">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
            <polyline points="7 10 12 15 17 10"></polyline>
            <line x1="12" y1="15" x2="12" y2="3"></line>
          </svg>
          <span>📥 Export Vector Snapshot</span>
        </button>

        <div style="display: flex; align-items: center; gap: 5px; font-size: 10px; color: #10b981; font-weight: 600; padding: 2px 4px;">
          <div class="pierre-status-dot"></div>
          <span>LIVE</span>
        </div>
      </div>
    `;

    document.body.appendChild(dock);

    // Minimize & Expand Handling
    const minimizeBtn = document.getElementById('pierre-minimize-btn');
    const miniBadge = document.getElementById('pierre-mini-badge');

    if (minimizeBtn) {
      minimizeBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        dock.classList.add('minimized');
      });
    }

    if (miniBadge) {
      miniBadge.addEventListener('click', () => {
        dock.classList.remove('minimized');
      });
    }

    // Sign-In Handler
    const loginBtn = document.getElementById('pierre-login-btn');
    if (loginBtn) {
      loginBtn.addEventListener('click', () => {
        if (window.location.pathname.includes('sign-in')) {
          window.location.href = '/power-plants?lat=49.5&lng=-96.0&z=3.8&layers=tx,datacenters,hpoints,rowTx,rowSubs';
        } else {
          window.location.assign('/sign-in');
        }
      });
    }

    // Draggable Handle Support
    const dragHandle = document.getElementById('pierre-drag-handle');
    let isDragging = false;
    let dragStartX = 0;
    let dragStartY = 0;
    let initialLeft = 0;
    let initialTop = 0;

    if (dragHandle) {
      dragHandle.addEventListener('mousedown', (e) => {
        isDragging = true;
        const rect = dock.getBoundingClientRect();
        dragStartX = e.clientX;
        dragStartY = e.clientY;
        initialLeft = rect.left;
        initialTop = rect.top;

        dock.style.transform = 'none';
        dock.style.left = `${initialLeft}px`;
        dock.style.top = `${initialTop}px`;
        dock.style.bottom = 'auto';

        document.body.style.userSelect = 'none';
      });

      window.addEventListener('mousemove', (e) => {
        if (!isDragging) return;
        const dx = e.clientX - dragStartX;
        const dy = e.clientY - dragStartY;
        const newLeft = Math.max(10, Math.min(window.innerWidth - dock.offsetWidth - 10, initialLeft + dx));
        const newTop = Math.max(10, Math.min(window.innerHeight - dock.offsetHeight - 10, initialTop + dy));
        dock.style.left = `${newLeft}px`;
        dock.style.top = `${newTop}px`;
      });

      window.addEventListener('mouseup', () => {
        if (isDragging) {
          isDragging = false;
          document.body.style.userSelect = '';
        }
      });
    }

    // Bind Corridor Pills with Memory Pan + Single-Window Assign Fallback
    document.querySelectorAll('.pierre-pill').forEach(pill => {
      pill.addEventListener('click', () => {
        const idx = parseInt(pill.getAttribute('data-index'), 10);
        navigateCorridor(CORRIDORS[idx]);
      });
    });

    // Bind Export Button
    bindExportButton();
  }

  // 7. Discover Mapbox / MapLibre GL Instance
  function findMapboxMap() {
    if (window.map && typeof window.map.queryRenderedFeatures === 'function') return window.map;
    if (window._map && typeof window._map.queryRenderedFeatures === 'function') return window._map;
    if (window.mapboxMap && typeof window.mapboxMap.queryRenderedFeatures === 'function') return window.mapboxMap;
    if (window.maplibreMap && typeof window.maplibreMap.queryRenderedFeatures === 'function') return window.maplibreMap;

    const mapElements = document.querySelectorAll('.mapboxgl-map, .maplibregl-map, canvas.mapboxgl-canvas, canvas.maplibregl-canvas');
    for (const el of mapElements) {
      if (el._map && typeof el._map.queryRenderedFeatures === 'function') return el._map;
      if (el.__map && typeof el.__map.queryRenderedFeatures === 'function') return el.__map;
      if (el.parentElement && el.parentElement._map && typeof el.parentElement._map.queryRenderedFeatures === 'function') {
        return el.parentElement._map;
      }
    }

    const rootEl = document.querySelector('#root') || document.querySelector('.mapboxgl-map') || document.body;
    if (rootEl) {
      const fiberKey = Object.keys(rootEl).find(k => k.startsWith('__reactFiber$') || k.startsWith('__reactInternalInstance$'));
      if (fiberKey) {
        let fiber = rootEl[fiberKey];
        const visited = new Set();
        const queue = [fiber];
        let iterations = 0;
        while (queue.length > 0 && iterations < 800) {
          iterations++;
          const node = queue.shift();
          if (!node || visited.has(node)) continue;
          visited.add(node);

          if (node.stateNode && typeof node.stateNode.queryRenderedFeatures === 'function') {
            return node.stateNode;
          }
          if (node.memoizedProps && node.memoizedProps.map && typeof node.memoizedProps.map.queryRenderedFeatures === 'function') {
            return node.memoizedProps.map;
          }
          if (node.memoizedState) {
            let s = node.memoizedState;
            while (s) {
              if (s.memoizedState && typeof s.memoizedState.queryRenderedFeatures === 'function') {
                return s.memoizedState;
              }
              if (s.memoizedState && s.memoizedState.map && typeof s.memoizedState.map.queryRenderedFeatures === 'function') {
                return s.memoizedState.map;
              }
              s = s.next;
            }
          }
          if (node.child) queue.push(node.child);
          if (node.sibling) queue.push(node.sibling);
        }
      }
    }

    try {
      for (const key of Object.getOwnPropertyNames(window)) {
        try {
          const val = window[key];
          if (val && typeof val === 'object' && typeof val.queryRenderedFeatures === 'function' && typeof val.getCenter === 'function') {
            return val;
          }
        } catch (e) {}
      }
    } catch (e) {}

    return null;
  }

  // 8. Reliable Single-Window Camera Navigation (In-Memory -> PushState -> In-Window Assign Fallback)
  function navigateCorridor(corridor) {
    activeCorridor = corridor;

    document.querySelectorAll('.pierre-pill').forEach(pill => {
      const idx = parseInt(pill.getAttribute('data-index'), 10);
      pill.classList.toggle('active', CORRIDORS[idx].name === corridor.name);
    });

    const urlObj = new URL(window.location.href);
    const existingLayers = urlObj.searchParams.get('layers') || 'tx,datacenters,hpoints,rowTx,rowSubs';

    // Strictly ensure &panel=closed is NEVER set
    urlObj.searchParams.delete('panel');
    urlObj.searchParams.set('lat', corridor.lat.toFixed(4));
    urlObj.searchParams.set('lng', corridor.lng.toFixed(4));
    urlObj.searchParams.set('z', corridor.z.toFixed(1));
    urlObj.searchParams.set('layers', existingLayers);

    const targetUrl = urlObj.toString();

    // 1. Direct in-memory map pan if available
    const map = findMapboxMap();
    let pannedInMemory = false;
    if (map && typeof map.flyTo === 'function') {
      try {
        map.flyTo({
          center: [corridor.lng, corridor.lat],
          zoom: corridor.z,
          essential: true
        });
        pannedInMemory = true;
      } catch (err) {
        console.warn('[Pierre HUD] flyTo notice:', err);
      }
    }

    // 2. Dispatch pushState and popstate
    window.history.pushState({}, '', targetUrl);
    window.dispatchEvent(new PopStateEvent('popstate'));

    // 3. Fallback: if map did not pan in-memory, assign inside the exact same window
    if (!pannedInMemory) {
      setTimeout(() => {
        const currentUrl = window.location.href;
        if (!currentUrl.includes(`lat=${corridor.lat.toFixed(4)}`)) {
          window.location.assign(targetUrl);
        }
      }, 350);
    }
  }

  // 9. Deep Vector & Left-Panel DOM Scraper
  function scrapeLeftPanelSummary() {
    const summary = {
      is_open: false,
      fuel_breakdown: {},
      metrics: {},
      raw_categories: []
    };

    try {
      const allDivs = Array.from(document.querySelectorAll('div, aside, section, nav'));
      const drawerCandidates = allDivs.filter(el => {
        const rect = el.getBoundingClientRect();
        const style = window.getComputedStyle(el);
        return (
          rect.width >= 220 &&
          rect.width <= 450 &&
          rect.left <= 20 &&
          rect.top <= 120 &&
          rect.height >= 300 &&
          style.display !== 'none' &&
          style.visibility !== 'hidden' &&
          !el.id.includes('pierre')
        );
      });

      const drawer = drawerCandidates.sort((a, b) => b.innerText.length - a.innerText.length)[0];
      if (drawer) {
        summary.is_open = true;
        const text = drawer.innerText || '';

        const fuelRegex = /(Solar|Wind|Hydro|Hydroelectric|Nuclear|Gas|Natural Gas|Coal|Oil|Petroleum|Battery|Storage|Biomass|Geothermal|Other)[\s\:\-]*([0-9\.,]+)\s*(GW|MW|kW)?(?:\s*\(?([0-9\.,]+)\)?)?/gi;
        let match;
        while ((match = fuelRegex.exec(text)) !== null) {
          const fuel = match[1];
          const val = parseFloat(match[2].replace(/,/g, ''));
          const unit = match[3] || 'GW';
          const count = match[4] ? parseInt(match[4].replace(/,/g, ''), 10) : null;
          summary.fuel_breakdown[fuel] = {
            capacity: val,
            unit: unit,
            count: count
          };
        }

        const totalMatch = text.match(/Total\s*(?:Capacity)?[\s\:\-]+([0-9\.,]+)\s*(GW|MW)/i);
        if (totalMatch) {
          summary.metrics.total_capacity = parseFloat(totalMatch[1].replace(/,/g, ''));
          summary.metrics.total_capacity_unit = totalMatch[2];
        }

        const headers = Array.from(drawer.querySelectorAll('h1, h2, h3, h4, h5, [class*="title"], [class*="header"]'))
          .map(h => h.textContent.trim())
          .filter(t => t.length > 0 && t.length < 50);
        summary.raw_categories = Array.from(new Set(headers));
      }
    } catch (err) {
      console.warn('[Pierre HUD] Panel scrape warning:', err);
    }

    return summary;
  }

  function extractRenderedVectorFeatures(map) {
    if (!map || typeof map.queryRenderedFeatures !== 'function') {
      return {
        plants: [],
        transmission_lines: [],
        datacenters: [],
        substations: [],
        rendered_features: [],
        summary_metrics: { note: 'Mapbox instance not directly hookable via DOM' }
      };
    }

    try {
      const rawFeatures = map.queryRenderedFeatures();
      const seen = new Set();
      const plants = [];
      const lines = [];
      const datacenters = [];
      const substations = [];
      const deduplicated = [];

      let totalCapacityMW = 0;

      for (const feat of rawFeatures) {
        if (deduplicated.length >= 2500) break;
        const props = feat.properties || {};
        const layerId = (feat.layer && feat.layer.id) || '';
        const sourceLayer = feat.sourceLayer || '';
        const lowerLayer = (layerId + ' ' + sourceLayer).toLowerCase();

        if (/background|water|transit|landcover|landuse|hillshade|building|admin|boundary-/.test(lowerLayer) &&
            !/power|plant|grid|line|sub|trans|dc|center|energy/.test(lowerLayer)) {
          continue;
        }

        const idKey = feat.id != null ? `${feat.id}_${layerId}` : `${JSON.stringify(props)}_${layerId}`;
        if (seen.has(idKey)) continue;
        seen.add(idKey);

        const geomType = feat.geometry ? feat.geometry.type : null;
        let coords = null;
        if (feat.geometry && geomType === 'Point' && Array.isArray(feat.geometry.coordinates)) {
          coords = feat.geometry.coordinates;
        }

        const record = {
          id: feat.id,
          layer: layerId,
          sourceLayer: sourceLayer,
          geometryType: geomType,
          coordinates: coords,
          properties: props
        };
        deduplicated.push(record);

        const pStr = JSON.stringify(props).toLowerCase();
        const capMW = parseFloat(props.capacity_mw || props.capacity || props.mw || props.total_mw || props.Capacity || props.MW || 0) || 0;
        if (capMW > 0) totalCapacityMW += capMW;

        const isPlant = /plant|gen|power|fuel|solar|wind|hydro|nuclear|gas|coal|biomass|generator/.test(lowerLayer) ||
                        /plant|generator|capacity_mw|fuel_type|primsource/.test(pStr);
        const isLine = /line|tx|transmission|kv|circuit|wire|rowtx/.test(lowerLayer) ||
                       /voltage|kv|circuits|transmission/.test(pStr);
        const isDc = /datacenter|dc|compute|data_center/.test(lowerLayer) ||
                     /datacenter|data_center/.test(pStr);
        const isSub = /sub|substation|rowsubs|switchyard/.test(lowerLayer) ||
                      /substation|sub_type/.test(pStr);

        if (isPlant) {
          plants.push({
            id: feat.id,
            name: props.name || props.plant_name || props.NAME || props.facility || 'Power Plant',
            fuel: props.fuel || props.fuel_type || props.primsource || props.type || 'Unknown Fuel',
            capacity_mw: capMW,
            operator: props.operator || props.utility || props.owner || null,
            state: props.state || props.province || null,
            coordinates: coords,
            properties: props
          });
        } else if (isLine) {
          lines.push({
            id: feat.id,
            voltage_kv: props.voltage || props.kv || props.VOLTAGE || props.VOLT_CLASS || null,
            status: props.status || props.STATUS || 'OPERATIONAL',
            owner: props.owner || props.operator || props.OWNER || null,
            type: props.type || props.TYPE || 'AC',
            properties: props
          });
        } else if (isDc) {
          datacenters.push({
            id: feat.id,
            name: props.name || props.facility || props.operator || 'Data Center',
            tier: props.tier || null,
            capacity_mw: capMW,
            properties: props
          });
        } else if (isSub) {
          substations.push({
            id: feat.id,
            name: props.name || props.NAME || 'Substation',
            max_kv: props.max_kv || props.voltage || null,
            properties: props
          });
        }
      }

      return {
        plants: plants.slice(0, 1000),
        transmission_lines: lines.slice(0, 1000),
        datacenters: datacenters.slice(0, 500),
        substations: substations.slice(0, 500),
        rendered_features: deduplicated,
        summary_metrics: {
          total_rendered_features: deduplicated.length,
          plants_count: plants.length,
          lines_count: lines.length,
          datacenters_count: datacenters.length,
          substations_count: substations.length,
          total_capacity_mw_sum: Math.round(totalCapacityMW * 100) / 100
        }
      };
    } catch (err) {
      console.warn('[Pierre HUD] Error querying rendered features:', err);
      return {
        plants: [],
        transmission_lines: [],
        datacenters: [],
        substations: [],
        rendered_features: [],
        summary_metrics: { error: err.message }
      };
    }
  }

  // 10. Export Vector Snapshot Handler
  function bindExportButton() {
    const exportBtn = document.getElementById('pierre-export-btn');
    if (!exportBtn || exportBtn.hasAttribute('data-bound')) return;
    exportBtn.setAttribute('data-bound', 'true');

    exportBtn.addEventListener('click', async () => {
      if (exportBtn.classList.contains('saving')) return;

      exportBtn.classList.add('saving');
      exportBtn.innerHTML = `
        <svg class="pierre-status-dot" style="animation: pierrePulse 0.8s infinite;"></svg>
        <span>Extracting Vectors...</span>
      `;

      try {
        const map = findMapboxMap();
        const vectorData = extractRenderedVectorFeatures(map);
        const panelData = scrapeLeftPanelSummary();

        let viewport = {
          lat: activeCorridor.lat,
          lng: activeCorridor.lng,
          zoom: activeCorridor.z
        };

        if (map && typeof map.getCenter === 'function') {
          try {
            const center = map.getCenter();
            viewport.lat = center.lat;
            viewport.lng = center.lng;
            viewport.zoom = map.getZoom ? map.getZoom() : activeCorridor.z;
            if (map.getBounds) {
              const bounds = map.getBounds();
              viewport.bounds = {
                north: bounds.getNorth(),
                south: bounds.getSouth(),
                east: bounds.getEast(),
                west: bounds.getWest()
              };
            }
          } catch (e) {}
        } else {
          const urlObj = new URL(window.location.href);
          const qLat = parseFloat(urlObj.searchParams.get('lat'));
          const qLng = parseFloat(urlObj.searchParams.get('lng'));
          const qZ = parseFloat(urlObj.searchParams.get('z'));
          if (!isNaN(qLat)) viewport.lat = qLat;
          if (!isNaN(qLng)) viewport.lng = qLng;
          if (!isNaN(qZ)) viewport.zoom = qZ;
        }

        const payload = {
          corridor: activeCorridor.name,
          url: window.location.href,
          timestamp: new Date().toISOString(),
          viewport: viewport,
          summary_metrics: vectorData.summary_metrics,
          panel_summary: panelData,
          plants: vectorData.plants,
          transmission_lines: vectorData.transmission_lines,
          datacenters: vectorData.datacenters,
          substations: vectorData.substations,
          rendered_features: vectorData.rendered_features
        };

        const onSaveSuccess = (result) => {
          const plantCount = payload.plants.length;
          const lineCount = payload.transmission_lines.length;
          const featCount = payload.rendered_features.length;

          exportBtn.classList.remove('saving');
          exportBtn.classList.add('saved');
          exportBtn.innerHTML = `<span>✓ Saved (${plantCount}P / ${lineCount}L / ${featCount}F)</span>`;

          setTimeout(() => {
            exportBtn.classList.remove('saved');
            exportBtn.innerHTML = `
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
                <polyline points="7 10 12 15 17 10"></polyline>
                <line x1="12" y1="15" x2="12" y2="3"></line>
              </svg>
              <span>📥 Export Vector Snapshot</span>
            `;
          }, 2800);
        };

        if (window.pywebview && window.pywebview.api && window.pywebview.api.save_snapshot) {
          const res = await window.pywebview.api.save_snapshot(payload);
          onSaveSuccess(res);
        } else {
          const remoteEndpoint = window.__PIERRE_API_ENDPOINT__ || 'http://localhost:8055/api/snapshot';
          const res = await fetch(remoteEndpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
          });
          const data = await res.json();
          if (data.status === 'success') {
            onSaveSuccess(data);
          } else {
            alert('Export failed: ' + (data.message || 'unknown error'));
            exportBtn.classList.remove('saving');
          }
        }
      } catch (err) {
        console.error('[Pierre HUD] Snapshot export error:', err);
        alert('Snapshot error: ' + err.message);
        exportBtn.classList.remove('saving');
        exportBtn.innerHTML = `<span>Export Failed</span>`;
        setTimeout(() => {
          exportBtn.innerHTML = `<span>📥 Export Vector Snapshot</span>`;
        }, 2000);
      }
    });
  }

  // 11. Initial Render & Persistent DOM Watchdog (re-mounts if Next.js re-renders)
  renderFloatingDock();

  setInterval(() => {
    if (!document.getElementById('pierre-floating-dock') && document.body) {
      renderFloatingDock();
    }
  }, 1500);

  console.log('[Pierre HUD] Single-Window Floating Command Dock mounted successfully.');
})();
