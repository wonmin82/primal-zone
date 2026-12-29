"""등록 시 추첨 단위별 최대 실물 수와 진행 물품의 허용 경로를 검사한다."""

from collections import Counter
from collections.abc import Mapping

from world.content.item_mapping import BOSS_REWARDS, FIXED_DISCOVERY_REWARDS, STARTER_EQUIPMENT
from world.firearms import STANDARD_MAGAZINES
from world.item_entities.policy import definition_allows

# 전용 서비스의 공급원, 소비처. 일반 조사·보고에서 사용할 수 없다.
PROGRESSION_ITEMS = {
    "generator_repair_part": ("supply_cache", "generator"),
    "jungle_cell": ("water_marker", "signal_device"),
}


def _sequence(value, size=None):
    return isinstance(value, (list, tuple)) and (size is None or len(value) == size)


def _probability(value):
    return type(value) in (float, int) and 0 <= value <= 1


def _candidates(scope, rows, issues, *, resource=False):
    if not _sequence(rows):
        issues.append(f"{scope}: 후보 목록 형식 오류로 가중치 검사 생략")
        return []
    result = []
    total = 0
    for index, row in enumerate(rows):
        if not _sequence(row, 2) or not isinstance(row[0], str):
            issues.append(f"{scope}[{index}]: 품목 ID와 가중치 쌍이 필요합니다.")
            continue
        identity, weight = row
        result.append(identity)
        if not _probability(weight) or weight == 0:
            issues.append(f"{scope}.{identity}: 가중치는 0 초과 1 이하여야 합니다.")
        else:
            total += weight
    if (resource and rows and abs(total - 1) > 1e-9) or (not resource and total > 1):
        issues.append(f"{scope}: 가중치 합계 오류 ({total})")
    return result


def _amounts(scope, quantities, candidates, issues):
    result = {}
    if not isinstance(quantities, Mapping):
        issues.append(f"{scope}.quantities: 수량 표 형식 오류로 상한 검사 생략")
        return result
    for identity, bounds in quantities.items():
        if identity not in candidates:
            issues.append(f"{scope}.resource.{identity}: 후보에 없는 수량 지정")
        if not (_sequence(bounds, 2) and all(type(n) is int for n in bounds)
                and 1 <= bounds[0] <= bounds[1]):
            issues.append(f"{scope}.resource.{identity}: 1 ≤ 최소 ≤ 최대 정수 수량 위반으로 상한 검사 생략")
        else:
            result[identity] = bounds[1]
    return result


def _magazines(scope, firearms, candidates, items, issues):
    result = {}
    if not isinstance(firearms, Mapping):
        issues.append(f"{scope}.firearms: 탄창 표 형식 오류로 장전 검사 생략")
        return result
    for gun, row in firearms.items():
        path = f"{scope}.special.{gun}"
        if gun not in candidates:
            issues.append(f"{path}: 후보에 없는 총기 지정")
        if not _sequence(row, 3) or not isinstance(row[0], str):
            issues.append(f"{path}: 탄창 ID와 최소·최대 잔탄이 필요합니다.")
            continue
        magazine, low, high = row
        result[gun] = magazine
        weapon, child = items.get(gun), items.get(magazine)
        family = weapon.get("firearm_family") if isinstance(weapon, Mapping) else None
        spec = child.get("magazine") if isinstance(child, Mapping) else None
        if (not isinstance(family, str) or family not in STANDARD_MAGAZINES
                or not isinstance(spec, Mapping) or spec.get("family") != family):
            issues.append(f"{path}.{magazine}: 총기·탄창 불일치")
        capacity = spec.get("capacity") if isinstance(spec, Mapping) else None
        if not (all(type(n) is int for n in (low, high, capacity)) and 0 < low <= high < capacity):
            issues.append(f"{path}.{magazine}: 부분 장전 범위 오류")
    return result


def _check_row(path, identity, amount, items, issues):
    item = items.get(identity)
    if not isinstance(item, Mapping):
        issues.append(f"{path}: 미등록 품목 또는 정의 오류로 회수·스택 검사 생략")
        return False
    if identity in PROGRESSION_ITEMS or not definition_allows(item, "loot"):
        issues.append(f"{path}: 회수 금지 품목")
    maximum = item.get("max_stack")
    if item.get("stackable") and maximum is not None and (type(maximum) is not int or amount > maximum):
        issues.append(f"{path}: 한 행 수량 {amount}의 max_stack 초과 또는 한도 오류")
    return item.get("unique_per_owner") is True


