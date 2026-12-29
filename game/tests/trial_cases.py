"""정상 완주와 분리한 실제 시험 패키지의 실패·경계 사례."""

from random import Random
from unittest.mock import Mock, patch

from typeclasses.loot import room_loot
from world import credential_service, item_inventory, navigation, rules
from world.actors import spawn
from world.bootstrap import CATEGORY
from world.content import ENEMIES, QUESTS, REGISTRY, ROOMS
from world.content.trial import GUARD
from world.item_entities.models import ItemRuntime
from world.item_runtime import VERSION
from world.loot_service import loot_snapshot
from world.map_layout import layout, render
from world.map_metadata import catalog
from world.map_projection import public_hints

from tests.item_entity_fixture import NativeItemTest
from tests.phase5_fixture import Phase5Test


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
        self.assertEqual(GUARD.defaults, {"state": "alive", "combat_state": {"hp": 24}})
        self.assertEqual(GUARD.profiles["combat"], {
            "hp": 24, "attack": 5, "defense": 0, "combat_mode": "public",
            "xp": 22, "currency": 8, "boss": True, "boss_quest": "trial",
        })
        atlas = catalog()
        sheet = atlas.sheets["trial"]
        edges = [(src, d, dst) for src in sheet.rooms for d, dst in ROOMS[src]["exits"].items()
                 if dst in sheet.rooms]
        self.assertCountEqual(edges, [
            ("trial_entry", "동", "trial_gallery"), ("trial_gallery", "서", "trial_entry"),
            ("trial_gallery", "동", "trial_chamber"), ("trial_chamber", "서", "trial_gallery"),
        ])
        positions, routes = public_hints(atlas, {k: k for k in sheet.rooms}, edges)
        drawing = layout(sheet.rooms, edges, positions, routes, sheet.anchors)
        self.assertEqual((len(drawing.rooms), len(drawing.paths)), (3, 2))
        view = render(drawing, current="trial_gallery")
        self.assertEqual(list(map(str, view.lines)), ["o─@─o"])
        self.assertFalse(view.omitted)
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

    def check_loot(self, snapshot, now):
        self.assertEqual(sum(row.quantity for row in snapshot.entries), 8)
        self.assertTrue(snapshot.native)
        self.assertEqual({row.reserved_player: row.quantity for row in snapshot.entries},
                         {p.pk: 4 for p in self.players})
        self.assertTrue(all(row.kind == "currency" and row.protection_until > now for row in snapshot.entries))

    def test_mixed_participation(self):
        self.char2.change(lambda p: p["quests"]["trial"].update(started=True))
        self.kill(105)
        self.settled([False, False], 1)
        corpse, = room_loot(self.room1)
        first = loot_snapshot(corpse)
        self.check_loot(first, 106)
        self.char1.change(lambda p: p["quests"]["trial"].update(started=True, inspected=True))
        before = self.atomic_state()
        self.boss.finish_death(self.char1, now=106, rng=Random(1))
        self.settled([False, False], 1)
        self.assertEqual(self.atomic_state(), before)
        self.assertEqual(loot_snapshot(corpse), first)
        with patch("world.actions.loot_resolution.time", return_value=106), \
                patch("world.actions.loot_services.time", return_value=106):
            for player in self.players:
                player.execute_cmd("시체에서 모두 가져")
                self.assertEqual(player.profile_snapshot()["credits"], 24)
        self.assertFalse(loot_snapshot(corpse).entries)
        generation = self.boss.db.combat_generation
        self.boss.reconcile(now=150)
        self.kill(155)
        self.assertNotEqual(generation, self.boss.db.combat_generation)
        self.settled([True, False], 2)
        second, = [item for item in room_loot(self.room1) if item.pk != corpse.pk]
        new_loot = loot_snapshot(second)
        self.check_loot(new_loot, 156)
        before = self.atomic_state()
        self.boss.finish_death(self.char1, now=156, rng=Random(1))
        self.settled([True, False], 2)
        self.assertEqual(self.atomic_state(), before)
        self.assertEqual(loot_snapshot(second), new_loot)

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


