"""별도 프로세스의 등록·캐시 격리 검사에만 쓰는 단일 방."""

from dataclasses import replace

from world.actors.hostile_content import HOSTILE_ACTORS
from world.actors.schema import ActorSpawn

from .schema import Link, Region

PROBE = Region(
    "probe", "probe",
    {"name": "등록 검사", "weather_zone": "island", "recommended_level": (1, 1), "entry": "probe",
     "requires": {"quest": "deep_jungle", "flag": "claimed", "message": "밀림 보고가 필요합니다."}},
    {"probe": {"name": "검사실", "desc": "등록을 확인하는 방이다.", "enemies": [],
               "exits": {}, "exposure": "outdoor", "light_profile": "natural"}},
    protected_by=("deep_jungle", "claimed"),
    links=(Link("jungle_edge", "북동", "probe"),),
    actors=(replace(HOSTILE_ACTORS["scavenger"], id="probe_enemy", name="검사룡"),),
    loot={"probe_enemy": {"resource": (1, (("water", 1),)), "special": ()}},
    spawns=(ActorSpawn("probe:scavenger", "scavenger", "probe"),
            ActorSpawn("probe:second", "scavenger", "probe"),
            ActorSpawn("probe:new", "probe_enemy", "probe")),
)
