"""등록 입력을 복제해 기존 정책 위반과 정적 확장 허용 범위를 구분한다."""

from copy import deepcopy
from unittest import TestCase

from world.content import ENEMIES, ITEMS, ROOMS, SHOP_CATALOGS
from world.content.doors import DOORS
from world.content.interactables import INTERACTABLES
from world.content.validation.policies import door_errors, shop_errors
from world.content.validation.quests import quest_errors
from world.quests import QUESTS


class RegistryPolicyTests(TestCase):
    def test_sixth_shop_and_existing_requirements(self):
        shops = dict(SHOP_CATALOGS, extra=SHOP_CATALOGS["supply"])
        self.assertEqual(shop_errors(shops, ITEMS), [])
        del shops["supply"]
        self.assertIn("shops/supply: 필수 상점 누락", shop_errors(shops, ITEMS))
        shops["extra"] = {"purchase_catalog": ("missing", "battery"), "accepts": ("tool",)}
        items = dict(ITEMS, battery={**ITEMS["battery"], "purchase_unit_value": 0})
        issues = "\n".join(shop_errors(shops, items))
        self.assertIn("missing: 상점 아이템 정의", issues)
        self.assertIn("battery: 가격", issues)

    def test_third_door_must_own_both_ends_and_have_no_lock(self):
        extra = {**DOORS["recovery_room_door"], "name": "부두 문", "aliases": [],
                 "endpoints": (("dock", "북", "grass"), ("grass", "남", "dock"))}
        doors = dict(DOORS, extra=extra)
        self.assertEqual(door_errors(doors, ROOMS, ITEMS, INTERACTABLES), [])
        for changes, message in (
            ({"endpoints": (("dock", "북", "grass"), ("grass", "동", "wreck"))}, "왕복"),
            ({"endpoints": DOORS["hq_admin_door"]["endpoints"]}, "doors/hq_admin_door/endpoints[0]"),
            ({"endpoints": (("dock", "북"), ("grass", "남", "dock"))}, "연결 검사 생략"),
            ({"key_id": "hq_admin_key"}, "열쇠"),
            ({"lockable": True}, "잠금"),
            ({"initial_state": "LOCKED"}, "잠금"),
        ):
            with self.subTest(changes=changes):
                doors["extra"] = {**extra, **changes}
                issues = "\n".join(door_errors(doors, ROOMS, ITEMS, INTERACTABLES))
                self.assertIn("doors/extra", issues)
                self.assertIn(message, issues)

    def test_quest_boss_and_gate(self):
        self.assertEqual(quest_errors(QUESTS, ROOMS, ENEMIES, INTERACTABLES), [])
        rooms = deepcopy(ROOMS)
        rooms["ridge"]["enemies"].remove("alpha")
        self.assertIn("보스 alpha 배치", str(quest_errors(QUESTS, rooms, ENEMIES, INTERACTABLES)))
        rooms["ridge"]["enemies"].append("alpha")
        enemies = dict(ENEMIES, alpha={**ENEMIES["alpha"], "boss_quest": "deep_jungle"})
        self.assertIn("enemies/alpha/boss_quest", str(quest_errors(QUESTS, rooms, enemies, INTERACTABLES)))
        rooms["ridge"]["requires"]["message"] = " "
        self.assertIn("rooms/ridge/requires/message", str(quest_errors(QUESTS, rooms, ENEMIES, INTERACTABLES)))
        rooms["ridge"]["enemies"].append("alpha")
        self.assertIn("보스 alpha 배치", "\n".join(quest_errors(QUESTS, rooms, ENEMIES, INTERACTABLES)))

    def test_prerequisite_cycle_and_independent_format_issues(self):
        quests = deepcopy(QUESTS)
        quests["radio_tower"]["requires"] = ("deep_jungle", "started")
        self.assertTrue(any("순환" in error for error in quest_errors(quests, ROOMS, ENEMIES, INTERACTABLES)))
        quests["radio_tower"]["requires"] = ("deep_jungle",)
        quests["deep_jungle"]["steps"] = (*quests["deep_jungle"]["steps"][1:], ([],))
        first = quest_errors(quests, ROOMS, ENEMIES, INTERACTABLES)
        self.assertEqual(first, quest_errors(quests, ROOMS, ENEMIES, INTERACTABLES))
        for reason in ("quests/radio_tower/requires", "참조 검사 생략", "대상 검사 생략", "첫 started"):
            self.assertIn(reason, "\n".join(first))
