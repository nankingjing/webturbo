#!/usr/bin/env python3
"""WebTurbo — Zero-Dependency Cross-Platform Web Performance & Regression Gate
(Windows, macOS, and Linux — pure Python standard library).

Measures real Core Web Vitals (TTFB, FCP, LCP, CLS, TBT, optional interactive INP),
transfer budgets (JS/CSS/Image/Font/Total KB, requests, DOM nodes), and Cold vs.
Warm cache behavior directly via Chrome DevTools Protocol (CDP) against your
already-installed Chrome, Edge, Chromium, or Brave browser.

Features:
- Zero pip/npm dependencies required in default `--engine cdp` mode (optional
  `--engine playwright` fallback also supported)
- Multi-run median statistics (`--runs 3`) to eliminate single-run lab noise
- Cold-cache + optional Warm-cache repeat-visit audit (`--warm`)
- Real interactive Event Timing / INP probing via CDP mouse input (`--interact`)
- Built-in Before vs. After regression diff (`--compare`) + PR-ready `perf-diff.md`
  and optional regression CI threshold (`--max-regression-pct`)
- Auto-generated zero-CDN offline interactive `perf-report.html` + JSON + Markdown

Exit code 0 = PASS; 1 = budget or regression failure; 2 = setup/argument error.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import cdp_driver  # noqa: E402
import render_html_report  # noqa: E402

DEFAULT_BUDGETS: dict[str, dict[str, float]] = {
    "mobile": {
        "ttfb_ms": 800,
        "fcp_ms": 1800,
        "lcp_ms": 2500,
        "cls": 0.10,
        "tbt_ms": 200,
        "js_transfer_kb": 200,
        "css_transfer_kb": 60,
        "initial_transfer_kb": 800,
        "requests": 60,
        "dom_nodes": 2000,
    },
    "desktop": {
        "ttfb_ms": 500,
        "fcp_ms": 1200,
        "lcp_ms": 1500,
        "cls": 0.10,
        "tbt_ms": 150,
        "js_transfer_kb": 200,
        "css_transfer_kb": 60,
        "initial_transfer_kb": 800,
        "requests": 60,
        "dom_nodes": 2500,
    },
}

NUMERIC_AGG_KEYS = (
    "ttfb_ms",
    "fcp_ms",
    "lcp_ms",
    "inp_ms",
    "inp_events",
    "cls",
    "tbt_ms",
    "long_task_count",
    "dom_content_loaded_ms",
    "load_ms",
    "dom_nodes",
    "requests",
    "initial_transfer_kb",
    "js_transfer_kb",
    "css_transfer_kb",
    "image_transfer_kb",
    "font_transfer_kb",
    "decoded_kb",
)

DIFF_METRICS = (
    "ttfb_ms",
    "fcp_ms",
    "lcp_ms",
    "inp_ms",
    "cls",
    "tbt_ms",
    "js_transfer_kb",
    "css_transfer_kb",
    "initial_transfer_kb",
    "requests",
    "dom_nodes",
)

# Minimum absolute delta required before flagging a percentage regression
# (prevents false-positive CI failures on 1ms -> 2ms loopback/VM jitter).
MIN_ABS_REGRESSION: dict[str, float] = {
    "ttfb_ms": 20,
    "fcp_ms": 25,
    "lcp_ms": 25,
    "inp_ms": 16,
    "cls": 0.01,
    "tbt_ms": 15,
    "js_transfer_kb": 2,
    "css_transfer_kb": 2,
    "initial_transfer_kb": 5,
    "requests": 2,
    "dom_nodes": 20,
}

INIT_JS = r"""
(() => {
  window.__perf = { lcp: 0, lcpEl: null, shifts: [], longtasks: [], fcp: 0, interactions: [] };
  try {
    new PerformanceObserver((list) => {
      for (const e of list.getEntries()) {
        if (e.startTime > window.__perf.lcp) {
          window.__perf.lcp = e.startTime;
          const el = e.element;
          window.__perf.lcpEl = el ? {
            tag: el.tagName,
            id: el.id || null,
            cls: (el.className && typeof el.className === 'string') ? el.className.slice(0, 120) : null,
            src: el.currentSrc || el.src || null
          } : null;
        }
      }
    }).observe({ type: 'largest-contentful-paint', buffered: true });
  } catch (e) {}
  try {
    new PerformanceObserver((list) => {
      for (const e of list.getEntries()) {
        if (!e.hadRecentInput) window.__perf.shifts.push({ t: e.startTime, v: e.value });
      }
    }).observe({ type: 'layout-shift', buffered: true });
  } catch (e) {}
  try {
    new PerformanceObserver((list) => {
      for (const e of list.getEntries()) {
        window.__perf.longtasks.push({ t: e.startTime, d: e.duration });
      }
    }).observe({ type: 'longtask', buffered: true });
  } catch (e) {}
  try {
    new PerformanceObserver((list) => {
      for (const e of list.getEntries()) {
        if (e.name === 'first-contentful-paint') window.__perf.fcp = e.startTime;
      }
    }).observe({ type: 'paint', buffered: true });
  } catch (e) {}
  try {
    new PerformanceObserver((list) => {
      for (const e of list.getEntries()) {
        if (e.interactionId && e.interactionId > 0) {
          window.__perf.interactions.push({ id: e.interactionId, name: e.name, d: e.duration });
        }
      }
    }).observe({ type: 'event', buffered: true, durationThreshold: 16 });
  } catch (e) {}
})();
"""

MEASURE_JS = r"""
(() => {
  const perf = window.__perf || { lcp: 0, shifts: [], longtasks: [], fcp: 0, lcpEl: null, interactions: [] };
  const navs = performance.getEntriesByType('navigation');
  const nav = navs.length ? navs[0] : null;
  const paints = performance.getEntriesByType('paint');
  const fcpEntry = paints.find(p => p.name === 'first-contentful-paint');
  const resources = performance.getEntriesByType('resource');
  const bytes = (items) => items.reduce((s, r) => s + (r.transferSize || 0), 0);
  const isJs = (r) => r.initiatorType === 'script' || /\.m?js(\?|$)/i.test(r.name);
  const isCss = (r) => /\.css(\?|$)/i.test(r.name) || (r.initiatorType === 'link' && /stylesheet/.test(r.name || ''));
  const isImg = (r) => r.initiatorType === 'img' || /\.(png|jpe?g|webp|avif|gif|svg|ico)(\?|$)/i.test(r.name);
  const isFont = (r) => /\.(woff2?|ttf|otf|eot)(\?|$)/i.test(r.name);
  const js = resources.filter(isJs), css = resources.filter(isCss);
  const images = resources.filter(isImg), fonts = resources.filter(isFont);

  // Session-window CLS (max 1s gap, max 5s window).
  let cls = 0, sum = 0, first = 0, last = 0;
  for (const s of perf.shifts || []) {
    if (sum > 0 && (s.t - last > 1000 || s.t - first > 5000)) { cls = Math.max(cls, sum); sum = 0; }
    if (sum === 0) first = s.t;
    sum += s.v; last = s.t; cls = Math.max(cls, sum);
  }

  // Group Event Timing entries by interactionId -> max duration per interaction -> INP (p98/max)
  const byInt = new Map();
  for (const ev of perf.interactions || []) {
    const prev = byInt.get(ev.id) || 0;
    if (ev.d > prev) byInt.set(ev.id, ev.d);
  }
  const intDurs = Array.from(byInt.values()).sort((a, b) => a - b);
  const inp = intDurs.length ? Math.round(intDurs[Math.min(intDurs.length - 1, Math.floor(intDurs.length * 0.98))]) : null;

  const longtasks = perf.longtasks || [];
  const tbt = longtasks.reduce((s, x) => s + Math.max(0, x.d - 50), 0);
  const navBytes = nav ? (nav.transferSize || 0) : 0;
  const transferBytes = navBytes + bytes(resources);
  const fcp = fcpEntry ? fcpEntry.startTime : (perf.fcp || null);

  return {
    ttfb_ms: nav ? Math.round(nav.responseStart) : null,
    fcp_ms: fcp == null ? null : Math.round(fcp),
    lcp_ms: perf.lcp ? Math.round(perf.lcp) : null,
    lcp_element: perf.lcpEl || null,
    inp_ms: inp,
    inp_events: intDurs.length,
    cls: Math.round(cls * 1000) / 1000,
    tbt_ms: Math.round(tbt),
    long_task_count: longtasks.length,
    long_tasks: longtasks.slice(0, 20).map(x => ({ start_ms: Math.round(x.t), duration_ms: Math.round(x.d) })),
    dom_content_loaded_ms: nav ? Math.round(nav.domContentLoadedEventEnd) : null,
    load_ms: nav ? Math.round(nav.loadEventEnd) : null,
    dom_nodes: document.getElementsByTagName('*').length,
    requests: resources.length + (nav ? 1 : 0),
    initial_transfer_kb: Math.round(transferBytes / 1024),
    js_transfer_kb: Math.round(bytes(js) / 1024),
    css_transfer_kb: Math.round(bytes(css) / 1024),
    image_transfer_kb: Math.round(bytes(images) / 1024),
    font_transfer_kb: Math.round(bytes(fonts) / 1024),
    decoded_kb: Math.round(((nav ? (nav.decodedBodySize || 0) : 0) +
                            resources.reduce((s, r) => s + (r.decodedBodySize || 0), 0)) / 1024),
    by_type: {
      js: js.length, css: css.length, image: images.length, font: fonts.length,
      other: resources.length - js.length - css.length - images.length - fonts.length
    },
    top_resources: resources
      .map(r => ({
        name: r.name,
        type: r.initiatorType || '',
        transfer_kb: Math.round((r.transferSize || 0) / 1024),
        duration_ms: Math.round(r.duration)
      }))
      .sort((a, b) => b.transfer_kb - a.transfer_kb)
      .slice(0, 12)
  };
})()
"""


def join_route(base_url: str, route: str) -> str:
    """Safely join base_url and route, allowing only http:// and https:// targets."""
    if route.startswith(("http://", "https://")):
        url = route
    else:
        base = base_url.rstrip("/")
        if not route or route == "/":
            url = base + "/"
        elif route.startswith(("?", "#")):
            url = base + "/" + route
        else:
            url = base + "/" + route.lstrip("/")
    scheme = urllib.parse.urlparse(url).scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme {scheme!r}; only http:// and https:// are allowed.")
    return url


