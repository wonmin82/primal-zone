"""기존 공급 경로와 실제 당첨될 수 있는 추첨만 획득 근거로 인정한다."""

from collections.abc import Mapping

from ..item_mapping import FIXED_DISCOVERY_REWARDS, STARTER_EQUIPMENT
from .drops import PROGRESSION_ITEMS

FIXED = {identity: source for source, identity in FIXED_DISCOVERY_REWARDS.items()}
FIXED.update({identity: source for identity, (source, _) in PROGRESSION_ITEMS.items()})


def _positive(value):
    return type(value) in (int, float) and 0 < value <= 1


def _purchases(shops):
    for shop, data in shops.items():
        if isinstance(data, Mapping) and isinstance(data.get("purchase_catalog"), (tuple, list)):
            yield shop, data["purchase_catalog"]


def _possible_drops(data):
    resource = data.get("resource")
    options = ()
    if isinstance(resource, (list, tuple)) and len(resource) == 2 and _positive(resource[0]):
        options = resource[1]
    for group in (options, data.get("special", ())):
        if not isinstance(group, (list, tuple)):
            continue
        cumulative = 0
        for row in group:
            if isinstance(row, (tuple, list)) and len(row) == 2 and _positive(row[1]):
                if cumulative < 1:
                    yield row[0]
                cumulative += row[1]
    if "trophy" in data:
        yield data["trophy"]


def matrix(items, shops, loot, quests):
    result = {identity: [] for identity in items}

    def add(identity, source):
        if isinstance(identity, str) and identity in result:
            result[identity].append(source)

    for identity in STARTER_EQUIPMENT:
        add(identity, "starter")
    for shop, catalog in _purchases(shops):
        for identity in catalog:
            add(identity, shop)
    for identity, source in FIXED.items():
        add(identity, source)
    add("generator_repair_part", "migration:generator_unfixed")
    for quest, data in quests.items():
        if not isinstance(data, Mapping):
            continue
        investigations = data.get("investigations")
        if isinstance(investigations, Mapping):
            for flag, row in investigations.items():
                if isinstance(row, Mapping) and isinstance(row.get("give"), Mapping):
                    for identity in row["give"]:
                        add(identity, f"{quest}:{flag}")
        rewards = data.get("rewards")
        if isinstance(rewards, Mapping):
            add(rewards.get("equipment"), quest + ":final_report")
            add(rewards.get("credential"), quest + ":final_report")
            if isinstance(rewards.get("items"), Mapping):
                for identity in rewards["items"]:
                    add(identity, quest + ":final_report")
    for enemy, data in loot.items():
        if isinstance(data, Mapping):
            for identity in _possible_drops(data):
                add(identity, f"{enemy}:drop")
    return result


def errors(items, shops, loot, quests):
    paths = matrix(items, shops, loot, quests)
    for identity, item in items.items():
        if not isinstance(item, Mapping):
            yield f"{identity}: 품목 형식 오류로 획득 경로 검사 생략"
            continue
        if item.get("tier") in (0, 1, 2) and not paths[identity]:
            yield f"{identity}: 획득 경로가 없습니다."
        if item.get("field_only") and any(identity in catalog for _, catalog in _purchases(shops)):
            yield f"{identity}: field-only 아이템이 구매 목록에 있습니다."
