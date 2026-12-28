#!/usr/bin/env python3
"""Zero-Leak Open-Source Hygiene Scanner for WebTurbo."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

GENERIC_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Hardcoded macOS user path", re.compile(r"/Users/[A-Za-z0-9._-]+/")),
    ("Hardcoded Linux home user path", re.compile(r"/home/[A-Za-z0-9._-]+/")),
    ("Hardcoded Windows user path", re.compile(r"[A-Za-z]:[\\/]Users[\\/][A-Za-z0-9._-]+[\\/]")),
    ("Private RFC1918 IPv4 address", re.compile(r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b")),
    ("OpenAI-style API key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b")),
    ("GitHub personal access token", re.compile(r"\b(?:(?:ghp|gho|ghu|ghs)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("AWS access key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("PEM private key block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
]

ALLOWLIST = (
    "/Users/<user>/",
    "/home/<user>/",
    "C:\\Users\\<user>\\",
    "C:/Users/<user>/",
)
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv", "dist", "build"}
SKIP_FILES = {"leak_audit.py", ".leak-blocklist.txt"}
TEXT_EXTS = {
    ".md", ".py", ".yml", ".yaml", ".json", ".toml", ".txt", ".html", ".css", ".js",
    ".sh", ".ps1", ".bat", ".ts", ".tsx", ".svg", ".xml", ".env", ".cfg", ".ini",
}


def scan_repo(root: Path = REPO_ROOT, blocklist: Path | None = None) -> list[str]:
    patterns = list(GENERIC_PATTERNS)
    if blocklist and blocklist.is_file():
        for raw in blocklist.read_text(encoding="utf-8", errors="ignore").splitlines():
            t = raw.strip()
            if t and not t.startswith("#"):
                patterns.append(("Custom blocklist term", re.compile(re.escape(t), re.I)))

    findings: list[str] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or any(part in SKIP_DIRS for part in p.parts) or p.name in SKIP_FILES:
            continue
        if p.suffix.lower() not in TEXT_EXTS and p.name not in ("LICENSE", ".gitignore"):
            continue
        rel = p.relative_to(root).as_posix()
        for lineno, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            sanitized = line
            for ok in ALLOWLIST:
                sanitized = sanitized.replace(ok, "<PLACEHOLDER>")
            for label, rx in patterns:
                for m in rx.finditer(sanitized):
                    findings.append(f"{rel}:{lineno} [{label}] -> {m.group(0)!r}")
    return findings


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="Scan repository for private path/IP/key leaks.")
    ap.add_argument("--root", type=Path, default=REPO_ROOT)
    ap.add_argument("--blocklist", type=Path, default=None)
    args = ap.parse_args(argv)
    findings = scan_repo(args.root, args.blocklist)
    if findings:
        print(f"[FAIL] Zero-leak audit caught {len(findings)} issue(s):")
        for f in findings:
            print(f"  - {f}")
        return 1
    print(f"[PASS] Zero-leak open-source hygiene audit clean (0 findings in {args.root}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
