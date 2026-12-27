import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from controller import eligible, process, review_once, skipped, validate
from report import failure, notice, summary


class PolicyTests(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(
            patch.dict(os.environ, HOME=home, GITHUB_EVENT_NAME="schedule")
        )
        self.sha = "a" * 40
        self.pr = {
            "head": {"sha": self.sha},
            "base": {"sha": "b" * 40},
            "state": "open",
            "number": 7,
            "author_association": "NONE",
            "user": {"type": "User"},
        }
        self.owner = {
            "body": "@example-legacy review " + self.sha,
            "user": {"login": "example-owner"},
        }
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

    def test_socrates_commands_retain_the_original_scope(self):
        for command in (
            "/socrates",
            "@example-reviewer",
            "@socrates",
            "@sOCRates",
            "@example-legacy",
        ):
            with self.subTest(command=command):
                review = f"{command} review {self.sha}"
                self.assertTrue(self.allowed(dict(self.owner, body=review)))
                self.assertFalse(self.allowed(dict(self.owner, body=review[:-1])))
                self.assertFalse(self.allowed(dict(self.owner, body="> " + review)))
                self.skip(f"{command} skip")
                self.assertTrue(skipped("repo", self.pr, []))
                self.assertFalse(skipped("repo", self.pr, [self.owner]))
                self.pr["author_association"] = "NONE"

    def test_only_the_bot_mention_triggers_a_review(self):
        for body in (
            "/open-code-review " + self.sha,
            "@example-legacy review",
            "@example-legacy review " + self.sha[:12],
            "> @example-legacy review " + self.sha,
        ):
            with self.subTest(body=body):
                self.assertFalse(self.allowed(dict(self.owner, body=body)))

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

    @patch("controller.pages", return_value=[])
    @patch("controller.review")
    @patch("controller.api")
    def test_publisher_rechecks_eligibility_and_publishes_the_retry(
        self, api, review, pages
    ):
        self.pr["author_association"] = "OWNER"
        api.return_value = self.pr
        review.side_effect = [
            HTTPError("http://worker", 502, "Review failed", {}, None),
            self.result,
            {"baseline_only": True, "baseline": {}},
        ]
        with self.assertRaises(HTTPError):
            process("demo", self.pr)
        process("demo", dict(self.pr, draft=True))
        review.assert_called_once()
        process("demo", self.pr)
        ledger = Path.home() / ".ocr-pending" / "demo-7.history"
        saved = json.loads(ledger.read_bytes())
        self.assertEqual(saved["attempted"], [self.sha, self.sha])
        self.assertNotIn("worker_502", saved)
        self.assertEqual([row["head"] for row in saved["history"]], [self.sha])
        self.pr["head"]["sha"] = "b" * 40
        process("demo", self.pr)
        self.assertTrue(review.call_args.args[0]["baseline_only"])

    @patch("controller.review")
    def test_worker_502_retries_same_head_once_and_caches_success(self, review):
        job = {"repo": "demo", "number": 7, "head": self.sha, "base": "c" * 40}
        directory = Path.home()
        review.side_effect = [
            HTTPError("http://worker", 502, "Review failed", {}, None),
            self.result,
            {"baseline_only": True},
        ]
        with self.assertRaises(HTTPError):
            review_once(job, directory)
        self.assertEqual(review_once(job, directory), self.result)
        self.assertEqual(review_once(job, directory), self.result)
        self.assertEqual(review.call_count, 2)
        self.assertEqual(review.call_args_list[0], review.call_args_list[1])
        self.assertNotIn("previous", review.call_args.args[0])
        self.assertNotIn("baseline_only", review.call_args.args[0])
        review_once(dict(job, head="b" * 40), directory)
        self.assertTrue(review.call_args.args[0]["baseline_only"])

    @patch("controller.review")
    def test_worker_retry_is_consumed_before_the_call(self, review):
        job = {"repo": "demo", "number": 7, "head": self.sha, "base": "c" * 40}
        directory = Path.home()
        ledger = directory / "demo-7.history"

        def fail(request):
            turns = json.loads(ledger.read_bytes())["attempted"]
            self.assertEqual(turns, [self.sha] * review.call_count)
            raise HTTPError("http://worker", 502, "Review failed", {}, None)

        review.side_effect = fail
        for _ in range(2):
            with self.assertRaises(HTTPError):
                review_once(job, directory)
        self.assertIsNone(review_once(job, directory))
        self.assertEqual(review.call_count, 2)

    @patch("controller.review")
    def test_worker_502_cannot_fund_a_new_head(self, review):
        job = {"repo": "demo", "number": 7, "head": self.sha, "base": "c" * 40}
        directory = Path.home()
        review.side_effect = [
            HTTPError("http://worker", 502, "Review failed", {}, None),
            {"baseline_only": True},
        ]
        with self.assertRaises(HTTPError):
            review_once(job, directory)
        review_once(dict(job, head="b" * 40), directory)
        self.assertTrue(review.call_args.args[0]["baseline_only"])

    @patch("controller.review")
    def test_unclassified_attempt_and_other_http_errors_stay_spent(self, review):
        job = {"repo": "demo", "number": 7, "head": self.sha, "base": "c" * 40}
        directory = Path.home()
        (directory / "demo-7.history").write_text(json.dumps({"attempted": [self.sha]}))
        self.assertIsNone(review_once(job, directory))
        review.side_effect = HTTPError("http://worker", 503, "Unavailable", {}, None)
        with self.assertRaises(HTTPError):
            review_once(dict(job, number=8), directory)
        self.assertIsNone(review_once(dict(job, number=8), directory))
        review.assert_called_once()

    @patch("controller.review")
    def test_timeout_cannot_be_retried_or_replaced_with_full_review(self, review):
        job = {"repo": "demo", "number": 7, "head": self.sha, "base": "c" * 40}
        directory = Path.home() / "reports"
        review.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            review_once(job, directory)
        with patch.dict(os.environ, GITHUB_EVENT_NAME="workflow_dispatch"):
            self.assertIsNone(review_once(job, directory))
            review.assert_called_once()
            review.side_effect = None
            review.return_value = {"baseline_only": True, "baseline": {}}
            review_once(dict(job, head="b" * 40), directory)
            self.assertTrue(review.call_args.args[0]["baseline_only"])

    @patch("controller.pages", return_value=[])
    @patch("controller.review")
    @patch("controller.api")
    def test_cap_across_pushes_and_dispatches(self, api, review, pages):
        self.pr["author_association"] = "OWNER"
        api.return_value = self.pr

        def worker(job):
            if job.get("baseline_only"):
                return {"baseline_only": True, "baseline": {}}
            return self.result.copy()

        review.side_effect = worker
        for char in "aaccdde":
            self.pr["head"]["sha"] = char * 40
            with patch.dict(os.environ, GITHUB_EVENT_NAME="workflow_dispatch"):
                process("demo", self.pr)
        jobs = [call.args[0] for call in review.call_args_list]
        self.assertEqual(len(jobs), 4)
        self.assertNotIn("previous", jobs[0])
        self.assertEqual(jobs[1]["previous"], self.sha)
        self.assertTrue(all(j["baseline_only"] for j in jobs[2:]))
        self.assertEqual(
            sum(
                c.args[1].get("context") == "OCR / review"
                for c in api.call_args_list
                if len(c.args) > 1 and isinstance(c.args[1], dict)
            ),
            2,
        )

    @patch("controller.review")
    def test_existing_histories_cannot_reset_budget(self, review):
        job = {"repo": "demo", "number": 7, "head": self.sha, "base": "c" * 40}
        directory = Path.home()
        (directory / "demo-7.history").write_text(
            json.dumps({"history": [{"head": c * 40} for c in "def"]})
        )
        review.return_value = {"baseline_only": True, "baseline": {}}
        review_once(job, directory)
        self.assertTrue(review.call_args.args[0]["baseline_only"])
        review_once(dict(job, number=8, missing_history=True), directory)
        review_once(dict(job, number=8, head="e" * 40), directory)
        self.assertTrue(
            all(c.args[0].get("baseline_only") for c in review.call_args_list)
        )

    def oversized(self):
        return {"too_large": True, "reviewable": 64, "limit": 30, "baseline": {}}

    def reviews(self, api):
        return [
            c.args[1]["description"]
            for c in api.call_args_list
            if len(c.args) > 1 and c.args[1].get("context") == "OCR / review"
        ]

    def notices(self, api):
        return [
            c.args[1]["body"]
            for c in api.call_args_list
            if len(c.args) > 1
            and c.args[1].get("body", "").startswith("<!-- ocr-notice-v1 demo 7 -->")
        ]

    def outage(self, **report):
        error = HTTPError("http://worker", 502, "Review failed", {}, None)
        error.report = {"reason": "unavailable", **report}
        return error

    @patch("controller.pages")
    @patch("controller.review")
    @patch("controller.api")
    def test_notice_explains_the_failure_and_is_updated_in_place(
        self, api, review, pages
    ):
        self.pr["author_association"] = "OWNER"
        api.return_value = dict(self.pr, number=1)
        pages.return_value = []
        budget = {"reason": "budget", "done": 3, "selected": 9}
        review.side_effect = [self.outage(), self.outage(**budget)]
        with self.assertRaises(HTTPError):
            process("demo", self.pr)
        first = self.notices(api)[0]
        self.assertIn("The model backend did not respond", first)
        self.assertIn("second and final attempt", first)
        self.assertFalse(first.startswith("<!-- ocr-v1"))

        api.reset_mock()
        bot = {"login": "example-legacy[bot]", "id": 10003}
        pages.return_value = [{"id": 5, "body": first, "user": bot}]
        with self.assertRaises(HTTPError):
            process("demo", self.pr)
        self.assertIn("after 3 of 9 files", self.notices(api)[0])
        self.assertIn("No model review attempts remain", self.notices(api)[0])
        self.assertEqual(
            [c.args[0] for c in api.call_args_list if c.args[-1] == "PATCH"],
            ["repos/example-owner/demo/issues/comments/5"],
        )
        self.assertEqual(review.call_count, 2)

    @patch("controller.pages")
    @patch("controller.review")
    @patch("controller.api")
    def test_successful_retry_supersedes_the_notice(self, api, review, pages):
        self.pr["author_association"] = "OWNER"
        api.return_value = dict(self.pr, number=1)
        pages.return_value = []
        review.side_effect = [self.outage(), dict(self.result)]
        with self.assertRaises(HTTPError):
            process("demo", self.pr)
        bot = {"login": "example-legacy[bot]", "id": 10003}
        body = self.notices(api)[0]
        pages.return_value = [{"id": 5, "body": body, "user": bot}]
        api.reset_mock()
        process("demo", self.pr)
        self.assertIn("Superseded", self.notices(api)[0])
        self.assertTrue(self.reviews(api)[-1].startswith("No findings reported"))

    @patch("controller.pages", return_value=[])
    @patch("controller.review")
    @patch("controller.api")
    def test_rebased_followup_is_explained(self, api, review, pages):
        self.pr["author_association"] = "OWNER"
        api.return_value = dict(self.pr, number=1)
        rebased = {"baseline_only": True, "reason": "range", "baseline": {}}
        review.side_effect = [dict(self.result), rebased]
        process("demo", self.pr)
        self.assertFalse(self.notices(api))
        self.pr["head"]["sha"] = api.return_value["head"]["sha"] = "b" * 40
        process("demo", self.pr)
        self.assertIn("rebased or merged", self.notices(api)[0])
        self.assertIn("rebased or merged", self.reviews(api)[-1])

    @patch("controller.pages", return_value=[])
    @patch("controller.review")
    @patch("controller.api")
    def test_failed_notice_keeps_the_original_error(self, api, review, pages):
        self.pr["author_association"] = "OWNER"
        api.side_effect = TimeoutError
        review.side_effect = self.outage()
        with self.assertRaises(HTTPError):
            process("demo", self.pr)

    @patch("controller.pages", return_value=[])
    @patch("controller.review")
    @patch("controller.api")
    def test_final_notice_is_posted_again_after_a_github_error(
        self, api, review, pages
    ):
        self.pr["author_association"] = "OWNER"
        api.return_value = self.pr
        review.side_effect = [
            self.outage(),
            self.outage(reason="timeout"),
            {"baseline_only": True, "baseline": {}},
        ]
        with self.assertRaises(HTTPError):
            process("demo", self.pr)
        api.side_effect = TimeoutError
        with self.assertRaises(HTTPError):
            process("demo", self.pr)
        api.side_effect = None
        api.reset_mock()
        process("demo", self.pr)
        self.assertIn("ran out of time", self.notices(api)[0])
        self.assertIn("No model review attempts remain", self.notices(api)[0])
        self.assertEqual(review.call_count, 3)
        self.assertTrue(review.call_args.args[0]["baseline_only"])
        self.assertNotIn("notice", self.ledger())
        api.reset_mock()
        process("demo", self.pr)
        api.assert_not_called()

    @patch("controller.pages", return_value=[])
    @patch("controller.review")
    @patch("controller.api")
    def test_incomplete_delta_recovers_only_the_baseline_once(self, api, review, pages):
        from policy import BASELINE

        self.pr["author_association"] = "OWNER"
        api.return_value = self.pr
        review.side_effect = [
            dict(self.result, baseline=BASELINE),
            self.outage(reason="incomplete", done=7, selected=9),
            {"baseline_only": True, "baseline": BASELINE},
        ]
        process("demo", self.pr)
        head = self.pr["head"]["sha"] = "c" * 40
        with self.assertRaises(HTTPError):
            process("demo", self.pr)
        self.assertIn("Only 7 of 9", self.reviews(api)[-1])
        before = self.ledger()
        self.assertEqual(before["attempted"], [self.sha, head])
        api.reset_mock()
        process("demo", self.pr)
        self.assertEqual(
            review.call_args.args[0],
            {"repo": "demo", "head": head, "base": "b" * 40, "baseline_only": True},
        )
        self.assertEqual(self.ledger(), dict(before, baseline_head=head))
        writes = [c.args for c in api.call_args_list if len(c.args) > 1]
        self.assertEqual(len(writes), 1)
        path, status = writes[0]
        self.assertEqual(path, "repos/example-owner/demo/statuses/" + head)
        self.assertEqual(status["context"], "OCR / baseline")
        self.assertEqual(status["state"], "success")
        api.reset_mock()
        process("demo", self.pr)
        api.assert_not_called()
        self.assertEqual(review.call_count, 3)

    @patch("controller.pages", return_value=[])
    @patch("controller.review")
    @patch("controller.api")
    def test_recovery_rechecks_eligibility_and_retries_status_errors(
        self, api, review, pages
    ):
        self.pr["author_association"] = "OWNER"
        api.return_value = self.pr
        review.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            process("demo", self.pr)
        before = self.ledger()
        review.side_effect = None
        review.return_value = {"baseline_only": True, "baseline": {}}
        for change in (
            {"head": {"sha": "c" * 40}},
            {"base": {"sha": "d" * 40}},
            {"state": "closed"},
            {"draft": True},
        ):
            with self.subTest(change=change):
                api.reset_mock()
                api.return_value = dict(self.pr, **change)
                process("demo", self.pr)
                api.assert_called_once_with("repos/example-owner/demo/pulls/7")
                self.assertEqual(self.ledger(), before)
        api.side_effect = [self.pr, TimeoutError()]
        with self.assertRaises(TimeoutError):
            process("demo", self.pr)
        self.assertEqual(self.ledger(), before)
        api.side_effect = None
        api.return_value = self.pr
        api.reset_mock()
        process("demo", self.pr)
        self.assertEqual(api.call_args.args[1]["context"], "OCR / baseline")
        self.assertEqual(api.call_args.args[1]["state"], "failure")
        self.assertEqual(self.ledger(), dict(before, baseline_head=self.sha))
        self.assertTrue(
            all(c.args[0]["baseline_only"] for c in review.call_args_list[1:])
        )

    def test_untrusted_failure_report(self):
        good = {"reason": "budget", "done": 1, "selected": 2, "tokens": 9}
        self.assertEqual(failure(json.dumps(good)), good)
        for body in (
            b"",
            b"<html>",
            b"[]",
            b'"budget"',
            json.dumps({"reason": "other"}),
            json.dumps({"reason": ["budget"]}),
            json.dumps({"reason": "budget"}),
            json.dumps(dict(good, done="@coderabbitai review")),
            json.dumps(dict(good, note="private text")),
        ):
            with self.subTest(body=body):
                self.assertEqual(failure(body), {"reason": "failed"})
        for reason in ("unavailable", "timeout", "range", "failed"):
            description, body = notice(self.sha, {"reason": reason})
            self.assertLess(len(description), 140)
            self.assertIn("Not reviewed", body)

    def test_worker_reason_survives_the_http_boundary(self):
        from contextlib import redirect_stdout
        from http.server import HTTPServer
        from io import StringIO
        from threading import Thread
        from urllib.request import urlopen

        import controller
        from worker import Handler, ReviewError

        def send(request, timeout):
            request.full_url = f"http://127.0.0.1:{server.server_port}/review"
            return urlopen(request, timeout=5)

        report = {"tokens": 7, "budget": 6, "selected": 2, "done": 1}
        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            with (
                patch("controller.urlopen", side_effect=send),
                patch("worker.review") as review,
                patch.object(Handler, "log_message"),
                redirect_stdout(StringIO()),
            ):
                for error, expected in (
                    (ReviewError("budget", **report), {"reason": "budget", **report}),
                    (ValueError("private text"), {"reason": "failed"}),
                ):
                    review.side_effect = error
                    with self.assertRaises(HTTPError) as caught:
                        controller.review({"repo": "demo"})
                    self.assertEqual(caught.exception.code, 502)
                    self.assertEqual(caught.exception.report, expected)
                    caught.exception.close()
                review.side_effect = None
                review.return_value = {"files": 1}
                self.assertEqual(controller.review({"repo": "demo"}), {"files": 1})
            server.shutdown()

    def skip(self, body="Rollout.\r\n\r\n@example-legacy skip\r\n"):
        self.pr.update(author_association="OWNER", body=body)

    @patch("controller.pages", return_value=[])
    @patch("controller.review")
    @patch("controller.api")
    def test_skip_runs_the_baseline_without_an_attempt(self, api, review, pages):
        self.skip()
        api.return_value = self.pr
        review.side_effect = lambda job: (
            {"baseline_only": True, "baseline": {}}
            if job.get("baseline_only")
            else dict(self.result)
        )
        process("demo", self.pr)
        process("demo", self.pr)
        review.assert_called_once()
        self.assertTrue(review.call_args.args[0]["baseline_only"])
        self.assertEqual(self.reviews(api), ["Skipped by the PR description"])
        self.assertFalse(self.notices(api))
        self.assertFalse(self.ledger().get("attempted"))

        self.skip("")
        process("demo", self.pr)
        self.assertNotIn("baseline_only", review.call_args.args[0])
        self.assertEqual(self.ledger()["attempted"], [self.sha])

    @patch("controller.pages")
    @patch("controller.review")
    @patch("controller.api")
    def test_maintainer_command_overrides_a_skip(self, api, review, pages):
        self.skip()
        api.return_value = self.pr
        pages.return_value = [self.owner]
        review.return_value = dict(self.result)
        process("demo", self.pr)
        self.assertNotIn("baseline_only", review.call_args.args[0])

    @patch("controller.pages", return_value=[])
    @patch("controller.review")
    @patch("controller.api")
    def test_only_a_standalone_line_skips(self, api, review, pages):
        api.return_value = self.pr
        review.side_effect = lambda job: dict(self.result)
        for body in (
            None,
            "> @example-legacy skip",
            "Use `@example-legacy skip` here",
            "@example-legacy skip this",
            "    @example-legacy skip",
        ):
            with self.subTest(body=body):
                self.skip(body)
                self.pr["number"] += 1
                process("demo", self.pr)
                self.assertNotIn("baseline_only", review.call_args.args[0])

    @patch("controller.pages", return_value=[])
    @patch("controller.review")
    @patch("controller.api")
    def test_skip_clears_an_oversized_or_failed_head(self, api, review, pages):
        self.pr["author_association"] = "OWNER"
        api.return_value = self.pr
        baseline = {"baseline_only": True, "baseline": {}}
        for first, restored in (
            (self.oversized(), "Not reviewed · 64 reviewable files, limit 30"),
            (TimeoutError(), "Not reviewed · No attempts remain"),
        ):
            with self.subTest(first=first):
                self.pr["number"] += 1
                self.skip("")
                review.side_effect = [first, baseline, self.oversized()]
                if isinstance(first, Exception):
                    with self.assertRaises(TimeoutError):
                        process("demo", self.pr)
                else:
                    process("demo", self.pr)
                self.skip()
                process("demo", self.pr)
                self.assertEqual(self.reviews(api)[-1], "Skipped by the PR description")
                self.skip("")
                process("demo", self.pr)
                self.assertEqual(self.reviews(api)[-1], restored)
                process("demo", self.pr)
                self.assertEqual(self.reviews(api)[-1], restored)
                self.assertNotIn("skipped", self.ledger(self.pr["number"]))

    @patch("controller.pages", return_value=[])
    @patch("controller.review")
    @patch("controller.api")
    def test_failed_baseline_on_a_skipped_head_is_tried_again(self, api, review, pages):
        self.skip()
        api.return_value = self.pr
        review.side_effect = [self.outage(), {"baseline_only": True, "baseline": {}}]
        with self.assertRaises(HTTPError):
            process("demo", self.pr)
        self.assertFalse(self.reviews(api))
        process("demo", self.pr)
        self.assertEqual(self.reviews(api), ["Skipped by the PR description"])

    def ledger(self, number=7):
        path = Path.home() / ".ocr-pending" / f"demo-{number}.history"
        return json.loads(path.read_bytes())

    @patch("controller.pages", return_value=[])
    @patch("controller.review")
    @patch("controller.api")
    def test_oversized_change_costs_no_attempt(self, api, review, pages):
        self.pr["author_association"] = "OWNER"
        api.return_value = self.pr
        review.return_value = self.oversized()
        process("demo", self.pr)
        process("demo", self.pr)
        review.assert_called_once()
        self.assertEqual(self.ledger()["attempted"], [])
        self.assertNotIn("history", self.ledger())
        self.assertEqual(
            self.reviews(api), ["Not reviewed · 64 reviewable files, limit 30"]
        )
        self.assertIn("No review attempt was used", self.notices(api)[0])

        review.side_effect = lambda job: dict(self.result)
        self.pr["head"]["sha"] = "b" * 40
        process("demo", self.pr)
        self.assertNotIn("previous", review.call_args.args[0])
        self.assertEqual(self.ledger()["attempted"], ["b" * 40])

    @patch("controller.pages", return_value=[])
    @patch("controller.review")
    @patch("controller.api")
    def test_oversized_change_is_measured_again_after_a_base_change(
        self, api, review, pages
    ):
        self.pr["author_association"] = "OWNER"
        api.return_value = self.pr
        review.return_value = self.oversized()
        process("demo", self.pr)
        self.pr["base"]["sha"] = "e" * 40
        review.return_value = dict(self.result)
        process("demo", self.pr)
        self.assertEqual(self.ledger()["attempted"], [self.sha])

    @patch("controller.review")
    def test_oversized_retry_and_failed_publication_keep_the_attempts(self, review):
        job = {"repo": "demo", "number": 7, "head": self.sha, "base": "c" * 40}
        directory = Path.home() / ".ocr-pending"
        review.return_value = self.oversized()
        for _ in range(2):
            self.assertEqual(review_once(job, directory), self.oversized())
        review.assert_called_once()
        self.assertEqual(self.ledger()["attempted"], [])

        before = {"attempted": [self.sha], "worker_502": self.sha}
        (directory / "demo-7").unlink()
        (directory / "demo-7.history").write_text(json.dumps(before))
        review_once(job, directory)
        self.assertEqual(self.ledger(), before)

    def test_draft(self):
        self.pr.update(draft=True, author_association="OWNER")
        self.assertFalse(self.allowed())
        self.assertTrue(self.allowed(self.owner))
        self.pr["head"]["sha"] = "b" * 40
        self.assertFalse(self.allowed(self.owner))

    def test_both_publisher_identities_prevent_replay(self):
        self.pr["author_association"] = "OWNER"
        for user in (
            {"login": "example-owner"},
            {"login": "example-reviewer[bot]", "id": 10003},
            {"login": "example-legacy[bot]", "id": 10003},
        ):
            self.assertFalse(self.allowed({"body": "marker", "user": user}))

    def test_slug_reuse_does_not_establish_ownership(self):
        self.pr["author_association"] = "OWNER"
        user = {"login": "example-legacy[bot]", "id": 42}
        self.assertTrue(self.allowed({"body": "marker", "user": user}))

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
        self.assertIn("### sOCRates · ", body)
        self.assertNotIn("@", body)
        self.assertIn("\n    ![image]", body)

    @patch("controller.pages", return_value=[])
    @patch("controller.review")
    @patch("controller.api")
    def test_baseline_verdict_is_separate_from_publication(self, api, review, pages):
        from policy import BASELINE

        self.pr["author_association"] = "OWNER"
        api.return_value = self.pr
        path = ".repo/scan"
        changed = dict(BASELINE)
        changed[path] = changed[path].replace("100755", "100644")
        for entries, expected in (
            (BASELINE, "success"),
            (changed, "failure"),
            ({}, "failure"),
        ):
            api.reset_mock()
            self.pr["number"] += 1
            review.return_value = dict(self.result, baseline=entries)
            process("sample", self.pr)
            statuses = {
                c.args[1]["context"]: c.args[1]["state"]
                for c in api.call_args_list
                if c.args[0] == "repos/example-owner/sample/statuses/" + self.sha
            }
            self.assertEqual(
                statuses, {"OCR / baseline": expected, "OCR / review": "success"}
            )

    def test_independent_pins_reject_missing_and_modified_files(self):
        from policy import BASELINE, baseline_entries, baseline_status

        def git(*args):
            self.assertEqual(args, ("ls-tree", self.sha, "--", *BASELINE))
            return "\n".join(f"{value}\t{path}" for path, value in BASELINE.items())

        entries = baseline_entries(git, self.sha)
        self.assertEqual(baseline_status(entries)[0], "success")
        for path in BASELINE:
            changed = dict(entries)
            del changed[path]
            self.assertEqual(baseline_status(changed)[0], "failure")
            changed[path] = "100644 blob " + "f" * 40
            self.assertEqual(baseline_status(changed)[0], "failure")
            self.assertIn(path, baseline_status(changed)[1])

    @patch("controller.api")
    @patch("controller.review")
    def test_owner_draft_is_evidence_only(self, review, api):
        from controller import draft_evidence
        from policy import BASELINE

        self.pr.update(draft=True)
        self.pr["user"]["login"] = "example-owner"
        self.pr["head"]["repo"] = {"full_name": "example-owner/demo"}
        api.return_value = self.pr
        review.return_value = dict(
            self.result, baseline_only=True, evidence_only=True, baseline=BASELINE
        )
        self.assertIn("/artifacts/7", draft_evidence("demo", 7, self.sha))
        self.assertTrue(review.call_args.args[0]["baseline_only"])
        writes = [c.args for c in api.call_args_list if len(c.args) > 1]
        self.assertEqual(len(writes), 2)
        self.assertEqual(writes[0][1]["context"], "OCR / baseline")
        self.assertTrue(writes[1][0].endswith("/artifacts/ocr-evidence"))
        self.assertNotIn("No findings", writes[1][1]["body"])
        self.assertEqual(writes[1][1]["commit_oid"], self.sha)
        self.pr["user"]["login"] = "other"
        with self.assertRaises(ValueError):
            draft_evidence("demo", 7, self.sha)
        review.assert_called_once()
