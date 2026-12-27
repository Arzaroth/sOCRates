from copy import deepcopy
from io import BytesIO
from unittest import TestCase
from unittest.mock import Mock
from urllib.error import HTTPError

from evidence import contracts
from publish import added_lines, inline_comments, publish
from report import artifact, classify


class Reporting(TestCase):
    def setUp(self):
        self.finding = {
            "path": "a.py",
            "start_line": 2,
            "end_line": 2,
            "severity": "high",
            "content": "bad sum",
            "existing_code": "    return a-b",
            "suggestion_code": "    return a+b",
        }
        self.result = {
            "files": 1,
            "excluded": 0,
            "failed": 0,
            "analysis": "### Behavior\n\n**Sum** changes.",
            "comments": [self.finding],
        }
        self.job = {"repo": "demo", "number": 1, "head": "a" * 40, "marker": "marker"}
        self.patch = {
            "filename": "a.py",
            "patch": "@@ -1,2 +1,2 @@\n def add(a,b):\n-    return 0\n+    return a-b",
        }
        self.issues = classify(self.result, {})

    def test_suggestion_only_on_exact_line(self):
        self.assertEqual(added_lines(self.patch["patch"]), {2: "    return a-b"})
        self.assertIn(
            "```suggestion", inline_comments(self.result, [self.patch])[0]["body"]
        )
        self.finding["existing_code"] = "0"
        self.assertNotIn("```", inline_comments(self.result, [self.patch])[0]["body"])
        self.finding["start_line"] = 1
        self.assertFalse(inline_comments(self.result, [self.patch]))

    def test_recurring_and_absent(self):
        second = deepcopy(self.result)
        second["comments"][0]["start_line"] += 1
        classify(second, {"issues": self.issues})
        self.assertEqual(second["comments"][0]["state"], "Recurring")
        self.assertFalse(inline_comments(second, [self.patch]))
        second["comments"] = []
        classify(second, {"issues": self.issues})
        self.assertEqual(second["absent"][0]["content"], "bad sum")

    def test_inert_html(self):
        self.finding["path"] = "</code><script>alert()</script>"
        self.result["analysis"] += '<img src="https://invalid">rmd-scoped-' + "x" * 30
        doc = artifact("demo", 1, self.job["head"], self.result, [])
        self.assertNotIn("<script", doc)
        self.assertNotIn("<img", doc)
        self.assertNotIn("rmd-scoped", doc)
        self.assertIn("<b>Sum</b>", doc)
        self.assertIn("Static review only", doc)
        self.assertIn("<title>sOCRates</title>", doc)

    def test_publish_updates_existing_comment(self):
        call = Mock(return_value={"number": 4})
        comments = [
            {
                "user": {"login": "example-legacy[bot]", "id": 10003},
                "id": 12,
                "body": "<!-- ocr-v1 demo 1 old -->",
            }
        ]
        self.assertEqual(
            publish(call, lambda path: [], self.job, self.result, [], lambda: comments),
            "https://github.com/example-owner/demo/pull/1/artifacts/4",
        )
        self.assertEqual(call.call_args.kwargs["method"], "PATCH")
        self.assertEqual(
            call.call_args.args[0], "repos/example-owner/demo/issues/comments/12"
        )
        artifact_call = next(
            c for c in call.call_args_list if c.kwargs.get("method") == "PUT"
        )
        self.assertEqual(artifact_call.args[1]["commit_oid"], self.job["head"])

    def test_recover_from_unavailable_features(self):
        def api(path, *args, **kwargs):
            if path.endswith(("ocr-review", "/reviews")):
                raise HTTPError(path, 422, "Unavailable", {}, BytesIO())
            return {}

        call = Mock(side_effect=api)
        publish(
            call,
            lambda path: [self.patch] if path.endswith("/files") else [],
            self.job,
            self.result,
            [],
            list,
        )
        self.assertIn("bad sum", call.call_args.args[1]["body"])

    def test_stale_before_inline(self):
        call = Mock(return_value={"number": 4})
        publish(
            call,
            lambda path: [self.patch] if path.endswith("/files") else [],
            self.job,
            self.result,
            [],
            Mock(side_effect=[[], None]),
        )
        self.assertEqual(call.call_args.kwargs["method"], "PUT")

    def test_no_duplicate_review_on_retry(self):
        def pages(path):
            if path.endswith("/files"):
                return [self.patch]
            return [
                {
                    "user": {"login": "example-owner"},
                    "body": "<!-- ocr-inline-v1 " + "a" * 40 + " -->",
                }
            ]

        call = Mock(return_value={"number": 4})
        publish(call, pages, self.job, self.result, [], list)
        self.assertFalse(
            any(c.args[0].endswith("/reviews") for c in call.call_args_list)
        )

    def test_mapping_on_either_revision(self):
        git = Mock(side_effect=["file", "14", '{"brain/a.md":["src/*.py"]}', ""])
        self.assertEqual(
            contracts(git, "before", "after", {"src/thing.py"}),
            [{"page": "brain/a.md", "updated": False, "paths": ["src/thing.py"]}],
        )

    def test_scoped_overview(self):
        import json

        from overview import parse

        sample = {
            "summary": "Changed",
            "impact": "Medium",
            "confidence": "Low",
            "reason": "API",
            "limits": "No tests",
            "steps": [{"source": "a", "target": "b", "action": "<script>"}],
            "areas": [
                {"path": "missing", "change": "unknown"},
                {"path": "a.py", "change": "Returns a sum"},
            ],
        }
        r = parse(json.dumps(sample), ["a.py"])
        self.assertEqual(r["areas"], {"a.py": "Returns a sum"})
        self.assertEqual(r["impact"], "medium")
        self.result.update(r)
        self.assertNotIn(
            "<script>", artifact("demo", 1, self.job["head"], self.result, [])
        )
        with self.assertRaises(ValueError):
            parse(json.dumps(dict(sample, confidence="pretend checked")), [])

    def test_tolerate_failed_overview(self):
        from unittest.mock import patch

        from overview import summarize

        with patch("overview.overview", side_effect=TimeoutError):
            self.assertEqual(summarize(), {"analysis": ""})


