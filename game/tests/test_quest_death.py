"""Public death settlement with an isolated quest, managed actor and native loot."""

from random import Random
from unittest.mock import patch

from typeclasses.loot import room_loot
from world import loot_rules, quests, rules
from world.actors import content, spawn
from world.bootstrap import CATEGORY
from world.content import DECLARATIONS, INTERACTABLES, ITEMS, SHOP_CATALOGS
from world.content.doors import DOORS
from world.content.registry import register
from world.item_entities import api
from world.item_entities.models import ItemRuntime
from world.item_runtime import VERSION
from world.loot_service import loot_snapshot
from world.test_quest_changes import extension

from tests.item_entity_fixture import NativeItemTest


class QuestDeathTests(NativeItemTest):
    def setUp(self):
        self.enterContext(patch.dict(INTERACTABLES, {
            "guide": dict(INTERACTABLES["pathfinder"], room="probe", name="검사 안내원"),
            "marker": dict(INTERACTABLES["maintenance_log"], room="probe", name="검사 표식"),
        }))
        index = register((*DECLARATIONS, extension()), INTERACTABLES, ITEMS, SHOP_CATALOGS, DOORS).require_valid()
        self.enterContext(patch.object(quests, "QUESTS", index.quests))
        self.enterContext(patch.object(rules, "REGISTRY", index))
        self.enterContext(patch.object(spawn, "REGISTRY", index))
        self.enterContext(patch.object(content, "ACTORS", index.actors))
        self.enterContext(patch.object(content, "ACTOR_SPAWNS", index.spawns))
        self.enterContext(patch.object(loot_rules, "LOOT", index.loot))
        super().setUp()
        self.enterContext(patch("world.shared_combat.delay"))
        self.enterContext(patch("typeclasses.loot.delay"))
        self.enterContext(patch("world.actions.loot_resolution.time", return_value=106))
        self.enterContext(patch("world.actions.loot_services.time", return_value=106))
        ItemRuntime.objects.update_or_create(pk=1, defaults={"version": VERSION})
        self.room1.db.zone_id = "probe"
        self.room1.tags.add("probe", category=CATEGORY)
        self.boss = spawn.create_actor("guard", self.room1, spawn_id="probe:guard")
        self.players = (self.char1, self.char2)
        for player in self.players:
            player.db.item_runtime_version = VERSION
            player.location = self.room1
            self.connect_character(player)
            player.change(lambda p: p["quests"]["deep_jungle"].update(claimed=True))

    def die(self, now=105, damage=(85, 85)):
        for player in self.players:
            player.location = self.boss.location
            self.boss.engage(player, now=now - 5)
        self.boss.db.contribution = {
            player.id: {"damage": amount, "last_action_at": now, "group": f"player:{player.id}"}
            for player, amount in zip(self.players, damage, strict=True)
        }
        self.boss.hp = 0
        self.boss.finish_death(self.char1, now=now, rng=Random(1))

    def assert_settled(self, expected, xp=(65, 65), count=1):
        profiles = [p.profile_snapshot() for p in self.players]
        self.assertEqual(tuple(p["quests"]["extra"]["boss_defeated"] for p in profiles), expected)
        self.assertEqual(tuple(p["xp"] for p in profiles), xp)
        self.assertEqual([p["kills"] for p in profiles], [count, count])
        self.assertEqual(len(room_loot(self.boss.location)), count)

    def test_late_acceptance_requires_new_death_and_native_loot_is_recoverable(self):
        self.char2.change(lambda p: p["quests"]["extra"].update(started=True))
        self.die()
        self.assert_settled((False, False))
        corpse, = room_loot(self.room1)
        self.assertEqual(len(loot_snapshot(corpse).entries), 3)
        fang = api.items_in_location("corpse_loot", owner_object=corpse).get(definition_id="fang")
        self.char1.change(lambda p: p["quests"]["extra"].update(started=True, checked=True))
        self.boss.finish_death(self.char1, now=106, rng=Random(1))
        self.assert_settled((False, False))
        for player in self.players:
            player.execute_cmd("시체에서 모두 가져")
        self.assertEqual(sum(p.profile()["credits"] - 20 for p in self.players), 50)
        self.assertEqual(sum(p.profile()["inventory"].get("fang", 0) for p in self.players), 1)
        self.assertFalse(api.items_in_location("corpse_loot", owner_object=corpse).exists())
        self.assertEqual(fang.quantity, 1)
        generation = self.boss.db.combat_generation
        self.boss.reconcile(now=150)
        self.assertEqual(self.boss.db.state, "alive")
        self.die(now=155)
        self.assertNotEqual(self.boss.db.combat_generation, generation)
        self.assert_settled((True, False), xp=(130, 130), count=2)

    def test_zero_xp_and_already_reported_participant(self):
        self.char1.change(lambda p: p["quests"]["extra"].update(
            started=True, checked=True, boss_defeated=True, claimed=True,
        ))
        self.char2.change(lambda p: p["quests"]["extra"].update(started=True, checked=True))
        before = self.char1.profile_snapshot()
        self.die(damage=(296, 1))
        self.assert_settled((True, True), xp=(130, 0))
        after = self.char1.profile_snapshot()
        for field in ("quests", "credits", "inventory"):
            self.assertEqual(after[field], before[field])

    def test_wrong_spawn_and_duplicate_management_tag_do_not_grant_credit(self):
        for player in self.players:
            player.change(lambda p: p["quests"]["extra"].update(started=True, checked=True))
        self.boss.db.spawn_id = "other"
        self.die()
        self.assert_settled((False, False))
        self.boss.reconcile(now=150)
        self.boss.db.spawn_id = "probe:guard"
        spawn.create_actor("guard", self.room1, spawn_id="probe:guard")
        self.die(now=155)
        self.assert_settled((False, False), xp=(130, 130), count=2)

    def test_displaced_target_keeps_combat_rewards(self):
        for player in self.players:
            player.change(lambda p: p["quests"]["extra"].update(started=True, checked=True))
        self.room2.db.zone_id = "grass"
        self.room2.tags.add("grass", category=CATEGORY)
        self.boss.location = self.room2
        self.die()
        self.assert_settled((False, False))
