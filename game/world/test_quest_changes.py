"""Pure decisions against an isolated, registered extension."""

from copy import deepcopy
from dataclasses import replace
from random import Random
from unittest import TestCase
from unittest.mock import patch

from world import quests, rules
from world.actors.schema import ActorSpawn
from world.content import DECLARATIONS, INTERACTABLES, ITEMS, LOOT, REGISTRY, SHOP_CATALOGS
from world.content.doors import DOORS
from world.content.item_mapping import BOSS_REWARDS
from world.content.probe import PROBE
from world.content.registry import register
from world.item_entities.policy import definition_allows
from world.loot_rules import roll_loot
from world.rules import QuestChange, QuestTarget

TOWER, JUNGLE = "radio_tower", "deep_jungle"
COMMANDER = QuestTarget("commander", "dock", "commander")
GUIDE = QuestTarget("pathfinder", "jungle_edge", "pathfinder")
ALPHA = QuestTarget("alpha", "ridge", "ridge:alpha")
APEX = QuestTarget("jungle_apex", "jungle_nest", "jungle_nest:jungle_apex")
ISSUER = QuestTarget("guide", "probe", "probe:guide")
BOSS = QuestTarget("guard", "probe", "probe:guard")
MARKER = QuestTarget("marker", "probe")


def extension():
    guide = replace(REGISTRY.actors["pathfinder"], id="guide", name="검사 안내원")
    alpha = REGISTRY.actors["alpha"]
    guard = replace(alpha, id="guard", name="검사룡",
                    profiles={"combat": dict(alpha.profiles["combat"], boss_quest="extra")})
    return replace(PROBE, actors=(guide, guard), loot={"guard": {"trophy": "fang"}},
                   spawns=(ActorSpawn("probe:guide", "guide", "probe"),
                           ActorSpawn("probe:guard", "guard", "probe")),
                   quests={"extra": {
                       "name": "검사", "requires": (JUNGLE, "claimed"),
                       "steps": (("started", "guide", "npc", "수락"),
                                 ("checked", "marker", "object", "조사"),
                                 ("boss_defeated", "guard", "hostile", "처치"),
                                 ("claimed", "guide", "npc", "보고")),
                       "investigations": {"checked": {"repeat": "이미 확인했습니다."}},
                       "hints": ("검사 수락", "조사", "처치", "보고", "완료"),
                       "rewards": {"items": {"bandage": 1}},
                   }})


