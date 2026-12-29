"""Issue #49 실제 영속 설치·권한·이동·관찰의 결정론적 회귀."""

from contextlib import nullcontext
from unittest.mock import Mock, patch

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from evennia import search_tag
from evennia.objects.models import ObjectDB
from evennia.server.signals import SIGNAL_EXIT_TRAVERSED
from typeclasses.explorers import Explorer
from world import doors, rules
from world import text as ft
from world.actions.gateway import ResultStatus
from world.actions.global_actions import invoke, select_look_reference
from world.bootstrap import build_world
from world.content import ROOMS
from world.door_entities.models import Door, DoorInstallation
from world.door_keys import issue_key
from world.multiplayer import world_change

from tests.base import WorldCommandTest
from tests.item_entity_fixture import NativeItemTest


class DoorTest(WorldCommandTest):
    def test_facility_before_door_before_combat(self):
        from world.exit_presentation import exit_entries

        self.char1.db.profile = {**self.char1.profile_snapshot(), "combat_target": 999}
        endpoint = self.door().exit_a
        for available, state, status in ((False, "LOCKED", "시설 폐쇄"), (True, "LOCKED", "문 잠김"),
                                         (True, "CLOSED", "문 닫힘"), (True, "OPEN", "전투 중 이동 불가")):
            with patch.dict(ROOMS["hq_admin_office"], access={"available": available}):
                Door.objects.filter(door_id="hq_admin_door").update(state=state, auto_close_at=160 if state == "OPEN" else None)
                row = next(e for e in exit_entries(self.char1, observed_at=100) if e["name"] == "동")
                self.assertEqual(row["status"], status)
                self.assertFalse(row["can_move"])
                self.char1.msg.reset_mock()
                self.assertFalse(endpoint.at_traverse(self.char1, endpoint.destination))
                self.assertIn(row["reason"], str(self.char1.msg.call_args_list))
                self.assertEqual(self.char1.zone, "hq_concourse")
                self.assertEqual(endpoint.destination.key in str(endpoint.return_appearance(self.char1, observed_at=100)),
                                 state == "OPEN")

    character_typeclass = Explorer

    def setUp(self):
        super().setUp()
        self.rooms = self.world_rooms()
        self.char1.location = self.rooms["hq_concourse"]
        self.char2.location = self.rooms["hq_admin_office"]
        for player in (self.char1, self.char2):
            player.db.profile = rules.new_profile()
            player.msg = Mock()
            player.push_state = Mock()
        self.enterContext(patch("typeclasses.explorers.delay"))
        self.enterContext(patch("world.doors.time", return_value=100))

    def door(self, identity="hq_admin_door"):
        return Door.objects.get(door_id=identity)

    def opened(self, identity="hq_admin_door", deadline=160):
        Door.objects.filter(door_id=identity).update(state="OPEN", auto_close_at=deadline)
        return self.door(identity)

    def test_single_state_fixed_contents_and_real_exit_pk(self):
        from typeclasses.interactables import INTERACTABLES
        self.assertEqual(Door.objects.count(), 2)
        for identity in doors.DOORS:
            door = self.door(identity)
            for obj in (door.exit_a, door.exit_b):
                self.assertEqual(obj.db.door_id, identity)
                self.assertEqual(doors.state_for_exit(obj, 100), doors.effective_door_state(identity, 100))
            self.assertEqual(doors.installation_errors(identity), [])
        self.assertEqual(self.door().state, "LOCKED")
        self.assertEqual(self.door("recovery_room_door").state, "OPEN")
        self.assertEqual(INTERACTABLES["hq_admin_key_cabinet"]["room"], "hq_lounge")

    def test_first_install_clock_and_repeat_bootstrap_preserves_state_and_pk(self):
        door = self.door("recovery_room_door")
        journal = DoorInstallation.objects.get(door_id=door.door_id)
        self.assertEqual(door.auto_close_at, journal.installed_at + 60)
        before = list(Door.objects.order_by("door_id").values())
        with patch("world.doors.time", return_value=999):
            build_world()
        self.assertEqual(list(Door.objects.order_by("door_id").values()), before)

    def test_uniqueness_and_endpoint_conflict_rejected(self):
        door = self.door()
        with self.assertRaises(IntegrityError), transaction.atomic():
            door.pk = None
            door.save(force_insert=True)
        self.assertEqual(Door.objects.count(), 2)
        record = Door.objects.get(door_id="hq_admin_door")
        data = Door.objects.values().get(pk=record.pk)
        data.pop("id")
        data.update(door_id="conflicting_fixture", exit_a_id=record.exit_b_id, exit_b_id=record.exit_a_id)
        Door.objects.create(**data)  # 반대 FK 열에 중복 결부된 비정상 데이터도 검사한다.
        self.assertEqual(doors.effective_door_state("hq_admin_door", 100), doors.UNAVAILABLE)
        build_world()
        self.assertEqual(Door.objects.count(), 3)  # 임의 선택/삭제 금지
        self.assertEqual(doors.effective_door_state("recovery_room_door", 100), "OPEN")

    def test_missing_installed_door_not_recreated_other_door_works(self):
        self.door().delete()
        self.assertTrue(DoorInstallation.objects.filter(door_id="hq_admin_door").exists())
        build_world()
        self.assertFalse(Door.objects.filter(door_id="hq_admin_door").exists())
        self.assertEqual(doors.effective_door_state("hq_admin_door", 100), doors.UNAVAILABLE)
        self.opened("recovery_room_door")
        self.assertEqual(doors.effective_door_state("recovery_room_door", 100), "OPEN")

    def test_original_exit_reference_repaired_without_state_reset(self):
        door = self.opened()
        before = (door.pk, door.exit_a_id, door.exit_b_id, door.state, door.auto_close_at)
        door.exit_a.attributes.remove("door_id")
        self.assertEqual(doors.effective_door_state(door.door_id, 100), doors.UNAVAILABLE)
        build_world()
        self.assertEqual(doors.effective_door_state(door.door_id, 100), "OPEN")
        after = self.door()
        self.assertEqual((after.pk, after.exit_a_id, after.exit_b_id, after.state, after.auto_close_at), before)

    def test_cosmetic_sync_and_lost_endpoint_never_recreated(self):
        door = self.opened()
        Door.objects.filter(pk=door.pk).update(name="옛 표시", aliases=["옛 별칭"])
        build_world()
        after = self.door()
        self.assertEqual((after.name, after.aliases), (doors.DOORS[door.door_id]["name"], doors.DOORS[door.door_id]["aliases"]))
        self.assertEqual((after.pk, after.auto_close_at), (door.pk, 160))
        original_exit = after.exit_a
        after.delete()
        original_exit.delete()
        build_world()
        self.assertFalse(any(obj.key == "동" for obj in self.rooms["hq_concourse"].exits))
        self.assertEqual(doors.effective_door_state(door.door_id, 100), doors.UNAVAILABLE)
        self.assertEqual(doors.effective_door_state("recovery_room_door", 100), "OPEN")

    def test_endpoint_destination_damage_not_reconnected(self):
        door = self.door()
        door.exit_a.destination = self.rooms["dock"]
        build_world()
        self.assertEqual(door.exit_a.destination, self.rooms["dock"])
        self.assertEqual(doors.state_for_exit(door.exit_a, 100), doors.UNAVAILABLE)
        self.assertEqual(self.door("recovery_room_door").state, "OPEN")

    def test_damaged_exit_typeclass_cannot_bypass_guard_with_engine_traverse(self):
        from world.distant_presentation import DistantViewContext, distant_appearance
        obj = self.door().exit_a
        obj.swap_typeclass("evennia.objects.objects.DefaultExit", clean_attributes=False, run_start_hooks=None)
        before = self.char1.profile_snapshot()
        self.char1.present_destination = Mock()
        obj.at_traverse(self.char1, self.rooms["hq_admin_office"])
        self.assertEqual(self.char1.zone, "hq_concourse")
        self.assertEqual(self.char1.profile_snapshot(), before)
        self.char1.present_destination.assert_not_called()
        context = DistantViewContext(self.char1, self.char1.location, self.rooms["hq_admin_office"], obj, "동", observed_at=100)
        self.assertEqual(str(distant_appearance(context)), "그 너머는 살펴볼 수 없다.")

    def test_p1_01_installed_typeclass_damage_is_local_after_bootstrap(self):
        from evennia.objects.models import ObjectDB
        from world.distant_presentation import DistantViewContext, distant_appearance

        door = self.opened(deadline=777)
        obj = door.exit_a
        original = (obj.pk, obj.db_location_id, obj.db_destination_id)
        records = list(Door.objects.order_by("pk").values())
        journals = list(DoorInstallation.objects.order_by("pk").values())
        obj.swap_typeclass("evennia.objects.objects.DefaultExit", clean_attributes=False, run_start_hooks=None)
        with self.assertLogs("world.doors", level="ERROR") as diagnosis:
            result = build_world()
        self.assertIn("hq_concourse", result)
        self.assertTrue(any("hq_admin_door" in line for line in diagnosis.output))
        self.assertEqual((obj.pk, obj.db_location_id, obj.db_destination_id), original)
        self.assertEqual(obj.typeclass_path, "evennia.objects.objects.DefaultExit")
        self.assertEqual(list(Door.objects.order_by("pk").values()), records)
        self.assertEqual(list(DoorInstallation.objects.order_by("pk").values()), journals)
        for player, endpoint in ((self.char1, obj), (self.char2, door.exit_b)):
            before = player.profile_snapshot()
            origin = player.location
            endpoint.at_traverse(player, endpoint.destination)
            self.assertEqual(player.location, origin)
            self.assertEqual(player.profile_snapshot(), before)
            self.assertEqual(doors.state_for_exit(endpoint, 100), doors.UNAVAILABLE)
            with self.assertRaises(rules.RuleError):
                doors.operate(player, "문", "닫아", 100)
            context = DistantViewContext(player, origin, endpoint.destination, endpoint, endpoint.key, observed_at=100)
            self.assertEqual(str(distant_appearance(context)), "그 너머는 살펴볼 수 없다.")
        recovery = self.opened("recovery_room_door")
        self.char1.location = recovery.exit_a.location
        recovery.exit_a.at_traverse(self.char1, recovery.exit_a.destination)
        self.assertEqual(self.char1.location, self.rooms["recovery_room"])
        self.char1.location = self.rooms["dock"]
        normal = ObjectDB.objects.get(db_tags__db_key="dock:동", db_tags__db_category="primal_zone_exit")
        normal.at_traverse(self.char1, normal.destination)
        self.assertEqual(self.char1.location, self.rooms["hq_concourse"])

    def test_p1_02_actual_server_start_keeps_damage_local(self):
        from uuid import uuid4

        from evennia import create_script
        from server.conf.at_server_startstop import at_server_start
        from world.item_entities.models import ItemRuntime
        from world.item_runtime import VERSION
        from world.world_format import FORMAT_VERSION, WorldFormat

        ItemRuntime.objects.get_or_create(pk=1, defaults={"version": VERSION})
        for player in (self.char1, self.char2):
            player.db.equipment_backend = "item_entities"
            player.db.item_runtime_version = VERSION
        marker = create_script(WorldFormat)
        marker.db.version = FORMAT_VERSION
        marker.db.world_id = uuid4().hex
        marker.db.status = "ready"
        door = self.opened(deadline=777)
        door.exit_a.swap_typeclass("evennia.objects.objects.DefaultExit", clean_attributes=False, run_start_hooks=None)
        records = list(Door.objects.order_by("pk").values())
        journals = list(DoorInstallation.objects.order_by("pk").values())
        with patch("evennia.create_script") as scripts, patch("world.lifecycle.time", return_value=100):
            with self.assertLogs("world.doors", level="ERROR"):
                at_server_start()  # Bootstrap/runtime/restart reconcile는 실제로 실행한다.
            scripts.assert_called_once()
        self.assertEqual(list(Door.objects.order_by("pk").values()), records)
        self.assertEqual(list(DoorInstallation.objects.order_by("pk").values()), journals)
        self.assertEqual(doors.state_for_exit(door.exit_b), doors.UNAVAILABLE)
        self.char1.location = self.rooms["support_3f_e1"]
        doors.operate(self.char1, "문", "닫아", 100)
        doors.operate(self.char1, "문", "열어", 110)
        with patch("world.doors.time", return_value=120):
            recovery = self.door("recovery_room_door")
            recovery.exit_a.at_traverse(self.char1, recovery.exit_a.destination)
        self.assertEqual(self.char1.location, self.rooms["recovery_room"])
        self.assertEqual(self.door("recovery_room_door").auto_close_at, 180)

    def test_p1_03_repeated_bootstrap_never_replaces_quarantined_objects(self):
        from evennia.objects.models import ObjectDB

        door = self.opened(deadline=777)
        door.exit_a.swap_typeclass("evennia.objects.objects.DefaultExit", clean_attributes=False, run_start_hooks=None)
        before = (list(Door.objects.order_by("pk").values()), list(DoorInstallation.objects.order_by("pk").values()),
                  list(ObjectDB.objects.order_by("pk").values_list("pk", "db_location_id", "db_destination_id", "db_typeclass_path")))
        for now in (120, 130, 140):
            with patch("world.doors.time", return_value=now), self.assertLogs("world.doors", level="ERROR"):
                build_world()
            self.assertEqual((list(Door.objects.order_by("pk").values()), list(DoorInstallation.objects.order_by("pk").values()),
                              list(ObjectDB.objects.order_by("pk").values_list("pk", "db_location_id", "db_destination_id", "db_typeclass_path"))), before)

    def test_p1_04_normal_door_both_sides_extend_and_sweep_independently(self):
        broken = self.opened(deadline=777)
        broken.exit_a.swap_typeclass("evennia.objects.objects.DefaultExit", clean_attributes=False, run_start_hooks=None)
        build_world()
        record = list(Door.objects.filter(pk=broken.pk).values())
        recovery = self.opened("recovery_room_door")
        for player, endpoint, close_at, open_at, pass_at in (
                (self.char1, recovery.exit_a, 110, 120, 130),
                (self.char2, recovery.exit_b, 140, 145, 150)):
            player.location = endpoint.location
            self.assertTrue(doors.operate(player, "문", "닫아", close_at))
            self.assertTrue(doors.operate(player, "문", "열어", open_at))
            self.assertEqual(self.door("recovery_room_door").auto_close_at, open_at + 60)
            with patch("world.doors.time", return_value=pass_at):
                endpoint.at_traverse(player, endpoint.destination)
            self.assertEqual(player.location, endpoint.destination)
            self.assertEqual(self.door("recovery_room_door").auto_close_at, pass_at + 60)
        self.assertEqual(doors.effective_door_state("recovery_room_door", 209.999), "OPEN")
        doors.reconcile_doors(210)
        self.assertEqual((self.door("recovery_room_door").state, self.door("recovery_room_door").auto_close_at), ("CLOSED", None))
        self.assertEqual(list(Door.objects.filter(pk=broken.pk).values()), record)
        self.char1.location = self.rooms["dock"]
        ordinary = next(obj for obj in self.char1.location.exits if obj.key == "동")
        ordinary.at_traverse(self.char1, ordinary.destination)
        self.assertEqual(self.char1.location, self.rooms["hq_concourse"])

    def test_p1_06_local_relation_damage_and_unique_reference_repair(self):
        from evennia import create_object

        door = self.opened(deadline=777)
        obj = door.exit_a
        records = list(Door.objects.order_by("pk").values())
        journals = list(DoorInstallation.objects.order_by("pk").values())
        for field, damaged, original in (("destination", self.rooms["dock"], obj.destination),
                                         ("location", self.rooms["hq_lounge"], obj.location)):
            with self.subTest(field=field):
                setattr(obj, field, damaged)
                with self.assertLogs("world.doors", level="ERROR"):
                    build_world()
                self.assertEqual(getattr(obj, field), damaged)
                self.assertEqual(doors.state_for_exit(obj), doors.UNAVAILABLE)
                self.assertEqual(doors.state_for_exit(door.exit_b), doors.UNAVAILABLE)
                self.assertEqual(doors.effective_door_state("recovery_room_door"), "OPEN")
                self.assertEqual(list(Door.objects.order_by("pk").values()), records)
                self.assertEqual(list(DoorInstallation.objects.order_by("pk").values()), journals)
                setattr(obj, field, original)
        # 폐지 방의 일반 콘텐츠 이전 처리도 격리된 원본 endpoint를 옮기면 안 된다.
        retired = create_object("typeclasses.zone_rooms.ZoneRoom", key="폐지 복도")
        retired.db.zone_id = "support_1f_c"
        retired.tags.add("support_1f_c", category="primal_zone_room")
        origin, target = obj.location, obj.destination
        obj.location, obj.destination = retired, None
        with self.assertLogs("world.doors", level="ERROR"):
            build_world()
        self.assertEqual((obj.location, obj.destination), (retired, None))
        self.assertEqual(doors.state_for_exit(obj), doors.UNAVAILABLE)
        self.assertEqual(list(Door.objects.order_by("pk").values()), records)
        self.assertEqual(list(DoorInstallation.objects.order_by("pk").values()), journals)
        obj.location, obj.destination = origin, target
        obj.attributes.remove("door_id")
        build_world()  # 속성 참조만 소실된 유일 원본은 기존 무손실 복원 계약을 유지한다.
        self.assertEqual(obj.db.door_id, door.door_id)
        self.assertEqual(doors.state_for_exit(obj), "OPEN")
        self.assertEqual(list(Door.objects.order_by("pk").values()), records)

    def test_p1_06_ambiguous_or_missing_installation_cannot_bypass_preflight(self):
        door = self.opened(deadline=777)
        obj = door.exit_a
        obj.swap_typeclass("evennia.objects.objects.DefaultExit", clean_attributes=False, run_start_hooks=None)
        journal = DoorInstallation.objects.get(door_id=door.door_id)
        original = dict(DoorInstallation.objects.values().get(pk=journal.pk))
        for damage in ("original_pk", "missing", "overlap"):
            with self.subTest(damage=damage):
                extra = None
                if damage == "original_pk":
                    proofs = [dict(p) for p in original["endpoints"]]
                    proofs[0]["exit_pk"] = door.exit_b_id
                    DoorInstallation.objects.filter(pk=journal.pk).update(endpoints=proofs)
                elif damage == "missing":
                    journal.delete()
                else:
                    extra = DoorInstallation.objects.create(door_id="unknown_fixture", door_pk=999999,
                                                            installed_at=100, endpoints=original["endpoints"])
                before = (list(Door.objects.order_by("pk").values()), list(DoorInstallation.objects.order_by("pk").values()),
                          obj.typeclass_path, obj.location, obj.destination, self.char1.profile_snapshot())
                with self.assertRaisesRegex(ValueError, "태그/위치 충돌"):
                    build_world()
                self.assertEqual((list(Door.objects.order_by("pk").values()), list(DoorInstallation.objects.order_by("pk").values()),
                                  obj.typeclass_path, obj.location, obj.destination, self.char1.profile_snapshot()), before)
                if extra:
                    extra.delete()
                DoorInstallation.objects.update_or_create(pk=original["id"], defaults={k: v for k, v in original.items() if k != "id"})
                journal = DoorInstallation.objects.get(pk=original["id"])

    def test_invalid_states_and_expiry_are_read_only(self):
        for fields in (dict(state="INVALID"), dict(state="OPEN", auto_close_at=None),
                       dict(state="CLOSED", auto_close_at=160), dict(state="LOCKED", lockable=False)):
            with self.subTest(fields=fields), world_change():
                original = list(Door.objects.values())
                Door.objects.filter(door_id="hq_admin_door").update(**fields)
                snapshot = list(Door.objects.values())
                self.assertEqual(doors.effective_door_state("hq_admin_door", 100), doors.UNAVAILABLE)
                self.assertEqual(list(Door.objects.values()), snapshot)
                for record in original:
                    Door.objects.filter(pk=record["id"]).update(**record)

    def test_bootstrap_failure_rolls_back_database_and_evennia_cache(self):
        original = (self.rooms["hq_concourse"].key, list(Door.objects.values()))
        with patch("world.doors.install_doors", side_effect=RuntimeError("fixture failure")):
            with self.assertRaises(RuntimeError):
                build_world()
        self.assertEqual((self.rooms["hq_concourse"].key, list(Door.objects.values())), original)
        self.assertEqual(doors.installation_errors("hq_admin_door"), [])

    def test_install_without_journal_does_not_adopt_or_reset_existing_record(self):
        door = self.opened()
        DoorInstallation.objects.filter(door_id=door.door_id).delete()
        before = list(Door.objects.values())
        build_world()
        self.assertEqual(list(Door.objects.values()), before)
        self.assertEqual(doors.effective_door_state(door.door_id, 100), doors.UNAVAILABLE)

    def test_no_door_exit_unchanged(self):
        obj = next(obj for obj in self.rooms["dock"].exits if obj.key == "동")
        self.assertIsNone(doors.state_for_exit(obj, 100))
        self.assertIsNone(doors.exit_block(obj, self.char1, 100))
        self.assertEqual(obj.destination, self.rooms["hq_concourse"])

    def test_doorless_room_original_snapshot(self):
        self.char1.location = self.rooms["dock"]
        expected = ("────────────────────────\n탐사대 부두\n────────────────────────\n\n"
                    "낡은 선착장 너머로 섬의 해안과 숲이 이어진다. 밧줄과 장비가 가지런히 놓여 있다.\n"
                    "정박한 배 사이로 잔물결이 일고, 먼 숲에서 새소리가 들려온다.\n\n"
                    "하늘이 맑게 개어 있다. 낮빛이 주변을 밝히고 있다.\n\n"
                    ".|.\n.o-  갈 수 있는 곳은 북, 동이다.\n...\n\n"
                    "윤대장이 낡은 지도를 펼쳐 놓고 탐사대를 기다리고 있다.")
        self.assertEqual(str(self.char1.location.return_appearance(self.char1, observed_at=100)), expected)

    def raw(self, command):
        completed = []
        self.char1.execute_cmd(command).addCallback(lambda _: completed.append(True))
        self.assertEqual(completed, [True])
        return "\n".join(str(call.args[0]) for call in self.char1.msg.call_args_list if call.args)

    def key_for(self, caller):
        from world import equipment_service
        from world.item_entities import api
        profile = caller.profile_snapshot()
        profile.update(inventory={}, equipment={slot: None for slot in profile["equipment"]})
        caller.db.profile = profile
        equipment_service.use_item_entities(caller)
        return api.create_item("hq_admin_key", owner_object=caller, location_kind="inventory")

    def test_four_registry_commands_actual_postfix_parser_and_help(self):
        from commands.help_pages import help_page
        from commands.registry import COMMANDS
        from world.actions.manifest import get_index
        index = get_index()
        commands = [index.verbs["game." + key] for key in ("open", "close", "lock", "unlock")]
        self.assertEqual([command.key for command in commands], ["열어", "닫아", "잠궈", "풀어"])
        for command in commands:
            self.assertNotIn(command.key, {legacy.key for legacy in COMMANDS})
            self.assertEqual(command.aliases, ())
            self.assertEqual(len(command.help_sections), 5)
            for suffix in ("도움", "도움말"):
                output = self.raw(f"{command.key} {suffix}")
                self.assertIn("사용법", output)
                self.assertIn("실행 규칙", output)
            self.assertIsNotNone(help_page(command.key, COMMANDS))
        self.char1.location = self.rooms["hq_admin_office"]
        self.assertIn("의 잠금을 풀었다.", self.raw("서 문 풀어"))  # 내부 래치, 열쇠 없이 해제
        self.assertEqual(self.door().state, "CLOSED")
        self.assertIn("을 열었다.", self.raw("관리실문 열어"))
        self.assertEqual((self.door().state, self.door().auto_close_at), ("OPEN", 160))
        self.assertIn("을 닫았다.", self.raw("문 1 닫아"))
        self.assertEqual((self.door().state, self.door().auto_close_at), ("CLOSED", None))

    def test_target_required_index_all_hidden_and_wrong_room(self):
        for name in ("", "문 2", "문 모두", "회복실 문"):
            with self.subTest(name=name), self.assertRaises(rules.RuleError):
                doors.operate(self.char1, name, "열어", 100)
        with patch("world.observation.perceives", return_value=False):
            self.assertEqual(doors.current_doors(self.char1, 100), [])
            with self.assertRaises(rules.RuleError):
                doors.operate(self.char1, "문", "풀어", 100)
        self.assertEqual(self.door().state, "LOCKED")

    def test_all_state_transitions_key_latch_and_nonlockable(self):
        with self.assertRaises(rules.RuleError):
            doors.operate(self.char1, "문", "풀어", 100)
        self.key_for(self.char1)
        for action, state in (("풀어", "CLOSED"), ("열어", "OPEN"), ("닫아", "CLOSED"), ("잠궈", "LOCKED")):
            self.assertTrue(doors.operate(self.char1, "동 문", action, 100))
            self.assertEqual(self.door().state, state)
        doors.operate(self.char2, "문", "풀어", 100)
        with self.assertRaises(rules.RuleError):
            doors.operate(self.char2, "문", "잠궈", 100)  # 내부 잠금에도 열쇠 필수
        doors.operate(self.char2, "문", "열어", 100)
        with self.assertRaises(rules.RuleError):
            doors.operate(self.char1, "문", "잠궈", 100)
        self.char1.location = self.rooms["support_3f_e1"]
        for action in ("잠궈", "풀어"):
            with self.assertRaises(rules.RuleError):
                doors.operate(self.char1, "문", action, 100)

    def test_door_particles_in_text_command_and_web_action(self):
        from server.conf.primal_inputfuncs import pz_action
        from world.state import multiplayer_state

        self.key_for(self.char1)
        door = self.door()
        definition = doors.DOORS[door.door_id]
        cases = (
            ("관리실 문", ("이 열려 있다.", "은 닫혀 있다.", "은 잠겨 있다."),
             ("의 잠금을 풀었다.", "을 열었다.", "을 닫았다.", "을 잠갔다.")),
            ("비상 출입구", ("가 열려 있다.", "는 닫혀 있다.", "는 잠겨 있다."),
             ("의 잠금을 풀었다.", "를 열었다.", "를 닫았다.", "를 잠갔다.")),
        )
        for name, descriptions, messages in cases:
            # 표시 이름만 바꿔 동일 Door와 양쪽 Exit의 원래 설치 증거를 사용한다.
            with patch.dict(definition, {"name": name}):
                expected_descriptions = dict(zip(("OPEN", "CLOSED", "LOCKED"), descriptions))
                target = doors.DoorTarget(door.door_id, door.direction_a, door.exit_a_id)
                for channel in ("command", "web"):
                    self.assertEqual(doors.description(target, 100), f"동쪽 {name}{expected_descriptions['LOCKED']}")
                    for (action, state), suffix in zip(
                            (("풀어", "CLOSED"), ("열어", "OPEN"), ("닫아", "CLOSED"), ("잠궈", "LOCKED")),
                            messages):
                        with self.subTest(name=name, channel=channel, action=action):
                            self.char1.msg.reset_mock()
                            if channel == "command":
                                self.raw(f"문 1 {action}")
                            else:
                                row = next(row for row in multiplayer_state(self.char1, 100)["interactables"]
                                           if row["name"] == name)
                                button = next(button for button in row["actions"] if button["label"] == action)
                                pz_action(self.session, {**button["action"], "request_id": f"door-{name}-{action}"})
                            outputs = [call.args[0] for call in self.char1.msg.call_args_list
                                       if call.args and isinstance(call.args[0], ft.Text)
                                       and call.args[0].startswith(name)]
                            self.assertEqual(outputs, [name + suffix])
                            self.assertEqual(outputs[0].segments, [
                                {"role": "object", "text": name},
                                {"role": "text", "text": suffix},
                            ])
                            self.assertEqual(outputs[0].kind, "event")
                            self.assertEqual(doors.description(target, 100), f"동쪽 {name}{expected_descriptions[state]}")
                            self.assertEqual([doors.state_for_exit(endpoint, 100) for endpoint in (door.exit_a, door.exit_b)],
                                             [state, state])
                            self.assertEqual(self.door().auto_close_at, 160 if state == "OPEN" else None)

    def test_idempotence_failed_commands_and_peace_leave_timer_and_key_unchanged(self):
        key = self.key_for(self.char1)
        self.opened()
        original = (list(Door.objects.values()), key.pk, list(key.__class__.objects.values()))
        self.assertFalse(doors.operate(self.char1, "문", "열어", 130))
        with self.assertRaises(rules.RuleError):
            doors.operate(self.char1, "문", "잠궈", 130)
        self.char1.db.profile = {**self.char1.profile_snapshot(), "combat_target": 999}
        for action in ("열어", "닫아", "잠궈", "풀어"):
            with self.assertRaises(rules.RuleError):
                doors.operate(self.char1, "없는 문", action, 130)
        self.assertEqual((list(Door.objects.values()), key.pk, list(key.__class__.objects.values())), original)

    def test_operation_outer_savepoint_rollback_and_postcommit_both_endpoints(self):
        self.connect_character(self.char1)
        self.connect_character(self.char2)
        with self.assertRaises(RuntimeError), world_change():
            doors.operate(self.char2, "문", "풀어", 100)
            self.char2.msg.assert_not_called()
            self.char1.push_state.assert_not_called()
            raise RuntimeError("rollback")
        self.assertEqual(self.door().state, "LOCKED")
        with world_change():
            try:
                with world_change():
                    doors.operate(self.char2, "문", "풀어", 100)
                    raise RuntimeError("savepoint")
            except RuntimeError:
                pass
        self.char2.msg.assert_not_called()
        with world_change():
            doors.operate(self.char2, "문", "풀어", 100)
            self.char2.msg.assert_not_called()
        self.char2.msg.assert_called_once()
        self.char1.push_state.assert_called_once()
        self.char2.push_state.assert_called_once()

    def test_logical_expiry_readonly_boundary_and_sweep(self):
        self.opened()
        before = list(Door.objects.values())
        self.assertEqual(doors.effective_door_state("hq_admin_door", 159.999), "OPEN")
        self.assertEqual(doors.effective_door_state("hq_admin_door", 160), "CLOSED")
        self.assertEqual(doors.effective_door_state("hq_admin_door", 200), "CLOSED")
        self.assertEqual(list(Door.objects.values()), before)
        doors.reconcile_doors(160)
        self.assertEqual((self.door().state, self.door().auto_close_at), ("CLOSED", None))

    def test_real_traversal_extends_at_completion_and_consecutive_crossings(self):
        door = self.opened()
        self.char1.present_destination = Mock()
        clock = {"now": 100}
        original = self.char1.at_post_move
        def completed(*args, **kwargs):
            original(*args, **kwargs)
            clock["now"] = 110
        with patch("world.doors.time", side_effect=lambda: clock["now"]), patch.object(self.char1, "at_post_move", side_effect=completed):
            self.assertTrue(doors.traverse(door.exit_a, self.char1, self.rooms["hq_admin_office"]))
        self.assertEqual(self.char1.location, self.rooms["hq_admin_office"])
        self.assertIn("hq_admin_office", self.char1.profile_snapshot()["visited"])
        self.assertEqual(self.door().auto_close_at, 170)
        with patch("world.doors.time", return_value=150):
            self.assertTrue(door.exit_b.at_traverse(self.char1, self.rooms["hq_concourse"]))
        self.assertEqual(self.door().auto_close_at, 210)
        self.assertEqual(self.char1.present_destination.call_count, 2)

    def test_gateway_exit_signal_after_committed_move_only(self):
        origin = self.rooms["dock"]
        destination = self.rooms["hq_concourse"]
        exit_obj = next(obj for obj in origin.exits if obj.destination == destination)
        self.char1.location = origin
        self.char1.present_destination = Mock()
        with patch.object(SIGNAL_EXIT_TRAVERSED, "send") as signal:
            with world_change():
                result = invoke(self.char1, self.session, "traverse", exit_id=exit_obj.pk)
                self.assertEqual(result.status, ResultStatus.SUCCESS)
                self.assertTrue(result.changed)
                self.assertEqual(self.char1.location, destination)
                signal.assert_not_called()
            signal.assert_called_once_with(sender=exit_obj, traverser=self.char1)
        self.assertEqual(ObjectDB.objects.values_list("db_location_id", flat=True).get(pk=self.char1.pk), destination.pk)

    def test_gateway_failed_traversal_keeps_location_message_and_emits_no_signal(self):
        origin = self.rooms["hq_concourse"]
        ordinary = next(obj for obj in origin.exits if obj.destination == self.rooms["dock"])
        ordinary.db.err_traverse = "이동 실패 안내"
        cases = (
            (self.door().exit_a, nullcontext(), nullcontext(), "문이 잠겨 있습니다. 먼저 풀어 주세요."),
            (ordinary, patch.dict(ROOMS["dock"], requires=dict(quest="radio_tower", flag="claimed",
                                                              message="출입 조건을 충족하지 못했습니다.")), nullcontext(),
             "출입 조건을 충족하지 못했습니다."),
            (ordinary, patch.object(self.char1, "move_to", return_value=False), nullcontext(), "이동 실패 안내"),
        )

        for exit_obj, failure, message, expected in cases:
            with self.subTest(exit=exit_obj.key, message=expected):
                self.char1.msg.reset_mock()
                with failure, message, patch.object(SIGNAL_EXIT_TRAVERSED, "send") as signal:
                    result = invoke(self.char1, self.session, "traverse", exit_id=exit_obj.pk)
                self.assertEqual(result.status, ResultStatus.REFUSED)
                self.assertFalse(result.changed)
                self.assertEqual(self.char1.location, origin)
                self.assertIn(expected, "\n".join(str(call.args[0]) for call in self.char1.msg.call_args_list))
                signal.assert_not_called()

        ordinary.locks.add("traverse:false()")
        ordinary.attributes.remove("err_traverse")
        with patch.object(SIGNAL_EXIT_TRAVERSED, "send") as signal, patch.object(type(ordinary), "at_failed_traverse") as failed:
            result = invoke(self.char1, self.session, "traverse", exit_id=ordinary.pk)
        self.assertEqual(result.status, ResultStatus.REFUSED)
        self.assertFalse(result.changed)
        self.assertEqual(self.char1.location, origin)
        failed.assert_called_once_with(self.char1)
        signal.assert_not_called()

    def test_web_traverse_refuses_hidden_and_absent_exit_equally(self):
        from server.conf.primal_inputfuncs import pz_action
        from world.actions.global_actions import invoke

        origin = self.rooms["hq_concourse"]
        endpoint = next(obj for obj in origin.exits if obj.destination == self.rooms["dock"])
        endpoint.db.err_traverse = "공개 출구의 이동 제한"
        endpoint.locks.add("view:false();traverse:false()")

        def web_click(request_id):
            self.char1.msg.reset_mock()
            pz_action(self.session, {"action_id": "global.traverse", "variant": "adapter",
                                     "roles": {}, "arguments": {"exit_id": endpoint.pk},
                                     "request_id": request_id})
            self.assertEqual(self.char1.location, origin)
            errors = [str(call.args[0]) for call in self.char1.msg.call_args_list
                      if call.kwargs.get("kind") == "error"]
            self.assertEqual(len(errors), 1)
            return errors

        with patch.object(SIGNAL_EXIT_TRAVERSED, "send") as signal:
            from world.exit_presentation import exit_entries

            endpoint.locks.add("view:all();traverse:all()")
            button = next(e["name"] for e in exit_entries(self.char1) if e["name"] == endpoint.key and e["can_move"])

            def responses(label):
                self.assertNotIn(button, [e["name"] for e in exit_entries(self.char1)])
                output = []
                for command in ("w", button, "서 봐"):
                    self.char1.msg.reset_mock()
                    output.append(self.raw(command))
                    self.assertEqual(self.char1.location, origin)
                result = invoke(self.char1, self.session, "traverse", exit_id=endpoint.pk)
                self.assertEqual(result.status, ResultStatus.REFUSED)
                return output, result.messages, web_click(label)

            endpoint.location = None
            absent = responses("absent-exit")
            endpoint.location = origin
            for lock in ("all()", "false()"):
                endpoint.locks.add(f"view:false();traverse:{lock}")
                self.assertEqual(responses("hidden-" + lock[:2]), absent)
                self.assertFalse(endpoint.at_traverse(self.char1, endpoint.destination))
                self.assertFalse(self.char1.at_pre_move(endpoint.destination, move_type="traverse", exit_obj=endpoint))
            endpoint.locks.add("view:all()")
            self.assertIn("공개 출구의 이동 제한", web_click("visible-exit")[0])
            self.char1.msg.reset_mock()
            self.assertIn("공개 출구의 이동 제한", self.raw(button))
            self.assertEqual(next(e["reason"] for e in exit_entries(self.char1) if e["name"] == button),
                             "공개 출구의 이동 제한")
            signal.assert_not_called()

    def test_gateway_door_signal_requires_outer_commit_and_extends_deadline_once(self):
        door = self.opened()
        origin = self.rooms["hq_concourse"]
        destination = self.rooms["hq_admin_office"]
        self.char1.present_destination = Mock()
        before = self.char1.profile_snapshot()
        with patch.object(SIGNAL_EXIT_TRAVERSED, "send") as signal:
            with self.assertRaisesRegex(RuntimeError, "rollback"), world_change():
                result = invoke(self.char1, self.session, "traverse", exit_id=door.exit_a.pk)
                self.assertTrue(result.changed)
                self.assertEqual(self.char1.location, destination)
                signal.assert_not_called()
                raise RuntimeError("rollback")
            signal.assert_not_called()
            self.assertEqual(self.char1.location, origin)
            self.assertEqual(ObjectDB.objects.values_list("db_location_id", flat=True).get(pk=self.char1.pk), origin.pk)
            self.assertIn(self.char1, origin.contents)
            self.assertNotIn(self.char1, destination.contents)
            self.assertEqual(self.char1.profile_snapshot(), before)
            self.assertEqual(self.door().auto_close_at, 160)
            self.char1.present_destination.assert_not_called()

            with patch("world.doors.time", return_value=110):
                self.raw("e")
            self.assertEqual(self.char1.location, destination)
            self.assertEqual(self.door().auto_close_at, 170)
            signal.assert_called_once_with(sender=door.exit_a, traverser=self.char1)

    def test_multiple_players_direction_aliases_share_completion_timer(self):
        self.opened()
        for player in (self.char1, self.char2):
            player.present_destination = Mock()
        with patch("world.doors.time", return_value=110):
            self.raw("e")
        self.assertEqual(self.char1.zone, "hq_admin_office")
        self.assertEqual(self.door().auto_close_at, 170)
        completed = []
        self.connect_character(self.char2)
        with patch("world.doors.time", return_value=120):
            self.char2.execute_cmd("w").addCallback(lambda _: completed.append(True))
        self.assertEqual(completed, [True])
        self.assertEqual(self.char2.zone, "hq_concourse")
        self.assertEqual(self.door().auto_close_at, 180)
        self.assertEqual(self.char1.present_destination.call_count, 1)
        self.assertEqual(self.char2.present_destination.call_count, 1)

    def test_real_post_move_hook_error_rolls_back_visited_and_callbacks(self):
        door = self.opened()
        original = self.char1.at_post_move
        before = self.char1.profile_snapshot()
        self.char1.present_destination = Mock()
        def failed_hook(*args, **kwargs):
            original(*args, **kwargs)
            raise RuntimeError("post-move fixture failure")
        with patch.object(self.char1, "at_post_move", side_effect=failed_hook), self.assertRaises(rules.RuleError):
            doors.traverse(door.exit_a, self.char1, self.rooms["hq_admin_office"])
        self.assertEqual(self.char1.zone, "hq_concourse")
        self.assertEqual(self.char1.profile_snapshot(), before)
        self.assertEqual(self.door().auto_close_at, 160)
        self.char1.present_destination.assert_not_called()
        self.char1.push_state.assert_not_called()

    def test_traversal_expiry_at_completion_rolls_back_location_visited_and_messages(self):
        door = self.opened()
        before = self.char1.profile_snapshot()
        self.char1.present_destination = Mock()
        clock = {"now": 159}
        original = self.char1.at_post_move
        def completed(*args, **kwargs):
            original(*args, **kwargs)
            clock["now"] = 160
        with patch("world.doors.time", side_effect=lambda: clock["now"]), patch.object(self.char1, "at_post_move", side_effect=completed), self.assertRaises(rules.RuleError):
            doors.traverse(door.exit_a, self.char1, self.rooms["hq_admin_office"])
        self.assertEqual(self.char1.location, self.rooms["hq_concourse"])
        self.assertEqual(self.char1.profile_snapshot(), before)
        self.assertEqual(self.door().auto_close_at, 160)
        self.char1.present_destination.assert_not_called()

    def test_move_false_hook_exception_and_wrong_destination_rollback(self):
        door = self.opened()
        for hook in (Mock(return_value=False), Mock(side_effect=RuntimeError("hook"))):
            with patch.object(self.char1, "move_to", hook), self.assertRaises((rules.RuleError, RuntimeError)):
                doors.traverse(door.exit_a, self.char1, self.rooms["hq_admin_office"])
            self.assertEqual(self.char1.zone, "hq_concourse")
            self.assertEqual(self.door().auto_close_at, 160)
        original = self.char1.at_post_move
        def wrong_destination(*args, **kwargs):
            original(*args, **kwargs)
            self.char1.location = self.rooms["dock"]
        with patch.object(self.char1, "at_post_move", side_effect=wrong_destination), self.assertRaises(rules.RuleError):
            doors.traverse(door.exit_a, self.char1, self.rooms["hq_admin_office"])
        self.assertEqual(self.char1.zone, "hq_concourse")
        self.char1.msg.assert_not_called()

    def test_actual_exit_locks_combat_closed_and_target_mismatch_rejected(self):
        door = self.opened()
        for lock in ("cmd:false()", "traverse:false()"):
            door.exit_a.locks.add(lock)
            self.assertFalse(door.exit_a.at_traverse(self.char1, self.rooms["hq_admin_office"]))
            self.assertEqual(self.char1.zone, "hq_concourse")
            door.exit_a.locks.add(lock.split(":")[0] + ":all()")
        self.char1.db.profile = {**self.char1.profile_snapshot(), "combat_target": 999}
        self.assertFalse(door.exit_a.at_traverse(self.char1, self.rooms["hq_admin_office"]))
        self.char1.db.profile = rules.new_profile()
        with self.assertRaises(rules.RuleError):
            doors.traverse(door.exit_a, self.char1, self.rooms["dock"])
        doors.operate(self.char1, "문", "닫아", 100)
        self.assertFalse(door.exit_a.at_traverse(self.char1, self.rooms["hq_admin_office"]))
        self.assertIsNone(self.door().auto_close_at)

    def test_move_outer_savepoint_rollback_and_postcommit_only(self):
        door = self.opened()
        self.char1.present_destination = Mock()
        with self.assertRaises(RuntimeError), world_change():
            doors.traverse(door.exit_a, self.char1, self.rooms["hq_admin_office"])
            self.char1.present_destination.assert_not_called()
            raise RuntimeError("outer")
        with world_change():
            try:
                with world_change():
                    doors.traverse(door.exit_a, self.char1, self.rooms["hq_admin_office"])
                    self.char1.present_destination.assert_not_called()
                    raise RuntimeError("nested")
            except RuntimeError:
                pass
        self.assertEqual(self.char1.zone, "hq_concourse")
        self.char1.present_destination.assert_not_called()
        with world_change():
            doors.traverse(door.exit_a, self.char1, self.rooms["hq_admin_office"])
            self.char1.present_destination.assert_not_called()
        self.char1.present_destination.assert_called_once()

    def test_late_sweep_restart_and_close_then_move_are_serial(self):
        from world.lifecycle import reconcile_world
        self.opened(deadline=300)
        doors.reconcile_doors(160)  # 이전 예약 시각의 늦은 tick은 새 예약을 지우지 않는다.
        self.assertEqual(self.door().auto_close_at, 300)
        reconcile_world(restart=True, now=200)
        self.assertEqual((self.door().state, self.door().auto_close_at), ("OPEN", 300))
        doors.operate(self.char1, "문", "닫아", 210)
        self.assertFalse(self.door().exit_a.at_traverse(self.char1, self.rooms["hq_admin_office"]))
        self.assertEqual(self.char1.zone, "hq_concourse")

    def test_closed_locked_expired_corrupt_block_all_live_observation_paths(self):
        from world.distant_presentation import DistantViewContext, distant_appearance
        from world.exit_presentation import exit_entries
        from world.state import multiplayer_state
        self.char2.key = "내부전용정보"
        self.char2.db.distant_visible = True
        door = self.door()
        context = DistantViewContext(self.char1, self.char1.location, self.char2.location, door.exit_a, "동", observed_at=160)
        for state, deadline in (("CLOSED", None), ("LOCKED", None), ("OPEN", 160), ("BROKEN", None)):
            Door.objects.filter(pk=door.pk).update(state=state, auto_close_at=deadline)
            before = list(Door.objects.values())
            self.assertFalse(door.exit_a.can_observe_through(context))
            for output in (door.exit_a.return_appearance(self.char1, observed_at=160), distant_appearance(context),
                           context.target_room.return_distant_appearance(context)):
                self.assertNotIn(self.char2.key, str(output))
                self.assertNotIn("책상", str(output))
            entries = exit_entries(self.char1, observed_at=160)
            entry = next(e for e in entries if e["name"] == "동")
            self.assertFalse(entry["can_move"])
            self.assertEqual(entry["destination_name"], "미탐사")
            self.assertNotIn(self.char2.key, str(multiplayer_state(self.char1, 160)))
            self.assertEqual(list(Door.objects.values()), before)
        self.opened(deadline=300)
        self.assertTrue(door.exit_a.can_observe_through(context))
        self.assertIn("탐사자 한 명", str(distant_appearance(context)))  # 기존 원거리 익명 표시는 유지한다.

    def test_room_sentence_position_compass_preserved_and_hidden_door(self):
        from world.content import ROOMS
        from world.exit_presentation import exit_diagram, exit_entries
        output = str(self.char1.location.return_appearance(self.char1, observed_at=100))
        self.assertEqual(output.count("동쪽 관리실 문은 잠겨 있다."), 1)
        self.assertIn(ROOMS[self.char1.zone]["desc"] + "\n동쪽 관리실 문은 잠겨 있다.\n\n", output)
        self.assertIn(str(exit_diagram(exit_entries(self.char1, observed_at=100))), output)
        with patch("world.observation.perceives", return_value=False):
            hidden = str(self.char1.location.return_appearance(self.char1, observed_at=100))
        self.assertNotIn("관리실 문", hidden)

    def test_individual_look_direction_actual_exit_and_object_collision(self):
        from evennia import create_object
        self.enterContext(patch("commands.character.time", return_value=100))
        for raw in ("관리실 문 봐", "관리실문 봐", "동 문 봐", "문 1 봐", "문 봐", '"문" 1 봐'):
            self.char1.msg.reset_mock()
            self.assertIn("동쪽 관리실 문은 잠겨 있다.", self.raw(raw))
        self.char1.msg.reset_mock()
        self.assertIn("잠겨", self.raw("동 봐"))
        other = create_object("typeclasses.objects.Object", key="관리실 문", location=self.char1.location)
        self.char1.msg.reset_mock()
        self.assertIn("모호", self.raw("관리실 문 봐"))
        self.char1.msg.reset_mock()
        self.assertIn("관리실 문", self.raw("동 문 봐"))
        other.delete()
        self.char1.location = self.rooms["dock"]
        ordinary = create_object("typeclasses.objects.Object", key="관리실 문", location=self.char1.location)
        ordinary.db.desc = "문 이름을 가진 일반 물건이다."
        self.char1.msg.reset_mock()
        self.assertIn(ordinary.db.desc, self.raw("관리실 문 봐"))  # 실제 Door가 없으면 기존 객체 조회를 보존한다.

    def test_exact_look_preserves_door_scope_alias_and_visibility(self):
        from world.selection_numbers.api import descriptor, number_for
        from world.targets import exact_selector, parse_exact_selector

        endpoint = self.door().exit_a
        reference = descriptor(endpoint).reference
        number = number_for(reference)
        selector = parse_exact_selector(exact_selector("문", number))
        self.assertEqual(select_look_reference(self.char1, selector, 100), (reference, endpoint))

        alias = parse_exact_selector(exact_selector("관리실 문", number))
        with self.assertRaisesRegex(rules.RuleError, "살펴볼 수 없는"):
            select_look_reference(self.char1, alias, 100)
        with patch("world.observation.perceives", return_value=False):
            with self.assertRaisesRegex(rules.RuleError, "살펴볼 수 없는"):
                select_look_reference(self.char1, selector, 100)
        endpoint.locks.add("view:false()")
        with self.assertRaisesRegex(rules.RuleError, "살펴볼 수 없는"):
            select_look_reference(self.char1, selector, 100)

    def test_multiple_door_selector_direction_order_and_ambiguity(self):
        # 구조 손상으로 같은 Room에 옮겨진 endpoint도 감지/정렬은 안전하게 처리하고 조작은 차단한다.
        recovery = self.door("recovery_room_door")
        recovery.exit_a.location = self.char1.location
        targets = doors.current_doors(self.char1, 100)
        self.assertEqual([target.direction for target in targets], ["북", "동"])
        with self.assertRaises(rules.RuleError):
            doors.resolve_door(self.char1, "문", "열어", 100)
        # 방향 표시 순서와 B-1 번호는 별개다. 기존 관리실 endpoint는 1을 유지하고
        # 다른 Scope에서 들어온 회복실 endpoint는 새 번호 2를 받는다.
        self.assertEqual(doors.resolve_door(self.char1, "문 1", "닫아", 100).identity, "hq_admin_door")
        self.assertEqual(doors.resolve_door(self.char1, "문 2", "닫아", 100).identity, "recovery_room_door")
        self.assertEqual(doors.resolve_door(self.char1, "북 문", "닫아", 100).identity, "recovery_room_door")
        with self.assertRaises(rules.RuleError):
            doors.operate(self.char1, "북 문", "닫아", 100)

    def test_visited_map_is_structural_unchanged_across_door_states(self):
        from commands.character import Map
        from world.exit_presentation import exit_entries
        self.char1.db.profile = {**self.char1.profile_snapshot(), "visited": ["hq_concourse", "hq_admin_office"]}
        command = Map()
        command.caller = self.char1
        command.args = "목록"
        outputs = []
        for state, deadline in (("LOCKED", None), ("OPEN", 300), ("CLOSED", None)):
            Door.objects.filter(door_id="hq_admin_door").update(state=state, auto_close_at=deadline)
            self.char1.msg.reset_mock()
            command.func()
            outputs.append(str(self.char1.msg.call_args.args[0]))
            self.assertEqual(next(e for e in exit_entries(self.char1, observed_at=100) if e["name"] == "동")["destination_name"], "본부 관리실")
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(outputs[1], outputs[2])
        self.assertNotIn("잠겨", outputs[0])
        self.assertNotIn("300", outputs[0])

    def test_web_existing_interactables_protocol_stale_buttons_and_expired_state(self):
        from server.conf.primal_inputfuncs import pz_action
        from world.exit_presentation import exit_entries
        from world.state import multiplayer_state

        self.opened()
        endpoint = self.door().exit_a
        reference = {"kind": "door", "identity": str(endpoint.pk), "scope_id": f"room:{self.char1.location.pk}"}
        row = next(row for row in multiplayer_state(self.char1, 100)["interactables"] if row["name"] == "관리실 문")
        self.assertEqual(len(row["actions"]), 1)
        close = row["actions"][0]
        self.assertNotIn("command", close)
        self.assertEqual(close["label"], "닫아")
        self.assertEqual(close["action"], {"action_id": "door.close", "variant": "normal",
                                           "roles": {"provider": [reference]}, "arguments": {}})
        before = list(Door.objects.values())
        expired = next(row for row in multiplayer_state(self.char1, 160)["interactables"] if row["name"] == "관리실 문")
        self.assertEqual(len(expired["actions"]), 1)
        reopen = expired["actions"][0]
        self.assertNotIn("command", reopen)
        self.assertEqual(reopen["label"], "열어")
        self.assertEqual(reopen["action"], {"action_id": "door.open", "variant": "normal",
                                            "roles": {"provider": [reference]}, "arguments": {}})
        self.assertFalse(next(e for e in exit_entries(self.char1, observed_at=160) if e["name"] == "동")["can_move"])
        self.assertEqual(list(Door.objects.values()), before)
        # 이동·권한 변경 뒤의 오래된 버튼은 원래 endpoint를 대신 선택하지 않는다.
        self.char1.location = self.rooms["dock"]
        pz_action(self.session, {**close["action"], "request_id": "door-distant"})
        self.assertEqual(list(Door.objects.values()), before)
        self.char1.location = self.rooms["hq_concourse"]
        endpoint.locks.add("call:false()")
        pz_action(self.session, {**close["action"], "request_id": "door-denied"})
        self.assertEqual(list(Door.objects.values()), before)
        endpoint.locks.add("call:all()")
        self.char1.msg.reset_mock()
        payload = {**close["action"], "request_id": "door-close-once"}
        pz_action(self.session, payload)
        self.assertEqual((self.door().state, self.door().auto_close_at), ("CLOSED", None))
        self.assertEqual(sum("닫았다" in str(call.args[0]) for call in self.char1.msg.call_args_list if call.args), 1)
        committed = list(Door.objects.values())
        self.char1.msg.reset_mock()
        pz_action(self.session, payload)
        self.assertEqual(list(Door.objects.values()), committed)
        self.assertFalse(any("닫았다" in str(call.args[0]) for call in self.char1.msg.call_args_list if call.args))
        pz_action(self.session, {**reopen["action"], "request_id": "door-open-once"})
        self.assertEqual((self.door().state, self.door().auto_close_at), ("OPEN", 160))
        doors.operate(self.char1, "문", "닫아", 100)
        self.assertFalse(self.door().exit_a.at_traverse(self.char1, self.rooms["hq_admin_office"]))
        with patch("world.observation.perceives", return_value=False):
            self.assertNotIn("관리실 문", str(multiplayer_state(self.char1, 100)["interactables"]))

    def test_postcommit_push_failure_does_not_undo_state_or_move(self):
        self.connect_character(self.char1)
        self.char1.push_state.side_effect = RuntimeError("wire failure")
        with self.assertLogs("world.doors", level="ERROR"):
            doors.operate(self.char2, "문", "풀어", 100)
        self.assertEqual(self.door().state, "CLOSED")
        with self.assertLogs("world.doors", level="ERROR"):
            doors.operate(self.char1, "문", "열어", 100)
        self.char1.present_destination = Mock()
        with self.assertRaises(RuntimeError):  # 기존 이동 callback의 전송 실패도 이미 커밋된 DB를 되돌리지 않는다.
            doors.traverse(self.door().exit_a, self.char1, self.rooms["hq_admin_office"])
        self.assertEqual(self.char1.zone, "hq_admin_office")
        self.assertEqual(self.door().auto_close_at, 160)

    def test_recovery_room_both_sides_free_reopen_and_original_bed(self):
        bed = search_tag("infirmary_bed", category="primal_interactable")[0]
        original = bed.pk, bed.location.pk
        self.char1.location = self.rooms["support_3f_e1"]
        doors.operate(self.char1, "북 문", "닫아", 100)
        self.assertEqual(str(self.char1.msg.call_args.args[0]), "회복실 문을 닫았다.")
        for origin, direction, target in (("support_3f_e1", "북", "recovery_room"), ("recovery_room", "남", "support_3f_e1")):
            self.char1.location = self.rooms[origin]
            doors.operate(self.char1, direction + " 문", "열어", 100)
            self.assertEqual(str(self.char1.msg.call_args.args[0]), "회복실 문을 열었다.")
            self.char1.present_destination = Mock()
            obj = next(obj for obj in self.char1.location.exits if obj.key == direction)
            self.assertTrue(obj.at_traverse(self.char1, self.rooms[target]))
            doors.operate(self.char1, "문", "닫아", 100)
        self.assertEqual((bed.pk, bed.location.pk), original)
        self.char1.location = bed.location
        profile = self.char1.profile_snapshot()
        self.char1.db.profile = {**profile, "hp": 1, "mental": 1}
        self.char1.execute_cmd("침대 휴식")
        recovered = self.char1.profile_snapshot()
        self.assertGreater(recovered["hp"], 1)
        self.assertGreater(recovered["mental"], 1)

    def test_gate_and_credential_and_open_door_do_not_bypass_each_other(self):
        from world.access import can_enter
        self.opened()
        with patch.dict(ROOMS["hq_admin_office"], access={"credential": "outpost_supply_pass"}):
            self.assertFalse(self.door().exit_a.at_traverse(self.char1, self.rooms["hq_admin_office"]))
        self.assertEqual(self.door().auto_close_at, 160)
        self.assertFalse(can_enter(self.char1, self.rooms["outpost_weapon"]))
        admin = {**ROOMS["hq_admin_office"], "requires": {"quest": "tower", "flag": "completed", "message": "차단", "observe_message": "그 너머는 살펴볼 수 없다."}}
        from world.distant_presentation import DistantViewContext
        with patch.dict(ROOMS, {"hq_admin_office": admin}):
            context = DistantViewContext(self.char1, self.char1.location, self.rooms["hq_admin_office"], self.door().exit_a, "동", observed_at=100)
            self.assertFalse(self.door().exit_a.can_observe_through(context))

    def test_help_existing_five_and_v14_personal_commands_party_registry(self):
        from commands.help_pages import help_page
        from commands.party import PARTY_COMMANDS
        from commands.registry import COMMANDS
        for key in ("조사", "봐", "출구", "지도", "정보"):
            output = str(help_page(key, COMMANDS))
            for title in ("사용법", "예시", "실행 규칙", "제한", "관련 도움말"):
                self.assertIn(title, output)
        self.assertTrue(all(command in COMMANDS for command in PARTY_COMMANDS))
        self.assertEqual(len(PARTY_COMMANDS), 16)
        self.assertEqual(rules.PROFILE_VERSION, 14)
        self.char1.location = self.rooms["hq_admin_office"]
        self.raw("문준비 서 문 풀어, 서 문 열어 해 줄임말")
        self.raw("문준비")
        self.assertEqual(self.door().state, "OPEN")

    def test_party_member_movement_preserves_tactics_and_combat_restriction(self):
        from typeclasses.parties import invite, respond
        self.connect_character(self.char1)
        self.connect_character(self.char2)
        party = invite(self.char1, self.char2, now=100)
        respond(self.char2, True, now=101)
        party.set_defender(self.char1, self.char2)
        before = party.state()
        self.opened()
        for player, obj, destination in ((self.char1, self.door().exit_a, "hq_admin_office"),
                                         (self.char2, self.door().exit_b, "hq_concourse")):
            player.present_destination = Mock()
            self.assertTrue(obj.at_traverse(player, self.rooms[destination]))
        self.assertEqual(party.state(), before)
        self.char2.db.profile = {**self.char2.profile_snapshot(), "combat_target": 999}
        profile = self.char2.profile_snapshot()
        self.assertFalse(self.door().exit_a.at_traverse(self.char2, self.rooms["hq_admin_office"]))
        self.assertEqual(self.char2.zone, "hq_concourse")
        self.assertEqual(self.char2.profile_snapshot(), profile)
        self.assertEqual(party.state(), before)


