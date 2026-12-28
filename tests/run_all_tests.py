#!/usr/bin/env python3
"""Comprehensive zero-dependency cross-OS test suite for WebTurbo
(Windows, macOS, and Linux).

Verifies:
  1. Syntax compilation (`py_compile`) across all Python modules
  2. Zero-leak open-source hygiene scanner (`scripts/leak_audit.py`)
  3. Cross-OS browser discovery paths (`win32`, `darwin`, `linux`) & URL route joining
  4. Live local Before-vs-After HTTP benchmark via zero-dep Chrome/Edge CDP:
     - Multi-run median aggregation (`--runs 2`)
     - Cold + Warm HTTP cache audit (`--warm`)
     - Real Event Timing / INP interactive click probe (`--interact "#action-btn"`)
     - Before/After regression diff (`--compare`) + PR `perf-diff.md` + `perf-report.html`
  5. Cross-platform `scripts/install.py` copy install & clean uninstall
"""

from __future__ import annotations

import http.server
import json
import os
import py_compile
import socketserver
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_SCRIPTS = REPO_ROOT / "skills" / "webturbo" / "scripts"
ROOT_SCRIPTS = REPO_ROOT / "scripts"

for p in (SKILL_SCRIPTS, ROOT_SCRIPTS):
    sys.path.insert(0, str(p))

import cdp_driver  # noqa: E402
import leak_audit  # noqa: E402
import perf_audit  # noqa: E402


SLOW_JS = (
    "// Intentional heavy blocking script (~260 KB comment padding + 140 ms main-thread block)\n"
    + ("/* " + "X" * 1000 + " */\n") * 250
    + "const t0 = performance.now(); while (performance.now() - t0 < 140) {}\n"
    + "document.addEventListener('DOMContentLoaded', () => {\n"
    + "  const b = document.getElementById('banner');\n"
    + "  setTimeout(() => { b.style.height = '180px'; b.textContent = 'Late Unreserved Banner!'; }, 120);\n"
    + "  document.getElementById('action-btn').addEventListener('click', () => {\n"
    + "    const s = performance.now(); while (performance.now() - s < 160) {}\n"
    + "    document.getElementById('status').textContent = 'Filtered (slow)';\n"
    + "  });\n"
    + "});\n"
).encode("utf-8")

FAST_JS = (
    "document.getElementById('action-btn').addEventListener('click', () => {\n"
    "  document.getElementById('status').textContent = 'Filtered (fast)';\n"
    "});\n"
).encode("utf-8")

SLOW_HTML = b"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Before Optimization</title>
<script src="/slow.js"></script></head>
<body style="font-family:sans-serif;margin:24px">
<div id="banner" style="height:0;overflow:hidden;background:#fdece8"></div>
<h1 id="hero">Analytics Dashboard (Before)</h1>
<p>Unoptimized page with 250KB blocking JS, unreserved banner CLS, and slow click handler.</p>
<button id="action-btn" style="padding:12px 20px;font-size:16px">Apply Filter</button>
<div id="status">Idle</div>
</body></html>"""

FAST_HTML = b"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>After Optimization</title>
<style>body{font-family:sans-serif;margin:24px}.banner{height:48px;background:#e6f7f1;padding:12px}</style>
</head><body>
<div class="banner">Reserved Banner Slot (0 CLS)</div>
<h1 id="hero">Analytics Dashboard (After)</h1>
<p>Optimized page with deferred 1KB JS, immutable cache headers, zero CLS, and instant INP.</p>
<button id="action-btn" style="padding:12px 20px;font-size:16px">Apply Filter</button>
<div id="status">Idle</div>
<script defer src="/fast.js"></script>
</body></html>"""


class DemoHandler(http.server.BaseHTTPRequestHandler):
    mode = "before"

    def log_message(self, format: str, *args) -> None:
        return

    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        if path == "/favicon.ico":
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path == "/slow.js":
            body, ctype, cache = SLOW_JS, "application/javascript", "no-store"
        elif path == "/fast.js":
            body, ctype, cache = FAST_JS, "application/javascript", "public, max-age=31536000, immutable"
        else:
            body = SLOW_HTML if self.mode == "before" else FAST_HTML
            ctype = "text/html; charset=utf-8"
            cache = "no-store" if self.mode == "before" else "public, max-age=60"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)


