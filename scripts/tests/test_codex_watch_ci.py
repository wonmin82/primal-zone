"""원격 Run을 생성하지 않고 감시기의 CI 대상과 조회 실패 계약을 검증한다."""

import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import codex_watch_ci as ci  # noqa: E402

BASE_REPO = {"full_name": "owner/project", "id": 1}
FORK_REPO = {"full_name": "contributor/fork", "id": 2}
HEAD = "a" * 40
BASE = "2" * 40
MERGE = "3" * 40
RUN_PATH = "repos/owner/project/actions/runs/55"
PR_PATH = "repos/owner/project/pulls/7"
RUN = {"id": 55, "workflow_id": 31, "event": "push", "path": ".github/workflows/test.yml",
       "run_attempt": 1, "repository": BASE_REPO, "head_repository": FORK_REPO,
       "head_branch": "feature", "head_sha": HEAD, "status": "completed", "conclusion": "success",
       "pull_requests": []}
PR = {"number": 7, "head": {"ref": "feature", "sha": HEAD, "repo": FORK_REPO},
      "base": {"ref": "main", "sha": BASE, "repo": BASE_REPO}}


class Clock:
    def __init__(self):
        self.now = 100.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def time(self):
        return self.now + 1000


def response(value=None, *, status=200, headers=""):
    return (0 if status == 200 else 1,
            f"HTTP/2.0 {status}\n{headers}Content-Type: application/json\r\n\r\n".encode()
            + json.dumps(value).encode(), b"")


class CIWatchTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        clock_patch = patch.object(ci, "time", self.clock)
        clock_patch.start()
        self.addCleanup(clock_patch.stop)
        self.run = copy.deepcopy(RUN)
        self.pr = copy.deepcopy(PR)
        self.responses = {}
        self.calls = []

    def call(self, argv, budget):
        self.assertEqual(argv[:7], ["gh", "api", "--hostname", "github.com", "--method", "GET", "--include"])
        self.assertLessEqual(budget, ci.QUERY_TIMEOUT)
        self.assertGreater(budget, 0)
        endpoint = argv[-1]
        self.calls.append((self.clock.now, endpoint, budget))
        if self.responses.get(endpoint):
            item = self.responses[endpoint].pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        if endpoint == RUN_PATH:
            return response(self.run)
        if endpoint == PR_PATH:
            return response(self.pr)
        if endpoint.endswith("/pulls?per_page=100"):
            return response([self.pr])
        if endpoint.endswith("/git/ref/pull/7/merge"):
            return response({"ref": "refs/pull/7/merge", "object": {"sha": MERGE}})
        if endpoint.endswith(MERGE):
            return response({"sha": MERGE, "parents": [{"sha": BASE}, {"sha": HEAD}]})
        self.fail(f"허용되지 않는 fixture 호출 {endpoint}")

    def pin(self, **kwargs):
        return ci.pin(self.call, self.clock.now + 30, **{"repo": BASE_REPO["full_name"],
                       "run_id": RUN["id"], "sha": self.run["head_sha"], **kwargs})

    def poll(self, target, *, seconds=135, check=lambda: None):
        return ci.poll(self.call, check, self.clock.now + seconds, target)

    def test_fork_and_merge_require_two_independent_shas_and_actual_pr_link(self):
        self.run.update(head_sha=MERGE, event="pull_request")
        for direct in (False, True):
            with self.subTest(direct=direct):
                self.run["pull_requests"] = [self.pr] if direct else []
                target = self.pin(pr=7, pr_head_sha=HEAD)
                self.assertEqual((target["sha"], target["pr_head_sha"]), (MERGE, HEAD))
                self.assertEqual(target["pr_head_repo"], FORK_REPO["full_name"])
                ci.verify_result(target, ci.verify(self.call, 130, target))
        self.responses[f"repos/owner/project/commits/{MERGE}"] = [
            response({"sha": MERGE, "parents": [{"sha": BASE}]}),
        ]
        with self.assertRaises(ci.TargetChanged):
            self.pin(pr=7, pr_head_sha=HEAD)
        with self.assertRaises(ci.TargetChanged):
            self.pin(pr=7, pr_head_sha=MERGE)

    def test_sha_equality_without_source_and_association_is_insufficient(self):
        self.responses[f"repos/owner/project/commits/{HEAD}/pulls?per_page=100"] = [response([])]
        with self.assertRaises(ci.TargetChanged):
            self.pin(pr=7)
        self.run["head_repository"] = BASE_REPO
        with self.assertRaises(ci.TargetChanged):
            self.pin(pr=7)
        self.run["head_repository"] = FORK_REPO
        self.assertEqual(self.pin(pr=7)["pr_head_sha"], HEAD)

    def test_ambiguous_commit_association_cannot_select_a_pr_trigger(self):
        second = {**self.pr, "number": 8, "base": {**self.pr["base"], "ref": "release"}}
        self.run["event"] = "pull_request"
        with self.assertRaisesRegex(ci.TargetChanged, "--pr.*gh pr checks"):
            self.pin(pr=7)
        self.assertEqual([endpoint for _, endpoint, _ in self.calls], [RUN_PATH, PR_PATH])
        self.run["pull_requests"] = [self.pr, second]
        with self.assertRaisesRegex(ci.TargetChanged, "여러 PR"):
            self.pin(pr=7)
        self.run["pull_requests"] = [self.pr]
        self.assertEqual(self.pin(pr=7)["pr"], 7)

    def test_unattributed_pr_event_can_be_watched_by_run_only(self):
        self.run["event"] = "pull_request"
        target = self.pin()
        result = self.poll(target)
        self.assertEqual((result["status"], result["scope"], result["run"]["pr"]),
                         ("PASSED", "specified_run_only", None))
        self.assertEqual([endpoint for _, endpoint, _ in self.calls], [RUN_PATH, RUN_PATH])

    def test_admission_rejects_explicit_mismatch_and_detects_read_races(self):
        normalized = self.pin(repo="Owner/Project", sha=HEAD.upper(), pr=7, pr_head_sha=HEAD.upper())
        self.assertEqual((normalized["repo"], normalized["sha"], normalized["pr_head_sha"]),
                         (BASE_REPO["full_name"], HEAD, HEAD))
        for wrong in ({"attempt": 2}, {"sha": BASE}, {"run_id": 56}, {"pr_head_sha": HEAD}):
            if wrong == {"run_id": 56}:
                self.responses["repos/owner/project/actions/runs/56"] = [response(self.run)]
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                self.pin(**wrong)
        self.responses[RUN_PATH] = [response(self.run), response({**self.run, "run_attempt": 2})]
        with self.assertRaises(ci.TargetChanged):
            self.pin(pr=7)
        self.responses[PR_PATH] = [response(self.pr), response({**self.pr, "head": {
            **self.pr["head"], "sha": BASE,
        }})]
        with self.assertRaises(ci.TargetChanged):
            self.pin(pr=7)

    def test_current_verification_detects_run_workflow_and_pr_drift(self):
        target = self.pin(pr=7)
        original_run = ci.verify(self.call, 130, target)
        for key, new in (("id", 56), ("run_attempt", 2), ("workflow_id", 32), ("head_sha", BASE),
                         ("path", ".github/workflows/other.yml"), ("event", "workflow_dispatch")):
            with self.subTest(key=key), patch.dict(self.run, {key: new}):
                with self.assertRaises(ci.TargetChanged):
                    ci.verify(self.call, 130, target)
                self.assertEqual(self.poll(target)["status"], "STALE")
        self.pr["head"]["sha"] = BASE
        with self.assertRaises(ci.TargetChanged):
            ci.verify(self.call, 130, target)
        ci.verify_result(target, original_run)
        with self.assertRaises(ValueError):
            ci.verify_result(target, {**original_run, "attempt": True})

    def test_transient_errors_and_a_running_result_can_recover(self):
        target = self.pin()
        self.responses[RUN_PATH] = [
            response({}, status=503), TimeoutError(),
            (1, b"", b"Get api.github.com: dial tcp: lookup api.github.com: no such host"),
            response({}, status=502), response({}, status=503),
            response({**self.run, "status": "in_progress", "conclusion": None}),
        ]
        self.calls.clear()
        self.assertEqual(self.poll(target)["status"], "PASSED")
        self.assertEqual([started for started, _, _ in self.calls], [100, 115, 130, 145, 160, 175, 190])

    def test_rate_limit_respects_server_delay_and_lookup_deadline(self):
        target = self.pin()
        self.calls.clear()
        self.responses[RUN_PATH] = [response({}, status=403, headers="Retry-After: 25\r\n")]
        self.assertEqual(self.poll(target, seconds=26)["status"], "PASSED")
        self.assertEqual([budget for _, _, budget in self.calls], [10, 1])
        self.calls.clear()
        self.responses[RUN_PATH] = [response({}, status=403, headers="X-RateLimit-Remaining: 0\r\n"
                                            "X-RateLimit-Reset: 1200\r\n")]
        start = self.clock.now
        outcome = self.poll(target, seconds=20)
        self.assertEqual((outcome["status"], outcome["query_error"], outcome["exit_code"]),
                         ("ERROR", "rate_limit", None))
        self.assertEqual([started for started, _, _ in self.calls], [start])
        self.assertEqual(self.clock.now, start + 20)

    def test_auth_and_malformed_errors_fail_immediately(self):
        target = self.pin()
        for error, category in (
            (response({}, status=401), "authorization"),
            (response({}, status=403), "authorization"),
            (response({**self.run, "status": ["completed"]}), "response"),
        ):
            with self.subTest(category=category):
                self.responses[RUN_PATH] = [error]
                self.calls.clear()
                outcome = self.poll(target)
                self.assertEqual((outcome["status"], outcome["query_error"], outcome["exit_code"]),
                                 ("ERROR", category, None))
                self.assertEqual(len(self.calls), 1)

    def test_persistent_transient_error_uses_remaining_deadline(self):
        target = self.pin()
        self.responses[RUN_PATH] = [response({}, status=503)] * 6
        self.calls.clear()
        outcome = self.poll(target, seconds=76)
        self.assertEqual((outcome["status"], outcome["query_error"], outcome["exit_code"]),
                         ("ERROR", "server", None))
        self.assertIn("감시 기한", outcome["error"])
        self.assertEqual([started for started, _, _ in self.calls], [100, 115, 130, 145, 160, 175])
        self.assertEqual(self.calls[-1][2], 1)
        self.assertEqual(self.clock.now, 176)

    def test_retry_does_not_adopt_changed_attempt(self):
        target = self.pin()
        self.responses[RUN_PATH] = [response({}, status=503),
                                    response({**self.run, "run_attempt": 2})]
        self.calls.clear()
        outcome = self.poll(target)
        self.assertEqual((outcome["status"], outcome["attempt"]), ("STALE", 1))
        self.assertEqual([started for started, _, _ in self.calls], [100, 115])

    def test_distinguishes_remote_conclusions_and_local_budget(self):
        target = self.pin()
        for conclusion, state in (("failure", "FAILED"), ("cancelled", "CANCELLED"),
                                  ("timed_out", "TIMED_OUT"), ("neutral", "ERROR")):
            with self.subTest(conclusion=conclusion), patch.dict(self.run, {"conclusion": conclusion}):
                self.assertEqual(self.poll(target)["status"], state)
        with patch.dict(self.run, {"status": "in_progress", "conclusion": None}):
            result = self.poll(target, seconds=5)
            self.assertEqual((result["status"], result["exit_code"]), ("TIMED_OUT", None))
        self.calls.clear()
        with self.assertRaises(ci.QueryError):
            ci.verify(self.call, self.clock.now, target)
        self.assertEqual(self.calls, [])

    def test_cancel_interrupts_poll_sleep_without_remote_mutation(self):
        target = self.pin()
        self.calls.clear()

        def cancel():
            if self.clock.now >= 101:
                raise InterruptedError("fixture cancel")

        for response_value in (response({**self.run, "status": "in_progress", "conclusion": None}),
                               response({}, status=429, headers="Retry-After: 25\r\n")):
            self.clock.now = 100
            self.calls.clear()
            self.responses[RUN_PATH] = [response_value]
            with self.assertRaises(InterruptedError):
                self.poll(target, check=cancel)
            self.assertEqual(len(self.calls), 1)

    def test_release_dispatch_does_not_require_an_allowlist_or_pr_lookup(self):
        self.run.update(event="workflow_dispatch", path=".github/workflows/release-validation.yml",
                        head_repository=None, head_branch=None)
        result = self.poll(self.pin())
        self.assertEqual(result["status"], "PASSED")
        self.assertEqual(result["scope"], "specified_run_only")
        self.assertEqual([endpoint for _, endpoint, _ in self.calls], [RUN_PATH, RUN_PATH])
