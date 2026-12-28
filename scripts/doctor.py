#!/usr/bin/env python3
"""Cross-platform environment diagnostic for WebTurbo (Windows, macOS, Linux)."""

from __future__ import annotations

import importlib
import json
import platform
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "skills" / "webturbo" / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import cdp_driver  # noqa: E402
import install as installer  # noqa: E402


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    pw_ver = None
    try:
        pw = importlib.import_module("playwright")
        pw_ver = getattr(pw, "__version__", "installed")
    except Exception:
        pass

    browser = cdp_driver.find_browser()
    report = {
        "os": platform.platform(),
        "platform": sys.platform,
        "python": sys.version.split()[0],
        "zero_dep_cdp_ready": bool(browser),
        "detected_browser": browser,
        "optional_playwright": pw_ver,
        "detected_agents": {
            name: str(path)
            for name, path in installer.agent_skill_dirs().items()
            if path.parent.exists()
        },
    }

    if "--json" in sys.argv:
        print(json.dumps(report, indent=2))
        return 0

    print("=== WebTurbo Cross-Platform Doctor ===")
    print(f"OS / Python       : {report['os']} | Python {report['python']}")
    print(f"Detected browser  : {report['detected_browser'] or 'NONE (install Chrome/Edge or set WEBTURBO_BROWSER)'}")
    print(f"Zero-dep CDP mode : {'READY (0 pip packages needed)' if report['zero_dep_cdp_ready'] else 'MISSING BROWSER'}")
    print(f"Optional Playwright: {report['optional_playwright'] or 'not installed (not required)'}")
    print(f"Agent roots       : {list(report['detected_agents'].keys()) or '(none detected yet)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
