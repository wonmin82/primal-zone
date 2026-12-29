"""운영 DB를 열지 않는 격리 DB 관측 경계의 회귀."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import action_e2e  # noqa: E402
from smoke_harness import Harness, bind_database, smoke_environment  # noqa: E402


class GuardCombatTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        from trial_solo import Expedition

        self.player = Mock(state=dict(zone="trial_chamber", hp=54, max_hp=100, mental=12, max_mental=20,
                                      xp=1705, credits=323, inventory=[{"id": "bandage", "count": 14}],
                                      heavy_ready=True, combat_target=None))
        self.trip = Expedition(Mock(players=[self.player, Mock()]))
        self.events = []

    async def test_low_health_recovers_at_bed_before_copies(self):
        async def act(command, ready):
            self.events.append(command)
            if command == "귀환":
                self.player.state.update(zone="support_roof")
            else:
                self.assertEqual((command, self.player.state["zone"]), ("침대 휴식", "recovery_room"))
                self.player.state.update(hp=100, mental=20)
            self.assertTrue(ready(self.player.state))

        async def travel(player, room):
            player.state.update(zone=room)

        self.player.act = act
        with (patch("trial_solo.travel_to", side_effect=travel), patch("smoke_closeout.travel_to", side_effect=travel),
              patch.object(self.trip, "floor", new_callable=AsyncMock)):
            await self.trip.prepare_trial()
        self.assertEqual(self.events, ["귀환", "침대 휴식", "귀환"])
        self.assertEqual(self.player.state["zone"], "dock")

    async def test_guard_rejects_any_incomplete_recovery_before_attack(self):
        for hp in (1, 54, 55, 99):
            self.player.state.update(hp=hp)
            with self.subTest(hp=hp), self.assertRaises(AssertionError):
                await self.trip.attack_guard()
        self.player.act.assert_not_called()

    async def test_guard_sends_one_basic_attack_without_spending_stock(self):
        async def act(command, ready):
            self.events.append(command)
            self.player.state = dict(self.player.state, combat_target={"id": 113})
            self.assertTrue(ready(self.player.state))

        async def wait(ready, timeout):
            self.assertEqual(timeout, self.trip.scenario.timeouts.combat)
            self.assertFalse(ready(self.player.state))
            self.player.state = dict(self.player.state, hp=53, combat_target=None, xp=1727,
                                     inventory=[{"id": "bandage", "count": remaining}])
            self.assertTrue(ready(self.player.state))

        self.player.act = act
        self.player.until = wait
        for remaining in (14, 13):
            self.player.state.update(hp=100, xp=1705)
            self.events.clear()
            if remaining == 14:
                self.assertEqual(await self.trip.attack_guard(), 100)
            else:
                with self.assertRaises(AssertionError):
                    await self.trip.attack_guard()
            self.assertEqual(self.events, ["경비룡 공격"])


class OwnedDatabaseTests(unittest.TestCase):
    def test_acceptance_requires_assertions(self):
        for name in ("installation_check", "installation_fixture", "trial_solo", "trial_snapshot", "trial_web",
                     "trial_copy"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                result = subprocess.run(
                    [sys.executable, "-B", "-O", str(ROOT / "scripts" / f"{name}.py")],
                    cwd=directory, capture_output=True, encoding="utf-8", timeout=30,
                    env={**os.environ, "PYTHONUTF8": "1"},
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertRegex(result.stderr, "최적화 모드|검사에는 assert가 필요합니다")
                self.assertFalse(list(Path(directory).iterdir()))

    def test_web_retry_reads_current_driver_even_with_cached_module(self):
        import asyncio

        import trial_solo

        with tempfile.TemporaryDirectory() as directory:
            driver = Path(directory) / "trial_web.py"
            with (patch.object(trial_solo, "SNAPSHOT", driver.with_name("trial_snapshot.py")),
                  patch.dict(sys.modules, {"trial_web": Mock()})):
                for revision in ("first", "later"):
                    driver.write_text(f"async def run_web(): return {revision!r}\n", encoding="utf-8")
                    os.utime(driver, (1700000000, 1700000000))
                    self.assertEqual(asyncio.run(trial_solo.web_driver()()), revision)

    def test_interactive_requires_last_attempt_to_pass(self):
        import asyncio

        import trial_solo

        for retry in (False, True):
            paths = ["command", "web", "lost", "command"] + (["command"] if retry else [])
            driver = AsyncMock(side_effect=[None, None, None, RuntimeError(), None])
            with (self.subTest(retry=retry), patch("builtins.input", side_effect=[*paths, "done"]),
                  patch("trial_solo.qualification_revision", return_value="same"),
                  patch("trial_solo.exercise", driver), patch("traceback.print_exc")):
                if retry:
                    asyncio.run(trial_solo.run_paths(object(), "same", True))
                else:
                    with self.assertRaises(AssertionError):
                        asyncio.run(trial_solo.run_paths(object(), "same", True))
                self.assertEqual([call.args[1] for call in driver.await_args_list], paths)

    def test_interactive_rejects_different_revisions(self):
        import asyncio

        import trial_solo

        for change in ("game", "browser"):
            versions = dict.fromkeys(trial_solo.PATHS, 1)
            game = Mock(return_value="initial")

            def inputs():
                yield from ("command", "web")
                if change == "game":
                    game.return_value = "changed"
                else:
                    versions.update(web=2, lost=2)
                yield from ("lost", "done")

            with (self.subTest(change=change), patch("builtins.input", side_effect=inputs()),
                  patch("trial_solo.qualification_revision", game),
                  patch("trial_solo.driver_revision", side_effect=versions.get),
                  patch("trial_solo.exercise", AsyncMock()),
                  patch("traceback.print_exc"), patch("builtins.print"), self.assertRaises(AssertionError)):
                asyncio.run(trial_solo.run_paths(object(), "initial", True))

    @unittest.skipIf(os.name == "nt", "POSIX termination")
    def test_termination_waits_for_worker_before_cleanup(self):
        program = """
