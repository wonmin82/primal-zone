"""시설 배치·안내·조명·출입증의 형태를 참조 해석보다 먼저 확인한다."""

from collections.abc import Mapping
from math import isfinite
from numbers import Real

from world.dialogue_intents import intent_errors, intents_for
from world.firearms import STANDARD_MAGAZINES
from world.progression import ATTRIBUTES, SKILLS

from ..headquarters import ROOF_ROOMS
from ..interactables import ACTIONS
from .policies import REQUIRED_SHOPS


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _rows(zone, room, field, issues):
    rows = room.get(field, ())
    if not isinstance(rows, (tuple, list)):
        issues.append(f"{zone}.{field}: 목록이 아니므로 하위 검사 생략")
        return
    for i, row in enumerate(rows):
        path = f"{zone}.{field}[{i}]"
        if not isinstance(row, Mapping):
            issues.append(f"{path}: 사전이 아니므로 참조 검사 생략")
            continue
        yield path, row


def room_reference_errors(rooms, interactables, items, facilities):
    issues = []
    for zone, room in rooms.items():
        for path, light in _rows(zone, room, "facility_lights", issues):
            strength, power = light.get("strength"), light.get("power")
            always_on = light.get("always_on") is True and "power" not in light
            powered = _text(power) and power in facilities and "always_on" not in light
            if not isinstance(strength, Real) or isinstance(strength, bool) or not isfinite(strength) or strength <= 0:
                issues.append(f"{path}.strength: 시설 조명 세기는 양의 유한수여야 합니다.")
            if not (always_on or powered):
                issues.append(f"{path}.power: 시설 조명은 상시 조명 또는 등록된 전원 중 하나가 필요합니다.")
        for path, hint in _rows(zone, room, "hints", issues):
            if set(hint) == {"text"}:
                if not _text(hint["text"]):
                    issues.append(f"{path}.text: 일반 안내 문구 누락")
                continue
            field = "intent" if "intent" in hint else "action"
            label = "대화 안내" if field == "intent" else "행동 안내"
            if set(hint) != {"target", field} or not all(map(_text, hint.values())):
                issues.append(f"{path}.target/{field}: {label} 문자열 쌍 오류로 참조 검사 생략")
                continue
            target = interactables.get(hint["target"])
            if not isinstance(target, Mapping) or target.get("room") != zone:
                issues.append(f"{path}: {label} 대상 {hint['target']} 배치 불일치로 행동 검사 생략")
                continue
            options = target.get("actions")
            if field == "intent":
                role = target.get("typeclass")
                options = tuple(item.intent_id for item in intents_for(role)) if _text(role) else ()
            if not isinstance(options, (list, tuple)) or hint[field] not in options:
                issues.append(f"{path}.{field}: {label} 대상이 {hint[field]}을 지원하지 않습니다.")
        access = room.get("access")
        if "access" in room:
            if not isinstance(access, Mapping):
                issues.append(f"{zone}.access: 사전이 아니므로 출입증 검사 생략")
                continue
            if type(access.get("available")) is not bool:
                issues.append(f"{zone}.access.available: 참/거짓 필요")
            credential = access.get("credential")
            if not _text(credential):
                issues.append(f"{zone}.access.credential: 문자열이 아니므로 출입증 검사 생략")
            else:
                item = items.get(credential)
                if not isinstance(item, Mapping) or item.get("item_type") != "credential":
                    issues.append(f"{zone}.access.credential: 출입증 {credential} 정의 오류")
    return issues