class Decisions(TestCase):
    def setUp(self):
        self.profile = rules.new_profile()

    def decide(self, identity, action, target, **options):
        before = deepcopy(self.profile)
        result = rules.quest_change(self.profile, identity, action, target, **options)
        self.assertEqual(self.profile, before)
        if not result.allowed:
            self.assertEqual(result, QuestChange(result.reason))
        return result

    def apply(self, identity, action, target, **options):
        result = self.decide(identity, action, target, **options)
        self.assertTrue(result.allowed, result.reason)
        if result.flag:
            self.profile["quests"][identity][result.flag] = True
        if result.discovery:
            self.profile["discoveries"][result.discovery] = True
        bag = self.profile["inventory"]
        for key, count in result.submit:
            bag[key] -= count
        for key, count in result.give:
            bag[key] = bag.get(key, 0) + count
        return result

    def tower(self):
        cache = QuestTarget("supply_cache", "wreck")
        generator = QuestTarget("generator", "generator")
        self.profile["inventory"]["generator_repair_part"] = 1
        supply = self.apply(TOWER, "inspect", cache)
        self.assertEqual(dict(supply.give), {"bandage": 2, "expedition_tag": 1, "generator_repair_part": 2})
        self.assertFalse(self.decide(TOWER, "inspect", cache).allowed)
        self.apply(TOWER, "inspect", QuestTarget("maintenance_log", "office"))
        self.assertFalse(self.decide(TOWER, "inspect", generator).allowed)
        self.assertFalse(self.decide(TOWER, "kill", ALPHA, eligible=True).allowed)
        self.apply(TOWER, "accept", COMMANDER)
        self.assertFalse(self.profile["quests"][TOWER]["boss_defeated"])
        self.apply(TOWER, "kill", ALPHA, eligible=True)
        self.assertFalse(self.decide(TOWER, "report", COMMANDER).allowed)
        repair = self.apply(TOWER, "inspect", generator, powered=True)
        self.assertEqual(repair, QuestChange(flag="generator_fixed", xp=50,
                                             submit=(("generator_repair_part", 3),)))
        self.assertEqual(self.decide(TOWER, "inspect", generator), QuestChange(restore_power=True))
        self.assertFalse(self.decide(TOWER, "inspect", generator, powered=True).allowed)
        self.assertFalse(self.decide(TOWER, "accept", COMMANDER).allowed)
        reward = self.apply(TOWER, "report", COMMANDER)
        self.assertEqual(reward, QuestChange(flag="claimed", xp=100, credits=100, give=(("bandage", 3),),
                                             equipment=BOSS_REWARDS[TOWER], credential="outpost_supply_pass"))
        self.assertFalse(self.decide(TOWER, "report", COMMANDER).allowed)

    def test_t32_history_and_visibility(self):
        self.assertEqual(len(self.profile["quests"]), 2)
        self.assertEqual(quests.progress(self.profile, JUNGLE).status, "locked")
        self.tower()
        state = self.profile["quests"][JUNGLE]
        state["boss_defeated"] = True
        before = deepcopy(self.profile)
        self.assertIn("밀림 입구", quests.guidance(self.profile))
        self.assertFalse(quests.progress(self.profile, JUNGLE).listed)
        self.assertEqual(before, self.profile)
        self.apply(JUNGLE, "accept", GUIDE)
        self.assertEqual(quests.progress(self.profile, JUNGLE).status, "reportable")
        self.assertIn("보고", quests.guidance(self.profile))
        reward = self.apply(JUNGLE, "report", GUIDE)
        self.assertEqual(reward, QuestChange(flag="claimed", xp=120, credits=120, give=(("bandage", 3),),
                                             equipment=BOSS_REWARDS[JUNGLE], credential="special_supply_pass"))
        view = quests.progress(self.profile, JUNGLE)
        self.assertEqual((view.status, view.step, view.listed), ("completed", None, True))
        self.assertEqual(quests.guidance(self.profile), view.hint)
        self.assertFalse(state["gate_open"] or state["watch_marked"] or state["road_marked"])

        water = QuestTarget("water_marker", "jungle_road")
        self.apply(JUNGLE, "inspect", water)
        self.apply(JUNGLE, "inspect", QuestTarget("watch_marker", "jungle_watch"))
        self.assertEqual(self.profile["inventory"].pop("jungle_cell"), 1)
        signal = QuestTarget("signal_device", "jungle_grove")
        self.assertFalse(self.decide(JUNGLE, "inspect", signal).allowed)
        self.assertEqual(quests.progress(self.profile, JUNGLE), view)
        self.apply(JUNGLE, "inspect", water)
        self.assertFalse(self.decide(JUNGLE, "inspect", water).allowed)
        self.apply(JUNGLE, "inspect", signal)
        self.assertEqual(self.profile["inventory"]["jungle_cell"], 0)
        self.assertTrue(state["gate_open"])
        self.assertFalse(self.decide(JUNGLE, "inspect", water).allowed)
        self.assertFalse(self.decide(JUNGLE, "report", GUIDE).allowed)
        self.assertEqual(quests.progress(self.profile, JUNGLE), view)

    def jungle(self, water_first):
        self.assertFalse(quests.progress(self.profile, JUNGLE).listed)
        self.assertFalse(self.decide(JUNGLE, "kill", APEX, eligible=True).allowed)
        self.apply(JUNGLE, "accept", GUIDE)
        watch = QuestTarget("watch_marker", "jungle_watch")
        water = QuestTarget("water_marker", "jungle_road")
        signal = QuestTarget("signal_device", "jungle_grove")
        self.assertFalse(self.decide(JUNGLE, "inspect", signal).allowed)
        self.apply(JUNGLE, "inspect", water if water_first else watch)
        hint = quests.guidance(self.profile)
        self.assertIn("관측" if water_first else "수위", hint)
        self.assertNotIn("수위" if water_first else "관측", hint)
        self.apply(JUNGLE, "inspect", watch if water_first else water)
        if water_first:
            self.assertEqual(self.profile["inventory"].pop("jungle_cell"), 1)
            self.assertIn("다시", quests.guidance(self.profile))
            self.assertFalse(self.decide(JUNGLE, "inspect", signal).allowed)
            self.apply(JUNGLE, "inspect", water)
        self.assertFalse(self.decide(JUNGLE, "inspect", water).allowed)
        self.assertIn("신호 장치", quests.guidance(self.profile))
        self.apply(JUNGLE, "inspect", signal)
        self.assertEqual(self.profile["inventory"]["jungle_cell"], 0)
        self.assertFalse(self.decide(JUNGLE, "inspect", water).allowed)
        self.assertFalse(self.decide(JUNGLE, "inspect", signal).allowed)
        self.apply(JUNGLE, "kill", APEX, eligible=True)
        self.apply(JUNGLE, "report", GUIDE)

    def test_t32_recovery(self):
        self.tower()
        self.jungle(True)

    def register(self):
        return register((*DECLARATIONS, self.extra), INTERACTABLES, ITEMS, SHOP_CATALOGS, DOORS)

    def prepare(self):
        self.extra = extension()
        self.data = self.extra.quests["extra"]
        self.enterContext(patch.dict(INTERACTABLES, {
            "guide": dict(INTERACTABLES["pathfinder"], room="probe", name="검사 안내원"),
            "marker": dict(INTERACTABLES["maintenance_log"], room="probe", name="검사 표식"),
        }))
        index = self.register().require_valid()
        self.enterContext(patch.object(rules, "REGISTRY", index))
        self.enterContext(patch.object(quests, "QUESTS", index.quests))
        self.profile = rules.new_profile()

    def test_t07_followup_and_target_checks(self):
        self.prepare()
        self.assertEqual(len(self.profile["quests"]), 3)
        self.assertFalse(self.decide("extra", "accept", ISSUER).allowed)
        self.tower()
        self.jungle(False)
        self.assertEqual(quests.guidance(self.profile), "검사 수락")
        self.assertFalse(quests.progress(self.profile, "extra").listed)
        for target in (GUIDE, replace(ISSUER, room="dock"), replace(ISSUER, spawn="guide")):
            self.assertFalse(self.decide("extra", "accept", target).allowed)
        self.assertFalse(self.decide("extra", "inspect", MARKER).allowed)
        self.apply("extra", "accept", ISSUER)
        self.assertFalse(self.decide("extra", "kill", BOSS, eligible=True).allowed)
        self.assertFalse(self.decide("extra", "inspect", replace(MARKER, room="dock")).allowed)
        self.apply("extra", "inspect", MARKER)
        self.assertFalse(self.decide("extra", "kill", BOSS).allowed)
        for target in (APEX, replace(BOSS, definition="alpha"), replace(BOSS, spawn="guard"),
                       replace(BOSS, room="dock")):
            self.assertFalse(self.decide("extra", "kill", target, eligible=True).allowed)
        self.apply("extra", "kill", BOSS, eligible=True)
        self.assertFalse(self.decide("extra", "kill", BOSS, eligible=True).allowed)
        self.assertFalse(self.decide("extra", "report", GUIDE).allowed)
        self.assertEqual(self.apply("extra", "report", ISSUER),
                         QuestChange(flag="claimed", give=(("bandage", 1),)))
        self.assertFalse(self.decide("extra", "report", ISSUER).allowed)

    def test_effects_and_independent_consumer_authority(self):
        self.prepare()
        self.profile["quests"][JUNGLE]["claimed"] = True
        self.apply("extra", "accept", ISSUER)
        token = deepcopy(ITEMS["water"])
        token.update(name="시험 교환권", aliases=[])
        token["operation_policy"]["submit"] = True
        self.enterContext(patch.dict(ITEMS, {"token": token}))
        effect = self.data["investigations"]["checked"]
        effect.update(hold={"bandage": 3}, submit={"token": 1}, give={"water": 2})
        bag = self.profile["inventory"]
        bag["token"] = 1
        for consumer in (None, ("extra", "other"), ("other", "marker")):
            token["submit_to"] = consumer
            self.assertIn("submit/token", str(self.register().issues))
            self.assertFalse(self.decide("extra", "inspect", MARKER).allowed)
        token["submit_to"] = ("extra", "marker")
        token["operation_policy"]["submit"] = False
        self.assertIn("submit/token", str(self.register().issues))
        self.assertFalse(self.decide("extra", "inspect", MARKER).allowed)
        token["operation_policy"]["submit"] = True
        self.register().require_valid()
        bag["token"] = 0
        self.assertFalse(self.decide("extra", "inspect", MARKER).allowed)
        bag["token"] = 1
        self.apply("extra", "inspect", MARKER)
        self.assertEqual((bag["token"], bag["bandage"], bag["water"]), (0, 3, 2))
        self.assertEqual(self.decide("extra", "inspect", MARKER).reason, effect["repeat"])

    def test_reward_combinations_and_forced_incomplete_report(self):
        self.prepare()
        self.profile["quests"][JUNGLE]["claimed"] = True
        self.profile["quests"]["extra"].update(started=True, boss_defeated=True)
        self.assertFalse(self.decide("extra", "report", ISSUER).allowed)
        self.apply("extra", "inspect", MARKER)
        self.enterContext(patch.dict(ITEMS, {
            "permit": dict(ITEMS["special_supply_pass"], name="시험 출입증", aliases=[], credential_properties={"quest": "extra"}),
            "medal": dict(ITEMS[BOSS_REWARDS[TOWER]], name="시험 훈장", aliases=[], tier=None),
        }))
        parts = {"xp": 5, "credits": 7, "items": {"water": 2}, "equipment": "medal", "credential": "permit"}
        for mask in range(32):
            rewards = {key: val for i, (key, val) in enumerate(parts.items()) if mask & (1 << i)}
            self.data["rewards"] = rewards
            ITEMS["medal"]["tier"] = 2 if mask & 8 else None
            self.register().require_valid()
            expected = QuestChange(flag="claimed", xp=5 if mask & 1 else 0, credits=7 if mask & 2 else 0,
                                   give=(("water", 2),) if mask & 4 else (),
                                   equipment="medal" if mask & 8 else None,
                                   credential="permit" if mask & 16 else None)
            self.assertEqual(self.decide("extra", "report", ISSUER), expected)
            self.assertEqual(self.decide("extra", "report", ISSUER, owned={"medal", "permit"}),
                             replace(expected, equipment=None, credential=None))
        del self.data["rewards"]
        self.assertEqual(self.apply("extra", "report", ISSUER), QuestChange(flag="claimed"))
        self.assertFalse(self.decide("extra", "report", ISSUER).allowed)
        self.assertEqual(BOSS_REWARDS, {TOWER: "ridge_predator_mark", JUNGLE: "predator_scale_charm"})

    def test_t36_independent_diagnostics(self):
        self.prepare()
        self.data["investigations"]["checked"].update(
            requires=("missing",), repeat="", script=True, give={"generator_repair_part": 3},
            submit={"jungle_cell": 1}, hold={"water": False})
        self.data.update(hints=("누락",), requires=(JUNGLE,), rewards={
            "xp": -1, "credits": True, "items": {"bad": 1, "water": 0, "jungle_cell": 1},
            "credential": "special_supply_pass", "equipment": "bandage", "other": True,
        })
        self.data["steps"] = self.data["steps"][1:]
        self.extra = replace(self.extra, spawns=(self.extra.spawns[0],))
        issues = self.register().issues
        self.assertEqual(issues, self.register().issues)
        for part in ("checked/requires", "재조사", "script", "give/generator_repair_part",
                     "submit/jungle_cell", "hold/water", "extra/hints", "extra/requires", "첫 started",
                     "rewards/xp", "rewards/credits", "items/bad", "items/water", "items/jungle_cell",
                     "rewards/credential", "rewards/equipment", "rewards/other", "보스 guard 배치"):
            self.assertIn(part, str(issues))
        with self.assertRaises(ValueError):
            self.register().require_valid()

    def test_t28_region_alias_uses_input_normalization_and_reserves_hidden_topics(self):
        from world.dialogue_intents import quest_intents, recognize

        self.prepare()
        guide, guard = self.extra.actors

        def register_alias(alias):
            dialogue = {"role": "Pathfinder", "region_alias": alias}
            actor = replace(guide, profiles={"dialogue": dialogue})
            self.extra = replace(self.extra, actors=(actor, guard))
            return self.register()

        for alias in (" 보고 ", "수락 ", "  ", "", "진행   상황", " 임무", " 의뢰 ",
                      "수락하겠습니다 ", "화제\t안내", "출입증", " 재발급 ", "재발급해주세요",
                      "임무에 대해 알려주세요"):
            with self.subTest(alias=alias):
                self.assertTrue(register_alias(alias).issues)
        for alias in ("검사실", "  Test   구역 "):
            index = register_alias(alias).require_valid()
            topics = quest_intents(index.actors["guide"].profiles["dialogue"], "extra", None)
            matched = recognize(topics, alias.strip().lower())
            self.assertEqual(matched.intent_id, "region")
            self.assertFalse(matched.mutates_state)
            self.assertEqual(recognize(topics, alias + " 알려주세요").intent_id, "region")
            for hidden in ("출입증", "재발급"):
                self.assertIsNone(recognize(topics, hidden))

    def test_t28_issuer_lines_use_only_declared_keywords(self):
        self.prepare()
        guide, guard = self.extra.actors
        for field in ("mission", "region"):
            for word in ("출입증", "재발급", "미등록후속", "수락"):
                with self.subTest(field=field, word=word):
                    dialogue = {"role": "Pathfinder", field: f"〈{word}〉을 확인하세요."}
                    actor = replace(guide, profiles={"dialogue": dialogue})
                    self.extra = replace(self.extra, actors=(actor, guard))
                    issues = self.register().issues
                    if word == "수락":
                        self.assertEqual(issues, [])
                    else:
                        self.assertIn(f"guide/{field}", str(issues))
                        self.assertIn(word, str(issues))

    def test_t28_region_checks_only_the_effective_description(self):
        self.prepare()
        guide, guard = self.extra.actors
        for word in ("재발급", "출입증", "미등록후속", "진행"):
            with self.subTest(word=word):
                presentation = replace(guide.presentation, description=f"〈{word}〉을 확인하세요.")
                dialogue = {"role": "Pathfinder"}
                actor = replace(guide, presentation=presentation, profiles={"dialogue": dialogue})
                self.extra = replace(self.extra, actors=(actor, guard))
                issues = self.register().issues
                if word == "진행":
                    self.assertEqual(issues, [])
                else:
                    self.assertTrue(any("guide/presentation/description" in issue and word in issue
                                        for issue in issues), issues)
                explicit = replace(actor, profiles={"dialogue": dict(dialogue, region="〈지역〉 안내")})
                self.extra = replace(self.extra, actors=(explicit, guard))
                self.register().require_valid()

    def test_t28_greeting_and_progress_validate_embedded_topics(self):
        self.prepare()
        self.data["name"] = "〈임무〉"
        self.data["hints"] = ("〈수락〉", "조사", "처치", "〈보고〉", "완료")
        self.register().require_valid()
        self.data["name"] = "〈미등록후속〉"
        self.data["hints"] = ("수락", "〈출입증〉", "처치", "보고", "〈재발급〉을 요청하세요.")
        issues = self.register().issues
        for path, word in (("name", "미등록후속"), ("hints/1", "출입증"), ("hints/4", "재발급")):
            self.assertTrue(any(f"quests/extra/{path}:" in issue and word in issue for issue in issues), issues)

    def test_t28_mission_role_without_assignment_only_offers_greeting(self):
        self.prepare()
        guest = replace(self.extra.actors[0], id="guest", name="방문 안내원")
        self.enterContext(patch.dict(INTERACTABLES, {
            "guest": dict(INTERACTABLES["guide"], name=guest.name),
        }))
        hint = {"target": "guest", "intent": "greeting"}
        self.extra = replace(self.extra, actors=(*self.extra.actors, guest),
                             spawns=(*self.extra.spawns, ActorSpawn("probe:guest", "guest", "probe")),
                             rooms={"probe": dict(self.extra.rooms["probe"], hints=[hint])})
        self.register().require_valid()
        for topic in ("accept", "mission", "report", "reissue"):
            hint["intent"] = topic
            self.assertIn(f"guest의 미지원 임무 화제 {topic}", str(self.register().issues))

    def test_existing_facilities_cannot_be_replaced_by_investigations(self):
        self.prepare()
        for key in ("hq_admin_key_cabinet", "emergency_light_cache", "jungle_cache"):
            with self.subTest(key=key):
                steps = self.data["steps"]
                self.data["steps"] = (steps[0], ("checked", key, "object", "조사"), *steps[2:])
                self.assertIn("전용 대상", str(self.register().issues))

    def test_t36_investigation_facility_requires_exactly_one_step(self):
        self.prepare()
        station = dict(INTERACTABLES["marker"], typeclass="QuestInspection", name="검사 장치")
        self.enterContext(patch.dict(INTERACTABLES, {"station": station}))
        self.assertIn("station: 임무 조사 단계 연결 누락", str(self.register().issues))
        steps = self.data["steps"]
        self.data["steps"] = (*steps[:2], ("sent", "station", "object", "제출"), *steps[2:])
        self.data["hints"] = ("수락", "조사", "제출", "처치", "보고", "완료")
        self.data["investigations"]["sent"] = {"repeat": "이미 제출했습니다."}
        self.register().require_valid()
        self.data["steps"] = (steps[0], ("checked", "station", "object", "조사"), *self.data["steps"][2:])
        self.assertIn("station 중복 연결", str(self.register().issues))

    def test_t36_kill_hint_cannot_precede_required_investigation(self):
        self.prepare()
        for key in ("steps", "hints"):
            rows = list(self.data[key])
            rows[1], rows[2] = rows[2], rows[1]
            self.data[key] = rows
        self.assertIn("처치 전에 조사", str(self.register().issues))

    def test_t36_only_grants_count_as_sources(self):
        self.prepare()
        sample = deepcopy(ITEMS["water"])
        sample.update(name="시험 시료", aliases=[], tier=1, submit_to=("extra", "marker"))
        sample["operation_policy"]["submit"] = True
        self.enterContext(patch.dict(ITEMS, {"sample": sample}))
        effect = self.data["investigations"]["checked"]
        effect.update(hold={"sample": 1}, submit={"sample": 1})
        self.assertIn("sample: 획득 경로", str(self.register().issues))
        effect["give"] = {"sample": 1}
        self.assertIn("동시 지급", str(self.register().issues))
        del effect["submit"], effect["hold"]
        self.register().require_valid()

    def two_investigations(self):
        self.prepare()
        steps = list(self.data["steps"])
        steps.insert(2, ("second", "station", "object", "조사"))
        self.data.update(steps=steps, hints=("수락", "표식", "장치", "처치", "보고", "완료"))
        INTERACTABLES["station"] = dict(INTERACTABLES["marker"], name="조사 장치")
        station = QuestTarget("station", "probe")
        effect = {"repeat": "완료", "requires": ("checked",)}
        self.data["investigations"]["second"] = effect
        self.register().require_valid()
        self.profile = rules.new_profile()
        self.profile["quests"][TOWER]["claimed"] = True
        self.profile["quests"][JUNGLE]["claimed"] = True
        self.apply("extra", "accept", ISSUER)
        return station, effect

    def test_independent_actions_and_explicit_prerequisites(self):
        station, effect = self.two_investigations()
        self.assertFalse(self.decide("extra", "inspect", station).allowed)
        del effect["requires"]
        self.register().require_valid()
        self.apply("extra", "inspect", station)
        self.assertFalse(self.decide("extra", "kill", BOSS, eligible=True).allowed)
        self.apply("extra", "inspect", MARKER)
        self.apply("extra", "kill", BOSS, eligible=True)
        self.apply("extra", "report", ISSUER)

    def test_guidance_prefers_available_investigations_and_preserves_supply_hint(self):
        station, effect = self.two_investigations()
        self.data["hints"] = ("수락", "우물에서 물을 구해 표식 조사", "장치 조사", "처치", "보고", "완료")
        self.data["investigations"]["checked"]["hold"] = {"water": 1}
        effect["give"] = {"water": 1}
        self.register().require_valid()
        self.assertFalse(self.decide("extra", "inspect", MARKER).allowed)
        self.assertFalse(self.decide("extra", "inspect", station).allowed)
        self.assertIn("우물", quests.guidance(self.profile))
        del effect["requires"]
        self.register().require_valid()
        before = deepcopy(self.profile)
        self.assertEqual(quests.guidance(self.profile), "장치 조사")
        self.assertEqual(quests.progress(self.profile, "extra").step, 2)
        self.assertEqual(before, self.profile)
        self.apply("extra", "inspect", station)
        self.assertEqual(quests.progress(self.profile, "extra").step, 1)
        self.apply("extra", "inspect", MARKER)
        self.assertEqual(self.profile["inventory"]["water"], 1)
        self.assertEqual(quests.guidance(self.profile), "처치")

    def test_legacy_registration_preserves_unlock_and_payouts(self):
        for identity, field, value in (
            (JUNGLE, "requires", None), (JUNGLE, "requires", (TOWER, "started")),
            (TOWER, "requires", (JUNGLE, "started")),
            (JUNGLE, "credential", None), (TOWER, "credential", None),
            (JUNGLE, "xp", 0), (TOWER, "credits", 0), (TOWER, "items", {"water": 3}),
            (JUNGLE, "equipment", None), (TOWER, "equipment", "predator_scale_charm"),
        ):
            with self.subTest(identity=identity, field=field):
                regions = deepcopy(DECLARATIONS)
                quest = regions[1 if identity == TOWER else 2].quests[identity]
                row = quest if field == "requires" else quest["rewards"]
                if value is None:
                    del row[field]
                else:
                    row[field] = value
                issues = register(regions, INTERACTABLES, ITEMS, SHOP_CATALOGS, DOORS).issues
                self.assertIn(f"quests/{identity}/", str(issues))

    def test_t36_valid_rolls(self):
        rng = Random(140)
        seen = set()
        for enemy, table in LOOT.items():
            for _ in range(100):
                for drop in roll_loot(enemy, rng):
                    item = drop["id"]
                    self.assertTrue(definition_allows(ITEMS[item], "loot"))
                    low, high = table.get("quantities", {}).get(item, (1, 1))
                    self.assertTrue(low <= drop["quantity"] <= high)
                    if "acquisition" in drop:
                        mag, lo, hi = table["firearms"][item]
                        actual = drop["acquisition"]
                        self.assertEqual(mag, actual["magazine_definition"])
                        self.assertTrue(lo <= actual["rounds"] <= hi)
                        seen.add(item)
        self.assertTrue(seen)
