# benchx_cli Development Guide

## Repository Architecture

- `.habitat` & `dependencies/DEPS`: [Habitat (`hab`)](https://github.com/lynx-family/habitat) manifest pinning `https://github.com/lynx-family/lynx.git` (`lynx/`) plus `benchx_cli`'s third-party C/C++ dependencies (`argparse`, `codspeed-instrument-hooks`, `mimalloc`).
- `cli/benchx/` & `third_party/`: Downstream C++ benchmark runner and GN targets mounted into `lynx/benchx_cli -> ..` by `tools/prepare_build_env.py`.
- `patches/config.json`, `patches/lynx/`, `patches/buildroot/`, `patches/quickjs/`: Ordered `.patches` series applied on top of `refs/patches/upstream-head` via `git am`.
- `renovate.json`, `.github/scripts/renovate-sync-lynx.cjs`, & `tools/renovate_sync_lynx.py`: Renovate configuration and sparse blobless 3-way patch refresh helper for rolling upstream `lynx-family/lynx`.
- `tools/`: `hab`, `hab.ps1`, `envsetup.sh`, `prepare_build_env.py`, `build.py`, `gen_lynx_core_headers.py`, `ci.sh`, and `tools/patches/*`.

## Rules for Downstream vs Patch Changes

1. Keep `benchx_cli`-specific C++ code, headers, GN targets, and scripts in `cli/benchx/`, `third_party/`, or `tools/`, never inside `patches/`.
2. Keep `patches/` minimal and topic-scoped. Whenever modifying files inside `lynx/`, `lynx/build/`, or `lynx/third_party/quickjs/src/`, commit onto the corresponding patch commit, run `python3 tools/patches/export_all_patches.py`, and verify with `python3 tools/patches/export_all_patches.py --dry-run`.
3. Never commit synced directories (`lynx/`, `third_party/*/src`, `third_party/mimalloc/mimalloc`, `third_party/codspeed-instrument-hooks/instrument-hooks`) or build artifacts (`out/`, `dist/`).
4. `benchx_cli` is a public open-source repository: never introduce internal URLs, internal package/tool names, private registries, tokens, or internal email addresses in code, configs, commit messages, or patch headers.
