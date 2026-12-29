"""Exercise actual command boundaries and graph counterexamples."""

import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from world import content_check, content_paths
from world.content import INTERACTABLES, ITEMS, QUESTS, ROOMS
from world.content_paths import JUNGLE, TOWER, Graph, fresh, recovery
from world.map_metadata import build_catalog
from world.map_projection import public_hints
from world.test_map_metadata import sample


class CommandTests(TestCase):
    def command(self, injection="", *, probe=False, success=False, source_typo=False):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            game = root / "game"
            shutil.copytree(Path(__file__).parent, game / "world", ignore=shutil.ignore_patterns("__pycache__"))
            (root / "scripts").mkdir()
            shutil.copy(Path(__file__).resolve().parents[2] / "scripts/dev.py", root / "scripts")
            content = game / "world/__init__.py"
            if probe:
                base = game / "world/content/probe.py"
                base.rename(base.with_name("probe_base.py"))
                shutil.copy(Path(__file__).parents[1] / "tests/installation_probe.py", base)
                with content.open("a", encoding="utf8") as stream:
                    stream.write("\nfrom world.content_selection import select_probe\nselect_probe()\n")
            if source_typo:
                source = game / "world/content/interactables.py"
                source.write_text(source.read_text(encoding="utf8").replace(
                    '"typeclass": "JungleCache"', '"typeclass": "JungleCahce"'), encoding="utf8")
            init = game / "world/content/__init__.py"
            init.write_text(init.read_text(encoding="utf8").replace(
                "REGISTRY = register", injection + "\nREGISTRY = register"), encoding="utf8")
            code = """
import runpy, sys
def guard(event, args):
    if event == "sqlite3.connect" or (event == "import" and args[0] in ("django", "evennia")):
        raise AssertionError(event)
sys.addaudithook(guard)
sys.argv = ["dev.py", "content-check"]
runpy.run_path("scripts/dev.py", run_name="__main__")
"""
            result = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", code], cwd=root,
                                    capture_output=True, encoding="utf8", timeout=15)
            self.assertFalse((game / "server").exists())
            self.assertEqual(result.returncode, 0 if success else 1, result.stderr + result.stdout)
            self.assertNotIn("Traceback", result.stderr)
            return result.stdout

    def test_separate_processes(self):
        for probe, size in ((False, "지역 3 방 67"), (True, "지역 4 방 68")):
            output = self.command(probe=probe, success=True)
            self.assertIn(size, output)
            self.assertIn("복구 1건", output)

    def test_probe_gate(self):
        output = self.command('DECLARATIONS[-1].metadata.pop("requires")', probe=True)
        self.assertIn("probe 지역 조기 접근", output)
        self.assertIn("보호 조건 deep_jungle.claimed 누락", output)
        self.assertIn("deep_jungle 지역 조기 접근", self.command('DECLARATIONS[2].metadata.pop("requires")'))

    def test_jungle_policy_is_independent_of_both_declarations(self):
        for edit, expected in (
            ('metadata.pop("requires")', None),
            ('metadata["requires"]["flag"] = "generator_fixed"', (TOWER, "generator_fixed")),
        ):
            output = self.command(f"""
from dataclasses import replace
metadata = DECLARATIONS[2].metadata
{edit}
DECLARATIONS = (*DECLARATIONS[:2], replace(DECLARATIONS[2], protected_by={expected!r}))
""")
            self.assertIn("deep_jungle 지역 조기 접근 radio_tower.claimed", output)
            self.assertIn("ridge → 북→jungle_edge", output)
            self.assertIn("보호 조건 radio_tower.claimed 누락", output)

    def test_unknown_service_and_firearm_kinds(self):
        gun = 'ITEMS["explorer_machete"]["firearm_family"] = "invalid"'
        for key in ("jungle_cache", "emergency_light_cache"):
            output = self.command(f'INTERACTABLES["{key}"]["typeclass"] = "JungleCahce"')
            self.assertIn(f"interactables/{key}.typeclass", output)
        self.assertIn("explorer_machete].firearm_family", self.command(gun))
        mixed = gun + '\nINTERACTABLES["emergency_light_cache"]["typeclass"] = "UnknownCache"'
        output = self.command(mixed, source_typo=True)
        self.assertEqual(output, self.command(mixed, source_typo=True))
        for part in ("jungle_cache.typeclass", "JungleCahce", "emergency_light_cache.typeclass",
                     "UnknownCache", "explorer_machete].firearm_family", "invalid", "생략"):
            self.assertIn(part, output)
        self.command("""
from .interactables import ACTIONS
ACTIONS["NewCache"] = ("조사",)
INTERACTABLES["jungle_cache"]["typeclass"] = "NewCache"
""", success=True)

    def test_price_check_skips_invalid_family(self):
        from world import final_content

        with patch.dict(ITEMS["explorer_machete"], firearm_family="invalid"):
            issues = final_content.errors()
            self.assertTrue(any("explorer_machete].firearm_family" in issue and "생략" in issue for issue in issues))

    def test_open_town_can_host_a_locked_quest(self):
        output = self.command("""
from dataclasses import replace
from .schema import Link
town = DECLARATIONS[-1]
town.metadata.pop("requires")
town = replace(town, protected_by=None, links=(Link("grass", "서", "probe"),))
DECLARATIONS = (*DECLARATIONS[:-1], town)
""", probe=True, success=True)
        self.assertIn("전체 탐색 완료", output)

    def test_diagnostics(self):
        invalid = """
from world.content.facilities import FACILITIES
FACILITIES["outpost_power"]["default"] = 1
room = STARTER_ROOMS["grass"]
room["map"] = {"layout": {"position": {"relative_to": "nowhere", "offset": [1, 0]}}}
room["blocked_exits"] = {"ㅂ": "폐쇄", "n": "폐쇄", "북돋": "폐쇄"}
STARTER_ROOMS["support_1f_c"] = dict(room, name="폐지 방")
quest_data.JUNGLE["deep_jungle"]["requires"] = ("radio_tower",)
q = quest_data.OUTPOST["radio_tower"]
q["steps"] = q["steps"][1:]
drop_data.OUTPOST["missing"] = {}
drop_data.OUTPOST["scavenger"]["resource"] = (1, ())
drop_data.OUTPOST["sentinel"]["quantities"]["ammo_556"] = (3, 1)
drop_data.OUTPOST["sentinel"]["firearms"]["guard_carbine"] = ("mag_9_standard", 2, 5)
"""
        output = self.command(invalid)
        self.assertEqual(output, self.command(invalid))
        for reason in ("Position Hint", "FACILITIES[outpost_power].default: 시설 기본", "폐지", "충돌", "북돋", "첫 started", "빈 후보", "LOOT.missing",
                       "최소 ≤ 최대", "탄창 불일치", "deep_jungle/requires", "생략"):
            self.assertIn(reason, output)

    def test_independent_field_diagnostics(self):
        invalid = """
from world.content.facilities import FACILITIES
del FACILITIES["outpost_power"]
del INTERACTABLES["generator"]["aliases"]
INTERACTABLES["signal_device"]["aliases"] = [None, ""]
for zone in ("office", "generator"):
    STARTER_ROOMS[zone]["facility_lights"] = []
STARTER_ROOMS["dock"]["access"] = None
ITEMS["water"].update(aliases=None, light_source="bright", power_source=42)
ITEMS["field_ration"]["aliases"] = "alias"
ITEMS["bandage"]["aliases"] = ["", 123]
ITEMS["battery"]["aliases"] = {}
del ITEMS["generator_repair_part"]["name"]
ITEMS["jungle_cell"]["name"] = None
ITEMS["scrap"]["aliases"] = ["ban-dage"]
del HEADQUARTERS_ROOMS["outpost_equipment"]["access"]
del HEADQUARTERS_ROOMS["outpost_weapon"]["access"]
HEADQUARTERS_ROOMS["reserved_equipment"]["access"]["credential"] = "outpost_supply_pass"
HEADQUARTERS_ROOMS["reserved_weapon"]["access"]["available"] = True
"""
        output = self.command(invalid)
        self.assertEqual(output, self.command(invalid))
        for part in ("interactables/generator.aliases", "interactables/signal_device.aliases[0]",
                     "interactables/signal_device.aliases[1]", "dock.access", "FACILITIES[outpost_power]", "ITEMS[water].aliases: NoneType",
                     "ITEMS[water].light_source", "ITEMS[water].power_source",
                     "ITEMS[field_ration].aliases: str", "ITEMS[battery].aliases: dict",
                     "ITEMS[bandage].aliases[0]: 빈 문자열", "ITEMS[bandage].aliases[1]: int",
                     "ITEMS[generator_repair_part].name", "ITEMS[jungle_cell].name", "정규화 이름/alias",
                     "ITEMS[scrap].aliases[0]", "ITEMS[bandage].id",
                     "outpost_equipment].access", "outpost_weapon].access",
                     "reserved_equipment].access.credential: special_supply_pass",
                     "reserved_weapon].access.available: False", "생략"):
            self.assertIn(part, output)

    def test_drop_channels(self):
        for row, path in (
            (dict(resource=(1, (("ridge_predator_mark", 1),)), quantities={"ridge_predator_mark": (2, 2)}),
             "resource.ridge_predator_mark"),
            (dict(special=(("special_supply_pass", .2),)), "special.special_supply_pass"),
            (dict(trophy="generator_repair_part"), "trophy.generator_repair_part"),
            (dict(special=(("water", .2),), trophy="water"), "special+trophy.water"),
        ):
            output = self.command(f'ITEMS["water"]["unique_per_owner"] = True\ndrop_data.OUTPOST["scavenger"] = {row!r}')
            self.assertIn("LOOT.scavenger." + path, output)

    def test_boss_placement(self):
        extra = 'JUNGLE_ROOMS["jungle_edge"]["enemies"].append("jungle_apex")'
        self.assertIn("보스 jungle_apex 배치", self.command(extra))
        moved = self.command(extra + '\nJUNGLE_ROOMS["jungle_nest"]["enemies"].clear()')
        self.assertIn("jungle_edge:jungle_apex 조기 접근", moved)
        self.assertIn("경로 staging_room", moved)

    def test_blocked_and_incomplete(self):
        self.assertIn("순환", self.command('quest_data.OUTPOST["radio_tower"]["requires"] = ("deep_jungle","claimed")'))
        self.assertIn("boss_defeated", self.command('STARTER_ROOMS["ridge"]["requires"]["flag"] = "boss_defeated"'))
        self.assertIn("미완료", self.command('quest_data.JUNGLE["deep_jungle"]["rewards"]["script"] = 1'))
        self.assertIn("복귀 제한", self.command('HEADQUARTERS_ROOMS["infirmary"]["requires"] = '
                                               'dict(quest="radio_tower", flag="claimed", message="닫힘")'))


