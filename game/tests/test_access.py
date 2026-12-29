"""공통 이동·개인 출입증·예약 시설·bootstrap의 계약."""

from unittest.mock import patch

from evennia import search_tag
from evennia.objects.models import ObjectDB
from typeclasses.parties import invite, respond
from world.access import can_enter, entry_message, entry_restriction
from world.bootstrap import build_world
from world.content import ROOMS
from world.credential_service import grant_credential
from world.item_entities import api

from tests.phase5_fixture import Phase5Test


class AccessTests(Phase5Test):
    def test_actual_pass_required_not_quest_or_other_pass(self):
        self.char1.change(lambda p: p["quests"]["radio_tower"].update(claimed=True))
        for zone in ("outpost_equipment", "outpost_weapon"):
            self.assertFalse(can_enter(self.char1, self.rooms[zone]))
        grant_credential(self.char1, "special_supply_pass")
        self.assertFalse(can_enter(self.char1, "outpost_weapon"))
        grant_credential(self.char1, "outpost_supply_pass")
        before = self.state()
        for zone in ("outpost_equipment", "outpost_weapon"):
            self.assertTrue(can_enter(self.char1, self.rooms[zone]))
        for zone in ("reserved_equipment", "reserved_weapon"):
            self.assertFalse(can_enter(self.char1, zone))
            self.assertEqual(entry_message(self.char1, zone), "출입 권한은 확인되지만 시설은 아직 폐쇄되어 있다.")
        self.assertEqual(self.state(), before)

    def test_direction_web_command_and_direct_move_use_same_access(self):
        self.char1.location = self.rooms["support_5f_w2"]
        with patch("world.access.entry_restriction", wraps=entry_restriction) as check:
            self.command("북")
            self.assertTrue(check.called)
        self.assertEqual(self.char1.zone, "support_5f_w2")
        self.assertFalse(self.char1.move_to(self.rooms["outpost_equipment"]))
        grant_credential(self.char1, "outpost_supply_pass")
        self.command("북")  # Web도 동일 direction command를 전달한다.
        self.assertEqual(self.char1.zone, "outpost_equipment")
        row = api.items_owned_by(self.char1).get(definition_id="outpost_supply_pass")
        api.delete_item(row, operation="burn")
        self.command("남")
        self.assertEqual(self.char1.zone, "support_5f_w2")
        self.command("북")
        self.assertEqual(self.char1.zone, "support_5f_w2")

    def test_party_does_not_share_credential(self):
        self.connect_character(self.char1)
        self.connect_character(self.char2)
        invite(self.char1, self.char2)
        respond(self.char2, True)
        grant_credential(self.char1, "outpost_supply_pass")
        self.assertTrue(can_enter(self.char1, "outpost_weapon"))
        self.assertFalse(can_enter(self.char2, "outpost_weapon"))

    def test_existing_quest_gate_and_public_exit(self):
        self.assertFalse(can_enter(self.char1, "ridge"))
        self.char1.change(lambda p: p["quests"]["radio_tower"].update(generator_fixed=True))
        self.assertTrue(can_enter(self.char1, "ridge"))
        for zone in ("support_5f_w2", "support_5f_e2"):
            self.assertTrue(can_enter(self.char1, zone))

    def test_world_topology_objects_and_rebuild_are_idempotent(self):
        before = ObjectDB.objects.count()
        for _ in range(2):
            build_world()
            self.assertEqual(ObjectDB.objects.count(), before)
        for corridor, active, reserved in (("support_5f_w2", "outpost_equipment", "reserved_equipment"),
                                            ("support_5f_e2", "outpost_weapon", "reserved_weapon")):
            self.assertEqual(ROOMS[corridor]["exits"]["북"], active)
            self.assertEqual(ROOMS[corridor]["exits"]["남"], reserved)
            self.assertEqual(len(search_tag(active + "_shopkeeper", category="primal_actor_spawn")), 1)
            self.assertFalse(any(obj.is_typeclass("typeclasses.interactables.Shopkeeper")
                                 for obj in self.rooms[reserved].contents))
        self.assertEqual(self.obj("incinerator").location, self.rooms["salvage_office"])

    def test_region_and_gate_matrix_across_commands_state_and_preview(self):
        from typeclasses.explorers import Explorer
        from world.content import REGIONS
        from world.exit_presentation import exit_entries

        region = REGIONS["deep_jungle"]["requires"]
        gate = ROOMS["jungle_gate"]["requires"]
        player = self.char1
        for claimed, opened, denied in ((False, False, region), (False, True, region),
                                        (True, False, gate), (True, True, None)):
            player.location = self.rooms["jungle_grove"]
            player.change(lambda p: p["quests"]["radio_tower"].update(claimed=claimed))
            player.change(lambda p: p["quests"]["deep_jungle"].update(gate_open=opened))
            before = player.profile_snapshot()["visited"][:]
            with patch.object(player, "msg") as output:
                Explorer.push_state(player, observed_at=100)
            state = output.call_args.kwargs["pz_state"][0][0]
            self.assertEqual(state["exit_details"], exit_entries(player, observed_at=100))
            button = next(e for e in state["exit_details"] if e["name"] == "북")
            self.assertEqual(button["can_move"], denied is None)
            preview = self.command("북 봐")
            self.assertEqual(player.profile_snapshot()["visited"], before)
            if denied:
                self.assertEqual(button["reason"], denied["message"])
                self.assertIn(denied["observe_message"], preview)
                for secret in ("jungle_gate", ROOMS["jungle_gate"]["name"], ROOMS["jungle_gate"]["desc"]):
                    self.assertNotIn(secret, preview + str(state) + self.command("지도 목록"))
                self.assertFalse(player.move_to(self.rooms["jungle_gate"]))
                self.assertIn(denied["message"], self.command(button["name"]))
                self.assertEqual(player.zone, "jungle_grove")
            else:
                self.assertIn(ROOMS["jungle_gate"]["name"], preview)
                self.command(button["name"])
                self.assertEqual(player.zone, "jungle_gate")

    def test_region_only_and_explicit_transparency(self):
        from world.content import REGIONS
        from world.exit_presentation import exit_entries

        self.char1.location = self.rooms["jungle_edge"]
        obj = next(e for e in self.char1.location.exits if e.key == "동")
        gate = dict(quest="deep_jungle", flag="claimed", message="보고 필요", observe_message="관찰 제한")
        with patch.dict(REGIONS["deep_jungle"], requires=gate):
            before = self.state()
            self.assertIn("관찰 제한", self.command("동 봐"))
            self.assertIn("보고 필요", self.command("동"))
            obj.db.blocks_distant_view = False
            self.assertIn(obj.destination.key, self.command("동 봐"))
            self.assertFalse(next(e["can_move"] for e in exit_entries(self.char1) if e["name"] == "동"))
            self.assertEqual(self.state(), before)
            self.char1.change(lambda p: p["quests"]["deep_jungle"].update(claimed=True))
            self.command("동")
            self.assertEqual(self.char1.zone, "jungle_road")

    def test_pass_does_not_replace_progress(self):
        from world.exit_presentation import exit_entries

        self.char1.location = self.rooms["support_5f_w2"]
        with patch.dict(ROOMS["outpost_equipment"], requires=ROOMS["ridge"]["requires"]):
            for status in ("출입증 필요", "임무 조건 미충족"):
                row = next(e for e in exit_entries(self.char1) if e["name"] == "북")
                self.assertEqual(row["status"], status)
                self.assertIn(row["reason"], self.command("북"))
                self.assertEqual(self.char1.zone, "support_5f_w2")
                if status == "출입증 필요":
                    grant_credential(self.char1, "outpost_supply_pass")
