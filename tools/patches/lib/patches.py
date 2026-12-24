#!/usr/bin/env python3
# Copyright 2026 The Lynx Authors. All rights reserved.
# Licensed under the Apache License Version 2.0 that can be found in the
# LICENSE file in the root directory of this source tree.

import os

PATCH_DIR_PREFIX = "Patch-Dir: "
PATCH_FILENAME_PREFIX = "Patch-Filename: "
PATCH_LINE_PREFIXES = (PATCH_DIR_PREFIX, PATCH_FILENAME_PREFIX)


def is_patch_location_line(line: str) -> bool:
    return line.startswith(PATCH_LINE_PREFIXES)


def read_patch(patch_dir: str, patch_filename: str) -> str:
    """Read a patch from |patch_dir/filename| and annotate its commit body with
    Patch-Dir / Patch-Filename trailers so git-export-patches preserves names."""
    ret = []
    added_patch_location = False
    patch_path = os.path.join(patch_dir, patch_filename)
    with open(patch_path, "r", encoding="utf-8") as f:
        for line in f.readlines():
            line_has_correct_start = line.startswith("diff -") or line.startswith("---")
            if not added_patch_location and line_has_correct_start:
                ret.append(f"{PATCH_DIR_PREFIX}{patch_dir}\n")
                ret.append(f"{PATCH_FILENAME_PREFIX}{patch_filename}\n")
                added_patch_location = True
            ret.append(line)
    return "".join(ret)


def patch_from_dir(patch_dir: str) -> str:
    """Read a directory of patches listed in .patches for 'git am'."""
    manifest = os.path.join(patch_dir, ".patches")
    with open(manifest, encoding="utf-8") as file_in:
        patch_list = [
            line.strip()
            for line in file_in.readlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
    return "".join(read_patch(patch_dir, fname) for fname in patch_list)
