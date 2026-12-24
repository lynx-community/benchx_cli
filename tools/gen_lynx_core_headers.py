#!/usr/bin/env python3
# Copyright 2026 The Lynx Authors. All rights reserved.
# Licensed under the Apache License Version 2.0 that can be found in the
# LICENSE file in the root directory of this source tree.
"""Build lynx_core.js / lynx_core_dev.js and emit C byte-array headers."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def write_c_byte_array_header(js_path: Path, header_path: Path, symbol_name: str) -> None:
    data = js_path.read_bytes()
    if not data:
        raise RuntimeError(f"Generated JS bundle is empty: {js_path}")
    header_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"unsigned char {symbol_name}[] = {{"]
    for i in range(0, len(data), 12):
        chunk = ", ".join(f"0x{b:02x}" for b in data[i : i + 12])
        suffix = "," if i + 12 < len(data) else ""
        lines.append(f"  {chunk}{suffix}")
    lines.append("};")
    lines.append(f"unsigned int {symbol_name}_len = {len(data)};\n")
    tmp_header = header_path.with_suffix(header_path.suffix + ".tmp")
    tmp_header.write_text("\n".join(lines), encoding="utf-8")
    tmp_header.replace(header_path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lynx-root", type=Path, required=True, help="Path to synced lynx/ root")
    parser.add_argument("--out-dir", type=Path, required=True, help="Output directory for generated .h files")
    args = parser.parse_args()

    lynx_root = args.lynx_root.resolve()
    out_dir = args.out_dir.resolve()
    js_build_script = lynx_root / "tools/js_tools/build.py"
    if not js_build_script.is_file():
        raise FileNotFoundError(f"Missing JS build script: {js_build_script}")

    env = os.environ.copy()
    env.setdefault("COREPACK_HOME", str(lynx_root / "buildtools/corepack"))
    extra_paths = [
        lynx_root / "buildtools/corepack/pnpm",
        lynx_root / "buildtools/node/bin",
    ]
    prepend = [str(p) for p in extra_paths if p.is_dir()]
    if prepend:
        env["PATH"] = os.pathsep.join(prepend + [env.get("PATH", "")])
    py_deps_dir = lynx_root / "third_party/py_deps"
    if py_deps_dir.is_dir():
        existing_py = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = (
            f"{py_deps_dir}{os.pathsep}{existing_py}" if existing_py else str(py_deps_dir)
        )

    with tempfile.TemporaryDirectory(prefix="benchx-lynx-core-") as tmp:
        tmp_dir = Path(tmp)
        release_js = tmp_dir / "lynx_core.js"
        dev_js = tmp_dir / "lynx_core_dev.js"
        subprocess.run(
            [
                sys.executable,
                str(js_build_script),
                "--platform",
                "android",
                "--release_output",
                str(release_js),
                "--dev_output",
                str(dev_js),
            ],
            cwd=str(lynx_root),
            env=env,
            check=True,
        )
        if not release_js.is_file() or not dev_js.is_file():
            raise RuntimeError(
                f"{js_build_script} did not produce expected outputs ({release_js}, {dev_js})"
            )
        write_c_byte_array_header(release_js, out_dir / "lynx_core.h", "lynx_core_js")
        write_c_byte_array_header(dev_js, out_dir / "lynx_core_dev.h", "lynx_core_dev_js")

    return 0


if __name__ == "__main__":
    sys.exit(main())
