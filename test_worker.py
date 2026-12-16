import json
from contextlib import redirect_stdout
from io import StringIO
from subprocess import CompletedProcess
from unittest import TestCase

from worker import TOKEN_BUDGET, completed_review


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
        self.assertEqual(completed_review(run), (result, result["manifest"]["coverage"]))

    def test_partial_budget_exit_zero_is_not_success(self):
        result = self.result(reused=[], failed=[2])
        result["status"] = "partial"
        result["summary"]["total_tokens"] = TOKEN_BUDGET + 123
        output = StringIO()
        with redirect_stdout(output), self.assertRaises(RuntimeError):
            completed_review(CompletedProcess([], 0, json.dumps(result)))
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
                completed_review(CompletedProcess([], code, json.dumps(result)))
