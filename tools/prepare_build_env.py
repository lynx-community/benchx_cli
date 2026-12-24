#!/usr/bin/env python3
# Copyright 2026 The Lynx Authors. All rights reserved.
# Licensed under the Apache License Version 2.0 that can be found in the
# LICENSE file in the root directory of this source tree.
"""Sync pinned Lynx + benchx_cli dependencies via Habitat, mount //benchx_cli, and apply patches."""

import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools/patches"))
from abort_am_sessions import REPOS_TO_CHECK, abort_am_sessions

HABITAT_SYNC_ATTEMPTS = 3
HABITAT_RETRY_BASE_DELAY_SECONDS = 5


def ensure_git_exclude(repo_dir: Path, pattern: str) -> None:
    git_dir_out = subprocess.check_output(
        ["git", "-C", str(repo_dir), "rev-parse", "--git-dir"], text=True
    ).strip()
    git_dir = Path(git_dir_out)
    if not git_dir.is_absolute():
        git_dir = (repo_dir / git_dir).resolve()
    exclude_file = git_dir / "info/exclude"
    exclude_file.parent.mkdir(parents=True, exist_ok=True)
    existing = exclude_file.read_text(encoding="utf-8") if exclude_file.is_file() else ""
    lines = existing.splitlines()
    if pattern not in lines:
        with exclude_file.open("a", encoding="utf-8") as f:
            if existing and not existing.endswith("\n"):
                f.write("\n")
            f.write(f"{pattern}\n")


def mount_downstream_into_lynx(lynx_dir: Path) -> None:
    mount_link = lynx_dir / "benchx_cli"
    if mount_link.is_symlink():
        if os.readlink(mount_link) != "..":
            mount_link.unlink()
            mount_link.symlink_to("..")
    elif mount_link.exists():
        raise RuntimeError(f"Expected {mount_link} to be a symlink, found existing path")
    else:
        mount_link.symlink_to("..")
    ensure_git_exclude(lynx_dir, "/benchx_cli")


def run(cmd: list[str], cwd: Path, env: dict[str, str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, env=env, check=True)


def run_hab_sync(cmd: list[str], cwd: Path, env: dict[str, str]) -> None:
    for attempt in range(1, HABITAT_SYNC_ATTEMPTS + 1):
        try:
            run(cmd, cwd, env)
            return
        except subprocess.CalledProcessError:
            if attempt >= HABITAT_SYNC_ATTEMPTS:
                raise
            delay = HABITAT_RETRY_BASE_DELAY_SECONDS * (2 ** (attempt - 1))
            print(
                f"hab sync failed (attempt {attempt}/{HABITAT_SYNC_ATTEMPTS}); retrying in {delay}s...",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(delay)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clean", action="store_true", help="Remove lynx/ before syncing")
    parser.add_argument(
        "--patches-only",
        action="store_true",
        help="Skip Habitat sync; reset to upstream-head, mount //benchx_cli, and re-apply patches",
    )
    parser.add_argument(
        "-3",
        "--3way",
        action="store_true",
        dest="threeway",
        help="Use 3-way merge when applying patches",
    )
    args = parser.parse_args()

    lynx_dir = REPO_ROOT / "lynx"
    is_windows = platform.system().lower() == "windows"
    hab_cmd = (
        [
            "powershell.exe",
            "-ExecutionPolicy",
            "Bypass",
            "-NoProfile",
            "-NonInteractive",
            "-File",
            str(REPO_ROOT / "tools/hab.ps1"),
        ]
        if is_windows
        else [str(REPO_ROOT / "tools/hab")]
    )

    env = os.environ.copy()
    env["GIT_LFS_SKIP_SMUDGE"] = "1"
    py_deps_dir = str(lynx_dir / "third_party/py_deps")
    existing_py = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{py_deps_dir}{os.pathsep}{existing_py}" if existing_py else py_deps_dir
    )
    for key in ("no_proxy", "NO_PROXY"):
        if key in env:
            cleaned = [
                x.strip()
                for x in env[key].split(",")
                if x.strip() and ":" not in x and "/" not in x
            ]
            env[key] = ",".join(cleaned)

    if args.clean and lynx_dir.exists():
        shutil.rmtree(lynx_dir)

    abort_am_sessions(reset_upstream=True)

    if not args.patches_only:
        for rel in REPOS_TO_CHECK:
            repo_dir = REPO_ROOT / rel
            if (repo_dir / ".git").exists():
                subprocess.run(
                    ["git", "-C", str(repo_dir), "update-ref", "-d", "refs/patches/upstream-head"],
                    check=False,
                )
        run_hab_sync([*hab_cmd, "sync", ".", "-f", "--no-history"], REPO_ROOT, env)

    if not lynx_dir.is_dir():
        raise RuntimeError(f"Lynx checkout not found at {lynx_dir}; run without --patches-only first")

    mount_downstream_into_lynx(lynx_dir)

    apply_cmd = [
        sys.executable,
        str(REPO_ROOT / "tools/patches/apply_all_patches.py"),
        str(REPO_ROOT / "patches/config.json"),
    ]
    if args.threeway:
        apply_cmd.append("--3way")
    run(apply_cmd, REPO_ROOT, env)

    print("\nEnvironment ready! Next step:")
    print("  python3 tools/build.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
