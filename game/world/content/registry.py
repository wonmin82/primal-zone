"""명시적인 원본만 순서대로 조립한다. 충돌한 항목은 먼저 읽은 원본을 보존한다."""

from .directions import OPPOSITE_DIRECTIONS
from .schema import Link, Region, Registry
from .validation.rooms import room_errors


def spawn_id(room, zone, enemy):
    return room.get("spawn_ids", {}).get(enemy, f"{zone}:{enemy}")


def assemble(declarations, interactables):
    result = Registry()
    links = []
    packages = []

    def reserve(kind, identity, source):
        if not isinstance(identity, str) or not identity.strip() or identity.strip() != identity:
            result.issues.append(f"{source}: {kind} ID 오류 {identity!r}")
            return False
        if (kind, identity) in result.sources:
            result.issues.append(f"{source}: {kind} {identity} 중복 ({result.sources[kind, identity]})")
            return False
        result.sources[kind, identity] = source
        return True

    for position, region in enumerate(declarations):
        if not isinstance(region, Region) or not isinstance(region.source, str) or not region.source.strip():
            result.issues.append(f"regions[{position}]: 지역 원본 형식 오류, 하위 검사 생략")
            continue
        source = f"{region.source}[{region.id}]"
        if not reserve("region", region.id, source):
            continue
        if not isinstance(region.metadata, dict) or not isinstance(region.rooms, dict):
            result.issues.append(f"{source}: 지역 또는 방 목록 형식 오류, 소속 검사 생략")
            continue
        expected = region.protected_by
        if expected is not None and (not isinstance(expected, tuple) or len(expected) != 2
                                     or not all(isinstance(part, str) and part.strip() for part in expected)):
            result.issues.append(f"{source}.protected_by: 임무·플래그 쌍이 필요합니다. 보호 검사 생략")
        packages.append((source, region))
        metadata = dict(region.metadata, rooms=tuple(region.rooms))
        if "map" in metadata:
            metadata["map"] = metadata.pop("map")  # 기존 공개 순서는 rooms 다음 map이다.
        result.regions[region.id] = metadata
        for kind, rows, index in (
            ("room", region.rooms, result.rooms), ("enemy", region.enemies, result.enemies),
            ("quest", region.quests, result.quests), ("loot", region.loot, result.loot),
        ):
            if not isinstance(rows, dict):
                result.issues.append(f"{source}: {kind} 목록 형식 오류, 참조 검사 생략")
                continue
            for identity, row in rows.items():
                path = f"{source}.{kind}[{identity}]"
                if not reserve(kind, identity, path):
                    continue
                if not isinstance(row, dict):
                    result.issues.append(f"{path}: 사전 필요, 참조 검사 생략")
                    continue
                index[identity] = row
                if kind == "room":
                    result.room_region[identity] = region.id
                elif kind == "enemy":
                    result.region_enemies.setdefault(region.id, {})[identity] = row
        if not isinstance(region.links, (list, tuple)):
            result.issues.append(f"{source}: 연결 목록 형식 오류, 왕복 검사 생략")
            continue
        for i, link in enumerate(region.links):
            links.append((f"{source}.links[{i}]", link))

    for path, link in links:
        if not isinstance(link, Link) or not all(isinstance(x, str) for x in (
            link.origin, link.destination, link.direction
        )) or link.direction not in OPPOSITE_DIRECTIONS or link.origin == link.destination:
            result.issues.append(f"{path}: 왕복 연결 형식 오류")
            continue
        a, b = link.origin, link.destination
        ends = ((a, link.direction, b), (b, OPPOSITE_DIRECTIONS[link.direction], a))
        conflicts = []
        for zone, direction, target in ends:
            exits = result.rooms.get(zone, {}).get("exits")
            if not isinstance(exits, dict):
                conflicts.append(f"{zone}: 방 또는 출구 누락")
            elif direction in exits:
                owner = result.sources.get(("exit", f"{zone}:{direction}"), result.sources["room", zone])
                conflicts.append(f"{owner}.{direction}: 출구 소유 중복")
        if conflicts:
            result.issues.append(f"{path}: {', '.join(conflicts)}, 양쪽 연결 생략")
            continue
        for zone, direction, target in ends:
            room = result.rooms[zone]
            result.rooms[zone] = dict(room, exits={**room["exits"], direction: target})
            result.sources["exit", f"{zone}:{direction}"] = path

    from .placements import collect

    result.issues.extend(room_errors(result))
    collect(result, packages, interactables, reserve, spawn_id)
    return result


def register(declarations, interactables, items, shops, doors):
    """전체 구성을 검증한다. 검사 도중 다른 원본의 독립 오류도 계속 수집한다."""
    from .facilities import FACILITIES
    from .validation import acquisition, selection
    from .validation.drops import drop_errors, progression_errors
    from .validation.headquarters import elevator_errors, headquarters_errors
    from .validation.policies import door_errors, shop_errors
    from .validation.quests import quest_errors
    from .validation.references import (
        alias_errors,
        facility_errors,
        item_field_errors,
        room_reference_errors,
        service_errors,
    )

    index = assemble(declarations, interactables)
    issues = index.issues
    issues.extend(headquarters_errors(index.rooms, index.regions))
    issues.extend(elevator_errors(index.rooms, index.regions))
    issues.extend(item_field_errors(items))
    issues.extend(alias_errors(items))
    issues.extend(facility_errors(FACILITIES, registration=True))
    issues.extend(service_errors(interactables, index.rooms, shops))
    issues.extend(room_reference_errors(index.rooms, interactables, items, FACILITIES))
    issues.extend(acquisition.errors(items, shops, index.loot, index.quests))
    issues.extend(shop_errors(shops, items))
    issues.extend(door_errors(doors, index.rooms, items, interactables))
    issues.extend(quest_errors(index.quests, index.rooms, index.enemies, interactables,
                               registry=index, fixed=index.fixed, items=items))
    issues.extend(drop_errors(index.enemies, index.loot, items))
    issues.extend(progression_errors(index.quests, shops, items, interactables))
    issues.extend(selection.errors(index, interactables, items, doors))
    if issues:
        # Preserve independent map diagnostics before invalid registration aborts import.
        try:
            from world.map_metadata import build_catalog

            build_catalog(index.rooms, index.regions, index.room_region)
        except ValueError as exc:
            issues.append(f"지도: {exc}")
        except (ImportError, KeyError, TypeError, AttributeError):
            issues.append("지도: 선행 등록 오류로 참조 검사 생략")
    return index
