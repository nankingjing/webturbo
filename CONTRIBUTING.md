# Contributing to WebTurbo

1. Keep the default CDP driver **100% Python standard library** (zero mandatory `pip` or `npm` dependencies).
2. Ensure every change works cleanly across **Windows (PowerShell/CMD), macOS, and Linux** (`encoding="utf-8"`, `pathlib.Path`, zero POSIX-only shell assumptions).
3. Run `python -B scripts/leak_audit.py` and `python -B tests/run_all_tests.py` before opening a PR.
