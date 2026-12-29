"""An independent registration and native dialogue path with distinct definition and spawn IDs."""

from dataclasses import replace
from unittest.mock import Mock, patch

from server.conf.primal_inputfuncs import pz_dialogue
from world import npc_dialogue as dialogue
from world import presentation, quests, room_hints, rules
from world.actors import content, spawn
from world.bootstrap import CATEGORY
from world.content import DECLARATIONS, INTERACTABLES, ITEMS, SHOP_CATALOGS
from world.content.doors import DOORS
from world.content.registry import register
from world.dialogue_actions import invoke
from world.observation import context_for
from world.test_quest_changes import extension

from tests.item_entity_fixture import NativeItemTest


class QuestDialogueTests(NativeItemTest):
    def setUp(self):
        extra = extension()
        guide, guard = extra.actors
        guide = replace(guide, profiles={"dialogue": {
            "role": "Pathfinder", "mission": "기록을 찾아주세요.",
            "region": "검사실 안을 살펴보세요.", "region_alias": "검사실",
        }})
        self.enterContext(patch.dict(INTERACTABLES, {
            "guide": dict(INTERACTABLES["pathfinder"], room="probe", name=guide.name),
            "marker": dict(INTERACTABLES["maintenance_log"], room="probe", name="검사 표식"),
        }))
        self.extra = replace(extra, actors=(guide, guard), rooms={"probe": dict(
            extra.rooms["probe"], hints=[{"target": "guide", "intent": "accept"}])})
        index = self.register().require_valid()
        self.enterContext(patch.object(quests, "QUESTS", index.quests))
        self.enterContext(patch.object(rules, "REGISTRY", index))
        self.enterContext(patch.object(spawn, "REGISTRY", index))
        self.enterContext(patch.object(content, "ACTORS", index.actors))
        self.enterContext(patch.object(content, "ACTOR_SPAWNS", index.spawns))
        self.enterContext(patch.object(room_hints, "NPC_LINKS", index.npc_links))
        self.enterContext(patch.object(room_hints, "ROOMS", index.rooms))
        self.enterContext(patch("world.content.ENEMIES", index.enemies))
        super().setUp()
        self.room1.db.zone_id = "probe"
        self.room1.tags.add("probe", category=CATEGORY)
        self.guide = spawn.create_actor("guide", self.room1, spawn_id="probe:guide")
        for player in (self.char1, self.char2):
            self.connect_character(player)
            player.location = self.room1
            player.msg = Mock()
            player.change(lambda p: p["quests"]["deep_jungle"].update(claimed=True))

    def register(self):
        return register((*DECLARATIONS, self.extra), INTERACTABLES, ITEMS, SHOP_CATALOGS, DOORS)

    def say(self, body):
        self.char1.msg.reset_mock()
        invoke(self.char1, self.session, message=f"검사 안내원에게 {body}")
        return self.messages(self.char1)

    def messages(self, player):
        return "\n".join(str(call.args[0]) for call in player.msg.call_args_list if call.args)

    def token(self, word):
        return next(segment["dialogue_selection"] for call in self.char1.msg.call_args_list if call.args
                    for segment in getattr(call.args[0], "segments", ()) if segment["text"] == f"〈{word}〉")

    def test_unavailable_credential_hint_is_invalid(self):
        with patch.dict(ITEMS, {k: v for k, v in ITEMS.items() if k != "test_pistol"}, clear=True):
            for topic in ("credential", "reissue"):
                self.extra.rooms["probe"]["hints"][0]["intent"] = topic
                self.assertIn("미지원 임무 화제", str(self.register().issues))

    def test_registered_guide_personal_acceptance_and_report_without_pass(self):
        before = self.char2.profile_snapshot()
        self.assertNotIn("검사 안내원", presentation.quest(before))
        self.assertEqual(room_hints.render(context_for(self.char1)), "'검사 안내원에게 수락")
        self.assertIn("검사실 안", self.say("검사실"))
        self.assertIn("기록을 찾아주세요", self.say("의뢰"))
        accept = self.token("수락")
        pz_dialogue(self.session, accept)
        self.assertEqual(room_hints.render(context_for(self.char1)), "")
        self.assertIn("검사 안내원", presentation.quest(self.char1.profile_snapshot()))
        self.assertNotIn("출입증", dialogue.discovery(self.guide, self.char1))
        declared = dialogue.declared_intents(self.guide)
        for topic in ("credential", "reissue"):
            self.assertFalse(any(topic in item.next_topics or topic == item.intent_id for item in declared))
        self.char1.change(lambda p: p["quests"]["extra"].update(boss_defeated=True))
        with self.assertRaises(rules.RuleError):
            self.say("보고하겠습니다")
        self.char1.change(lambda p: p["quests"]["extra"].update(checked=True))
        self.char2.msg.reset_mock()
        self.say("목표")
        report = self.token("보고")
        self.char1.msg.reset_mock()
        prior = self.char1.profile_snapshot()
        with patch("world.credential_service.has_credential", side_effect=AssertionError):
            pz_dialogue(self.session, report)
            after = self.char1.profile_snapshot()
            self.assertTrue(after["quests"]["extra"]["claimed"])
            self.assertEqual(after["inventory"], {"bandage": 1})
            self.assertEqual((after["xp"], after["credits"]), (prior["xp"], prior["credits"]))
            reply = self.messages(self.char1)
            self.assertIn("받은 보상: 붕대 1개", reply)
            for absent in ("출입증", "재발급", "경험치", "보급칩", "붕대 3개"):
                self.assertNotIn(absent, reply)
            self.assertNotIn("붕대", self.messages(self.char2))
            self.assertIn("탐사를 마쳤습니다", self.messages(self.char2))
            self.assertNotIn("출입증", self.say("그다음은요"))
            self.assertNotIn("재발급", self.say("화제 안내"))
        self.assertEqual(self.char2.profile_snapshot(), before)
