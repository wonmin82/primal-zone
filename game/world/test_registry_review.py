"""조립 단계와 기존 공개 검사에서 같은 변형을 대조한다."""

from copy import deepcopy
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from world import final_content
from world.content import DECLARATIONS, ITEMS, LOOT, ROOMS, SHOP_CATALOGS
from world.content.doors import DOORS
from world.content.integrity import errors
from world.content.interactables import INTERACTABLES
from world.content.probe import PROBE
from world.content.registry import register
from world.content.schema import Link
from world.quests import QUESTS
from world.test_headquarters import content_targets


def registered(regions=DECLARATIONS, targets=INTERACTABLES):
    return register(regions, targets, ITEMS, SHOP_CATALOGS, DOORS).issues


class RegistryReviewTests(TestCase):
    def test_required_flags_roles_and_targets(self):
        for i, quest_id, flag, target in (
            (1, "radio_tower", "record_read", "maintenance_log"),
            (2, "deep_jungle", "watch_marked", "watch_marker"),
        ):
            for change in ("rename", "remove", "target", "role"):
                with self.subTest(quest=quest_id, change=change):
                    regions = deepcopy(DECLARATIONS)
                    quest = regions[i].quests[quest_id]
                    steps = list(quest["steps"])
                    if change == "remove":
                        del steps[1]
                        quest["hints"] = quest["hints"][:1] + quest["hints"][2:]
                    else:
                        steps[1] = ("bad_flag" if change == "rename" else flag,
                                    "doctor" if change == "target" else target,
                                    "npc" if change == "role" else "object", "확인")
                    quest["steps"] = tuple(steps)
                    self.assertIn(f"steps/{flag}", str(registered(regions)))
                    with patch.dict(QUESTS, {quest_id: quest}):
                        self.assertIn(f"steps/{flag}", str(errors(content_targets())))
            targets = content_targets()
            targets[target]["typeclass"] = "EmergencyLightCache"
            for issues in (registered(targets=targets), errors(targets)):
                self.assertTrue(any(flag in issue and target in issue for issue in issues))

    def test_room_field_errors_survive_other_invalid_references(self):
        regions = deepcopy(DECLARATIONS)
        invalid = {"hints": [{"target": [], "action": "조사"}],
                   "facility_lights": [None], "access": {"credential": [], "available": True}}
        invalid.update(exposure=[], light_profile=[])
        regions[1].rooms["grass"].update(invalid)
        with patch.dict(ROOMS["grass"], invalid):
            for issues in (registered(regions), errors(content_targets())):
                for field in ("exposure", "light_profile"):
                    self.assertTrue(any("grass" in s and field in s for s in issues))
                for path in ("grass.hints[0].target", "grass.facility_lights[0]", "grass.access.credential"):
                    self.assertTrue(any(path in s and "생략" in s for s in issues), issues)

    def test_light_diagnostics_keep_field_path_and_category(self):
        regions = deepcopy(DECLARATIONS)
        lights = [{"always_on": True, "strength": 0}, {"power": "unknown", "strength": 4}]
        regions[1].rooms["office"]["facility_lights"] = lights
        with patch.dict(ROOMS["office"], facility_lights=lights):
            for issues in (registered(regions), errors(content_targets())):
                for field in ("[0].strength", "[1].power"):
                    self.assertTrue(any(f"office.facility_lights{field}" in issue and "시설 조명" in issue
                                        for issue in issues), issues)

    def test_unrelated_exit_error_does_not_hide_roof_policy(self):
        regions = deepcopy(DECLARATIONS)
        regions[0].rooms["support_roof"]["safe"] = False
        regions[1].rooms["grass"]["exits"] = None
        with patch.dict(ROOMS["support_roof"], safe=False), patch.dict(ROOMS["grass"], exits=None):
            for issues in (registered(regions), errors(content_targets())):
                self.assertTrue(any("grass" in s and "생략" in s for s in issues))
                self.assertTrue(any("support_roof" in s and "안전" in s for s in issues))

    def test_services_use_the_supplied_instances(self):
        for identity, change, expected in (
            ("doctor", {"room": "dock"}, "doctor: 본부 서비스"),
            ("doctor", {"actions": []}, "Doctor 행동"),
            ("extra", INTERACTABLES["supply_cache"], "전용 SupplyCache 서비스 중복"),
        ):
            targets = content_targets()
            targets.setdefault(identity, {}).update(change)
            for issues in (registered(targets=targets), errors(targets)):
                self.assertIn(expected, str(issues))

    def test_zero_chance_is_not_an_acquisition_path(self):
        regions = deepcopy(DECLARATIONS)
        target = "regeneration_module"
        row = regions[2].loot["shellback"]
        row["special"] = tuple(pair for pair in row["special"] if pair[0] != target)
        for chance in (0, .1):
            row["resource"] = (chance, ((target, 1),))
            row.pop("quantities", None)
            with patch.dict(LOOT, shellback=row):
                self.assertEqual(final_content.acquisition_matrix()[target], ["shellback:drop"] if chance else [])
                for issues in (registered(regions), final_content.errors(), errors(content_targets())):
                    self.assertEqual(issues, [] if chance else [f"{target}: 획득 경로가 없습니다."])
        row["resource"] = (0, (("water", 1),))
        row["special"] = LOOT["shellback"]["special"]
        self.assertEqual(registered(regions), [])

    def test_derived_exit_reports_original_link_and_blocked_field(self):
        regions = deepcopy(DECLARATIONS)
        regions[-1].rooms["jungle_edge"]["blocked_exits"] = {"북동": "통행 금지"}
        probe = replace(PROBE, links=(Link("jungle_edge", "북동", "probe"),))
        issues = registered((*regions, probe))
        for name in ("북동", "ne", "ㅂㄷ"):
            self.assertTrue(any(f"명령 {name} 충돌" in s and "links[0]" in s
                                and "jungle_edge].blocked_exits[북동]" in s for s in issues), issues)
