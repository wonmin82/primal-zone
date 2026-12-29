"""M01/M02 서비스의 순수 화면. 실행 문장을 만들지 않고 안정 참조를 전달한다."""

from world.actions.presentation import ItemActionControl, reference_json, target_label
from world.actions.presentation_context import (
    available,
    door_action_labels,
    profile_snapshot,
    scoped_reads,
)
from world.actions.schema import ReferenceKind


def render(caller, index, reference, binding, observed_at=None):
    from world import rules
    from world.actions.resolver import role_records
    from world.content import ITEMS, ROOMS
    from world.selection_numbers.api import resolve_reference

    action = index.actions[binding.action_id]
    view = scoped_reads(caller, observed_at)
    provider = view.resolve_entity(reference)
    config = dict(binding.config)
    if not available(provider, caller, observed_at):
        return []
    if profile_snapshot(caller).get("combat_target"):
        return []
    if config.get("effect") in ("quest_inspect", "maintenancelog", "supplycache", "generator",
                                 "junglemarker", "watermarker", "signaldevice"):
        from world.quest_inspection import offered

        if not offered(caller, provider, profile_snapshot(caller), observed_at):
            return []
    if reference.kind == "door":
        if provider is None or config["operation"] not in door_action_labels(caller, provider.pk, observed_at):
            return []
    defaults = {arg.name: arg.default for arg in action.arguments if arg.default is not None}
    if binding.provider_definition.startswith("skill."):
        if not rules.skill_state(profile_snapshot(caller), defaults["value"])["can_learn"]:
            return []
    if binding.provider_definition.startswith("attribute."):
        profile = profile_snapshot(caller)
        if rules.point_pools(profile)["attribute_points"] < 1 or rules.allocated(profile, defaults["value"]) >= 20:
            return []
    if config.get("effect") == "doctor":
        try:
            restored, cost = rules.treatment_quote(profile_snapshot(caller), safe=ROOMS.get(caller.zone, {}).get("safe", False))
        except rules.RuleError:
            return []
    key = index.verbs[action.verb_id].key
    roles = {"provider": [reference_json(reference)]} if key != "팔아" else {}
    subjects = next(iter([role for role in action.roles if role.name == "subject"]), None)
    if subjects and subjects.kinds == (ReferenceKind.ITEM,):
        items = view
        candidates = role_records(caller, subjects, cache=items.records, item_entities=items.entities)
    else:
        items = None
        candidates = role_records(caller, subjects) if subjects else (None,)
    if action.verb_id == "game.exchange":
        from world.actions.collections import inventory_version
        source = next(iter([role for role in action.roles if role.name == "source"]))
        version, members = inventory_version(caller, source.definition_ids)
        if not members:
            return []
        roles["source"] = [reference_json(record.reference) for record in role_records(caller, source)]
        defaults["snapshot"] = version
        candidates = (None,)
    if subjects and not subjects.required and not candidates:
        candidates = (None,)
    output = []
    for record in candidates:
        args = dict(defaults)
        current_roles = dict(roles)
        label = key
        if config.get("effect") == "doctor":
            label = f"HP {restored} 회복 · 예상 {cost}칩"
        elif action.verb_id == "game.exchange":
            label = "회수부품 모두 교환" if "value" not in defaults else "회수부품 교환"
        if record:
            from world.item_entities.policy import can_item_operation

            # 표시 Role이 현재 Scope와 가시성을 확인한 실물만 재사용한다.
            item = items.entities.get(record.reference) if items is not None else resolve_reference(record.reference)
            item_label = target_label(caller, record.reference, observed_at)
            if item is None or item_label is None:
                continue
            operation = "burn" if key == "소각" else "sell"
            if key != "가치" and (item.location_kind != "inventory" or not can_item_operation(
                    item, operation, loaded_magazine_item=view.loaded_magazine_item)):
                continue
            if key != "팔아":
                current_roles["subject"] = [reference_json(record.reference)]
            label = item_label + " " + key
            if key == "팔아":
                from world.currency import format_currency
                from world.shop_service import resale

                price = resale(item)
                label = f"{item_label} · {format_currency(price)} 팔아"
        elif "value" in defaults and defaults["value"] in ITEMS:
            label = ITEMS[defaults["value"]]["name"] + " " + key
            if key == "사":
                from world.currency import format_currency
                identity = defaults["value"]
                unit = f" ×{ITEMS[identity]['purchase_quantity']}발" if ITEMS[identity].get("purchase_quantity", 1) != 1 else ""
                label = f"{ITEMS[identity]['name']}{unit} · {format_currency(rules.purchase_price(identity))} 사"
        elif "value" in defaults:
            from world.progression import ATTRIBUTES, SKILLS
            name = (SKILLS.get(defaults["value"]) or ATTRIBUTES.get(defaults["value"]) or {}).get("name", {"all": "전체", "skills": "기술", "attributes": "특성"}.get(defaults["value"], ""))
            label = name + " " + key
            if key == "배분":
                label = name + " +1 배분"
        if action.verb_id == "game.exchange":
            label = "회수부품 모두 교환" if "value" not in defaults else "회수부품 교환"
        for variant in action.variants:
            if variant.confirmation_required or not variant.show_control:
                continue
            if key == "팔아" and record:
                output.append(ItemActionControl(label, action.help, action.id, variant.id,
                                                reference, record, args["count"]))
                if item.quantity > 1 and ITEMS[item.definition_id]["stackable"]:
                    all_label = f"{item_label} 모두 팔아 · 총 {format_currency(item.quantity * price)}"
                    output.append(ItemActionControl(all_label, action.help, action.id, variant.id,
                                                    reference, record, "모두"))
                continue
            output.append({"label": label, "description": action.help,
                           "action": {"action_id": action.id, "variant": variant.id,
                                      "roles": current_roles, "arguments": args}})
            if record and "count" in args and item.quantity > 1 and ITEMS[item.definition_id]["stackable"]:
                all_label = label.replace(" " + key, " 모두 " + key)
                output.append({"label": all_label, "description": action.help,
                               "action": {"action_id": action.id, "variant": variant.id,
                                          "roles": current_roles, "arguments": {**args, "count": "모두"}}})
    return output


