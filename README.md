# WebTurbo

**Turbocharge Any Web Page — Zero-Dependency Speed Optimization & Core Web Vitals Skill for AI Coding Agents**  
*Make web pages load blazingly fast. Measure real LCP, INP, CLS, TTFB, TBT, and Cold/Warm cache budgets. Diff Before vs. After for PRs—using pure Python and your local Chrome or Edge browser.*

[![Zero Dependencies](https://img.shields.io/badge/Deps-0%20pip%20%7C%200%20npm-009E73.svg)](#why-webturbo)
[![OS: Linux | macOS | Windows](https://img.shields.io/badge/OS-Linux%20%7C%20macOS%20%7C%20Windows-0072B2.svg)](#cross-platform-compatibility)
[![Agent Skills Standard](https://img.shields.io/badge/Standard-agentskills.io-1B365D.svg)](#installation)
[![License: MIT](https://img.shields.io/badge/License-MIT-475569.svg)](LICENSE)

English | [简体中文](README_CN.md)

---

## Why WebTurbo?

Most web-performance prompts tell AI agents *what* Core Web Vitals are, but leave the agent guessing without a repeatable measurement harness—or force developers to install Node.js + Lighthouse + 350 MB Playwright browsers just to check a pull request.

**WebTurbo ships a 100% Python standard-library Chrome DevTools Protocol (CDP) engine alongside an `agentskills.io` optimization runbook.** It speaks directly to the Chrome, Edge, Chromium, or Brave already installed on **Windows, macOS, or Linux**:

- **Zero `pip install` & Zero `npm install`** in default `--engine cdp` mode (optional `--engine playwright` fallback supported).
- **Multi-Run Median Statistics (`--runs 3`)**: eliminates single-run lab noise so CI gates stay trustworthy.
- **Cold Cache + Warm Cache (`--warm`)**: proves whether `Cache-Control: immutable` / ETag headers actually cut repeat-visit transfer size.
- **Real Interactive INP (`--interact "#btn"`)**: dispatches real CDP mouse input and reads Chrome's Event Timing API instead of faking INP with TBT.
- **Built-In Before vs. After Diff (`--compare`)**: generates a PR-ready `perf-diff.md` and fails CI if a metric regresses beyond `--max-regression-pct`.
- **Zero-CDN Offline Interactive HTML Report (`perf-report.html`)**: Light/Dark theme visual dashboard showing scorecards, Before/After bars, LCP element spotlight, and Top Heavy Resources.

---

## Visual Preview (Generated Live by WebTurbo)

![WebTurbo Offline Interactive HTML Report — Light Mode](assets/demo_report_light.png)

![WebTurbo Offline Interactive HTML Report — Dark Mode](assets/demo_report_dark.png)

---

## Installation

### Option 1: One-Line Universal Agent Skills CLI (`agentskills.io`)

```bash
npx skills add nankingjing/webturbo
```

### Option 2: Cross-Platform Python Installer (Windows / macOS / Linux)

```bash
git clone https://github.com/nankingjing/webturbo.git
cd webturbo

# Zero pip packages required! Verify local browser & detected AI agents:
python scripts/doctor.py

# Auto-install into all detected agents (Antigravity, Claude Code, Codex, Cursor, Gemini CLI, OpenCode)
python scripts/install.py --agent auto

# Or install into a project-local folder:
python scripts/install.py --target ./.claude/skills
```

---

## 30-Second Quickstart

```bash
# 1. Capture multi-run baseline (Mobile 4x CPU / Slow 4G + Desktop, Cold + Warm cache + real INP)
python skills/webturbo/scripts/perf_audit.py \
  --base-url http://127.0.0.1:4173 \
  --routes / /dashboard \
  --runs 3 --warm \
  --interact "button#filter-btn" \
  --budget skills/webturbo/templates/perf-budget.json \
  --out perf-before

# 2. Apply targeted fixes guided by the bottleneck diagnosis, then re-measure & diff:
python skills/webturbo/scripts/perf_audit.py \
  --base-url http://127.0.0.1:4173 \
  --routes / /dashboard \
  --runs 3 --warm \
  --interact "button#filter-btn" \
  --budget skills/webturbo/templates/perf-budget.json \
  --compare perf-before/perf-report.json \
  --max-regression-pct 10 \
  --out perf-after

# 3. Open perf-after/perf-report.html in any browser (100% offline, zero CDN)
#    or paste perf-after/perf-diff.md directly into your GitHub PR!

# 4. Run the built-in live Chrome/Edge self-test suite:
python tests/run_all_tests.py
```

---

## Cross-Platform Compatibility

- **Windows 10/11**: Auto-detects Chrome & Microsoft Edge in `Program Files` / `LOCALAPPDATA`; safe UTF-8 console output (zero GBK/cp1252 crashes); copy-mode installer needs no symlink permissions.
- **macOS**: Auto-detects Chrome, Edge, Chromium, and Brave under `/Applications/*.app`.
- **Linux & Headless CI**: Auto-detects `google-chrome` / `chromium` / `microsoft-edge`, automatically enables `--no-sandbox --disable-dev-shm-usage`, and bypasses system proxies for `127.0.0.1` CDP sockets.
- **Agent Ecosystems**: Follows [`agentskills.io`](https://agentskills.io) — works natively in Antigravity, Claude Code, Cursor, OpenAI Codex, Gemini CLI, and OpenCode.

---

## License

Released under the [MIT License](LICENSE).
