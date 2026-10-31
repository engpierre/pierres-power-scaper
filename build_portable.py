#!/usr/bin/env python3
"""
build_portable.py
=================
Compiles src/injector.js into a 100% self-contained, serverless bookmarklet URI
and embeds it into dist/pierre_work_portable.html.

Zero external script dependencies. Zero ngrok requirements.
"""

import os
from pathlib import Path
import subprocess
import sys
import urllib.parse

BASE_DIR = Path(__file__).resolve().parent
INJECTOR_PATH = BASE_DIR / "src" / "injector.js"
DIST_DIR = BASE_DIR / "dist"
OUTPUT_HTML = DIST_DIR / "pierre_work_portable.html"


def strip_js_comments(js_code: str) -> str:
    """
    Carefully strips single-line and multi-line comments while preserving
    string literals, template literals (including nested expressions),
    and regex literals using a state stack.
    """
    out = []
    i = 0
    n = len(js_code)
    
    # Stack stores current state:
    # 'ROOT', 'DOUBLE_QUOTE', 'SINGLE_QUOTE', 'TEMPLATE', ['EXPR', brace_depth]
    stack = ['ROOT']
    
    def last_non_ws():
        for ch in reversed(out):
            if not ch.isspace():
                return ch
        return None

    while i < n:
        c = js_code[i]
        top = stack[-1]
        
        # 1. Double-quoted string
        if top == 'DOUBLE_QUOTE':
            out.append(c)
            if c == '\\' and i + 1 < n:
                i += 1
                out.append(js_code[i])
            elif c == '"':
                stack.pop()
            i += 1
            continue

        # 2. Single-quoted string
        if top == 'SINGLE_QUOTE':
            out.append(c)
            if c == '\\' and i + 1 < n:
                i += 1
                out.append(js_code[i])
            elif c == "'":
                stack.pop()
            i += 1
            continue

        # 3. Template literal string part
        if top == 'TEMPLATE':
            if c == '\\' and i + 1 < n:
                out.append(c)
                i += 1
                out.append(js_code[i])
                i += 1
                continue
            if c == '$' and i + 1 < n and js_code[i + 1] == '{':
                out.append('${')
                i += 2
                stack.append(['EXPR', 1])
                continue
            out.append(c)
            if c == '`':
                stack.pop()
            i += 1
            continue

        # 4. Expression inside template literal or root code
        # String starters
        if c == '"':
            stack.append('DOUBLE_QUOTE')
            out.append(c)
            i += 1
            continue
        if c == "'":
            stack.append('SINGLE_QUOTE')
            out.append(c)
            i += 1
            continue
        if c == '`':
            stack.append('TEMPLATE')
            out.append(c)
            i += 1
            continue
            
        # Braces tracking if inside template expression
        if isinstance(top, list) and top[0] == 'EXPR':
            if c == '{':
                top[1] += 1
            elif c == '}':
                top[1] -= 1
                if top[1] == 0:
                    stack.pop()
                    out.append(c)
                    i += 1
                    continue

        # Block comment
        if c == '/' and i + 1 < n and js_code[i + 1] == '*':
            i += 2
            while i + 1 < n and not (js_code[i] == '*' and js_code[i + 1] == '/'):
                i += 1
            i += 2
            continue

        # Line comment
        if c == '/' and i + 1 < n and js_code[i + 1] == '/':
            i += 2
            while i < n and js_code[i] != '\n':
                i += 1
            continue

        # Regex literal
        if c == '/' and i + 1 < n and js_code[i + 1] not in ('/', '*'):
            prev = last_non_ws()
            if prev in ('(', '[', '{', '=', ':', ',', ';', '!', '?', '&', '|', '+', '-', '*', '~', '^', '%', '<', '>'):
                out.append(c)
                i += 1
                in_class = False
                while i < n:
                    rc = js_code[i]
                    out.append(rc)
                    if rc == '\\' and i + 1 < n:
                        i += 1
                        out.append(js_code[i])
                    elif rc == '[' and not in_class:
                        in_class = True
                    elif rc == ']' and in_class:
                        in_class = False
                    elif rc == '/' and not in_class:
                        i += 1
                        while i < n and js_code[i].isalnum():
                            out.append(js_code[i])
                            i += 1
                        break
                    i += 1
                continue

        out.append(c)
        i += 1

    lines = [line.strip() for line in ''.join(out).splitlines() if line.strip()]
    return '\n'.join(lines)


