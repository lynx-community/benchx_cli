#!/usr/bin/env python3
# Copyright 2026 The Lynx Authors. All rights reserved.
# Licensed under the Apache License Version 2.0 that can be found in the
# LICENSE file in the root directory of this source tree.

import argparse
import json
import os
from pathlib import Path

from lib import git

REPO_ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    parser = argparse.ArgumentParser(description="Export or verify all benchx_cli patch series")
    parser.add_argument(
        "config",
        nargs="*",
        default=[str(REPO_ROOT / "patches/config.json")],
        help="Patch config JSON file(s)",
    )
    parser.add_argument(
        "-n",
        "--dry-run",
        action="store_true",
        help="Verify that exported patches match committed patch files without writing",
    )
    args = parser.parse_args()
    for cfg_path in args.config:
        with open(cfg_path, "r", encoding="utf-8") as f:
            for target in json.load(f):
                repo = str(REPO_ROOT / target["repo"])
                out_dir = str(REPO_ROOT / target["patch_dir"])
                if os.path.exists(repo):
                    git.export_patches(repo=repo, out_dir=out_dir, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
