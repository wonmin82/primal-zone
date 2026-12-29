"""정적 월드 정의의 참조와 stable ID를 검사한다. DB를 읽지 않는다."""

from collections.abc import Mapping
from math import isfinite
from numbers import Real

from world.attack_phrase_validation import is_attack_verb
from world.content import (
    ENEMIES,
    ITEMS,
    LOOT,
    REGION_ENEMIES,
    REGIONS,
    ROOM_REGION,
    ROOMS,
    SHOP_CATALOGS,
    spawn_id_for,
)
from world.content.directions import OPPOSITE_DIRECTIONS
from world.content.doors import DOORS
from world.content.economy import SALVAGE_CREDIT_RATE
from world.content.environment import EXPOSURES, LIGHT_PROFILES, WEATHER_ZONES, WEATHERS
from world.content.facilities import FACILITIES
from world.content.final_items import BAREHAND_NARRATION
from world.content.headquarters import ROOF_ROOMS
from world.content.interactables import INTERACTABLES
from world.content.validation import headquarters, policies
from world.content.validation.drops import drop_errors, progression_errors
from world.content.validation.quests import quest_errors
from world.item_entities.policy import definition_errors
from world.map_layout import MapDeclarationInvalid
from world.map_metadata import build_catalog, validate_geometry
from world.quests import QUESTS


def positive_number(value):
    return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value) and value > 0


def alias_errors(items):
    from world.targets import normalized

    seen, issues = {}, []
    for identity, definition in items.items():
        for name in (identity, definition["name"], *definition.get("aliases", ())):
            key = normalized(name)
            if key in seen and seen[key] != identity:
                issues.append(f"{identity}: 정규화 이름/alias가 {seen[key]}와 충돌합니다: {name}")
            seen[key] = identity
    return issues


def _attack_narration_errors(identity, narration):
    if not isinstance(narration, Mapping) or set(narration) != {"normal"}:
        return [f"{identity}: 공격 표현에는 normal 후보가 필요합니다."]
    candidates = narration["normal"]
    if not isinstance(candidates, tuple) or not candidates:
        return [f"{identity}: 일반 공격 후보는 비어 있지 않은 tuple이어야 합니다."]
    seen, issues = set(), []
    for index, phrase in enumerate(candidates, 1):
        if (not isinstance(phrase, Mapping) or set(phrase) != {"verb", "strong_verb"}
                or not all(is_attack_verb(verb) for verb in phrase.values())):
            issues.append(f"{identity}: 일반 공격 후보 {index}의 동사 형식 오류")
            continue
        pair = (phrase["verb"], phrase["strong_verb"])
        if pair in seen:
            issues.append(f"{identity}: 일반 공격 후보 {index} 중복")
        seen.add(pair)
    return issues


def item_attack_narration_errors(identity, definition):
    properties = definition.get("equipment_properties")
    if isinstance(properties, Mapping) and properties.get("role") == "weapon":
        return _attack_narration_errors(identity, definition.get("combat_narration"))
    if "combat_narration" in definition:
        return [f"{identity}: 무기만 일반 공격 표현을 선언할 수 있습니다."]
    return []


def recovery_errors(identity, definition, field):
    data = definition.get(field, {})
    if not isinstance(data, dict) or any(
        key not in ("hp_per_minute", "mental_per_minute") or isinstance(value, bool)
        or not isinstance(value, Real) or not isfinite(value) or value < 0
        for key, value in data.items()
    ):
        return [f"{identity}: {field} 회복량은 유한한 0 이상의 수여야 합니다."]
    return []


def headquarters_errors():
    return headquarters.headquarters_errors(ROOMS, REGIONS)


def elevator_errors():
    return headquarters.elevator_errors(ROOMS, REGIONS)


def shop_errors():
    return policies.shop_errors(SHOP_CATALOGS, ITEMS)


