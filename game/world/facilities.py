"""개인 임무와 독립된 공용 시설 전력. WorldLifecycle attribute를 원자적으로 저장한다."""

from evennia.utils.dbserialize import deserialize

from world.content import ROOMS
from world.environment_state import lifecycle_script
from world.facility_state import new_facility_state as new_facility_state
from world.facility_state import normalize_facility_state
from world.multiplayer import after_change, world_change


def light_for(zone):
    script = lifecycle_script()
    state = normalize_facility_state(deserialize(script.db.facilities) if script else None)["states"]
    return max((entry["strength"] for entry in ROOMS[zone].get("facility_lights", [])
                if entry.get("always_on") or state.get(entry.get("power"), False)), default=0)


def reconcile_facilities():
    """명시적인 lifecycle transaction에서만 기존 형식을 저장한다."""
    script = lifecycle_script()
    if script:
        with world_change():
            before = deserialize(script.db.facilities)
            after = normalize_facility_state(before)
            if before != after:
                script.db.facilities = after


def restore_outpost_power(caller, provider):
    from world.credential_service import inspect_quest
    from world.quest_inspection import resolve_target

    script = lifecycle_script()
    try:
        with world_change():
            if not script:
                from evennia import create_script
                from typeclasses.scripts import WorldLifecycle

                script = create_script(WorldLifecycle, autostart=False)
            state = normalize_facility_state(deserialize(script.db.facilities))
            previous = state["states"]["outpost_power"]
            change = inspect_quest(caller, "radio_tower", lambda: resolve_target(caller, provider),
                                   powered=previous)
            if change.restore_power:
                state["states"]["outpost_power"] = True
                script.db.facilities = state
                after_change(lambda: push_lighting("outpost_power"))
            return change
    except Exception:
        if script:
            script.attributes.reset_cache()
        raise


def push_lighting(activated=None):
    from typeclasses.explorers import Explorer

    from world import text as ft

    for player in Explorer.objects.all():
        if player.sessions.count():
            if activated and any(entry.get("power") == activated for entry in ROOMS.get(player.zone, {}).get("facility_lights", [])):
                player.msg(ft.token("muted", "주변의 오래된 시설 조명이 하나둘 켜진다."))
            player.push_state()
