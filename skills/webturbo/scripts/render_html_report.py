#!/usr/bin/env python3
"""Generate a zero-CDN, single-file offline interactive HTML Web Performance &
Regression Diff Report (`perf-report.html`) for WebTurbo.

Pure Python standard library — works identically on Windows, macOS, and Linux.
"""

from __future__ import annotations

import html as html_lib
import json
import re
from pathlib import Path
from typing import Any

HTML_TEMPLATE = r'''<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>__TITLE__</title>
<style>
  :root[data-theme="light"] {
    --bg: #f6f8fb;
    --surface: #ffffff;
    --surface-2: #f1f5f9;
    --border: #e2e8f0;
    --text: #0f172a;
    --text-2: #475569;
    --text-3: #64748b;
    --blue: #0072b2;
    --blue-soft: #e6f3fa;
    --green: #008a66;
    --green-soft: #e6f7f1;
    --amber: #c27803;
    --amber-soft: #fef6e4;
    --red: #c93b1a;
    --red-soft: #fdece8;
    --shadow: 0 1px 3px rgba(15,23,42,.06), 0 1px 2px rgba(15,23,42,.04);
  }
  :root[data-theme="dark"] {
    --bg: #0b111a;
    --surface: #131c29;
    --surface-2: #1a2638;
    --border: #253449;
    --text: #e8eef7;
    --text-2: #9fb0c7;
    --text-3: #788ba4;
    --blue: #4db3f0;
    --blue-soft: rgba(77,179,240,.14);
    --green: #2dd4a4;
    --green-soft: rgba(45,212,164,.14);
    --amber: #f5b942;
    --amber-soft: rgba(245,185,66,.15);
    --red: #f87158;
    --red-soft: rgba(248,113,88,.15);
    --shadow: 0 2px 6px rgba(0,0,0,.4);
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0; padding: 0; background: var(--bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Inter", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 13.5px; line-height: 1.5;
  }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
  .wrap { max-width: 1320px; margin: 0 auto; padding: 20px 24px 48px; }
  header {
    display: flex; justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap;
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 16px 20px; box-shadow: var(--shadow); margin-bottom: 18px;
  }
  .brand { display: flex; align-items: center; gap: 12px; }
  .logo {
    width: 38px; height: 38px; border-radius: 10px; display: grid; place-items: center;
    background: var(--blue); color: #fff; font-weight: 800; font-size: 15px;
  }
  .brand h1 { margin: 0; font-size: 18px; font-weight: 800; letter-spacing: -.01em; }
  .sub { font-size: 12px; color: var(--text-3); margin-top: 2px; }
  .controls { display: flex; gap: 8px; align-items: center; }
  .btn {
    border: 1px solid var(--border); background: var(--surface-2); color: var(--text);
    padding: 7px 12px; border-radius: 8px; font-size: 12.5px; font-weight: 600; cursor: pointer;
  }
  .btn:hover { border-color: var(--blue); }
  .badge {
    display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px;
    border-radius: 999px; font-size: 11.5px; font-weight: 700;
  }
  .b-pass { background: var(--green-soft); color: var(--green); }
  .b-fail { background: var(--red-soft); color: var(--red); }
  .b-warn { background: var(--amber-soft); color: var(--amber); }
  .b-info { background: var(--blue-soft); color: var(--blue); }
  .kpis {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(195px, 1fr));
    gap: 12px; margin-bottom: 18px;
  }
  .kpi {
    background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
    padding: 14px 16px; box-shadow: var(--shadow);
  }
  .kpi-top { display: flex; justify-content: space-between; align-items: center; color: var(--text-2); font-size: 12px; font-weight: 600; }
  .kpi-val { font-size: 24px; font-weight: 800; margin: 6px 0 4px; letter-spacing: -.02em; }
  .kpi-sub { font-size: 11.5px; color: var(--text-3); }
  .panel {
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 16px 18px; box-shadow: var(--shadow); margin-bottom: 16px;
  }
  .panel h2 { margin: 0 0 12px; font-size: 15px; font-weight: 700; display: flex; justify-content: space-between; align-items: center; }
  .table-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
  th, td { text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--border); white-space: nowrap; }
  th { color: var(--text-2); font-weight: 700; background: var(--surface-2); font-size: 11.5px; text-transform: uppercase; letter-spacing: .02em; }
  td.num, th.num { text-align: right; }
  tr:last-child td { border-bottom: none; }
  .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr)); gap: 16px; }
  .bar-row { display: grid; grid-template-columns: 190px 1fr 78px; align-items: center; gap: 10px; margin: 8px 0; font-size: 12px; }
  .bar-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-2); }
  .bar-track { height: 10px; background: var(--surface-2); border-radius: 999px; overflow: hidden; }
  .bar-fill { height: 100%; border-radius: 999px; }
  .diff-bars { display: grid; grid-template-columns: 155px 1fr 195px; align-items: center; gap: 12px; margin: 10px 0; }
  .dual { display: flex; flex-direction: column; gap: 4px; }
  .dual-bar { height: 8px; border-radius: 999px; }
  .pill-tabs { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 12px; }
  .tab {
    border: 1px solid var(--border); background: var(--surface-2); color: var(--text-2);
    padding: 5px 11px; border-radius: 999px; font-size: 12px; font-weight: 600; cursor: pointer;
  }
  .tab.active { background: var(--blue); color: #fff; border-color: var(--blue); }
  .meta-box {
    background: var(--surface-2); border-radius: 10px; padding: 10px 12px; font-size: 12px;
    color: var(--text-2); display: flex; flex-wrap: wrap; gap: 14px; margin-bottom: 12px;
  }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand">
      <div class="logo">WT</div>
      <div>
        <h1>WebTurbo Performance Report <span id="overall-badge" class="badge"></span></h1>
        <div class="sub" id="meta-sub"></div>
      </div>
    </div>
    <div class="controls">
      <button class="btn" id="btn-theme">Toggle Theme</button>
    </div>
  </header>

  <section class="kpis" id="kpi-grid"></section>

  <section class="panel" id="diff-panel" style="display:none">
    <h2><span>Before vs. After Regression Diff</span><span id="diff-badge" class="badge b-info"></span></h2>
    <div id="diff-visual"></div>
    <div class="table-wrap" id="diff-table"></div>
  </section>

  <section class="panel">
    <h2><span>Route &amp; Device Budget Matrix</span><span class="badge b-info mono" id="runs-badge"></span></h2>
    <div class="table-wrap" id="matrix-table"></div>
  </section>

  <section class="panel">
    <h2><span>Bottleneck Diagnostics &amp; Heavy Resources</span></h2>
    <div class="pill-tabs" id="detail-tabs"></div>
    <div class="meta-box" id="detail-meta"></div>
    <div class="grid-2">
      <div>
        <h3 style="margin:0 0 8px;font-size:13px;color:var(--text-2)">Top Resources by Transfer Size</h3>
        <div id="res-bars"></div>
      </div>
      <div>
        <h3 style="margin:0 0 8px;font-size:13px;color:var(--text-2)">Budget Compliance Breakdown</h3>
        <div id="budget-bars"></div>
      </div>
    </div>
  </section>
</div>

<script id="report-data" type="application/json">__REPORT_JSON__</script>
<script>
const REPORT = JSON.parse(document.getElementById("report-data").textContent);
let activeIdx = 0;

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }[c]));
}
function fmt(v, unit="") {
  if (v === null || v === undefined) return "—";
  return unit ? `${v}${unit}` : String(v);
}
function deltaBadge(d) {
  if (d.delta === null || d.delta === undefined) return `<span class="badge b-info">n/a</span>`;
  if (d.delta === 0) return `<span class="badge b-info">0</span>`;
  const sign = d.delta > 0 ? "+" : "";
  const pct = d.delta_pct !== null && d.delta_pct !== undefined ? ` (${sign}${d.delta_pct}%)` : "";
  const cls = d.delta < 0 ? "b-pass" : "b-fail";
  return `<span class="badge ${cls} mono">${esc(sign + d.delta + pct)}</span>`;
}

function renderAll() {
  const rows = REPORT.results || [];
  const passCnt = rows.filter(r => r.passed).length;
  const allPass = passCnt === rows.length && rows.length > 0 && !(REPORT.comparison && REPORT.comparison.regressions > 0);
  const ob = document.getElementById("overall-badge");
  ob.className = "badge " + (allPass ? "b-pass" : "b-fail");
  ob.textContent = allPass ? `${passCnt}/${rows.length} BUDGETS PASS` : `${passCnt}/${rows.length} PASS`;

  document.getElementById("meta-sub").textContent =
    `${REPORT.created_at || ""} · Base: ${REPORT.base_url} · Engine: ${REPORT.engine || "cdp"} · Median of ${REPORT.runs || 1} run(s)`;
  document.getElementById("runs-badge").textContent = `${rows.length} profile(s) · runs=${REPORT.runs || 1}`;

  // Pick primary spotlight row (prefer mobile cold)
  const primary = rows.find(r => r.device === "mobile" && r.cache_mode === "cold") || rows[0] || {};
  const kpiCards = [
    { label: "LCP (Largest Contentful Paint)", val: fmt(primary.lcp_ms, " ms"), ok: (primary.lcp_ms ?? 99999) <= 2500, good: "Good <= 2500ms", sub: primary.lcp_element ? `${primary.lcp_element.tag}${primary.lcp_element.id ? '#' + primary.lcp_element.id : ''}` : "No LCP element" },
    { label: "TBT / Main Thread", val: fmt(primary.tbt_ms, " ms"), ok: (primary.tbt_ms ?? 99999) <= 200, good: "Good <= 200ms", sub: `${primary.long_task_count ?? 0} long task(s) > 50ms` },
    { label: "INP (Interactive)", val: fmt(primary.inp_ms, " ms"), ok: primary.inp_ms === null ? true : primary.inp_ms <= 200, good: primary.inp_ms === null ? "No --interact" : "Good <= 200ms", sub: primary.inp_ms === null ? "Pass --interact to probe clicks" : `${primary.inp_events ?? 0} event(s) sampled` },
    { label: "CLS (Layout Stability)", val: fmt(primary.cls), ok: (primary.cls ?? 9) <= 0.10, good: "Good <= 0.10", sub: `TTFB ${fmt(primary.ttfb_ms, " ms")} · FCP ${fmt(primary.fcp_ms, " ms")}` },
    { label: "Initial Transfer", val: fmt(primary.initial_transfer_kb, " KB"), ok: (primary.initial_transfer_kb ?? 99999) <= 800, good: "Budget <= 800KB", sub: `JS ${fmt(primary.js_transfer_kb,"KB")} · CSS ${fmt(primary.css_transfer_kb,"KB")} · ${fmt(primary.requests)} reqs` },
  ];
  document.getElementById("kpi-grid").innerHTML = kpiCards.map(k => `
    <div class="kpi">
      <div class="kpi-top"><span>${esc(k.label)}</span><span class="badge ${k.ok ? 'b-pass' : 'b-fail'}">${esc(k.good)}</span></div>
      <div class="kpi-val mono" style="color:${k.ok ? 'var(--text)' : 'var(--red)'}">${esc(k.val)}</div>
      <div class="kpi-sub">${esc(k.sub)}</div>
    </div>
  `).join("");

  // Diff panel
  const cmp = REPORT.comparison;
  if (cmp && cmp.entries && cmp.entries.length) {
    document.getElementById("diff-panel").style.display = "block";
    const db = document.getElementById("diff-badge");
    db.className = "badge " + (cmp.regressions > 0 ? "b-fail" : "b-pass");
    db.textContent = cmp.regressions > 0 ? `${cmp.regressions} REGRESSION(S)` : `${cmp.improvements} IMPROVEMENT(S) · 0 REGRESSIONS`;

    const first = cmp.entries[0];
    const barMetrics = ["lcp_ms", "tbt_ms", "inp_ms", "js_transfer_kb", "initial_transfer_kb"].filter(m => first.metrics[m] && first.metrics[m].before !== null && first.metrics[m].after !== null);
    document.getElementById("diff-visual").innerHTML = `<div style="margin-bottom:14px">` + barMetrics.map(m => {
      const dm = first.metrics[m];
      const mx = Math.max(dm.before || 1, dm.after || 1, 1);
      const wb = Math.max(2, Math.round((dm.before / mx) * 100));
      const wa = Math.max(2, Math.round((dm.after / mx) * 100));
      const col = dm.delta <= 0 ? "var(--green)" : "var(--red)";
      return `<div class="diff-bars">
        <div class="mono" style="font-weight:700;font-size:12px">${esc(m)}</div>
        <div class="dual">
          <div class="bar-track"><div class="dual-bar" style="width:${wb}%;background:var(--text-3);opacity:.55" title="Before: ${dm.before}"></div></div>
          <div class="bar-track"><div class="dual-bar" style="width:${wa}%;background:${col}" title="After: ${dm.after}"></div></div>
        </div>
        <div style="text-align:right"><span class="mono" style="color:var(--text-3)">${dm.before}→</span><strong class="mono">${dm.after}</strong> ${deltaBadge(dm)}</div>
      </div>`;
    }).join("") + `</div>`;

    document.getElementById("diff-table").innerHTML = `<table>
      <thead><tr><th>Route</th><th>Device</th><th>Cache</th><th class="num">LCP</th><th class="num">TBT</th><th class="num">INP</th><th class="num">CLS</th><th class="num">JS KB</th><th class="num">Total KB</th></tr></thead>
      <tbody>${cmp.entries.map(e => `<tr>
        <td class="mono">${esc(e.route)}</td><td>${esc(e.device)}</td><td>${esc(e.cache_mode)}</td>
        <td class="num">${deltaBadge(e.metrics.lcp_ms || {})}</td>
        <td class="num">${deltaBadge(e.metrics.tbt_ms || {})}</td>
        <td class="num">${deltaBadge(e.metrics.inp_ms || {})}</td>
        <td class="num">${deltaBadge(e.metrics.cls || {})}</td>
        <td class="num">${deltaBadge(e.metrics.js_transfer_kb || {})}</td>
        <td class="num">${deltaBadge(e.metrics.initial_transfer_kb || {})}</td>
      </tr>`).join("")}</tbody></table>`;
  }

  // Main matrix table
  document.getElementById("matrix-table").innerHTML = `<table>
    <thead><tr>
      <th>Route</th><th>Device</th><th>Cache</th><th class="num">TTFB</th><th class="num">FCP</th>
      <th class="num">LCP</th><th class="num">INP</th><th class="num">CLS</th><th class="num">TBT</th>
      <th class="num">JS KB</th><th class="num">CSS KB</th><th class="num">Total KB</th>
      <th class="num">Reqs</th><th class="num">DOM</th><th>Status</th>
    </tr></thead>
    <tbody>${rows.map((r, i) => `<tr style="cursor:pointer" data-idx="${i}">
      <td class="mono" style="font-weight:700">${esc(r.route)}</td>
      <td>${esc(r.device)}</td>
      <td><span class="badge b-info">${esc(r.cache_mode || "cold")}</span></td>
      <td class="num mono">${fmt(r.ttfb_ms)}</td>
      <td class="num mono">${fmt(r.fcp_ms)}</td>
      <td class="num mono" style="font-weight:700">${fmt(r.lcp_ms)}</td>
      <td class="num mono">${fmt(r.inp_ms)}</td>
      <td class="num mono">${fmt(r.cls)}</td>
      <td class="num mono">${fmt(r.tbt_ms)}</td>
      <td class="num mono">${fmt(r.js_transfer_kb)}</td>
      <td class="num mono">${fmt(r.css_transfer_kb)}</td>
      <td class="num mono">${fmt(r.initial_transfer_kb)}</td>
      <td class="num mono">${fmt(r.requests)}</td>
      <td class="num mono">${fmt(r.dom_nodes)}</td>
      <td><span class="badge ${r.passed ? 'b-pass' : 'b-fail'}">${r.passed ? 'PASS' : 'FAIL'}</span></td>
    </tr>`).join("")}</tbody></table>`;

  renderDetail(rows);
}

function renderDetail(rows) {
  if (!rows.length) return;
  activeIdx = Math.min(activeIdx, rows.length - 1);
  document.getElementById("detail-tabs").innerHTML = rows.map((r, i) =>
    `<button class="tab ${i === activeIdx ? 'active' : ''}" data-tab="${i}">${esc(r.route)} · ${esc(r.device)} (${esc(r.cache_mode || "cold")})</button>`
  ).join("");

  const r = rows[activeIdx];
  const lcpStr = r.lcp_element ? `${r.lcp_element.tag}${r.lcp_element.id ? '#' + r.lcp_element.id : ''} ${r.lcp_element.cls ? '.' + r.lcp_element.cls.split(' ')[0] : ''}` : "none";
  document.getElementById("detail-meta").innerHTML = `
    <span><strong>URL:</strong> <span class="mono">${esc(r.url)}</span></span>
    <span><strong>HTTP:</strong> <span class="mono">${fmt(r.status)}</span></span>
    <span><strong>LCP Element:</strong> <span class="mono">${esc(lcpStr)}</span></span>
    <span><strong>Long Tasks:</strong> <span class="mono">${fmt(r.long_task_count)}</span></span>
    <span><strong>Decoded:</strong> <span class="mono">${fmt(r.decoded_kb, " KB")}</span></span>
  `;

  const top = r.top_resources || [];
  const maxKb = Math.max(...top.map(t => t.transfer_kb || 0), 1);
  document.getElementById("res-bars").innerHTML = top.length ? top.slice(0, 8).map(t => {
    const nm = (t.name || "").split("/").pop() || t.name;
    const w = Math.max(3, Math.round(((t.transfer_kb || 0) / maxKb) * 100));
    return `<div class="bar-row">
      <div class="bar-name mono" title="${esc(t.name)}">${esc(nm)}</div>
      <div class="bar-track"><div class="bar-fill" style="width:${w}%;background:var(--blue)"></div></div>
      <div class="mono" style="text-align:right">${t.transfer_kb} KB</div>
    </div>`;
  }).join("") : `<div style="color:var(--text-3);font-size:12px">No subresources recorded.</div>`;

  const checks = r.budget || [];
  document.getElementById("budget-bars").innerHTML = checks.map(c => {
    const act = c.actual ?? 0;
    const lim = c.budget || 1;
    const pct = Math.min(100, Math.max(3, Math.round((act / lim) * 100)));
    const col = c.ok ? "var(--green)" : "var(--red)";
    return `<div class="bar-row">
      <div class="bar-name mono">${esc(c.metric)}</div>
      <div class="bar-track"><div class="bar-fill" style="width:${pct}%;background:${col}"></div></div>
      <div class="mono" style="text-align:right;color:${col};font-weight:700">${c.actual ?? "—"}/${c.budget}</div>
    </div>`;
  }).join("");
}

document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-tab]");
  if (t) { activeIdx = Number(t.dataset.tab); renderDetail(REPORT.results || []); }
  const row = e.target.closest("tr[data-idx]");
  if (row) { activeIdx = Number(row.dataset.idx); renderDetail(REPORT.results || []); }
});
document.getElementById("btn-theme").addEventListener("click", () => {
  const cur = document.documentElement.getAttribute("data-theme") || "light";
  document.documentElement.setAttribute("data-theme", cur === "light" ? "dark" : "light");
});

renderAll();
</script>
</body>
</html>
'''


def write_html_report(report: dict[str, Any], out_path: Path, title: str | None = None) -> Path:
    page_title = html_lib.escape(
        title or f"WebTurbo Report · {report.get('base_url', '')}",
        quote=True,
    )
    payload = (
        json.dumps(report, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    subs = {"__TITLE__": page_title, "__REPORT_JSON__": payload}
    html = re.sub(r"__TITLE__|__REPORT_JSON__", lambda m: subs[m.group(0)], HTML_TEMPLATE)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    return out_path
