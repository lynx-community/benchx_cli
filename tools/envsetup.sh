#!/usr/bin/env bash
# Copyright 2026 The Lynx Authors. All rights reserved.
# Licensed under the Apache License Version 2.0 that can be found in the
# LICENSE file in the root directory of this source tree.

benchx_cli_realpath() {
  (
    cd -- "$(dirname -- "$1")" >/dev/null 2>&1 || exit 1
    printf '%s/%s\n' "$(pwd -P)" "$(basename -- "$1")"
  )
}

benchx_cli_envsetup() {
  local script_path="${BASH_SOURCE[0]:-$0}"
  local script_real
  script_real="$(benchx_cli_realpath "$script_path")" || return 1
  export BENCHX_CLI_ROOT
  BENCHX_CLI_ROOT="$(dirname -- "$(dirname -- "$script_real")")"
  export LYNX_ROOT_DIR="${BENCHX_CLI_ROOT}/lynx"
  export LYNX_DIR="${LYNX_ROOT_DIR}"
  export BUILDTOOLS_DIR="${LYNX_ROOT_DIR}/buildtools"

  if [[ -f "${LYNX_ROOT_DIR}/tools/env.sh" ]]; then
    # Delegate buildtools/PATH/PYTHONPATH/COREPACK_HOME setup to upstream Lynx env.sh.
    # shellcheck disable=SC1091
    source "${LYNX_ROOT_DIR}/tools/env.sh" || return 1
  fi

  local p
  for p in \
    "${BENCHX_CLI_ROOT}/tools/patches" \
    "${BENCHX_CLI_ROOT}/tools"; do
    if [[ -d "$p" && ":${PATH:-}:" != *":$p:"* ]]; then
      PATH="$p:${PATH:-}"
    fi
  done
  export PATH
}

benchx_cli_envsetup
