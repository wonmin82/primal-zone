"""기존 공개 조회의 순서와 중첩 참조를 함께 비교하는 시험용 지문."""

import hashlib
import json
from dataclasses import asdict


def snapshot():
    from world import content
    from world.content.doors import DOORS
    from world.content.loot_v1 import LOOT
    from world.map_metadata import catalog
    from world.quests import QUESTS

    spawns = [(content.spawn_id_for(zone, enemy), zone, enemy)
              for zone, room in content.ROOMS.items() for enemy in room["enemies"]]
    data = {key: getattr(content, key) for key in (
        "REGIONS", "ROOMS", "ROOM_REGION", "REGION_ENEMIES", "ENEMIES", "ITEMS", "SHOP_CATALOGS",
    )}
    data.update(doors=DOORS, quests=QUESTS, drops=LOOT, spawns=spawns,
                sheets={k: asdict(v) for k, v in catalog().sheets.items()},
                exports=content.__all__,
                exits=[(zone, *pair) for zone, room in content.ROOMS.items() for pair in room["exits"].items()])
    return {k: (len(v), hashlib.sha256(json.dumps(v, default=sorted).encode()).hexdigest())
            for k, v in data.items()}
