"""격리 복사본에서만 기존 단일 방에 임무와 담당자를 선언한다."""

from dataclasses import replace

from world.actors.catalog import FIXED
from world.actors.schema import ActorSpawn
from world.content.interactables import INTERACTABLES
from world.content.probe_base import PROBE as BASE

guide = replace(FIXED["pathfinder"], id="guide", name="검사 안내원")
INTERACTABLES["guide"] = dict(INTERACTABLES["pathfinder"], room="probe", name=guide.name)
PROBE = replace(
    BASE, actors=(*BASE.actors, guide),
    spawns=(*BASE.spawns, ActorSpawn("probe:guide", "guide", "probe")),
    quests={"probe": {
        "name": "등록 확인", "requires": ("deep_jungle", "claimed"),
        "steps": (("started", "guide", "npc", "에게 수락"), ("claimed", "guide", "npc", "에게 보고")),
        "hints": ("검사 안내원에게 수락", "검사 안내원에게 보고", "등록 확인 완료"),
    }},
)