import asyncio, os, signal, time
from pathlib import Path
from smoke_harness import termination_guard
from trial_solo import settle
def worker():
    os.kill(os.getpid(), signal.SIGTERM)
    time.sleep(.2)
    Path("worker_done").touch()

async def run():
    try:
        await settle(asyncio.to_thread(worker))
    finally:
        assert Path("worker_done").exists()
        Path("clean").touch()

signal.signal(signal.SIGINT, signal.SIG_IGN)
with termination_guard():
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        raise SystemExit(12)
"""
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run([sys.executable, "-B", "-c", program], cwd=temp,
                                    env={**os.environ, "PYTHONPATH": str(ROOT / "scripts")}, timeout=30)
            self.assertEqual(result.returncode, 12)
            self.assertTrue((Path(temp) / "clean").is_file())

    def test_jungle_route_uses_emergency_light_if_needed(self):
        import asyncio

        import trial_solo

        for now, sight, detour in ((950, "clear", False), (1200, "clear", True), (950, "poor", True)):
            with self.subTest(now=now, sight=sight), patch("trial_solo.monotonic", return_value=now), \
                    patch("trial_solo.route", new_callable=AsyncMock) as route:
                trip = Mock(illuminate=AsyncMock())
                trip.scenario.harness.started_at = 0
                trip.first.state = {"observation": {"effective_visibility": {"id": sight}}}
                asyncio.run(trial_solo.Expedition.approach_jungle(trip))
                steps = sum((args.args[1] for args in route.await_args_list), ())
                extra = (("동", "wreck"), ("서", "grass")) if detour else ()
                self.assertEqual(steps, trial_solo.EDGE[:1] + extra + trial_solo.EDGE[1:])
                if detour:
                    trip.illuminate.assert_awaited_once_with(collect=True)
                else:
                    trip.illuminate.assert_not_awaited()

    def test_qualification_includes_solo_source_but_not_web_retry(self):
        import trial_solo

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            region = root / "game/tests/trial/region.py"
            region.parent.mkdir(parents=True)
            region.touch()
            solo = root / "scripts/trial_solo.py"
            solo.touch()
            with patch.object(trial_solo, "SNAPSHOT", root / "scripts/trial_snapshot.py"):
                before = trial_solo.qualification_revision()
                (root / "scripts/trial_web.py").touch()
                self.assertEqual(before, trial_solo.qualification_revision())
                solo.write_text("def qualify(): pass", encoding="utf-8")
                self.assertNotEqual(before, trial_solo.qualification_revision())

    @unittest.skipIf(os.name == "nt", "POSIX termination")
    def test_termination_during_interactive_input(self):
        program = """