def door_errors(interactables):
    return policies.door_errors(DOORS, ROOMS, ITEMS, interactables)


def errors(interactables):
    issues = headquarters_errors() + elevator_errors() + shop_errors() + door_errors(interactables)
    issues.extend(_attack_narration_errors("맨손", BAREHAND_NARRATION))
    from world.final_content import errors as final_errors

    issues.extend(final_errors(include_drops=False))
    issues.extend(drop_errors(ENEMIES, LOOT, ITEMS))
    issues.extend(progression_errors(QUESTS, SHOP_CATALOGS, ITEMS, INTERACTABLES))
    issues.extend(quest_errors(QUESTS, ROOMS, ENEMIES, interactables))
    from world.progression import ATTRIBUTES, SKILLS

    for identity, definition in interactables.items():
        kind = definition.get("typeclass")
        if kind not in ("SkillTrainer", "AttributeTrainer", "TrainingManager"):
            continue
        for field in ("presence", "description", "dialogue"):
            if not isinstance(definition.get(field), str) or not definition[field].strip():
                issues.append(f"{identity}: 성장 교관의 {field}는 비어 있지 않은 문자열이어야 합니다.")
        if kind == "SkillTrainer" and definition.get("skill_id") not in SKILLS:
            issues.append(f"{identity}: 담당 기술이 유효하지 않습니다.")
        if kind == "AttributeTrainer" and definition.get("attribute_id") not in ATTRIBUTES:
            issues.append(f"{identity}: 담당 특성이 유효하지 않습니다.")
    if type(SALVAGE_CREDIT_RATE) is not int or SALVAGE_CREDIT_RATE <= 0:
        issues.append("회수부품 정산율은 양의 정수여야 합니다.")
    for identity, room in (
        ("shared_container", "storage_room"), ("personal_locker", "storage_room"),
        ("instructor", "training_office"),
        ("doctor", "infirmary"), ("infirmary_bed", "recovery_room"),
        ("salvage_officer", "salvage_office"),
        ("supply_shopkeeper", "supply_shop"), ("weapon_shopkeeper", "weapon_shop"),
        ("armor_shopkeeper", "armor_shop"),
    ):
        if interactables.get(identity, {}).get("room") != room:
            issues.append(f"{identity}: 본부 서비스는 {room}에 배치해야 합니다.")
    for identity, definition in FACILITIES.items():
        if not isinstance(identity, str) or not identity.strip() or not isinstance(definition, dict):
            issues.append(f"{identity}: 시설 상태 정의가 유효하지 않습니다.")
        elif type(definition.get("default")) is not bool:
            issues.append(f"{identity}: 시설 기본 상태는 참/거짓이어야 합니다.")
    if len(ENEMIES) != sum(len(enemies) for enemies in REGION_ENEMIES.values()):
        issues.append("Enemy type ID가 지역 사이에서 중복되었습니다.")
    membership = [zone for region in REGIONS.values() for zone in region["rooms"]]
    if len(membership) != len(set(membership)) or set(membership) != set(ROOMS):
        issues.append("모든 Room은 정확히 하나의 Region에 속해야 합니다.")
    if len(ROOMS) != sum(len(region["rooms"]) for region in REGIONS.values()):
        issues.append("Room ID가 중복되었습니다.")
    try:
        validate_geometry(ROOMS, build_catalog(ROOMS, REGIONS, ROOM_REGION))
    except MapDeclarationInvalid as error:
        issues.append(f"MapDeclarationInvalid: {error}")
    for region_id, region in REGIONS.items():
        if region.get("weather_zone") not in WEATHER_ZONES:
            issues.append(f"{region_id}: Weather Zone이 없습니다.")
        if region["entry"] not in region["rooms"]:
            issues.append(f"{region_id}: 진입 Room이 Region에 없습니다.")
    spawns = []
    for zone, room in ROOMS.items():
        issues.extend(recovery_errors(zone, room, "recovery"))
        for light in room.get("facility_lights", []):
            always_on = light.get("always_on") is True
            powered = light.get("power") in FACILITIES
            if not positive_number(light.get("strength")) or not (
                (always_on and "power" not in light) or (powered and "always_on" not in light)
            ):
                issues.append(f"{zone}: 시설 조명 정의가 유효하지 않습니다.")
        for hint in room.get("hints", []):
            if not isinstance(hint, dict):
                issues.append(f"{zone}: 안내는 target/action 또는 text여야 합니다.")
                continue
            if set(hint) == {"text"}:
                if not isinstance(hint["text"], str) or not hint["text"].strip():
                    issues.append(f"{zone}: 일반 안내는 비어 있지 않은 문자열이어야 합니다.")
            elif set(hint) == {"target", "action"}:
                definition = interactables.get(hint["target"], {})
                if definition.get("room") != zone or hint["action"] not in definition.get("actions", ()):
                    issues.append(f"{zone}: 안내 대상의 장소 또는 행동이 유효하지 않습니다.")
            elif set(hint) == {"target", "intent"}:
                from world.dialogue_intents import intents_for

                if not isinstance(hint["target"], str) or not isinstance(hint["intent"], str):
                    issues.append(f"{zone}: 대화 안내의 대상과 Intent는 문자열이어야 합니다.")
                    continue
                definition = interactables.get(hint["target"], {})
                if (definition.get("room") != zone or hint["intent"] not in
                        {item.intent_id for item in intents_for(definition.get("typeclass"))}):
                    issues.append(f"{zone}: 대화 안내 대상의 장소 또는 Intent가 유효하지 않습니다.")
            else:
                issues.append(f"{zone}: 안내는 target/action 또는 text여야 합니다.")
        if room.get("exposure") not in EXPOSURES:
            issues.append(f"{zone}: exposure가 유효하지 않습니다.")
        if room.get("light_profile") not in LIGHT_PROFILES:
            issues.append(f"{zone}: light_profile이 유효하지 않습니다.")
        if set(room.get("spawn_ids", {})) - set(room["enemies"]):
            issues.append(f"{zone}: 사용되지 않는 spawn ID 지정이 있습니다.")
        blocked = room.get("blocked_exits", {})
        if not isinstance(blocked, dict):
            issues.append(f"{zone}: blocked_exits는 방향과 문구의 dict여야 합니다.")
            blocked = {}
        for direction, message in blocked.items():
            if direction not in OPPOSITE_DIRECTIONS:
                issues.append(f"{zone}: 폐쇄 출입구 방향이 유효하지 않습니다.")
            if direction in room["exits"]:
                issues.append(f"{zone}:{direction}: 실제 출구와 폐쇄 출입구가 겹칩니다.")
            if not isinstance(message, str) or not message.strip():
                issues.append(f"{zone}:{direction}: 폐쇄 출입구 문구는 비어 있지 않은 문자열이어야 합니다.")
        for direction, target in room["exits"].items():
            if target not in ROOMS:
                issues.append(f"{zone}:{direction}: 대상 Room이 없습니다.")
            elif direction in OPPOSITE_DIRECTIONS and ROOMS[target]["exits"].get(OPPOSITE_DIRECTIONS[direction]) != zone:
                issues.append(f"{zone}:{direction}: 되돌아오는 출구가 없습니다.")
        for enemy in room["enemies"]:
            if enemy not in ENEMIES:
                issues.append(f"{zone}: {enemy} 정의가 없습니다.")
            spawns.append(spawn_id_for(zone, enemy))
    if len(spawns) != len(set(spawns)):
        issues.append("Enemy spawn ID가 중복되었습니다.")
    for enemy, data in ENEMIES.items():
        if type(data.get("currency")) is not int or data["currency"] <= 0:
            issues.append(f"{enemy}: 시체 보급칩은 양의 정수여야 합니다.")
        if not data.get("presence") or not data.get("distant_presence"):
            issues.append(f"{enemy}: 현재/원거리 존재 묘사가 없습니다.")
    for key, data in ITEMS.items():
        issues.extend(definition_errors(key, data))
        issues.extend(item_attack_narration_errors(key, data))
        issues.extend(recovery_errors(key, data, "recovery_bonus"))
        source = data.get("power_source")
        if source and (not isinstance(source.get("type"), str) or not source["type"].strip() or not positive_number(source.get("capacity_seconds"))):
            issues.append(f"{key}: 전원 정의가 유효하지 않습니다.")
        light = data.get("light_source")
        if light and (not positive_number(light.get("strength")) or type(light.get("range")) is not int or light["range"] < 0 or not isinstance(light.get("power_type"), str) or not light["power_type"].strip()):
            issues.append(f"{key}: 광원 정의가 유효하지 않습니다.")
    issues.extend(alias_errors(ITEMS))
    for zone, room in ROOMS.items():
        access = room.get("access")
        if access is not None and (not isinstance(access, dict) or type(access.get("available")) is not bool
                or ITEMS.get(access.get("credential"), {}).get("item_type") != "credential"):
            issues.append(f"{zone}: 접근 가용성/출입증 정의가 올바르지 않습니다.")
    for identity, data in interactables.items():
        from world.dialogue_intents import intent_errors

        issues.extend(intent_errors(data.get("typeclass")))
        if data.get("room") in ROOF_ROOMS:
            issues.append(f"{identity}: 옥상 검증 Room {data['room']}에는 interactable/NPC를 배치할 수 없습니다.")
        if data["room"] not in ROOMS:
            issues.append(f"{identity}: 대상 Room이 없습니다.")
        if data.get("typeclass") == "Shopkeeper" and data.get("shop_id") not in SHOP_CATALOGS:
            issues.append(f"{identity}: 상점 catalog가 없습니다.")
    for identity, shop_id in (("supply_shopkeeper", "supply"), ("weapon_shopkeeper", "weapon"), ("armor_shopkeeper", "armor"), ("outpost_weapon_shopkeeper", "outpost_weapon"), ("outpost_equipment_shopkeeper", "outpost_equipment")):
        data = interactables.get(identity, {})
        if data.get("shop_id") != shop_id or tuple(data.get("actions", ())) != ("목록", "사", "가치", "팔아"):
            issues.append(f"{identity}: 상점 catalog/행동 정의가 올바르지 않습니다.")
    for identity, action in (("doctor", "회복"), ("infirmary_bed", "휴식")):
        if tuple(interactables.get(identity, {}).get("actions", ())) != (action,):
            issues.append(f"{identity}: 의료 행동 정의가 올바르지 않습니다.")
    if tuple(interactables.get("salvage_officer", {}).get("actions", ())) != ("환율", "교환"):
        issues.append("salvage_officer: 정산 행동 정의가 올바르지 않습니다.")
    for zone, data in WEATHER_ZONES.items():
        if data.get("initial") not in WEATHERS:
            issues.append(f"{zone}: 초기 날씨가 없습니다.")
    for weather, data in WEATHERS.items():
        duration = data.get("duration", ())
        if (
            not isinstance(duration, (tuple, list))
            or len(duration) != 2
            or not all(positive_number(value) for value in duration)
            or duration[0] > duration[1]
        ):
            issues.append(f"{weather}: 날씨 지속 시간이 유효하지 않습니다.")
        transitions = data.get("transitions", {})
        if not transitions or any(
            key not in WEATHERS or not positive_number(weight)
            for key, weight in transitions.items()
        ):
            issues.append(f"{weather}: 날씨 전이 대상/가중치가 유효하지 않습니다.")
        if set(data.get("presence", {})) != EXPOSURES:
            issues.append(f"{weather}: exposure별 환경 문장이 없습니다.")
    return issues
