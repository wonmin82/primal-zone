"""저장 ID, 배치, 실제 이동 명령과 양방향 참조 검사."""

from ..directions import DIRECTION_ALIASES, DIRECTION_SHORTCUTS, OPPOSITE_DIRECTIONS
from ..environment import EXPOSURES, LIGHT_PROFILES, WEATHER_ZONES
from ..headquarters import ELEVATOR_ROOM, HQ_LANDINGS, RETIRED_ROOMS


def special_exits():
    for label, landing, stairs in HQ_LANDINGS:
        yield landing, "계단", stairs
        yield stairs, "나가기", landing
        yield landing, "승강기", ELEVATOR_ROOM
        yield ELEVATOR_ROOM, label, landing


def room_errors(index, reserve, spawn_id):
    special = set(special_exits())
    for identity, region in index.regions.items():
        if not isinstance(region.get("name"), str) or not region["name"].strip():
            yield f"{index.sources['region', identity]}: 지역 이름 누락"
        if not isinstance(region.get("weather_zone"), str) or region["weather_zone"] not in WEATHER_ZONES:
            yield f"{index.sources['region', identity]}: 날씨 구역 오류"
        if not isinstance(region.get("entry"), str) or index.room_region.get(region["entry"]) != identity:
            yield f"{index.sources['region', identity]}: 진입 Room 소속 오류"
    for zone, room in index.rooms.items():
        path = index.sources["room", zone]
        if zone in RETIRED_ROOMS or ":" in zone:
            yield f"{path}: 폐지 또는 구분자 포함 Room ID"
        for key in ("name", "desc"):
            if not isinstance(room.get(key), str) or not room[key].strip():
                yield f"{path}: {key} 문구 누락"
        for field, choices in (("exposure", EXPOSURES), ("light_profile", LIGHT_PROFILES)):
            if not isinstance(room.get(field), str) or room[field] not in choices:
                yield f"{path}: {field} 오류"
        enemies = room.get("enemies")
        overrides = room.get("spawn_ids", {})
        if not isinstance(enemies, (list, tuple)) or not isinstance(overrides, dict):
            yield f"{path}: 배치 형식 오류, Spawn 검사 생략"
        else:
            if any(key not in enemies for key in overrides):
                yield f"{path}: 사용되지 않는 Spawn ID"
            if room.get("safe") and enemies:
                yield f"{path}: 안전 지역 적 배치"
            for i, enemy in enumerate(enemies):
                location = f"{path}.enemies[{i}]"
                if not isinstance(enemy, str) or enemy not in index.enemies:
                    yield f"{location}: 미등록 적 {enemy!r}, 배치 참조 검사 생략"
                    continue
                reserve("spawn", spawn_id(room, zone, enemy), location)
        commands = {}
        for field in ("exits", "blocked_exits"):
            entries = room.get(field, {} if field == "blocked_exits" else None)
            if not isinstance(entries, dict):
                yield f"{path}.{field}: 사전 필요, 방향 검사 생략"
                continue
            for direction, value in entries.items():
                origin = f"{path}.{field}[{direction}]"
                if field == "exits":
                    origin = index.sources.get(("exit", f"{zone}:{direction}"), origin)
                if not isinstance(direction, str) or not isinstance(value, str) or not value.strip():
                    yield f"{origin}: 방향 또는 대상·문구 오류"
                    continue
                if direction not in OPPOSITE_DIRECTIONS and (
                    field != "exits" or (zone, direction, value) not in special
                ):
                    yield f"{origin}: 정식 방향 또는 지정 특수 출구 필요"
                names = [direction, DIRECTION_ALIASES.get(direction, direction)]
                names.extend(k for k, d in DIRECTION_SHORTCUTS.items() if d == direction)
                for name in dict.fromkeys(n.strip().casefold() for n in names):
                    previous = commands.setdefault(name, origin)
                    if previous != origin:
                        yield f"{origin}: 명령 {name} 충돌 ({previous})"
                if field == "exits":
                    if value not in index.rooms:
                        yield f"{origin}: 대상 Room {value} 누락, 역방향 검사 생략"
                    elif direction in OPPOSITE_DIRECTIONS:
                        reverse = index.rooms[value].get("exits")
                        if not isinstance(reverse, dict) or reverse.get(OPPOSITE_DIRECTIONS[direction]) != zone:
                            yield f"{origin}: {value} 역방향 누락"
