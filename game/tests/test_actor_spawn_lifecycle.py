"""같은 방에 개별 배치된 동종 적의 B-1 선택과 전투 생명주기를 검증한다."""

from random import Random
from unittest.mock import Mock, patch

from evennia.objects.objects import DefaultCharacter
from server.conf.primal_inputfuncs import pz_action
from typeclasses.explorers import Explorer
from typeclasses.loot import room_loot
from world import rules, shared_combat
from world.actors.content import ACTOR_SPAWNS
from world.actors.schema import ActorSpawn
from world.actors.spawn import create_actor, ensure_spawn
from world.item_entities.models import ItemRuntime
from world.item_runtime import VERSION
from world.loot_entities.models import CurrencyLoot
from world.selection_numbers.api import descriptor, number_for
from world.selection_numbers.models import NumberScope
from world.state import multiplayer_state

from tests.base import WorldCommandTest


def number(actor):
    return number_for(descriptor(actor).reference)


class ActorSpawnLifecycleTests(WorldCommandTest):
    character_typeclass = Explorer

    def setUp(self):
        ItemRuntime.objects.get_or_create(pk=1, defaults={"version": VERSION})
        super().setUp()
        self.rooms = self.world_rooms()
        self.room = self.rooms["grass"]
        for module in ("world.shared_combat", "typeclasses.explorers", "typeclasses.loot"):
            self.enterContext(patch(module + ".delay", side_effect=lambda *args, **kwargs: Mock()))
        for module in ("world.shared_combat", "world.lifecycle", "typeclasses.explorers"):
            self.enterContext(patch(module + ".time", return_value=100))
        for player in (self.char1, self.char2):
            player.location = self.room
            player.push_state = Mock()
            self.connect_character(player)
        self.original = ACTOR_SPAWNS["grass:scavenger"]
        self.extra = ActorSpawn("grass:other", "scavenger", "grass")
        self.first = ensure_spawn(self.original, self.room)
        self.second = ensure_spawn(self.extra, self.room)

    def buttons(self):
        return {row["id"]: row["attack_action"] for row in multiplayer_state(self.char1, now=100)["enemies"]}

    def test_reorder_partial_visibility_reconnect_and_invalid_number(self):
        first, second = self.first, self.second
        before = {actor.spawn_id: (actor.pk, number(actor)) for actor in (first, second)}
        self.assertEqual({number(first), number(second)}, {1, 2})
        self.assertEqual(NumberScope.objects.get(
            scope_id=f"room:{self.room.pk}", group_id="actor:scavenger",
        ).next_number, 3)
        first.locks.add(f"view:id({self.char2.pk})")
        self.assertEqual(set(self.buttons()), {second.pk})
        for invalid in (number(first), 0, 99):
            self.char1.execute_cmd(f"어린청소룡 {invalid} 때려")
            self.assertIsNone(self.char1.combat_target())
        pz_action(self.session, {**self.buttons()[second.pk], "request_id": "visible-second"})
        self.assertEqual(self.char1.combat_target(), second)
        first.locks.add("view:all()")
        with patch.object(self.char1.sessions, "count", return_value=0):
            self.char1.at_post_unpuppet(account=self.account, session=self.session)
        self.assertIsNone(self.char1.location)
        self.char1.at_pre_puppet(self.account, session=self.session)
        with patch.object(DefaultCharacter, "at_post_puppet"):
            self.char1.at_post_puppet()
        self.assertEqual(self.char1.location, self.rooms["staging_room"])
        self.char1.location = self.room
        for spawn in (self.extra, self.original):
            actor = ensure_spawn(spawn, self.room)
            self.assertEqual((actor.pk, number(actor)), before[spawn.id])
            self.char1.execute_cmd(f"어린청소룡 {number(actor)} 때려")
            self.assertEqual(self.char1.combat_target(), actor)
            self.char1.leave_combat()

    def test_independent_claims_timers_death_loot_and_respawn(self):
        killed, survivor = sorted((self.first, self.second), key=number, reverse=True)
        self.assertEqual(number(killed), 2)
        with self.assertRaisesRegex(rules.RuleError, "번호"):
            shared_combat.start_combat(self.char1, "scavenger")
        self.assertIsNone(self.char1.combat_target())
        before = [(actor.pk, number(actor)) for actor in (killed, survivor)]
        actions = self.buttons()
        pz_action(self.session, {**actions[killed.pk], "request_id": "killed"})
        self.assertEqual(self.char1.combat_target(), killed)
        self.char2.execute_cmd(f"어린청소룡 {number(killed)} 때려")
        self.assertIsNone(self.char2.combat_target())
        self.char2.execute_cmd(f"어린청소룡 {number(survivor)} 때려")
        self.assertEqual(self.char2.combat_target(), survivor)
        self.assertEqual(killed.db.claim, f"player:{self.char1.pk}")
        self.assertEqual(survivor.db.claim, f"player:{self.char2.pk}")
        self.assertIsNot(killed.ndb.combat_task, survivor.ndb.combat_task)

        def other_state():
            return (survivor.hp, survivor.db.claim, tuple(survivor.db.combatants), survivor.db.next_attack_at,
                    survivor.db.combat_generation, self.char2.ndb.combat_reservation,
                    survivor.ndb.combat_task, self.char2.profile()["next_attack_at"], self.char2.ndb.combat_task)

        self.char2.resolve_combat_round(Random(1), now=self.char2.profile()["next_attack_at"])
        self.assertLess(survivor.hp, survivor.max_hp)
        unchanged = other_state()
        killed.hp = 1
        self.char1.resolve_combat_round(Random(1), now=self.char1.profile()["next_attack_at"])
        self.assertEqual(killed.db.state, "respawning")
        self.assertIsNone(killed.ndb.combat_task)
        self.assertEqual(other_state(), unchanged)
        self.assertEqual([p.profile()["xp"] for p in (self.char1, self.char2)], [22, 0])
        corpse, = room_loot(self.room)
        self.assertEqual(corpse.db.source_spawn, killed.spawn_id)
        currency = CurrencyLoot.objects.get(owner_object=corpse)
        self.assertEqual((currency.quantity, currency.reserved_player_id), (8, self.char1.pk))
        self.assertEqual(descriptor(currency).scope_id, f"corpse_loot:{corpse.pk}")
        self.assertEqual([(actor.pk, number(actor)) for actor in (killed, survivor)], before)
        self.assertEqual(set(self.buttons()), {survivor.pk})
        with self.assertRaisesRegex(rules.RuleError, "번호"):
            shared_combat.start_combat(self.char1, "scavenger")
        killed.reconcile(now=killed.db.respawn_at)
        self.assertEqual((killed.db.state, killed.hp), ("alive", killed.max_hp))
        self.assertEqual([(actor.pk, number(actor)) for actor in (killed, survivor)], before)
        self.assertEqual(other_state(), unchanged)
        survivor.ndb.combat_task.remove.assert_not_called()
        pz_action(self.session, {**actions[killed.pk], "request_id": "before-respawn"})
        self.assertIsNone(self.char1.combat_target())
        self.assertIsNone(killed.db.claim)
        self.assertEqual(other_state(), unchanged)
        pz_action(self.session, {**self.buttons()[killed.pk], "request_id": "after-respawn"})
        self.assertEqual(self.char1.combat_target(), killed)

    def test_hole_and_empty_group_do_not_redirect_old_button(self):
        old = self.buttons()[self.first.pk]
        original_number = number(self.second)
        self.first.location = self.rooms["dock"]
        third = create_actor("scavenger", self.room)
        self.assertEqual((number(self.second), number(third)), (original_number, 3))
        self.second.location = self.rooms["dock"]
        third.delete()
        replacement = create_actor("scavenger", self.room)
        self.assertEqual(number(replacement), 1)
        pz_action(self.session, {**old, "request_id": "stale"})
        self.assertIsNone(self.char1.combat_target())
        pz_action(self.session, {**self.buttons()[replacement.pk], "request_id": "fresh"})
        self.assertEqual(self.char1.combat_target(), replacement)

    def test_movement_and_fixed_location_audit(self):
        from evennia import create_object, search_tag
        from typeclasses.zone_rooms import ZoneRoom
        from world.actors.spawn import audit_registered_spawns, managed_spawn
        from world.bootstrap import CATEGORY

        self.second.tags.remove(self.extra.id, category="primal_actor_spawn")
        self.first.hp = 7
        self.first.location = self.rooms["trail"]
        self.assertEqual(managed_spawn(self.first, "scavenger"), self.original)
        self.assertEqual(audit_registered_spawns(), [])
        self.assertEqual((self.first.location, self.first.hp), (self.rooms["trail"], 7))
        for identity in ("commander", "jungle_nest:jungle_apex"):
            spawn = ACTOR_SPAWNS[identity]
            actor, = search_tag(identity, category="primal_actor_spawn")
            actor.location = self.rooms["jungle_edge"]
            self.assertIsNone(managed_spawn(actor, spawn.actor_id))
            self.assertEqual(audit_registered_spawns(), [f"Actor Spawn 위치 이탈: {identity} (#{actor.pk})"])
            self.assertEqual(actor.location, self.rooms["jungle_edge"])
            actor.location = self.rooms[spawn.room_id]
        actor.hp = 0
        actor.db.state = "respawning"
        actor.db.respawn_at = 300
        self.assertEqual(audit_registered_spawns(), [])
        actor.reconcile(now=300)
        self.assertEqual(actor.db.state, "alive")
        self.assertEqual(managed_spawn(actor, spawn.actor_id), spawn)
        impostor = create_object(ZoneRoom, key="다른 둥지")
        impostor.db.zone_id = spawn.room_id
        actor.location = impostor
        self.assertIsNone(managed_spawn(actor, spawn.actor_id))
        impostor.tags.add(spawn.room_id, category=CATEGORY)
        self.assertIsNone(managed_spawn(actor, spawn.actor_id))
        self.assertTrue(audit_registered_spawns())

    def test_displaced_fixed_actor_is_rejected_before_world_writes(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from evennia import search_tag
        from world.actors.validation import ActorDefinitionError
        from world.bootstrap import build_world

        self.second.tags.remove(self.extra.id, category="primal_actor_spawn")
        wrong = self.rooms["jungle_edge"]
        for identity in ("commander", "jungle_nest:jungle_apex"):
            spawn = ACTOR_SPAWNS[identity]
            actor, = search_tag(identity, category="primal_actor_spawn")
            room = self.rooms[spawn.room_id]
            actor.location = actor.home = wrong
            for operation in (build_world, lambda: ensure_spawn(spawn, room)):
                with self.subTest(identity=identity, operation=operation), CaptureQueriesContext(connection) as sql:
                    with self.assertRaisesRegex(ActorDefinitionError, "위치 이탈"):
                        operation()
                    self.assertEqual((actor.location, actor.home), (wrong, wrong))
                    self.assertFalse([q for q in sql if q["sql"].split()[0] in {"UPDATE", "INSERT", "DELETE"}])
            actor.location = actor.home = room