class DoorKeyTests(NativeItemTest):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        build_world()

    def setUp(self):
        super().setUp()
        from world.bootstrap import get_room
        self.cabinet = search_tag("hq_admin_key_cabinet", category="primal_interactable")[0]
        for player in (self.char1, self.char2):
            player.location = get_room("hq_lounge")
            player.msg = Mock()

    def test_actual_cabinet_free_issue_duplicate_reissue_and_per_owner(self):
        from world.door_keys import owned_key
        credits = self.char1.profile_snapshot()["credits"]
        key = issue_key(self.char1, self.cabinet)
        self.assertEqual((key.definition_id, key.quantity, key.location_kind, key.unique_scope_key),
                         ("hq_admin_key", 1, "inventory", f"{self.char1.pk}:hq_admin_key"))
        self.assertEqual(owned_key(self.char1).pk, key.pk)
        self.assertEqual(self.char1.profile_snapshot()["credits"], credits)
        with self.assertRaises(rules.RuleError):
            issue_key(self.char1, self.cabinet)
        other = issue_key(self.char2, self.cabinet)
        self.assertNotEqual(other.pk, key.pk)
        key.delete()  # 관리자/실제 소실 이후 재발급 경로; 사용자 소각은 허용하지 않는다.
        self.assertNotEqual(issue_key(self.char1, self.cabinet).pk, key.pk)

    def test_unique_scope_and_repeated_session_request(self):
        from world.item_entities import api
        from world.item_entities.models import ItemEntity
        first = issue_key(self.char1, self.cabinet)
        with self.assertRaises((ValidationError, IntegrityError)), world_change():
            api.create_item("hq_admin_key", location_kind="inventory", owner_object=self.char1)
        for _ in range(2):
            with self.assertRaises(rules.RuleError):
                issue_key(self.char1, self.cabinet)
        self.assertEqual(list(ItemEntity.objects.filter(definition_id="hq_admin_key").values_list("pk", flat=True)), [first.pk])

    def test_every_operation_blocked_at_actual_api_and_state_preserved(self):
        from world.item_entities import api
        from world.item_entities.policy import TREE_OPERATION_SCOPES, can_item_operation
        key = issue_key(self.char1, self.cabinet)
        snapshot = self.atomic_state()
        for operation in TREE_OPERATION_SCOPES:
            with self.subTest(operation=operation):
                self.assertFalse(can_item_operation(key, operation))
                with self.assertRaises(ValidationError):
                    api.move_item(key, location_kind="inventory", owner_object=self.char2, operation=operation)
                self.assertEqual(self.atomic_state(), snapshot)

    def test_corrupt_ownership_not_duplicated_and_combat_or_remote_denied(self):
        from world.item_entities.models import ItemEntity
        key = issue_key(self.char1, self.cabinet)
        ItemEntity.objects.filter(pk=key.pk).update(unique_scope_key=None)
        with self.assertRaises(rules.RuleError):
            issue_key(self.char1, self.cabinet)
        self.assertEqual(ItemEntity.objects.filter(definition_id="hq_admin_key").count(), 1)
        self.char2.db.profile = {**self.char2.profile_snapshot(), "combat_target": 999}
        with self.assertRaises(rules.RuleError):
            issue_key(self.char2, self.cabinet)
        self.char2.location = self.room1
        with self.assertRaises(rules.RuleError):
            issue_key(self.char2, self.cabinet)

    def test_information_inventory_and_credential_are_separate_read_only(self):
        from world.access import can_enter
        from world.bootstrap import get_room
        from world.door_keys import owned_key
        from world.item_information import item_information
        issue_key(self.char1, self.cabinet)
        self.assertIsNotNone(owned_key(self.char1))
        snapshot = self.atomic_state()
        output = str(item_information(self.char1, "관리실 열쇠", 100))
        self.assertIn("종류: 열쇠", output)
        self.assertIn("소유자별 하나", output)
        self.assertIn("보관: 제한", output)
        self.assertEqual(self.char1.profile_snapshot()["inventory"]["hq_admin_key"], 1)
        self.assertFalse(can_enter(self.char1, get_room("outpost_weapon")))
        self.assertEqual(self.atomic_state(), snapshot)

    def test_key_issue_outer_and_savepoint_rollback_discard_notifications(self):
        from world.item_entities.models import ItemEntity
        self.char1.msg.reset_mock()
        self.char1.push_state.reset_mock()
        with self.assertRaises(RuntimeError), world_change():
            issue_key(self.char1, self.cabinet)
            self.char1.msg.assert_not_called()
            self.char1.push_state.assert_not_called()
            raise RuntimeError("outer rollback")
        self.assertFalse(ItemEntity.objects.filter(definition_id="hq_admin_key").exists())
        with world_change():
            try:
                with world_change():
                    issue_key(self.char1, self.cabinet)
                    raise RuntimeError("inner rollback")
            except RuntimeError:
                pass
        self.char1.msg.assert_not_called()
        self.assertFalse(ItemEntity.objects.filter(definition_id="hq_admin_key").exists())

    def test_actual_investigate_command_defers_all_web_updates_until_commit(self):
        from commands.action_command import DynamicActionCommand
        from world.item_entities.models import ItemEntity
        for player in (self.char1, self.char2):
            self.connect_character(player)
            player.msg.reset_mock()
            player.push_state.reset_mock()
        command = DynamicActionCommand(key="조사")
        command.caller, command.args = self.char1, "관리실 열쇠함"
        command.verb_id, command.cmdstring, command.session = "game.inspect", "조사", self.session
        with self.assertRaises(RuntimeError), world_change():
            command.func()
            self.char1.msg.assert_not_called()
            self.char1.push_state.assert_not_called()
            self.char2.push_state.assert_not_called()
            raise RuntimeError("outer command rollback")
        self.assertFalse(ItemEntity.objects.filter(definition_id="hq_admin_key").exists())
        with world_change():
            command.func()
            self.char1.msg.assert_not_called()
            self.char1.push_state.assert_not_called()
            self.char2.push_state.assert_not_called()
        self.char1.msg.assert_called_once()
        self.assertTrue(self.char1.push_state.called)
        self.char2.push_state.assert_called_once()
