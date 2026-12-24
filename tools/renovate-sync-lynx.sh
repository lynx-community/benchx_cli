#!/usr/bin/env bash
# Copyright 2026 The Lynx Authors. All rights reserved.
# Licensed under the Apache License Version 2.0 that can be found in the
# LICENSE file in the root directory of this source tree.
#
# Renovate post-upgrade helper for rolling upstream lynx-family/lynx.
# Usage:
#   bash tools/renovate-sync-lynx.sh <current_digest> <new_digest>

set -euo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
exec python3 "${REPO_ROOT}/tools/renovate_sync_lynx.py" "$@"