def sort_controls(provider, rows):
    """기존 상점의 목록→catalog 순서→판매 순서를 유지한다."""
    from world.actions.manifest import get_index
    from world.content import SHOP_CATALOGS

    catalog = SHOP_CATALOGS.get(provider.db.shop_id, {}).get("purchase_catalog", ())
    index = get_index()

    def order(row):
        invocation = row.get("action", {})
        definition = index.actions.get(invocation.get("action_id"))
        if definition is None:
            return (10000, "")
        if definition.verb_id == "game.list":
            return (0, "")
        value = invocation.get("arguments", {}).get("value")
        if value in catalog and definition.verb_id in ("game.buy", "game.value"):
            return (1 + 2 * catalog.index(value) + (definition.verb_id == "game.value"), "")
        return (1000, invocation.get("action_id", ""))

    return sorted(rows, key=order)


def controls_for(caller, provider, observed_at=None):
    from typeclasses.interactables import Container
    from world.actions.global_actions import target_action
    from world.actions.manifest import get_index
    from world.actions.presentation import action_controls
    from world.selection_display import room_snapshot
    from world.selection_numbers.api import descriptor

    if isinstance(provider, Container):
        reference = room_snapshot(caller, observed_at).references.get(provider.pk)
        if reference is None:
            return []
        return [{"label": "봐", "action": target_action("look_target", reference)}]
    record = descriptor(provider)
    if not record:
        return []
    serialized = reference_json(record.reference)
    rows = [control for control in action_controls(caller, get_index(), observed_at)
            if control["action"]["roles"].get("provider") == [serialized]]
    return sort_controls(provider, rows)
