# Security & Privacy Policy

WebTurbo runs **100% locally** against your local browser over an ephemeral loopback (`127.0.0.1`) DevTools port inside an isolated temporary profile directory that is deleted immediately upon exit. Zero telemetry or page data is sent externally.

- **Report Privacy**: Generated `perf-report.json`, `perf-report.html`, and `perf-diff.md` files redact local browser paths and baseline directory paths to bare filenames so sharing reports in Pull Requests never leaks OS usernames or workspace directories.
- **Reporting Vulnerabilities**: Please report security issues privately via GitHub Security Advisories: https://github.com/nankingjing/webturbo/security/advisories/new
