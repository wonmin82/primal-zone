"""관리 태그의 소유권과 읽기 전용 bootstrap 충돌 검증."""

from unittest.mock import Mock, patch

from evennia import create_object, search_tag
from evennia.objects.models import ObjectDB
from evennia.typeclasses.models import Attribute
from evennia.typeclasses.tags import Tag
from typeclasses.exits import Exit
from typeclasses.explorers import Explorer
from typeclasses.zone_rooms import ZoneRoom
from world.bootstrap import CATEGORY, EXIT_CATEGORY, build_world, validate_managed_exits
from world.door_entities.models import Door, DoorInstallation
from world.item_entities.models import ItemEntity, ItemRuntime, ItemSequence

from tests.base import WorldCommandTest


class BootstrapExitTests(WorldCommandTest):
    character_typeclass = Explorer

    def setUp(self):
        self.enterContext(patch("typeclasses.explorers.time", return_value=100))
        super().setUp()
        self.rooms = self.world_rooms()
        self.char1.push_state = Mock()

    def snapshot(self):
        models = (ObjectDB, Attribute, Tag, ObjectDB.db_tags.through, ItemEntity, ItemSequence, ItemRuntime, Door, DoorInstallation)
        return {model._meta.label: list(model.objects.order_by("pk").values()) for model in models}

    def assert_conflict_preserves_database(self, expression):
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, expression):
            build_world()
        self.assertEqual(self.snapshot(), before)

    def test_managed_exit_updates_in_place_and_missing_exit_is_created_once(self):
        existing = search_tag("hq_concourse:북", category=EXIT_CATEGORY)[0]
        identity = existing.id
        existing.destination = self.rooms["dock"]
        # Door에 결부된 동 Exit는 D13에 따라 소실 후 재생성하지 않는다.
        # 기존 일반 Exit의 자동 생성 계약은 문 없는 남 Exit에서 그대로 검사한다.
        missing = search_tag("hq_concourse:남", category=EXIT_CATEGORY)[0]
        missing.delete()
        build_world()
        self.assertEqual(existing.id, identity)
        self.assertEqual(existing.destination, self.rooms["staging_room"])
        created = search_tag("hq_concourse:남", category=EXIT_CATEGORY)[0].id
        count = ObjectDB.objects.count()
        build_world()
        self.assertEqual(ObjectDB.objects.count(), count)
        self.assertEqual(search_tag("hq_concourse:남", category=EXIT_CATEGORY)[0].id, created)

    def test_same_direction_unmanaged_exit_blocks_before_any_world_change(self):
        managed = search_tag("hq_concourse:북", category=EXIT_CATEGORY)[0]
        managed.delete()
        custom = create_object(Exit, key="북", aliases=["사유 통로"],
                               location=self.rooms["hq_concourse"], destination=self.rooms["dock"])
        custom.tags.add("custom", category="another_system")
        self.rooms["hq_concourse"].db.desc = "보존할 옛 설명"
        retired = create_object(ZoneRoom, key="이전 복도")
        retired.db.zone_id = "support_1f_c"
        retired.tags.add("support_1f_c", category=CATEGORY)
        self.char1.location = retired
        self.char1.home = retired
        self.char1.db.prelogout_location = retired
        npc = search_tag("instructor", category="primal_actor_spawn")[0]
        npc.location = retired
        self.assert_conflict_preserves_database(rf"hq_concourse.*북.*#{custom.id}.*{self.rooms['dock'].key}")
        self.assertEqual(self.char1.location, retired)
        self.assertEqual(npc.location, retired)
        self.assertEqual(custom.aliases.all(), ["사유 통로"])
        self.assertFalse(custom.tags.get(category=EXIT_CATEGORY))
        self.assertEqual(custom.destination, self.rooms["dock"])

    def test_alias_collision_with_existing_managed_exit_is_rejected(self):
        custom = create_object(Exit, key="사유 통로", aliases=["N"],
                               location=self.rooms["hq_concourse"], destination=self.rooms["dock"])
        self.assert_conflict_preserves_database(rf"hq_concourse.*북.*#{custom.id}")

    def test_direction_shortcut_collision_is_rejected(self):
        custom = create_object(Exit, key="ㅂ", location=self.rooms["hq_concourse"], destination=self.rooms["dock"])
        self.assert_conflict_preserves_database(rf"hq_concourse.*북.*#{custom.id}")

    def test_unmanaged_exit_in_blocked_direction_is_not_deleted(self):
        custom = create_object(Exit, key="남", location=self.rooms["support_5f_c"], destination=self.rooms["dock"])
        self.assert_conflict_preserves_database(rf"support_5f_c.*남.*#{custom.id}")
        self.assertTrue(ObjectDB.objects.filter(pk=custom.id).exists())

    def test_duplicate_managed_identity_is_rejected(self):
        duplicate = create_object(Exit, key="북", location=self.rooms["hq_concourse"], destination=self.rooms["dock"])
        duplicate.tags.add("hq_concourse:북", category=EXIT_CATEGORY)
        self.assert_conflict_preserves_database("identity 중복")

    def test_multiple_managed_tags_and_wrong_room_are_rejected(self):
        existing = search_tag("hq_concourse:북", category=EXIT_CATEGORY)[0]
        existing.tags.add("staging_room:남", category=EXIT_CATEGORY)
        self.assert_conflict_preserves_database("태그/위치 충돌")
        existing.tags.remove("staging_room:남", category=EXIT_CATEGORY)
        existing.location = self.rooms["dock"]
        self.assert_conflict_preserves_database("태그/위치 충돌")

    def test_door_identity_on_a_second_exit_blocks_ready(self):
        from world.bootstrap import runtime_world_issues

        extra = create_object(Exit, key="동", location=self.rooms["hq_concourse"], destination=self.rooms["dock"])
        extra.tags.add("hq_concourse:동", category=EXIT_CATEGORY)
        before = self.snapshot()
        self.assertIn("Exit 정체성 중복: hq_concourse:동", runtime_world_issues())
        self.assertEqual(self.snapshot(), before)

    def test_unknown_exit_tag_is_local_only_for_proven_door(self):
        from world.bootstrap import runtime_world_issues

        endpoint = Door.objects.get(door_id="hq_admin_door").exit_a
        endpoint.tags.add("unknown", category=EXIT_CATEGORY)
        self.assertFalse(runtime_world_issues())
        self.assertIn("Exit 초과", str(runtime_world_issues(installing=True)))
        ordinary = search_tag("hq_concourse:북", category=EXIT_CATEGORY)[0]
        ordinary.tags.add("extra", category=EXIT_CATEGORY)
        self.assertIn("Exit 초과: extra", str(runtime_world_issues()))

    def test_preflight_is_read_only_for_valid_database(self):
        before = self.snapshot()
        validate_managed_exits()
        self.assertEqual(self.snapshot(), before)

    def test_p1_05_p1_07_quarantined_door_does_not_bypass_global_conflicts(self):
        from evennia.objects.objects import DefaultExit

        obj = Door.objects.get(door_id="hq_admin_door").exit_a
        obj.swap_typeclass(DefaultExit, clean_attributes=False, run_start_hooks=None)
        original = (obj.pk, obj.location, obj.destination, obj.typeclass_path, obj.db.door_id,
                    self.char1.profile_snapshot(), self.rooms["hq_concourse"].key)
        for damage in ("duplicate", "tags", "alias", "foreign_endpoint"):
            with self.subTest(damage=damage):
                if damage == "tags":
                    obj.tags.add("dock:남", category=EXIT_CATEGORY)
                    extra = None
                    expected = "태그/위치 충돌"
                else:
                    extra = create_object(DefaultExit if damage == "foreign_endpoint" else Exit,
                                          key="사유 통로", location=self.rooms["hq_concourse"], destination=self.rooms["dock"])
                    if damage in ("duplicate", "foreign_endpoint"):
                        extra.key = "동"
                        extra.tags.add("hq_concourse:동", category=EXIT_CATEGORY)
                        expected = "identity 중복|태그/위치 충돌"
                    else:
                        extra.aliases.add("E")
                        expected = "Exit 명령 충돌"
                self.assert_conflict_preserves_database(expected)
                self.assertEqual((obj.pk, obj.location, obj.destination, obj.typeclass_path, obj.db.door_id,
                                  self.char1.profile_snapshot(), self.rooms["hq_concourse"].key), original)
                if extra:
                    extra.delete()
                else:
                    obj.tags.remove("dock:남", category=EXIT_CATEGORY)

    def test_vertical_alias_collision_and_wrong_managed_type_are_rejected(self):
        from evennia.objects.objects import DefaultExit

        custom = create_object(Exit, key="사유 계단", aliases=["u"],
                               location=self.rooms["hq_stairs_1f"], destination=self.rooms["dock"])
        self.assert_conflict_preserves_database(rf"hq_stairs_1f.*위.*#{custom.id}")
        custom.delete()
        managed = search_tag("hq_stairs_1f:위", category=EXIT_CATEGORY)[0]
        managed.delete()
        wrong = create_object(DefaultExit, key="위", location=self.rooms["hq_stairs_1f"],
                              destination=self.rooms["hq_stairs_2f"])
        wrong.tags.add("hq_stairs_1f:위", category=EXIT_CATEGORY)
        self.assert_conflict_preserves_database("태그/위치 충돌")
