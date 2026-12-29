"""Idempotent zone creation; never clears characters or player progress."""

from evennia import create_object, search_tag
from evennia.typeclasses.tags import Tag

from world.actors.content import ACTOR_SPAWNS, NPC_LINKS
from world.content import DIRECTION_ALIASES, DIRECTION_SHORTCUTS, ROOMS
from world.multiplayer import world_change

CATEGORY = "primal_zone_room"
EXIT_CATEGORY = "primal_zone_exit"


def get_room(zone_id):
    return next(iter(search_tag(zone_id, category=CATEGORY)), None)


def build_world():
    from world.actors.spawn import (
        audit_registered_spawns,
        check_existing_fixed_spawns,
        legacy_spawn_issues,
    )
    from world.actors.validation import ActorDefinitionError
    from world.doors import install_doors
    from world.item_runtime import initialize_fresh, maintenance
    from world.map_metadata import catalog, validate_geometry

    # 실제 객체를 만들기 전에 같은 등록 결과로 지도를 확정한다.
    validate_geometry(ROOMS, catalog())
    with world_change():
        issues = legacy_spawn_issues()
        if issues:
            raise ActorDefinitionError("\n".join(issues))
        check_existing_fixed_spawns()
        quarantined = validate_managed_exits()
        if not maintenance.get():
            initialize_fresh()
        rooms = _build_world(quarantined)
        install_doors()
        issues = audit_registered_spawns()
        if issues:
            raise ActorDefinitionError("\n".join(issues))
        return rooms


def runtime_world_issues(*, installing=False):
    """READY 월드의 방·Actor·Door 관계를 읽기만 한다."""
    from django.conf import settings
    from evennia.objects.models import ObjectDB
    from typeclasses.interactables import INTERACTABLES

    from world.actors.spawn import audit_registered_spawns
    from world.content.doors import DOORS
    from world.doors import installation_errors, logger, proven_installed_endpoint

    issues = audit_registered_spawns()
    default_home = int(settings.DEFAULT_HOME.lstrip("#"))
    rooms = ObjectDB.objects.filter(db_tags__db_category=CATEGORY).distinct()
    rooms_by_id = {}
    for room in rooms:
        tags = room.tags.get(category=CATEGORY, return_list=True)
        identity = room.db.zone_id
        if installing and (room.db_location_id is not None or room.db_home_id != default_home):
            issues.append(f"Room 초기 위치 불일치: {identity} {room.db_location_id}/{room.db_home_id}")
        if (identity not in ROOMS or tags != [identity] or identity in rooms_by_id
                or not room.is_typeclass("typeclasses.zone_rooms.ZoneRoom", exact=True)):
            issues.append(f"Room 정체성 불일치: #{room.pk}")
        else:
            rooms_by_id[identity] = room.pk
    issues.extend(f"Room 누락: {identity}" for identity in sorted(ROOMS.keys() - rooms_by_id.keys()))
    if installing:
        for actor in ObjectDB.objects.filter(db_tags__db_category="primal_actor_spawn").distinct():
            spawn = ACTOR_SPAWNS.get(actor.db.spawn_id)
            if (not spawn or not actor.is_typeclass("typeclasses.actors.Actor", exact=True)
                    or actor.db_location_id != rooms_by_id.get(spawn.room_id)
                    or actor.db_home_id != actor.db_location_id):
                issues.append(f"Actor 초기 배치 불일치: #{actor.pk}")
    door_endpoints = {f"{room}:{direction}" for definition in DOORS.values()
                      for room, direction, _ in definition["endpoints"]}
    exits = ObjectDB.objects.filter(db_tags__db_category=EXIT_CATEGORY).distinct()
    exits_by_id = {}
    for obj in exits:
        for identity in obj.tags.get(category=EXIT_CATEGORY, return_list=True):
            exits_by_id.setdefault(identity, []).append(obj)
    expected = {f"{room}:{direction}" for room, data in ROOMS.items() for direction in data["exits"]}
    for key in sorted(exits_by_id.keys() - expected):
        for obj in exits_by_id[key]:
            if installing or not any(proven_installed_endpoint(obj, endpoint) for endpoint in door_endpoints):
                issues.append(f"Exit 초과: {key} (#{obj.pk})")
    for room, definition in ROOMS.items():
        for direction, destination in definition["exits"].items():
            identity = f"{room}:{direction}"
            matches = exits_by_id.get(identity, ())
            if identity in door_endpoints and not installing:
                if len(matches) > 1:
                    issues.append(f"Exit 정체성 중복: {identity}")
                continue
            if len(matches) != 1:
                issues.append(f"Exit 정체성 누락 또는 중복: {identity}")
                continue
            obj = matches[0]
            if (obj.tags.get(category=EXIT_CATEGORY, return_list=True) != [identity]
                    or not obj.is_typeclass("typeclasses.exits.Exit", exact=True) or obj.key != direction
                    or (installing and obj.db_home_id != default_home)
                    or obj.db_location_id != rooms_by_id.get(room)
                    or obj.db_destination_id != rooms_by_id.get(destination)):
                issues.append(f"Exit 관계 불일치: {identity}")
    facilities = ObjectDB.objects.filter(db_tags__db_category="primal_interactable").distinct()
    facilities_by_id = {}
    for obj in facilities:
        for identity in obj.tags.get(category="primal_interactable", return_list=True):
            facilities_by_id.setdefault(identity, []).append(obj)
    expected = INTERACTABLES.keys() - NPC_LINKS.keys()
    issues.extend(f"시설 초과: {key}" for key in sorted(facilities_by_id.keys() - expected))
    for identity, definition in INTERACTABLES.items():
        if identity in NPC_LINKS:
            continue
        matches = facilities_by_id.get(identity, ())
        if len(matches) != 1:
            issues.append(f"시설 정체성 누락 또는 중복: {identity}")
            continue
        obj = matches[0]
        if (obj.tags.get(category="primal_interactable", return_list=True) != [identity]
                or not obj.is_typeclass(f"typeclasses.interactables.{definition['typeclass']}", exact=True)
                or (installing and obj.db_home_id != default_home)
                or obj.db_location_id != rooms_by_id.get(definition["room"])):
            issues.append(f"시설 관계 불일치: {identity}")
    for identity in DOORS:
        door_issues = installation_errors(identity)
        if not door_issues:
            continue
        if installing:
            issues.extend(f"Door {identity}: {issue}" for issue in door_issues)
        else:
            logger.error("Door %s 국소 격리: %s", identity, door_issues)
    return issues