def load_budget_config(path: str | None) -> dict[str, Any]:
    cfg: dict[str, Any] = {
        "mobile": dict(DEFAULT_BUDGETS["mobile"]),
        "desktop": dict(DEFAULT_BUDGETS["desktop"]),
        "routes": {},
    }
    if not path:
        return cfg
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    for device in ("mobile", "desktop"):
        if isinstance(raw.get(device), dict):
            cfg[device].update(raw[device])
    if isinstance(raw.get("routes"), dict):
        cfg["routes"] = raw["routes"]
    return cfg


def resolve_budget(cfg: dict[str, Any], route: str, device: str) -> dict[str, float]:
    out = dict(cfg.get(device) or DEFAULT_BUDGETS[device])
    route_ov = (cfg.get("routes") or {}).get(route) or {}
    if isinstance(route_ov.get(device), dict):
        out.update(route_ov[device])
    return out


def check_budget(row: dict[str, Any], budget: dict[str, float]) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    for key, limit in budget.items():
        if key.startswith("_"):
            continue
        actual = row.get(key)
        if key == "inp_ms" and actual is None:
            continue  # INP only enforced when --interact is supplied
        if actual is None:
            checks.append({"metric": key, "actual": None, "budget": limit, "ok": False})
        else:
            checks.append({"metric": key, "actual": actual, "budget": limit, "ok": actual <= limit})
    return checks


