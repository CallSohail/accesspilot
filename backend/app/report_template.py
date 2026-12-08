"""Self-contained HTML report template (no external assets, no dependencies).

Kept separate from ``report.py`` so the presentation layer (HTML/CSS) can
evolve without touching the serializer logic. The template uses Python's
``string.Template`` with ``$variable`` placeholders; all report-derived
content is HTML-escaped by ``report.py`` before substitution, and the CSS
lives in a separate constant so no ``${{``-style escaping is needed here.
"""

from __future__ import annotations

from string import Template

# Static stylesheet — contains no report data, so no escaping is required.
REPORT_CSS = """
  :root { --err:#c0392b; --warn:#b9770e; --info:#2c6e9b; --bg:#0f172a; --card:#ffffff; }
  * { box-sizing: border-box; }
  body { font-family: system-ui, -apple-system, Segoe UI, sans-serif; margin:0; color:#1f2937; background:#f1f5f9; line-height:1.5; }
  header { background:var(--bg); color:#fff; padding:24px 32px; }
  header h1 { margin:0 0 4px; font-size:22px; }
  header .sub { color:#cbd5e1; font-size:13px; }
  .wrap { max-width:960px; margin:0 auto; padding:24px; }
  .card { background:var(--card); border-radius:12px; padding:20px 24px; margin-bottom:20px; box-shadow:0 1px 3px rgba(0,0,0,.08); }
  .stats { display:flex; gap:16px; flex-wrap:wrap; }
  .stat { background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px; padding:12px 18px; min-width:90px; }
  .stat .n { font-size:26px; font-weight:700; }
  .stat .l { font-size:12px; color:#64748b; text-transform:uppercase; letter-spacing:.04em; }
  .n-error { color:var(--err); } .n-warning { color:var(--warn); } .n-info { color:var(--info); }
  h2 { font-size:16px; margin:0 0 12px; }
  ul.findings { list-style:none; padding:0; margin:0; }
  .finding { border-left:4px solid #cbd5e1; padding:12px 16px; margin-bottom:12px; background:#fff; border-radius:8px; }
  .finding.sev-error { border-left-color:var(--err); }
  .finding.sev-warning { border-left-color:var(--warn); }
  .finding.sev-info { border-left-color:var(--info); }
  .finding-head { display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin-bottom:6px; }
  .sev { font-size:11px; font-weight:700; letter-spacing:.05em; padding:2px 8px; border-radius:999px; color:#fff; }
  .loc { font-size:12px; color:#64748b; margin-left:auto; }
  .desc { margin:0 0 6px; }
  .detail { font-size:13px; color:#475569; }
  .remediation { font-size:14px; }
  .badge { font-size:11px; padding:2px 8px; border-radius:999px; background:#e2e8f0; color:#334155; }
  .badge-ai { background:#ede9fe; color:#5b21b6; }
  .badge-human { background:#fef3c7; color:#92400e; }
  .badge-deterministic { background:#dcfce7; color:#166534; }
  code.wcag { font-size:12px; background:#eff6ff; color:#1d4ed8; padding:2px 6px; border-radius:6px; }
  .suggestion pre, .diff pre { background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:10px 12px; font-size:13px; white-space:pre-wrap; overflow:auto; }
  ul.sugg { list-style:none; padding:0; margin:0; }
  .sugg { border:1px solid #e2e8f0; border-radius:8px; padding:12px 16px; margin-bottom:12px; }
  .diff { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
  .diff-before pre { background:#fef2f2; border-color:#fecaca; }
  .diff-after pre { background:#f0fdf4; border-color:#bbf7d0; }
  .diff-label { font-size:11px; text-transform:uppercase; letter-spacing:.04em; color:#64748b; margin-bottom:4px; }
  .sugg-why { font-size:13px; color:#475569; margin:8px 0 0; }
  footer { text-align:center; color:#94a3b8; font-size:12px; padding:16px; }
  @media (max-width:640px) { .diff { grid-template-columns:1fr; } }
"""

# Placeholders: filename, kind, num_blocks, created_at, ai_line,
# findings_count, findings_rows, suggestions_count, suggestions_rows, notes
REPORT_PAGE_TEMPLATE = Template(
    """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AccessPilot report — $filename</title>
<style>
$css
</style>
</head>
<body>
<header>
  <h1>AccessPilot — Accessibility Report</h1>
  <div class="sub">$filename · $kind · $num_blocks blocks · $created_at</div>
</header>
<div class="wrap">
  <div class="card">
    <h2>Summary</h2>
    <div class="stats">
      <div class="stat"><div class="n n-error">$errors</div><div class="l">Errors</div></div>
      <div class="stat"><div class="n n-warning">$warnings</div><div class="l">Warnings</div></div>
      <div class="stat"><div class="n n-info">$info</div><div class="l">Info</div></div>
      <div class="stat"><div class="n">$num_blocks</div><div class="l">Blocks</div></div>
    </div>
    <p style="font-size:13px;color:#64748b;margin:14px 0 0;">$ai_line</p>
  </div>

  <div class="card">
    <h2>Findings ($findings_count)</h2>
    <ul class="findings">$findings_rows</ul>
  </div>

  <div class="card">
    <h2>Before / After suggestions ($suggestions_count)</h2>
    <ul class="sugg">$suggestions_rows</ul>
  </div>

  <div class="card">
    <h2>Scope &amp; caveats</h2>
    <ul>$notes</ul>
  </div>
</div>
<footer>Generated by AccessPilot · limited automated checks · not a conformance certification</footer>
</body>
</html>"""
)