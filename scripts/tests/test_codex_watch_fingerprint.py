import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import codex_watch_fingerprint as fingerprint  # noqa: E402


class FingerprintTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory(prefix="watch-source-fixture-")
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name).resolve()
        self.scripts = self.root / "scripts"
        self.scripts.mkdir()
        self.source = self.scripts / "example.py"
        self.source.write_text("print(1)")
        self.secret = self.scripts / "secret_settings.py"
        self.secret.write_text("fixture secret")
        self.database = self.root / "play.sqlite3"
        self.database.write_text("fixture database")
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture")

    @staticmethod
    def invoke_git(argv, deadline):
        return subprocess.run(argv, capture_output=True, timeout=max(0.001, deadline - time.monotonic()))

    def git(self, *args):
        return self.invoke_git(["git", "-C", str(self.root), *args], time.monotonic() + 10).check_returncode()

    def snapshot(self, invoke=None):
        return fingerprint.snapshot(self.root, run_git=invoke or self.invoke_git, deadline=time.monotonic() + 10)

    def test_sensitive_files_are_excluded_and_inventory_changes_are_detected(self):
        baseline = self.snapshot()
        self.assertEqual(baseline["source_files"], 1)
        self.secret.write_text("different secret")
        self.database.write_text("different fixture database")
        self.assertEqual(self.snapshot(), baseline)
        self.source.write_text("print(2)")
        self.assertNotEqual(self.snapshot()["fingerprint"], baseline["fingerprint"])
        self.source.write_text("print(1)")
        extra = self.scripts / "new.py"
        extra.write_text("print(3)")
        self.assertEqual(self.snapshot()["source_files"], 2)
        extra.unlink()
        self.assertEqual(self.snapshot(), baseline)
        self.source.unlink()
        self.assertNotEqual(self.snapshot()["fingerprint"], baseline["fingerprint"])

    def test_hard_link_to_excluded_source_is_rejected_before_content_read(self):
        self.source.unlink()
        os.link(self.secret, self.source)
        with patch.object(fingerprint, "hash_content") as read:
            with self.assertRaisesRegex(ValueError, "연결된 소스"):
                self.snapshot()
        read.assert_not_called()

    def test_opened_checkout_identity_and_detached_head(self):
        baseline = self.snapshot()
        self.git("checkout", "--detach", baseline["head"])
        detached = self.snapshot()
        self.assertEqual(detached["head"], baseline["head"])
        self.assertIsNone(detached["branch"])
        checkout = self.root.stat()
        identity = {"checkout": str(self.root),
                    "checkout_id": [checkout.st_dev, checkout.st_ino, getattr(checkout, "st_birthtime", None)]}
        deadline = time.monotonic() + 10
        self.assertEqual(fingerprint.snapshot(self.root, run_git=self.invoke_git, deadline=deadline,
                                              checkout_identity=identity)["head"], baseline["head"])
        identity["checkout_id"][1] += 1
        with patch.object(self, "invoke_git") as invoke:
            with self.assertRaisesRegex(ValueError, "변경"):
                fingerprint.snapshot(self.root, run_git=invoke, deadline=deadline, checkout_identity=identity)
        invoke.assert_not_called()

    @unittest.skipIf(os.name == "nt", "POSIX 파일 유형 및 실행 권한 계약")
    def test_posix_mode_and_link_changes_never_read_the_link_target_or_fifo(self):
        baseline = self.snapshot()
        self.source.chmod(0o755)
        self.assertNotEqual(self.snapshot()["fingerprint"], baseline["fingerprint"])
        self.source.unlink()
        self.source.symlink_to(self.secret)
        with patch.object(fingerprint, "hash_content") as read:
            link = self.snapshot()
            self.secret.write_text("another fixture secret")
            self.assertEqual(self.snapshot(), link)
            self.source.unlink()
            os.mkfifo(self.source)
            self.assertNotEqual(self.snapshot()["fingerprint"], link["fingerprint"])
        read.assert_not_called()

    @unittest.skipIf(os.name == "nt", "POSIX nofollow 경합 계약")
    def test_replaced_file_is_rejected_before_content_read(self):
        open_file = os.open

        def change_before_open(path, flags, *args, **kwargs):
            if path == self.source.name:
                self.source.unlink()
                self.source.symlink_to(self.secret)
            return open_file(path, flags, *args, **kwargs)

        with (patch.object(fingerprint.os, "open", side_effect=change_before_open),
              patch.object(fingerprint, "hash_content") as read):
            with self.assertRaises(OSError):
                self.snapshot()
        read.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "Windows Native Junction 계약")
    def test_windows_junction_never_reads_outside_target(self):
        with tempfile.TemporaryDirectory(prefix="watch-source-external-") as workspace:
            external = Path(workspace).resolve()
            target = external / self.source.name
            target.write_text("fixture external content")
            self.source.unlink()
            self.secret.unlink()
            self.scripts.rmdir()
            subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(self.scripts), str(external)],
                           check=True, capture_output=True, timeout=5)
            try:
                with patch.object(fingerprint, "hash_content") as read:
                    link = self.snapshot()
                    target.write_text("different fixture external content")
                    self.assertEqual(self.snapshot(), link)
                read.assert_not_called()
            finally:
                self.scripts.rmdir()

    def test_inventory_change_and_expired_deadline_are_non_successful(self):
        extra = self.scripts / "new.py"

        def add_source_after_inventory(argv, deadline):
            result = self.invoke_git(argv, deadline)
            if "ls-files" in argv and not extra.exists():
                extra.write_text("print(3)")
            return result

        with self.assertRaisesRegex(ValueError, "변경"):
            self.snapshot(add_source_after_inventory)
        with patch.object(self, "invoke_git") as invoke:
            with self.assertRaises(TimeoutError):
                fingerprint.snapshot(self.root, run_git=invoke, deadline=time.monotonic() - 1)
        invoke.assert_not_called()