def _run_cdp_single(
    browser: cdp_driver.CDPBrowser,
    ctx_id: str,
    url: str,
    device: str,
    cache_disabled: bool,
    wait_ms: int,
    interact_selectors: list[str],
    throttle_mobile: bool,
) -> dict[str, Any]:
    assert browser.session is not None
    sess = browser.session
    tid, sid = browser.open_page(ctx_id)
    started = time.time()
    error: str | None = None
    status: int | None = None
    try:
        sess.send("Page.enable", session_id=sid)
        sess.send("Network.enable", session_id=sid)
        sess.send("Runtime.enable", session_id=sid)
        sess.send("Network.setCacheDisabled", {"cacheDisabled": cache_disabled}, session_id=sid)

        if device == "mobile":
            sess.send(
                "Emulation.setDeviceMetricsOverride",
                {"width": 390, "height": 844, "deviceScaleFactor": 3, "mobile": True},
                session_id=sid,
            )
            if throttle_mobile:
                sess.send("Emulation.setCPUThrottlingRate", {"rate": 4}, session_id=sid)
                sess.send(
                    "Network.emulateNetworkConditions",
                    {
                        "offline": False,
                        "latency": 150,
                        "downloadThroughput": int(1.6 * 1024 * 1024 / 8),
                        "uploadThroughput": int(750 * 1024 / 8),
                    },
                    session_id=sid,
                )
        else:
            sess.send(
                "Emulation.setDeviceMetricsOverride",
                {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False},
                session_id=sid,
            )

        sess.send("Page.addScriptToEvaluateOnNewDocument", {"source": INIT_JS}, session_id=sid)
        sess.drain_events(session_id=sid)

        nav_res = sess.send("Page.navigate", {"url": url}, session_id=sid, timeout=60.0)
        if nav_res.get("errorText"):
            error = str(nav_res["errorText"])
        else:
            try:
                sess.wait_for_event("Page.loadEventFired", session_id=sid, timeout=60.0)
            except TimeoutError:
                error = "Timed out waiting for Page.loadEventFired"

        # Extract HTTP status of main document from buffered Network.responseReceived events
        for ev in sess.drain_events(session_id=sid):
            if ev.get("method") == "Network.responseReceived":
                params = ev.get("params") or {}
                if params.get("type") == "Document" and status is None:
                    status = (params.get("response") or {}).get("status")

        time.sleep(max(0.05, wait_ms / 1000.0))

        # Optional synthetic interactive INP probe via real CDP mouse click events
        for sel in interact_selectors:
            loc_js = (
                f"(() => {{ const el = document.querySelector({json.dumps(sel)}); "
                f"if (!el) return null; el.scrollIntoView({{block:'center'}}); "
                f"const r = el.getBoundingClientRect(); "
                f"return {{x: r.left + r.width/2, y: r.top + r.height/2}}; }})()"
            )
            ev_res = sess.send(
                "Runtime.evaluate",
                {"expression": loc_js, "returnByValue": True},
                session_id=sid,
            )
            pt = (ev_res.get("result") or {}).get("value")
            if isinstance(pt, dict) and pt.get("x") is not None:
                x, y = float(pt["x"]), float(pt["y"])
                sess.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y}, session_id=sid)
                sess.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1}, session_id=sid)
                sess.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1}, session_id=sid)
                # Wait two animation frames so Chrome flushes Event Timing entries
                sess.send(
                    "Runtime.evaluate",
                    {"expression": "new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))", "awaitPromise": True},
                    session_id=sid,
                )
                time.sleep(0.08)

        m_res = sess.send("Runtime.evaluate", {"expression": MEASURE_JS, "returnByValue": True}, session_id=sid)
        row = (m_res.get("result") or {}).get("value")
        if not isinstance(row, dict):
            row = {}
            error = (error + "; " if error else "") + "MEASURE_JS returned non-object"
    except Exception as exc:
        row = {}
        error = (error + "; " if error else "") + str(exc).splitlines()[0][:240]
    finally:
        sess.drain_events(session_id=sid)
        browser.close_page(tid)

    row.setdefault("ttfb_ms", None)
    row.setdefault("fcp_ms", None)
    row.setdefault("lcp_ms", None)
    row.setdefault("inp_ms", None)
    row.setdefault("cls", None)
    row.setdefault("tbt_ms", None)
    row["status"] = status
    row["elapsed_ms"] = round((time.time() - started) * 1000)
    row["error"] = error
    return row


