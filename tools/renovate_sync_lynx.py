#!/usr/bin/env python3
# Copyright 2026 The Lynx Authors. All rights reserved.
# Licensed under the Apache License Version 2.0 that can be found in the
# LICENSE file in the root directory of this source tree.
"""Sparse blobless 3-way patch refresh helper for rolling upstream lynx-family/lynx."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools/patches"))
from lib import git as patch_git
from lib.patches import patch_from_dir

SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def collect_touched_paths(patch_dir: Path, extra: tuple[str, ...] = ()) -> list[str]:
    touched = set(extra)
    for p in sorted(patch_dir.glob("*.patch")):
        for m in re.finditer(
            r"(?m)^diff --git a/(\S+) b/(\S+)", p.read_text(encoding="utf-8")
        ):
            touched.add("/" + m.group(1))
            touched.add("/" + m.group(2))
    return sorted(touched)


def sparse_refresh_repo(
    work_tmp: Path,
    name: str,
    remote_url: str,
    base_sha: str,
    target_sha: str,
    patch_dir: Path,
    extra_paths: tuple[str, ...] = (),
) -> Path:
    checkout_dir = work_tmp / name
    checkout_dir.mkdir(parents=True, exist_ok=True)
    subprocess.check_call(["git", "-C", str(checkout_dir), "init", "-q"])
    subprocess.check_call(
        ["git", "-C", str(checkout_dir), "remote", "add", "origin", remote_url]
    )
    touched = collect_touched_paths(patch_dir, extra_paths)
    if not touched:
        return checkout_dir
    subprocess.check_call(
        ["git", "-C", str(checkout_dir), "sparse-checkout", "init", "--no-cone"]
    )
    subprocess.check_call(
        [
            "git",
            "-C",
            str(checkout_dir),
            "sparse-checkout",
            "set",
            "--no-cone",
            *touched,
        ]
    )
    subprocess.check_call(
        [
            "git",
            "-C",
            str(checkout_dir),
            "fetch",
            "-q",
            "--filter=blob:none",
            "--no-tags",
            "origin",
            base_sha,
            target_sha,
        ]
    )
    # Warm base blobs so 3-way merge has ancestor blobs locally.
    subprocess.check_call(["git", "-C", str(checkout_dir), "checkout", "-q", base_sha])
    subprocess.check_call(["git", "-C", str(checkout_dir), "checkout", "-q", target_sha])
    patch_git.import_patches(
        committer_email="scripts@benchx-cli",
        committer_name="benchx_cli Scripts",
        patch_data=patch_from_dir(str(patch_dir)),
        repo=str(checkout_dir),
        threeway=True,
    )
    patch_git.export_patches(repo=str(checkout_dir), out_dir=str(patch_dir), dry_run=False)
    patch_git.export_patches(repo=str(checkout_dir), out_dir=str(patch_dir), dry_run=True)
    return checkout_dir


def git_show_optional(checkout_dir: Path, spec: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(checkout_dir), "show", spec],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.stdout if proc.returncode == 0 else ""


def parse_buildroot_sha(checkout_dir: Path, commit_sha: str) -> str:
    rev_text = git_show_optional(checkout_dir, f"{commit_sha}:dependencies/revision.py")
    m = re.search(r'(?m)^BUILDROOT\s*=\s*["\']([0-9a-f]{40})["\']', rev_text)
    if m:
        return m.group(1)
    deps_text = git_show_optional(checkout_dir, f"{commit_sha}:dependencies/DEPS")
    m_deps = re.search(
        r"""['"]build['"]\s*:\s*\{[^}]*?['"]commit['"]\s*:\s*['"]([0-9a-f]{40})['"]""",
        deps_text,
        re.DOTALL,
    )
    return m_deps.group(1) if m_deps else ""


def parse_primjs_sha(checkout_dir: Path, commit_sha: str) -> str:
    rev_text = git_show_optional(checkout_dir, f"{commit_sha}:dependencies/revision.py")
    m = re.search(r'(?m)^PRIMJS\s*=\s*["\']([0-9a-f]{40})["\']', rev_text)
    if m:
        return m.group(1)
    deps_text = git_show_optional(checkout_dir, f"{commit_sha}:dependencies/DEPS")
    m_deps = re.search(
        r"""['"]third_party/quickjs/src['"]\s*:\s*\{[^}]*?['"]commit['"]\s*:\s*['"]([0-9a-f]{40})['"]""",
        deps_text,
        re.DOTALL,
    )
    return m_deps.group(1) if m_deps else ""


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: renovate_sync_lynx.py <current_digest> <new_digest>", file=sys.stderr)
        return 2
    old_sha, new_sha = argv
    if not SHA_RE.match(old_sha) or not SHA_RE.match(new_sha):
        print(
            f"Expected 40-char hex commit digests, got '{old_sha}' -> '{new_sha}'",
            file=sys.stderr,
        )
        return 2
    if old_sha == new_sha:
        print(f"Digests are identical ({new_sha}); skipping patch refresh.")
        return 0

    upstream_url = os.environ.get(
        "AUTOROLL_UPSTREAM_URL", "https://github.com/lynx-family/lynx.git"
    )
    buildroot_url = os.environ.get(
        "AUTOROLL_BUILDROOT_URL", "https://github.com/lynx-family/buildroot.git"
    )
    primjs_url = os.environ.get(
        "AUTOROLL_PRIMJS_URL", "https://github.com/lynx-family/primjs.git"
    )

    with tempfile.TemporaryDirectory(prefix="benchx-cli-renovate-sync-") as tmp:
        work_tmp = Path(tmp)
        stage_patches = work_tmp / "staged-patches"
        shutil.copytree(REPO_ROOT / "patches", stage_patches)

        lynx_dir = sparse_refresh_repo(
            work_tmp,
            "lynx",
            upstream_url,
            old_sha,
            new_sha,
            stage_patches / "lynx",
            ("/dependencies/DEPS", "/dependencies/revision.py"),
        )

        old_br = parse_buildroot_sha(lynx_dir, old_sha)
        new_br = parse_buildroot_sha(lynx_dir, new_sha)
        if old_br and new_br and old_br != new_br:
            sparse_refresh_repo(
                work_tmp,
                "buildroot",
                buildroot_url,
                old_br,
                new_br,
                stage_patches / "buildroot",
            )

        old_qjs = parse_primjs_sha(lynx_dir, old_sha)
        new_qjs = parse_primjs_sha(lynx_dir, new_sha)
        if old_qjs and new_qjs and old_qjs != new_qjs:
            sparse_refresh_repo(
                work_tmp,
                "primjs",
                primjs_url,
                old_qjs,
                new_qjs,
                stage_patches / "quickjs",
            )

        shutil.rmtree(REPO_ROOT / "patches")
        shutil.copytree(stage_patches, REPO_ROOT / "patches")

    print(f"Successfully 3-way refreshed patches/ for {old_sha[:12]}..{new_sha[:12]}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