def run_all() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    failures: list[str] = []

    def ok(msg: str) -> None:
        print(f"  [PASS] {msg}")

    def fail(msg: str) -> None:
        print(f"  [FAIL] {msg}")
        failures.append(msg)

    print(f"=== WebTurbo Cross-OS Test Suite (host={sys.platform}, python={sys.version.split()[0]}) ===")

    with tempfile.TemporaryDirectory(prefix="webturbo_test_") as tmp:
        td = Path(tmp)

        # 1. py_compile all Python scripts
        py_files = sorted(p for p in REPO_ROOT.rglob("*.py") if "__pycache__" not in p.parts)
        for pyf in py_files:
            try:
                py_compile.compile(str(pyf), cfile=str(td / f"{pyf.stem}_{abs(hash(pyf))}.pyc"), doraise=True)
            except Exception as exc:
                fail(f"py_compile {pyf.name}: {exc}")
        ok(f"All {len(py_files)} Python scripts compile cleanly (zero third-party deps)")

        # 2. Zero-leak audit
        leaks = leak_audit.scan_repo(REPO_ROOT)
        if not leaks:
            ok("Zero-leak open-source hygiene scan PASS (0 findings)")
        else:
            fail(f"Zero-leak audit failed: {leaks[:5]}")

        # 3. URL joining & cross-OS browser discovery paths
        assert perf_audit.join_route("http://127.0.0.1:4173", "/") == "http://127.0.0.1:4173/"
        assert perf_audit.join_route("http://127.0.0.1:4173/", "/dashboard") == "http://127.0.0.1:4173/dashboard"
        assert perf_audit.join_route("http://127.0.0.1:4173", "?tab=2") == "http://127.0.0.1:4173/?tab=2"
        assert perf_audit.join_route("http://127.0.0.1:4173", "#sec") == "http://127.0.0.1:4173/#sec"
        for plat in ("win32", "darwin", "linux"):
            with mock.patch.object(sys, "platform", plat), mock.patch.object(cdp_driver.shutil, "which", return_value=None):
                cdp_driver.find_browser(None)
        ok("URL route joining & cross-OS browser discovery (win32/darwin/linux) PASS")

        # 4. Live Chrome/Edge CDP Before vs After benchmark (multi-run + warm cache + INP + diff + HTML)
        browser_bin = cdp_driver.find_browser()
        if browser_bin:
            httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), DemoHandler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            base_url = f"http://127.0.0.1:{port}"
            budget_file = REPO_ROOT / "skills" / "webturbo" / "templates" / "perf-budget.json"
            try:
                # 4a. Measure BEFORE (intentionally slow & bloated -> should FAIL budget)
                DemoHandler.mode = "before"
                before_dir = td / "perf-before"
                p_before = subprocess.run(
                    [
                        sys.executable, "-B", str(SKILL_SCRIPTS / "perf_audit.py"),
                        "--base-url", base_url, "--routes", "/",
                        "--device", "desktop", "--runs", "3", "--warm",
                        "--interact", "#action-btn", "--wait-ms", "300",
                        "--budget", str(budget_file), "--out", str(before_dir),
                    ],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                )
                b_json = json.loads((before_dir / "perf-report.json").read_text(encoding="utf-8"))
                b_cold = b_json["results"][0]
                if p_before.returncode == 1 and b_cold["js_transfer_kb"] >= 200 and b_cold["cls"] > 0:
                    ok(
                        f"Live CDP BEFORE audit caught violations as expected "
                        f"(JS={b_cold['js_transfer_kb']}KB, CLS={b_cold['cls']}, TBT={b_cold['tbt_ms']}ms, INP={b_cold['inp_ms']}ms)"
                    )
                else:
                    fail(f"BEFORE audit unexpected: rc={p_before.returncode}, cold={b_cold}")

                # 4b. Measure AFTER + --compare BEFORE (optimized -> should PASS with big improvements!)
                DemoHandler.mode = "after"
                after_dir = td / "perf-after"
                p_after = subprocess.run(
                    [
                        sys.executable, "-B", str(SKILL_SCRIPTS / "perf_audit.py"),
                        "--base-url", base_url, "--routes", "/",
                        "--device", "desktop", "--runs", "3", "--warm",
                        "--interact", "#action-btn", "--wait-ms", "300",
                        "--budget", str(budget_file),
                        "--compare", str(before_dir / "perf-report.json"),
                        "--max-regression-pct", "25",
                        "--out", str(after_dir),
                    ],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                )
                a_json = json.loads((after_dir / "perf-report.json").read_text(encoding="utf-8"))
                a_cold = a_json["results"][0]
                cmp_obj = a_json.get("comparison") or {}
                html_ok = (after_dir / "perf-report.html").is_file() and "Before vs. After" in (after_dir / "perf-report.html").read_text(encoding="utf-8")
                diff_ok = (after_dir / "perf-diff.md").is_file()
                if (
                    p_after.returncode == 0
                    and a_cold["passed"]
                    and a_cold["js_transfer_kb"] < b_cold["js_transfer_kb"]
                    and cmp_obj.get("improvements", 0) >= 3
                    and cmp_obj.get("regressions", 0) == 0
                    and html_ok
                    and diff_ok
                ):
                    ok(
                        f"Live CDP AFTER + --compare PASS "
                        f"(JS {b_cold['js_transfer_kb']}->{a_cold['js_transfer_kb']}KB, "
                        f"TBT {b_cold['tbt_ms']}->{a_cold['tbt_ms']}ms, "
                        f"INP {b_cold['inp_ms']}->{a_cold['inp_ms']}ms, "
                        f"improvements={cmp_obj['improvements']}, HTML+PR diff generated)"
                    )
                else:
                    fail(f"AFTER audit unexpected: rc={p_after.returncode} stderr={p_after.stderr} cold={a_cold} cmp={cmp_obj}")
            finally:
                httpd.shutdown()
                httpd.server_close()
        else:
            print("  [SKIP] No Chrome/Edge binary found; skipped live CDP benchmark")

        # 5. Cross-OS installer copy & uninstall test
        inst_dir = td / "skills_dst"
        p_in = subprocess.run(
            [sys.executable, "-B", str(ROOT_SCRIPTS / "install.py"), "--target", str(inst_dir), "--mode", "copy"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        installed = (inst_dir / "webturbo" / "SKILL.md").is_file()
        p_un = subprocess.run(
            [sys.executable, "-B", str(ROOT_SCRIPTS / "install.py"), "--target", str(inst_dir), "--uninstall"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        removed = not (inst_dir / "webturbo").exists()
        if p_in.returncode == 0 and installed and p_un.returncode == 0 and removed:
            ok("scripts/install.py copy install & clean uninstall PASS")
        else:
            fail(f"scripts/install.py failed: in={p_in.returncode} installed={installed} un={p_un.returncode}")

    if failures:
        print(f"\nTEST SUITE FAILED ({len(failures)} failure(s))")
        return 1
    print("\nALL WEBTURBO CROSS-OS TESTS PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_all())
