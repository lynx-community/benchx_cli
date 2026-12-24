#!/usr/bin/env bash
# Copyright 2026 The Lynx Authors. All rights reserved.
# Licensed under the Apache License Version 2.0 that can be found in the
# LICENSE file in the root directory of this source tree.
#
# Unified CI & local verification entrypoint for benchx_cli.
# Subcommands:
#   sync          Sync Lynx + benchx_cli dependencies via Habitat and apply patches
#   check-patches Verify committed patches match commits in synced repos
#   check-format  Verify C++ formatting across cli/benchx/
#   test-config   Run repository configuration & hygiene unit tests
#   build         Compile out/Default/benchx_cli
#   verify        Run benchx_cli against GalleryComplete.lynx.bundle and verify Perfetto trace
#   all           Run test-config + check-patches + build + verify

set -euo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_ROOT}"

step_sync() {
  if ! python3 tools/prepare_build_env.py; then
    echo "First sync attempt failed; cleaning partial checkout and retrying once..." >&2
    python3 tools/prepare_build_env.py --clean
  fi
}

step_check_patches() {
  python3 tools/patches/export_all_patches.py --dry-run
}

step_check_format() {
  local cf="${REPO_ROOT}/lynx/buildtools/llvm/bin/clang-format"
  if [[ ! -x "${cf}" ]]; then
    cf="$(command -v clang-format || true)"
  fi
  if [[ -z "${cf}" ]]; then
    echo "clang-format not found; run sync first." >&2
    return 1
  fi
  local files=()
  while IFS= read -r -d '' f; do
    files+=("${f}")
  done < <(find cli/benchx -type f \( -name '*.cc' -o -name '*.h' \) -print0 | sort -z)
  "${cf}" --dry-run --Werror "${files[@]}"
  echo "PASS: clang-format (${#files[@]} files)"
}

step_test_config() {
  python3 -m unittest discover -s tests -v
}

step_build() {
  # shellcheck disable=SC1091
  source tools/envsetup.sh
  python3 tools/build.py "$@"
  test -x out/Default/benchx_cli
}

step_verify() {
  local binary_path="${BENCHX_BINARY_PATH:-${REPO_ROOT}/out/Default/benchx_cli}"
  if [[ ! -x "${binary_path}" ]]; then
    echo "Error: benchx_cli binary not found or not executable at ${binary_path}" >&2
    exit 1
  fi

  local test_dir
  test_dir="$(mktemp -d)"
  trap 'rm -rf -- "${test_dir}"' RETURN
  echo "Using temp dir: ${test_dir}"

  # 1. Download test bundle
  curl -fsSL --retry 3 \
    -o "${test_dir}/GalleryComplete.lynx.bundle" \
    "https://unpkg.com/@lynx-example/gallery@0.6.7/dist/GalleryComplete.lynx.bundle"

  # 2. Run benchx_cli
  "${binary_path}" -o "${test_dir}/GalleryComplete.ptrace" run "${test_dir}/GalleryComplete.lynx.bundle" --wait 1000

  # 3. Download Perfetto trace_processor
  curl -fsSL --retry 3 \
    -o "${test_dir}/trace_processor" \
    "https://get.perfetto.dev/trace_processor"
  chmod +x "${test_dir}/trace_processor"

  # 4. Verify expected trace slices
  cat > "${test_dir}/verify_symbols.sql" <<'EOF'
SELECT name FROM slice WHERE
  name GLOB 'LynxEngine::LoadTemplate'
  OR name GLOB 'LynxShell::~LynxShell'
  OR name GLOB 'ReactLynx::diff::*'
EOF

  "${test_dir}/trace_processor" -q "${test_dir}/verify_symbols.sql" "${test_dir}/GalleryComplete.ptrace" > "${test_dir}/query_result.txt"
  cat "${test_dir}/query_result.txt"

  cat > "${test_dir}/expected_symbols.txt" <<'EOF'
LynxEngine::LoadTemplate
LynxShell::~LynxShell
ReactLynx::diff::
EOF

  local failed=0
  while read -r symbol; do
    [[ -z "${symbol}" ]] && continue
    if ! grep -qF "${symbol}" "${test_dir}/query_result.txt"; then
      echo "Error: Missing expected symbol '${symbol}' in trace output" >&2
      failed=1
    fi
  done < "${test_dir}/expected_symbols.txt"

  if [[ "${failed}" -ne 0 ]]; then
    echo "Verification Failed: One or more expected symbols are missing." >&2
    exit 1
  fi
  echo "Verification Success: Found all expected symbols in trace."

  # 5. Verify FiberElement Constructor/Destructor balance
  cat > "${test_dir}/verify_match.sql" <<'EOF'
SELECT
  (SELECT COUNT(DISTINCT int_value) FROM args JOIN slice USING(arg_set_id)
   WHERE slice.name = 'FiberElement::Constructor' AND key = 'debug.id') as constructed_unique,
  (SELECT COUNT(DISTINCT int_value) FROM args JOIN slice USING(arg_set_id)
   WHERE slice.name = 'FiberElement::Destructor' AND key = 'debug.id') as destroyed_unique,
  (SELECT COUNT(*) FROM (
     SELECT int_value FROM args JOIN slice USING(arg_set_id)
     WHERE slice.name = 'FiberElement::Constructor' AND key = 'debug.id'
     EXCEPT
     SELECT int_value FROM args JOIN slice USING(arg_set_id)
     WHERE slice.name = 'FiberElement::Destructor' AND key = 'debug.id'
   )) as diff_count;
EOF

  "${test_dir}/trace_processor" -q "${test_dir}/verify_match.sql" "${test_dir}/GalleryComplete.ptrace" > "${test_dir}/match_result.txt"
  cat "${test_dir}/match_result.txt"

  local last_line constructed destroyed diff
  last_line="$(tail -n 1 "${test_dir}/match_result.txt")"
  constructed="$(echo "${last_line}" | cut -d',' -f1)"
  destroyed="$(echo "${last_line}" | cut -d',' -f2)"
  diff="$(echo "${last_line}" | cut -d',' -f3)"
  echo "Constructed: ${constructed}, Destroyed: ${destroyed}, Diff: ${diff}"

  if [[ "${diff}" == "0" && "${constructed}" -gt 0 ]]; then
    echo "Verification Success: FiberElement Constructor/Destructor are balanced (${constructed} objects)."
  else
    echo "Verification Failed: FiberElement imbalance or missing (Diff: ${diff}, Constructed: ${constructed})." >&2
    exit 1
  fi
}

subcmd="${1:-all}"
if [[ $# -gt 0 ]]; then
  shift
fi

case "${subcmd}" in
  sync)          step_sync "$@" ;;
  check-patches) step_check_patches "$@" ;;
  check-format)  step_check_format "$@" ;;
  test-config)   step_test_config "$@" ;;
  build)         step_build "$@" ;;
  verify)        step_verify "$@" ;;
  all)
    step_test_config
    step_check_patches
    step_build "$@"
    step_verify
    ;;
  *)
    echo "Usage: $0 [sync|check-patches|check-format|test-config|build|verify|all]" >&2
    exit 2
    ;;
esac
