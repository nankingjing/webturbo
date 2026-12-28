---
name: webturbo
description: >-
  Measurement-first web performance optimization and CI regression gate for
  websites, SPAs, and data dashboards across Windows, macOS, and Linux.
  Establishes multi-run Core Web Vitals baselines (TTFB, FCP, LCP, CLS, TBT,
  and real interactive INP) plus Cold/Warm cache transfer budgets using a
  zero-dependency pure-Python Chrome/Edge CDP driver, prioritizes the highest-
  leverage bottleneck fixes, and generates Before/After PR diffs and offline
  HTML reports. Use when a page loads slowly, stutters on interaction, fails
  Core Web Vitals, or needs automated CI performance budgets.
license: MIT
---

# WebTurbo — Measurement-First Web Performance Skill (`webturbo`)

Turn "this page feels slow" into a **reproducible, zero-fluff engineering loop**:
**Measure Multi-Run Baseline → Enforce Hard Budgets → Fix Highest-Leverage Bottleneck → Re-Measure & Diff → Gate in CI.**

> **Non-Negotiable Engineering Invariants:**
> 1. **Never optimize blind**: Capture a multi-run (`--runs 3`) median baseline before touching code.
> 2. **Never fake INP with TBT**: Only claim INP compliance after measuring real interactions (`--interact` Event Timing or RUM p75).
> 3. **Never sacrifice correctness, accessibility, or security**: Keep CSP, auth, data accuracy, design tokens, and visual layout intact.
> 4. **Mobile throttled first**: Low/mid-tier mobile (`4x CPU + Slow 4G`) exposes real bottlenecks hidden on developer laptops.

---

## Reference Performance Budgets

Tighten route budgets progressively from **Good** toward **Stretch** inside `templates/perf-budget.json`:

| Metric | Good Baseline | Stretch Target | Primary Lever |
|---|---:|---:|---|
| **TTFB** | `<= 800 ms` mobile / `500 ms` desktop | `<= 200 ms` | Edge/CDN caching, streaming SSR, eliminate serial DB queries |
| **FCP** | `<= 1.8 s` mobile / `1.2 s` desktop | `<= 0.8 s` | Inline critical CSS (`<= 14 KB`), defer non-critical CSS/JS |
| **LCP** | `<= 2.5 s` | `<= 1.2 s` mobile / `0.8 s` desktop | `fetchpriority="high"`, never lazy-load LCP hero, AVIF/WebP + `srcset` |
| **INP** | `<= 200 ms` | `<= 100 ms` | Break tasks `> 50 ms` via `scheduler.yield()`, Web Workers, list virtualization |
| **CLS** | `<= 0.10` | `<= 0.02` | Explicit `width`/`height`/`aspect-ratio`, font `size-adjust`, reserve async slots |
| **TBT (Mobile)** | `<= 200 ms` | `<= 100 ms` | Code-split routes, eliminate heavy synchronous boot JS |
| **Initial JS (gzip/br)** | `<= 200 KB` | `<= 150 KB` | Route-level `lazy()`, tree-shaking, kill barrel imports & dup deps |
| **Initial CSS (gzip/br)** | `<= 60 KB` | `<= 40 KB` | Purge unused styles, split per route |
| **Initial Transfer** | `<= 800 KB` | `<= 400–500 KB` | Cold empty-cache transfer excluding lazy resources |
| **Requests / DOM** | `<= 60 reqs` / `<= 2000 nodes` | `<= 35 reqs` / `<= 1500 nodes` | Sprite/inline SVG, virtualize large tables/lists |

---

## Step 1: Capture Multi-Run Baseline (Zero Dependencies)

Run `scripts/perf_audit.py` directly against your local Chrome, Edge, Chromium, or Brave browser (**works identically on Windows, macOS, and Linux with zero `pip install` or `npm` required**):

```bash
python scripts/perf_audit.py \
  --base-url http://127.0.0.1:4173 \
  --routes / /dashboard \
  --runs 3 \
  --warm \
  --interact "button#filter-btn" \
  --budget templates/perf-budget.json \
  --out perf-before
```

Outputs in `perf-before/`:
- `perf-report.json` — structured median metrics, min/max spread, LCP element, long tasks, top resources
- `perf-report.md` — concise Markdown summary table
- `perf-report.html` — zero-CDN offline interactive visual dashboard

*(Pass `--engine playwright` only if you specifically prefer Playwright; `--chrome <path>` or `WEBTURBO_BROWSER` overrides auto-detection.)*

---

## Step 2: Attack the Largest Measured Bottleneck First

Rank fixes by **User Impact × Measured Bottleneck Share**, applying one logical change group at a time:

| Measured Bottleneck | Highest-Leverage Actions (in Order) |
|---|---|
| **High TTFB** | CDN/edge caching, stale-while-revalidate, streaming SSR, parallelize server queries, HTTP/2+ or HTTP/3, Early Hints 103 |
| **High LCP (Hero Image)** | Identify `lcp_element`; remove `loading="lazy"`; add `fetchpriority="high"`; serve AVIF/WebP + responsive `srcset`; preload hero URL; never wait for JS hydration to mount the hero |
| **High LCP (Text/Heading)** | Inline critical CSS, load remaining CSS asynchronously, `defer`/`type="module"` scripts, subset & preload critical WOFF2 font |
| **High CLS** | Explicit `width`/`height` or `aspect-ratio` on images/embeds; font fallback metrics (`size-adjust`, `ascent-override`); pre-sized skeletons for async banners/cards |
| **High INP / TBT** | Chunk tasks `> 50 ms` with `scheduler.yield()` (fallback `setTimeout`); move heavy JSON/CSV parsing & sorting to Web Workers; virtualize tables/lists; `startTransition`/`useDeferredValue` |
| **Bloated Initial JS/CSS** | Route-level dynamic `import()`; lazy-load charts/editors/modals; eliminate barrel imports & duplicate dependencies; purge unused CSS |
| **Slow Data Dashboards** | Cursor pagination on server; return display fields only; Brotli/Gzip or NDJSON streaming; `IntersectionObserver` lazy charts; `content-visibility: auto` for folded sections |

Consult [references/optimization-playbook.md](references/optimization-playbook.md) for deep React/Vite, caching, font/image, CSP, and dashboard checklists plus common gotchas.

---

## Step 3: Re-Measure, Generate PR Regression Diff & Enforce CI Gate

Re-run with the **exact same routes, devices, interactions, and budget**, passing `--compare` to compute exact Before vs. After deltas:

```bash
python scripts/perf_audit.py \
  --base-url http://127.0.0.1:4173 \
  --routes / /dashboard \
  --runs 3 \
  --warm \
  --interact "button#filter-btn" \
  --budget templates/perf-budget.json \
  --compare perf-before/perf-report.json \
  --max-regression-pct 10 \
  --out perf-after
```

This generates:
- `perf-after/perf-diff.md` — ready to paste directly into a GitHub Pull Request comment
- `perf-after/perf-report.html` — interactive Before vs. After comparison bars + resource breakdown
- Non-zero exit code (`1`) whenever a budget fails or a metric regresses beyond `--max-regression-pct`.

---

## Step 4: Verification & Delivery Checklist

Always deliver to the user:
1. **Before vs. After Table** (Mobile & Desktop, Cold & Warm separated) from `perf-diff.md`
2. **Evidence-Backed Bottleneck Diagnosis** (exact `lcp_element`, top heavy resources, long tasks)
3. **Prioritized Change Log** (file, mechanism, measured delta)
4. **Regression & Safety Confirmation** (build/tests pass, CSP & visual layout intact, explicit boundaries such as field RUM p75 still needed for production INP)