def build_bookmarklet():
    """Generates the bookmarklet URI and dist/pierre_work_portable.html."""
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    if not INJECTOR_PATH.is_file():
        print(f"[ERROR] Source file not found: {INJECTOR_PATH}", file=sys.stderr)
        sys.exit(1)

    with open(INJECTOR_PATH, "r", encoding="utf-8") as f:
        raw_js = f.read()

    minified_js = strip_js_comments(raw_js)

    # Verify minified code syntax using node
    try:
        proc = subprocess.run(
            ["node", "-c"],
            input=minified_js,
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=10
        )
        if proc.returncode != 0:
            print(f"[ERROR] Node syntax check failed:\n{proc.stderr}", file=sys.stderr)
            sys.exit(1)
        else:
            print("[OK] Minified JavaScript syntax verified cleanly with Node.")
    except Exception as e:
        print(f"[NOTICE] Node check skipped: {e}")

    # Build 100% self-contained bookmarklet URI
    # Percent-encode to ensure 100% safety when pasted into any browser address/bookmark bar
    # and when loaded directly via href
    bookmarklet_uri = "javascript:" + urllib.parse.quote(minified_js, safe="~()*!.'")

    # Target URL for OpenGridWorks
    ogw_url = (
        "https://opengridworks.com/power-plants"
        "?lat=49.5&lng=-96.0&z=3.8"
        "&layers=tx,datacenters,hpoints,rowTx,rowSubs"
    )

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Pierre HUD — Standalone Work Bookmarklet</title>
  <style>
    :root {{
      --bg: #090d16;
      --card-bg: rgba(15, 23, 42, 0.88);
      --card-border: rgba(56, 189, 248, 0.2);
      --cyan: #38bdf8;
      --cyan-glow: rgba(56, 189, 248, 0.35);
      --amber: #f59e0b;
      --emerald: #10b981;
      --text: #f1f5f9;
      --text-muted: #94a3b8;
    }}

    * {{
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }}

    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      background: var(--bg);
      background-image: 
        radial-gradient(circle at 50% 0%, rgba(56, 189, 248, 0.08) 0%, transparent 60%),
        radial-gradient(circle at 100% 100%, rgba(245, 158, 11, 0.05) 0%, transparent 50%);
      color: var(--text);
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      padding: 24px 16px;
    }}

    .container {{
      max-width: 720px;
      width: 100%;
      background: var(--card-bg);
      backdrop-filter: blur(16px);
      -webkit-backdrop-filter: blur(16px);
      border: 1px solid var(--card-border);
      border-radius: 16px;
      padding: 36px 32px;
      box-shadow: 0 20px 48px rgba(0, 0, 0, 0.6), 0 0 24px rgba(56, 189, 248, 0.1);
    }}

    .header {{
      display: flex;
      align-items: center;
      gap: 14px;
      margin-bottom: 24px;
      padding-bottom: 18px;
      border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    }}

    .badge-icon {{
      width: 44px;
      height: 44px;
      border-radius: 10px;
      background: linear-gradient(135deg, rgba(56, 189, 248, 0.2), rgba(245, 158, 11, 0.2));
      border: 1px solid rgba(56, 189, 248, 0.4);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 22px;
      box-shadow: 0 0 16px var(--cyan-glow);
    }}

    .title-group h1 {{
      font-size: 20px;
      font-weight: 700;
      letter-spacing: -0.02em;
      color: #fff;
    }}

    .title-group p {{
      font-size: 13px;
      color: var(--text-muted);
      margin-top: 2px;
    }}

    .step-card {{
      background: rgba(30, 41, 59, 0.5);
      border: 1px solid rgba(255, 255, 255, 0.06);
      border-radius: 12px;
      padding: 20px;
      margin-bottom: 18px;
    }}

    .step-header {{
      display: flex;
      align-items: center;
      gap: 10px;
      margin-bottom: 12px;
    }}

    .step-num {{
      width: 24px;
      height: 24px;
      border-radius: 50%;
      background: rgba(56, 189, 248, 0.15);
      color: var(--cyan);
      font-size: 12px;
      font-weight: 700;
      display: flex;
      align-items: center;
      justify-content: center;
      border: 1px solid rgba(56, 189, 248, 0.3);
    }}

    .step-title {{
      font-size: 14px;
      font-weight: 600;
      color: #e2e8f0;
    }}

    .button-row {{
      display: flex;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
      margin-top: 14px;
    }}

    .btn-bookmarklet {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      background: linear-gradient(135deg, #0284c7, #0369a1);
      color: #fff;
      text-decoration: none;
      font-size: 13px;
      font-weight: 600;
      padding: 11px 18px;
      border-radius: 9px;
      border: 1px solid rgba(56, 189, 248, 0.4);
      box-shadow: 0 4px 14px rgba(2, 132, 199, 0.35);
      cursor: grab;
      user-select: none;
      transition: all 0.2s ease;
    }}

    .btn-bookmarklet:hover {{
      transform: translateY(-1px);
      box-shadow: 0 6px 18px rgba(2, 132, 199, 0.5);
      border-color: var(--cyan);
    }}

    .btn-bookmarklet:active {{
      cursor: grabbing;
    }}

    .btn-copy {{
      display: inline-flex;
      align-items: center;
      gap: 7px;
      background: rgba(51, 65, 85, 0.8);
      color: #e2e8f0;
      border: 1px solid rgba(148, 163, 184, 0.2);
      font-size: 13px;
      font-weight: 500;
      padding: 11px 16px;
      border-radius: 9px;
      cursor: pointer;
      transition: all 0.2s ease;
    }}

    .btn-copy:hover {{
      background: rgba(71, 85, 105, 0.9);
      border-color: rgba(148, 163, 184, 0.4);
      color: #fff;
    }}

    .btn-copy.copied {{
      background: rgba(16, 185, 129, 0.2);
      border-color: rgba(16, 185, 129, 0.4);
      color: var(--emerald);
    }}

    .btn-launch {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      background: linear-gradient(135deg, #d97706, #b45309);
      color: #fff;
      text-decoration: none;
      font-size: 13px;
      font-weight: 600;
      padding: 11px 20px;
      border-radius: 9px;
      border: 1px solid rgba(245, 158, 11, 0.4);
      box-shadow: 0 4px 14px rgba(217, 119, 6, 0.35);
      transition: all 0.2s ease;
    }}

    .btn-launch:hover {{
      transform: translateY(-1px);
      box-shadow: 0 6px 18px rgba(217, 119, 6, 0.5);
    }}

    .tip-box {{
      font-size: 12px;
      color: var(--text-muted);
      line-height: 1.5;
      margin-top: 10px;
    }}

    .tip-box code {{
      background: rgba(15, 23, 42, 0.6);
      border: 1px solid rgba(255, 255, 255, 0.08);
      padding: 2px 5px;
      border-radius: 4px;
      color: var(--cyan);
      font-size: 11px;
    }}

    .features-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
      gap: 12px;
      margin-top: 16px;
    }}

    .feature-item {{
      background: rgba(15, 23, 42, 0.6);
      border: 1px solid rgba(255, 255, 255, 0.05);
      border-radius: 8px;
      padding: 12px;
    }}

    .feature-item h4 {{
      font-size: 12px;
      font-weight: 600;
      color: #e2e8f0;
      display: flex;
      align-items: center;
      gap: 6px;
      margin-bottom: 4px;
    }}

    .feature-item p {{
      font-size: 11px;
      color: var(--text-muted);
      line-height: 1.4;
    }}

    .status-badge {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 9px;
      border-radius: 999px;
      background: rgba(16, 185, 129, 0.15);
      border: 1px solid rgba(16, 185, 129, 0.3);
      color: var(--emerald);
      font-size: 11px;
      font-weight: 600;
      margin-left: auto;
    }}

    .status-dot {{
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: var(--emerald);
      box-shadow: 0 0 6px var(--emerald);
    }}

    footer {{
      margin-top: 24px;
      text-align: center;
      font-size: 11px;
      color: #64748b;
    }}
  </style>
