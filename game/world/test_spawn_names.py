"""T37·T44 — 최종 배치와 실제 생성 가능한 방 선택 키의 충돌."""

from copy import deepcopy
from unittest import TestCase

from world import targets
from world.content import DECLARATIONS, ITEMS, REGISTRY, SHOP_CATALOGS
from world.content.doors import DOORS
from world.content.interactables import INTERACTABLES
from world.content.registry import register
from world.loot_assets import asset_name
from world.selection_numbers import keys


def inspect(*markers, items=ITEMS):
    facilities = dict(INTERACTABLES)
    for i, (room, name) in enumerate(markers):
        facilities[f"marker{i}"] = dict(INTERACTABLES["shared_container"], name=name, room=room)
    return register(DECLARATIONS, facilities, items, SHOP_CATALOGS, DOORS)


class SpawnNamesTests(TestCase):
    def test_same_scope_and_different_group_with_both_sources(self):
        self.assertIs(targets.normalized, keys.normalized)
        for left, right in (("시험 표식", "시험-표식"), ("Test 표식", "t.E_st표식")):
            with self.subTest(left=left):
                issues = inspect(("grass", left), ("grass", right)).issues
                self.assertTrue(any(all(part in message for part in (
                    "room:grass", left, right, targets.normalized(left), "INTERACTABLES[marker0]",
                    "INTERACTABLES[marker1]", "definition:interactable:marker0", "definition:interactable:marker1",
                )) for message in issues), issues)
                inspect(("grass", left), ("dock", right)).require_valid()

    def test_actor_name_not_alias_or_corpse_display_name(self):
        enemy = REGISTRY.actors["scavenger"]
        for name, group in ((enemy.name, "actor:scavenger"), ("시-체", "world:corpse")):
            with self.subTest(name=name):
                issues = inspect(("grass", name)).issues
                self.assertTrue(any(group in s and "grass" in s and "marker0" in s for s in issues), issues)
        inspect(("dock", "시체"), ("dock", "대장"), ("grass", f"{enemy.name} 시체")).require_valid()

    def test_both_door_endpoints_use_the_base_name(self):
        for identity, door in DOORS.items():
            for i, (room, _, _) in enumerate(door["endpoints"]):
                with self.subTest(room=room):
                    issues = inspect((room, "문")).issues
                    self.assertTrue(any(f"DOORS[{identity}].endpoints[{i}]" in s and "world:door" in s
                                        and f"room:{room}" in s for s in issues), issues)
        inspect(("grass", "문")).require_valid()

    def test_direct_ground_sources_and_local_decay(self):
        for entry in ({"kind": "currency"}, {"kind": "item", "id": "water"}):
            with self.subTest(entry=entry):
                name = asset_name(entry)
                issues = inspect(("dock", name)).issues
                self.assertTrue(any("world:ground_source" in s and name in s for s in issues), issues)
        items = deepcopy(ITEMS)
        items["water"]["operation_policy"]["drop"] = False
        name = items["water"]["name"]
        issues = inspect(("grass", name), items=items).issues
        self.assertTrue(any("LOOT[scavenger].water" in s and "world:ground_source" in s
                            for s in issues), issues)
        inspect(("dock", name), ("grass", ITEMS["jungle_cell"]["name"]), items=items).require_valid()

    def test_headquarters_and_explicit_spawns(self):
        from world.content.probe import PROBE

        facilities = deepcopy(INTERACTABLES)
        for name in ("붕_대", "보-급.칩", "관리실-열쇠"):
            facilities["hq_admin_key_cabinet"]["name"] = name
            result = register(DECLARATIONS, facilities, ITEMS, SHOP_CATALOGS, DOORS)
            if name == "관리실-열쇠":
                result.require_valid()
            else:
                self.assertTrue(any("hq_lounge" in s and "world:ground_source" in s
                                    and name in s for s in result.issues))
        self.assertIn("world:door", str(inspect(("hq_admin_office", "문.")).issues))
        inspect(("hq_admin_office", "관리실 문")).require_valid()
        facilities["marker"] = dict(facilities["shared_container"], room="probe", name="시-체")
        result = register((*DECLARATIONS, PROBE), facilities, ITEMS, SHOP_CATALOGS, DOORS)
        self.assertTrue(any("world:corpse" in s and "probe" in s for s in result.issues))

    def test_public_integrity_checks_supplied_facilities_like_registration(self):
        from world.content.integrity import errors

        for room, name, group in (
            ("hq_admin_office", "문.", "world:door"),
            ("grass", "시-체", "world:corpse"),
            ("hq_lounge", "붕_대", "world:ground_source"),
            ("hq_lounge", "보-급.칩", "world:ground_source"),
            ("hq_lounge", "관리실-열쇠", None),
            ("hq_admin_office", "관리실 문", None),
        ):
            with self.subTest(room=room, name=name):
                marker = dict(INTERACTABLES["shared_container"], room=room, name=name)
                facilities = {**INTERACTABLES, "marker": marker}
                registration = register(DECLARATIONS, facilities, ITEMS, SHOP_CATALOGS, DOORS)
                for issues in (registration.issues, errors(facilities)):
                    if group is None:
                        self.assertEqual(issues, [])
                    else:
                        self.assertTrue(any(group in s and "INTERACTABLES[marker]" in s
                                            and name in s for s in issues), issues)

    def test_supplied_npc_names_are_assembled_without_mutating_runtime(self):
        from world.content.integrity import errors

        for identity in ("trainer_attack", "supply_shopkeeper"):
            facilities = deepcopy(INTERACTABLES)
            original = REGISTRY.actors[identity].name
            facilities[identity]["name"] = "붕_대"
            registered = register(DECLARATIONS, facilities, ITEMS, SHOP_CATALOGS, DOORS)
            for issues in (registered.issues, errors(facilities)):
                self.assertTrue(any("world:ground_source" in s and f"actor:{identity}" in s
                                    and "붕_대" in s for s in issues), issues)
            self.assertEqual(REGISTRY.actors[identity].name, original)
