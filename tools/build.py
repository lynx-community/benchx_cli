#!/usr/bin/env python3
# Copyright 2026 The Lynx Authors. All rights reserved.
# Licensed under the Apache License Version 2.0 that can be found in the
# LICENSE file in the root directory of this source tree.
"""Configure and build benchx_cli against the synced Lynx source tree."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

from prepare_build_env import mount_downstream_into_lynx

REPO_ROOT = Path(__file__).resolve().parents[1]
LYNX_ROOT = REPO_ROOT / "lynx"


def default_use_sccache() -> bool:
    if os.environ.get("USE_SCCACHE") == "1" or os.environ.get("SCCACHE_GHA_ENABLED") == "true":
        return shutil.which("sccache") is not None
    return False


def gn_args(debug: bool, use_sccache: bool, extra_args: list[str]) -> list[str]:
    # Base args:
    # - is_debug=false builds release (GN defaults is_debug=true -> -O0 across TUs)
    # - symbol_level=1 preserves function symbols for CodSpeed/callgrind on Linux
    #   (where release otherwise defaults to symbol_level=0)
    # - enable_trace="perfetto" keeps lynx.performance trace slices enabled
    # - enable_frozen_mode=true routes concurrent/report tasks deterministically
    args = [
        f"is_debug={'true' if debug else 'false'}",
        "symbol_level=1",
        "enable_unittests=true",
        'enable_trace="perfetto"',
        'jsengine_type="quickjs"',
        "enable_frozen_mode=true",
    ]
    if use_sccache:
        args.append("use_sccache=true")
    if sys.platform == "darwin":
        args.append("use_flutter_cxx=false")
    args.extend(extra_args)
    return args


def ensure_root_out_symlink() -> None:
    lynx_out = LYNX_ROOT / "out"
    lynx_out.mkdir(parents=True, exist_ok=True)
    root_out = REPO_ROOT / "out"
    if root_out.is_symlink():
        if os.readlink(root_out) != "lynx/out":
            root_out.unlink()
            root_out.symlink_to("lynx/out")
    elif not root_out.exists():
        root_out.symlink_to("lynx/out")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=LYNX_ROOT / "out/Default")
    parser.add_argument("--debug", action="store_true", help="Build debug binary (is_debug=true)")
    parser.add_argument(
        "--sccache",
        action="store_true",
        default=default_use_sccache(),
        help="Enable sccache compiler wrapper when available",
    )
    parser.add_argument(
        "--gn-args",
        default="",
        help="Additional whitespace-separated GN args appended to defaults",
    )
    parser.add_argument("--gn-only", action="store_true", help="Run gn gen only")
    parser.add_argument("-j", "--jobs", type=int, help="Ninja parallelism")
    parser.add_argument(
        "targets",
        nargs="*",
        default=["benchx_cli:benchx_cli_all"],
    )
    args = parser.parse_args()

    if not LYNX_ROOT.is_dir():
        raise SystemExit(
            f"Lynx tree not found at {LYNX_ROOT}. Run python3 tools/prepare_build_env.py first."
        )

    mount_downstream_into_lynx(LYNX_ROOT)
    ensure_root_out_symlink()

    out_dir = args.out_dir.resolve()
    buildtools_dir = LYNX_ROOT / "buildtools"
    gn_bin = buildtools_dir / "gn/gn"
    ninja_bin = buildtools_dir / "ninja/ninja"
    node_bin = buildtools_dir / "node/bin"
    pnpm_bin = buildtools_dir / "corepack/pnpm"
    gperf_bin = buildtools_dir / "gperf/bin"
    llvm_bin = buildtools_dir / "llvm/bin"
    py_deps_dir = LYNX_ROOT / "third_party/py_deps"

    env = os.environ.copy()
    env.setdefault("LYNX_DIR", str(LYNX_ROOT))
    env.setdefault("LYNX_ROOT_DIR", str(LYNX_ROOT))
    env.setdefault("BUILDTOOLS_DIR", str(buildtools_dir))
    env.setdefault("COREPACK_HOME", str(buildtools_dir / "corepack"))
    path_entries = [
        str(p)
        for p in (pnpm_bin, node_bin, gn_bin.parent, ninja_bin.parent, gperf_bin, llvm_bin)
        if p.is_dir()
    ]
    if path_entries:
        env["PATH"] = os.pathsep.join(path_entries + [env.get("PATH", "")])
    if py_deps_dir.is_dir():
        existing_py = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = (
            f"{py_deps_dir}{os.pathsep}{existing_py}" if existing_py else str(py_deps_dir)
        )

    use_sccache = bool(args.sccache and shutil.which("sccache", path=env.get("PATH")))
    extra = [tok for tok in args.gn_args.split() if tok]
    args_str = " ".join(gn_args(args.debug, use_sccache, extra))
    print(f"GN Args: {args_str}", flush=True)

    subprocess.run(
        [
            str(gn_bin),
            "gen",
            str(out_dir),
            f"--root={LYNX_ROOT}",
            f"--args={args_str}",
            "--export-compile-commands",
        ],
        cwd=LYNX_ROOT,
        env=env,
        check=True,
    )
    if args.gn_only:
        return 0

    ninja_cmd = [str(ninja_bin), "-C", str(out_dir)]
    if args.jobs:
        ninja_cmd.extend(["-j", str(args.jobs)])
    ninja_cmd.extend(args.targets)
    print("+", " ".join(ninja_cmd), flush=True)
    subprocess.run(ninja_cmd, cwd=LYNX_ROOT, env=env, check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