def aggregate_runs(samples: list[dict[str, Any]], route: str, url: str, device: str, cache_mode: str, budget: dict[str, float]) -> dict[str, Any]:
    """Combine N runs via exact median (p50) while preserving min/max spread."""
    if not samples:
        raise ValueError("No audit samples to aggregate")
    # Pick representative sample closest to median LCP (for lcp_element / top_resources)
    lcp_vals = [s["lcp_ms"] for s in samples if s.get("lcp_ms") is not None]
    med_lcp = statistics.median(lcp_vals) if lcp_vals else None
    rep = min(
        samples,
        key=lambda s: abs((s.get("lcp_ms") or 0) - (med_lcp or 0)),
    )
    agg: dict[str, Any] = dict(rep)
    spread: dict[str, dict[str, float]] = {}

    for key in NUMERIC_AGG_KEYS:
        vals = [s[key] for s in samples if s.get(key) is not None]
        if not vals:
            agg[key] = None
            continue
        med = statistics.median(vals)
        agg[key] = round(med, 3) if key == "cls" else int(round(med))
        if len(vals) > 1:
            spread[key] = {
                "min": round(min(vals), 3) if key == "cls" else int(round(min(vals))),
                "max": round(max(vals), 3) if key == "cls" else int(round(max(vals))),
            }

    errors = [s["error"] for s in samples if s.get("error")]
    agg.update({
        "route": route,
        "url": url,
        "device": device,
        "cache_mode": cache_mode,
        "runs": len(samples),
        "spread": spread,
        "error": "; ".join(errors) if errors else None,
    })
    agg["budget"] = check_budget(agg, budget)
    agg["passed"] = all(c["ok"] for c in agg["budget"]) and not agg["error"]
    return agg


