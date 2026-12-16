import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from controller import eligible, process, review_once, validate
from report import summary


class PolicyTests(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, HOME=home, GITHUB_EVENT_NAME="schedule"))
        self.sha = "a" * 40
        self.pr = {
            "head": {"sha": self.sha},
            "base": {"sha": "b" * 40},
            "state": "open",
            "number": 7,
            "author_association": "NONE",
            "user": {"type": "User"},
        }
        self.owner = {"body": "/open-code-review " + self.sha, "user": {"login": "example-owner"}}
        self.result = {"files": 1, "excluded": 0, "failed": 0, "comments": []}

    def allowed(self, *comments):
        return eligible("repo", self.pr, comments, "marker")

    def test_auto(self):
        for role in ["OWNER", "MEMBER", "COLLABORATOR"]:
            self.pr["author_association"] = role
            self.assertTrue(self.allowed())
        self.pr["user"]["type"] = "Bot"
        self.assertFalse(self.allowed())
        self.assertTrue(self.allowed(self.owner))

    def test_commit_approval(self):
        for role in ["NONE", "CONTRIBUTOR", "FIRST_TIME_CONTRIBUTOR", "FIRST_TIMER"]:
            self.pr["author_association"] = role
            self.assertFalse(self.allowed())
        self.assertTrue(self.allowed(self.owner))
        self.pr["head"]["sha"] = "c" * 40
        self.assertFalse(self.allowed(self.owner))

    @patch("controller.api")
    def test_permission(self, api):
        comment = dict(self.owner, user={"login": "reviewer"})
        api.return_value = {"permission": "read"}
        self.assertFalse(self.allowed(comment))
        api.return_value = {"permission": "write"}
        self.assertTrue(self.allowed(comment))

    def test_duplicate(self):
        self.pr["author_association"] = "OWNER"
        self.assertFalse(self.allowed(dict(self.owner, body="marker")))
        self.assertTrue(self.allowed({"body": "marker", "user": {"login": "outsider"}}))

    @patch("controller.pages", return_value=[])
    @patch("controller.review")
    @patch("controller.api")
    def test_recheck_before_publish(self, api, review, pages):
        self.pr["author_association"] = "OWNER"
        review.return_value = self.result
        for changes in (
            {"head": {"sha": "d" * 40}},
            {"state": "closed"},
            {"author_association": "NONE"},
        ):
            api.reset_mock()
            api.return_value = dict(self.pr, **changes)
            process("demo", self.pr)
            self.assertEqual(api.call_count, 1)
        api.reset_mock()
        api.return_value = dict(self.pr, number=1)
        process("demo", self.pr)
        by_path = {call.args[0]: call for call in api.call_args_list}
        body = by_path["repos/example-owner/demo/issues/7/comments"].args[1]["body"]
        self.assertIn(self.sha, body)
        self.assertIn("/artifacts/1", body)

    @patch("controller.review")
    def test_retry_limit_and_cached_result(self, review):
        job = {"repo": "demo", "number": 7, "head": self.sha, "base": "c" * 40, "marker": "marker"}
        directory = Path.home() / "reports"
        review.side_effect = TimeoutError
        for _ in range(2):
            with self.assertRaises(TimeoutError):
                review_once(job, directory)
        self.assertIsNone(review_once(job, directory))
        self.assertEqual(review.call_count, 2)
        review.side_effect = None
        review.return_value = self.result
        with patch.dict(os.environ, GITHUB_EVENT_NAME="workflow_dispatch"):
            body = review_once(job, directory)
        self.assertEqual(review_once(job, directory), body)
        self.assertEqual(review.call_count, 3)
        review_once(dict(job, head="b" * 40), directory)
        self.assertEqual(review.call_count, 4)

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            validate(dict(self.result, failed=1))
        skipped = summary("marker", self.sha, {"skipped": True, "excluded": 2})
        self.assertIn("skipped", skipped)

    def test_inert_comment(self):
        finding = {
            "content": "@coderabbitai review\n\n![image](https://example.com)",
            "start_line": 1,
            "path": "foo.py",
            "severity": "high",
        }
        body = summary("marker", self.sha, dict(self.result, comments=[finding]))
        self.assertNotIn("@", body)
        self.assertIn("\n    ![image]", body)
