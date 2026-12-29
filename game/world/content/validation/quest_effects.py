"""Validate the closed set of quest effects before registration."""

from collections.abc import Mapping

from world.content.item_mapping import BOSS_REWARDS
from world.content.validation.drops import PROGRESSION_ITEMS
from world.item_entities.policy import definition_allows


def permits(item, definition, operation, identity, target, count):
    if (not isinstance(definition, Mapping) or item in PROGRESSION_ITEMS
            or type(count) is not int or count < 1):
        return False
    limit = definition.get("max_stack")
    if limit is not None and (type(limit) is not int or count > limit):
        return False
    if operation == "submit":
        return (definition_allows(definition, "submit")
                and definition.get("submit_to") == (identity, target))
    if operation == "hold":
        return True
    return (operation in ("give", "items") and definition.get("transferable") is True
            and definition.get("unique_per_owner") is False
            and definition.get("item_type") not in ("credential", "quest_resource", "key"))


def _items(path, effects, items, identity, target, operations):
    for operation in operations:
        entries = effects.get(operation, {})
        if not isinstance(entries, Mapping):
            yield f"{path}/{operation}: 물품 목록 형식 오류로 검사 생략"
            continue
        for item, count in entries.items():
            if not permits(item, items.get(item), operation, identity, target, count):
                yield f"{path}/{operation}/{item}: 물품 종류·수량 또는 공급·소비 권한 오류"


def reward_errors(identity, rewards, items):
    path = f"quests/{identity}/rewards"
    if not isinstance(rewards, Mapping):
        yield f"{path}: 보상 형식 오류로 검사 생략"
        return
    for key, value in rewards.items():
        if key in ("xp", "credits"):
            if type(value) is not int or value < 0:
                yield f"{path}/{key}: 0 이상 정수가 필요합니다."
        elif key in ("equipment", "credential"):
            row = items.get(value) if isinstance(value, str) else None
            if (not isinstance(row, Mapping) or row.get("item_type") != key
                    or row.get("unique_per_owner") is not True
                    or (key == "credential" and row.get("credential_properties") != {"quest": identity})):
                yield f"{path}/{key}: 고유 장비 또는 출입증 연결 오류 {value}"
        elif key != "items":
            yield f"{path}/{key}: 지원하지 않는 보상"
    yield from _items(path, rewards, items, identity, None, ("items",))
    if identity in BOSS_REWARDS and rewards.get("equipment") != BOSS_REWARDS[identity]:
        yield f"{path}: 기존 BOSS_REWARDS 연결 불일치"


def investigation_errors(identity, effects, targets, items):
    path = f"quests/{identity}/investigations"
    if not isinstance(effects, Mapping):
        yield f"{path}: 조사 선언 형식 오류로 검사 생략"
        return
    for flag in targets:
        if flag not in effects:
            yield f"{path}/{flag}: 조사 선언 누락"
    for flag, row in effects.items():
        source = f"{path}/{flag}"
        if flag not in targets or not isinstance(row, Mapping):
            yield f"{source}: 조사 단계 또는 형식 오류로 효과 검사 생략"
            continue
        for key in row:
            if key not in ("requires", "repeat", "hold", "give", "submit"):
                yield f"{source}/{key}: 지원하지 않는 조사 효과"
        if not isinstance(row.get("repeat"), str) or not row["repeat"].strip():
            yield f"{source}: 재조사 안내 누락"
        if isinstance(row.get("give"), Mapping) and isinstance(row.get("submit"), Mapping):
            for item in row["give"]:
                if item in row["submit"]:
                    yield f"{source}/{item}: 같은 물품의 동시 지급·제출은 허용하지 않습니다."
        required = row.get("requires", ())
        earlier = []
        for key in targets:
            if key == flag:
                break
            earlier.append(key)
        if not isinstance(required, (list, tuple)) or any(key not in earlier for key in required):
            yield f"{source}/requires: 앞선 조사 단계만 참조할 수 있습니다."
        yield from _items(source, row, items, identity, targets[flag], ("hold", "give", "submit"))