def compare_reports(before_path: Path, current_rows: list[dict[str, Any]], max_regression_pct: float | None = None) -> dict[str, Any]:
    before_obj = json.loads(before_path.read_text(encoding="utf-8"))
    before_map: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in before_obj.get("results") or []:
        k = (str(row.get("route")), str(row.get("device")), str(row.get("cache_mode") or "cold"))
        before_map[k] = row

    entries: list[dict[str, Any]] = []
    improvements = 0
    regressions = 0
    regression_failures: list[str] = []

    for cur in current_rows:
        k = (str(cur.get("route")), str(cur.get("device")), str(cur.get("cache_mode") or "cold"))
        prev = before_map.get(k)
        if not prev:
            continue
        m_diff: dict[str, dict[str, Any]] = {}
        for m in DIFF_METRICS:
            b = prev.get(m)
            a = cur.get(m)
            if b is None or a is None:
                m_diff[m] = {"before": b, "after": a, "delta": None, "delta_pct": None}
                continue
            delta = round(a - b, 3) if m == "cls" else int(round(a - b))
            pct = round(((a - b) / b) * 100.0, 1) if b > 0 else (0.0 if a == 0 else None)
            m_diff[m] = {"before": b, "after": a, "delta": delta, "delta_pct": pct}
            if delta < 0:
                improvements += 1
            elif delta > 0:
                min_abs = MIN_ABS_REGRESSION.get(m, 0)
                if delta >= min_abs:
                    if max_regression_pct is not None:
                        exceeded = (pct is not None and pct > max_regression_pct) or (b == 0 and a > 0)
                        if exceeded:
                            regressions += 1
                            pct_txt = f"+{pct}% > {max_regression_pct}%" if pct is not None else "from 0 baseline"
                            regression_failures.append(f"{k[0]} [{k[1]}/{k[2]}] {m}: {b} -> {a} ({pct_txt})")
                    elif m in ("lcp_ms", "tbt_ms", "inp_ms", "js_transfer_kb", "initial_transfer_kb") and ((pct or 0) > 10.0 or (b == 0 and a > 0)):
                        regressions += 1
        entries.append({
            "route": k[0],
            "device": k[1],
            "cache_mode": k[2],
            "metrics": m_diff,
        })

    return {
        "before_path": before_path.name,
        "entries": entries,
        "improvements": improvements,
        "regressions": regressions,
        "regression_failures": regression_failures,
    }