def validate_managed_exits():
    """변경 전에 소유권·명령 충돌을 검사한다. 이름만 같은 Exit를 편입하지 않는다."""
    from evennia.objects.models import ObjectDB
    from evennia.objects.objects import DefaultExit

    from world.content.headquarters import RETIRED_ROOMS
    from world.content.headquarters import ROOMS as HQ_ROOMS
    from world.doors import installation_errors, logger, proven_installed_endpoint

    rooms = {zone: get_room(zone) for zone in ROOMS}
    expected = {f"{zone}:{direction}" for zone, data in ROOMS.items() for direction in data["exits"]}
    cleanup_zones = set(RETIRED_ROOMS) | set(HQ_ROOMS)
    identities = {}
    removed = set()
    quarantined = set()
    for obj in ObjectDB.objects.filter(db_tags__db_category=EXIT_CATEGORY).distinct():
        tags = obj.tags.get(category=EXIT_CATEGORY, return_list=True)
        identity = tags[0] if len(tags) == 1 else None
        zone, _, direction = (identity or "").partition(":")
        origin = rooms.get(zone) if zone in ROOMS else next(iter(search_tag(zone, category=CATEGORY)), None)
        if len(tags) != 1 or not isinstance(obj, DefaultExit):
            raise ValueError(f"관리 Exit 태그/위치 충돌: tags={tags}, Exit #{obj.id}, Room={obj.location}, 목적지={obj.destination}")
        if (not obj.is_typeclass("typeclasses.exits.Exit", exact=True)
                or (zone in ROOMS or zone in RETIRED_ROOMS) and (obj.location != origin or obj.key != direction)):
            owner = proven_installed_endpoint(obj, identity)
            if not owner:
                raise ValueError(f"관리 Exit 태그/위치 충돌: tags={tags}, Exit #{obj.id}, Room={obj.location}, 목적지={obj.destination}")
            quarantined.add(obj.pk)
            logger.error("Door %s 원본 endpoint #%s 국소 격리: %s", owner, obj.pk, installation_errors(owner))
        if identity in identities:
            raise ValueError(f"관리 Exit identity 중복: {identity}, Exit #{identities[identity].id}/#{obj.id}, 목적지={obj.destination}")
        identities[identity] = obj
        if identity not in expected and (zone in cleanup_zones or direction in ROOMS.get(zone, {}).get("blocked_exits", {})):
            removed.add(obj.id)
    for zone, data in ROOMS.items():
        room = rooms[zone]
        if room is None:
            continue
        for direction in (*data["exits"], *data.get("blocked_exits", {})):
            names = {direction.casefold(), DIRECTION_ALIASES.get(direction, direction).casefold()}
            names.update(shortcut for shortcut, target in DIRECTION_SHORTCUTS.items() if target == direction)
            managed = identities.get(f"{zone}:{direction}")
            for obj in room.exits:
                if obj.id in removed or obj == managed:
                    continue
                if names & {name.strip().casefold() for name in (obj.key, *obj.aliases.all())}:
                    raise ValueError(f"Exit 명령 충돌: Room {zone}, 방향 {direction}, Exit #{obj.id}, 기존 목적지={obj.destination}")
    return quarantined


