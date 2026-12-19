#!/usr/bin/env python3
"""Validate and apply the FreeHand fork overlay to the pinned upstream submodule."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
UPSTREAM = ROOT / "upstream"
REPLAY = ROOT / "fork-replay" / "apply.py"


def run(*args, cwd=ROOT, capture=False):
    result = subprocess.run(args, cwd=cwd, text=True, check=False,
                            stdout=subprocess.PIPE if capture else None,
                            stderr=subprocess.STDOUT if capture else None)
    if result.returncode:
        raise RuntimeError(result.stdout.strip() if capture else f"Command failed: {' '.join(args)}")
    return result.stdout.rstrip("\n") if capture else ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "apply", "upgrade", "restore"), nargs="?", default="upgrade")
    args = parser.parse_args()
    if not UPSTREAM.is_dir():
        raise RuntimeError("Initialize the submodule first: git submodule update --init")
    target = run("git", "rev-parse", "HEAD", cwd=UPSTREAM, capture=True)
    manifest = json.loads((ROOT / "fork-replay" / "fork-patches.json").read_text())
    if args.command == "restore":
        restore_overlay(manifest)
        print("Overlay removed; upstream working tree restored.")
        return

    current_changes = run("git", "status", "--porcelain", "--untracked-files=all", cwd=UPSTREAM, capture=True)
    if current_changes and args.command == "upgrade":
        if not overlay_is_applied(manifest):
            raise RuntimeError("Submodule changes do not exactly match the overlay; preserve or review them manually")
    elif current_changes and args.command == "apply":
        if overlay_is_applied(manifest):
            print("Overlay is already applied.")
            return
        raise RuntimeError("Submodule has local changes; preserve them before applying")

    if args.command == "upgrade":
        staged = run("git", "diff", "--cached", "--name-only", "--", "upstream", capture=True)
        if staged:
            raise RuntimeError("The upstream pin is already staged; commit or unstage it before upgrading")
        run("git", "fetch", "origin", "main", cwd=UPSTREAM)
        target = run("git", "rev-parse", "FETCH_HEAD", cwd=UPSTREAM, capture=True)
    # Validate in an isolated worktree; the active submodule is untouched on mismatch.
    with tempfile.TemporaryDirectory(prefix="freehand-overlay-") as temp:
        candidate = Path(temp) / "upstream"
        run("git", "worktree", "add", "--detach", str(candidate), target, cwd=UPSTREAM)
        try:
            run(sys.executable, str(REPLAY), str(candidate), "--check")
        finally:
            run("git", "worktree", "remove", "--force", str(candidate), cwd=UPSTREAM)

    if args.command == "check":
        print(f"Overlay matches {target[:12]}.")
        return
    if current_changes and args.command == "upgrade":
        restore_overlay(manifest)
    current_changes = run("git", "status", "--porcelain", "--untracked-files=all", cwd=UPSTREAM, capture=True)
    if current_changes:
        raise RuntimeError("Submodule has local changes; preserve them before applying or upgrading")
    run("git", "checkout", "--detach", target, cwd=UPSTREAM)
    run(sys.executable, str(REPLAY), str(UPSTREAM))
    print(f"Overlay applied to {target[:12]}.", flush=True)
    if args.command == "upgrade":
        run("uv", "run", "--project", str(UPSTREAM), "python", "-m", "freehand", "--version", cwd=UPSTREAM)
        pinned = run("git", "rev-parse", "HEAD:upstream", capture=True)
        if pinned != target:
            run("git", "add", "--", "upstream")
            run("git", "commit", "--only", "-m", f"Update FreeHand upstream to {target[:12]}", "--", "upstream")
        else:
            print("Upstream pin unchanged; no commit needed.")


def overlay_is_applied(manifest):
    """Return true only when every changed submodule file is the recorded overlay result."""
    changed = run("git", "status", "--porcelain", "--untracked-files=all", cwd=UPSTREAM, capture=True)
    paths = {line[3:] for line in changed.splitlines()}
    expected_paths = {entry["path"] for entry in manifest["files"]}
    if paths != expected_paths:
        return False
    with tempfile.TemporaryDirectory(prefix="freehand-overlay-") as temp:
        candidate = Path(temp) / "upstream"
        head = run("git", "rev-parse", "HEAD", cwd=UPSTREAM, capture=True)
        run("git", "worktree", "add", "--detach", str(candidate), head, cwd=UPSTREAM)
        try:
            run(sys.executable, str(REPLAY), str(candidate))
            return all((UPSTREAM / path).read_bytes() == (candidate / path).read_bytes()
                       for path in expected_paths)
        finally:
            run("git", "worktree", "remove", "--force", str(candidate), cwd=UPSTREAM)


def restore_overlay(manifest):
    if not overlay_is_applied(manifest):
        raise RuntimeError("Submodule changes do not exactly match the overlay; preserve or review them manually")
    paths = [entry["path"] for entry in manifest["files"]
             if entry["kind"] == "python" or entry.get("before") is not None]
    run("git", "restore", "--worktree", "--", *paths, cwd=UPSTREAM)
    for entry in manifest["files"]:
        if entry["kind"] == "file" and entry.get("before") is None:
            path = UPSTREAM / entry["path"]
            if path.exists():
                path.unlink()


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(1)
