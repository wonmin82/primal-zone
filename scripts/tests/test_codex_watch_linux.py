"""Linux 소유 프로세스의 관측 불가, PID 재사용 및 회수 경계를 검증한다."""

import errno
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import codex_watch as watch  # noqa: E402


class LinuxOwnershipTests(unittest.TestCase):
    def test_absence_and_unavailable_proc_are_different(self):
        with patch.object(Path, "read_bytes", side_effect=FileNotFoundError):
            with patch.object(os, "pidfd_open", create=True, side_effect=ProcessLookupError):
                self.assertEqual(watch.linux_observation(123, "100"), ("EXITED", None))
            with patch.object(os, "pidfd_open", return_value=17, create=True), patch.object(os, "close") as close:
                self.assertEqual(watch.linux_observation(123, "100"), ("UNKNOWN", None))
                close.assert_called_once_with(17)
        with patch.object(Path, "read_bytes", side_effect=PermissionError):
            self.assertEqual(watch.linux_observation(123, "100"), ("UNKNOWN", None))

    def test_never_signals_reused_or_unverified_pid(self):
        with patch.object(watch.signal, "pidfd_send_signal", create=True) as kill, \
                patch.object(watch, "linux_process", side_effect=[
                    ("S", os.getpid(), "200"), PermissionError(), ("S", os.getpid(), "100"),
                ]):
            watch.LinuxTree.terminate(123, "100", 17)
            watch.LinuxTree.terminate(123, "100", 17)
            watch.LinuxTree.terminate(123, None, 17)
            kill.assert_not_called()

    def test_mismatched_proc_namespace_blocks_launch_before_pidfd_open(self):
        tree = watch.LinuxTree()
        with patch.object(os, "readlink", return_value=str(os.getpid() + 1)), \
                patch.multiple(os, P_PIDFD=3, create=True), \
                patch.object(os, "pidfd_open", create=True) as open_pidfd, \
                patch.object(watch.signal, "pidfd_send_signal", create=True):
            with self.assertRaisesRegex(RuntimeError, "PID 네임스페이스"):
                tree.prepare(time.monotonic() + 1)
            open_pidfd.assert_not_called()

    def test_denied_pidfd_preflight_starts_no_command(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work).resolve()
            execution = watch.Execution(directory, {"repository": work, "timeout": 5})
            execution.tree = watch.LinuxTree()
            pid = str(os.getpid())
            with patch.object(watch.sys, "platform", "linux"), \
                    patch.object(os, "readlink", return_value=pid), \
                    patch.object(Path, "read_bytes", return_value=f"NSpid:\t{pid}\n".encode()), \
                    patch.multiple(os, P_PIDFD=3, pidfd_open=Mock(side_effect=PermissionError), create=True), \
                    patch.object(watch.signal, "pidfd_send_signal", create=True), \
                    patch.object(watch.subprocess, "Popen") as spawn:
                with self.assertRaises(PermissionError):
                    execution.run(["fixture"], capture=True)
            spawn.assert_not_called()
            self.assertIsNone(execution.process)

    def test_initial_identity_unavailable_stays_unverified(self):
        tree = watch.LinuxTree()
        process = Mock(pid=123)
        process.poll.return_value = None
        with patch.object(tree, "direct_children", return_value={123}), \
                patch.object(os, "pidfd_open", return_value=17, create=True), patch.object(os, "close") as close, \
                patch.object(watch, "linux_process", side_effect=PermissionError), \
                patch.object(tree, "terminate") as terminate:
            self.assertFalse(tree.cleanup(process, time.monotonic() + 0.025))
            self.assertEqual(tree.known, {})
            self.assertGreaterEqual(close.call_count, 1)
            terminate.assert_not_called()

    def test_known_identity_unavailable_stays_unverified(self):
        process = Mock(pid=123)
        process.poll.return_value = 0
        for identity in (None, "100"):
            with self.subTest(identity=identity):
                tree = watch.LinuxTree()
                tree.known[124] = (identity, 17)
                with patch.object(tree, "observe", return_value=True), \
                        patch.object(watch, "linux_process", side_effect=PermissionError), \
                        patch.object(tree, "terminate") as terminate:
                    self.assertFalse(tree.cleanup(process, time.monotonic() + 0.025))
                    self.assertIn(124, tree.known)
                    terminate.assert_not_called()

    def test_recovers_then_reaps_only_on_actual_waitid_result(self):
        tree = watch.LinuxTree()
        tree.known = {124: ("100", 17), 125: ("200", 18)}
        process = Mock(pid=123)
        process.poll.return_value = 0
        reads = {124: iter([PermissionError(), "S", "Z", "Z", "Z"]), 125: iter(["replaced"])}

        def inspect(pid):
            next_state = next(reads[pid])
            if isinstance(next_state, Exception):
                raise next_state
            if next_state == "replaced":
                return "S", 1, "201"
            return next_state, os.getpid(), "100"

        with patch.object(tree, "observe", return_value=True), patch.object(watch, "linux_process", side_effect=inspect), \
                patch.object(tree, "terminate") as terminate, patch.object(os, "close") as close, \
                patch.multiple(os, P_PIDFD=3, P_ALL=0, WEXITED=4, WNOHANG=1, WNOWAIT=8, create=True), \
                patch.object(os, "waitid", create=True, side_effect=[
                    None, ChildProcessError(), Mock(si_pid=124), ChildProcessError(),
                ]) as reap:
            self.assertTrue(tree.cleanup(process, time.monotonic() + 1))
            terminate.assert_called_once_with(124, "100", 17)
            self.assertEqual([call.args for call in reap.call_args_list], [(3, 17, 5)] * 3 + [(0, 0, 13)])
            self.assertEqual({call.args[0] for call in close.call_args_list}, {17, 18})
            self.assertFalse(tree.known)

    def test_unrelated_children_are_neither_enrolled_nor_reaped(self):
        tree = watch.LinuxTree()
        tree.excluded = {126: 19}
        process = Mock(pid=123)
        process.poll.return_value = 0
        with patch.object(tree, "direct_children", return_value={126, 127}), \
                patch.object(tree, "handle_exited", return_value=False), \
                patch.object(watch, "linux_process") as inspect, \
                patch.object(os, "waitpid") as reap, patch.object(tree, "terminate") as terminate:
            self.assertFalse(tree.cleanup(process, time.monotonic() + 0.025))
            inspect.assert_not_called()
            reap.assert_not_called()
            terminate.assert_not_called()

    def test_reaped_popen_pid_may_now_name_an_unverified_adopted_child(self):
        tree = watch.LinuxTree()
        tree.excluded = {126: 19}
        process = Mock(pid=123)
        process.poll.return_value = 0
        with patch.object(tree, "direct_children", return_value={123, 126}), \
                patch.object(tree, "handle_exited", return_value=False), \
                patch.object(tree, "enroll") as enroll, patch.object(tree, "terminate") as terminate:
            self.assertFalse(tree.cleanup(process, time.monotonic() + 0.035))
            enroll.assert_not_called()
            terminate.assert_not_called()

    def test_excluded_pid_reuse_never_hides_an_unverified_child(self):
        tree = watch.LinuxTree()
        tree.excluded = {126: 19}
        process = Mock(pid=123)
        process.poll.return_value = 0
        with patch.object(tree, "direct_children", return_value={126}), \
                patch.object(tree, "handle_exited", return_value=True), \
                patch.object(tree, "enroll") as enroll, patch.object(tree, "terminate") as terminate:
            self.assertFalse(tree.cleanup(process, time.monotonic() + 0.035))
            enroll.assert_not_called()
            terminate.assert_not_called()

    def test_query_captures_only_historical_ownership_before_disposing_pidfds(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work).resolve()
            execution = watch.Execution(directory, {"repository": work, "timeout": 5}, diagnose_cleanup=True)
            execution.process = Mock(pid=123, returncode=0)
            tree = execution.tree = watch.LinuxTree()
            tree.known = {124: ("100", 17)}
            tree.excluded = {126: 18}
            failure = OSError(errno.EACCES, "private token=secret")
            with patch.object(tree, "cleanup", side_effect=OSError(errno.EIO, "private output")), \
                    patch.object(watch.os, "close") as close:
                def verify_record_written(_):
                    self.assertIsNotNone(execution.cleanup_diagnostic)
                close.side_effect = verify_record_written
                with self.assertRaises(OSError):
                    execution.cleanup(failure)
            self.assertFalse(execution.cleanup_verified)
            self.assertEqual({call.args[0] for call in close.call_args_list}, {17, 18})
            self.assertEqual(tree.known, {})
            report = execution.cleanup_diagnostic
            raw = json.dumps(report).encode()
            self.assertEqual(report["direct_child"], {"pid": 123, "popen_returncode": 0})
            self.assertEqual(report["enrolled_linux_processes"], [{"pid": 124, "starttime": "100"}])
            self.assertEqual(report["remaining_processes"], "UNVERIFIED")
            self.assertFalse(report["cleanup_verified"])
            self.assertEqual(report["cleanup_error"], {"type": "OSError", "errno": errno.EIO})
            self.assertEqual(report["execution_error"]["errno"], errno.EACCES)
            self.assertNotIn(b"secret", raw)
            self.assertNotIn(b"private output", raw)

    def test_failed_cleanup_keeps_reservation_and_prevents_success(self):
        directory = MagicMock()
        (directory / "cancel").exists.return_value = False
        request = {"kind": "local", "repository": "/fixture", "command": "test", "labels": [],
                   "parallel": None, "reverse": False, "job_id": "fixture", "nonce": "fixture",
                   "ready_deadline": time.monotonic() + 3, "timeout": 5, "baseline": "same", "python": sys.executable}
        execution = Mock()
        execution.run.return_value = (0, b"", b"")
        execution.cleanup.return_value = False
        with patch.object(watch, "verify_execution_checkout"), patch.object(watch, "enable_subreaper"), \
                patch.object(watch, "WindowsJob"), patch.object(watch, "process_identity", return_value="fixture"), \
                patch.object(watch, "Execution", return_value=execution), patch.object(watch, "snapshot", return_value="same"), \
                patch.object(watch, "atomic_json"), patch.object(watch.store, "owns_reservation", return_value=True), \
                patch.object(watch, "write_result") as result, patch.object(watch, "notify", return_value=True), \
                patch.object(watch.store, "release_reservation") as release:
            watch.execute_job(directory, request)
            value = result.call_args.args[2]
            self.assertEqual(value["status"], "ERROR")
            self.assertFalse(value["cleanup_verified"])
            self.assertEqual(value["exit_code"], 0)
            release.assert_not_called()

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux 커널 Subreaper 검사")
    def test_kernel_adopts_and_reaps_detached_grandchild(self):
        with tempfile.TemporaryDirectory() as work:
            marker = Path(work) / "grandchild.pid"
            scripts = Path(watch.__file__).parent
            command = ("import pathlib, subprocess, sys; "
                       "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(10)'], "
                       "start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); "
                       f"pathlib.Path({str(marker)!r}).write_text(str(p.pid))")
            fixture = f"""
import sys
from pathlib import Path
sys.path.insert(0, {str(scripts)!r})
import codex_watch as watch
import time
original = watch.subreaper_setting()
directory = Path({work!r})
with watch.auxiliary_execution({{"repository": {work!r}}}, time.monotonic() + 3) as execution:
    assert watch.subreaper_setting() is True
    code, _, _ = execution.run([sys.executable, "-c", {command!r}])
    assert code == 0 and execution.cleanup_verified
assert watch.subreaper_setting() == original
watch.enable_subreaper()
with watch.auxiliary_execution({{"repository": {work!r}}}, time.monotonic() + 3):
    assert watch.subreaper_setting() is True
assert watch.subreaper_setting() is True
assert watch.linux_process(int((directory / "grandchild.pid").read_text())) is None
"""
            subprocess.run([sys.executable, "-c", fixture], check=True, timeout=12)


class ChildEnumerationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.proc = Path(tmp.name)
        self.thread = self.proc / "thread-self"
        self.thread.mkdir()
        self.task = self.proc / "11/task/11"
        self.task.mkdir(parents=True)
        self.enterContext(patch("linux_children.Path", side_effect=self.redirect))

    def redirect(self, path):
        return self.proc / Path(path).relative_to("/proc")

    def children(self):
        return watch.LinuxTree.direct_children(11, time.monotonic() + 2)

    def test_native_children_from_all_threads_take_precedence(self):
        (self.task / "children").write_bytes(b"21 ")
        (self.task.parent / "12").mkdir()
        (self.task.parent / "12/children").write_bytes(b"31 41 ")
        self.assertEqual(self.children(), {21, 31, 41})

    def test_partial_native_visibility_is_not_a_missing_interface(self):
        (self.thread / "children").touch()
        with self.assertRaises(FileNotFoundError):
            self.children()

    def test_scan_distinguishes_direct_children_from_other_processes(self):
        for pid, parent in [(11, 1), (21, 11), (31, 21), (41, 111)]:
            folder = self.proc / str(pid)
            folder.mkdir(exist_ok=True)
            (folder / "status").write_bytes(f"Name:\tworker\nPPid:\t{parent}\n".encode())
        self.assertEqual(self.children(), {21})
        with self.assertRaises(TimeoutError):
            watch.LinuxTree.direct_children(11, time.monotonic() - 1)

    def test_unreadable_live_process_is_not_an_empty_result(self):
        with patch.object(os, "pidfd_open", create=True, side_effect=ProcessLookupError):
            self.assertEqual(self.children(), set())
        with patch.object(os, "pidfd_open", create=True, return_value=42), \
                patch.object(os, "close") as close, self.assertRaises(PermissionError):
            self.children()
        close.assert_called_once_with(42)
        for data in (b"", b"PPid: -1", b"PPid: 11\nPPid: 12"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                (self.proc / "11/status").write_bytes(data)
                self.children()
