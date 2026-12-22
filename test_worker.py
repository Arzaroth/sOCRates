import json
from contextlib import redirect_stdout
from io import StringIO
from subprocess import CompletedProcess
from unittest import TestCase

from worker import (
    FOLLOWUP_TOKEN_BUDGET,
    MAX_FILES,
    TOKEN_BUDGET,
    ReviewError,
    completed_review,
)


class WorkerTests(TestCase):
    def result(self, **overrides):
        coverage = {"selected": [1, 2], "completed": [1], "reused": [2], "failed": []}
        coverage.update(overrides)
        return {
            "status": "complete",
            "message": "private text",
            "summary": {"total_tokens": 220000},
            "manifest": {"terminal_state": "complete", "coverage": coverage},
        }

    def test_completed_and_reused(self):
        result = self.result()
        run = CompletedProcess([], 0, json.dumps(result))
        self.assertEqual(
            completed_review(run, TOKEN_BUDGET),
            (result, result["manifest"]["coverage"]),
        )

    def test_partial_budget_exit_zero_is_not_success(self):
        result = self.result(reused=[], failed=[2])
        result["status"] = "partial"
        result["summary"]["total_tokens"] = TOKEN_BUDGET + 123
        output = StringIO()
        with redirect_stdout(output), self.assertRaises(ReviewError) as failure:
            completed_review(CompletedProcess([], 0, json.dumps(result)), TOKEN_BUDGET)
        self.assertEqual(failure.exception.report["reason"], "budget")
        self.assertIn("OCR budget exit=0", output.getvalue())
        self.assertIn("selected=2 done=1 failed=1", output.getvalue())
        self.assertNotIn("private text", output.getvalue())

    def test_reject_incomplete_manifest_and_errors(self):
        for result, code in [
            (self.result(reused=[]), 0),
            (self.result(failed=[1]), 0),
            (self.result(), 1),
            (self.result(selected=[], completed=[], reused=[]), 0),
            ({"status": "failed"}, 1),
        ]:
            with (
                self.subTest(result=result),
                redirect_stdout(StringIO()),
                self.assertRaises(RuntimeError),
            ):
                completed_review(
                    CompletedProcess([], code, json.dumps(result)), TOKEN_BUDGET
                )

    def reason(self, stdout, budget=TOKEN_BUDGET):
        output = StringIO()
        with redirect_stdout(output), self.assertRaises(ReviewError) as failure:
            completed_review(CompletedProcess([], 1, stdout), budget)
        self.assertNotIn("private text", output.getvalue())
        return failure.exception.report["reason"]

    def test_followup_failures_use_their_own_budget(self):
        result = self.result(reused=[], failed=[2])
        result["summary"]["total_tokens"] = FOLLOWUP_TOKEN_BUDGET
        self.assertEqual(
            self.reason(json.dumps(result), FOLLOWUP_TOKEN_BUDGET), "budget"
        )
        self.assertEqual(self.reason(json.dumps(result)), "incomplete")

    def test_backend_without_any_response_is_not_a_budget_failure(self):
        result = self.result(completed=[], reused=[], failed=[1, 2])
        result.update(status="failed", summary={"total_tokens": 0})
        self.assertEqual(self.reason(json.dumps(result)), "unavailable")
        self.assertEqual(self.reason("private text"), "failed")

    def test_delta_scope_and_untrusted_output(self):
        from worker import scoped_comments

        def git(*args):
            self.assertEqual(args[-4:], ("previous", "head", "--", "a.py"))
            return "@@ -1 +2,2 @@\n-x\n+y\n+z\n@@ -9 +10,0 @@\n-w"

        f = {
            "path": "a.py",
            "start_line": 2,
            "severity": "high",
            "content": "bad",
            "suggestion_code": "run this",
        }
        findings = [
            dict(f, path="b.py"),
            dict(f, start_line=1),
            dict(f, start_line=10),
            dict(f, severity="low"),
            f,
            f,
            dict(f, start_line=3, severity="medium"),
        ]
        files = [{"path": "a.py", "will_review": True}]
        self.assertEqual(
            len(scoped_comments(git, "previous", "head", files, findings, False)), 2
        )
        kept = scoped_comments(git, "previous", "head", files, findings, True)
        self.assertEqual(len(kept), 1)
        self.assertNotIn("suggestion_code", kept[0])

    def test_history_rewrite_or_merge_never_falls_back_to_full_review(self):
        from unittest.mock import Mock

        from worker import review_base

        fork, previous, head = (c * 40 for c in "abc")
        for answers, expected in [
            ([fork], fork),
            ([fork, previous, fork, ""], previous),
            ([fork, fork], None),
            ([fork, previous, fork, head], None),
        ]:
            self.assertEqual(
                review_base(
                    Mock(side_effect=answers),
                    fork,
                    head,
                    None if len(answers) == 1 else previous,
                ),
                expected,
            )

    def test_baseline_only_never_starts_ocr(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from worker import review

        job = {
            "repo": "demo",
            "head": "b" * 40,
            "base": "a" * 40,
            "baseline_only": True,
        }
        with (
            TemporaryDirectory() as home,
            patch("worker.shutil.copyfile"),
            patch("worker.subprocess.run") as run,
        ):
            run.return_value.stdout = ""
            self.assertTrue(review(job, Path(home))["baseline_only"])
            (Path(home) / "second").mkdir()
            self.assertTrue(
                review(dict(job, evidence_only=True), Path(home) / "second")[
                    "evidence_only"
                ]
            )
            self.assertTrue(all(c.args[0][0] == "git" for c in run.call_args_list))

    def run_review(self, count, answer=None, **job):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from worker import review

        started = []

        def run(command, **_):
            if command[0] == "git":
                return CompletedProcess(command, 0, "d" * 40)
            if "--preview" in command:
                preview = {"files": [], "reviewable_count": count, "excluded_count": 0}
                return CompletedProcess(command, 0, json.dumps(preview))
            started.append(command)
            if isinstance(answer, Exception):
                raise answer
            return CompletedProcess(command, 1, "{}")

        job = {"repo": "demo", "head": "b" * 40, "base": "a" * 40, **job}
        with (
            TemporaryDirectory() as home,
            patch("worker.shutil.copyfile"),
            patch("worker.subprocess.run", side_effect=run),
            patch("worker.evidence", return_value={}),
            patch("worker.comparison", return_value={}),
            patch("worker.baseline_entries", return_value={"pin": "ok"}),
            redirect_stdout(StringIO()),
        ):
            try:
                return review(job, Path(home)), started
            except ReviewError as error:
                return error.report, started

    def test_file_limit_applies_before_any_model_call(self):
        result, started = self.run_review(MAX_FILES + 1)
        self.assertEqual(
            result,
            {
                "too_large": True,
                "reviewable": MAX_FILES + 1,
                "limit": MAX_FILES,
                "baseline": {"pin": "ok"},
            },
        )
        self.assertFalse(started)
        self.assertEqual(len(self.run_review(MAX_FILES)[1]), 1)

    def test_timeout_and_budget_of_the_model_run(self):
        from subprocess import TimeoutExpired

        report, started = self.run_review(1, TimeoutExpired("ocr", 540))
        self.assertEqual(report, {"reason": "timeout"})
        self.assertEqual(started[0][-1], str(TOKEN_BUDGET))

    def test_rewritten_followup_range_is_named(self):
        result, started = self.run_review(1, previous="c" * 40)
        self.assertEqual(result["reason"], "range")
        self.assertTrue(result["baseline_only"])
        self.assertFalse(started)
