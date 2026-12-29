"""지역별 콘텐츠를 합쳐 기존 world.content import surface를 유지한다."""

from world.content_selection import selected_regions

from . import drop_data, quest_data
from .deep_jungle import ENEMIES as JUNGLE_ENEMIES
from .deep_jungle import ENTRY as JUNGLE_ENTRY
from .deep_jungle import ROOMS as JUNGLE_ROOMS
from .directions import (
    DIRECTION_ALIASES,
    DIRECTION_ORDER,
    DIRECTION_SHORTCUTS,
    DIRECTIONS,
    OPPOSITE_DIRECTIONS,
    ordered_directions,
)
from .doors import DOORS
from .economy import SALVAGE_CREDIT_RATE
from .headquarters import MAP_SHEETS as HEADQUARTERS_SHEETS
from .headquarters import ROOMS as HEADQUARTERS_ROOMS
from .interactables import INTERACTABLES
from .items import EQUIPMENT_ACTIONS, ITEMS, UNEQUIP_ACTIONS, find_id
from .registry import register, spawn_id
from .schema import Region
from .shops import SHOP_CATALOGS
from .starter import ENEMIES as STARTER_ENEMIES
from .starter import ROOMS as STARTER_ROOMS

# 기존 import surface만 유지한다. OPPOSITES의 의미는 방향 alias다.
OPPOSITES = DIRECTION_ALIASES


def declarations(selection):
    """기존 모듈을 제자리에서 읽고 명시한 순서로만 선택한다."""
    available = {
        "headquarters": Region(
            "headquarters", "headquarters",
            {"name": "탐사대 본부", "weather_zone": "island", "recommended_level": (1, 1),
             "entry": "staging_room", "map": {"sheets": HEADQUARTERS_SHEETS}},
            HEADQUARTERS_ROOMS,
        ),
        "outpost": Region(
            "outpost", "starter",
            {"name": "탐사대 전초구역", "weather_zone": "island",
             "recommended_level": (1, 4), "entry": "dock"},
            STARTER_ROOMS, STARTER_ENEMIES, quest_data.OUTPOST, drop_data.OUTPOST,
        ),
        "deep_jungle": Region(
            "deep_jungle", "deep_jungle",
            {"name": "깊은 밀림", "weather_zone": "island",
             "recommended_level": (4, 10), "entry": "jungle_edge", "requires": JUNGLE_ENTRY},
            JUNGLE_ROOMS, JUNGLE_ENEMIES, quest_data.JUNGLE, drop_data.JUNGLE,
            protected_by=("radio_tower", "claimed"),
        ),
    }
    if "probe" in selection:
        from .probe import PROBE

        available["probe"] = PROBE
    if "trial" in selection:
        from .trial import TRIAL

        available["trial"] = TRIAL
    return tuple(available[key] for key in selection)


DECLARATIONS = declarations(selected_regions())
if "trial" in selected_regions():
    from .trial import FACILITIES

    if INTERACTABLES.keys() & FACILITIES.keys():
        raise ValueError("격리 시설 ID 중복")
    INTERACTABLES.update(FACILITIES)

REGISTRY = register(DECLARATIONS, INTERACTABLES, ITEMS, SHOP_CATALOGS, DOORS).require_valid()
REGIONS = REGISTRY.regions
ROOMS = REGISTRY.rooms
ROOM_REGION = REGISTRY.room_region
REGION_ENEMIES = REGISTRY.region_enemies
ENEMIES = REGISTRY.enemies
QUESTS = REGISTRY.quests
LOOT = REGISTRY.loot


def spawn_id_for(zone, enemy_id):
    room = ROOMS[zone]
    if room["enemies"].count(enemy_id) != 1:
        raise ValueError(f"{zone}/{enemy_id}: 기존 단일 배치만 조회할 수 있습니다. REGISTRY.by_room을 사용하세요.")
    return spawn_id(room, zone, enemy_id)


__all__ = [
    "ITEMS",
    "SHOP_CATALOGS",
    "SALVAGE_CREDIT_RATE",
    "OPPOSITES",
    "DIRECTIONS",
    "DIRECTION_ORDER",
    "DIRECTION_SHORTCUTS",
    "DIRECTION_ALIASES",
    "OPPOSITE_DIRECTIONS",
    "ordered_directions",
    "EQUIPMENT_ACTIONS",
    "UNEQUIP_ACTIONS",
    "find_id",
    "ENEMIES",
    "ROOMS",
    "REGIONS",
    "REGION_ENEMIES",
    "ROOM_REGION",
    "spawn_id_for",
]
