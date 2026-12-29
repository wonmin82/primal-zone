"""Public investigation paths using two independently registered facilities."""

from copy import deepcopy
from unittest.mock import patch

from evennia import create_object
from server.conf.primal_inputfuncs import pz_action
from world import credential_service, quests, rules
from world.actions.manifest import get_index
from world.actions.presentation import action_controls
from world.content import DECLARATIONS, INTERACTABLES, ITEMS, SHOP_CATALOGS
from world.content.doors import DOORS
from world.content.registry import register
from world.item_entities import api
from world.test_quest_changes import ISSUER, extension

from tests.base import WorldCommandTest
from tests.item_entity_fixture import NativeItemTest


class QuestInspectionTests(NativeItemTest, WorldCommandTest):
    def setUp(self):
        extra = extension()
        data = extra.quests["extra"]
        data["steps"] = (*data["steps"][:2], ("sent", "station", "object", "제출"), *data["steps"][2:])
        data["hints"] = ("수락", "조사", "제출", "처치", "보고", "완료")
        data["investigations"]["checked"].update(hold={"bandage": 1}, give={"sample": 2})
        data["investigations"]["sent"] = {
            "requires": ("checked",), "submit": {"sample": 2}, "give": {"sample_water": 1},
            "repeat": "이미 제출했습니다.",
        }
        data["rewards"] = {"items": {"sample_water": 1}}
        sample_water = dict(ITEMS["water"], max_stack=2, name="검사 물")
        sample = deepcopy(ITEMS["water"])
        sample.update(name="검사 시료", submit_to=("extra", "station"))
        sample["operation_policy"].update(submit=True, consume=False)
        self.enterContext(patch.dict(ITEMS, {"sample": sample, "sample_water": sample_water}))
        self.enterContext(patch.dict(INTERACTABLES, {
            "guide": dict(INTERACTABLES["pathfinder"], room="probe", name="검사 안내원"),
            "marker": dict(INTERACTABLES["maintenance_log"], name="검사 문서", aliases=[]),
            "station": dict(INTERACTABLES["maintenance_log"], name="수집기", aliases=[],
                            typeclass="QuestInspection"),
        }))
        index = register((*DECLARATIONS, extra), INTERACTABLES, ITEMS, SHOP_CATALOGS, DOORS).require_valid()
        self.enterContext(patch.object(quests, "QUESTS", index.quests))
        self.enterContext(patch.object(rules, "REGISTRY", index))
        super().setUp()
        self.rooms = self.world_rooms()
        self.char1.location = self.char2.location = self.rooms["office"]
        self.marker = self.install("marker")
        self.station = self.install("station")
        self.session.protocol_key = "websocket"
        self.connect_character(self.char1)
        self.output = self.enterContext(patch.object(self.char1, "msg"))
        self.char1.change(lambda p: p["quests"]["deep_jungle"].update(claimed=True))

    def install(self, identity):
        row = INTERACTABLES[identity]
        obj = create_object(f"typeclasses.interactables.{row['typeclass']}", key=row["name"],
                            location=self.rooms[row["room"]],
                            attributes=[("selection_definition_id", "interactable:" + identity)])
        obj.tags.add(identity, category="primal_interactable")
        return obj

    def controls(self):
        return [row["action"] for row in action_controls(self.char1, get_index())
                if row["action"]["action_id"] == "world.quest_inspect"]

    def start(self):
        self.char1.change(lambda p: p["quests"]["extra"].update(started=True))

    def read(self):
        self.output.reset_mock()
        self.char1.execute_cmd("검사 문서 조사")
        return " ".join(str(call.args[0]) for call in self.output.call_args_list if call.args)

    def test_t27_command_web_and_repeats_are_personal(self):
        other = self.char2.profile_snapshot()
        before = self.char1.profile_snapshot()
        self.assertEqual(self.controls(), [])
        self.assertIn("진행 중인 임무", self.read())
        self.start()
        self.assertIn("붕대", self.read())
        self.assertEqual(self.controls(), [])
        self.create("bandage")
        marker, = self.controls()
        self.assertEqual(marker["roles"]["provider"][0]["identity"], str(self.marker.pk))
        self.assertIn("검사 시료 2개", self.read())
        self.assertIn("이미 확인했습니다", self.read())
        self.assertEqual(self.char1.profile()["inventory"], {"bandage": 1, "sample": 2})
        station, = self.controls()
        self.assertEqual(station["roles"]["provider"][0]["identity"], str(self.station.pk))
        for request in ("first", "first", "repeat"):
            pz_action(self.session, {**station, "request_id": request})
        after = self.char1.profile_snapshot()
        self.assertEqual(after["inventory"], {"bandage": 1, "sample_water": 1})
        self.assertTrue(after["quests"]["extra"]["sent"])
        self.assertEqual(self.controls(), [])
        for identity in ("radio_tower", "deep_jungle"):
            self.assertEqual(after["quests"][identity], before["quests"][identity])
        self.assertEqual(self.char2.profile_snapshot(), other)

    def water_stacks(self):
        return dict(api.items_in_location("inventory", owner_object=self.char1)
                    .filter(definition_id="sample_water").values_list("pk", "quantity"))

    def test_t27_full_stack_preserves_submission_and_new_grant_on_repeat(self):
        self.start()
        self.create("bandage")
        full = self.create("sample_water", quantity=2)
        self.read()
        self.char1.execute_cmd("수집기 조사")
        after = self.char1.profile_snapshot()
        self.assertTrue(after["quests"]["extra"]["sent"])
        self.assertEqual(after["inventory"], {"bandage": 1, "sample_water": 3})
        stacks = self.water_stacks()
        self.assertEqual(stacks[full.pk], 2)
        self.assertCountEqual(stacks.values(), [2, 1])
        self.char1.execute_cmd("수집기 조사")
        self.assertEqual(self.water_stacks(), stacks)

    def test_t29_full_stack_preserves_reward_on_repeat_report(self):
        self.char1.change(lambda p: p["quests"]["extra"].update(
            started=True, checked=True, sent=True, boss_defeated=True))
        full = self.create("sample_water", quantity=2)
        credential_service.issuer_talk(self.char1, "extra", "report", lambda: ISSUER)
        after = self.char1.profile_snapshot()
        self.assertTrue(after["quests"]["extra"]["claimed"])
        self.assertEqual(after["inventory"], {"sample_water": 3})
        stacks = self.water_stacks()
        self.assertEqual(stacks[full.pk], 2)
        self.assertCountEqual(stacks.values(), [2, 1])
        before = self.atomic_state()
        with self.assertRaises(rules.RuleError):
            credential_service.issuer_talk(self.char1, "extra", "report", lambda: ISSUER)
        self.assertEqual(self.atomic_state(), before)

    def test_t29_report_merges_only_into_compatible_stack_with_room(self):
        self.char1.change(lambda p: p["quests"]["extra"].update(
            started=True, checked=True, sent=True, boss_defeated=True))
        full = self.create("sample_water", quantity=2)
        different = self.create("sample_water", state={"source": "other"})
        partial = self.create("sample_water")
        credential_service.issuer_talk(self.char1, "extra", "report", lambda: ISSUER)
        self.assertEqual(self.water_stacks(), {full.pk: 2, different.pk: 1, partial.pk: 2})

    def test_t27_stale_button_and_command_recheck_the_same_facility(self):
        self.start()
        self.create("bandage")
        marker, = self.controls()

        def blocked(request):
            self.assertEqual(self.controls(), [])
            before = self.char1.profile_snapshot()
            pz_action(self.session, {**marker, "request_id": request})
            self.read()
            self.assertEqual(self.char1.profile_snapshot(), before)
            self.assertFalse(before["quests"]["extra"]["checked"])

        self.char1.location = self.rooms["dock"]
        blocked("away")
        self.marker.location = self.char1.location
        blocked("wrong-room")
        self.marker.location = self.char1.location = self.rooms["office"]
        self.marker.locks.add("call:false()")
        blocked("access")
        self.marker.locks.add("call:all();view:false()")
        blocked("view")
        self.marker.locks.add("view:all()")
        self.marker.db.detectability = "invisible"
        blocked("hidden")
        self.marker.attributes.remove("detectability")
        self.char1.change(lambda p: p.update(combat_target=self.marker.pk))
        blocked("combat")
        self.char1.change(lambda p: p.update(combat_target=None))
        self.char1.change(lambda p: p["quests"]["extra"].update(started=False))
        blocked("unaccepted")
        self.start()
        clone = self.install("marker")
        blocked("duplicate")
        self.marker.delete()
        pz_action(self.session, {**marker, "request_id": "replaced"})
        self.assertFalse(self.char1.profile()["quests"]["extra"]["checked"])
        replacement, = self.controls()
        self.assertEqual(replacement["roles"]["provider"][0]["identity"], str(clone.pk))
        pz_action(self.session, {**replacement, "request_id": "current"})
        self.assertTrue(self.char1.profile()["quests"]["extra"]["checked"])

    def test_t46_failure_after_real_submission_restores_every_item_and_flag(self):
        self.start()
        self.create("bandage")
        self.read()
        action, = self.controls()
        before = self.atomic_state()
        original = self.char1.save_profile
        observed = []

        def fail(profile):
            original(profile)
            observed.append(self.char1.profile_snapshot()["inventory"])
            raise RuntimeError("fail after persistence")

        with patch.object(self.char1, "save_profile", side_effect=fail):
            pz_action(self.session, {**action, "request_id": "rollback"})
        self.assertEqual(observed, [{"bandage": 1, "sample_water": 1}])
        self.assertEqual(self.atomic_state(), before)
        self.char1.execute_cmd("수집기 조사")
        self.assertTrue(self.char1.profile()["quests"]["extra"]["sent"])
        self.assertEqual(self.char1.profile()["inventory"], {"bandage": 1, "sample_water": 1})
