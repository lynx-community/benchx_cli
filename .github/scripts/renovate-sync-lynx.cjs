#!/usr/bin/env node
// Copyright 2026 The Lynx Authors. All rights reserved.
// Licensed under the Apache License Version 2.0 that can be found in the
// LICENSE file in the root directory of this source tree.

// Renovate `postUpgradeTasks` entrypoint for rolling upstream `lynx-family/lynx`.
// Reads the previous `LYNX_COMMIT` from `HEAD:dependencies/DEPS` and the updated
// `LYNX_COMMIT` from the working-tree `dependencies/DEPS` (or explicit CLI args)
// and refreshes `patches/` via sparse blobless 3-way merge.

const { execFileSync } = require('node:child_process');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');

const REPO_ROOT = resolve(__dirname, '../..');
const COMMIT_RE = /^LYNX_COMMIT\s*=\s*"([0-9a-f]{40})"/m;

function extractCommit(text, sourceLabel) {
  const match = COMMIT_RE.exec(text);
  if (!match) {
    throw new Error(`Could not find 40-char LYNX_COMMIT in ${sourceLabel}`);
  }
  return match[1];
}

function readHeadDeps() {
  return execFileSync('git', ['-C', REPO_ROOT, 'show', 'HEAD:dependencies/DEPS'], {
    encoding: 'utf8',
    stdio: ['pipe', 'pipe', 'pipe'],
  });
}

function main() {
  const cliArgs = process.argv.slice(2);
  let oldCommit;
  let newCommit;
  if (cliArgs.length === 2) {
    [oldCommit, newCommit] = cliArgs;
  } else if (cliArgs.length === 0) {
    oldCommit = extractCommit(readHeadDeps(), 'HEAD:dependencies/DEPS');
    newCommit = extractCommit(
      readFileSync(resolve(REPO_ROOT, 'dependencies/DEPS'), 'utf8'),
      'dependencies/DEPS',
    );
  } else {
    process.stderr.write(
      'Usage: node .github/scripts/renovate-sync-lynx.cjs [<current_digest> <new_digest>]\n',
    );
    process.exit(2);
  }

  if (oldCommit === newCommit) {
    process.stdout.write(`LYNX_COMMIT unchanged (${newCommit}); skipping patch refresh.\n`);
    return;
  }

  execFileSync(
    'python3',
    [resolve(REPO_ROOT, 'tools/renovate_sync_lynx.py'), oldCommit, newCommit],
    {
      cwd: REPO_ROOT,
      stdio: 'inherit',
    },
  );
}

if (require.main === module) {
  main();
}
