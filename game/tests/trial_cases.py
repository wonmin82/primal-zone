"""정상 완주와 분리한 실제 시험 패키지의 실패·경계 사례."""

from random import Random
from unittest.mock import Mock, patch

from typeclasses.loot import room_loot
from world import credential_service, item_inventory, navigation, rules
from world.actors import spawn
from world.bootstrap import CATEGORY
from world.content import ENEMIES, QUESTS, REGISTRY, ROOMS
from world.item_entities.models import ItemRuntime
from world.item_runtime import VERSION
from world.map_metadata import catalog

from tests.item_entity_fixture import NativeItemTest


class TrialCases(NativeItemTest):
    def setUp(self):
        super().setUp()
        self.enterContext(patch("world.shared_combat.delay"))
        self.enterContext(patch("typeclasses.loot.delay"))
        ItemRuntime.objects.update_or_create(pk=1, defaults={"version": VERSION})
        for room, zone in ((self.room1, "trial_chamber"), (self.room2, "trial_entry")):
            room.db.zone_id = zone
            room.tags.add(zone, category=CATEGORY)
        self.boss = spawn.create_actor("trial_guard", self.room1, spawn_id="trial_chamber:guard")
        self.players = (self.char1, self.char2)
        for player in self.players:
            player.db.item_runtime_version = VERSION
            player.location = self.room1
            player.push_state = Mock()
            self.connect_character(player)
            player.change(lambda p: p["quests"]["deep_jungle"].update(claimed=True))

    def test_gate_and_catalog(self):
        self.assertEqual((len(ROOMS), len(ENEMIES), len(QUESTS), len(catalog().sheets)), (70, 9, 3, 9))
        self.assertEqual(sum(len(row["exits"]) for row in ROOMS.values()), 150)
        self.assertEqual(REGISTRY.npc_links["trial_guide"], "trial_entry:guide")
        profile = rules.new_profile()
        for reported in (False, True):
            profile["quests"]["deep_jungle"]["claimed"] = reported
            self.assertEqual(navigation.entry_block(profile, "trial_entry") is None, reported)
            for started in (False, True):
                for inspected in (False, True):
                    profile["quests"]["trial"].update(started=started, inspected=inspected)
                    self.assertEqual(navigation.entry_block(profile, "trial_chamber") is None,
                                     reported and started and inspected)

    def kill(self, now):
        for player in self.players:
            player.location = self.boss.location
            self.boss.engage(player, now=now - 5)
        self.boss.db.contribution = {
            p.id: {"damage": 12, "last_action_at": now, "group": f"player:{p.id}"} for p in self.players
        }
        self.boss.hp = 0
        self.boss.finish_death(self.char1, now=now, rng=Random(1))

    def settled(self, flags, count):
        states = [p.profile_snapshot() for p in self.players]
        self.assertEqual([p["quests"]["trial"]["boss_defeated"] for p in states], flags)
        self.assertEqual([(p["xp"], p["kills"]) for p in states], [(11 * count, count)] * 2)
        self.assertEqual(len(room_loot(self.boss.location)), count)

    def test_mixed_participation(self):
        self.char2.change(lambda p: p["quests"]["trial"].update(started=True))
        self.kill(105)
        self.settled([False, False], 1)
        self.char1.change(lambda p: p["quests"]["trial"].update(started=True, inspected=True))
        self.boss.finish_death(self.char1, now=106, rng=Random(1))
        self.settled([False, False], 1)
        generation = self.boss.db.combat_generation
        self.boss.reconcile(now=150)
        self.kill(155)
        self.assertNotEqual(generation, self.boss.db.combat_generation)
        self.settled([True, False], 2)

    def test_displaced_guard(self):
        for player in self.players:
            player.change(lambda p: p["quests"]["trial"].update(started=True, inspected=True))
        self.boss.location = self.room2
        self.kill(105)
        self.settled([False, False], 1)

    def test_wrong_spawn(self):
        for player in self.players:
            player.change(lambda p: p["quests"]["trial"].update(started=True, inspected=True))
        self.boss.db.spawn_id = "other"
        self.kill(105)
        self.settled([False, False], 1)

    def test_failed_report(self):
        player = self.char1
        player.location = self.room2
        player.change(lambda p: p["quests"]["trial"].update(started=True, inspected=True, boss_defeated=True))
        target = rules.QuestTarget("trial_guide", "trial_entry", "trial_entry:guide")

        def report():
            credential_service.issuer_talk(player, "trial", "report", lambda: target)

        for owner, method in ((item_inventory, "grant"), (player, "save_profile")):
            original = getattr(owner, method)

            def fail(*args, original=original, **kwargs):
                original(*args, **kwargs)
                raise RuntimeError("after write")

            before = self.atomic_state()
            with patch.object(owner, method, side_effect=fail), self.assertRaisesRegex(RuntimeError, "after write"):
                report()
            player.attributes.reset_cache()
            self.assertEqual(self.atomic_state(), before)
        report()
        committed = self.atomic_state()
        self.assertEqual(player.profile_snapshot()["inventory"], {"bandage": 1})
        with self.assertRaises(rules.RuleError):
            report()
        self.assertEqual(self.atomic_state(), committed)
