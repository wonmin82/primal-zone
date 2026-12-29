"""격리 사본에만 포함되는 시험 지역과 등록 목록."""

from dataclasses import replace

from world.actors.catalog import FIXED
from world.actors.hostile_content import HOSTILE_ACTORS
from world.actors.schema import ActorPresentation, ActorSpawn
from world.content.interactables import ACTIONS
from world.content.schema import Link, Region

GUIDE = replace(
    FIXED["pathfinder"], id="trial_guide", name="시험 안내원", aliases=("안내원",),
    presentation=ActorPresentation("돌판의 무늬를 연구하는 탐사자다.", "흙 묻은 탁본을 펼쳐 들고 있다.",
                                   detectability="conspicuous", distant_visible=True),
    profiles={"dialogue": {
        "role": "Pathfinder", "region_alias": "통로",
        "mission": "동쪽 통로의 시험 표식을 조사하고 시험실에서 경비룡을 처치해 주세요.",
        "region": "동쪽으로 난 통로 끝에 시험실이 있습니다. 돌아올 때는 서쪽으로 오세요.",
    }},
)
BASE = HOSTILE_ACTORS["scavenger"]
GUARD = replace(BASE, id="trial_guard", name="경비룡",
                profiles={"combat": dict(BASE.profiles["combat"], combat_mode="public",
                                         boss=True, boss_quest="trial")})
FACILITIES = {
    GUIDE.id: dict(room="trial_entry", name=GUIDE.name, aliases=list(GUIDE.aliases),
                   typeclass="Pathfinder", actions=ACTIONS["Pathfinder"]),
    "trial_marker": dict(room="trial_gallery", name="시험 표식", aliases=["표식"],
                         typeclass="QuestInspection", actions=ACTIONS["QuestInspection"]),
}


def room(name, desc, **options):
    return dict(name=name, desc=desc, enemies=[], exits={}, exposure="outdoor",
                light_profile="natural", **options)


TRIAL = Region(
    "trial", "trial",
    {"name": "시험 유적", "weather_zone": "island", "recommended_level": (4, 10),
     "entry": "trial_entry", "requires": {"quest": "deep_jungle", "flag": "claimed",
                                         "message": "먼저 깊은 밀림 조사 결과를 보고하세요."}},
    {
        "trial_entry": room("시험 입구", "밀림 사이로 갈라진 돌길이 동쪽으로 이어진다.",
                            hints=[{"target": GUIDE.id, "intent": "greeting"}]),
        "trial_gallery": room("시험 통로", "덩굴에 덮인 돌기둥 사이로 짐승의 발자국이 이어진다.",
                              hints=[{"target": "trial_marker", "action": "조사"}]),
        "trial_chamber": room("시험실", "천장이 무너져 내린 석실 한가운데에 햇빛이 쏟아진다.",
                              requires={"quest": "trial", "flag": "inspected", "also": ("started",),
                                        "message": "시험 임무를 수락하고 시험 표식을 조사하세요."}),
    },
    links=(Link("jungle_edge", "북동", "trial_entry"), Link("trial_entry", "동", "trial_gallery"),
           Link("trial_gallery", "동", "trial_chamber")),
    protected_by=("deep_jungle", "claimed"),
    actors=(GUIDE, GUARD),
    spawns=(ActorSpawn("trial_entry:guide", GUIDE.id, "trial_entry"),
            ActorSpawn("trial_gallery:scavenger", "scavenger", "trial_gallery"),
            ActorSpawn("trial_gallery:scavenger_02", "scavenger", "trial_gallery"),
            ActorSpawn("trial_chamber:guard", GUARD.id, "trial_chamber")),
    loot={GUARD.id: {}},
    quests={"trial": {
        "name": "시험 통로 조사", "requires": ("deep_jungle", "claimed"),
        "steps": (("started", GUIDE.id, "npc", "에게 수락"),
                  ("inspected", "trial_marker", "object", " 조사"),
                  ("boss_defeated", GUARD.id, "hostile", " 처치"),
                  ("claimed", GUIDE.id, "npc", "에게 보고")),
        "investigations": {"inspected": {"repeat": "이미 시험 표식을 조사했습니다."}},
        "hints": ("밀림 입구 북동쪽에서 '시험 안내원에게 수락 말'로 임무를 받으세요.",
                  "동쪽 통로에서 '시험 표식 조사'로 문양을 확인하세요.",
                  "시험실에서 경비룡을 처치하세요.", "시험 입구에서 '시험 안내원에게 보고 말'로 보고하세요.",
                  "시험 통로 조사를 마쳤습니다."),
        "rewards": {"items": {"bandage": 1}},
    }},
)
