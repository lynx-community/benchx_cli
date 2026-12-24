#!/usr/bin/env python3
# Copyright 2026 The Lynx Authors. All rights reserved.
# Licensed under the Apache License Version 2.0 that can be found in the
# LICENSE file in the root directory of this source tree.
"""Git patch import/export helpers modeled after Lynxtron & Electron."""

import io
import os
import posixpath
import re
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.append(SCRIPT_DIR)

from patches import PATCH_FILENAME_PREFIX, is_patch_location_line

UPSTREAM_HEAD = "refs/patches/upstream-head"


def has_ref(repo: str, ref: str) -> bool:
    return (
        subprocess.run(
            ["git", "-C", repo, "rev-parse", "--verify", "--quiet", ref],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode
        == 0
    )


def get_commit_for_ref(repo: str, ref: str) -> str:
    return (
        subprocess.check_output(["git", "-C", repo, "rev-parse", "--verify", ref])
        .decode("utf-8")
        .strip()
    )


def get_commit_count(repo: str, commit_range: str) -> int:
    return int(
        subprocess.check_output(["git", "-C", repo, "rev-list", "--count", commit_range])
        .decode("utf-8")
        .strip()
    )


def update_ref(repo: str, ref: str, newvalue: str) -> None:
    subprocess.check_call(["git", "-C", repo, "update-ref", ref, newvalue])


def abort_am_if_needed(repo: str) -> None:
    if not os.path.isdir(os.path.join(repo, ".git")) and not os.path.isfile(os.path.join(repo, ".git")):
        return
    res = subprocess.run(["git", "-C", repo, "status"], capture_output=True, text=True)
    if "git am --abort" in (res.stdout + res.stderr):
        subprocess.run(["git", "-C", repo, "am", "--abort"], check=False)


def reset_to_upstream(repo: str, ref: str = UPSTREAM_HEAD) -> bool:
    """Reset |repo| back to |refs/patches/upstream-head| if present."""
    abort_am_if_needed(repo)
    if not has_ref(repo, ref):
        return False
    upstream = get_commit_for_ref(repo, ref)
    head = get_commit_for_ref(repo, "HEAD")
    if head != upstream:
        subprocess.check_call(["git", "-C", repo, "reset", "--hard", upstream])
    return True


def am(
    repo: str,
    patch_data: str,
    threeway: bool = False,
    directory: str | None = None,
    exclude: list[str] | None = None,
    committer_name: str | None = None,
    committer_email: str | None = None,
    keep_cr: bool = True,
) -> None:
    if not patch_data.strip():
        return
    args = ["--keep-non-patch"]
    if threeway:
        args += ["--3way"]
    if directory is not None:
        args += ["--directory", directory]
    if exclude is not None:
        for path_pattern in exclude:
            args += ["--exclude", path_pattern]
    if keep_cr:
        args += ["--keep-cr"]

    root_args = ["-C", repo, "-c", "core.autocrlf=false", "-c", "core.eol=lf"]
    if committer_name is not None:
        root_args += ["-c", f"user.name={committer_name}"]
    if committer_email is not None:
        root_args += ["-c", f"user.email={committer_email}"]
    root_args += ["-c", "commit.gpgsign=false"]
    command = ["git"] + root_args + ["am"] + args
    with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
        proc.communicate(patch_data.encode("utf-8"))
        if proc.returncode != 0:
            raise RuntimeError(f"Command {command} returned {proc.returncode}")


def import_patches(repo: str, ref: str = UPSTREAM_HEAD, reset_existing: bool = True, **kwargs) -> None:
    """Record upstream HEAD (or reset to existing upstream HEAD) and apply patches."""
    if reset_existing and has_ref(repo, ref):
        reset_to_upstream(repo, ref=ref)
    update_ref(repo=repo, ref=ref, newvalue="HEAD")
    threeway = bool(kwargs.get("threeway", False))
    try:
        am(repo=repo, **kwargs)
    except RuntimeError:
        if threeway:
            raise
        # If plain context application failed (e.g. nearby upstream context lines shifted),
        # reset back to upstream-head and retry with 3-way merge.
        reset_to_upstream(repo, ref=ref)
        retry_kwargs = dict(kwargs)
        retry_kwargs["threeway"] = True
        am(repo=repo, **retry_kwargs)


def guess_base_commit(repo: str, ref: str = UPSTREAM_HEAD) -> tuple[str, int]:
    upstream_head = get_commit_for_ref(repo, ref)
    num_commits = get_commit_count(repo, f"{upstream_head}..")
    return upstream_head, num_commits


def format_patch(repo: str, since: str) -> str:
    args = [
        "git",
        "-C",
        repo,
        "-c",
        "core.autocrlf=false",
        "-c",
        "core.eol=lf",
        "format-patch",
        "--keep-subject",
        "--no-stat",
        "--stdout",
        "--no-signature",
        "--zero-commit",
        "--full-index",
        since,
    ]
    return subprocess.check_output(args).decode("utf-8")


def split_patches(patch_data: str) -> list[list[str]]:
    patches: list[list[str]] = []
    patch_start = re.compile(r"^From [0-9a-f]+ ")
    for line in patch_data.splitlines(True):
        if patch_start.match(line):
            patches.append([])
        patches[-1].append(line)
    return patches


def filter_patches(patches: list[list[str]], key: str | None) -> list[list[str]]:
    if key is None:
        return patches
    return [p for p in patches if any(key in line for line in p)]


def munge_subject_to_filename(subject: str) -> str:
    if subject.endswith(".patch"):
        subject = subject[:-6]
    return re.sub(r"[^A-Za-z0-9-]+", "_", subject).strip("_").lower() + ".patch"


def get_file_name(patch: list[str], index: int | None = None) -> str:
    for line in patch:
        if line.startswith(PATCH_FILENAME_PREFIX):
            return line[len(PATCH_FILENAME_PREFIX) :].rstrip("\r\n")
    for line in patch:
        if line.startswith("Subject: "):
            base = munge_subject_to_filename(line[len("Subject: ") :].strip())
            if index is not None and not re.match(r"^\d{4}-", base):
                return f"{index:04d}-{base}"
            return base
    raise ValueError("Patch has neither Patch-Filename nor Subject header")


def remove_patch_location(patch: list[str]):
    force_keep_next_line = False
    n = len(patch)
    for i, line in enumerate(patch):
        skip_line = is_patch_location_line(line)
        skip_next = i < n - 1 and is_patch_location_line(patch[i + 1])
        if not force_keep_next_line and (skip_line or (skip_next and len(line.rstrip()) == 0)):
            pass
        else:
            yield line
        force_keep_next_line = line.startswith("Subject: ")


def join_patch(patch: list[str]) -> str:
    return "".join(remove_patch_location(patch)).rstrip("\n") + "\n"


def export_patches(
    repo: str,
    out_dir: str,
    patch_range: str | None = None,
    ref: str = UPSTREAM_HEAD,
    dry_run: bool = False,
    grep: str | None = None,
) -> None:
    if not os.path.exists(repo):
        sys.stderr.write(f"Skipping patches in {repo} because it does not exist.\n")
        return
    if patch_range is None:
        patch_range, n_patches = guess_base_commit(repo, ref)
        sys.stderr.write(f"Exporting {n_patches} patches in {repo} since {patch_range[:10]}\n")
    patch_data = format_patch(repo, patch_range)
    patches = split_patches(patch_data)
    if grep:
        patches = filter_patches(patches, grep)

    os.makedirs(out_dir, exist_ok=True)

    if dry_run:
        bad_patches = []
        expected_names = []
        for idx, patch in enumerate(patches, 1):
            filename = get_file_name(patch, idx)
            expected_names.append(filename)
            filepath = posixpath.join(out_dir, filename)
            if not os.path.isfile(filepath):
                bad_patches.append(f"{filename} (missing)")
                continue
            with io.open(filepath, "rb") as inp:
                existing_patch = inp.read().decode("utf-8")
            if join_patch(patch) != existing_patch:
                bad_patches.append(filename)
        manifest_path = posixpath.join(out_dir, ".patches")
        if not os.path.isfile(manifest_path):
            bad_patches.append(".patches (missing)")
        else:
            manifest_names = [
                l.strip()
                for l in open(manifest_path, encoding="utf-8").read().splitlines()
                if l.strip() and not l.lstrip().startswith("#")
            ]
            if manifest_names != expected_names:
                bad_patches.append(f".patches ({manifest_names} != {expected_names})")
        if bad_patches:
            sys.stderr.write(
                f"Patches in {out_dir} not up to date: {len(bad_patches)} issue(s)\n-- "
                + "\n-- ".join(bad_patches)
                + "\n"
            )
            sys.exit(1)
        return

    for p in os.listdir(out_dir):
        if p.endswith(".patch"):
            os.remove(posixpath.join(out_dir, p))
    with io.open(posixpath.join(out_dir, ".patches"), "w", newline="\n", encoding="utf-8") as pl:
        for idx, patch in enumerate(patches, 1):
            filename = get_file_name(patch, idx)
            file_path = posixpath.join(out_dir, filename)
            formatted_patch = join_patch(patch)
            with io.open(file_path, "wb") as f:
                f.write(formatted_patch.encode("utf-8"))
            pl.write(filename + "\n")