def _build_world(quarantined_exits=()):
    rooms = {}
    for zone_id, data in ROOMS.items():
        room = get_room(zone_id)
        if not room:
            room = create_object("typeclasses.zone_rooms.ZoneRoom", key=data["name"])
            room.tags.add(zone_id, category=CATEGORY)
        room.key = data["name"]
        room.db.zone_id = zone_id
        room.db.desc = data["desc"]
        rooms[zone_id] = room
    from world.actors.spawn import ensure_registered_spawns

    ensure_registered_spawns(rooms)
    # 폐지 복도는 archive로 남겨 FK·방문 기록을 보존한다. 일반 콘텐츠는 대체 공간으로 옮긴다.
    from world.content.headquarters import RETIRED_ROOMS
    from world.content.headquarters import ROOMS as HQ_ROOMS

    for zone, destination in RETIRED_ROOMS.items():
        for retired in search_tag(zone, category=CATEGORY):
            for obj in list(retired.contents):
                if not obj.destination and obj.pk not in quarantined_exits:
                    obj.location = rooms[destination]
            retired.db.retired_to = destination
            retired.tags.remove(zone, category=CATEGORY)
            retired.tags.add(zone, category="primal_retired_room")
        if not search_tag(zone, category=CATEGORY):
            Tag.objects.filter(db_key=zone, db_category=CATEGORY).delete()
    # 정의에서 폐지된 본부 관리 출구만 정리한다. 사용자 생성 출구·객체는 보존한다.
    managed_zones = set(RETIRED_ROOMS) | set(HQ_ROOMS)
    expected_exits = {f"{zone}:{direction}" for zone, data in ROOMS.items() for direction in data["exits"]}
    for tag in list(Tag.objects.filter(db_category=EXIT_CATEGORY)):
        if tag.db_key.split(":", 1)[0] in managed_zones and tag.db_key not in expected_exits:
            for existing in search_tag(tag.db_key, category=EXIT_CATEGORY):
                existing.delete()
            tag.delete()
    for zone_id, data in ROOMS.items():
        room = rooms[zone_id]
        # 명시적으로 폐쇄된 방향의 기존 관리 출구만 제거한다. 일반 stale 객체는 보존한다.
        for direction in data.get("blocked_exits", {}):
            for existing in search_tag(f"{zone_id}:{direction}", category=EXIT_CATEGORY):
                existing.delete()
        for direction, target in data["exits"].items():
            from world.doors import preserved_endpoint
            if preserved_endpoint(zone_id, direction):
                # 운영 설치 증거가 있는 endpoint는 기존 PK/목적지를 절대 재작성하지 않는다.
                continue
            identity = f"{zone_id}:{direction}"
            existing = next(iter(search_tag(identity, category=EXIT_CATEGORY)), None)
            if not existing:
                existing = create_object(
                    "typeclasses.exits.Exit",
                    key=direction,
                    aliases=[DIRECTION_ALIASES[direction]] if direction in DIRECTION_ALIASES else [],
                    location=room,
                    destination=rooms[target],
                )
            existing.tags.add(identity, category=EXIT_CATEGORY)
            existing.key = direction
            existing.location = room
            existing.destination = rooms[target]
            existing.aliases.clear()
            if direction in DIRECTION_ALIASES:
                existing.aliases.add(DIRECTION_ALIASES[direction])
    from typeclasses.interactables import INTERACTABLES

    for identity, data in INTERACTABLES.items():
        if identity in NPC_LINKS:
            continue
        obj = next(iter(search_tag(identity, category="primal_interactable")), None)
        if not obj:
            obj = create_object(
                f"typeclasses.interactables.{data['typeclass']}",
                key=data["name"],
                aliases=data["aliases"],
                location=rooms[data["room"]],
                attributes=[("selection_definition_id", "interactable:" + identity)],
            )
            obj.tags.add(identity, category="primal_interactable")
        else:
            obj.key = data["name"]
            obj.location = rooms[data["room"]]
            obj.aliases.clear()
            obj.aliases.add(data["aliases"])
        expected_type = f"typeclasses.interactables.{data['typeclass']}"
        if obj.typeclass_path != expected_type:
            obj.swap_typeclass(expected_type, clean_attributes=False, run_start_hooks="at_object_creation")
        for field in ("shop_id", "skill_id", "attribute_id", "presence", "description", "dialogue"):
            if field in data:
                obj.attributes.add(field, data[field])
    return rooms


def stale_definitions():
    """정의에서 사라진 관리 객체를 보고만 한다. 플레이 중인 객체는 지우지 않는다."""
    from typeclasses.interactables import INTERACTABLES

    expected = {
        CATEGORY: set(ROOMS),
        EXIT_CATEGORY: {f"{zone}:{direction}" for zone, data in ROOMS.items() for direction in data["exits"]},
        "primal_actor_spawn": set(ACTOR_SPAWNS),
        "primal_interactable": set(INTERACTABLES) - NPC_LINKS.keys(),
    }
    result = []
    for category, identities in expected.items():
        for tag in Tag.objects.filter(db_category=category):
            if tag.db_key not in identities:
                result.append((category, tag.db_key))
    return sorted(result)
