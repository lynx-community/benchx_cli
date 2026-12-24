# benchx_cli

Standalone CLI benchmark runner for [Lynx](https://github.com/lynx-family/lynx) bundles with Perfetto tracing and [CodSpeed](https://codspeed.io/) (simulation & walltime) instrumentation.

`benchx_cli` follows a downstream [Habitat (`hab`)](https://github.com/lynx-family/habitat) integration model:
- Pins upstream `https://github.com/lynx-family/lynx.git` by commit SHA in `dependencies/DEPS` (synced into ignored `lynx/` via `tools/hab`).
- Maintains minimal, topic-scoped engine adaptations in `patches/` (`patches/lynx/`, `patches/buildroot/`, `patches/quickjs/`) managed via `patches/config.json`, `tools/patches/apply_all_patches.py`, and `tools/patches/export_all_patches.py`.
- Keeps `benchx_cli`'s own C++ CLI sources, GN targets, third-party build configs, and automation scripts cleanly isolated in this repository (`cli/benchx/`, `third_party/`, `tools/`).
- Automatically rolls upstream `lynx-family/lynx` commits via Renovate (`renovate.json` + `.github/scripts/renovate-sync-lynx.cjs`), gated by `Benchx CLI Publish` CI, and publishes daily `benchx_cli-YYYYMMDD` releases (`.github/workflows/daily_release.yml`) whenever `develop` has new commits.

## Directory Layout

- `cli/benchx/`: `benchx_cli` C++ entry point, dummy embedder platform/VSync/resource-loader implementations, and CodSpeed simulation + walltime instrumentation.
- `third_party/`: GN build files for `benchx_cli`-only dependencies (`argparse`, `codspeed-instrument-hooks`, `mimalloc`).
- `dependencies/DEPS` & `.habitat`: Habitat manifest pinning `lynx-family/lynx` and `benchx_cli` third-party libraries.
- `patches/`: Ordered `.patches` series applied onto `lynx`, `lynx/build`, and `lynx/third_party/quickjs/src` on top of `refs/patches/upstream-head`.
- `tools/`: Habitat bootstrap (`hab`, `hab.ps1`), environment setup (`envsetup.sh`), dependency + patch sync (`prepare_build_env.py`), GN/Ninja build driver (`build.py`), CI runner (`ci.sh`), and patch utilities (`tools/patches/`).
- `renovate.json` & `.github/scripts/renovate-sync-lynx.cjs`: Renovate rules and sparse 3-way patch refresh hook for rolling `LYNX_COMMIT`.

## Quick Start

```bash
# 1. Sync pinned Lynx + benchx_cli dependencies via Habitat, mount //benchx_cli, and apply patches
python3 tools/prepare_build_env.py

# 2. Build out/Default/benchx_cli (release + symbols + Perfetto + QuickJS + mimalloc)
source tools/envsetup.sh
python3 tools/build.py

# 3. Run a Lynx bundle and record a Perfetto trace
./out/Default/benchx_cli -o trace.ptrace run path/to/app.lynx.bundle --wait 1000
```

## Patch Maintenance Workflow

Each patched dependency checkout records its clean upstream commit at `refs/patches/upstream-head` before `git am` imports `.patches`:

```bash
# Re-apply all patches idempotently without re-syncing dependencies
python3 tools/prepare_build_env.py --patches-only

# Edit code or amend/add commits inside lynx/ (or lynx/build/, lynx/third_party/quickjs/src/),
# then export back to patches/:
python3 tools/patches/export_all_patches.py

# Verify committed patches in patches/ match commits in synced checkouts
python3 tools/patches/export_all_patches.py --dry-run
```

## Local Verification

```bash
# Run config/hygiene unit tests, patch check, release build, and Perfetto trace verification
bash tools/ci.sh
```

## License

Apache-2.0. See [LICENSE](./LICENSE).
