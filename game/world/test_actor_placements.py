"""최종 배치의 출처와 임무 지정 대상을 대조한다."""

from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from world.actors.schema import ActorSpawn
from world.content import DECLARATIONS, ITEMS, REGISTRY, SHOP_CATALOGS
from world.content.doors import DOORS
from world.content.interactables import INTERACTABLES
from world.content.probe import PROBE
from world.content.registry import register


def inspect(*spawns, regions=DECLARATIONS, facilities=INTERACTABLES, actors=()):
    extra = replace(PROBE, spawns=spawns, actors=actors, loot={})
    return register((*regions, extra), facilities, ITEMS, SHOP_CATALOGS, DOORS)


class PlacementTests(TestCase):
    def test_duplicate_unused_mixed_and_safe(self):
        spawn = ActorSpawn("other", "scavenger", "probe")
        for rows, evidence in (
            ((spawn, spawn), ("spawns[0]", "spawns[1]", "중복")),
            ((replace(spawn, room_id="grass"),), ("spawns[0]", "grass", "혼합")),
            ((replace(spawn, id="generator"),), ("spawns[0]", "INTERACTABLES[generator]")),
            ((replace(spawn, id="doctor"),), ("spawns[0]", "INTERACTABLES[doctor]")),
            ((replace(spawn, actor_id=[]),), ("spawns[0]", "참조 오류")),
            ((replace(spawn, room_id="missing"),), ("spawns[0]", "missing")),
        ):
            with self.subTest(rows=rows):
                self.assertTrue(any(all(k in s for k in evidence) for s in inspect(*rows).issues))
        for room in ("support_roof", "hq_stairs_1f"):
            issues = inspect(replace(spawn, room_id=room)).issues
            self.assertTrue(any("안전" in s and room in s and "spawns[0]" in s for s in issues))
        regions = deepcopy(DECLARATIONS)
        regions[1].rooms["grass"]["spawn_ids"] = {"hunter": "unused"}
        self.assertIn("spawn_ids[hunter]", str(inspect(regions=regions).issues))

    def test_add_move_and_remove_boss(self):
        spawn = ActorSpawn("entry:boss", "jungle_apex", "jungle_edge")
        self.assertIn("보스 jungle_apex 배치", str(inspect(spawn).issues))
        regions = deepcopy(DECLARATIONS)
        regions[-1].rooms["jungle_nest"]["enemies"].clear()
        self.assertIn("보스 jungle_apex 배치", str(inspect(regions=regions).issues))
        moved = inspect(spawn, regions=regions).require_valid()
        self.assertEqual(moved.by_actor["jungle_apex"], [spawn])
        self.assertIn(spawn, moved.by_room["jungle_edge"])
        self.assertEqual(moved.fixed, {"commander", "pathfinder", "alpha", "jungle_apex"})

    def test_link_requires_same_npc_and_single_placement(self):
        self.assertEqual(REGISTRY.npc_links["doctor"], "doctor")
        self.assertNotIn("generator", REGISTRY.npc_links)
        self.assertEqual((len(REGISTRY.npc_links), len(REGISTRY.spawns)), (22, 37))
        facilities = deepcopy(INTERACTABLES)
        guide = replace(REGISTRY.actors["pathfinder"], id="guide", name="검사 안내원")
        facilities["guide"] = dict(facilities["pathfinder"], room="probe", name=guide.name)
        spawn = ActorSpawn("probe:guide", guide.id, "probe")

        def build(*rows):
            return inspect(*rows, facilities=facilities, actors=(guide,))

        self.assertEqual(build(spawn).require_valid().npc_links["guide"], spawn.id)
        for rows in ((), (spawn, replace(spawn, id="double")), (replace(spawn, room_id="grass"),)):
            self.assertIn("INTERACTABLES[guide]", str(build(*rows).issues))
        for key, value in (("name", "다른 사람"), ("typeclass", "Commander"), ("actions", ["조사"])):
            facilities["guide"] = dict(facilities["pathfinder"], room="probe", name=guide.name)
            facilities["guide"][key] = value
            self.assertIn("NPC 정의·배치 불일치", str(build(spawn).issues))

    def test_non_npc_and_missing_service_cannot_replace_facilities(self):
        for identity, kind, key, capabilities, provider in (
            ("shared_container", "Container", "shared_container", ("dialogue",), "actor.entity"),
            ("extra", "Doctor", "doctor", ("dialogue",), "world.doctor"),
            ("extra", "Doctor", "doctor", ("dialogue", "medical"), "actor.entity"),
        ):
            with self.subTest(kind=kind, provider=provider):
                row = INTERACTABLES[key]
                actor = replace(REGISTRY.actors["pathfinder"], id=identity, name=row["name"],
                                aliases=row["aliases"], profiles={"dialogue": {"role": kind}},
                                capabilities=capabilities, action_provider_id=provider)
                spawn = ActorSpawn(identity, identity, row["room"])
                result = inspect(spawn, actors=(actor,), facilities={**INTERACTABLES, identity: row})
                self.assertNotIn(identity, result.npc_links)
                self.assertIn(f"INTERACTABLES[{identity}]", str(result.issues))

    def test_probe_hp_is_checked_against_the_selected_profile(self):
        for hp in (0, 200, True, 24):
            actor = replace(PROBE.actors[0], defaults={"state": "alive", "combat_state": {"hp": hp}})
            probe = replace(PROBE, actors=(actor,))
            result = register((*DECLARATIONS, probe), INTERACTABLES, ITEMS, SHOP_CATALOGS, DOORS)
            if hp == 24:
                result.require_valid()
            else:
                self.assertTrue(any("actors[0]" in s and "초기 HP" in s for s in result.issues))

    def test_trainer_role_must_match_its_provider(self):
        for identity, field, value in (
            ("instructor", "skill_id", "attack"),
            ("instructor", "attribute_id", "wisdom"),
            ("trainer_strength", "skill_id", "attack"),
            ("trainer_heavy", "attribute_id", "strength"),
        ):
            with self.subTest(identity=identity, field=field):
                facilities = deepcopy(INTERACTABLES)
                facilities[identity][field] = value
                result = inspect(facilities=facilities)
                self.assertNotIn(identity, result.npc_links)
                self.assertIn(f"INTERACTABLES[{identity}]", str(result.issues))
