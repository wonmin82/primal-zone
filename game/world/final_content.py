"""최종 콘텐츠의 획득·가격·드롭 불변조건. 값 tuning은 하지 않는다."""

from world.content import ENEMIES, ITEMS, LOOT, SHOP_CATALOGS
from world.content.integrity import alias_errors
from world.content.interactables import INTERACTABLES
from world.content.item_mapping import BOSS_REWARDS, FIXED_DISCOVERY_REWARDS, STARTER_EQUIPMENT
from world.content.validation.drops import PROGRESSION_ITEMS, drop_errors, progression_errors
from world.firearms import STANDARD_MAGAZINES
from world.item_entities.policy import can_item_operation, definition_errors
from world.quests import QUESTS

FIXED = {identity: source for source, identity in FIXED_DISCOVERY_REWARDS.items()}
FIXED.update({identity: source for identity, (source, _) in PROGRESSION_ITEMS.items()})


def _purchases():
    for shop, data in SHOP_CATALOGS.items():
        if isinstance(data, dict) and isinstance(data.get("purchase_catalog"), (tuple, list)):
            yield shop, data["purchase_catalog"]


def acquisition_matrix():
    result = {identity: [] for identity in ITEMS}
    for identity in STARTER_EQUIPMENT:
        result[identity].append("starter")
    for shop, catalog in _purchases():
        for identity in catalog:
            if isinstance(identity, str) and identity in result:
                result[identity].append(shop)
    for identity, source in FIXED.items():
        if identity in result:
            result[identity].append(source)
    if "generator_repair_part" in result:
        result["generator_repair_part"].append("migration:generator_unfixed")
    for quest, identity in BOSS_REWARDS.items():
        result[identity].append(quest + ":final_report")
    for enemy, data in LOOT.items():
        if not isinstance(data, dict):
            continue
        resource = data.get("resource")
        for options in (
            resource[1] if isinstance(resource, (list, tuple)) and len(resource) == 2 else (),
            data.get("special", ()),
            ((data.get("trophy"), 1),),
        ):
            if not isinstance(options, (list, tuple)):
                continue
            for row in options:
                if (isinstance(row, (tuple, list)) and len(row) == 2
                        and isinstance(row[0], str) and row[0] in result):
                    result[row[0]].append(enemy + ":drop")
    return result


def package_costs(identity):
    magazine = ITEMS[STANDARD_MAGAZINES[ITEMS[identity]["firearm_family"]]]
    ammo = next(data for data in ITEMS.values() if data.get("ammo_type") == magazine["magazine"]["ammo_type"])
    return {"package": ITEMS[identity]["purchase_unit_value"], "body_resale": ITEMS[identity]["resale_unit_value"],
            "magazine_resale": magazine["resale_unit_value"], "ammo_resale": magazine["magazine"]["capacity"] * ammo["resale_unit_value"],
            "ammo_buy": magazine["magazine"]["capacity"] * ammo["purchase_unit_value"]}


def errors(*, include_drops=True):
    issues = alias_errors(ITEMS)
    matrix = acquisition_matrix()
    for identity, definition in ITEMS.items():
        issues.extend(definition_errors(identity, definition))
        for key in ("value", "purchase_unit_value", "resale_unit_value"):
            if key in definition and (type(definition[key]) is not int or definition[key] < 0):
                issues.append(f"{identity}: 가격이 올바르지 않습니다.")
        if definition.get("tier") in (0, 1, 2) and identity not in BOSS_REWARDS.values() and not matrix[identity]:
            issues.append(f"{identity}: 획득 경로가 없습니다.")
        if definition.get("field_only") and any(identity in catalog for _, catalog in _purchases()):
            issues.append(f"{identity}: field-only 아이템이 구매 목록에 있습니다.")
        if definition.get("firearm_family"):
            cost = package_costs(identity)
            if (cost["package"] <= cost["body_resale"] + cost["magazine_resale"] + cost["ammo_resale"]
                    or cost["package"] - cost["body_resale"] - cost["magazine_resale"] < cost["ammo_buy"]):
                issues.append(f"{identity}: package arbitrage 불변조건 위반")
    for identity in BOSS_REWARDS.values():
        definition = ITEMS[identity]
        if not definition["unique_per_owner"] or any(key in definition for key in ("value", "resale_unit_value", "purchase_unit_value")):
            issues.append(f"{identity}: Boss unique 정의가 올바르지 않습니다.")
        for operation in ("equip", "unequip", "store", "drop", "give", "sell", "burn", "consume", "loot", "load", "unload"):
            if can_item_operation(identity, operation) != (operation in ("equip", "unequip", "store")):
                issues.append(f"{identity}: Boss unique operation policy 위반")
    if include_drops:
        issues.extend(drop_errors(ENEMIES, LOOT, ITEMS))
        issues.extend(progression_errors(QUESTS, SHOP_CATALOGS, ITEMS, INTERACTABLES))
    return issues
