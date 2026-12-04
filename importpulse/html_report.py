"""Interactive self-contained HTML flame-chart & dependency report for ImportPulse."""

from __future__ import annotations

import html
import json
from importpulse.profiler import PulseReport


def render_html_report(report: PulseReport) -> str:
    """Render an interactive dark-mode HTML startup flame & dependency audit report."""
    payload = json.dumps(report.to_dict()).replace("</", "<\\/")
    budget_col = "#2ee59d" if report.budget_passed else "#ff5f6d"
    max_ms = max((n.cumulative_ms for n in report.top_imports), default=1.0) or 1.0

    bars_html = "\n".join(
        f"""<div class="bar-row">
          <div class="bar-meta"><span class="mono">{html.escape(n.module)}</span>
          <span class="ms">{n.cumulative_ms:.2f} ms <small>(self {n.self_ms:.2f} ms)</small></span></div>
          <div class="track"><div class="fill {'std' if n.is_stdlib else 'ext'}" style="width:{min(100.0, (n.cumulative_ms / max_ms) * 100.0):.1f}%"></div></div>
        </div>"""
        for n in report.top_imports
    ) or '<div class="empty">No import profile captured — pass an entrypoint (e.g. `importpulse scan . --entry mypkg`).</div>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>ImportPulse Startup & Dependency Report</title>
