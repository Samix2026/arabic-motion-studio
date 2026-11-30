"""Regression tests for the production CLI subcommands."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)

from studio import production_cli as cli  # noqa: E402
from studio.tests.test_platforms import make_project  # noqa: E402


class SocialPresetCliTests(unittest.TestCase):
    def test_social_preset_with_publisher_sets_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp, meta={"format": "portrait"})
            args = argparse.Namespace(project=p, platforms=["tiktok"], publisher="example-publisher")
            self.assertEqual(cli.cmd_social_preset(args), cli.EXIT_OK)
            with open(os.path.join(p, "meta.json"), encoding="utf-8") as fh:
                meta = json.load(fh)
            self.assertEqual((meta["publisher"], meta["production"]["typography"]),
                             ("example-publisher", "Alexandria"))
            args = argparse.Namespace(project=p, platforms=["tiktok"], publisher="nobody")
            self.assertEqual(cli.cmd_social_preset(args), cli.EXIT_BLOCKED)

    def test_social_preset_writes_meta_and_returns_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp, meta={"format": "portrait"})
            args = argparse.Namespace(project=p, platforms=["tiktok"])
            self.assertEqual(cli.cmd_social_preset(args), cli.EXIT_OK)
            with open(os.path.join(p, "meta.json"), encoding="utf-8") as fh:
                meta = json.load(fh)
            self.assertEqual(meta["profile"], "social-short")
            self.assertIn("tiktok", (meta.get("outputs") or {}).get("platforms", {}))

    def test_social_preset_rejects_unknown_platform(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            args = argparse.Namespace(project=p, platforms=["not-a-platform"])
            self.assertEqual(cli.cmd_social_preset(args), cli.EXIT_BLOCKED)


class CoversCliTests(unittest.TestCase):
    def test_covers_returns_ok_when_platform_covers_succeed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            fake = {"ok": True, "covers": [{"platform": "tiktok"}]}
            with patch("studio.platforms.covers", return_value=fake):
                args = argparse.Namespace(project=p)
                self.assertEqual(cli.cmd_covers(args), cli.EXIT_OK)

    def test_covers_returns_blocked_when_platform_covers_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            fake = {"ok": False, "reason": "no cover", "covers": []}
            with patch("studio.platforms.covers", return_value=fake):
                args = argparse.Namespace(project=p)
                self.assertEqual(cli.cmd_covers(args), cli.EXIT_BLOCKED)


if __name__ == "__main__":
    unittest.main()
