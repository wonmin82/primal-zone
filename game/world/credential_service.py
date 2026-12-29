"""출입증은 backend와 무관한 ItemEntity SSOT이며 임무는 재발급 근거다."""

from world import quests, rules
from world.content import ITEMS
from world.content.quest_data import CREDENTIAL_QUESTS
from world.item_entities import api
from world.item_entities.services import lock_character_items
from world.multiplayer import world_change


def credential_items(character):
    return tuple(row for row in api.items_owned_by(character)
                 if ITEMS[row.definition_id].get("item_type") == "credential")


def has_credential(character, credential_id):
    return any(row.definition_id == credential_id for row in credential_items(character))


def grant_credential(character, credential_id):
    definition = ITEMS.get(credential_id, {})
    if definition.get("item_type") != "credential":
        raise rules.RuleError("알 수 없는 출입증입니다.")
    with world_change():
        locked = lock_character_items(character)
        existing = next((row for row in locked.values() if row.definition_id == credential_id), None)
        return existing or api.create_item(credential_id, location_kind="inventory", owner_object=character)


def reissue_credential(character, credential_id):
    with world_change():
        if credential_id not in CREDENTIAL_QUESTS:
            raise rules.RuleError("재발급할 수 없는 출입증입니다.")
        lock_character_items(character)
        if not character.profile_snapshot()["quests"][CREDENTIAL_QUESTS[credential_id]]["claimed"]:
            raise rules.RuleError("임무 최종 보고를 마친 뒤 재발급받을 수 있습니다.")
        return grant_credential(character, credential_id)


def _apply(profile, quest_id, change):
    if change.flag:
        profile["quests"][quest_id][change.flag] = True
    if change.discovery:
        profile["discoveries"][change.discovery] = True
    for item, amount in change.submit:
        rules.consume(profile, item, amount, operation="submit")
    for item, amount in change.give:
        rules.add_item(profile, item, amount)
    if change.xp:
        rules.gain_xp(profile, change.xp)
    profile["credits"] += change.credits


def _execute(character, quest_id, action, resolve_target, *, powered=False):
    with world_change():
        locked = lock_character_items(character)
        target = resolve_target()
        profile = character.profile()
        owned = {row.definition_id for row in locked.values()}
        if action == "reissue":
            rules.require_peace(profile)
            data = quests.QUESTS.get(quest_id, {})
            credential = data.get("rewards", {}).get("credential")
            if (not credential or CREDENTIAL_QUESTS.get(credential) != quest_id
                    or not rules.matches_quest_actor(data, "npc", target)
                    or not profile["quests"][quest_id]["claimed"] or credential in owned):
                raise rules.RuleError("출입증을 재발급할 수 없습니다.")
            change = rules.QuestChange(credential=credential)
        else:
            change = rules.quest_change(profile, quest_id, action, target, powered=powered, owned=owned)
            if not change.allowed:
                raise rules.RuleError(change.reason)

        if change.equipment:
            api.create_item(change.equipment, location_kind="inventory", owner_object=character)
        if change.credential:
            grant_credential(character, change.credential)
        # Power-only restoration and replacement passes leave the profile untouched.
        if change.flag or change.discovery:
            character.accrue_recovery(profile)
            _apply(profile, quest_id, change)
            character.save_profile(profile)
        return change


def issuer_talk(character, quest_id, action, resolve_target):
    if action not in ("accept", "report", "reissue"):
        raise rules.RuleError("지원하지 않는 임무 행동입니다.")
    return _execute(character, quest_id, action, resolve_target)


def inspect_quest(character, quest_id, resolve_target, *, powered=False):
    return _execute(character, quest_id, "inspect", resolve_target, powered=powered)
