#!/usr/bin/env python3
# Copyright 2026 The Lynx Authors. All rights reserved.
# Licensed under the Apache License Version 2.0 that can be found in the
# LICENSE file in the root directory of this source tree.
"""Unit tests for benchx_cli repository configuration, Renovate rules, and OSS hygiene."""

import json
from pathlib import Path
import re
import subprocess
import unittest
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]

ALLOWED_PUBLIC_HOSTS = {
    "codspeed.io",
    "docs.renovatebot.com",
    "get.perfetto.dev",
    "github.com",
    "unpkg.com",
    "www.apache.org",
    "www.contributor-covenant.org",
}


class RepoConfigTests(unittest.TestCase):
    def test_renovate_regex_matches_dependencies_deps(self) -> None:
        deps_text = (REPO_ROOT / "dependencies/DEPS").read_text(encoding="utf-8")
        renovate_cfg = json.loads((REPO_ROOT / "renovate.json").read_text(encoding="utf-8"))

        managers = renovate_cfg.get("customManagers", [])
        self.assertEqual(len(managers), 1)
        manager = managers[0]
        self.assertEqual(manager["datasourceTemplate"], "git-refs")
        self.assertEqual(manager["packageNameTemplate"], "https://github.com/lynx-family/lynx.git")

        py_regex = re.sub(r"\(\?<(?![=!])", "(?P<", manager["matchStrings"][0])
        pattern = re.compile(py_regex, re.MULTILINE)
        match = pattern.search(deps_text)
        self.assertIsNotNone(match, "renovate.json regex must match dependencies/DEPS")
        assert match is not None
        self.assertEqual(match.group("currentValue"), "develop")
        self.assertRegex(match.group("currentDigest"), r"^[0-9a-f]{40}$")

        cjs_script = REPO_ROOT / ".github/scripts/renovate-sync-lynx.cjs"
        self.assertTrue(cjs_script.is_file())
        subprocess.run(["node", "--check", str(cjs_script)], check=True)

    def test_patches_config_and_manifests_are_consistent(self) -> None:
        cfg = json.loads((REPO_ROOT / "patches/config.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(cfg), 1)
        for entry in cfg:
            patch_dir = REPO_ROOT / entry["patch_dir"]
            manifest = patch_dir / ".patches"
            self.assertTrue(manifest.is_file(), f"Missing {manifest}")
            listed = [
                line.strip()
                for line in manifest.read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.lstrip().startswith("#")
            ]
            actual = sorted(p.name for p in patch_dir.glob("*.patch"))
            self.assertEqual(sorted(listed), actual, f"Mismatch in {manifest}")

    def test_daily_release_workflow_exists_and_uses_compatible_tag_format(self) -> None:
        daily_wf = (REPO_ROOT / ".github/workflows/daily_release.yml").read_text(encoding="utf-8")
        publish_wf = (REPO_ROOT / ".github/workflows/benchx_cli_publish.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("cron:", daily_wf)
        self.assertIn("benchx_cli-$(TZ=Asia/Shanghai date +%Y%m%d)", daily_wf)
        self.assertIn("uses: ./.github/workflows/benchx_cli_publish.yml", daily_wf)
        self.assertIn("release_tag:", publish_wf)

    def test_urls_in_repo_files_point_only_to_public_hosts(self) -> None:
        proc = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "ls-files"],
            capture_output=True,
            text=True,
            check=True,
        )
        tracked = [REPO_ROOT / p for p in proc.stdout.splitlines() if p.strip()]
        url_re = re.compile(r"https?://[^\s\"')>\]]+")
        bad_urls: list[str] = []
        for file_path in tracked:
            rel = file_path.relative_to(REPO_ROOT)
            text = file_path.read_text(encoding="utf-8", errors="replace")
            for m in url_re.finditer(text):
                raw_url = m.group(0).rstrip(".,;:")
                if "{{{" in raw_url:
                    continue
                host = (urlparse(raw_url).hostname or "").lower()
                if host not in ALLOWED_PUBLIC_HOSTS:
                    bad_urls.append(f"{rel}: {raw_url} (host={host})")
        self.assertEqual(bad_urls, [], "\n".join(bad_urls))


if __name__ == "__main__":
    unittest.main()
