"""게임 서버나 새 CI Run 없이 감시기의 소유권·결과 계약을 검증한다."""

import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import codex_wait as cli  # noqa: E402
import codex_watch as worker  # noqa: E402
import smoke_harness  # noqa: E402

FAKE_DEV = '''import json, os, pathlib, subprocess, sys, time
root = pathlib.Path.cwd()
action = os.environ.get("WATCH_TEST_ACTION", "success")
print("fixture output", flush=True)
if action == "handshake":
    deadline = time.monotonic() + 3
    while not (root / "work" / "parent-exited").exists():
        if time.monotonic() >= deadline:
            raise RuntimeError("fixture parent did not return")
        time.sleep(0.005)
if action in ("sleep", "tree"):
    if action == "tree":
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"],
                                 start_new_session=sys.platform.startswith("linux"))
        marker = root / "work" / "child.tmp"
        marker.write_text(json.dumps({"pid": child.pid}))
        marker.replace(root / "work" / "child.json")
    time.sleep(30)
if action == "stale":
    (root / "source.py").write_text("changed = True\\n")
sys.exit(7 if action == "failure" else 0)
'''


def until(condition, timeout=3):
    deadline = time.monotonic() + timeout
    while True:
        value = condition()
        if value:
            return value
        if time.monotonic() >= deadline:
            raise AssertionError("짧은 fixture 완료 제한시간 초과")
        time.sleep(0.005)


class WatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template_directory = tempfile.TemporaryDirectory(prefix="primal-watch-template-")
        cls.addClassCleanup(cls.template_directory.cleanup)
        cls.template = Path(cls.template_directory.name).resolve()
        (cls.template / "scripts").mkdir()
        (cls.template / "scripts" / "dev.py").write_text(FAKE_DEV, encoding="utf-8")
        (cls.template / "source.py").write_text("original = True\n")
        (cls.template / ".gitignore").write_text("work/\n")
        # 복사 중 .git/objects/maintenance.lock이 사라지는 background 경합을
        # 테스트 전용 저장소에서만 차단한다. 사용자/프로젝트 설정은 바꾸지 않는다.
        for args in (["init", "-q"], ["config", "--local", "maintenance.auto", "false"],
                     ["config", "--local", "gc.auto", "0"], ["add", "."],
                     ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                                                       "commit", "-qm", "fixture"]):
            subprocess.run(["git", "-C", str(cls.template), *args], capture_output=True, check=True)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="primal-watch-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        shutil.copytree(self.template, self.root, dirs_exist_ok=True)
        (self.root / "work").mkdir()
        self.jobs = []
        self.addCleanup(self.stop_jobs)

    def stop_jobs(self):
        for job_id in self.jobs:
            value = cli.cancel(self.root, job_id)
            if value.get("cancel_requested"):
                until(lambda: cli.status(self.root, job_id)["status"] in worker.TERMINAL)
            process = cli._workers.pop(job_id, None)
            if process is not None:
                process.wait(timeout=3)
            else:
                final = cli.status(self.root, job_id)
                if final.get("worker_pid"):
                    until(lambda: not worker.identity_alive(final["worker_pid"], final.get("worker_identity")))

    def request(self, **options):
        return cli.validate_request(self.root, kind="local", **options)

    def launch(self, action="success", **options):
        with patch.dict(os.environ, WATCH_TEST_ACTION=action):
            result = cli.start(self.request(**options))
        self.jobs.append(result["job_id"])
        return result

    def completed(self, job_id):
        # 결과가 파일 확인과 status 사이에 기록돼도 직접 시작한 Worker를 먼저 회수한다.
        # 이전 Worker가 좀비로 남으면 다음 조회의 waitid가 자식 부재를 입증할 수 없다.
        process = cli._workers.get(job_id)
        if process is not None:
            process.wait(timeout=3)

        def terminal():
            value = cli.status(self.root, job_id)
            return value if value["status"] in worker.TERMINAL else None

        return until(terminal)

    def saved_job(self, request):
        job_id = os.urandom(16).hex()
        directory = worker.job_directory(self.root, job_id)
        directory.mkdir()
        request = {**request, "job_id": job_id, "nonce": os.urandom(16).hex(),
                   "ready_deadline": time.monotonic() + 5}
        worker.store.prepare_job(directory, request)
        self.assertIsNone(worker.store.reserve(directory, request))
        return directory, request

    def test_t01_local_success_ready_independent_and_result(self):
        self.assertEqual(subprocess.check_output(["git", "-C", str(self.root), "config", "--local", "--get", "maintenance.auto"]).strip(), b"false")
        self.assertEqual(subprocess.check_output(["git", "-C", str(self.root), "config", "--local", "--get", "gc.auto"]).strip(), b"0")
        with patch.dict(os.environ, WATCH_TEST_ACTION="handshake", PYTHONUTF8="1"):
            parent = subprocess.run([sys.executable, str(ROOT / "scripts" / "codex_wait.py"),
                                     "local", "--parallel", "2", "tests.selected"],
                                    cwd=self.root, capture_output=True, text=True, encoding="utf-8", timeout=3, check=True)
        result = json.loads(parent.stdout)
        self.jobs.append(result["job_id"])
        self.assertTrue(result["ready"])
        directory = worker.job_directory(self.root, result["job_id"])
        request = worker.read_json(directory / "request.json")
        self.assertNotIn("parent_pid", request)
        self.assertEqual(cli.status(self.root, result["job_id"])["status"], "RUNNING")
        (self.root / "work" / "parent-exited").touch()
        final = self.completed(result["job_id"])
        self.assertEqual((final["status"], final["exit_code"]), ("PASSED", 0))
        self.assertEqual(final["target"]["python"], sys.executable)
        self.assertEqual(final["target"]["labels"], ["tests.selected"])
        self.assertTrue(final["cleanup_verified"])
        self.assertTrue(all((directory / file).is_file() for file in
                            ("request.json", "state.json", "result.json", "output.log", "worker.lock")))
        request = worker.read_json(directory / "request.json")
        self.assertEqual(request["parallel"], 2)
        self.assertEqual(request["labels"], ["tests.selected"])
        self.assertNotEqual(request["job_id"], request["nonce"])
        self.assertIn("fixture output", (directory / "output.log").read_text())
        self.assertEqual(final["notification"]["status"], "NOT_REQUESTED")
        # macOS 커널 호출의 모의 계약 검증이며 실환경 PASS가 아니다.
        directory, request = self.saved_job(self.request())
        anchor = Mock(pid=4321, returncode=0)
        anchor.poll.return_value = None
        with patch("codex_watch.subprocess.Popen", return_value=anchor) as spawn, \
                patch("codex_watch.process_identity", return_value="born"), \
                patch("codex_watch.os.getpgid", return_value=4321, create=True), \
                patch("codex_watch.os.getsid", return_value=4321, create=True):
            group = worker.MacGroup(directory, request, ["fixture"], None, None)
            self.assertTrue(spawn.call_args.kwargs["start_new_session"])
            self.assertTrue(group.owned())
        worker.atomic_json(group.path / "exit.json", {"nonce": group.boundary["nonce"], "exit_code": 0})
        self.assertEqual(group.result(), 0)
        self.assertIsNone(anchor.poll())
        with patch.object(group, "owned", return_value=True), patch("codex_watch.clean_anchored_group", return_value=True), \
                patch("codex_watch.signal.SIGKILL", 9, create=True):
            self.assertTrue(group.cleanup(time.monotonic() + 5))
        self.assertTrue((group.path / "release").exists())
        if os.name == "posix":
            with self.subTest(platform="POSIX supervisor kernel contract"):
                worker.store.release_reservation(directory, request)
                directory, request = self.saved_job(self.request())
                child_path = directory / "child.json"
                program = ("import subprocess,sys,pathlib,json; "
                           "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)']); "
                           f"pathlib.Path({str(child_path)!r}).write_text(json.dumps(p.pid))")
                with (directory / "output.log").open("ab") as output:
                    group = worker.MacGroup(directory, request, [sys.executable, "-c", program], output, output)
                    try:
                        until(lambda: group.result() is not None)
                        self.assertEqual(group.result(), 0)
                        self.assertTrue(group.owned())
                        child_pid = json.loads(child_path.read_text())
                        self.assertTrue(group.cleanup(time.monotonic() + 5))
                        self.assertIsNone(worker.process_identity(child_pid))
                    finally:
                        if group.process.poll() is None:
                            group.cleanup(time.monotonic() + 5)

    def test_wait_cli_recovers_original_job_without_notification(self):
        script = ROOT / "scripts" / "codex_wait.py"
        for action, expected, test_code in (("success", "PASSED", 0), ("failure", "FAILED", 7),
                                            ("stale", "STALE", 0)):
            with self.subTest(action=action):
                job = self.launch(action=action, labels=[action])
                waited = subprocess.run([sys.executable, str(script), "wait", job["job_id"], "--timeout", "5"],
                                        cwd=self.root, capture_output=True, text=True, timeout=8)
                self.assertEqual(waited.returncode, int(expected != "PASSED"), waited.stdout)
                result = json.loads(waited.stdout)
                self.assertEqual(result["job_id"], job["job_id"])
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["exit_code"], test_code)
                self.assertEqual(result["notification"]["status"], "NOT_REQUESTED")
                cli._workers[job["job_id"]].wait(timeout=3)

    def test_wait_limit_leaves_job_running_for_next_wait(self):
        job = self.launch(action="handshake")
        waited = subprocess.run([sys.executable, str(ROOT / "scripts" / "codex_wait.py"),
                                 "wait", job["job_id"], "--timeout", "0.01"],
                                cwd=self.root, capture_output=True, text=True, timeout=5)
        self.assertEqual(waited.returncode, 1, waited.stderr)
        observed = json.loads(waited.stdout)
        self.assertEqual(observed["job_id"], job["job_id"])
        self.assertEqual(observed["status"], "RUNNING")
        self.assertTrue(observed["wait_expired"])
        self.assertEqual(cli.status(self.root, job["job_id"])["status"], "RUNNING")
        self.assertFalse((worker.job_directory(self.root, job["job_id"]) / "cancel").exists())
        (self.root / "work" / "parent-exited").touch()
        cli._workers[job["job_id"]].wait(timeout=3)
        result = cli.wait_for_result(self.root, job["job_id"], 5)
        self.assertEqual(result["status"], "PASSED")
        self.assertEqual(result["exit_code"], 0)

    def test_unknown_wait_and_final_result_take_precedence(self):
        launched = self.launch(action="handshake")
        job_id = launched["job_id"]
        directory = worker.job_directory(self.root, job_id)
        with patch("codex_watch_store.observe_lease", return_value="UNKNOWN"):
            result = cli.wait_for_result(self.root, job_id, 0.02)
            self.assertEqual((result["status"], result["wait_expired"], result["reservation"]),
                             ("UNKNOWN", True, "HELD"))
            self.assertFalse((directory / "cancel").exists())
            (self.root / "work" / "parent-exited").touch()
            self.assertEqual(self.completed(job_id)["status"], "PASSED")
        original = (directory / "result.json").read_bytes()
        (self.root / "source.py").write_text("original = False\n")
        result = cli.status(self.root, job_id)
        self.assertEqual((result["status"], result["original_status"], result["validation"]),
                         ("STALE", "PASSED", "MISMATCH"))
        self.assertEqual((directory / "result.json").read_bytes(), original)

    def test_t02_failure_and_worker_start_error_are_not_success(self):
        launched = self.launch("failure")
        final = self.completed(launched["job_id"])
        self.assertEqual((final["status"], final["exit_code"], final["test_status"]), ("FAILED", 7, "FAILED"))
        request = self.request(command="smoke")
        with patch("codex_wait.subprocess.Popen", side_effect=FileNotFoundError("fixture startup error")):
            failed = cli.start(request)
        self.assertEqual(failed["status"], "ERROR")
        self.assertEqual(cli.status(self.root, failed["job_id"])["phase"], "worker_start")
        with self.assertRaises(ValueError):
            self.request(labels=["--settings=production"])
        invalid = self.request()
        invalid["command"] = "setup"
        with self.assertRaises(ValueError):
            cli.start(invalid)
        owned, request = self.saved_job(self.request())
        execution = worker.Execution(owned, request)
        failed_cleanup = Mock()
        failed_cleanup.result.return_value = 0
        failed_cleanup.cleanup.return_value = False
        with patch("codex_watch.MacGroup", return_value=failed_cleanup):
            with self.assertRaisesRegex(RuntimeError, "정리 미확인"):
                execution.run_mac(["fixture"])
        self.assertEqual(execution.last_exit_code, 0)

    def test_t04_timeout_cancel_owned_tree_and_other_process_protection(self):
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        self.addCleanup(lambda: (other.terminate(), other.wait(timeout=3)) if other.poll() is None else None)
        # Worker 초기화 자체를 재는 대신 자식 생성 후 트리 정리를 관측한다.
        # Windows에서 0.5초는 실제 fixture 자식 시작 전 만료될 수 있다.
        for timeout, expected in ((2, "TIMED_OUT"), (10, "CANCELLED")):
            with self.subTest(expected=expected):
                child_file = self.root / "work" / "child.json"
                child_file.unlink(missing_ok=True)
                launched = self.launch("tree", timeout=timeout)
                until(child_file.exists)
                child = json.loads(child_file.read_text())["pid"]
                self.assertIsNotNone(worker.process_identity(child))
                if expected == "CANCELLED":
                    self.assertTrue(cli.cancel(self.root, launched["job_id"])["cancel_requested"])
                final = self.completed(launched["job_id"])
                self.assertEqual(final["status"], expected, final)
                cli._workers[launched["job_id"]].wait(timeout=3)
                self.assertIsInstance(final["exit_code"], int)
                self.assertTrue(final["cleanup_verified"])
                self.assertIsNone(worker.process_identity(child))
                self.assertIsNone(other.poll())
        anchor, child = 4321, 4322
        with patch("codex_watch.group_processes", side_effect=[[(anchor, 1, anchor, "S"), (child, anchor, anchor, "S")],
                                                              [(anchor, 1, anchor, "S")]]), \
                patch("codex_watch.process_identity", return_value="born"), \
                patch("codex_watch.identity_alive", return_value=True), \
                patch("codex_watch.os.getpgid", return_value=anchor, create=True), \
                patch("codex_watch.os.getsid", return_value=anchor, create=True), \
                patch("codex_watch.os.killpg", create=True) as terminate_group, \
                patch("codex_watch.os.kill") as kill_pid, patch("codex_watch.signal.SIGKILL", 9, create=True):
            self.assertTrue(worker.clean_anchored_group(anchor, lambda: True, time.monotonic() + 5))
            terminate_group.assert_called_once_with(anchor, worker.signal.SIGTERM)
            kill_pid.assert_called_once_with(child, 9)
        with patch("codex_watch.os.killpg", create=True) as terminate_group:
            self.assertFalse(worker.clean_anchored_group(anchor, lambda: False, time.monotonic() + 5))
            terminate_group.assert_not_called()
        group = worker.MacGroup.__new__(worker.MacGroup)
        group.process = Mock(pid=anchor)
        group.escaped = False
        with patch.object(group, "owned", return_value=True), \
                patch("codex_watch.group_processes", return_value=[(anchor, 1, anchor, "S"), (child, anchor, 999, "S")]), \
                patch("codex_watch.os.getsid", return_value=999, create=True):
            with self.assertRaisesRegex(RuntimeError, "이탈"):
                group.observe()
            self.assertTrue(group.escaped)
        directory, request = self.saved_job(self.request())
        boundary_path = directory / ("execution-" + "a" * 32) / "boundary.json"
        boundary_path.parent.mkdir()
        value = {"repository": str(self.root), "job_id": request["job_id"], "execution_id": boundary_path.parent.name,
                 "nonce": "b" * 32, "pgid": anchor, "sid": anchor, "anchor_pid": anchor,
                 "anchor_identity": "born", "worker_pid": os.getpid(), "worker_identity": "parent",
                 "request_nonce": request["nonce"], "checkout_identity": request["checkout_identity"]}
        worker.atomic_json(boundary_path, value)
        environment = {"PRIMAL_CODEX_WATCH_BOUNDARY": str(boundary_path), "PRIMAL_CODEX_WATCH_NONCE": "b" * 32}
        with patch("codex_watch.sys", Mock(wraps=sys, platform="darwin")), patch("codex_watch.identity_alive", return_value=True), \
                patch("codex_watch.os.getpgid", return_value=anchor, create=True), \
                patch("codex_watch.os.getsid", return_value=anchor, create=True), \
                patch("codex_watch.Path.cwd", return_value=self.root):
            self.assertEqual(worker.boundary_from_environment(environment), value)
            for marker_nonce, environment_nonce in ((None, None), ("", ""), ("invalid", "invalid"),
                                                     ("b" * 32, None), (None, "b" * 32), ("b" * 32, "c" * 32)):
                with self.subTest(marker_nonce=marker_nonce, environment_nonce=environment_nonce):
                    marker = {key: item for key, item in value.items() if key != "nonce"}
                    env = {key: item for key, item in environment.items() if key != "PRIMAL_CODEX_WATCH_NONCE"}
                    if marker_nonce is not None:
                        marker["nonce"] = marker_nonce
                    if environment_nonce is not None:
                        env["PRIMAL_CODEX_WATCH_NONCE"] = environment_nonce
                    worker.atomic_json(boundary_path, marker)
                    with self.assertRaisesRegex(RuntimeError, "불일치"):
                        worker.boundary_from_environment(env)
            worker.atomic_json(boundary_path, value)
            with patch("codex_watch.os.getsid", return_value=999):
                with self.assertRaisesRegex(RuntimeError, "불일치"):
                    worker.boundary_from_environment(environment)
            with patch("codex_watch.read_json") as read:
                with self.assertRaisesRegex(RuntimeError, "경로 오류"):
                    worker.boundary_from_environment({**environment, "PRIMAL_CODEX_WATCH_BOUNDARY": str(self.root / "secret.json")})
                read.assert_not_called()
        harness = smoke_harness.Harness("quick")
        parent = ROOT / "work/smoke"
        parent.mkdir(parents=True, exist_ok=True)
        directory = self.enterContext(tempfile.TemporaryDirectory(dir=parent))
        harness.run_dir = Path(directory).resolve()
        harness.env = smoke_harness.smoke_environment(harness.run_dir, "quick", {})
        smoke_harness.bind_database(harness.run_dir, harness.env)
        boundary = {"pgid": anchor, "sid": anchor}
        posix = Mock(wraps=os)
        posix.name = "posix"
        posix.getpgid = Mock(return_value=anchor)
        posix.getsid = Mock(return_value=anchor)
        posix.killpg = Mock()
        processes = [Mock(pid=4322), Mock(pid=4323)]
        for process in processes:
            process.returncode = None
            process.poll.side_effect = lambda item=process: item.returncode
            process.terminate.side_effect = lambda item=process: setattr(item, "returncode", -15)
        with patch("smoke_harness.os", posix), patch("smoke_harness.boundary_from_environment", return_value=boundary), \
                patch("smoke_harness.process_identity", return_value="born"), \
                patch("smoke_harness.identity_alive", return_value=True), \
                patch("smoke_harness.subprocess.Popen", side_effect=processes) as spawn:
            harness.start()
            self.assertTrue(all(not call.kwargs["start_new_session"] for call in spawn.call_args_list))
            harness.stop()
            posix.killpg.assert_not_called()
            for process in processes:
                process.terminate.assert_called_once_with()
        harness.processes.clear()
        harness.handles.clear()
        with patch("smoke_harness.os", posix), patch("smoke_harness.boundary_from_environment", return_value=None), \
                patch("smoke_harness.subprocess.Popen", side_effect=processes) as spawn:
            harness.start()
            self.assertTrue(all(call.kwargs["start_new_session"] for call in spawn.call_args_list))
        for handle in harness.handles:
            handle.close()

    @unittest.skipUnless(sys.platform == "darwin", "macOS Native Supervisor 검사")
    def test_expired_supervisor_does_not_start_command(self):
        directory, request = self.saved_job(self.request())
        marker = directory / "unexpected-command"
        program = f"from pathlib import Path; Path({str(marker)!r}).touch()"
        execution = directory / ("execution-" + "a" * 32)
        execution.mkdir()
        worker.atomic_json(execution / "command.json", {"deadline": time.monotonic() - 1,
                            "honour_cancel": False, "repository": request["repository"],
                            "args": [sys.executable, "-c", program]})
        subprocess.run([sys.executable, str(ROOT / "scripts/codex_watch.py"), "--supervisor", str(execution)],
                       check=True, timeout=5, start_new_session=True)
        self.assertFalse((execution / "boundary.json").exists())
        self.assertFalse(marker.exists())

    def test_auxiliary_timeout_reaps_owned_child(self):
        marker = self.root / "work" / "aux-child"
        program = ("import pathlib, subprocess, sys, time; "
                   "child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)']); "
                   f"pathlib.Path({str(marker)!r}).write_text(str(child.pid)); time.sleep(30)")
        request = {"repository": str(self.root)}
        with worker.auxiliary_execution(request, time.monotonic() + 8) as execution:
            with self.assertRaises(TimeoutError):
                worker.call_bounded(execution, [sys.executable, "-c", program], 0.8)
            self.assertTrue(execution.cleanup_verified)
        self.assertIsNone(worker.process_identity(int(marker.read_text())))

    def test_r32_failed_revalidation_keeps_boundary_and_original_result(self):
        directory, request = self.saved_job(self.request())
        job_id = request["job_id"]
        worker.write_result(directory, request, {
            "status": "PASSED", "exit_code": 0, "ready": True, "cleanup_verified": True,
            "test_status": "PASSED", "final_baseline": request["baseline"],
        }, time.monotonic())
        before = (directory / "result.json").read_bytes()
        boundary = self.root / "work" / "fixture-query"
        boundary.mkdir()

        def fail_query(execution):
            execution.process = Mock(pid=123, returncode=None)
            execution.tree = worker.LinuxTree()
            execution.cleanup_remaining = 0
            raise TimeoutError("private response")

        with patch("codex_watch.tempfile.mkdtemp", return_value=str(boundary)), \
                patch("codex_watch.WindowsJob", return_value=None), \
                patch("codex_watch.snapshot", side_effect=fail_query):
            result = cli.status(self.root, job_id)
        self.assertEqual((result["status"], result["original_status"], result["validation"]),
                         ("ERROR", "PASSED", "UNVERIFIED"))
        self.assertIn(str(boundary), result["reason"])
        self.assertIn("TimeoutError", result["reason"])
        self.assertNotIn("private response", result["reason"])
        report = worker.read_json(boundary / "cleanup.json")
        self.assertTrue(report["cleanup_deadline_reached"])
        self.assertIsNone(report["direct_child"]["popen_returncode"])
        self.assertEqual((directory / "result.json").read_bytes(), before)
        self.assertEqual(worker.store.reservation_status(directory, request), "HELD")

    def test_r32_failure_to_write_diagnostic_or_remove_directory_is_not_success(self):
        for cleanup_verified in (True, False):
            with self.subTest(cleanup_verified=cleanup_verified):
                boundary = self.root / "work" / f"fixture-cleanup-{cleanup_verified}"
                boundary.mkdir()
                with patch("codex_watch.tempfile.mkdtemp", return_value=str(boundary)), \
                        patch("codex_watch.WindowsJob", return_value=None), \
                        patch("codex_watch.atomic_json", side_effect=PermissionError), \
                        patch("codex_watch.shutil.rmtree", side_effect=PermissionError):
                    with self.assertRaisesRegex(RuntimeError, f"TimeoutError.*{re.escape(str(boundary))}"):
                        with worker.auxiliary_execution({"repository": str(self.root)}, time.monotonic() + 5) as execution:
                            if not cleanup_verified:
                                execution.process = Mock(pid=123, returncode=None)
                                execution.tree = worker.LinuxTree()
                                execution.cleanup_remaining = 0
                            raise TimeoutError("private response")
                self.assertTrue(boundary.exists())
                self.assertFalse((boundary / "cleanup.json").exists())

    def test_r32_normal_auxiliary_query_removes_boundary(self):
        with worker.auxiliary_execution({"repository": str(self.root)}, time.monotonic() + 5) as execution:
            directory = execution.directory
            code, output, _ = execution.run([sys.executable, "-c", "print('query-ok')"], capture=True)
            self.assertEqual((code, output.strip()), (0, b"query-ok"))
        self.assertFalse(directory.exists())

    def test_ready_job_cannot_be_taken_over_after_worker_exit(self):
        directory, request = self.saved_job(self.request())
        worker.atomic_json(directory / "state.json", {"job_id": request["job_id"], "nonce": request["nonce"],
                                                      "ready": True})
        self.assertEqual(cli.status(self.root, request["job_id"])["status"], "INTERRUPTED")
        with self.assertRaises(ValueError):
            worker.run_worker(self.root, request["job_id"])
        self.assertFalse((directory / "result.json").exists())
        self.assertTrue(worker.store.owns_reservation(directory, request))

    def test_t05_notification_support_failure_once_and_result_first(self):
        directory = self.root / "work"
        request = {"job_id": "a" * 32, "thread": "fixture-thread"}
        result = {"status": "FAILED", "exit_code": 7, "elapsed_seconds": 0.1}
        worker.atomic_json(directory / "result.json", result)
        for supported, code, expected in ((False, 0, "UNSUPPORTED"), (True, 0, "ACCEPTED_UNCONFIRMED"), (True, 1, "FAILED")):
            (directory / "notification.json").unlink(missing_ok=True)

            def invoke(args, **kwargs):
                self.assertEqual(worker.read_json(directory / "result.json"), result)
                if "--help" in args:
                    return (0 if supported else 2), b"--thread --message", b""
                message = args[args.index("--message") + 1]
                self.assertNotIn("fixture output", message)
                self.assertIn("exit_code=7", message)
                return code, b"", b""

            guard = Mock()
            guard.run.side_effect = invoke
            guard.cleanup.return_value = True
            with patch("codex_watch.sys.platform", "darwin"), patch("codex_watch.shutil.which", return_value="fixture-codex"), patch("codex_watch.Execution", return_value=guard) as factory:
                worker.notify(directory, request, result, execution=Mock(windows_job=None))
                count = guard.run.call_count
                worker.notify(directory, request, result, execution=Mock(windows_job=None))
                self.assertEqual(guard.run.call_count, count)
                self.assertFalse(factory.call_args.kwargs["honour_cancel"])
            notification = worker.read_json(directory / "notification.json")
            self.assertEqual(notification["status"], expected)
            self.assertEqual(notification["session_resumed"], "UNVERIFIED")
            self.assertTrue(notification["cleanup_verified"])
        (directory / "notification.json").unlink(missing_ok=True)
        guard.run.side_effect = [ (0, b"--thread --message", b""), worker.StopRequested("TIMED_OUT")]
        with patch("codex_watch.shutil.which", return_value="fixture-codex"), patch("codex_watch.Execution", return_value=guard):
            worker.notify(directory, request, result, execution=Mock(windows_job=None))
        self.assertEqual(worker.read_json(directory / "notification.json")["status"], "FAILED")
        self.assertEqual(worker.read_json(directory / "result.json"), result)

    def test_r24_fast_completion_is_receipt_and_completed_cancel_is_noop(self):
        for actual, exit_code in (("PASSED", 0), ("FAILED", 7)):
            with self.subTest(actual=actual):
                prepared = self.request()

                def complete(request, directory):
                    worker.write_result(directory, request, {
                        "status": actual, "exit_code": exit_code, "ready": True, "cleanup_verified": True,
                        "test_status": actual, "final_baseline": request["baseline"],
                    }, time.monotonic())

                def invoke(*args):
                    with patch("codex_wait.Path.cwd", return_value=self.root), patch("builtins.print") as output:
                        code = cli.main(list(args))
                    return code, json.loads(output.call_args.args[0])

                with patch("codex_wait.validate_request", return_value=prepared), \
                        patch("codex_wait.spawn_worker", side_effect=complete):
                    code, receipt = invoke("local")
                job_id = receipt["job_id"]
                directory = worker.job_directory(self.root, job_id)
                frozen = (directory / "result.json").read_bytes()
                self.assertEqual(code, 0)
                self.assertNotEqual(receipt["status"], "PASSED")
                self.assertTrue(receipt["accepted"])
                self.assertEqual(receipt["original_status"], actual)
                if actual == "PASSED":
                    self.assertEqual(receipt["validation"], "NOT_CHECKED")
                    self.assertEqual(invoke("status", job_id)[1]["status"], "PASSED")
                    self.assertEqual(invoke("wait", job_id)[0], 0)
                reused = cli.start({**prepared, "thread": "another-thread"})
                self.assertEqual(reused["job_id"], job_id)
                self.assertTrue(reused["duplicate"])
                self.assertTrue(reused["accepted"])
                self.assertNotEqual(reused["status"], "PASSED")
                if actual == "PASSED":
                    (self.root / "source.py").write_text("changed = True\n")
                    with self.assertRaises(ValueError):
                        cli.start(self.request())
                    self.assertEqual(invoke("wait", job_id)[1]["status"], "STALE")
                cancelled, result = invoke("cancel", job_id)
                self.assertEqual(cancelled, int(exit_code != 0))
                self.assertTrue(result["already_completed"])
                self.assertFalse(result["cancel_requested"])
                self.assertNotEqual(result["status"], "PASSED")
                self.assertFalse((directory / "cancel").exists())
                self.assertEqual((directory / "result.json").read_bytes(), frozen)
                worker.store.release_reservation(directory, worker.read_json(directory / "request.json"))

    def test_r24_cancel_does_not_leave_marker_when_result_wins_race(self):
        directory, request = self.saved_job(self.request())
        job_id = request["job_id"]
        touch = Path.touch

        def publish_before_touch(path, **options):
            worker.write_result(directory, request, {
                "status": "PASSED", "exit_code": 0, "ready": True, "cleanup_verified": True,
                "test_status": "PASSED", "final_baseline": request["baseline"],
            }, time.monotonic())
            touch(path, **options)

        with patch.object(Path, "touch", autospec=True, side_effect=publish_before_touch):
            response = cli.cancel(self.root, job_id)
        self.assertTrue(response["already_completed"])
        self.assertFalse(response["cancel_requested"])
        self.assertEqual(response["status"], "COMPLETED")
        self.assertFalse((directory / "cancel").exists())
        worker.store.release_reservation(directory, request)

    def test_r24_completed_ci_receipt_preserves_result_when_current_target_changes(self):
        target = {
            "repo": "fixture/project", "repository_id": 1, "run_id": 2, "attempt": 1,
            "sha": "a" * 40, "workflow_id": 3, "workflow_path": ".github/workflows/ci.yml",
            "event": "push", "head_repository": "fixture/project", "head_repository_id": 1,
            "head_branch": "main", "pr": None, "pr_head_sha": None, "pr_base_ref": None,
            "pr_head_ref": None, "pr_head_repo": None, "pr_head_repo_id": None,
        }
        with patch("codex_watch_ci.pin", return_value=target):
            prepared = cli.validate_request(self.root, kind="ci", repo=target["repo"],
                                            run_id=target["run_id"], sha=target["sha"])
        directory, request = self.saved_job(prepared)
        worker.write_result(directory, request, {
            "status": "PASSED", "exit_code": 0, "ready": True, "cleanup_verified": True,
            "run": {**target, "status": "completed", "conclusion": "success"},
        }, time.monotonic())
        job_id = request["job_id"]
        before = (directory / "result.json").read_bytes()
        with patch("codex_watch_ci.verify", side_effect=worker.ci.TargetChanged("Attempt 변경")) as verify:
            receipt = cli.start(prepared)
            self.assertEqual((receipt["status"], receipt["validation"]), ("COMPLETED", "NOT_CHECKED"))
            self.assertTrue(receipt["accepted"])
            verify.assert_not_called()
            self.assertEqual(cli.wait_for_result(self.root, job_id, 3)["status"], "STALE")
        with patch("codex_watch_ci.verify", side_effect=worker.ci.QueryError("조회 불가")):
            failed = cli.status(self.root, job_id)
        self.assertEqual((failed["status"], failed["original_status"], failed["validation"]),
                         ("ERROR", "PASSED", "UNVERIFIED"))
        self.assertEqual((directory / "result.json").read_bytes(), before)

    def test_t06_recovery_stale_corruption_duplicates_and_ready_timeout(self):
        stale = self.launch("stale")
        value = self.completed(stale["job_id"])
        self.assertEqual((value["status"], value["test_status"], value["exit_code"]), ("STALE", "PASSED", 0))
        with patch("codex_wait.Path.cwd", return_value=self.root), patch("builtins.print"):
            self.assertEqual(cli.main(["status", stale["job_id"]]), 1)
        directory = worker.job_directory(self.root, stale["job_id"])
        original_request = worker.read_json(directory / "request.json")
        for missing in ("nonce", "reservation_key", "kind", "python", "baseline", "ready_timeout", "schema_version"):
            bad = {name: value for name, value in original_request.items() if name != missing}
            worker.atomic_json(directory / "request.json", bad)
            self.assertEqual(cli.status(self.root, stale["job_id"])["status"], "ERROR", missing)
        worker.atomic_json(directory / "request.json", original_request)
        worker.atomic_json(directory / "result.json", {**value, "status": "PASSED", "exit_code": None})
        self.assertEqual(cli.status(self.root, stale["job_id"])["status"], "ERROR")
        (directory / "result.json").write_text("broken")
        self.assertEqual(cli.status(self.root, stale["job_id"])["status"], "ERROR")
        (directory / "result.json").unlink()
        self.assertEqual(cli.status(self.root, stale["job_id"])["status"], "INTERRUPTED")
        self.assertEqual(cli.status(self.root, "../../outside")["status"], "ERROR")
        worker.atomic_json(directory / "state.json", {"ready": True})
        self.assertEqual(cli.status(self.root, stale["job_id"])["status"], "ERROR")
        with patch.dict(os.environ, WATCH_TEST_ACTION="sleep"):
            request = self.request(timeout=10)
            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                results = list(pool.map(lambda _: cli.start(request), range(2)))
        job_id = results[0]["job_id"]
        self.jobs.append(job_id)
        self.assertEqual(results[1]["job_id"], job_id)
        self.assertEqual(sum(item.get("duplicate", False) for item in results), 1)
        self.assertTrue(all(item["ready"] for item in results))
        cli.cancel(self.root, job_id)
        self.assertEqual(self.completed(job_id)["status"], "CANCELLED")
        cli._workers[job_id].wait(timeout=3)
        request = self.request(command="smoke-full", ready_timeout=0.01)
        missing = Mock(pid=os.getpid())
        missing.poll.return_value = None
        with patch("codex_wait.subprocess.Popen", return_value=missing):
            timeout = cli.start(request)
        cli._workers.pop(timeout["job_id"], None)
        self.assertFalse(timeout["ready"])
        self.assertEqual(timeout["status"], "UNKNOWN")
        self.assertFalse((worker.job_directory(self.root, timeout["job_id"]) / "result.json").exists())
        self.assertFalse((worker.job_directory(self.root, timeout["job_id"]) / "cancel").exists())
        with self.assertRaises(ValueError):
            cli.start(self.request(command="smoke", timeout=1))
        pending = worker.job_directory(self.root, timeout["job_id"])
        with self.assertRaises(TimeoutError):
            worker.run_worker(self.root, timeout["job_id"])
        self.assertEqual(worker.store.reservation_status(pending, worker.read_json(pending / "request.json")), "HELD")
        worker.store.release_reservation(pending, worker.read_json(pending / "request.json"))
        directory, request = self.saved_job(self.request(ready_timeout=2))
        dead = Mock(returncode=23)
        dead.poll.return_value = 23
        cli._workers[request["job_id"]] = dead
        began = time.monotonic()
        interrupted = cli.await_ready(request, False)
        self.assertEqual(interrupted["status"], "INTERRUPTED")
        self.assertLess(time.monotonic() - began, 1)
        self.assertFalse((directory / "result.json").exists())
        cli._workers.pop(request["job_id"], None)
        worker.store.release_reservation(directory, request)
        real_popen = subprocess.Popen
        def early_exit(args, **kwargs):
            if len(args) > 1 and str(args[1]).endswith("codex_watch.py"):
                args = [sys.executable, "-c", "raise SystemExit(23)"]
            return real_popen(args, **kwargs)
        prepared = self.request(parallel=3)
        with patch("codex_wait.subprocess.Popen", side_effect=early_exit):
            interrupted = cli.start(prepared)
        self.jobs.append(interrupted["job_id"])
        self.assertEqual(interrupted["status"], "INTERRUPTED")
        self.assertFalse((worker.job_directory(self.root, interrupted["job_id"]) / "result.json").exists())
        ended = worker.job_directory(self.root, interrupted["job_id"])
        worker.store.release_reservation(ended, worker.read_json(ended / "request.json"))
        directory, request = self.saved_job(self.request())
        worker.write_result(directory, request, {"status": "FAILED", "exit_code": 7,
                            "cleanup_verified": True, "ready": True}, time.monotonic())
        before_result = (directory / "result.json").read_bytes()
        self.assertEqual(cli.await_ready(request, False)["status"], "FAILED")
        with self.assertRaises(ValueError):
            worker.run_worker(self.root, request["job_id"])
        self.assertEqual((directory / "result.json").read_bytes(), before_result)
        worker.store.release_reservation(directory, request)
        for code in (0, 7):
            owned, request = self.saved_job(self.request())
            execution = Mock(last_exit_code=code)
            execution.run.return_value = (code, b"", b"")
            execution.cleanup.return_value = True
            with patch("codex_watch.WindowsJob"), patch("codex_watch.Execution", return_value=execution), \
                    patch("codex_watch.snapshot", side_effect=[request["baseline"], OSError("fixture fingerprint failure")]):
                worker.run_worker(self.root, request["job_id"])
            final = worker.read_json(owned / "result.json")
            self.assertEqual((final["status"], final["exit_code"], final["test_status"]),
                             ("ERROR", code, "PASSED" if code == 0 else "FAILED"))


if __name__ == "__main__":
    unittest.main()