def service_errors(interactables, rooms, shops):
    issues = []
    valid = {}
    for identity, row in interactables.items():
        path = f"interactables/{identity}"
        if not isinstance(row, Mapping):
            issues.append(f"{path}: 시설 형식 오류, 배치 검사 생략")
            continue
        if not _text(row.get("name")):
            issues.append(f"{path}.name: 필수 이름 누락 또는 형식 오류")
        if "aliases" not in row:
            issues.append(f"{path}.aliases: 필수 별칭 목록 누락")
        else:
            issues.extend(_alias_shape(path, row["aliases"]))
        valid[identity] = row
        zone = row.get("room")
        if not _text(zone) or zone not in rooms:
            issues.append(f"{path}: 대상 Room이 없습니다.")
        elif zone in ROOF_ROOMS:
            issues.append(f"{path}: 옥상 검증 Room {zone}에는 interactable/NPC를 배치할 수 없습니다.")
        kind = row.get("typeclass")
        if not _text(kind):
            issues.append(f"{path}.typeclass: 역할 누락으로 대화 검사 생략")
            continue
        if kind not in ACTIONS:
            issues.append(f"{path}.typeclass: 미등록 시설 역할 {kind}, 행동·대화 검사 생략")
            continue
        issues.extend(intent_errors(kind))
        if kind == "Shopkeeper" and (not _text(row.get("shop_id")) or row["shop_id"] not in shops):
            issues.append(f"{path}: 상점 catalog가 없습니다.")
        if kind in ("SkillTrainer", "AttributeTrainer", "TrainingManager"):
            for field in ("presence", "description", "dialogue"):
                if not _text(row.get(field)):
                    issues.append(f"{path}: 성장 교관의 {field} 문구 누락")
            if kind == "SkillTrainer" and (not _text(row.get("skill_id")) or row["skill_id"] not in SKILLS):
                issues.append(f"{path}: 담당 기술이 유효하지 않습니다.")
            if kind == "AttributeTrainer" and (
                not _text(row.get("attribute_id")) or row["attribute_id"] not in ATTRIBUTES
            ):
                issues.append(f"{path}: 담당 특성이 유효하지 않습니다.")
    for identity, room in (
        ("shared_container", "storage_room"), ("personal_locker", "storage_room"),
        ("instructor", "training_office"), ("doctor", "infirmary"), ("infirmary_bed", "recovery_room"),
        ("salvage_officer", "salvage_office"), ("supply_shopkeeper", "supply_shop"),
        ("weapon_shopkeeper", "weapon_shop"), ("armor_shopkeeper", "armor_shop"),
        ("outpost_equipment_shopkeeper", "outpost_equipment"), ("outpost_weapon_shopkeeper", "outpost_weapon"),
    ):
        if valid.get(identity, {}).get("room") != room:
            issues.append(f"{identity}: 본부 서비스는 {room}에 배치해야 합니다.")
    for shop in REQUIRED_SHOPS:
        identity = shop + "_shopkeeper"
        row = valid.get(identity, {})
        actions = ("목록", "사", "가치", "팔아")
        if (row.get("typeclass") != "Shopkeeper" or row.get("shop_id") != shop
                or row.get("actions") not in (actions, list(actions))):
            issues.append(f"{identity}: 상점 catalog/행동 정의가 올바르지 않습니다.")
    for identity, role, actions in (("doctor", "Doctor", ("회복",)), ("infirmary_bed", "Bed", ("휴식",)),
                                    ("salvage_officer", "SettlementOfficer", ("환율", "교환"))):
        row = valid.get(identity, {})
        if row.get("typeclass") != role or row.get("actions") not in (actions, list(actions)):
            issues.append(f"{identity}: {role} 행동 정의가 올바르지 않습니다.")
    return issues


def facility_errors(facilities, *, registration=False):
    issues = []
    if "outpost_power" not in facilities:
        issues.append("FACILITIES[outpost_power]: 필수 전원 누락, 초기 상태 검사 생략")
    for identity, definition in facilities.items():
        if not isinstance(identity, str) or not identity.strip() or not isinstance(definition, dict):
            issues.append(f"{identity}: 시설 상태 정의가 유효하지 않습니다.")
        elif type(definition.get("default")) is not bool:
            path = f"FACILITIES[{identity}].default" if registration else identity
            issues.append(f"{path}: 시설 기본 상태는 참/거짓이어야 합니다.")
    return issues


def _alias_shape(path, aliases):
    if not isinstance(aliases, (tuple, list)):
        yield f"{path}.aliases: {type(aliases).__name__} 대신 목록 필요, 별칭 비교 생략"
        return
    for index, alias in enumerate(aliases):
        if not _text(alias):
            reason = "빈 문자열" if isinstance(alias, str) else type(alias).__name__
            yield f"{path}.aliases[{index}]: {reason} 별칭 비교 생략"


def firearm_error(identity, data):
    family = data.get("firearm_family")
    weapon = data.get("weapon_type") == "firearm"
    if "firearm_family" not in data and not weapon:
        return None
    if not _text(family) or family not in STANDARD_MAGAZINES or not weapon:
        return f"ITEMS[{identity}].firearm_family: 총기 종류 오류 {family!r}, 패키지 가격 검사 생략"
    return None


def item_field_errors(items):
    def positive(value):
        return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value) and value > 0

    for key, data in items.items():
        if not isinstance(data, Mapping):
            continue
        if issue := firearm_error(key, data):
            yield issue
        path = f"ITEMS[{key}]"
        if not _text(data.get("name")):
            yield f"{path}.name: 필수 이름 누락 또는 형식 오류"
        yield from _alias_shape(path, data.get("aliases", ()))
        if "power_source" in data:
            source = data["power_source"]
            if (not isinstance(source, Mapping) or not _text(source.get("type"))
                    or not positive(source.get("capacity_seconds"))):
                yield f"{path}.power_source: 전원 정의가 유효하지 않습니다."
        if "light_source" in data:
            light = data["light_source"]
            if (not isinstance(light, Mapping) or not positive(light.get("strength"))
                    or type(light.get("range")) is not int or light["range"] < 0
                    or not _text(light.get("power_type"))):
                yield f"{path}.light_source: 광원 정의가 유효하지 않습니다."


def alias_errors(items):
    from world.selection_numbers.keys import normalized

    seen, issues = {}, []
    for identity, definition in items.items():
        if not isinstance(definition, Mapping):
            continue
        aliases = definition.get("aliases", ())
        fields = [("id", identity), ("name", definition.get("name"))]
        if isinstance(aliases, (tuple, list)):
            fields.extend((f"aliases[{i}]", alias) for i, alias in enumerate(aliases))
        for field, name in fields:
            if not _text(name):
                continue
            key = normalized(name)
            path = f"ITEMS[{identity}].{field}"
            if not key:
                issues.append(f"{path}: 정규화하면 비어 있는 이름")
                continue
            owner, source = seen.setdefault(key, (identity, path))
            if owner != identity:
                issues.append(f"{path}: 정규화 이름/alias가 {source}와 충돌합니다: {name}")
    return issues