class PathTests(TestCase):
    def graph(self):
        graph = Graph()
        self.assertTrue(graph.explore(fresh(graph.caps)))
        graph.verify()
        return graph

    def test_real_paths_and_recovery(self):
        graph = self.graph()
        self.assertFalse(graph.issues)
        self.assertTrue(any(s.room == "generator" and (TOWER, "boss_defeated") in s.flags for s in graph.parents))
        trial = recovery(graph)
        self.assertFalse(trial.issues)
        complete = next(s for s in trial.parents if s.room == "dock" and (JUNGLE, "claimed") in s.flags)
        path = trial.path(complete)
        self.assertRegex(path, "water_marker.*signal_device.*kill/jungle_apex.*report/pathfinder.*dock")
        self.assertNotIn("jungle_cell", dict(complete.bag))
        with patch.object(content_paths, "recovery", return_value=None), self.assertRaisesRegex(ValueError, "복구 성공 0건"):
            content_check.check()
        with self.assertRaisesRegex(ValueError, "미완료 2/2 상한.*경로 staging_room"):
            content_check.check(limit=2)

    def test_milestones(self):
        for zone, quest, why in (("wreck", TOWER, "수락 전 조사"), ("office", TOWER, "수락 전 조사"),
                                  ("jungle_watch", JUNGLE, "첫 보고 직후"), ("jungle_road", JUNGLE, "첫 보고 직후")):
            with patch.dict(ROOMS[zone], requires=dict(quest=quest, flag="started", message="닫힘")):
                self.assertIn(why, str(self.graph().issues))

    def test_facility_routes(self):
        for zone in ("outpost_equipment", "outpost_weapon", "reserved_equipment", "reserved_weapon"):
            with patch.dict(ROOMS[zone], access={}):
                self.assertIn(f"{zone} 출입 제한 우회", str(self.graph().issues))
        with patch.dict(ROOMS["outpost_weapon"], requires=dict(quest=JUNGLE, flag="claimed")):
            self.assertIn("보고 후 outpost_supply_pass 출입 불가 outpost_weapon", self.graph().issues)

    def test_repair_requires_reentry(self):
        original = Graph.transitions

        def no_reentry(graph, state):
            for label, dest in original(graph, state):
                if dest.room == "generator" and state.room != dest.room and (TOWER, "generator_fixed") in state.flags:
                    continue
                yield label, dest

        with patch.object(Graph, "transitions", no_reentry):
            self.assertIn("수리 후 재진입 불가 generator", self.graph().issues)

    def test_battery_before_saturation(self):
        from world import rules

        original = rules._jungle

        def doubled(flag, state, bag):
            if flag == "road_marked" and state[flag] and not state["gate_open"] and not bag.get("jungle_cell"):
                return rules.QuestChange(flag=flag, give=(("jungle_cell", 2),))
            return original(flag, state, bag)

        with patch.object(rules, "_jungle", doubled), self.assertRaisesRegex(ValueError, "지급량 오류"):
            content_check.check()

    def test_shortcuts(self):
        with patch.dict(ROOMS["grass"]["exits"], 서="jungle_road"), patch.dict(ROOMS["jungle_road"]["exits"], 동="grass"):
            graph = self.graph()
            self.assertFalse(graph.issues)
            self.assertTrue(all((TOWER, "claimed") in s.flags for s in graph.parents if s.room == "jungle_road"))
        with patch.dict(ROOMS["jungle_road"]["exits"], 동="jungle_nest"), patch.dict(
                ROOMS["jungle_nest"]["exits"], 서="jungle_road"):
            output = str(self.graph().issues)
            self.assertIn("보호 장소 조기 접근", output)
            self.assertIn("jungle_road → 동→jungle_nest", output)

    def test_trapped_cycle_and_no_forced_escape(self):
        with patch.dict(ROOMS["jungle_gate"]["exits"], {"북": "jungle_nest"}, clear=True):
            graph = self.graph()
            self.assertIn("일반 이동 귀로 단절", graph.issues)
            self.assertIn("kill/jungle_apex", graph.issues["deep_jungle 보고·귀로 불가"])
        with patch.dict(ROOMS["hq_stairs_1f"], requires=dict(quest=TOWER, flag="claimed")), patch.dict(
                ROOMS["support_elevator"], requires=dict(quest=TOWER, flag="claimed")):
            self.assertIn("복귀 제한 또는 우회 support_roof", self.graph().issues)

    def test_no_supply(self):
        with patch.dict(ROOMS["wreck"], requires=dict(quest=TOWER, flag="generator_fixed")):
            output = str(self.graph().issues)
            self.assertIn("회수부품 3개", output)
            self.assertIn("generator_fixed", output)

    def test_consuming_before_holding_strands_only_one_branch(self):
        # Use real decisions and an independent submission permission.
        data = dict(steps=(("started", "commander", "npc", ""), ("hold", "box", "object", ""),
                           ("pay", "slot", "object", ""), ("claimed", "commander", "npc", "")),
                    requires=(JUNGLE, "claimed"), hints=tuple("abcde"),
                    investigations={"hold": dict(hold={"token": 1}, repeat="done"),
                                    "pay": dict(submit={"token": 1}, repeat="done")})
        token = dict(ITEMS["water"], operation_policy={"submit": True}, submit_to=("side", "slot"))
        self.enterContext(patch.dict(ITEMS, token=token))
        self.enterContext(patch.dict(QUESTS, side=data))
        self.enterContext(patch.dict(INTERACTABLES, box={"room": "dock"}, slot={"room": "dock"}))
        self.enterContext(patch.dict(QUESTS[JUNGLE]["rewards"]["items"], token=1))
        graph = self.graph()
        self.assertEqual(graph.caps["token"], 2)
        self.assertTrue(any(("side", "claimed") in s.flags for s in graph.parents))
        self.assertIn("inspect/slot", graph.issues["side 보고·귀로 불가"])
        data["investigations"]["pay"]["requires"] = ("hold",)
        self.assertFalse(self.graph().issues)

    def test_partial_projection(self):
        rooms, regions, membership = sample()
        rooms["a"]["map"] = {"layout": {"routes": {"동": {"via": [[1, 0], [1, 1]]}}}}
        catalog = build_catalog(rooms, regions, membership)
        self.assertEqual(list(content_check.map_errors(rooms, catalog)), [])
        rooms["b"]["map"] = {"layout": {"position": {"relative_to": "a", "offset": [2, 1]}}}
        catalog = build_catalog(rooms, regions, membership)
        self.assertEqual(public_hints(catalog, {"a": "0"}, []), ({}, {}))
        issues = list(content_check.map_errors(rooms, catalog))
        self.assertEqual(len(issues), 1, issues)
        self.assertRegex(issues[0], "b 근처 출발.*서.*경유점.*동.*1, 1")