def render_diff_markdown(cmp: dict[str, Any]) -> str:
    lines = [
        "# WebTurbo Before vs. After Regression Diff",
        "",
        f"Baseline: `{cmp['before_path']}` | Improvements: **{cmp['improvements']}** | Regressions: **{cmp['regressions']}**",
        "",
        "| Route | Device | Cache | LCP | TBT | INP | CLS | JS KB | Total KB |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    def cell(d: dict[str, Any]) -> str:
        if d.get("delta") is None:
            return "-"
        sign = "+" if d["delta"] > 0 else ""
        pct = f" ({sign}{d['delta_pct']}%)" if d.get("delta_pct") is not None else ""
        tag = "OK" if d["delta"] <= 0 else "WARN"
        return f"{d['before']}->{d['after']} `{sign}{d['delta']}{pct}` [{tag}]"

    for e in cmp.get("entries") or []:
        ms = e["metrics"]
        lines.append(
            "| %s | %s | %s | %s | %s | %s | %s | %s | %s |"
            % (
                e["route"], e["device"], e["cache_mode"],
                cell(ms.get("lcp_ms", {})), cell(ms.get("tbt_ms", {})),
                cell(ms.get("inp_ms", {})), cell(ms.get("cls", {})),
                cell(ms.get("js_transfer_kb", {})), cell(ms.get("initial_transfer_kb", {})),
            )
        )
    if cmp.get("regression_failures"):
        lines += ["", "## Regression Gate Failures", ""]
        for rf in cmp["regression_failures"]:
            lines.append(f"- FAIL: {rf}")
    return "\n".join(lines) + "\n"


def render_markdown(rows: list[dict[str, Any]], cmp: dict[str, Any] | None = None) -> str:
    lines = [
        "# WebTurbo Web Performance Report",
        "",
        "| Route | Device | Cache | TTFB | FCP | LCP | INP | CLS | TBT | JS KB | CSS KB | Total KB | Req | DOM | Status |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|",
    ]
    for r in rows:
        def v(k: str) -> str:
            x = r.get(k)
            return "-" if x is None else str(x)
        lines.append(
            "| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |"
            % (
                r.get("route"), r.get("device"), r.get("cache_mode", "cold"),
                v("ttfb_ms"), v("fcp_ms"), v("lcp_ms"), v("inp_ms"), v("cls"), v("tbt_ms"),
                v("js_transfer_kb"), v("css_transfer_kb"), v("initial_transfer_kb"),
                v("requests"), v("dom_nodes"),
                "PASS" if r.get("passed") else "FAIL",
            )
        )
    for r in rows:
        if r.get("error"):
            lines += ["", f"**{r['route']} [{r['device']}/{r['cache_mode']}] error**: {r['error']}"]
        failures = [c for c in r.get("budget", []) if not c["ok"]]
        if failures:
            lines += [
                "",
                f"**{r['route']} [{r['device']}/{r['cache_mode']}] budget misses**: "
                + ", ".join(f"{c['metric']}={c['actual']} (limit {c['budget']})" for c in failures),
            ]
        if r.get("lcp_element"):
            el = r["lcp_element"]
            lines += ["", f"LCP element ({r['route']}/{r['device']}): `{el.get('tag')}#{el.get('id') or '-'}`"]
        top = r.get("top_resources") or []
        if top:
            lines += [
                "",
                f"Top resources ({r['route']}/{r['device']}): "
                + "; ".join(f"{x['name'].split('/')[-1][:50]} ({x['transfer_kb']} KB)" for x in top[:5]),
            ]
    if cmp and cmp.get("entries"):
        lines += ["", "---", "", render_diff_markdown(cmp).strip()]
    return "\n".join(lines) + "\n"


def _audit_with_playwright(
    args: argparse.Namespace,
    budget_cfg: dict[str, Any],
    devices: list[str],
    chrome: str | None,
) -> list[dict[str, Any]]:
    from playwright.sync_api import sync_playwright

    rows: list[dict[str, Any]] = []
    with sync_playwright() as p:
        launch_kwargs: dict[str, Any] = {"headless": True}
        if sys.platform.startswith("linux"):
            launch_kwargs["args"] = ["--no-sandbox"]
        if chrome:
            launch_kwargs["executable_path"] = chrome
        browser = p.chromium.launch(**launch_kwargs)
        try:
            for route in args.routes:
                url = join_route(args.base_url, route)
                for device in devices:
                    budget = resolve_budget(budget_cfg, route, device)
                    vp = {"width": 390, "height": 844} if device == "mobile" else {"width": 1440, "height": 900}
                    ctx_kw = {
                        "viewport": vp,
                        "device_scale_factor": 3 if device == "mobile" else 1,
                        "is_mobile": device == "mobile",
                        "has_touch": device == "mobile",
                    }
                    cold_samples: list[dict[str, Any]] = []
                    for _ in range(args.runs):
                        ctx = browser.new_context(**ctx_kw)
                        ctx.add_init_script(INIT_JS)
                        page = ctx.new_page()
                        cdp = ctx.new_cdp_session(page)
                        cdp.send("Network.enable")
                        cdp.send("Network.setCacheDisabled", {"cacheDisabled": True})
                        if device == "mobile" and not args.no_throttle:
                            cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
                            cdp.send("Network.emulateNetworkConditions", {
                                "offline": False, "latency": 150,
                                "downloadThroughput": 1.6 * 1024 * 1024 / 8,
                                "uploadThroughput": 750 * 1024 / 8,
                            })
                        err = None
                        status = None
                        t0 = time.time()
                        try:
                            resp = page.goto(url, wait_until="load", timeout=60000)
                            status = resp.status if resp else None
                            page.wait_for_timeout(args.wait_ms)
                            for sel in args.interact:
                                loc = page.locator(sel).first
                                if loc.count() > 0:
                                    loc.click(timeout=5000)
                                    page.wait_for_timeout(120)
                            row = page.evaluate(f"() => {MEASURE_JS}")
                        except Exception as exc:
                            row = {}
                            err = str(exc).splitlines()[0][:240]
                        row.update({"status": status, "elapsed_ms": round((time.time() - t0) * 1000), "error": err})
                        cold_samples.append(row)
                        ctx.close()
                    rows.append(aggregate_runs(cold_samples, route, url, device, "cold", budget))
        finally:
            browser.close()
    return rows


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", required=True, help="Target origin, e.g. http://127.0.0.1:4173")
    ap.add_argument("--routes", nargs="+", default=["/"], help="Routes/paths to audit")
    ap.add_argument("--device", choices=("both", "mobile", "desktop"), default="both")
    ap.add_argument("--runs", type=int, default=3, help="Number of runs per route/device to compute median (default: 3)")
    ap.add_argument("--warm", action="store_true", help="Also audit warm repeat-visit load with HTTP cache enabled")
    ap.add_argument("--interact", nargs="*", default=[], help="CSS selector(s) to click for real Event Timing / INP measurement")
    ap.add_argument("--budget", default=None, help="JSON file overriding per-device/per-route budgets")
    ap.add_argument("--compare", type=Path, default=None, help="Baseline perf-report.json for Before/After regression diff")
    ap.add_argument("--max-regression-pct", type=float, default=None, help="Fail if any compared metric regresses by more than this %%")
    ap.add_argument("--out", default="perf-report", help="Output directory for JSON/MD/HTML reports")
    ap.add_argument("--wait-ms", type=int, default=1200, help="Settle window after load for LCP/CLS (ms)")
    ap.add_argument("--chrome", default=None, help="Explicit path to Chrome/Edge/Chromium binary")
    ap.add_argument("--engine", choices=("cdp", "playwright"), default="cdp", help="Driver engine (default: zero-dep cdp)")
    ap.add_argument("--no-throttle", action="store_true", help="Disable 4x CPU / Slow 4G emulation on mobile")
    ap.add_argument("--no-fail", action="store_true", help="Always exit 0 even when budgets/regressions fail")
    args = ap.parse_args(argv)

    budget_cfg = load_budget_config(args.budget)
    devices = ["mobile", "desktop"] if args.device == "both" else [args.device]
    chrome = cdp_driver.find_browser(args.chrome)

    if args.engine == "playwright":
        try:
            rows = _audit_with_playwright(args, budget_cfg, devices, chrome)
        except ImportError:
            print("ERROR: playwright not installed. Use default `--engine cdp` (zero deps) or `pip install playwright`.", file=sys.stderr)
            return 2
    else:
        if not chrome:
            print("ERROR: No local Chrome/Edge/Chromium found. Pass `--chrome <path>` or set WEBTURBO_BROWSER.", file=sys.stderr)
            return 2
        rows = []
        with cdp_driver.CDPBrowser(browser_path=chrome) as br:
            for route in args.routes:
                url = join_route(args.base_url, route)
                for device in devices:
                    budget = resolve_budget(budget_cfg, route, device)
                    print(f"Auditing {route} [{device}/cold] x{args.runs} ...", flush=True)
                    cold_samples: list[dict[str, Any]] = []
                    for _ in range(max(1, args.runs)):
                        ctx = br.new_context()
                        try:
                            cold_samples.append(
                                _run_cdp_single(
                                    br, ctx, url, device,
                                    cache_disabled=True,
                                    wait_ms=args.wait_ms,
                                    interact_selectors=args.interact,
                                    throttle_mobile=not args.no_throttle,
                                )
                            )
                        finally:
                            br.dispose_context(ctx)
                    cold_agg = aggregate_runs(cold_samples, route, url, device, "cold", budget)
                    rows.append(cold_agg)
                    print(
                        f"  -> TTFB={cold_agg['ttfb_ms']}ms LCP={cold_agg['lcp_ms']}ms INP={cold_agg['inp_ms']}ms "
                        f"CLS={cold_agg['cls']} TBT={cold_agg['tbt_ms']}ms Total={cold_agg['initial_transfer_kb']}KB "
                        f"[{'PASS' if cold_agg['passed'] else 'FAIL'}]",
                        flush=True,
                    )

                    if args.warm:
                        print(f"Auditing {route} [{device}/warm] x{args.runs} ...", flush=True)
                        warm_samples: list[dict[str, Any]] = []
                        for _ in range(max(1, args.runs)):
                            ctx = br.new_context()
                            try:
                                # Prime HTTP cache in the isolated context
                                _run_cdp_single(
                                    br, ctx, url, device,
                                    cache_disabled=False,
                                    wait_ms=300,
                                    interact_selectors=[],
                                    throttle_mobile=False,
                                )
                                # Measure repeat visit with cache active
                                warm_samples.append(
                                    _run_cdp_single(
                                        br, ctx, url, device,
                                        cache_disabled=False,
                                        wait_ms=args.wait_ms,
                                        interact_selectors=args.interact,
                                        throttle_mobile=not args.no_throttle,
                                    )
                                )
                            finally:
                                br.dispose_context(ctx)
                        warm_agg = aggregate_runs(warm_samples, route, url, device, "warm", budget)
                        rows.append(warm_agg)
                        print(
                            f"  -> [warm] TTFB={warm_agg['ttfb_ms']}ms LCP={warm_agg['lcp_ms']}ms "
                            f"Total={warm_agg['initial_transfer_kb']}KB [{'PASS' if warm_agg['passed'] else 'FAIL'}]",
                            flush=True,
                        )

    comparison = None
    if args.compare:
        if not args.compare.is_file():
            print(f"ERROR: Baseline file not found: {args.compare}", file=sys.stderr)
            return 2
        comparison = compare_reports(args.compare, rows, max_regression_pct=args.max_regression_pct)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {
        "schema": "webturbo.report.v1",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "base_url": args.base_url,
        "engine": args.engine,
        "browser": Path(chrome).name if chrome else None,
        "runs": args.runs,
        "budgets": budget_cfg,
        "results": rows,
        "comparison": comparison,
    }

    json_path = out_dir / "perf-report.json"
    md_path = out_dir / "perf-report.md"
    html_path = out_dir / "perf-report.html"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(rows, comparison), encoding="utf-8")
    render_html_report.write_html_report(report, html_path)

    if comparison:
        diff_path = out_dir / "perf-diff.md"
        diff_path.write_text(render_diff_markdown(comparison), encoding="utf-8")
        print(f"[OK] Wrote PR regression diff -> {diff_path}")

    failed_budgets = [r for r in rows if not r.get("passed")]
    failed_regs = (comparison or {}).get("regression_failures") or []
    print(f"[OK] Wrote {json_path}, {md_path}, and {html_path} | budget_fails={len(failed_budgets)}/{len(rows)}, reg_fails={len(failed_regs)}")

    if args.no_fail:
        return 0
    return 1 if (failed_budgets or failed_regs) else 0


if __name__ == "__main__":
    raise SystemExit(main())
