"""Connect declared investigation steps to installed facilities."""

from evennia import search_tag

from world import quests, rules
from world.content import INTERACTABLES, ITEMS
from world.observation import can_perceive, context_for


def investigation_for(facility):
    for quest_id, data in quests.QUESTS.items():
        effects = data.get("investigations", {})
        for flag, target, kind, _ in data["steps"]:
            if kind == "object" and target == facility and flag in effects:
                return quest_id
    return None


def resolve_target(caller, provider, *, observed_at=None):
    tags = provider.tags.get(category="primal_interactable", return_list=True)
    identity = tags[0] if len(tags) == 1 else None
    row = INTERACTABLES.get(identity)
    if (not row or not caller.location or caller.zone != row["room"]
            or provider.location != caller.location
            or provider.db.selection_definition_id != "interactable:" + identity
            or not provider.is_typeclass(f"typeclasses.interactables.{row['typeclass']}", exact=True)
            or list(search_tag(identity, category="primal_interactable")) != [provider]
            or list(search_tag(caller.zone, category="primal_zone_room")) != [caller.location]
            or provider.db.action_available is False or not provider.access(caller, "call")
            or not can_perceive(provider, context_for(caller, observed_at=observed_at))):
        raise rules.RuleError("지금 이 시설을 사용할 수 없습니다.")
    return rules.QuestTarget(identity, caller.zone)


def offered(caller, provider, profile, observed_at):
    try:
        target = resolve_target(caller, provider, observed_at=observed_at)
    except rules.RuleError:
        return False
    identity = next((key for key, data in quests.QUESTS.items()
                     if any(role == "object" and obj == target.definition
                            for _, obj, role, _ in data["steps"])), None)
    if target.definition == "supply_cache":
        identity = "radio_tower"
    powered = False
    if target.definition == "generator" and profile["quests"]["radio_tower"]["generator_fixed"]:
        from evennia.utils.dbserialize import deserialize

        from world.environment_state import lifecycle_script
        from world.facility_state import normalize_facility_state

        script = lifecycle_script()
        powered = normalize_facility_state(deserialize(script.db.facilities) if script else None)["states"]["outpost_power"]
    return bool(identity and rules.quest_change(profile, identity, "inspect", target, powered=powered).allowed)


def inspect(caller, provider):
    from world.credential_service import inspect_quest

    identity = investigation_for(resolve_target(caller, provider).definition)
    if not identity:
        raise rules.RuleError("지정된 조사 대상이 아닙니다.")
    change = inspect_quest(caller, identity, lambda: resolve_target(caller, provider))
    messages = [f"{provider.key} 조사 완료."]
    for operation, entries in (("제출", change.submit), ("획득", change.give)):
        messages.extend(f"{ITEMS[item]['name']} {count}개 {operation}" for item, count in entries)
    return tuple(messages)
