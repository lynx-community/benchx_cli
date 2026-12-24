#!/usr/bin/env python3
# Copyright 2026 The Lynx Authors. All rights reserved.
# Licensed under the Apache License Version 2.0 that can be found in the
# LICENSE file in the root directory of this source tree.

import argparse
from pathlib import Path

from lib import git

REPO_ROOT = Path(__file__).resolve().parents[2]
REPOS_TO_CHECK = [
    "lynx",
    "lynx/build",
    "lynx/third_party/quickjs/src",
]


def abort_am_sessions(reset_upstream: bool = False) -> None:
    for rel in REPOS_TO_CHECK:
        repo = REPO_ROOT / rel
        if not repo.is_dir():
            continue
        git.abort_am_if_needed(str(repo))
        if reset_upstream:
            if git.reset_to_upstream(str(repo)):
                print(f"Reset {rel} to {git.UPSTREAM_HEAD}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Abort incomplete git am sessions")
    parser.add_argument(
        "--reset-to-upstream",
        action="store_true",
        help="Also reset patched repos back to refs/patches/upstream-head",
    )
    args = parser.parse_args()
    abort_am_sessions(reset_upstream=args.reset_to_upstream)


if __name__ == "__main__":
    main()