class TrialAccess(Phase5Test):
    def test_scouting_does_not_grant_a_visit_or_bypass_reporting(self):
        from world.exit_presentation import exit_entries

        self.char1.location = self.rooms["jungle_edge"]
        self.char1.change(lambda p: p["quests"]["radio_tower"].update(claimed=True))
        visited = self.char1.profile_snapshot()["visited"][:]
        for claimed in (False, True):
            self.char1.change(lambda p: p["quests"]["deep_jungle"].update(claimed=claimed))
            northeast = next(e for e in exit_entries(self.char1, observed_at=100) if e["name"] == "북동")
            self.assertEqual(northeast["can_move"], claimed)
            preview = self.command("북동 봐")
            self.assertEqual(self.char1.profile_snapshot()["visited"], visited)
            if not claimed:
                self.assertIn("아직 자세히 살펴볼 수 없다", preview)
                for secret in ("trial_entry", "시험 입구", "시험 안내원"):
                    self.assertNotIn(secret, preview + str(northeast) + self.command("지도 목록"))
                self.assertIn("먼저 깊은 밀림 조사 결과를 보고하세요", self.command("북동"))
                self.assertEqual(self.char1.zone, "jungle_edge")
            else:
                self.assertIn("시험 입구", preview)
                self.command("북동")
                self.assertEqual(self.char1.zone, "trial_entry")
                self.assertIn("시험 안내원", self.command("봐"))

    def test_shared_role_preserves_target_session_and_private_reply(self):
        from copy import copy

        from server.conf.primal_inputfuncs import pz_dialogue
        from world import npc_dialogue
        from world.dialogue_actions import invoke

        hero, peer = self.char1, self.char2
        session = self.connect_character(hero)
        other = self.connect_character(peer)
        for player in (hero, peer):
            player.location = self.rooms["trial_entry"]
            player.change(lambda p: p["quests"]["deep_jungle"].update(claimed=True))
            player.msg = Mock()
        guide = self.obj(REGISTRY.npc_links["trial_guide"])
        pathfinder = self.obj(REGISTRY.npc_links["pathfinder"])
        self.assertEqual(npc_dialogue.type_name(guide), npc_dialogue.type_name(pathfinder))
        self.assertNotEqual(guide.pk, pathfinder.pk)
        self.assertNotEqual(guide.spawn_id, pathfinder.spawn_id)

        def messages(player):
            return " ".join(str(call.args[0]) for call in player.msg.call_args_list if call.args)

        def choice(word):
            return next(part["dialogue_selection"] for call in hero.msg.call_args_list if call.args
                        for part in getattr(call.args[0], "segments", ()) if part["text"] == f"〈{word}〉")

        def ask(topic):
            hero.msg.reset_mock()
            peer.msg.reset_mock()
            invoke(hero, session, message=f"시험 안내원에게 {topic}")

        ask("임무")
        token = choice("수락")
        self.assertIn("경비룡", messages(peer))
        self.assertEqual(npc_dialogue.token_store(hero)[token]["npc_id"], guide.pk)
        before = self.state()
        pz_dialogue(other, token)
        self.assertIn("만료되었거나 유효하지 않습니다", messages(peer))
        alternate = copy(session)
        with patch.object(hero.sessions, "all", return_value=[session, alternate]):
            pz_dialogue(alternate, token)
            self.assertIn("만료되었거나 유효하지 않습니다", messages(hero))
        self.assertEqual(self.state(), before)

        # Swap the two real providers without changing their roles or management tags.
        guide.location, pathfinder.location = pathfinder.location, guide.location
        hero.msg.reset_mock()
        pz_dialogue(session, token)
        self.assertIn("원래 NPC", messages(hero))
        with self.assertRaises(rules.RuleError):
            invoke(hero, session, message="선발대 길잡이에게 수락")
        self.assertEqual(self.state(), before)
        guide.location, pathfinder.location = pathfinder.location, guide.location
        ask("임무")
        pz_dialogue(session, choice("수락"))
        self.assertTrue(hero.profile_snapshot()["quests"]["trial"]["started"])
        ask("진행")
        hint = QUESTS["trial"]["hints"][1]
        self.assertIn(hint, messages(hero))
        self.assertNotIn(hint, messages(peer))
        hero.change(lambda p: p["quests"]["trial"].update(inspected=True, boss_defeated=True))
        ask("진행")
        self.assertIn(QUESTS["trial"]["hints"][3], messages(hero))
        self.assertNotIn(QUESTS["trial"]["hints"][3], messages(peer))
        self.assertNotIn("〈보고〉", messages(peer))
        report = choice("보고")
        hero.msg.reset_mock()
        peer.msg.reset_mock()
        pz_dialogue(session, report)
        self.assertIn("받은 보상: 붕대 1개", messages(hero))
        self.assertIn("탐사를 마쳤습니다", messages(peer))
        self.assertNotIn("붕대", messages(peer))
        self.assertNotIn("받은 보상", messages(peer))
        self.assertTrue(hero.profile_snapshot()["quests"]["trial"]["claimed"])
        self.assertEqual(peer.profile_snapshot(), before[0][1])


    def test_chamber_scout_and_move_matrix(self):
        from world.exit_presentation import exit_entries

        player = self.char1
        player.change(lambda p: p["quests"]["deep_jungle"].update(claimed=True))
        for started, inspected in ((False, False), (False, True), (True, False), (True, True)):
            player.location = self.rooms["trial_gallery"]
            player.change(lambda p: p["quests"]["trial"].update(started=started, inspected=inspected))
            visited = player.profile_snapshot()["visited"][:]
            east = next(e for e in exit_entries(player, observed_at=100) if e["name"] == "동")
            self.assertEqual(east["can_move"], started and inspected)
            preview = self.command("동 봐")
            self.assertEqual(player.profile_snapshot()["visited"], visited)
            if started and inspected:
                self.assertIn("시험실", preview)
                self.command("동")
                self.assertEqual(player.zone, "trial_chamber")
            else:
                self.assertIn("아직 자세히 살펴볼 수 없다", preview)
                self.assertNotIn("시험실", preview)
                self.assertIn("시험 임무를 수락하고", self.command("동"))
                self.assertEqual(player.zone, "trial_gallery")
