"""최종 콘텐츠의 획득·가격·드롭 불변조건. 값 tuning은 하지 않는다."""

from world.content import ENEMIES, ITEMS, LOOT, SHOP_CATALOGS
from world.content.integrity import alias_errors
from world.content.interactables import INTERACTABLES
from world.content.item_mapping import BOSS_REWARDS
from world.content.validation import acquisition
from world.content.validation.acquisition import FIXED as FIXED
from world.content.validation.drops import (
    drop_errors,
    progression_errors,
)
from world.content.validation.references import firearm_error
from world.firearms import STANDARD_MAGAZINES
from world.item_entities.policy import can_item_operation, definition_errors
from world.quests import QUESTS


def acquisition_matrix():
    return acquisition.matrix(ITEMS, SHOP_CATALOGS, LOOT, QUESTS)


def package_costs(identity):
    magazine = ITEMS[STANDARD_MAGAZINES[ITEMS[identity]["firearm_family"]]]
    ammo = next(data for data in ITEMS.values() if data.get("ammo_type") == magazine["magazine"]["ammo_type"])
    return {"package": ITEMS[identity]["purchase_unit_value"], "body_resale": ITEMS[identity]["resale_unit_value"],
            "magazine_resale": magazine["resale_unit_value"], "ammo_resale": magazine["magazine"]["capacity"] * ammo["resale_unit_value"],
            "ammo_buy": magazine["magazine"]["capacity"] * ammo["purchase_unit_value"]}


def errors(*, include_drops=True):
    issues = alias_errors(ITEMS)
    issues.extend(acquisition.errors(ITEMS, SHOP_CATALOGS, LOOT, QUESTS))
    for identity, definition in ITEMS.items():
        issues.extend(definition_errors(identity, definition))
        for key in ("value", "purchase_unit_value", "resale_unit_value"):
            if key in definition and (type(definition[key]) is not int or definition[key] < 0):
                issues.append(f"{identity}: 가격이 올바르지 않습니다.")
        if issue := firearm_error(identity, definition):
            issues.append(issue)
        elif definition.get("firearm_family"):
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