class DeltaTests(TestCase):
    def test_delta_keeps_prior_findings(self):
        from report import classify, summary

        finding = {
            "path": "a",
            "start_line": 1,
            "severity": "high",
            "content": "existing",
        }
        old = classify({"comments": [finding]}, {})
        result = {
            "previous": "b" * 40,
            "comments": [finding.copy()],
            "files": 1,
            "excluded": 0,
        }
        assert classify(result, {"issues": old}) == old
        assert not result["comments"] and not result["absent"]
        assert "Earlier findings were not rechecked" in summary(
            "marker", "a" * 40, result
        )


class ComparisonTests(TestCase):
    def test_scoped_pair_of_png_snapshots(self):
        import base64

        from evidence import screenshots

        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        )

        def git(command, flag, rev, sep, path):
            return f"100644 blob {rev} 68\t{path}" if rev == "head" else ""

        read = Mock(return_value=png)
        rows = screenshots(git, read, "base", "head", {"example.png", "ignored.svg"})
        self.assertEqual(rows, [["example.png", None, base64.b64encode(png).decode()]])
        read.assert_called_once_with("head")
        for entry in ("100644 blob oid 600000", "120000 blob oid 42"):
            self.assertEqual(
                screenshots(Mock(return_value=entry), read, "a", "b", {"demo.png"}), []
            )
        read.assert_called_once()
        read.return_value = b"<svg></svg>"
        self.assertEqual(screenshots(git, read, "a", "head", {"demo.png"}), [])

    def test_measurements_must_match_by_label_and_unit(self):
        from evidence import comparison

        data = {
            "a": '{"init (ms)":42,"download (s)":1,"bad (s)":NaN}',
            "b": '{"init (ms)":38,"download (ms)":23,"bad (s)":3}',
        }

        def git(cmd, *args):
            if cmd == "ls-tree":
                return "exists"
            if cmd == "cat-file":
                return "87"
            return data[args[0][0]]

        self.assertEqual(
            comparison(git, "a", "b", set())["measurements"], [["init (ms)", 42, 38]]
        )

    def test_only_unique_successful_ci_jobs_with_the_same_app_match(self):
        from publish import durations, timing_pairs

        sample = {
            "name": "build",
            "app": {"id": 4},
            "conclusion": "success",
            "started_at": "2026-01-01T10:00:00Z",
            "completed_at": "2026-01-01T10:00:30Z",
        }
        now = durations([sample])

        def pairs(*old):
            return timing_pairs(
                Mock(return_value={"check_runs": old}), "repo", "a", now
            )

        self.assertEqual(pairs(sample), [["build", 30, 30]])
        self.assertFalse(pairs(sample, sample))
        self.assertFalse(pairs(dict(sample, app={"id": 5})))
        self.assertFalse(pairs(dict(sample, conclusion="failure")))
        self.assertFalse(pairs(dict(sample, started_at=None)))

    def test_renderer_escapes_all_labels_and_does_not_invent_measurements(self):
        data = {
            "from": "a" * 40,
            "prior_edges": [["old", "gone"]],
            "screens": [],
            "measurements": [],
        }
        result = {
            "comments": [],
            "comparison": data,
            "edges": [["<script>", "a.py"]],
            "excluded": 0,
        }
        doc = artifact("Demo", 4, "b" * 40, result, [])
        self.assertIn("No comparable PNG", doc)
        self.assertIn("No paired application", doc)
        self.assertIn("stroke-dasharray", doc)
        self.assertNotIn("<script>", doc)
        data.update(
            screens=[["a", "AA==", "BB=="]],
            measurements=[["Init (ms)", 0, 0]],
            ci=[["test", 20, 10]],
        )
        doc = artifact("Demo", 4, "b" * 40, result, [])
        self.assertEqual(doc.count("data:image/png;base64,"), 2)
        self.assertIn("-50.0%", doc)
