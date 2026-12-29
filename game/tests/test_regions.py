"""지역 콘텐츠 참조, 월드 동기화, 두 번째 탐사의 실제 동선을 검증한다."""

from copy import deepcopy
from random import Random
from unittest.mock import Mock, patch

from evennia import create_object
from typeclasses.explorers import Explorer
from typeclasses.interactables import INTERACTABLES
from typeclasses.loot import Corpse, room_loot
from typeclasses.parties import invite, respond
from world import rules
from world.bootstrap import build_world, stale_definitions
from world.content import ENEMIES, REGIONS, ROOM_REGION, ROOMS
from world.content.integrity import errors
from world.shared_combat import room_enemies

from tests.base import WorldCommandTest


class RegionTests(WorldCommandTest):
    character_typeclass = Explorer

    def setUp(self):
        self.enterContext(patch("typeclasses.explorers.time", return_value=100))
        super().setUp()
        self.rooms = self.world_rooms()
        for player in (self.char1, self.char2):
            player.location = self.rooms["dock"]
            player.home = self.rooms["dock"]
            player.push_state = Mock()
            self.connect_character(player)
        for module in ("enemies", "explorers", "loot"):
            self.enterContext(patch("world.shared_combat.delay" if module == "enemies" else f"typeclasses.{module}.delay"))

    def override_actor_hp(self, actor_id, hp):
        from dataclasses import replace

        from world.actors import content

        actor = content.ACTORS[actor_id]
        # Keep the declaration valid without changing the existing instance under test.
        definition = replace(actor, profiles={"combat": {**actor.profiles["combat"], "hp": hp}},
                             defaults={**actor.defaults, "combat_state": {"hp": hp}})
        return patch.object(content, "ACTORS", {**content.ACTORS, actor_id: definition})

    def test_bootstrap_definition_hp_keeps_full_idle_and_scaled_encounters(self):
        enemy = next(obj for obj in room_enemies(self.rooms["ridge"]) if obj.combat_definition_id == "alpha")
        current_id = enemy.combat_definition_id
        for hp, old_max, new_max, combat, expected in ((190, 190, 270, False, 270), (150, 190, 270, False, 150),
                                                       (270, 270, 190, False, 190), (150, 270, 190, False, 150),
                                                       (190, 190, 270, True, 190)):
            with self.subTest(hp=hp, old_max=old_max, new_max=new_max, combat=combat):
                enemy.hp, enemy.max_hp = hp, old_max
                enemy.db.state = "alive"
                enemy.db.combatants = [self.char1.pk] if combat else []
                enemy.db.scaling_participants = 1
                with self.override_actor_hp(current_id, new_max):
                    build_world()
                self.assertEqual((enemy.hp, enemy.max_hp), (expected, new_max))
        enemy.hp, enemy.max_hp = 200, 297
        enemy.db.combatants = [self.char1.pk, self.char2.pk]
        enemy.db.scaling_participants = 2
        with self.override_actor_hp(current_id, 170):
            build_world()
        self.assertEqual((enemy.hp, enemy.max_hp, enemy.db.scaling_participants), (200, 297, 2))

    def test_content_integrity_and_stable_first_region(self):
        self.assertEqual(errors(INTERACTABLES), [])
        self.assertEqual(len(REGIONS), 3)
        self.assertEqual(len(ROOMS), 67)
        self.assertEqual(
            set(REGIONS["outpost"]["rooms"]),
            {
                "dock",
                "grass",
                "wreck",
                "trail",
                "office",
                "generator",
                "marsh",
                "ridge",
            },
        )
        self.assertEqual(ROOM_REGION["jungle_nest"], "deep_jungle")
        self.assertEqual(
            len({key for room in ROOMS.values() for key in room["enemies"]}), len(ENEMIES)
        )
        self.assertEqual(stale_definitions(), [])

    def test_optional_observation_message_integrity(self):
        requirement = ROOMS["ridge"]["requires"]
        without_message = dict(requirement)
        without_message.pop("observe_message")
        with patch.dict(ROOMS["ridge"], {"requires": without_message}):
            self.assertEqual(errors(INTERACTABLES), [])
        for invalid in (None, "", "   ", 1):
            with self.subTest(value=invalid), patch.dict(requirement, observe_message=invalid):
                self.assertTrue(any("관찰 차단 문구" in error for error in errors(INTERACTABLES)))

    def test_bootstrap_updates_static_content_without_resetting_runtime(self):
        room = self.rooms["jungle_road"]
        enemy = room_enemies(room)[0]
        enemy.hp = 7
        enemy.db.state = "respawning"
        enemy.db.respawn_at = 999999
        corpse = Corpse.from_enemy(
            enemy, {f"player:{self.char1.id}": {self.char1.id: 10}}, 100, Random(2)
        )
        other = room_enemies(self.rooms["jungle_watch"])[0]
        old_corpse = Corpse.from_enemy(
            other, {f"player:{self.char1.id}": {self.char1.id: 10}}, 100, Random(2)
        )
        old_corpse.reconcile(now=130)
        ground = room_loot(self.rooms["jungle_watch"], corpse=False)[0]
        self.char1.change(lambda profile: profile.update(credits=87))
        identity = enemy.id
        first = {key: obj.id for key, obj in self.rooms.items()}
        exits = sum(len(obj.exits) for obj in self.rooms.values())
        interactables = sum(
            len(
                [
                    obj
                    for obj in room.contents
                    if obj.is_typeclass("typeclasses.interactables.ActionObject", exact=False)
                ]
            )
            for room in self.rooms.values()
        )
        with patch.dict(ROOMS["jungle_road"], {"name": "수몰된 길", "desc": "변경된 정적 설명"}):
            build_world()
            self.assertEqual(room.key, "수몰된 길")
            self.assertEqual(room.db.desc, "변경된 정적 설명")
        updated = build_world()
        self.assertEqual({key: obj.id for key, obj in updated.items()}, first)
        self.assertEqual(sum(len(obj.exits) for obj in updated.values()), exits)
        self.assertEqual(
            sum(
                len(
                    [
                        obj
                        for obj in room.contents
                        if obj.is_typeclass("typeclasses.interactables.ActionObject", exact=False)
                    ]
                )
                for room in updated.values()
            ),
            interactables,
        )
        self.assertEqual(
            (enemy.id, enemy.hp, enemy.db.state, enemy.db.respawn_at),
            (identity, 7, "respawning", 999999),
        )
        self.assertEqual(room_loot(room)[0].id, corpse.id)
        self.assertEqual(room_loot(self.rooms["jungle_watch"], corpse=False)[0].id, ground.id)
        self.assertEqual(self.char1.profile()["credits"], 87)

    def test_bootstrap_syncs_enemy_max_hp_without_healing(self):
        enemy = room_enemies(self.rooms["jungle_road"])[0]
        self.assertEqual(enemy.max_hp, 105)
        enemy.hp = 37
        with self.override_actor_hp("shellback", 100):
            build_world()
            self.assertEqual((enemy.max_hp, enemy.hp), (100, 37))
        enemy.hp = 95
        with self.override_actor_hp("shellback", 80):
            build_world()
            self.assertEqual((enemy.max_hp, enemy.hp), (80, 80))

    def test_bootstrap_syncs_respawning_and_engaged_enemy_without_reset(self):
        enemy = room_enemies(self.rooms["jungle_road"])[0]
        enemy.db.state = "respawning"
        enemy.hp = 0
        enemy.db.respawn_at = 999999
        enemy.db.claim = "player:123"
        enemy.db.claim_last_activity = 100
        enemy.db.combatants = [self.char1.id]
        enemy.db.contribution = {self.char1.id: {"damage": 12, "last_action_at": 100}}
        enemy.db.threat = {self.char1.id: 12}
        enemy.db.enemy_round = 3
        enemy.db.next_attack_at = 102.5
        enemy.db.last_activity = 100
        before = (
            enemy.db.state, enemy.hp, enemy.db.respawn_at, enemy.db.claim,
            enemy.db.claim_last_activity, enemy.db.combatants, enemy.db.contribution,
            enemy.db.threat, enemy.db.enemy_round, enemy.db.next_attack_at,
            enemy.db.last_activity,
        )
        with self.override_actor_hp("shellback", 100):
            build_world()
            self.assertEqual(enemy.max_hp, 100)
            self.assertEqual(
                (
                    enemy.db.state, enemy.hp, enemy.db.respawn_at, enemy.db.claim,
                    enemy.db.claim_last_activity, enemy.db.combatants, enemy.db.contribution,
                    enemy.db.threat, enemy.db.enemy_round, enemy.db.next_attack_at,
                    enemy.db.last_activity,
                ),
                before,
            )
        enemy.db.state = "alive"
        enemy.hp = 37
        with self.override_actor_hp("shellback", 110):
            build_world()
            self.assertEqual((enemy.max_hp, enemy.hp), (110, 37))
            self.assertEqual((enemy.db.combatants, enemy.db.claim), ([self.char1.id], "player:123"))

    def test_bootstrap_syncs_exit_and_interactable_and_audits_removed_exit(self):
        road = self.rooms["jungle_road"]
        exit_north = next(obj for obj in road.exits if obj.key == "북")
        marker = next(obj for obj in road.contents if obj.key == "수위 표식")
        with (
            patch.dict(ROOMS["jungle_road"]["exits"], {"북": "jungle_watch"}),
            patch.dict(INTERACTABLES["water_marker"], {"name": "침수 표식", "aliases": ["침수"]}),
        ):
            build_world()
            self.assertEqual(exit_north.destination, self.rooms["jungle_watch"])
            self.assertEqual(marker.key, "침수 표식")
            self.assertIn("침수", marker.aliases.all())
        build_world()
        self.assertEqual(exit_north.destination, self.rooms["jungle_grove"])
        self.assertEqual(marker.key, "수위 표식")
        with patch.dict(ROOMS["jungle_road"]["exits"], {}, clear=True):
            self.assertIn(("primal_zone_exit", "jungle_road:북"), stale_definitions())
            self.assertIn(exit_north, road.exits)

    def test_spawn_can_move_without_changing_its_persistent_identity(self):
        edge_enemy = room_enemies(self.rooms["jungle_edge"])[0]
        from dataclasses import replace

        from world.actors import content

        edge_enemy.hp = 9
        spawn = content.ACTOR_SPAWNS[edge_enemy.spawn_id]
        moved = replace(spawn, room_id="jungle_road")
        with patch.object(content, "ACTOR_SPAWNS", {**content.ACTOR_SPAWNS, spawn.id: moved}):
            self.assertEqual(errors(INTERACTABLES), [])
            build_world()
            self.assertEqual(edge_enemy.location, self.rooms["jungle_road"])
            self.assertEqual(edge_enemy.hp, 9)
            self.assertEqual(edge_enemy.db.spawn_id, "jungle_edge:dartclaw")
        build_world()
        self.assertEqual(edge_enemy.location, self.rooms["jungle_edge"])
        self.assertEqual(edge_enemy.hp, 9)

    def test_region_gate_objectives_and_reconnect(self):
        self.char1.location = self.rooms["ridge"]
        self.assertFalse(self.char1.move_to(self.rooms["jungle_edge"]))
        self.char1.change(lambda p: p["quests"]["radio_tower"].update(claimed=True))
        self.assertTrue(self.char1.move_to(self.rooms["jungle_edge"]))
        self.assertEqual(self.char1.zone, "jungle_edge")
        self.char1.execute_cmd("선발대 길잡이에게 수락 말")
        self.assertTrue(self.char1.profile()["quests"]["deep_jungle"]["started"])
        self.char1.execute_cmd("북")
        self.assertEqual(self.char1.zone, "jungle_watch")
        self.char1.execute_cmd("관측 표식 조사")
        self.char1.execute_cmd("동")
        self.assertEqual(self.char1.zone, "jungle_grove")
        self.assertFalse(self.char1.move_to(self.rooms["jungle_gate"]))
        self.char1.execute_cmd("남")
        self.assertEqual(self.char1.zone, "jungle_road")
        self.char1.execute_cmd("수위 표식 조사")
        self.assertEqual(self.char1.profile()["inventory"]["jungle_cell"], 1)
        self.char1.execute_cmd("수위 표식 조사")
        self.assertEqual(self.char1.profile()["inventory"]["jungle_cell"], 1)
        self.char1.execute_cmd("북")
        self.char1.execute_cmd("신호 장치 조사")
        self.assertNotIn("jungle_cell", self.char1.profile()["inventory"])
        self.char1.execute_cmd("남")
        self.char1.execute_cmd("수위 표식 조사")
        self.assertNotIn("jungle_cell", self.char1.profile()["inventory"])
        self.char1.execute_cmd("북")
        self.assertTrue(self.char1.move_to(self.rooms["jungle_gate"]))
        self.char1.execute_cmd("북")
        self.assertEqual(self.char1.zone, "jungle_nest")
        self.assertEqual(self.char1.profile()["visited"][-1], "jungle_nest")
        saved = deepcopy(self.char1.profile())
        self.char1.db.profile = saved
        self.assertEqual(self.char1.profile()["quests"], saved["quests"])
        self.assertIn("포식자", self.char1.quest_text(saved))
        with patch.object(self.char1, "msg") as message:
            self.char1.execute_cmd("지도 목록")
        self.assertIn("[깊은 밀림]", str(message.call_args_list))
        with patch.object(self.char1, "msg") as message:
            Explorer.push_state(self.char1)
        state = message.call_args.kwargs["pz_state"][0][0]
        self.assertEqual((state["region"], state["region_name"]), ("deep_jungle", "깊은 밀림"))

    def assert_jungle_hint(self, player, expected):
        player.location = self.rooms["jungle_edge"]
        hint = player.quest_text(player.profile_snapshot())
        self.assertIn(expected, hint)
        with patch.object(player, "msg") as messages:
            player.execute_cmd("선발대 길잡이에게 진행 말")
        answers = [str(call.args[0]) for call in messages.call_args_list if call.args]
        self.assertTrue(any(hint in line for line in answers), answers)

    def inspect(self, player, zone, target):
        player.location = self.rooms[zone]
        player.execute_cmd(f"{target} 조사")

    def test_marker_orders_battery_loss_and_personal_guidance(self):
        for player, first, second in (
            (self.char1, ("jungle_watch", "관측 표식"), ("jungle_road", "수위 표식")),
            (self.char2, ("jungle_road", "수위 표식"), ("jungle_watch", "관측 표식")),
        ):
            player.change(lambda p: p["quests"]["radio_tower"].update(claimed=True))
            player.location = self.rooms["jungle_edge"]
            player.execute_cmd("선발대 길잡이에게 수락 말")
            self.inspect(player, *first)
            self.assert_jungle_hint(player, second[1])
            self.assertNotIn(first[1], player.quest_text(player.profile_snapshot()))
            self.inspect(player, *second)
            self.assert_jungle_hint(player, "신호 장치")
            self.assertEqual(player.change(lambda p: p["inventory"].pop("jungle_cell")), 1)
            self.inspect(player, "jungle_grove", "신호 장치")
            self.assertFalse(player.profile()["quests"]["deep_jungle"]["gate_open"])
            self.assert_jungle_hint(player, "수위 표식")
            for _ in range(2):
                self.inspect(player, "jungle_road", "수위 표식")
                self.assertEqual(player.profile()["inventory"]["jungle_cell"], 1)
            self.assert_jungle_hint(player, "신호 장치")
            self.inspect(player, "jungle_grove", "신호 장치")
            self.assertTrue(player.profile()["quests"]["deep_jungle"]["gate_open"])
            self.assertNotIn("jungle_cell", player.profile()["inventory"])
            self.inspect(player, "jungle_road", "수위 표식")
            self.assertNotIn("jungle_cell", player.profile()["inventory"])
            self.assert_jungle_hint(player, "포식자")

    def test_cell_loss_recovery_walk_and_report(self):
        # This is a recovery fixture, not a normal solo victory.
        player = self.char1
        player.change(lambda p: p["quests"]["radio_tower"].update(
            started=True, record_read=True, generator_fixed=True, boss_defeated=True, claimed=True))
        player.change(lambda p: p["quests"]["deep_jungle"].update(
            started=True, watch_marked=True, road_marked=True))
        player.location = self.rooms["jungle_grove"]

        def walk(*steps):
            for direction, zone in steps:
                player.execute_cmd(direction)
                self.assertEqual(player.zone, zone)

        before = player.profile_snapshot()["quests"]
        player.execute_cmd("신호 장치 조사")
        self.assertEqual(player.profile_snapshot()["quests"], before)
        walk(("남", "jungle_road"))
        for _ in range(2):
            player.execute_cmd("수위 표식 조사")
            self.assertEqual(player.profile_snapshot()["inventory"]["jungle_cell"], 1)
        walk(("북", "jungle_grove"))
        player.execute_cmd("신호 장치 조사")
        self.assertNotIn("jungle_cell", player.profile_snapshot()["inventory"])
        self.assertTrue(player.profile_snapshot()["quests"]["deep_jungle"]["gate_open"])
        walk(("북", "jungle_gate"), ("북", "jungle_nest"))
        boss = room_enemies(player.location)[0]
        boss.engage(player, now=100)
        boss.db.contribution = {player.id: {"damage": 30, "last_action_at": 105, "group": f"player:{player.id}"}}
        boss.hp = 0
        boss.finish_death(player, now=105, rng=Random(1))
        self.assertTrue(player.profile_snapshot()["quests"]["deep_jungle"]["boss_defeated"])
        walk(("남", "jungle_gate"), ("남", "jungle_grove"), ("남", "jungle_road"), ("서", "jungle_edge"))
        player.execute_cmd("선발대 길잡이에게 보고 말")
        self.assertTrue(player.profile_snapshot()["quests"]["deep_jungle"]["claimed"])
        walk(("남", "ridge"), ("남", "marsh"), ("남", "trail"), ("남", "grass"), ("남", "dock"))

    def test_displaced_apex_does_not_advance_accepted_quest(self):
        self.char1.change(lambda p: p["quests"]["radio_tower"].update(claimed=True))
        self.char1.change(lambda p: p["quests"]["deep_jungle"].update(started=True))
        boss = room_enemies(self.rooms["jungle_nest"])[0]
        boss.location = self.char1.location = self.rooms["jungle_edge"]
        boss.engage(self.char1, now=100)
        boss.db.contribution = {
            self.char1.id: {"damage": 30, "last_action_at": 105, "group": f"player:{self.char1.id}"},
        }
        boss.hp = 0
        boss.finish_death(self.char1, now=105, rng=Random(1))
        profile = self.char1.profile_snapshot()
        self.assertEqual((profile["xp"], profile["kills"]), (155, 1))
        self.assertFalse(profile["quests"]["deep_jungle"]["boss_defeated"])
        self.assertEqual(len(room_loot(self.rooms["jungle_edge"])), 1)

    def test_optional_branch_and_public_boss_rewards(self):
        self.char1.change(lambda p: p["quests"]["radio_tower"].update(claimed=True))
        self.char1.change(lambda p: p["quests"]["deep_jungle"].update(started=True))
        self.char1.location = self.rooms["jungle_fen"]
        self.char1.execute_cmd("늪지 보급품 조사")
        self.assertEqual(self.char1.profile()["inventory"]["bandage"], 5)
        self.char1.execute_cmd("늪지 보급품 조사")
        self.assertEqual(self.char1.profile()["inventory"]["bandage"], 5)
        boss = room_enemies(self.rooms["jungle_nest"])[0]
        self.assertEqual(boss.combat_definition_id, "jungle_apex")
        self.assertEqual(ENEMIES["jungle_apex"]["combat_mode"], "public")
        third = create_object(Explorer, key="세번째탐사자")
        third.push_state = Mock()
        self.connect_character(third)
        for player in (self.char1, self.char2, third):
            player.location = self.rooms["jungle_nest"]
        party = invite(self.char2, third, now=100)
        respond(third, True, now=101)
        for player in (self.char1, self.char2, third):
            boss.engage(player, now=100)
        boss.db.contribution = {
            self.char1.id: {
                "damage": 30,
                "last_action_at": 105,
                "group": f"player:{self.char1.id}",
            },
            self.char2.id: {"damage": 10, "last_action_at": 105, "group": f"party:{party.id}"},
            third.id: {"damage": 10, "last_action_at": 105, "group": f"party:{party.id}"},
        }
        boss.hp = 0
        boss.finish_death(self.char1, now=105, rng=Random(1))
        self.assertEqual([p.profile()["xp"] for p in (self.char1, self.char2, third)], [93, 31, 31])
        self.assertEqual(
            sum(p.profile()["credits"] - 20 for p in (self.char1, self.char2, third)), 0
        )
        self.assertEqual(
            [p.profile()["quests"]["deep_jungle"]["boss_defeated"] for p in (self.char1, self.char2, third)],
            [True, False, False],
        )
        self.assertFalse(self.char1.profile()["quests"]["deep_jungle"]["gate_open"])
        self.assertEqual(len(room_loot(self.rooms["jungle_nest"])), 1)
        entries = room_loot(self.rooms["jungle_nest"])[0].db.entries
        self.assertEqual(len(entries), 3)
        self.assertEqual(
            {entry["reserved_player"] for entry in entries if entry["reserved_player"]},
            {self.char1.id},
        )
        self.assertEqual(
            {entry["reserved_party"] for entry in entries if entry["reserved_party"]}, {party.id}
        )
        boss.finish_death(self.char1, now=105, rng=Random(1))
        self.assertEqual(len(room_loot(self.rooms["jungle_nest"])), 1)
        from typeclasses.loot import take_loot

        take_loot(self.char1, now=106)
        take_loot(self.char2, now=106)
        players = (self.char1, self.char2, third)
        self.assertEqual(sum(p.profile()["credits"] - 20 for p in players), 58)
        self.assertEqual(sum(p.profile()["inventory"].get("apex_scale", 0) for p in players), 1)
        self.assertEqual([p.profile()["kills"] for p in players], [1, 1, 1])
        self.assert_jungle_hint(self.char1, "보고")
        self.char1.execute_cmd("선발대 길잡이에게 보고 말")
        self.assertTrue(self.char1.profile()["quests"]["deep_jungle"]["claimed"])
        before = deepcopy(self.char1.profile())
        self.char1.execute_cmd("선발대 길잡이에게 보고 말")
        self.assertEqual(self.char1.profile(), before)
        self.assert_jungle_hint(self.char1, "마쳤습니다")
        self.inspect(self.char1, "jungle_watch", "관측 표식")
        self.inspect(self.char1, "jungle_road", "수위 표식")
        self.assertEqual(self.char1.change(lambda p: p["inventory"].pop("jungle_cell")), 1)
        self.inspect(self.char1, "jungle_road", "수위 표식")
        self.assertEqual(self.char1.profile()["inventory"]["jungle_cell"], 1)
        self.inspect(self.char1, "jungle_grove", "신호 장치")
        self.assertTrue(self.char1.profile()["quests"]["deep_jungle"]["gate_open"])
        self.assertNotIn("jungle_cell", self.char1.profile()["inventory"])
        self.assert_jungle_hint(self.char1, "마쳤습니다")
        self.char1.execute_cmd("선발대 길잡이에게 보고 말")
        after = self.char1.profile()
        self.assertEqual((after["xp"], after["credits"]), (before["xp"], before["credits"]))

    def test_jungle_normal_enemy_uses_shared_corpse_and_existing_loot(self):
        from typeclasses.loot import take_loot

        self.char1.location = self.rooms["jungle_edge"]
        enemy = room_enemies(self.rooms["jungle_edge"])[0]
        enemy.engage(self.char1, now=100)
        enemy.hp = 1
        enemy.receive_attack(self.char1, now=102.5, rng=Random(3))
        self.assertEqual(self.char1.profile()["xp"], ENEMIES["dartclaw"]["xp"])
        self.assertEqual(len(room_loot(self.rooms["jungle_edge"])), 1)
        take_loot(self.char1, corpse=True, now=103)
        self.assertNotIn("scrap", self.char1.profile()["inventory"])
        self.assertEqual(self.char1.profile()["credits"], 38)

    def test_jungle_boss_telegraphs_on_its_own_round(self):
        self.char1.location = self.rooms["jungle_nest"]
        boss = room_enemies(self.rooms["jungle_nest"])[0]
        boss.engage(self.char1, now=100)
        boss.db.enemy_round = 2
        boss.db.next_attack_at = 102.5
        with patch.object(self.char1, "msg") as message:
            boss.enemy_tick(now=102.5, rng=Random(1))
        self.assertEqual(boss.db.enemy_round, 3)
        self.assertIn("도약할 자세", str(message.call_args_list))
        self.assertFalse(rules.boss_telegraph("jungle_apex", 2))
        self.assertTrue(rules.boss_telegraph("jungle_apex", 3))