import asyncio, os, signal
from unittest.mock import patch
from smoke_harness import termination_guard
from trial_solo import next_path

async def run():
    with patch("builtins.input", side_effect=lambda _: os.kill(os.getpid(), signal.SIGTERM)):
        next_path()

signal.signal(signal.SIGINT, signal.SIG_IGN)
try:
    with termination_guard():
        asyncio.run(run())
except KeyboardInterrupt:
    assert signal.getsignal(signal.SIGINT) == signal.SIG_IGN
    raise SystemExit(12)
"""
        result = subprocess.run([sys.executable, "-B", "-c", program], cwd=ROOT / "scripts", timeout=30)
        self.assertEqual(result.returncode, 12)

    def test_install_copy_preserves_failed_audit(self):
        import installation_check

        parent = ROOT / "work/smoke"
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as temp:
            original = Harness("quick")
            original.run_dir = Path(temp).resolve()
            original.env = smoke_environment(original.run_dir, "quick", {})
            bind_database(original.run_dir, original.env)
            (original.run_dir / "game").mkdir()
            before = original.owned_database_fingerprint()
            with (patch.object(installation_check, "run") as run, patch("builtins.print")):
                installation_check.check_copy(original, original, "damage")
                self.assertFalse(run.call_args.args[0].run_dir.exists())
                run.side_effect = [None, None, RuntimeError("audit")]
                with self.assertRaisesRegex(RuntimeError, "audit"):
                    installation_check.check_copy(original, original, "create")
                failed = run.call_args.args[0]
                self.addCleanup(failed.discard)
                self.assertEqual(failed.owned_database_fingerprint()["sha256"], before["sha256"])
                self.assertEqual(original.owned_database_fingerprint(), before)

    def test_trial_guards_before_setup_or_backup(self):
        from trial_solo import SNAPSHOT, branch, finish, snapshot, trial_owner

        parent = ROOT / "work/smoke"
        parent.mkdir(parents=True, exist_ok=True)

        def empty(mode, content):
            h = Harness(mode)
            directory = self.enterContext(tempfile.TemporaryDirectory(dir=parent))
            h.run_dir = Path(directory).resolve()
            h.env = smoke_environment(h.run_dir, mode, {})
            bind_database(h.run_dir, h.env, content)
            game = h.run_dir / "game"
            for name in ("server/conf/smoke_support.py", "world/timing.py"):
                (game / name).parent.mkdir(parents=True, exist_ok=True)
                (game / name).write_bytes((ROOT / "game" / name).read_bytes())
            if content == "trial":
                package = game / "world/content/trial"
                package.mkdir(parents=True)
                (package / "__init__.py").touch()
            return h

        target = empty("full", "trial")
        for h in (empty("full", "normal"), empty("quick", "trial")):
            before = [each.owned_database_fingerprint() for each in (h, target)]
            for args in ([], ["snapshot"]):
                result = subprocess.run([sys.executable, "-B", str(SNAPSHOT), *args],
                                        cwd=h.run_dir / "game", env=h.env, capture_output=True,
                                        encoding="utf-8", timeout=30)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("시험 전용 full", result.stderr)
            with self.assertRaisesRegex(RuntimeError, "시험 전용 full"):
                snapshot(h)
            with self.assertRaisesRegex(RuntimeError, "시험 전용 full"):
                branch(h, target)
            self.assertEqual(before, [each.owned_database_fingerprint() for each in (h, target)])

        source = empty("full", "trial")
        before = [each.owned_database_fingerprint() for each in (source, target)]
        with self.assertRaisesRegex(RuntimeError, "정상 종료"):
            branch(source, target)
        source.processes = [(name, Mock(**{"poll.return_value": 0})) for name in ("server", "portal")]
        for invalid in (source, target, Harness("quick")):
            with self.assertRaisesRegex(RuntimeError, "새 full"):
                branch(source, invalid)
        self.assertEqual(before, [each.owned_database_fingerprint() for each in (source, target)])
        credentials = source.run_dir / "browser-credentials.json"
        credentials.touch()
        log = source.run_dir / "setup.log"
        log.touch()
        finish(source, trial_owner(source), False)
        self.assertFalse(credentials.exists())
        self.assertTrue(log.exists())
        self.assertEqual(before[0], source.owned_database_fingerprint())

    def test_only_marked_owned_database_is_hashed(self):
        parent = ROOT / "work" / "smoke"
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as directory:
            harness = Harness("quick")
            harness.run_dir = Path(directory).resolve()
            harness.env = smoke_environment(harness.run_dir, "quick", {})
            database = harness.run_dir / "evennia-smoke.sqlite3"

            with patch("smoke_harness.fingerprint", return_value={"size": 13}) as observe:
                with self.assertRaises(RuntimeError):
                    harness.owned_database_fingerprint()
                observe.assert_not_called()
                bind_database(harness.run_dir, harness.env)
                database.write_bytes(b"owned fixture")
                self.assertEqual(harness.owned_database_fingerprint(), {"size": 13})
                observe.assert_called_once_with(database)
                harness.env["PRIMAL_DB_NAME"] = "forbidden"
                observe.reset_mock()
                with self.assertRaises(RuntimeError):
                    harness.owned_database_fingerprint()
                observe.assert_not_called()

    def test_database_environment_does_not_leak_to_owned_run(self):
        with patch.dict(os.environ, PRIMAL_DB_NAME="forbidden", PRIMAL_SMOKE_RUN_DIR="other"):
            env = smoke_environment(Path("owned"), "full", {})
        self.assertNotIn("PRIMAL_DB_NAME", env)
        self.assertEqual(env["PRIMAL_SMOKE_RUN_DIR"], "owned")
        self.assertEqual(env["DJANGO_SETTINGS_MODULE"], "server.conf.settings_smoke")


class ActionCleanupTests(unittest.TestCase):
    def run_main(self, harness, *, scenario_error=None):
        harness.owned_database_fingerprint.return_value = {"size": 1}
        with (patch.object(action_e2e, "Harness", return_value=harness),
              patch.object(action_e2e, "scenario", new=Mock(return_value="scenario")),
              patch.object(action_e2e.asyncio, "run", side_effect=scenario_error),
              patch("builtins.print")):
            action_e2e.main()

    def test_success_requires_normal_shutdown_before_discard(self):
        harness = Mock()
        harness.owned_database_fingerprint.return_value = {"size": 1}
        self.run_main(harness)
        calls = [call[0] for call in harness.mock_calls]
        self.assertLess(calls.index("graceful_stop"), calls.index("stop"))
        self.assertLess(calls.index("stop"), calls.index("discard"))
        harness.graceful_stop.assert_called_once_with()
        harness.stop.assert_called_once_with()
        harness.discard.assert_called_once_with()

    def test_failed_normal_shutdown_still_stops_and_preserves_fixture(self):
        harness = Mock()
        original = RuntimeError("normal shutdown failed")
        harness.graceful_stop.side_effect = original
        with self.assertRaises(RuntimeError) as raised:
            self.run_main(harness)
        self.assertIs(raised.exception, original)
        harness.stop.assert_called_once_with()
        harness.discard.assert_not_called()

    def test_failed_scenario_uses_existing_cleanup_and_preserves_original_failure(self):
        harness = Mock()
        original = RuntimeError("scenario failed")
        with self.assertRaises(RuntimeError) as raised:
            self.run_main(harness, scenario_error=original)
        self.assertIs(raised.exception, original)
        harness.graceful_stop.assert_not_called()
        harness.stop.assert_called_once_with()
        harness.discard.assert_not_called()
