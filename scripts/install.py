#!/usr/bin/env python3
"""Cross-platform universal installer for WebTurbo Agent Skill
(Windows, macOS, Linux — pure Python standard library).

Installs into Antigravity, Claude Code, Codex, Cursor, Gemini CLI, OpenCode,
or any custom `--target` skills directory. Defaults to `--mode copy` (Windows-safe).
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS_SRC = REPO_ROOT / "skills"


def agent_skill_dirs() -> dict[str, Path]:
    home = Path.home()
    codex_home = Path(os.environ.get("CODEX_HOME") or (home / ".codex")).expanduser()
    return {
        "antigravity": home / ".gemini" / "config" / "skills",
        "claude-code": home / ".claude" / "skills",
        "codex": codex_home / "skills",
        "cursor": home / ".cursor" / "skills",
        "gemini-cli": home / ".gemini" / "skills",
        "opencode": home / ".config" / "opencode" / "skills",
    }


def list_available_skills() -> list[Path]:
    return sorted(p for p in SKILLS_SRC.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())


def _ignore_junk(_src: str, names: list[str]) -> set[str]:
    return {n for n in names if n in ("__pycache__", ".DS_Store", "Thumbs.db", ".pytest_cache") or n.endswith(".pyc")}


def install_skill(src: Path, dst_root: Path, mode: str, dry_run: bool) -> str:
    dst = dst_root / src.name
    if dst.resolve() == src.resolve():
        raise ValueError(f"Destination matches source skill directory: {dst}")
    if dry_run:
        return f"[DRY-RUN] {mode}: {src.name} -> {dst}"
    dst_root.mkdir(parents=True, exist_ok=True)
    if dst.is_symlink() or dst.is_file():
        dst.unlink()
    elif dst.exists():
        shutil.rmtree(dst)
    if mode == "symlink":
        dst.symlink_to(src.resolve(), target_is_directory=True)
    else:
        shutil.copytree(src, dst, ignore=_ignore_junk)
    return f"[OK] Installed {src.name} -> {dst} ({mode})"


def uninstall_skill(name: str, dst_root: Path, dry_run: bool) -> str:
    dst = dst_root / name
    if not dst.exists() and not dst.is_symlink():
        return f"[SKIP] Not installed: {dst}"
    if dry_run:
        return f"[DRY-RUN] remove {dst}"
    if dst.is_symlink() or dst.is_file():
        dst.unlink()
    else:
        shutil.rmtree(dst)
    return f"[OK] Removed {dst}"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    dirs = agent_skill_dirs()
    ap = argparse.ArgumentParser(description="Install WebTurbo skill across Windows, macOS, and Linux agent ecosystems.")
    ap.add_argument("--agent", nargs="+", choices=sorted(list(dirs.keys()) + ["auto", "all"]), default=[])
    ap.add_argument("--target", type=Path, default=None, help="Explicit destination skills directory")
    ap.add_argument("--mode", choices=["copy", "symlink"], default="copy")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args(argv)

    available = list_available_skills()
    if args.list:
        print("Bundled WebTurbo skills:")
        for s in available:
            print(f"  - {s.name}")
        print("\nAgent skill directories on this machine:")
        for name, path in dirs.items():
            print(f"  - {name:12s} : {path}  ({'detected' if path.parent.exists() else 'not detected'})")
        return 0

    targets: list[Path] = []
    if args.target:
        targets.append(args.target.expanduser().resolve())
    for ag in args.agent:
        if ag == "all":
            targets.extend(dirs.values())
        elif ag == "auto":
            targets.extend(p for p in dirs.values() if p.parent.exists())
        else:
            targets.append(dirs[ag])

    unique_targets: list[Path] = []
    seen: set[Path] = set()
    for t in targets:
        if t not in seen:
            seen.add(t)
            unique_targets.append(t)

    if not unique_targets:
        print("No target specified. Pass `--agent auto`, `--agent claude-code cursor`, or `--target <dir>`.", file=sys.stderr)
        return 2

    for t in unique_targets:
        print(f"==> Target: {t}")
        for sk in available:
            print(" ", uninstall_skill(sk.name, t, args.dry_run) if args.uninstall else install_skill(sk, t, args.mode, args.dry_run))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
