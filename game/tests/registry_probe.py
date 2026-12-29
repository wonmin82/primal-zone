"""명시적으로 실행하는 격리 비용 진단. 일반 테스트 탐색에서는 제외한다."""

import os
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from django.db import connection
from django.test.utils import CaptureQueriesContext
from world import recovery

from tests import test_recovery


class RegistryProbe(test_recovery.RecoveryTests):
    def test_cost(self):
        player = self.char1
        self.connect_character(player)
        begin = player.begin_command_output
        calls = Counter()

        def count(frame, event, arg):
            if event == "call" and frame.f_code.co_name in {
                "assemble", "explore", "ancestors", "build_catalog", "validate_geometry", "layout", "reconcile_recovery",
                "begin_command_output", "execute_cmd", "move_to", "invoke",
            }:
                calls[frame.f_code.co_name] += 1

        def hook(**kwargs):
            start = len(queries)
            begin(**kwargs)
            hook_queries.extend(list(queries)[start:])

        def writes(rows):
            return sum(row["sql"].split()[0] in {"INSERT", "UPDATE", "DELETE", "REPLACE"} for row in rows)

        for command, now in (("점수", 100), ("점수", 111), ("남", 100)):
            for sample in range(6):
                self.clock.return_value = 100
                player.location = self.rooms["infirmary"]
                player.change(lambda p: p.update(hp=10, mental=10, recovery=recovery.initialize(100)))
                before = player.profile_snapshot()
                self.clock.return_value = now
                calls.clear()
                hook_queries = []
                with patch.object(player, "begin_command_output", hook), CaptureQueriesContext(connection) as queries:
                    previous = sys.getprofile()
                    sys.setprofile(count)
                    try:
                        start = perf_counter()
                        player.execute_cmd(command)
                        elapsed = (perf_counter() - start) * 1000
                    finally:
                        sys.setprofile(previous)
                after = player.profile_snapshot()
                print("COST", command, now, sample, round(elapsed, 3), len(queries), writes(hook_queries),
                      writes(queries) - writes(hook_queries), after["hp"], after["mental"], player.zone, dict(calls))
                for name in ("assemble", "build_catalog", "validate_geometry", "layout", "explore", "ancestors"):
                    self.assertEqual(calls[name], 0, name)
                if command == "남":
                    self.assertEqual(player.zone, "support_3f_c")
                else:
                    self.assertTrue(calls["invoke"])
                    self.assertEqual(writes(queries), writes(hook_queries))
                    if now == 100:
                        self.assertEqual(before, after)
                        self.assertEqual(writes(queries), 0)
                    else:
                        self.assertGreater(after["hp"], before["hp"])


class IsolatedProbe(unittest.TestCase):
    def test_cost(self):
        code = """
from world.content_selection import select_probe
select_probe()
import django
django.setup()
from django.conf import settings
from django.core.management import call_command
from world.content import ROOMS
assert settings.DATABASES["default"]["NAME"] == ":memory:" and "probe" in ROOMS
call_command("test", "tests.registry_probe.RegistryProbe.test_cost", interactive=False, parallel=1)
"""
        subprocess.run([sys.executable, "-B", "-c", code], cwd=Path(__file__).resolve().parents[1],
                       env={**os.environ, "DJANGO_SETTINGS_MODULE": "server.conf.settings_test"},
                       check=True, timeout=180)