</head>
<body>

  <div class="container">
    <div class="header">
      <div class="badge-icon">⚡</div>
      <div class="title-group">
        <h1>Pierre HUD // Work Standalone Edition</h1>
        <p>100% Self-Contained Browser Command Deck • Zero ngrok / Zero Server</p>
      </div>
      <div class="status-badge">
        <span class="status-dot"></span>
        D1 Work Safe
      </div>
    </div>

    <!-- Step 1: Install Bookmarklet -->
    <div class="step-card">
      <div class="step-header">
        <div class="step-num">1</div>
        <div class="step-title">Install Standalone HUD Bookmarklet</div>
      </div>
      <p style="font-size: 13px; color: #cbd5e1; line-height: 1.4;">
        Drag the blue button directly into your browser's <strong>Bookmarks Bar</strong>. If your work browser policy restricts dragging, click <strong>"Copy Bookmarklet URL"</strong> and create a manual bookmark.
      </p>

      <div class="button-row">
        <!-- Draggable Bookmarklet Button -->
        <a class="btn-bookmarklet" href="{bookmarklet_uri}" title="Drag this button to your Bookmarks Bar">
          <span>⚡</span>
          <span>Pierre HUD (Work Standalone)</span>
        </a>

        <!-- 1-Click Copy URL Button -->
        <button class="btn-copy" id="copy-btn" onclick="copyBookmarklet()">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
            <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
          </svg>
          <span id="copy-text">Copy Bookmarklet URL</span>
        </button>
      </div>

      <div class="tip-box">
        💡 <strong>Manual Bookmark Option:</strong> Right-click Bookmarks Bar ➔ <em>Add Page...</em> ➔ Name: <code>⚡ Pierre HUD</code> ➔ Paste copied code into <em>URL</em> field.
      </div>
    </div>

    <!-- Step 2: Launch OpenGridWorks -->
    <div class="step-card">
      <div class="step-header">
        <div class="step-num">2</div>
        <div class="step-title">Open OpenGridWorks & Activate HUD</div>
      </div>
      <p style="font-size: 13px; color: #cbd5e1; line-height: 1.4;">
        Launch OpenGridWorks with macro Canadian/US electrical transmission and datacenter layers pre-configured. Once the map finishes loading, click the <strong>⚡ Pierre HUD</strong> bookmarklet in your Bookmarks Bar.
      </p>

      <div class="button-row">
        <a class="btn-launch" href="{ogw_url}" target="_blank" rel="noopener noreferrer">
          <span>🚀</span>
          <span>Launch OpenGridWorks Map</span>
        </a>
      </div>

      <div class="tip-box">
        🔑 <strong>Sign-In Note:</strong> You can sign into your Google account on OpenGridWorks normally; the HUD maintains persistent session state automatically.
      </div>
    </div>

    <!-- Features & Capabilities -->
    <div class="features-grid">
      <div class="feature-item">
        <h4>🛢️ Offline ENB Core</h4>
        <p>Embedded vector routes for Enbridge Dawn-Parkway, Line 5, Line 9, Mainline, and BC Westcoast render 100% locally with zero server calls.</p>
      </div>
      <div class="feature-item">
        <h4>📥 Native File Download</h4>
        <p>Clicking Export Vector Snapshot automatically downloads formatted JSON files to your work Downloads folder.</p>
      </div>
      <div class="feature-item">
        <h4>🛡️ Navigation Traps Fixed</h4>
        <p>Back and Home controls prevent getting trapped when inspecting third-party links like Submarine Cable Map.</p>
      </div>
    </div>

    <footer>
      Pierre's Power Scraper • Subsystem Isolated • Self-Contained Artifact
    </footer>
  </div>

  <textarea id="raw-bookmarklet" style="position: absolute; left: -9999px; top: -9999px;" readonly>{bookmarklet_uri}</textarea>

  <script>
    function copyBookmarklet() {{
      const rawText = document.getElementById('raw-bookmarklet').value;
      const copyBtn = document.getElementById('copy-btn');
      const copyText = document.getElementById('copy-text');

      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(rawText).then(() => {{
          showSuccess();
        }}).catch(err => {{
          fallbackCopy();
        }});
      }} else {{
        fallbackCopy();
      }}

      function showSuccess() {{
        copyBtn.classList.add('copied');
        copyText.textContent = '✓ Copied Bookmarklet URL!';
        setTimeout(() => {{
          copyBtn.classList.remove('copied');
          copyText.textContent = 'Copy Bookmarklet URL';
        }}, 2200);
      }}

      function fallbackCopy() {{
        const ta = document.getElementById('raw-bookmarklet');
        ta.select();
        document.execCommand('copy');
        showSuccess();
      }}
    }}
  </script>
</body>
</html>
"""

    with open(OUTPUT_HTML, "w", encoding="utf-8") as f:
        f.write(html_content)

    file_size_kb = OUTPUT_HTML.stat().st_size / 1024
    print(f"[SUCCESS] Standalone work bookmarklet HTML generated successfully:")
    print(f"  Path: {OUTPUT_HTML}")
    print(f"  Size: {file_size_kb:.2f} KB ({OUTPUT_HTML.stat().st_size} bytes)")


if __name__ == "__main__":
    build_bookmarklet()
