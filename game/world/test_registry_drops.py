"""드롭·진행 물품 등록 경계와 실제 순수 추첨을 대조한다."""

from math import nextafter
from unittest import TestCase
from unittest.mock import Mock, patch

from world import final_content, loot_rules, rules
from world.content import ENEMIES, ITEMS, LOOT, SHOP_CATALOGS
from world.content.interactables import INTERACTABLES
from world.content.validation.drops import drop_errors, progression_errors
from world.quests import QUESTS


class RegisteredDropTests(TestCase):
    def errors(self, row, items=ITEMS):
        return drop_errors(ENEMIES, {**LOOT, "scavenger": row}, items)

    def test_three_paths_and_loaded_magazine_require_loot(self):
        row = {
            "resource": (1, (("ridge_predator_mark", 1),)),
            "quantities": {"ridge_predator_mark": (2, 2)},
            "special": (("special_supply_pass", 0.2),),
            "trophy": "generator_repair_part",
        }
        issues = self.errors(row)
        for path in ("resource.ridge_predator_mark", "special.special_supply_pass",
                     "trophy.generator_repair_part"):
            self.assertIn(f"LOOT.scavenger.{path}: 회수 금지 품목", issues)
        self.assertTrue(any("고유 품목 중복" in issue for issue in issues))
        mag = {**ITEMS["mag_9_standard"], "operation_policy": {"loot": False}}
        issues = self.errors(LOOT["scavenger"], {**ITEMS, "mag_9_standard": mag})
        self.assertIn("LOOT.stalker.special.tactical_pistol.mag_9_standard: 회수 금지 품목", issues)

    def test_single_stack_upper_bound_and_independent_rolls(self):
        items = {**ITEMS, "water": {**ITEMS["water"], "max_stack": 3}}
        row = {"resource": (1, (("water", 1),)), "quantities": {"water": (1, 3)}, "trophy": "water"}
        self.assertEqual(self.errors(row, items), [])
        row["quantities"]["water"] = (1, 4)
        self.assertIn("max_stack", str(self.errors(row, items)))
        self.assertEqual(self.errors(row), [])  # 상한 없음
        items["water"] = {**items["water"], "stackable": False, "max_stack": 1}
        self.assertEqual(self.errors(row, items), [])  # 개별 실물 4개
        items["water"]["unique_per_owner"] = True
        row = {"special": (("water", 0.3), ("water", 0.4))}
        self.assertEqual(self.errors(row, items), [])
        row["trophy"] = "water"
        self.assertIn("special+trophy.water: 한 시체에 고유 품목 중복", str(self.errors(row, items)))
        row = {"resource": (0, (("water", 1),)), "trophy": "water"}
        self.assertEqual(self.errors(row, items), [])

    def test_optional_special_and_resource_roundoff_have_distinct_results(self):
        self.assertIs(loot_rules.LOOT, LOOT)
        self.assertIs(final_content.LOOT, LOOT)
        row = {"resource": (1, (("water", .50), ("field_ration", .35), ("bandage", .1499999995))), "special": (("bandage", 0.2),)}
        self.assertEqual(self.errors(row), [])
        rng = Mock()
        rng.random.side_effect = (0, nextafter(1., 0.), 0.9)
        rng.randint.return_value = 1
        with patch.dict(LOOT, scavenger=row):
            self.assertEqual(loot_rules.roll_loot("scavenger", rng), [{"id": "bandage", "quantity": 1}])

    def test_invalid_shapes_do_not_mask_independent_failures(self):
        row = {"resource": (1, ()), "special": (("guard_carbine", 0.5),),
               "quantities": {"water": (3, 1)}, "firearms": {"guard_carbine": ("mag_9_standard", 0, 12)}}
        loot = {**LOOT, "scavenger": row, "missing": {"resource": (1,), "special": ([],)}}
        issues = drop_errors(ENEMIES, loot, ITEMS)
        self.assertEqual(issues, drop_errors(ENEMIES, loot, ITEMS))
        for cause in ("미등록 적", "빈 후보", "최소 ≤ 최대", "탄창 불일치", "부분 장전", "생략"):
            self.assertIn(cause, str(issues))
        for invalid in (True, -0.1, float("inf"), float("nan"), 1.1):
            self.assertTrue(self.errors({"resource": (invalid, (("water", 1),))}))
            self.assertTrue(self.errors({"special": (("water", invalid),)}))
        with patch.dict(LOOT, loot):
            self.assertIn("총기·탄창 불일치", str(final_content.errors()))

    def test_progression_resources_cannot_be_rerouted(self):
        self.assertEqual(progression_errors(QUESTS, SHOP_CATALOGS, ITEMS, INTERACTABLES), [])
        services = {**INTERACTABLES, "other": INTERACTABLES["supply_cache"]}
        del services["water_marker"]
        issues = progression_errors(QUESTS, SHOP_CATALOGS, ITEMS, services)
        self.assertIn("전용 SupplyCache 서비스 중복", str(issues))
        self.assertIn("전용 WaterMarker 서비스 누락", str(issues))
        for item, number in (("generator_repair_part", 3), ("jungle_cell", 1)):
            for key, operation, quantity in (("investigations", "submit", 1),
                                             ("investigations", "give", number),
                                             ("rewards", "items", number)):
                extra = {key: {operation: {item: quantity}}}
                issues = progression_errors({**QUESTS, "other": extra}, SHOP_CATALOGS, ITEMS)
                self.assertIn(f"QUESTS.other.{key}.{item}", str(issues))
            self.assertIn(item, str(progression_errors(
                QUESTS, {"extra": {"purchase_catalog": (item,)}}, ITEMS)))
            self.assertIn("회수 금지", str(self.errors({"trophy": item})))

        rogue = {"steps": (("other", "generator", "object", "조사"),)}
        self.assertIn("전용 대상 generator의 우회 사용", str(progression_errors(
            {**QUESTS, "other": rogue}, SHOP_CATALOGS, ITEMS)))

    def test_boss_random_equipment_and_invalid_fields(self):
        for row in ({"special": (("non_slip_boots", 0.1),)},
                    {"resource": (1, (("non_slip_boots", 1),))}):
            self.assertIn("보스 무작위 장비", str(drop_errors(ENEMIES, {**LOOT, "alpha": row}, ITEMS)))
        self.assertIn("지원하지 않는 드롭 필드", str(self.errors({"trophies": "water"})))

    def test_only_dedicated_sources_and_submission(self):
        profile = rules.new_profile()
        bag = profile["inventory"]
        bag["generator_repair_part"] = 1
        rules.claim_cache(profile)
        self.assertEqual(bag["generator_repair_part"], 3)
        rules.commander_talk(profile)
        rules.read_record(profile)
        rules.fix_generator(profile)
        self.assertNotIn("generator_repair_part", bag)
        profile["quests"]["radio_tower"]["claimed"] = True
        rules.jungle_talk(profile)
        rules.jungle_mark(profile, "road_marked")
        with self.assertRaises(rules.RuleError):
            rules.open_jungle_gate(profile)
        self.assertEqual(bag["jungle_cell"], 1)
        rules.jungle_mark(profile, "watch_marked")
        rules.open_jungle_gate(profile)
        self.assertNotIn("jungle_cell", bag)
        self.assertTrue(profile["quests"]["deep_jungle"]["gate_open"])
