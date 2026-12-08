"""공용 Job 저장소의 플랫폼 잠금·예약·경로 회귀를 확인한다."""

import concurrent.futures
import errno
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import codex_watch_store as store  # noqa: E402


class WatchStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.root = self.base / "primary"
        self.root.mkdir()
        self.git("init")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-m", "fixture")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, timeout=10)

    def prepare(self, root=None, *, kind="local", repo="owner/repo"):
        root = root or self.root
        request = {"repository": str(root), "checkout_identity": store.checkout_identity(root),
                   "kind": kind, "ci_target": {"repo": repo, "run_id": 1234, "attempt": 1},
                   "job_id": uuid.uuid4().hex, "ready_deadline": time.monotonic() + 10}
        request["reservation_key"] = store.reservation_key(request)
        directory = store.job_directory(root, request["job_id"])
        directory.mkdir(mode=0o700)
        return directory, store.prepare_job(directory, request)

    def test_linked_checkout_shares_store_and_ci_reservation_and_scans_legacy(self):
        linked = self.base / "linked"
        self.git("worktree", "add", "--detach", str(linked))
        first, request = self.prepare(linked, kind="ci")
        second, duplicate = self.prepare(kind="ci", repo="Owner/Repo")
        self.assertEqual(first.parent, second.parent)
        self.assertNotEqual(request["checkout_identity"]["checkout_id"], duplicate["checkout_identity"]["checkout_id"])
        self.assertEqual(request["checkout_identity"]["common_id"], duplicate["checkout_identity"]["common_id"])
        nested = linked / "fixture-nested"
        nested.mkdir()
        self.assertEqual(store.checkout_identity(nested), request["checkout_identity"])
        self.assertIsNone(store.reserve(first, request))
        self.assertEqual(request, store.reserve(second, duplicate))
        store.validate_request_location(self.root, first, request)
        left, local = self.prepare()
        right, other = self.prepare(linked)
        self.assertNotEqual(local["reservation_key"], other["reservation_key"])
        self.assertIsNone(store.reserve(left, local))
        self.assertIsNone(store.reserve(right, other))

        legacy = linked / "work" / "codex-watch"
        legacy.mkdir(parents=True)
        (legacy / ".active-legacy.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "구버전 활성 등록"):
            store.check_legacy(self.root)

    def test_competing_hard_links_and_uncertain_creation_preserve_reservation(self):
        first, second = (self.prepare() for _ in range(2))
        barrier = threading.Barrier(2)

        def reserve(candidate):
            barrier.wait(timeout=5)
            return store.reserve(*candidate)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(reserve, [first, second]))
        self.assertEqual(results.count(None), 1)
        owner, loser = (first, second) if results[0] is None else (second, first)
        self.assertEqual(store.reservation_status(*owner), "HELD")
        self.assertEqual(store.reservation_status(*loser), "RELEASED")
        with self.assertRaises(ValueError):
            store.release_reservation(*loser)
        source = owner[0] / "request.json"
        before = source.read_bytes()
        store.release_reservation(*owner)
        self.assertEqual(source.read_bytes(), before)

        actual_link = os.link

        def link_and_report_failure(*args, **kwargs):
            actual_link(*args, **kwargs)
            raise OSError(errno.EIO, "fixture")

        third = self.prepare()
        with patch.object(store.os, "link", side_effect=link_and_report_failure):
            with self.assertRaises(OSError):
                store.reserve(*third)
        self.assertEqual(store.reservation_status(*third), "HELD")
        self.assertEqual(store.reserve(*loser), third[1])

    def test_shared_handles_coexist_and_process_exit_releases_exclusive_lease(self):
        directory, request = self.prepare()
        store.reserve(directory, request)
        path = directory / "worker.lock"
        with store._open_regular(path, expected=request["lease_id"]) as descriptor:
            self.assertFalse(os.get_inheritable(descriptor))
            with store._lock(descriptor, exclusive=False) as acquired:
                self.assertTrue(acquired)
                self.assertEqual(store.observe_lease(directory, request), "AVAILABLE")
                with store._open_regular(path, expected=request["lease_id"]) as contender:
                    with store._lock(contender, exclusive=True) as exclusive:
                        self.assertFalse(exclusive)

        script = """
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import codex_watch_store as store
directory = Path(sys.argv[2])
with store.worker_lease(directory, store.read_json(directory / 'request.json')):
    (directory / 'fixture-ready').touch()
    while True:
        time.sleep(0.1)
"""
        child = subprocess.Popen([sys.executable, "-c", script, str(Path(store.__file__).parent), str(directory)],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 5
            while not (directory / "fixture-ready").exists() and child.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue((directory / "fixture-ready").is_file())
            self.assertEqual(store.observe_lease(directory, request), "HELD")
            with patch.object(store, "_lock", side_effect=PermissionError(errno.EPERM, "fixture")):
                self.assertEqual(store.observe_lease(directory, request), "UNKNOWN")
        finally:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)
        self.assertEqual(store.observe_lease(directory, request), "AVAILABLE")
        self.assertTrue(store.owns_reservation(directory, request))

    def test_replaced_lease_and_unknown_schema_are_integrity_errors(self):
        directory, request = self.prepare()
        store.reserve(directory, request)
        replacement = directory / "fixture"
        replacement.touch()
        replacement.replace(directory / "worker.lock")
        with self.assertRaises(ValueError):
            store.observe_lease(directory, request)
        with self.assertRaises(ValueError), store.worker_lease(directory, request):
            self.fail("교체된 Lease가 허용되었습니다.")
        with self.assertRaisesRegex(ValueError, "저장 형식"):
            store.validate_request_location(self.root, directory, {**request, "schema_version": 0})
        self.assertTrue(store.owns_reservation(directory, request))

    def test_recreated_checkout_path_cannot_adopt_an_old_checkout_identity(self):
        _, request = self.prepare()
        self.root.rename(self.base / "moved")
        self.root.mkdir()
        self.git("init")
        self.assertNotEqual(store.checkout_identity(self.root), request["checkout_identity"])


if __name__ == "__main__":
    unittest.main()
