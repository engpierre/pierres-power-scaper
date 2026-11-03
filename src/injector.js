(function() {
  // =========================================================================
  // PIERRE'S POWER SCRAPER — ZERO-OCCLUSION FLOATING DOCK & ENBRIDGE EXTRACTOR
  // =========================================================================

  // 1. Host Guard: Prevent entrapment on localhost / 127.0.0.1 static landing cards
  const currentHost = window.location.hostname;
  if (currentHost === 'localhost' || currentHost === '127.0.0.1') {
    window.location.replace(
      'https://opengridworks.com/power-plants?lat=49.5&lng=-96.0&z=3.8&layers=tx,datacenters,hpoints,rowTx,rowSubs'
    );
    return;
  }

  // 2. In-Window Navigation Lock & OAuth Whitelist
  // Preserves Google Sign-In popups/background refreshes while trapping all other navigations
  const originalWindowOpen = window.open;
  const OAUTH_DOMAINS = [
    'accounts.google.com',
    'apis.google.com',
    'googleapis.com',
    'firebaseapp.com',
    'google.com',
    'gstatic.com'
  ];

  function isOAuthUrl(url) {
    if (!url) return false;
    try {
      const parsed = new URL(url, window.location.href);
      return OAUTH_DOMAINS.some(d => parsed.hostname.includes(d));
    } catch (e) {
      return false;
    }
  }

  window.open = function(url, target, features) {
    if (url) {
      if (isOAuthUrl(url)) {
        return originalWindowOpen ? originalWindowOpen.call(window, url, target, features) : window;
      }
      window.location.assign(url);
    }
    return window;
  };

  document.addEventListener('click', function(e) {
    const anchor = e.target.closest('a[target="_blank"]');
    if (anchor && anchor.href) {
      if (isOAuthUrl(anchor.href)) {
        return; // Allow Google OAuth token refresh / popups
      }
      e.preventDefault();
      window.location.assign(anchor.href);
    }
  }, true);

  // 3. TrustedHTML Safe Assignment Helper (bypasses CSP restrictions on external sites like submarinecablemap.com)
  function setSafeHTML(element, htmlString) {
    if (!element) return;
    if (window.trustedTypes && typeof window.trustedTypes.createPolicy === 'function') {
      try {
        let policy = window.__pierreTrustedPolicy;
        if (!policy) {
          try {
            policy = window.trustedTypes.createPolicy('pierrePolicy', {
              createHTML: (s) => s
            });
          } catch (e) {
            policy = window.trustedTypes.defaultPolicy || { createHTML: (s) => s };
          }
          window.__pierreTrustedPolicy = policy;
        }
        element.innerHTML = policy.createHTML(htmlString);
        return;
      } catch (err) {
        console.warn('[Pierre HUD] TrustedHTML policy notice, falling back to DOMParser:', err);
      }
    }

    try {
      element.innerHTML = htmlString;
    } catch (err) {
      try {
        const parser = new DOMParser();
        const doc = parser.parseFromString(htmlString, 'text/html');
        element.replaceChildren(...doc.body.childNodes);
      } catch (fallbackErr) {
        console.error('[Pierre HUD] Failed to assign safe HTML:', fallbackErr);
      }
    }
  }

  // 4. Auth Vault Sync Engine (guarantees Clerk / Google OAuth token persistence across restarts)
  const AUTH_KEY_PATTERNS = ['clerk', '__clerk', 'jwt', 'token', 'session', 'auth', 'user', 'ogw'];

  function extractAuthTokens() {
    const tokens = {};
    try {
      for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i);
        if (!key) continue;
        const lower = key.toLowerCase();
        if (AUTH_KEY_PATTERNS.some(p => lower.includes(p))) {
          tokens[key] = localStorage.getItem(key);
        }
      }
    } catch (e) {}
    return tokens;
  }

  async function syncAuthVaultToDisk() {
    if (!window.location.hostname.includes('opengridworks.com')) return;
    if (!window.pywebview || !window.pywebview.api || !window.pywebview.api.save_auth_vault) return;
    const tokens = extractAuthTokens();
    if (Object.keys(tokens).length === 0) return;
    try {
      await window.pywebview.api.save_auth_vault({
        timestamp: new Date().toISOString(),
        hostname: window.location.hostname,
        localStorage: tokens,
        cookie: document.cookie
      });
    } catch (e) {}
  }

  async function restoreAuthVaultFromDisk() {
    if (!window.location.hostname.includes('opengridworks.com')) return;
    if (!window.pywebview || !window.pywebview.api || !window.pywebview.api.load_auth_vault) return;
    try {
      const vault = await window.pywebview.api.load_auth_vault();
      if (!vault || !vault.localStorage) return;
      let restored = 0;
      for (const [key, val] of Object.entries(vault.localStorage)) {
        if (!localStorage.getItem(key) && val) {
          localStorage.setItem(key, val);
          restored++;
        }
      }
      if (restored > 0) {
        console.log(`[Pierre HUD] Restored ${restored} auth tokens from Auth Vault.`);
        window.dispatchEvent(new Event('storage'));
      }
    } catch (e) {}
  }

  setTimeout(restoreAuthVaultFromDisk, 600);
  setInterval(syncAuthVaultToDisk, 4000);
  window.addEventListener('beforeunload', syncAuthVaultToDisk);
  window.addEventListener('pagehide', syncAuthVaultToDisk);
  window.save_auth_state = syncAuthVaultToDisk;

  // 5. Deep Shadow-DOM Piercers & Ultra-Resilient "Interconnection Agreement" Modal Gate
  function querySelectorAllDeep(selector, root = document) {
    const results = [];
    const seen = new Set();

    function search(node) {
      if (!node || seen.has(node)) return;
      seen.add(node);

      try {
        if (typeof node.querySelectorAll === 'function') {
          const matched = node.querySelectorAll(selector);
          for (let i = 0; i < matched.length; i++) {
            results.push(matched[i]);
          }
        }
      } catch (e) {}

      // Discover nested open shadow roots across child elements
      const elements = node.querySelectorAll ? node.querySelectorAll('*') : [];
      for (let i = 0; i < elements.length; i++) {
        const el = elements[i];
        if (el && el.shadowRoot && !seen.has(el.shadowRoot)) {
          search(el.shadowRoot);
        }
      }
    }

    search(root);
    return results;
  }

  function querySelectorDeep(selector, root = document) {
    const list = querySelectorAllDeep(selector, root);
    return list.length > 0 ? list[0] : null;
  }

  function isCloseButton(el) {
    if (!el) return false;
    const aria = (el.getAttribute('aria-label') || '').toLowerCase();
    if (aria === 'close' || aria.includes('close') || aria === 'dismiss') return true;
    const txt = (el.textContent || '').trim();
    if (txt === '✕' || txt === '×' || txt === 'X' || txt === 'Close') return true;
    if (el.classList && (el.classList.contains('close') || el.classList.contains('cl-modalCloseButton'))) return true;
    if (!txt && el.querySelector('svg') && !aria) return true;
    return false;
  }

  function autoAcceptAgreement() {
    try {
      const bodyText = (document.body && document.body.innerText) || '';

      // Hard Guard 1: Must contain "Interconnection Agreement" or "Terms of Use"
      if (!bodyText.includes('Interconnection Agreement') && !bodyText.includes('Terms of Use')) {
        return false;
      }

      // Hard Guard 2: NEVER run if screen contains "Show more layers" or "Create a free account"
      if (bodyText.includes('Show more layers') || bodyText.includes('Create a free account')) {
        return false;
      }

      // Hard Guard 3: If an active auth form or Clerk modal is present, NEVER touch dialogs or backdrops
      const hasAuthForm = !!querySelectorDeep('.cl-rootBox, .cl-card, .cl-signIn-root, .cl-signUp-root, form, input[type="password"], input[name="identifier"], input[placeholder*="email" i]');
      if (hasAuthForm) {
        return false;
      }

      let acted = false;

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

      // Strictly enforce: Never click any button whose text is not strictly /^(accept\s*(&|and)?\s*continue|i\s*agree)$/i
      const acceptRegex = /^(accept\s*(&|and)?\s*continue|i\s*agree)$/i;
      const buttons = Array.from(document.querySelectorAll('button, .terms-gate-accept'));
      const acceptBtn = buttons.find(b => {
        const t = (b.textContent || '').trim();
        return acceptRegex.test(t);
      });

      if (acceptBtn) {
        if (acceptBtn.disabled) {
          acceptBtn.disabled = false;
          acceptBtn.removeAttribute('disabled');
        }
        acceptBtn.click();
        acted = true;
      }

      const modalElements = Array.from(document.querySelectorAll('div, section')).filter(el => {
        const txt = el.textContent || '';
        return txt.includes('Interconnection Agreement') && !txt.includes('Show more layers') && !txt.includes('Create a free account') && (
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

      return acted;
    } catch (err) {
      console.warn('[Pierre HUD] Auto-accept agreement error:', err);
      return false;
    }
  }

  autoAcceptAgreement();

  let agreementPollAttempts = 0;
  const agreementObserver = setInterval(() => {
    agreementPollAttempts++;
    autoAcceptAgreement();

    const canvas = document.querySelector('canvas.mapboxgl-canvas, canvas.maplibregl-canvas');
    const dialog = Array.from(document.querySelectorAll('*')).find(el => {
      const txt = el.textContent || '';
      return txt.includes('Interconnection Agreement') && !txt.includes('Show more layers');
    });
    if ((canvas && !dialog && agreementPollAttempts > 15) || agreementPollAttempts > 80) {
      clearInterval(agreementObserver);
    }
  }, 250);

  try {
    const domObserver = new MutationObserver((mutations) => {
      for (const m of mutations) {
        if (m.addedNodes && m.addedNodes.length > 0) {
          const hasDialog = Array.from(m.addedNodes).some(n => 
            n.nodeType === 1 && n.textContent && n.textContent.includes('Interconnection Agreement') && !n.textContent.includes('Show more layers')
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

  // 6. Autonomous OpenGridWorks Programmatic Clerk SDK & Reactive Gate Interceptor
  function updatePierreAuthBadge(text, color = '#10b981') {
    const statusText = document.getElementById('pierre-status-text');
    const statusDot = document.getElementById('pierre-status-dot');
    const authStatus = document.getElementById('pierre-auth-status');
    if (statusText) statusText.textContent = text;
    if (statusDot && color) {
      statusDot.style.backgroundColor = color;
      statusDot.style.boxShadow = `0 0 6px ${color}`;
    }
    if (authStatus && color) {
      authStatus.style.color = color;
    }
  }

  function showPierreToast(message, durationMs = 3500) {
    let toast = document.getElementById('pierre-auth-toast');
    if (!toast) {
      toast = document.createElement('div');
      toast.id = 'pierre-auth-toast';
      toast.style.cssText = `
        position: fixed;
        bottom: 80px;
        left: 50%;
        transform: translateX(-50%);
        z-index: 100000;
        background: rgba(15, 23, 42, 0.95);
        border: 1px solid #06b6d4;
        border-radius: 8px;
        padding: 8px 16px;
        color: #f8fafc;
        font-size: 11.5px;
        font-weight: 600;
        box-shadow: 0 8px 24px rgba(0,0,0,0.7), 0 0 12px rgba(6,182,212,0.3);
        display: flex;
        align-items: center;
        gap: 8px;
        transition: opacity 0.2s ease;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      `;
      document.body.appendChild(toast);
    }
    setSafeHTML(toast, `<span>⚡ ${message}</span>`);
    toast.style.display = 'flex';
    toast.style.opacity = '1';
    if (window.__pierreToastTimer) clearTimeout(window.__pierreToastTimer);
    window.__pierreToastTimer = setTimeout(() => {
      if (toast) {
        toast.style.opacity = '0';
        setTimeout(() => { toast.style.display = 'none'; }, 200);
      }
    }, durationMs);
  }

  function setNativeValue(el, val) {
    if (!el) return;
    const valueSetter = Object.getOwnPropertyDescriptor(el, 'value')?.set;
    const prototype = Object.getPrototypeOf(el);
    const prototypeValueSetter = Object.getOwnPropertyDescriptor(prototype, 'value')?.set;
    if (prototypeValueSetter && valueSetter !== prototypeValueSetter) {
      prototypeValueSetter.call(el, val);
    } else if (valueSetter) {
      valueSetter.call(el, val);
    } else {
      el.value = val;
    }
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  }

  function waitFor(predicate, timeout = 10000, interval = 200) {
    return new Promise((resolve) => {
      const start = Date.now();
      const timer = setInterval(() => {
        try {
          const res = predicate();
          if (res) {
            clearInterval(timer);
            resolve(res);
            return;
          }
        } catch (e) {}
        if (Date.now() - start >= timeout) {
          clearInterval(timer);
          resolve(null);
        }
      }, interval);
    });
  }

  function isUserAuthenticated() {
    // 1. Primary Clerk SDK check (Ground Truth)
    if (window.Clerk && (window.Clerk.user || (window.Clerk.session && window.Clerk.session.status === 'active'))) {
      return true;
    }

    // 2. Cookie check for Clerk session / JWT
    const hasCookieToken = document.cookie.split(';').some(c => {
      const [k, v] = c.trim().split('=');
      return (k.includes('__client') || k.includes('__session') || k.includes('clerk')) && v && v.length > 20;
    });

    // 3. Local / Session storage check for Clerk token
    const tokens = extractAuthTokens();
    const hasStorageToken = Object.keys(tokens).some(k => 
      (k.includes('clerk') || k.includes('token') || k.includes('jwt') || k.includes('session')) && 
      tokens[k] && tokens[k].length > 20
    );

    // 4. UI indicators (user button / avatar / logout)
    const userTrigger = querySelectorDeep(
      '.cl-userButtonTrigger, .cl-userButton-root, button[aria-label*="user" i], button[aria-label*="account" i], button[aria-label*="profile" i]'
    );
    const hasLogout = querySelectorAllDeep('button, a').some(b => {
      const t = (b.textContent || '').trim();
      return /^(sign out|log out|déconnexion)$/i.test(t);
    });

    if ((hasCookieToken || hasStorageToken) && (userTrigger || hasLogout)) {
      return true;
    }

    return false;
  }

  function detectGateModal() {
    const candidates = querySelectorAllDeep('h1, h2, h3, h4, [role="heading"], p, span, div[role="dialog"], .modal, [class*="modal" i]');
    for (const el of candidates) {
      const t = (el.textContent || '').trim();
      if (t.length > 0 && t.length < 350) {
        if (t.includes('Show more layers') || t.includes('Create a free account to show additional map layers')) {
          return el.closest('[role="dialog"], .modal, [class*="modal" i], [class*="dialog" i]') || el.parentElement || el;
        }
      }
    }
    return null;
  }

  async function waitForClerk(timeoutMs = 4000) {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
      if (window.Clerk && (window.Clerk.loaded || window.Clerk.client)) {
        if (!window.Clerk.loaded && typeof window.Clerk.load === 'function') {
          try { await window.Clerk.load(); } catch (e) {}
        }
        return window.Clerk;
      }
      await new Promise(r => setTimeout(r, 120));
    }
    return (window.Clerk && (window.Clerk.loaded || window.Clerk.client)) ? window.Clerk : null;
  }

  // Programmatic Clerk JS SDK Authentication (Primary Zero-Race Path)
  async function runProgrammaticClerkAuth(config) {
    const clerk = await waitForClerk(4000);
    if (!clerk || !clerk.client) {
      console.log('[Pierre HUD] Clerk client SDK not available on window. Falling back to Shadow DOM piercer.');
      return false;
    }

    console.log('[Pierre HUD] Clerk client SDK loaded. Starting programmatic authentication...');
    updatePierreAuthBadge('⏳ CLERK SDK...', '#38bdf8');
    showPierreToast('⚡ Initiating programmatic Clerk SDK authentication...', 3000);

    // If user already authenticated in Clerk
    if (clerk.user) {
      console.log('[Pierre HUD] Clerk SDK: User already authenticated:', clerk.user.primaryEmailAddress?.emailAddress);
      updatePierreAuthBadge('🔒 AUTH LOCKED', '#10b981');
      showPierreToast('🔒 Clerk Session Active & Verified!', 3500);
      if (typeof window.save_auth_state === 'function') window.save_auth_state();
      return true;
    }

    // Step A: Try Programmatic Sign-In First
    let signInComplete = false;
    try {
      console.log('[Pierre HUD] Clerk SDK: Attempting signIn.create for', config.email);
      const si = await clerk.client.signIn.create({
        identifier: config.email,
        password: config.password,
      });

      if (si.status === 'complete') {
        console.log('[Pierre HUD] Clerk SDK: Sign-In COMPLETE. Setting active session:', si.createdSessionId);
        await clerk.setActive({ session: si.createdSessionId });
        signInComplete = true;
      } else if (si.status === 'needs_first_factor' || si.status === 'needs_second_factor') {
        console.log('[Pierre HUD] Clerk SDK: Sign-In requires OTP. Factors:', si.supportedFirstFactors);
        const emailFactor = (si.supportedFirstFactors || []).find(f => f.strategy === 'email_code');
        if (emailFactor) {
          await si.prepareFirstFactor({ strategy: 'email_code', emailAddressId: emailFactor.emailAddressId });
          showPierreToast('⏳ Waiting for 6-digit Proton Mail OTP...', 10000);
          updatePierreAuthBadge('⏳ FETCHING OTP...', '#f59e0b');

          let otpCode = null;
          if (window.pywebview && window.pywebview.api && window.pywebview.api.get_email_otp) {
            const res = await window.pywebview.api.get_email_otp(60);
            otpCode = (res && typeof res === 'object') ? res.code : res;
          } else {
            const endpoint = window.__PIERRE_API_ENDPOINT__ ? window.__PIERRE_API_ENDPOINT__.replace('/api/snapshot', '/api/otp') : '/api/otp';
            const r = await fetch(endpoint + '?timeout=60');
            const j = await r.json();
            otpCode = j?.code;
          }

          if (otpCode) {
            const verified = await si.attemptFirstFactor({ strategy: 'email_code', code: String(otpCode).trim() });
            if (verified.status === 'complete') {
              await clerk.setActive({ session: verified.createdSessionId });
              signInComplete = true;
            }
          }
        }
      }
    } catch (err) {
      console.warn('[Pierre HUD] Clerk SDK: Sign-In error (will attempt Sign-Up):', err?.message || err);
    }

    if (signInComplete) {
      if (window.pywebview && window.pywebview.api && window.pywebview.api.mark_account_registered) {
        try { await window.pywebview.api.mark_account_registered(); } catch (e) {}
      }
      if (typeof window.save_auth_state === 'function') window.save_auth_state();
      updatePierreAuthBadge('🔒 AUTH LOCKED', '#10b981');
      showPierreToast('🔒 Authenticated via Clerk SDK!', 4000);
      return true;
    }

    // Step B: Programmatic Sign-Up + Automated Proton OTP Verification
    try {
      console.log('[Pierre HUD] Clerk SDK: Attempting signUp.create for', config.email);
      updatePierreAuthBadge('⏳ SIGNING UP...', '#38bdf8');
      showPierreToast(`Creating OpenGridWorks account for ${config.email}...`, 4000);

      const su = await clerk.client.signUp.create({
        emailAddress: config.email,
        password: config.password,
        firstName: config.first_name || 'Pierre',
        lastName: config.last_name || 'Rouleau'
      });

      console.log('[Pierre HUD] Clerk SDK: Sign-Up created. Preparing email_code verification...');
      await su.prepareEmailAddressVerification({ strategy: 'email_code' });
      showPierreToast('⏳ Waiting for 6-digit Proton Mail OTP...', 10000);
      updatePierreAuthBadge('⏳ FETCHING OTP...', '#f59e0b');

      let otpCode = null;
      if (window.pywebview && window.pywebview.api && window.pywebview.api.get_email_otp) {
        const res = await window.pywebview.api.get_email_otp(60);
        otpCode = (res && typeof res === 'object') ? res.code : res;
      } else {
        const endpoint = window.__PIERRE_API_ENDPOINT__ ? window.__PIERRE_API_ENDPOINT__.replace('/api/snapshot', '/api/otp') : '/api/otp';
        const r = await fetch(endpoint + '?timeout=60');
        const j = await r.json();
        otpCode = j?.code;
      }

      if (otpCode) {
        console.log('[Pierre HUD] Clerk SDK: Attempting email verification with OTP code:', otpCode);
        const verified = await su.attemptEmailAddressVerification({ code: String(otpCode).trim() });
        if (verified.status === 'complete') {
          console.log('[Pierre HUD] Clerk SDK: Sign-Up COMPLETE. Setting active session:', verified.createdSessionId);
          await clerk.setActive({ session: verified.createdSessionId });
          if (window.pywebview && window.pywebview.api && window.pywebview.api.mark_account_registered) {
            try { await window.pywebview.api.mark_account_registered(); } catch (e) {}
          }
          if (typeof window.save_auth_state === 'function') window.save_auth_state();
          updatePierreAuthBadge('🔒 AUTH LOCKED', '#10b981');
          showPierreToast('🔒 Account Created & Authenticated!', 4000);
          return true;
        } else {
          console.warn('[Pierre HUD] Clerk SDK: Sign-Up verification incomplete. Status:', verified.status);
        }
      } else {
        console.warn('[Pierre HUD] Clerk SDK: OTP retrieval timed out.');
        updatePierreAuthBadge('⚠️ OTP TIMEOUT', '#ef4444');
        showPierreToast('⚠️ Proton OTP retrieval timed out.', 4000);
      }
    } catch (err) {
      console.warn('[Pierre HUD] Clerk SDK: Sign-Up error:', err?.message || err);
      const errStr = JSON.stringify(err || {}).toLowerCase() + ' ' + (err?.message || '').toLowerCase();
      if (errStr.includes('already exists') || errStr.includes('form_identifier_exists')) {
        console.log('[Pierre HUD] Account already registered. Retrying Clerk Sign-In...');
        try {
          const si2 = await clerk.client.signIn.create({
            identifier: config.email,
            password: config.password,
          });
          if (si2.status === 'complete') {
            await clerk.setActive({ session: si2.createdSessionId });
            if (window.pywebview && window.pywebview.api && window.pywebview.api.mark_account_registered) {
              try { await window.pywebview.api.mark_account_registered(); } catch (e) {}
            }
            if (typeof window.save_auth_state === 'function') window.save_auth_state();
            updatePierreAuthBadge('🔒 AUTH LOCKED', '#10b981');
            showPierreToast('🔒 Clerk Authenticated & Active!', 4000);
            return true;
          }
        } catch (si2Err) {
          console.warn('[Pierre HUD] Secondary Sign-In attempt failed:', si2Err?.message || si2Err);
        }
      }
    }

    return false;
  }

  // Fallback Deep Shadow-DOM Piercer Authentication
  async function handleOtpVerification() {
    console.log('[Pierre HUD] Checking for OTP verification input via Deep Piercer...');
    const otpInputFound = await waitFor(() => {
      const single = querySelectorDeep(
        'input[autocomplete="one-time-code"], input[name*="code" i], input[maxlength="6"], input[placeholder*="code" i]'
      );
      if (single) return { type: 'single', el: single };
      const multi = querySelectorAllDeep(
        'input[maxlength="1"], input[data-index], .cl-otpCodeField input, input[name*="code-"]'
      );
      if (multi.length >= 6) return { type: 'multi', elements: multi.slice(0, 6) };
      return null;
    }, 15000);

    if (otpInputFound) {
      console.log('[Pierre HUD] OTP verification input detected. Requesting 6-digit code from Proton Mail...');
      updatePierreAuthBadge('⏳ FETCHING OTP...', '#f59e0b');
      showPierreToast('⏳ Fetching 6-digit code from Proton Mail...', 10000);

      let otpRes = null;
      try {
        if (window.pywebview && window.pywebview.api && window.pywebview.api.get_email_otp) {
          otpRes = await window.pywebview.api.get_email_otp(45);
        } else {
          const endpoint = window.__PIERRE_API_ENDPOINT__ ? window.__PIERRE_API_ENDPOINT__.replace('/api/snapshot', '/api/otp') : '/api/otp';
          const r = await fetch(endpoint + '?timeout=45');
          otpRes = await r.json();
        }
      } catch (err) {
        console.error('[Pierre HUD] Error calling get_email_otp:', err);
      }

      if (otpRes && (otpRes.status === 'success' || otpRes.code)) {
        const code = String(otpRes.code || otpRes).trim();
        console.log('[Pierre HUD] Received OTP code from Proton Mail:', code);
        updatePierreAuthBadge(`⚡ INJECTING OTP: ${code}`, '#06b6d4');
        showPierreToast(`⚡ Injecting OTP code: ${code}`, 3000);

        if (otpInputFound.type === 'single') {
          otpInputFound.el.focus();
          setNativeValue(otpInputFound.el, code);
        } else if (otpInputFound.type === 'multi') {
          const boxes = otpInputFound.elements;
          for (let i = 0; i < boxes.length && i < code.length; i++) {
            boxes[i].focus();
            setNativeValue(boxes[i], code[i]);
            boxes[i].dispatchEvent(new KeyboardEvent('keydown', { key: code[i], bubbles: true }));
            boxes[i].dispatchEvent(new KeyboardEvent('keyup', { key: code[i], bubbles: true }));
            await new Promise(r => setTimeout(r, 60));
          }
        }

        await new Promise(r => setTimeout(r, 500));
        const verifyButtons = querySelectorAllDeep('button[type="submit"], button.cl-formButtonPrimary').filter(b => !isCloseButton(b));
        const verifyBtn = verifyButtons[0];
        if (verifyBtn && !verifyBtn.disabled) {
          verifyBtn.click();
        }
      } else {
        console.warn('[Pierre HUD] Could not retrieve OTP code:', otpRes);
        updatePierreAuthBadge('⚠️ OTP TIMEOUT', '#ef4444');
        showPierreToast('⚠️ Proton OTP retrieval timed out.', 4000);
        return false;
      }
    }

    const authed = await waitFor(() => isUserAuthenticated(), 10000);
    return !!authed;
  }

  async function executeSignUpFlow(config, modal) {
    console.log('[Pierre HUD] Fallback Path A: Deep DOM Sign Up for', config.email);
    updatePierreAuthBadge('⏳ SIGNING UP...', '#38bdf8');
    showPierreToast(`Creating OpenGridWorks account for ${config.email}...`, 4000);

    // 1. Locate and click "Sign up" button (ensuring we NEVER click close buttons)
    const searchScope = modal || document;
    let buttons = querySelectorAllDeep('button, a, [role="button"], [role="tab"]', searchScope).filter(b => !isCloseButton(b));
    let signUpBtn = buttons.find(b => {
      const t = (b.textContent || '').trim().toLowerCase();
      return (t === 'sign up' || t === 'create account' || t === "s'inscrire") && !t.includes('sign in');
    });

    if (!signUpBtn && modal !== document) {
      buttons = querySelectorAllDeep('button, a, [role="button"], [role="tab"]').filter(b => !isCloseButton(b));
      signUpBtn = buttons.find(b => {
        const t = (b.textContent || '').trim().toLowerCase();
        return (t === 'sign up' || t === 'create account' || t === "s'inscrire") && !t.includes('sign in');
      });
    }

    if (signUpBtn) {
      console.log('[Pierre HUD] Clicking Sign Up button via Deep Piercer...');
      signUpBtn.click();
      await new Promise(r => setTimeout(r, 600));
    }

    // 2. Wait for registration form inputs using querySelectorDeep
    const formReady = await waitFor(() => {
      return querySelectorDeep('input[type="email"], input[name="emailAddress"], input[name="identifier"], input[name*="email" i]');
    }, 8000);

    if (!formReady) {
      console.warn('[Pierre HUD] Registration inputs did not appear via Deep Piercer.');
      return false;
    }

    // Populate First Name
    const firstNameInput = querySelectorDeep(
      'input[name="firstName"], input[name*="first" i], input[placeholder*="first" i], input[autocomplete="given-name"]'
    );
    if (firstNameInput) {
      firstNameInput.focus();
      setNativeValue(firstNameInput, config.first_name || 'Pierre');
      await new Promise(r => setTimeout(r, 120));
    }

    // Populate Last Name
    const lastNameInput = querySelectorDeep(
      'input[name="lastName"], input[name*="last" i], input[placeholder*="last" i], input[autocomplete="family-name"]'
    );
    if (lastNameInput) {
      lastNameInput.focus();
      setNativeValue(lastNameInput, config.last_name || 'Rouleau');
      await new Promise(r => setTimeout(r, 120));
    }

    // Populate Email
    const emailInput = querySelectorDeep(
      'input[type="email"], input[name="emailAddress"], input[name="identifier"], input[name*="email" i]'
    );
    if (emailInput) {
      emailInput.focus();
      setNativeValue(emailInput, config.email);
      await new Promise(r => setTimeout(r, 120));
    }

    // Populate Password
    const passwordInputs = querySelectorAllDeep('input[type="password"]');
    for (const pwIn of passwordInputs) {
      pwIn.focus();
      setNativeValue(pwIn, config.password);
      await new Promise(r => setTimeout(r, 120));
    }

    // Accept Terms checkbox if present
    const termsCheckbox = querySelectorDeep('input[type="checkbox"]:not(:checked), [role="checkbox"][aria-checked="false"]');
    if (termsCheckbox) {
      termsCheckbox.click();
      if (termsCheckbox.checked !== undefined) termsCheckbox.checked = true;
      termsCheckbox.dispatchEvent(new Event('change', { bubbles: true }));
      await new Promise(r => setTimeout(r, 120));
    }

    // Submit form (ensuring we NEVER click close buttons)
    const submitBtn = querySelectorDeep(
      'button.cl-formButtonPrimary, .cl-signUp-root button[type="submit"], button[type="submit"]'
    ) || querySelectorAllDeep('button').filter(b => !isCloseButton(b)).find(b => {
      const t = (b.textContent || '').trim().toLowerCase();
      return t === 'continue' || t === 'sign up' || t === 'create account';
    });

    if (submitBtn && !isCloseButton(submitBtn)) {
      console.log('[Pierre HUD] Submitting Sign Up form...');
      submitBtn.click();
    } else if (emailInput) {
      emailInput.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', bubbles: true }));
    }

    // 3. Auto-fallback: Check if account already exists
    const alreadyExists = await waitFor(() => {
      const errNodes = querySelectorAllDeep('.cl-formFieldErrorText, .cl-formAlert, .cl-alert, [role="alert"], p, span, div').filter(el => {
        const t = (el.textContent || '').trim().toLowerCase();
        return /already exists|already taken|already registered|sign in instead|account already/i.test(t);
      });
      return errNodes.length > 0 ? errNodes[0] : null;
    }, 3200, 200);

    if (alreadyExists) {
      console.log('[Pierre HUD] Account already registered! Switching to Sign In...');
      showPierreToast('Account already registered! Switching to Sign In...', 3000);
      if (window.pywebview && window.pywebview.api && window.pywebview.api.mark_account_registered) {
        try { await window.pywebview.api.mark_account_registered(); } catch (e) {}
      }
      const signInLink = querySelectorAllDeep('a, button, [role="button"], [role="tab"]').filter(b => !isCloseButton(b)).find(el => {
        const t = (el.textContent || '').trim().toLowerCase();
        return (t === 'sign in' || t === 'log in' || t.includes('sign in')) && !t.includes('sign up');
      });
      if (signInLink) {
        signInLink.click();
        await new Promise(r => setTimeout(r, 600));
      }
      return await executeSignInFlow(config, modal);
    }

    // 4. Handle OTP verification
    return await handleOtpVerification();
  }

  async function executeSignInFlow(config, modal) {
    console.log('[Pierre HUD] Fallback Path B: Deep DOM Sign In for', config.email);
    updatePierreAuthBadge('⏳ SIGNING IN...', '#38bdf8');
    showPierreToast(`Signing into OpenGridWorks via ${config.email}...`, 4000);

    // 1. Locate Sign In button if not already in sign-in form
    let emailInput = querySelectorDeep('input[type="email"], input[name="identifier"], input[placeholder*="email" i], input[name*="email" i]');
    if (!emailInput) {
      const searchScope = modal || document;
      let signInBtn = querySelectorAllDeep('button, a, [role="button"], [role="tab"]', searchScope).filter(b => !isCloseButton(b)).find(b => {
        const t = (b.textContent || '').trim().toLowerCase();
        return (t === 'sign in' || t === 'log in' || t === 'connexion') && !t.includes('sign up');
      });
      if (!signInBtn && modal !== document) {
        signInBtn = querySelectorAllDeep('button, a, [role="button"], [role="tab"]').filter(b => !isCloseButton(b)).find(b => {
          const t = (b.textContent || '').trim().toLowerCase();
          return (t === 'sign in' || t === 'log in' || t === 'connexion') && !t.includes('sign up');
        });
      }
      if (signInBtn) {
        console.log('[Pierre HUD] Clicking native Sign In button...');
        signInBtn.click();
        await new Promise(r => setTimeout(r, 500));
      }
      emailInput = await waitFor(() => 
        querySelectorDeep('input[type="email"], input[name="identifier"], input[placeholder*="email" i], input[name*="email" i]'),
        8000
      );
    }

    if (!emailInput) {
      console.warn('[Pierre HUD] Email input not found for Sign In.');
      return false;
    }

    // 2. Fill email
    console.log('[Pierre HUD] Filling email address...');
    emailInput.focus();
    setNativeValue(emailInput, config.email);
    await new Promise(r => setTimeout(r, 300));

    // Click Continue / Submit
    const continueBtn = querySelectorDeep('button[type="submit"], button.cl-formButtonPrimary, .cl-signIn-root button[type="submit"]');
    if (continueBtn && !isCloseButton(continueBtn)) {
      continueBtn.click();
    } else {
      emailInput.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', bubbles: true }));
    }

    // 3. Auto-fallback: Check if account does not exist / not found
    const notFoundError = await waitFor(() => {
      const errNodes = querySelectorAllDeep('.cl-formFieldErrorText, .cl-formAlert, .cl-alert, [role="alert"], p, span, div').filter(el => {
        const t = (el.textContent || '').trim().toLowerCase();
        return /not found|no account|doesn't exist|couldn't find|invalid identifier|user not found/i.test(t);
      });
      return errNodes.length > 0 ? errNodes[0] : null;
    }, 3200, 200);

    if (notFoundError) {
      console.log('[Pierre HUD] Account not found! Falling back to Path A (Sign Up)...');
      showPierreToast('Account does not exist yet. Switching to Sign Up...', 3000);
      const signUpLink = querySelectorAllDeep('a, button, [role="button"], [role="tab"]').filter(b => !isCloseButton(b)).find(el => {
        const t = (el.textContent || '').trim().toLowerCase();
        return (t === 'sign up' || t === 'create account' || t.includes('sign up')) && !t.includes('sign in');
      });
      if (signUpLink) {
        signUpLink.click();
        await new Promise(r => setTimeout(r, 600));
      }
      return await executeSignUpFlow(config, modal);
    }

    // 4. Fill password if password input appears
    const passwordInput = await waitFor(() => 
      querySelectorDeep('input[type="password"], input[name="password"]'),
      4000
    );

    if (passwordInput && config.password) {
      console.log('[Pierre HUD] Password field detected. Filling password...');
      passwordInput.focus();
      setNativeValue(passwordInput, config.password);
      await new Promise(r => setTimeout(r, 300));
      const pwSubmit = querySelectorDeep('button[type="submit"], button.cl-formButtonPrimary');
      if (pwSubmit && !isCloseButton(pwSubmit)) pwSubmit.click();
    }

    // 5. Handle OTP verification if requested
    return await handleOtpVerification();
  }

  async function runAutonomousOpenGridAuth(options = {}) {
    if (!window.location.hostname.includes('opengridworks.com')) return;
    if (window.__PIERRE_AUTH_IN_FLIGHT__ && !options.forceManual) return;

    if (!options.forceManual && !options.triggeredByGateModal && sessionStorage.getItem('__pierre_autologin_attempted__') === 'true') {
      return;
    }

    window.__PIERRE_AUTH_IN_FLIGHT__ = true;
    try {
      await new Promise(r => setTimeout(r, options.triggeredByGateModal ? 200 : 1200));

      // 1. Check if already logged in (skip if forceManual or an auth modal is actively open)
      const modal = options.modalElement || detectGateModal();
      if (isUserAuthenticated() && !options.forceManual && !modal) {
        console.log('[Pierre HUD] User already authenticated in OpenGridWorks.');
        updatePierreAuthBadge('🔒 AUTH LOCKED', '#10b981');
        sessionStorage.setItem('__pierre_autologin_attempted__', 'true');
        return;
      }

      // 2. Fetch login config
      if (!window.pywebview || !window.pywebview.api || !window.pywebview.api.get_login_config) {
        console.log('[Pierre HUD] pywebview login config bridge not available.');
        return;
      }

      let config = null;
      try {
        config = await window.pywebview.api.get_login_config();
      } catch (e) {
        console.warn('[Pierre HUD] Could not load login config:', e);
        return;
      }

      if (!config || !config.auto_login || !config.email) {
        return;
      }

      // 3. PRIMARY PATH: Direct Clerk JS SDK Programmatic Auth (Zero Modal Race)
      let sdkSuccess = false;
      try {
        sdkSuccess = await runProgrammaticClerkAuth(config);
      } catch (sdkErr) {
        console.warn('[Pierre HUD] Clerk SDK path encountered an issue:', sdkErr);
      }

      // 4. FALLBACK PATH: Deep Shadow-DOM Piercer DOM automation if SDK path did not authenticate
      if (!sdkSuccess && !isUserAuthenticated()) {
        console.log('[Pierre HUD] Executing Shadow DOM piercer fallback flow...');
        if (!config.account_registered) {
          await executeSignUpFlow(config, modal);
        } else {
          await executeSignInFlow(config, modal);
        }
      }

      // 5. Post-auth check and persistence
      await new Promise(r => setTimeout(r, 1500));
      if (isUserAuthenticated()) {
        console.log('[Pierre HUD] Autonomous authentication SUCCESSFUL! Locking vault...');
        if (window.pywebview && window.pywebview.api && window.pywebview.api.mark_account_registered) {
          try { await window.pywebview.api.mark_account_registered(); } catch (e) {}
        }
        updatePierreAuthBadge('🔒 AUTH LOCKED', '#10b981');
        showPierreToast('🔒 Auth Locked & Synced to Vault!', 4000);
        await syncAuthVaultToDisk();
        sessionStorage.setItem('__pierre_autologin_attempted__', 'true');
      } else {
        updatePierreAuthBadge('LIVE', '#10b981');
      }
    } catch (err) {
      console.error('[Pierre HUD] Autonomous auth error:', err);
      updatePierreAuthBadge('LIVE', '#10b981');
    } finally {
      window.__PIERRE_AUTH_IN_FLIGHT__ = false;
    }
  }

  // Reactive "Show more layers" Gate Modal Observer
  let gateModalObserver = null;
  function setupGateModalObserver() {
    if (gateModalObserver) return;
    try {
      gateModalObserver = new MutationObserver(() => {
        if (window.__PIERRE_AUTH_IN_FLIGHT__) return;
        const modal = detectGateModal();
        if (modal) {
          console.log('[Pierre HUD] "Show more layers" gate modal detected dynamically!');
          sessionStorage.removeItem('__pierre_autologin_attempted__');
          runAutonomousOpenGridAuth({ triggeredByGateModal: true, modalElement: modal });
        }
      });
      gateModalObserver.observe(document.documentElement, { childList: true, subtree: true });
    } catch (e) {
      console.warn('[Pierre HUD] Gate modal observer error:', e);
    }
  }

  // 7. Enbridge ($ENB) Dual View Corridors & Preset Definitions
  const ENB_VIEWS = [
    {
      name: 'ENB Great Lakes / Dawn Gas Hub / Line 5 & 9',
      tag: 'Dawn/L5/L9',
      lat: 43.8,
      lng: -81.2,
      z: 5.6,
      sub: 'Dawn Gas Storage ➔ Parkway GTA & Line 5/9'
    },
    {
      name: 'ENB Western Mainline / BC Gas / Calgary HQ',
      tag: 'Mainline/BC',
      lat: 52.5,
      lng: -114.0,
      z: 5.3,
      sub: 'Edmonton/Hardisty ➔ Superior & BC Westcoast'
    }
  ];

  let enbViewIndex = 0;

  const CORRIDORS = [
    { name: 'QC ➔ NY (CHPE)', label: 'QC ➔ NY', tag: 'CHPE', lat: 44.8, lng: -74.2, z: 7.0 },
    { name: 'ON ➔ NYISO (Nuclear)', label: 'ON ➔ NYISO', tag: 'Nuclear', lat: 43.8, lng: -78.8, z: 7.0 },
    { name: 'Midwest ➔ MISO', label: 'Midwest', tag: 'MISO', lat: 47.2, lng: -88.5, z: 6.2 },
    { name: 'Western Intertie', label: 'West Intertie', tag: 'AB/BC', lat: 50.8, lng: -114.5, z: 6.5 },
    { name: 'Atlantic Hub', label: 'Atlantic', tag: 'Maritime', lat: 45.2, lng: -66.5, z: 6.8 },
    { name: 'Macro CAN-US', label: 'Macro', tag: 'CAN-US', lat: 49.5, lng: -96.0, z: 3.8 }
  ];

  let activeCorridor = CORRIDORS[5]; // Default to Macro CAN-US

  // 5. Embedded Fallback GeoJSON for Enbridge Infrastructure
  const EMBEDDED_ENBRIDGE_GEOJSON = {
    "type": "FeatureCollection",
    "features": [
      {
        "type": "Feature",
        "properties": {
          "name": "Enbridge Dawn-Parkway System",
          "system": "Enbridge Gas Transmission",
          "commodity": "Natural Gas",
          "capacity": "4.8 Bcf/d",
          "stroke": "#f59e0b",
          "stroke_width": 3.8,
          "description": "Dawn Storage Hub ➔ Parkway Gate (GTA) ➔ Ottawa & St. Lawrence tie"
        },
        "geometry": {
          "type": "LineString",
          "coordinates": [
            [-82.2120, 42.5915], [-81.9420, 42.7230], [-81.2450, 42.9840],
            [-80.7480, 43.1420], [-80.0520, 43.3210], [-79.8035, 43.5820],
            [-79.4163, 43.7615], [-78.8986, 43.9120], [-77.3450, 44.1800],
            [-75.6972, 45.4215]
          ]
        }
      },
      {
        "type": "Feature",
        "properties": {
          "name": "Enbridge BC Westcoast Pipeline",
          "system": "BC Pipeline",
          "commodity": "Natural Gas",
          "capacity": "3.6 Bcf/d",
          "stroke": "#f59e0b",
          "stroke_width": 3.2,
          "description": "Fort Nelson/Fort St. John ➔ Vancouver & Huntingdon/Sumas US Export"
        },
        "geometry": {
          "type": "LineString",
          "coordinates": [
            [-122.6972, 58.8050], [-120.8520, 56.2520], [-122.7497, 53.9171],
            [-122.1480, 52.1420], [-121.4420, 49.3820], [-122.2740, 49.0010]
          ]
        }
      },
      {
        "type": "Feature",
        "properties": {
          "name": "Enbridge Western Liquids Mainline",
          "system": "Mainline System (Lines 1-4)",
          "commodity": "Crude Oil / NGLs",
          "capacity": "~3.0 Million bpd",
          "stroke": "#ea580c",
          "stroke_width": 4.0,
          "description": "Edmonton/Hardisty ➔ Gretna ➔ Clearbrook ➔ Superior Hub"
        },
        "geometry": {
          "type": "LineString",
          "coordinates": [
            [-113.4938, 53.5461], [-111.2625, 52.6620], [-109.1350, 51.9210],
            [-104.6189, 50.4452], [-101.2540, 49.7420], [-97.5620, 49.0020],
            [-95.4320, 47.6910], [-92.1042, 46.7208]
          ]
        }
      },
      {
        "type": "Feature",
        "properties": {
          "name": "Enbridge Line 5 (Superior to Sarnia)",
          "system": "Line 5",
          "commodity": "Light Crude & NGLs",
          "capacity": "540,000 bpd",
          "stroke": "#f97316",
          "stroke_width": 3.2,
          "description": "Superior Hub ➔ Straits of Mackinac ➔ Sarnia Refineries"
        },
        "geometry": {
          "type": "LineString",
          "coordinates": [
            [-92.1042, 46.7208], [-89.5820, 46.5410], [-87.4120, 46.0210],
            [-84.7350, 45.8210], [-84.6230, 45.1420], [-83.9420, 43.6120],
            [-82.4066, 42.9745]
          ]
        }
      },
      {
        "type": "Feature",
        "properties": {
          "name": "Enbridge Line 9 (Sarnia to Montreal)",
          "system": "Line 9 Reversal",
          "commodity": "Crude Oil",
          "capacity": "300,000 bpd",
          "stroke": "#c2410c",
          "stroke_width": 3.0,
          "description": "Sarnia ➔ Westover ➔ Montreal Petrochemical Refineries"
        },
        "geometry": {
          "type": "LineString",
          "coordinates": [
            [-82.4066, 42.9745], [-81.2450, 42.9840], [-80.0520, 43.3210],
            [-79.8035, 43.5820], [-78.8986, 43.9120], [-77.3450, 44.1800],
            [-75.6972, 45.4215], [-73.5673, 45.5017]
          ]
        }
      },
      {
        "type": "Feature",
        "properties": {
          "name": "Dawn Underground Gas Storage Hub",
          "type": "Major Storage Hub",
          "capacity": "281 Bcf working storage",
          "location": "Lambton County, ON",
          "marker_color": "#f59e0b"
        },
        "geometry": { "type": "Point", "coordinates": [-82.2120, 42.5915] }
      },
      {
        "type": "Feature",
        "properties": {
          "name": "Hardisty Crude Terminal",
          "type": "Liquids Export Hub",
          "capacity": "3.1M bbl storage",
          "location": "Hardisty, AB",
          "marker_color": "#ea580c"
        },
        "geometry": { "type": "Point", "coordinates": [-111.2625, 52.6620] }
      },
      {
        "type": "Feature",
        "properties": {
          "name": "Enbridge Corporate Headquarters",
          "type": "Executive HQ",
          "location": "Calgary, AB",
          "marker_color": "#eab308"
        },
        "geometry": { "type": "Point", "coordinates": [-114.0708, 51.0486] }
      },
      {
        "type": "Feature",
        "properties": {
          "name": "Sarnia Terminal & 80 MW Solar",
          "type": "Refinery Link / Solar PV",
          "capacity": "80 MW Solar + Line 5/9 junction",
          "location": "Sarnia, ON",
          "marker_color": "#10b981"
        },
        "geometry": { "type": "Point", "coordinates": [-82.4066, 42.9745] }
      },
      {
        "type": "Feature",
        "properties": {
          "name": "Superior Terminal Hub",
          "type": "Liquids Interchange",
          "location": "Superior, WI",
          "marker_color": "#ea580c"
        },
        "geometry": { "type": "Point", "coordinates": [-92.1042, 46.7208] }
      }
    ]
  };

  const INLINE_ENBRIDGE_GEOJSON = EMBEDDED_ENBRIDGE_GEOJSON;

  async function resolveEnbridgeGeoJSON() {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.get_enbridge_geojson) {
      try {
        const data = await window.pywebview.api.get_enbridge_geojson();
        if (data && data.features && data.features.length > 0) return data;
      } catch (e) {}
    }
    return INLINE_ENBRIDGE_GEOJSON;
  }

  // 6. Inject Non-Intrusive Floating Dock Styles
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
        background: rgba(15, 23, 42, 0.94);
        backdrop-filter: blur(14px);
        -webkit-backdrop-filter: blur(14px);
        border: 1px solid rgba(56, 189, 248, 0.28);
        border-radius: 12px;
        padding: 7px 12px;
        box-shadow: 0 10px 32px rgba(0, 0, 0, 0.7), 0 0 16px rgba(6, 182, 212, 0.15);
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

      /* Navigation Group Controls */
      .pierre-nav-group {
        display: flex;
        align-items: center;
        gap: 5px;
      }

      .pierre-nav-btn {
        background: rgba(30, 41, 59, 0.85);
        border: 1px solid rgba(56, 189, 248, 0.45);
        color: #38bdf8;
        padding: 5px 9px;
        border-radius: 7px;
        font-size: 11px;
        font-weight: 700;
        cursor: pointer;
        display: flex;
        align-items: center;
        gap: 4px;
        white-space: nowrap;
        transition: all 0.18s ease;
      }
      .pierre-nav-btn:hover {
        background: #0284c7;
        color: #ffffff;
        border-color: #7dd3fc;
        transform: translateY(-1px);
        box-shadow: 0 0 10px rgba(56, 189, 248, 0.5);
      }
      .pierre-nav-btn:active {
        transform: translateY(0);
      }

      .pierre-home-btn {
        background: linear-gradient(135deg, rgba(6, 182, 212, 0.18), rgba(2, 132, 199, 0.32));
        border-color: #06b6d4;
        color: #e0f2fe;
      }
      .pierre-home-btn:hover {
        background: linear-gradient(135deg, #0284c7, #0369a1);
        border-color: #38bdf8;
        color: #ffffff;
      }
      .pierre-home-btn.external-alert {
        background: linear-gradient(135deg, #0284c7, #0891b2) !important;
        border: 1.5px solid #38bdf8 !important;
        color: #ffffff !important;
        box-shadow: 0 0 14px rgba(6, 182, 212, 0.8) !important;
        animation: pierrePulse 1.8s infinite;
      }

      .pierre-external-badge {
        background: rgba(245, 158, 11, 0.2);
        border: 1px solid #f59e0b;
        color: #fef08a;
        padding: 3px 8px;
        border-radius: 6px;
        font-size: 10px;
        font-weight: 600;
        display: flex;
        align-items: center;
        gap: 5px;
        white-space: nowrap;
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

      /* Highlighted ENB Core Pill */
      .pierre-enb-pill {
        background: linear-gradient(135deg, rgba(217, 119, 6, 0.22), rgba(180, 83, 9, 0.35)) !important;
        border: 1px solid #f59e0b !important;
        color: #fef08a !important;
        font-weight: 700 !important;
        box-shadow: 0 0 10px rgba(245, 158, 11, 0.3);
      }
      .pierre-enb-pill:hover {
        background: linear-gradient(135deg, rgba(217, 119, 6, 0.35), rgba(180, 83, 9, 0.5)) !important;
        border-color: #fbbf24 !important;
        box-shadow: 0 0 15px rgba(245, 158, 11, 0.6);
        transform: translateY(-1px);
      }
      .pierre-enb-pill.active {
        background: linear-gradient(135deg, #d97706, #b45309) !important;
        border-color: #fde047 !important;
        color: #ffffff !important;
        box-shadow: 0 0 16px rgba(245, 158, 11, 0.7) !important;
      }
      .pierre-enb-pill .pill-tag {
        background: rgba(0, 0, 0, 0.4) !important;
        color: #fde047 !important;
      }
      .pierre-enb-pill.active .pill-tag {
        background: rgba(255, 255, 255, 0.25) !important;
        color: #ffffff !important;
      }

      #pierre-autologin-btn:hover {
        background: rgba(6, 182, 212, 0.35) !important;
        border-color: #38bdf8 !important;
        color: #ffffff !important;
        box-shadow: 0 0 10px rgba(6, 182, 212, 0.5) !important;
        transform: translateY(-1px);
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

      /* Enbridge Interactive Tooltip Card */
      #pierre-enb-tooltip {
        position: fixed;
        bottom: 74px;
        left: 50%;
        transform: translateX(-50%);
        z-index: 99998;
        background: rgba(15, 23, 42, 0.95);
        backdrop-filter: blur(12px);
        border: 1px solid #f59e0b;
        border-radius: 8px;
        padding: 8px 14px;
        color: #f8fafc;
        font-size: 11px;
        box-shadow: 0 8px 24px rgba(0,0,0,0.6);
        display: none;
        align-items: center;
        gap: 10px;
      }
    `;
    document.head.appendChild(style);
  }

  // 7. Render Floating Command Dock
  function renderFloatingDock() {
    if (document.getElementById('pierre-floating-dock')) return;

    injectStyles();

    const oldTop = document.getElementById('pierre-top-bar');
    if (oldTop) oldTop.remove();
    const oldSide = document.getElementById('pierre-sidebar');
    if (oldSide) oldSide.remove();

    const dock = document.createElement('div');
    dock.id = 'pierre-floating-dock';

    const isExternalDomain = !window.location.hostname.includes('opengridworks.com');

    const dockHtml = `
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

        <!-- Navigation Controls: Back & Return to Grid -->
        <div class="pierre-nav-group">
          <button id="pierre-back-btn" class="pierre-nav-btn" title="Go back to previous page (history.back())">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
              <polyline points="15 18 9 12 15 6"></polyline>
            </svg>
            <span>Back</span>
          </button>
          <button id="pierre-home-btn" class="pierre-nav-btn pierre-home-btn ${isExternalDomain ? 'external-alert' : ''}" title="Return to OpenGridWorks Power Plants Home">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
              <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"></path>
              <polyline points="9 22 9 12 15 12 15 22"></polyline>
            </svg>
            <span>Return to Grid</span>
          </button>
        </div>

        ${isExternalDomain ? `
          <div class="pierre-external-badge" title="Viewing external reference: ${window.location.hostname}">
            <span>🌐 External: ${window.location.hostname.replace('www.', '')}</span>
          </div>
        ` : ''}

        <div class="pierre-pills-strip" id="pierre-pills-strip">
          <!-- Featured ENB Core Pill -->
          <button class="pierre-pill pierre-enb-pill" id="pierre-enb-btn" title="Click to cycle ENB Dawn/L5/L9 ➔ Western Mainline & toggle pipeline vectors">
            <span>🛢️ ENB Core</span>
            <span class="pill-tag" id="pierre-enb-tag">Dawn/L5/L9</span>
          </button>

          <!-- 6 Grid Presets -->
          ${CORRIDORS.map((c, idx) => `
            <button class="pierre-pill ${idx === 5 ? 'active' : ''}" data-index="${idx}" title="${c.name} (${c.lat}, ${c.lng})">
              <span>${c.label}</span>
              <span class="pill-tag">${c.tag}</span>
            </button>
          `).join('')}

          <!-- Option B Fail-Safe Auto-Login Pill -->
          <button id="pierre-autologin-btn" style="background: rgba(6,182,212,0.15); border: 1px solid #06b6d4; color: #22d3ee; padding: 4px 10px; border-radius: 4px; cursor: pointer; font-size: 11px; font-weight: 600; display: flex; align-items: center; gap: 4px; white-space: nowrap; transition: all 0.2s ease;" title="Bypass session locks and trigger autonomous Proton Mail sign-up / login">
            🔑 Auto-Login
          </button>
        </div>

        <button id="pierre-export-btn" class="pierre-export-btn" title="Extract live Mapbox vector features and left-panel DOM summary">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
            <polyline points="7 10 12 15 17 10"></polyline>
            <line x1="12" y1="15" x2="12" y2="3"></line>
          </svg>
          <span>📥 Export Vector Snapshot</span>
        </button>

        <div id="pierre-auth-status" style="display: flex; align-items: center; gap: 5px; font-size: 10px; color: #10b981; font-weight: 600; padding: 2px 4px;">
          <div class="pierre-status-dot" id="pierre-status-dot"></div>
          <span id="pierre-status-text">LIVE</span>
        </div>
      </div>
    `;

    setSafeHTML(dock, dockHtml);
    document.body.appendChild(dock);

    // Wire Navigation Handlers
    const backBtn = document.getElementById('pierre-back-btn');
    if (backBtn) {
      backBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        window.history.back();
      });
    }

    const homeBtn = document.getElementById('pierre-home-btn');
    if (homeBtn) {
      homeBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        window.location.href = 'https://opengridworks.com/power-plants?lat=49.5&lng=-96.0&z=3.8&layers=tx,datacenters,hpoints,rowTx,rowSubs';
      });
    }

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

    // Bind ENB Core Click
    const enbBtn = document.getElementById('pierre-enb-btn');
    if (enbBtn) {
      enbBtn.addEventListener('click', () => {
        handleEnbridgeClick();
      });
    }

    // Bind Standard Corridor Pills
    document.querySelectorAll('.pierre-pill[data-index]').forEach(pill => {
      pill.addEventListener('click', () => {
        const idx = parseInt(pill.getAttribute('data-index'), 10);
        navigateCorridor(CORRIDORS[idx]);
      });
    });

    // Bind Manual 🔑 Auto-Login Button (Option B Fail-Safe)
    const autoLoginBtn = document.getElementById('pierre-autologin-btn');
    if (autoLoginBtn && !autoLoginBtn.hasAttribute('data-bound')) {
      autoLoginBtn.setAttribute('data-bound', 'true');
      autoLoginBtn.addEventListener('click', async (e) => {
        e.stopPropagation();
        console.log('[Pierre HUD] Manual 🔑 Auto-Login clicked.');
        sessionStorage.removeItem('__pierre_autologin_attempted__');
        window.__PIERRE_AUTH_IN_FLIGHT__ = false;
        updatePierreAuthBadge('⏳ AUTO-LOGIN...', '#06b6d4');
        showPierreToast('🔑 Starting autonomous sign-up/login...', 3000);

        let modal = detectGateModal();
        if (!modal) {
          const authBtn = Array.from(document.querySelectorAll('button, a, [role="button"]')).find(el => {
            const txt = (el.textContent || '').trim().toLowerCase();
            return (txt === 'sign in' || txt === 'sign up' || txt === 'log in' || txt.includes('sign in')) && !el.id.includes('pierre');
          });
          if (authBtn) {
            authBtn.click();
            await new Promise(r => setTimeout(r, 400));
            modal = detectGateModal();
          }
        }

        runAutonomousOpenGridAuth({ forceManual: true, triggeredByGateModal: true, modalElement: modal });
      });
    }

    // Bind Snapshot Export
    bindExportButton();
  }

  // 8. Discover Mapbox / MapLibre GL Instance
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

  // 9. Inject Enbridge Pipeline & Hub Layers onto Mapbox Canvas
  async function ensureEnbridgeMapLayers(map) {
    if (!map || typeof map.addSource !== 'function') return;

    try {
      const SOURCE_ID = 'enbridge-corridors-source';
      const LINES_LAYER_ID = 'enbridge-pipeline-lines';
      const GLOW_LAYER_ID = 'enbridge-pipeline-glow';
      const NODES_LAYER_ID = 'enbridge-nodes-circles';

      if (!map.getSource(SOURCE_ID)) {
        const geojson = await resolveEnbridgeGeoJSON();

        map.addSource(SOURCE_ID, {
          type: 'geojson',
          data: geojson
        });

        // 1. Neon Glow under pipeline routes
        map.addLayer({
          id: GLOW_LAYER_ID,
          type: 'line',
          source: SOURCE_ID,
          filter: ['==', '$type', 'LineString'],
          layout: {
            'line-cap': 'round',
            'line-join': 'round',
            'visibility': 'visible'
          },
          paint: {
            'line-color': ['coalesce', ['get', 'stroke'], '#f59e0b'],
            'line-width': ['interpolate', ['linear'], ['zoom'], 3, 5, 8, 12],
            'line-opacity': 0.4,
            'line-blur': 3
          }
        });

        // 2. Central high-contrast pipeline line
        map.addLayer({
          id: LINES_LAYER_ID,
          type: 'line',
          source: SOURCE_ID,
          filter: ['==', '$type', 'LineString'],
          layout: {
            'line-cap': 'round',
            'line-join': 'round',
            'visibility': 'visible'
          },
          paint: {
            'line-color': ['coalesce', ['get', 'stroke'], '#f59e0b'],
            'line-width': ['interpolate', ['linear'], ['zoom'], 3, 2.5, 8, 4.5],
            'line-opacity': 0.95
          }
        });

        // 3. Strategic Node Circles (Dawn, Hardisty, Sarnia, Calgary)
        map.addLayer({
          id: NODES_LAYER_ID,
          type: 'circle',
          source: SOURCE_ID,
          filter: ['==', '$type', 'Point'],
          layout: {
            'visibility': 'visible'
          },
          paint: {
            'circle-color': ['coalesce', ['get', 'marker_color'], '#eab308'],
            'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 5, 8, 8],
            'circle-stroke-width': 2,
            'circle-stroke-color': '#ffffff',
            'circle-opacity': 0.95
          }
        });

        map.on('mouseenter', LINES_LAYER_ID, () => map.getCanvas().style.cursor = 'pointer');
        map.on('mouseleave', LINES_LAYER_ID, () => map.getCanvas().style.cursor = '');
        map.on('mouseenter', NODES_LAYER_ID, () => map.getCanvas().style.cursor = 'pointer');
        map.on('mouseleave', NODES_LAYER_ID, () => map.getCanvas().style.cursor = '');

        console.log('[Pierre HUD] Enbridge pipeline vector layer successfully injected into Mapbox GL.');
      } else {
        // Ensure visible
        map.setLayoutProperty(LINES_LAYER_ID, 'visibility', 'visible');
        map.setLayoutProperty(GLOW_LAYER_ID, 'visibility', 'visible');
        map.setLayoutProperty(NODES_LAYER_ID, 'visibility', 'visible');
      }
    } catch (err) {
      console.warn('[Pierre HUD] Notice injecting Enbridge layers:', err);
    }
  }

  // 10. ENB Core Click Handler: Cycles Views & Attaches Pipeline Vectors
  async function handleEnbridgeClick() {
    const enbBtn = document.getElementById('pierre-enb-btn');
    const enbTag = document.getElementById('pierre-enb-tag');

    // Deselect other pills and mark ENB active
    document.querySelectorAll('.pierre-pill').forEach(pill => pill.classList.remove('active'));
    if (enbBtn) enbBtn.classList.add('active');

    const view = ENB_VIEWS[enbViewIndex];

    // Cross-Domain Recovery: If outside OpenGridWorks (e.g. submarinecablemap.com), navigate back to Grid
    if (!window.location.hostname.includes('opengridworks.com')) {
      window.location.href = `https://opengridworks.com/power-plants?lat=${view.lat.toFixed(4)}&lng=${view.lng.toFixed(4)}&z=${view.z.toFixed(1)}&layers=tx,datacenters,hpoints,rowTx,rowSubs`;
      return;
    }

    enbViewIndex = (enbViewIndex + 1) % ENB_VIEWS.length;
    const nextView = ENB_VIEWS[enbViewIndex];

    if (enbTag) {
      enbTag.textContent = nextView.tag;
    }

    activeCorridor = {
      name: `Enbridge ($ENB) ${view.name}`,
      lat: view.lat,
      lng: view.lng,
      z: view.z
    };

    // Clean URL update preserving existing layers & ensuring panel stays open
    const urlObj = new URL(window.location.href);
    const existingLayers = urlObj.searchParams.get('layers') || 'tx,datacenters,hpoints,rowTx,rowSubs';
    urlObj.searchParams.delete('panel');
    urlObj.searchParams.set('lat', view.lat.toFixed(4));
    urlObj.searchParams.set('lng', view.lng.toFixed(4));
    urlObj.searchParams.set('z', view.z.toFixed(1));
    urlObj.searchParams.set('layers', existingLayers);

    const targetUrl = urlObj.toString();

    // 1. Direct in-memory map pan & layer injection
    const map = findMapboxMap();
    let pannedInMemory = false;
    if (map) {
      await ensureEnbridgeMapLayers(map);

      if (typeof map.flyTo === 'function') {
        try {
          map.flyTo({
            center: [view.lng, view.lat],
            zoom: view.z,
            essential: true
          });
          pannedInMemory = true;
        } catch (err) {
          console.warn('[Pierre HUD] flyTo notice:', err);
        }
      }
    }

    // 2. Dispatch pushState and popstate
    window.history.pushState({}, '', targetUrl);
    window.dispatchEvent(new PopStateEvent('popstate'));

    // 3. Fallback: assign in-window if map did not pan
    if (!pannedInMemory) {
      setTimeout(() => {
        const currentUrl = window.location.href;
        if (!currentUrl.includes(`lat=${view.lat.toFixed(4)}`)) {
          window.location.assign(targetUrl);
        }
      }, 350);
    }
  }

  // 11. Standard Corridor Camera Navigation
  function navigateCorridor(corridor) {
    // Cross-Domain Recovery: If outside OpenGridWorks, jump back to Grid at selected corridor
    if (!window.location.hostname.includes('opengridworks.com')) {
      window.location.href = `https://opengridworks.com/power-plants?lat=${corridor.lat.toFixed(4)}&lng=${corridor.lng.toFixed(4)}&z=${corridor.z.toFixed(1)}&layers=tx,datacenters,hpoints,rowTx,rowSubs`;
      return;
    }

    activeCorridor = corridor;

    const enbBtn = document.getElementById('pierre-enb-btn');
    if (enbBtn) enbBtn.classList.remove('active');

    document.querySelectorAll('.pierre-pill[data-index]').forEach(pill => {
      const idx = parseInt(pill.getAttribute('data-index'), 10);
      pill.classList.toggle('active', CORRIDORS[idx].name === corridor.name);
    });

    const urlObj = new URL(window.location.href);
    const existingLayers = urlObj.searchParams.get('layers') || 'tx,datacenters,hpoints,rowTx,rowSubs';

    urlObj.searchParams.delete('panel');
    urlObj.searchParams.set('lat', corridor.lat.toFixed(4));
    urlObj.searchParams.set('lng', corridor.lng.toFixed(4));
    urlObj.searchParams.set('z', corridor.z.toFixed(1));
    urlObj.searchParams.set('layers', existingLayers);

    const targetUrl = urlObj.toString();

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

    window.history.pushState({}, '', targetUrl);
    window.dispatchEvent(new PopStateEvent('popstate'));

    if (!pannedInMemory) {
      setTimeout(() => {
        const currentUrl = window.location.href;
        if (!currentUrl.includes(`lat=${corridor.lat.toFixed(4)}`)) {
          window.location.assign(targetUrl);
        }
      }, 350);
    }
  }

  // 12. Deep Vector & Left-Panel DOM Scraper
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
        enbridge_assets: [],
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
      const enbridgeAssets = [];
      const deduplicated = [];

      let totalCapacityMW = 0;

      for (const feat of rawFeatures) {
        if (deduplicated.length >= 2500) break;
        const props = feat.properties || {};
        const layerId = (feat.layer && feat.layer.id) || '';
        const sourceLayer = feat.sourceLayer || '';
        const lowerLayer = (layerId + ' ' + sourceLayer).toLowerCase();

        if (/background|water|transit|landcover|landuse|hillshade|building|admin|boundary-/.test(lowerLayer) &&
            !/power|plant|grid|line|sub|trans|dc|center|energy|enbridge/.test(lowerLayer)) {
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

        const isEnbridge = lowerLayer.includes('enbridge') || pStr.includes('enbridge') || props.ticker === 'ENB';
        const isPlant = /plant|gen|power|fuel|solar|wind|hydro|nuclear|gas|coal|biomass|generator/.test(lowerLayer) ||
                        /plant|generator|capacity_mw|fuel_type|primsource/.test(pStr);
        const isLine = /line|tx|transmission|kv|circuit|wire|rowtx/.test(lowerLayer) ||
                       /voltage|kv|circuits|transmission/.test(pStr);
        const isDc = /datacenter|dc|compute|data_center/.test(lowerLayer) ||
                     /datacenter|data_center/.test(pStr);
        const isSub = /sub|substation|rowsubs|switchyard/.test(lowerLayer) ||
                      /substation|sub_type/.test(pStr);

        if (isEnbridge) {
          enbridgeAssets.push({
            name: props.name || 'Enbridge Infrastructure',
            type: props.type || props.system || 'Pipeline/Hub',
            commodity: props.commodity || 'Hydrocarbons/Renewables',
            capacity: props.capacity || null,
            coordinates: coords,
            properties: props
          });
        } else if (isPlant) {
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
        enbridge_assets: enbridgeAssets,
        rendered_features: deduplicated,
        summary_metrics: {
          total_rendered_features: deduplicated.length,
          plants_count: plants.length,
          lines_count: lines.length,
          datacenters_count: datacenters.length,
          substations_count: substations.length,
          enbridge_assets_count: enbridgeAssets.length,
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
        enbridge_assets: [],
        rendered_features: [],
        summary_metrics: { error: err.message }
      };
    }
  }

  // 13. Export Vector Snapshot Handler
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
          enbridge_assets: vectorData.enbridge_assets,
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
          // Work Browser Standalone Mode (Fallback):
          // Automatically triggers a native browser file download (<corridor_slug>_<timestamp>.json)
          // via Blob and URL.createObjectURL so snapshots save cleanly to the local Downloads folder
          // without needing ngrok or localhost:8055.
          const date = new Date();
          const pad = (n) => String(n).padStart(2, '0');
          const timestamp = `${date.getFullYear()}${pad(date.getMonth() + 1)}${pad(date.getDate())}_${pad(date.getHours())}${pad(date.getMinutes())}${pad(date.getSeconds())}`;
          const corridorSlug = (activeCorridor && activeCorridor.name ? activeCorridor.name : 'snapshot')
            .replace(/ /g, '_')
            .replace(/➔/g, 'to')
            .replace(/\//g, '-')
            .replace(/:/g, '-')
            .replace(/🛢️/g, 'enb')
            .replace(/[^a-zA-Z0-9_\-]/g, '')
            .toLowerCase();
          const filename = `${corridorSlug}_${timestamp}.json`;

          const jsonStr = JSON.stringify(payload, null, 2);
          const blob = new Blob([jsonStr], { type: 'application/json' });
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = filename;
          document.body.appendChild(a);
          a.click();
          setTimeout(() => {
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
          }, 600);

          onSaveSuccess({ status: 'success', filename: filename });
        }
      } catch (err) {
        console.error('[Pierre HUD] Snapshot export error:', err);
        alert('Snapshot error: ' + err.message);
        exportBtn.classList.remove('saving');
        setSafeHTML(exportBtn, `<span>Export Failed</span>`);
        setTimeout(() => {
          setSafeHTML(exportBtn, `<span>📥 Export Vector Snapshot</span>`);
        }, 2000);
      }
    });
  }

  // 14. Initial Render & Persistent DOM Watchdog
  renderFloatingDock();
  setupGateModalObserver();
  if (detectGateModal()) {
    sessionStorage.removeItem('__pierre_autologin_attempted__');
    runAutonomousOpenGridAuth({ triggeredByGateModal: true });
  } else {
    setTimeout(runAutonomousOpenGridAuth, 1600);
  }

  setInterval(() => {
    if (!document.getElementById('pierre-floating-dock') && document.body) {
      renderFloatingDock();
    }
  }, 1500);

  console.log('[Pierre HUD] Single-Window Floating Command Dock mounted with ENB Core integration.');
})();