<style>
  :root {{
    --bg:#090d18; --surface:#121a2e; --sec:#1a2542; --text:#eef4ff; --muted:#9fb0d0;
    --primary:#22d3ee; --accent:#ff6b4a; --ok:#2ee59d;
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:Inter, ui-sans-serif, system-ui, sans-serif; background:var(--bg); color:var(--text); }}
  .bg {{ position:fixed; inset:0; z-index:-1; pointer-events:none; }}
  .wrap {{ max-width:1100px; margin:0 auto; padding:38px 24px 72px; }}
  .hero {{ background:linear-gradient(145deg, rgba(18,26,46,0.92), rgba(10,15,28,0.96));
    border:1px solid rgba(34,211,238,0.24); border-radius:22px; padding:30px; box-shadow:0 24px 60px rgba(0,0,0,0.45); }}
  .top {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:18px; }}
  .badge {{ display:inline-block; padding:5px 12px; border-radius:999px; font-size:12px; font-weight:700;
    background:rgba(34,211,238,0.14); color:var(--primary); border:1px solid rgba(34,211,238,0.35); }}
  h1 {{ margin:10px 0 4px; font-size:30px; }}
  .sub {{ margin:0; color:var(--muted); font-size:14px; }}
  .metric {{ padding:14px 22px; border-radius:16px; background:rgba(9,13,24,0.8); border:1px solid rgba(255,255,255,0.1); text-align:center; }}
  .metric .v {{ font-size:30px; font-weight:800; color:{budget_col}; }}
  .metric .l {{ font-size:11px; color:var(--muted); letter-spacing:0.08em; font-weight:700; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(170px,1fr)); gap:14px; margin-top:22px; }}
  .kpi {{ background:rgba(26,37,66,0.58); border:1px solid rgba(255,255,255,0.08); border-radius:14px; padding:15px; transition:transform .2s; }}
  .kpi:hover {{ transform:translateY(-3px); border-color:rgba(34,211,238,0.45); }}
  .kpi .n {{ font-size:24px; font-weight:800; }}
  .kpi .t {{ font-size:12px; color:var(--muted); }}
  .panel {{ margin-top:24px; background:var(--surface); border:1px solid rgba(255,255,255,0.09); border-radius:18px; padding:22px; }}
  .bar-row {{ margin:12px 0; }}
  .bar-meta {{ display:flex; justify-content:space-between; font-size:13px; margin-bottom:5px; }}
  .mono {{ font-family:ui-monospace, Consolas, monospace; color:var(--primary); }}
  .ms {{ color:var(--text); font-weight:600; }}
  .ms small {{ color:var(--muted); font-weight:400; }}
  .track {{ height:10px; background:var(--sec); border-radius:999px; overflow:hidden; }}
  .fill {{ height:100%; border-radius:999px; }}
  .fill.ext {{ background:linear-gradient(90deg, var(--primary), var(--accent)); }}
  .fill.std {{ background:linear-gradient(90deg, #64748b, #94a3b8); }}
  .tabs {{ display:flex; gap:8px; margin:24px 0 14px; }}
  .tab {{ border:1px solid rgba(255,255,255,0.1); background:var(--surface); color:var(--muted); padding:8px 14px; border-radius:10px; font-weight:600; cursor:pointer; }}
  .tab.active {{ background:linear-gradient(135deg, var(--primary), #3b82f6); color:#050b16; border-color:transparent; }}
  .grid {{ display:grid; gap:12px; }}
  .card {{ position:relative; background:var(--surface); border:1px solid rgba(255,255,255,0.09); border-radius:15px; padding:18px; overflow:hidden; }}
  .card::before {{ content:""; position:absolute; inset:0; background:radial-gradient(320px circle at var(--mx,50%) var(--my,50%), rgba(34,211,238,0.12), transparent 65%); opacity:0; transition:opacity .2s; pointer-events:none; }}
  .card:hover::before {{ opacity:1; }}
  .tag {{ display:inline-block; padding:3px 9px; border-radius:999px; font-size:11px; font-weight:800; background:rgba(255,107,74,0.16); color:#ff967f; border:1px solid rgba(255,107,74,0.4); }}
  .empty {{ padding:28px; text-align:center; border-radius:14px; background:var(--surface); border:1px dashed rgba(46,229,157,0.35); color:var(--ok); }}
</style>
</head>
<body>
<div class="bg">
  <svg viewBox="0 0 1440 900" width="100%" height="100%" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">
    <defs>
      <radialGradient id="p1" cx="15%" cy="15%" r="48%"><stop offset="0%" stop-color="#22d3ee" stop-opacity="0.22"/><stop offset="100%" stop-color="#090d18" stop-opacity="0"/></radialGradient>
      <radialGradient id="p2" cx="86%" cy="24%" r="44%"><stop offset="0%" stop-color="#ff6b4a" stop-opacity="0.16"/><stop offset="100%" stop-color="#090d18" stop-opacity="0"/></radialGradient>
    </defs>
    <rect width="1440" height="900" fill="url(#p1)"/>
    <rect width="1440" height="900" fill="url(#p2)"/>
    <path d="M0,745 C360,670 720,835 1080,730 C1240,685 1350,720 1440,765 L1440,900 L0,900 Z" fill="#121a2e" fill-opacity="0.65"/>
  </svg>
</div>
<div class="wrap">
  <section class="hero">
    <div class="top">
      <div>
        <span class="badge">IMPORTPULSE • STARTUP LATENCY & DEPENDENCY AUDITOR</span>
        <h1>Import Flame & Dependency Report</h1>
        <p class="sub">Repo: <code>{html.escape(report.repo_root)}</code> • Entry: <code>{html.escape(report.entrypoint or 'static-audit-only')}</code></p>
      </div>
      <div class="metric"><div class="v">{report.total_startup_ms:.1f} ms</div><div class="l">{'BUDGET PASS' if report.budget_passed else 'BUDGET EXCEEDED'}</div></div>
    </div>
    <div class="kpis">
      <div class="kpi"><div class="n" style="color:#2ee59d">{report.estimated_lazy_savings_ms:.1f} ms</div><div class="t">Est. Lazy-Import Savings</div></div>
      <div class="kpi"><div class="n">{len(report.python_declared)}</div><div class="t">Declared Python Deps</div></div>
      <div class="kpi"><div class="n">{len(report.node_declared)}</div><div class="t">Declared Node Deps</div></div>
      <div class="kpi"><div class="n" style="color:#ff967f">{len(report.findings)}</div><div class="t">Audit Findings</div></div>
    </div>
  </section>

  <section class="panel">
    <h2 style="margin:0 0 12px;font-size:18px">Top-Level Import Latency Bars</h2>
    {bars_html}
  </section>

  <div class="tabs">
    <button class="tab active" data-kind="ALL">All Findings ({len(report.findings)})</button>
    <button class="tab" data-kind="HEAVY_TOP_IMPORT">Heavy Imports</button>
    <button class="tab" data-kind="UNUSED_DEP">Unused Dependencies</button>
  </div>
  <div class="grid" id="cards"></div>
</div>
<script>
const REPORT = {payload};
let kind = "ALL";
const esc = s => String(s||"").replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c]));
function render() {{
  const el = document.getElementById("cards");
  const list = REPORT.findings.filter(f => kind === "ALL" || f.kind === kind);
  if (!list.length) {{ el.innerHTML = '<div class="empty">Zero dependency bloat or heavy-import issues in this view.</div>'; return; }}
  el.innerHTML = list.map(f => `
    <div class="card">
      <span class="tag">${{esc(f.severity)}} • ${{esc(f.kind)}} (${{esc(f.ecosystem)}})</span>
      <span class="mono" style="margin-left:10px">${{esc(f.file_path)}}${{f.line_number ? ':'+f.line_number : ''}}</span>
      <div style="margin:10px 0 6px">${{esc(f.message)}}</div>
      <div style="font-size:13px;color:#9fb0d0">Fix: ${{esc(f.recommendation)}}</div>
    </div>`).join("");
  document.querySelectorAll(".card").forEach(c => c.addEventListener("mousemove", e => {{
    const r = c.getBoundingClientRect();
    c.style.setProperty("--mx", `${{e.clientX - r.left}}px`);
    c.style.setProperty("--my", `${{e.clientY - r.top}}px`);
  }}));
}}
document.querySelectorAll(".tab").forEach(b => b.addEventListener("click", () => {{
  document.querySelectorAll(".tab").forEach(x => x.classList.remove("active"));
  b.classList.add("active"); kind = b.dataset.kind; render();
}}));
render();
</script>
</body>
</html>
"""