def _definition_errors(scope, row, boss, items, issues):
    for key in row:
        if key not in ("resource", "special", "trophy", "quantities", "firearms"):
            issues.append(f"{scope}.{key}: 지원하지 않는 드롭 필드")
    resource = row.get("resource", (0, ()))
    if not _sequence(resource, 2):
        issues.append(f"{scope}.resource: 확률·후보 쌍 오류로 자원 추첨 검사 생략")
        resource = (0, ())
    chance, options = resource
    if not _probability(chance):
        issues.append(f"{scope}.resource: 확률은 0~1의 유한수여야 합니다.")
    resources = _candidates(f"{scope}.resource", options, issues, resource=True)
    if _probability(chance) and chance > 0 and not resources:
        issues.append(f"{scope}.resource: 양수 확률에 빈 후보")
    specials = _candidates(f"{scope}.special", row.get("special", ()), issues)
    if boss and specials:
        issues.append(f"{scope}.special: 보스 무작위 장비 드롭 금지")
    amounts = _amounts(scope, row.get("quantities", {}), resources, issues)
    magazines = _magazines(scope, row.get("firearms", {}), specials, items, issues)
    trophies = [row["trophy"]] if "trophy" in row else []
    # 같은 추첨 안에서는 한 후보만 나온다. 서로 다른 추첨과 고정 보상은 동시에 나온다.
    unique = {}
    for group, candidates in (("resource", resources), ("special", specials), ("trophy", trophies)):
        for identity in candidates:
            path = f"{scope}.{group}.{identity}"
            if not isinstance(identity, str):
                issues.append(f"{path}: 품목 ID 형식 오류")
                continue
            item = items.get(identity)
            if (boss and group == "resource" and isinstance(item, Mapping)
                    and (item.get("equipment_properties") or item.get("firearm_family"))):
                issues.append(f"{path}: 보스 무작위 장비 드롭 금지")
            counts = Counter({identity: amounts.get(identity, 1) if group == "resource" else 1})
            if group == "special" and identity in magazines:
                counts[magazines[identity]] += 1
            for part, amount in counts.items():
                location = path if part == identity else f"{path}.{part}"
                if not _check_row(location, part, amount, items, issues):
                    continue
                if group == "resource" and chance == 0:
                    continue
                paths = unique.setdefault(part, {})
                paths[group] = max(amount, paths.get(group, 0))
    for identity, paths in unique.items():
        if sum(paths.values()) > 1:
            issues.append(f"{scope}.{'+'.join(paths)}.{identity}: 한 시체에 고유 품목 중복")


def drop_errors(enemies, loot, items):
    issues = []
    for enemy in enemies:
        if enemy not in loot:
            issues.append(f"LOOT.{enemy}: 드롭 정의 누락")
    for enemy, row in loot.items():
        scope = f"LOOT.{enemy}"
        definition = enemies.get(enemy)
        if not isinstance(definition, Mapping):
            issues.append(f"{scope}: 미등록 적 또는 정의 오류로 보스 정책 검사 생략")
            definition = {}
        if not isinstance(row, Mapping):
            issues.append(f"{scope}: 드롭 형식 오류로 후보 검사 생략")
            continue
        _definition_errors(scope, row, definition.get("boss"), items, issues)
    return issues


def _reserved_ids(value):
    if isinstance(value, Mapping):
        for key, child in value.items():
            yield from _reserved_ids(key)
            yield from _reserved_ids(child)
    elif _sequence(value):
        for child in value:
            yield from _reserved_ids(child)
    elif isinstance(value, str) and value in PROGRESSION_ITEMS:
        yield value


def progression_errors(quests, shops, items, interactables=None):
    """전용 지급·제출만 허용한다. 과거 변환 전용 매핑은 새 공급원이 아니다."""
    issues = []
    for identity, (source, target) in PROGRESSION_ITEMS.items():
        item = items.get(identity)
        policy = item.get("operation_policy") if isinstance(item, Mapping) else None
        if (not definition_allows(item, "submit")
                or any(value for key, value in policy.items() if key != "submit")
                or item.get("transferable") is not False):
            issues.append(f"ITEMS.{identity}: {source} 공급·{target} 제출 전용 정책 위반")
    repair = items.get("generator_repair_part")
    if isinstance(repair, Mapping) and (repair.get("stackable") is not True
            or repair.get("max_stack") != 3 or repair.get("unique_per_owner") is not False):
        issues.append("ITEMS.generator_repair_part: 진행 자원 수량·스택 정책 위반")
    if interactables is not None:
        services = {"supply_cache": "SupplyCache", "generator": "Generator",
                    "water_marker": "WaterMarker", "signal_device": "SignalDevice"}
        for identity, role in services.items():
            row = interactables.get(identity)
            if not isinstance(row, Mapping) or row.get("typeclass") != role:
                issues.append(f"INTERACTABLES.{identity}: 전용 {role} 서비스 누락")
        for identity, row in interactables.items():
            if not isinstance(row, Mapping):
                continue
            role = row.get("typeclass")
            if role in services.values() and services.get(identity) != role:
                issues.append(f"INTERACTABLES.{identity}: 전용 {role} 서비스 중복")
    required_steps = (
        ("radio_tower", "generator_fixed", "generator"),
        ("deep_jungle", "road_marked", "water_marker"),
        ("deep_jungle", "gate_open", "signal_device"),
    )
    for quest, flag, target in required_steps:
        data = quests.get(quest)
        steps = data.get("steps") if isinstance(data, Mapping) else None
        if not _sequence(steps) or not any(
            _sequence(step, 4) and tuple(step[:3]) == (flag, target, "object") for step in steps
        ):
            issues.append(f"QUESTS.{quest}.{flag}: 진행 물품 전용 대상 {target} 누락")
    sources = {"STARTER_EQUIPMENT": STARTER_EQUIPMENT, "BOSS_REWARDS": BOSS_REWARDS,
               "FIXED_DISCOVERY_REWARDS": FIXED_DISCOVERY_REWARDS}
    for shop, row in shops.items():
        if isinstance(row, Mapping):
            sources[f"SHOP_CATALOGS.{shop}"] = row.get("purchase_catalog")
    for quest, row in quests.items():
        if isinstance(row, Mapping):
            steps = row.get("steps")
            if _sequence(steps):
                for index, step in enumerate(steps):
                    if (_sequence(step, 4) and step[1] in ("generator", "signal_device", "water_marker")
                            and (quest, step[0], step[1]) not in required_steps):
                        issues.append(f"QUESTS.{quest}.steps[{index}]: 전용 대상 {step[1]}의 우회 사용")
            for key, value in row.items():
                if key not in ("steps", "name", "hints", "requires", "visible_from_start"):
                    sources[f"QUESTS.{quest}.{key}"] = value
    for path, value in sources.items():
        for identity in dict.fromkeys(_reserved_ids(value)):
            issues.append(f"{path}.{identity}: 전용 진행 물품의 우회 지급·소비 금지")
    return issues
