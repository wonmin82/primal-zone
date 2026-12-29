"""최종 배치와 같은 방에 공존 가능한 B-1 기본 이름을 검사한다."""

from collections.abc import Mapping

from world.item_entities.policy import definition_allows
from world.selection_numbers import keys

from ..economy import CURRENCY
from .acquisition import _possible_drops


def _ground_item(identity, items, issues):
    item = items.get(identity) if isinstance(identity, str) else None
    if not isinstance(item, Mapping):
        return None
    if not isinstance(item.get("name"), str) or not keys.normalized(item["name"]):
        issues.append(f"ITEMS[{identity}].name: 바닥 선택 이름 오류")
        return None
    return keys.ground_source(keys.asset_name({"kind": "item", "id": identity}, items, CURRENCY))


def errors(index, interactables, items, doors):
    """방의 바닥 실물만 비교한다. 내부 품목은 ground:·corpse_loot: 범위다."""
    issues = []
    owners = {}
    # Direct drops can coexist with any room target, independently of local enemies.
    currency = keys.asset_name({"kind": "currency"}, items, CURRENCY)
    direct = {keys.normalized(currency): (*keys.ground_source(currency), "economy.CURRENCY")}
    for identity, row in items.items():
        if definition_allows(row, "drop") and (key := _ground_item(identity, items, issues)):
            direct[keys.normalized(key[1])] = (*key, f"ITEMS[{identity}]")

    def add(room, key, source):
        if not key or not isinstance(room, str) or room not in index.rooms:
            return
        group, name = key
        scope = keys.room_scope(room)
        normalized = keys.normalized(name) if isinstance(name, str) else ""
        if not normalized:
            issues.append(f"{source}: {scope} {group} 선택 이름 오류 {name!r}")
            return
        owner, original, path = owners.setdefault(
            (scope, normalized), direct.get(normalized, (group, name, source))
        )
        if owner != group:
            issues.append(f"{scope} 선택 이름 충돌 {normalized!r}: "
                          f"{path} {owner} {original!r} / {source} {group} {name!r}")

    for identity, row in interactables.items():
        if identity not in index.npc_links and isinstance(row, Mapping):
            add(row.get("room"), keys.facility(f"interactable:{identity}", row.get("name")),
                f"interactables.INTERACTABLES[{identity}]")

    for identity, door in doors.items():
        ends = door.get("endpoints") if isinstance(door, Mapping) else None
        if isinstance(ends, (tuple, list)):
            for i, end in enumerate(ends):
                if isinstance(end, (tuple, list)) and len(end) == 3:
                    add(end[0], keys.DOOR, f"DOORS[{identity}].endpoints[{i}]")

    for identity, spawn in index.spawns.items():
        actor = index.actors.get(spawn.actor_id)
        if actor is None:
            continue
        source = index.sources["spawn", identity]
        add(spawn.room_id, keys.actor(actor.id, actor.name), source)
        if spawn.actor_id in index.enemies:
            add(spawn.room_id, keys.CORPSE, source)
            loot = index.loot.get(spawn.actor_id)
            if isinstance(loot, Mapping):
                for item in _possible_drops(loot):
                    key = _ground_item(item, items, issues)
                    add(spawn.room_id, key, f"{source} LOOT[{spawn.actor_id}].{item}")

    return issues
