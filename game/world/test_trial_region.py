"""시험 패키지 없이 실행되는 일반 검사의 하위 프로세스에서만 확장을 검증한다."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase

GAME = Path(__file__).resolve().parents[1]


class TrialProcessTests(TestCase):
    def test_real_extension(self):
        from world.content.validation.literals import literal_errors

        source = GAME / "tests/trial/region.py"
        data = source.read_bytes()
        self.assertEqual(literal_errors(data.decode("utf-8"), str(source)), [])
        # Keep the source checkout and the default import path free of trial content.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(GAME / "world", root / "world",
                            ignore=shutil.ignore_patterns("__pycache__", "probe.py"))
            package = root / "world/content/trial"
            package.mkdir()
            (package / "__init__.py").write_bytes(data)
            subprocess.run(
                [sys.executable, "-m", "world.test_trial_region"], cwd=root, check=True,
                env={**os.environ, "PYTHONPATH": str(GAME),
                     "DJANGO_SETTINGS_MODULE": "server.conf.settings_test"},
            )


if __name__ == "__main__":
    from world.content_selection import select_isolated

    select_isolated("trial")
    from world.content_check import check

    print(check())
    from world.test_registry_process import inspect_process

    result = inspect_process(False)
    if result["database"] != ":memory:" or tuple(result["regions"]) != result["selected"]:
        raise RuntimeError("시험 설정 또는 등록 목록 불일치")
    from django.core.management import call_command

    call_command("test", "tests.trial_cases", "tests.test_regions.RegionTests.test_cell_loss_recovery_walk_and_report",
                 interactive=False, parallel=1)
