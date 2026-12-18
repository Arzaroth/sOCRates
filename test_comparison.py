import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.request import Request

import comparison


class Comparison(unittest.TestCase):
    def setUp(self):
        self.base = "a" * 40
        self.head = "b" * 40
        self.report = {
            "version": 1,
            "base": self.base,
            "head": self.head,
            "workload": "<script>",
            "samples": 11,
            "metrics": [[0, 1, 2], [3, 4, 5]],
        }
        self.repo = {"full_name": "example-owner/demo"}
        self.pr = {
            "number": 1,
            "state": "open",
            "draft": True,
            "base": {"sha": self.base},
            "head": {"sha": self.head, "repo": self.repo},
            "user": {"type": "User"},
            "author_association": "OWNER",
        }
        self.run = {
            "event": "pull_request",
            "path": ".github/workflows/evidence.yml",
            "conclusion": "success",
            "head_sha": self.head,
            "head_repository": self.repo,
        }
        self.items = {
            "artifacts": [
                {
                    "name": f"pr-evidence-1-{self.head}-{self.base}",
                    "expired": False,
                    "size_in_bytes": 1024,
                    "workflow_run": {"id": 123},
                }
            ]
        }
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.download = self.enterContext(
            patch("comparison.download", return_value=self.report)
        )

    def test_digest_and_shape(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr("comparison.json", json.dumps(self.report))
        raw = stream.getvalue()
        self.assertEqual(
            comparison.unpack(raw, "sha256:" + hashlib.sha256(raw).hexdigest()),
            self.report,
        )
        with self.assertRaises(ValueError):
            comparison.unpack(raw, "sha256:incorrect")
        with zipfile.ZipFile(stream, "a") as archive:
            archive.writestr("../index.html", "bad")
        raw = stream.getvalue()
        with self.assertRaises(ValueError):
            comparison.unpack(raw, "sha256:" + hashlib.sha256(raw).hexdigest())

    def test_no_forwarded_token(self):
        req = Request(
            "https://api.github.com/", headers={"Authorization": "Bearer example"}
        )
        redirect = comparison.ArtifactRedirect()
        with self.assertRaises(ValueError):
            redirect.redirect_request(
                req, None, 302, "", {}, "https://other.invalid/file"
            )
        target = redirect.redirect_request(
            req, None, 302, "", {}, "https://storage.blob.core.windows.net/file"
        )
        self.assertFalse(target.has_header("Authorization"))

    def test_publish_once(self):
        api = Mock(side_effect=[self.items, self.run, self.pr, {"number": 7}])
        for _ in range(2):
            comparison.publish_comparison(api, "demo", self.pr, self.directory)
        self.assertEqual(api.call_count, 4)
        self.assertEqual(api.call_args.args[1]["commit_oid"], self.head)
        self.assertNotIn("<script>", api.call_args.args[1]["body"])

    def test_no_stale_publish_or_wrong_workflow(self):
        api = Mock(side_effect=[self.items, dict(self.run, path="other")])
        comparison.publish_comparison(api, "demo", self.pr, self.directory)
        self.download.assert_not_called()
        api = Mock(
            side_effect=[self.items, self.run, dict(self.pr, base={"sha": "c" * 40})]
        )
        comparison.publish_comparison(api, "demo", self.pr, self.directory)
        self.assertEqual(api.call_count, 3)
        for override in (
            {"base": self.head},
            {"scene": "scene", "images": ["AA=="] * 3, "pixels": 100, "changed": 1},
            {"metrics": [[float("nan"), 1, 2]] * 2},
        ):
            with self.assertRaises(ValueError):
                comparison.render(
                    dict(self.report, **override), self.base, self.head, 1
                )
