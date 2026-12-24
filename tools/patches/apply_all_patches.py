#!/usr/bin/env python3
# Copyright 2026 The Lynx Authors. All rights reserved.
# Licensed under the Apache License Version 2.0 that can be found in the
# LICENSE file in the root directory of this source tree.

import argparse
import json
import os
from pathlib import Path
import warnings

from lib import git
from lib.patches import patch_from_dir

REPO_ROOT = Path(__file__).resolve().parents[2]
THREEWAY = "BENCHX_CLI_USE_THREE_WAY_MERGE_FOR_PATCHES" in os.environ or (
    "ELECTRON_USE_THREE_WAY_MERGE_FOR_PATCHES" in os.environ
)
COLORED_GREEN_MSG = "\033[92m"
COLORED_PRINT_END = "\033[0m"


def apply_patches(target: dict, threeway: bool = False) -> None:
    repo = str(REPO_ROOT / target["repo"])
    if not os.path.exists(repo):
        warnings.warn(f"repo not found: {repo}")
        return
    patch_dir = str(REPO_ROOT / target["patch_dir"])
    rel_patch_dir = target["patch_dir"]
    directory = target.get("directory")
    print(f"{COLORED_GREEN_MSG}Applying patches from {rel_patch_dir} to {target['repo']}{COLORED_PRINT_END}")
    git.import_patches(
        committer_email="scripts@benchx-cli",
        committer_name="benchx_cli Scripts",
        patch_data=patch_from_dir(patch_dir),
        repo=repo,
        threeway=threeway or THREEWAY,
        directory=directory,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply benchx_cli downstream patches")
    parser.add_argument(
        "config",
        nargs="*",
        default=[str(REPO_ROOT / "patches/config.json")],
        help="Patch config JSON file(s)",
    )
    parser.add_argument("-3", "--3way", action="store_true", dest="threeway", help="Use 3-way merge")
    args = parser.parse_args()
    for cfg_path in args.config:
        with open(cfg_path, "r", encoding="utf-8") as f:
            for target in json.load(f):
                apply_patches(target, threeway=args.threeway)


if __name__ == "__main__":
    main()
