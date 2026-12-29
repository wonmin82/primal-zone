from dataclasses import dataclass
from enum import Enum

from world.content import ITEMS, ROOMS
from world.navigation import blocked_exit_message, entry_block

UNAVAILABLE = "출구를 이용할 수 없습니다."


class Restriction(Enum):
    CLOSED = "시설 폐쇄"
    LOCKED_DOOR = "문 잠김"
    CLOSED_DOOR = "문 닫힘"
    PASS = "출입증 필요"
    QUEST = "임무 조건 미충족"
    COMBAT = "전투 중 이동 불가"


@dataclass(frozen=True)
class Block:
    kind: Restriction
    reason: str
    observe_message: str | None = None


def visible_exit(viewer, obj):
    # Directions remain perceptible even in darkness (see observation.can_perceive).
    return bool(obj and obj.pk and viewer.location and obj.location == viewer.location
                and obj.destination and obj.access(viewer, "view"))


def permission_block(viewer, obj):
    if not obj.access(viewer, "call", no_superuser_bypass=True) or not any(
        cmd.access(viewer, "cmd") for cmd in obj.create_exit_cmdset(obj) if getattr(cmd, "is_exit", False)
    ):
        return Block(Restriction.CLOSED, UNAVAILABLE)
    if not obj.access(viewer, "traverse"):
        return Block(Restriction.CLOSED, obj.db.err_traverse or UNAVAILABLE)
    return None


def entry_restriction(character, zone, *, exit_obj=None, now=None, profile=None, map_doors=None):
    from world.credential_service import has_credential

    access = ROOMS.get(zone, {}).get("access", {})
    credential = access.get("credential")
    if access.get("available") is False:
        if credential and has_credential(character, credential):
            return Block(Restriction.CLOSED, "출입 권한은 확인되지만 시설은 아직 폐쇄되어 있다.")
        return Block(Restriction.CLOSED, "시설은 아직 폐쇄되어 있다.")
    if exit_obj is not None:
        from world.doors import exit_block_detail, state_for_exit

        message, visible = exit_block_detail(exit_obj, character, now)
        if message:
            if not visible:
                return Block(Restriction.CLOSED, message)
            if map_doors is not None:
                map_doors.append(exit_obj.key)
            kind = Restriction.LOCKED_DOOR if state_for_exit(exit_obj, now) == "LOCKED" else Restriction.CLOSED_DOOR
            return Block(kind, message)
    if credential and not has_credential(character, credential):
        return Block(Restriction.PASS, f"{ITEMS[credential]['name']}이 있어야 들어갈 수 있습니다.")
    requirement = entry_block(character.profile_snapshot() if profile is None else profile, zone)
    if requirement:
        return Block(Restriction.QUEST, requirement["message"], requirement.get("observe_message"))
    return None


def movement_block(character, destination, exit_obj=None, *, now=None, profile=None, map_doors=None):
    if exit_obj is not None:
        if not visible_exit(character, exit_obj) or exit_obj.destination != destination:
            return Block(Restriction.CLOSED, UNAVAILABLE)
        message = blocked_exit_message(character.zone, exit_obj.key)
        if message:
            return Block(Restriction.CLOSED, message)
        denied = permission_block(character, exit_obj)
        if denied:
            return denied
    profile = character.profile_snapshot() if profile is None else profile
    block = entry_restriction(character, destination.db.zone_id, exit_obj=exit_obj,
                              now=now, profile=profile, map_doors=map_doors)
    if not block and profile.get("combat_target"):
        return Block(Restriction.COMBAT, "전투 중에는 이동할 수 없습니다. '도망'으로 교전을 끝내세요.")
    return block


def entry_message(character, destination):
    zone = destination if isinstance(destination, str) else destination.db.zone_id
    block = entry_restriction(character, zone)
    return block.reason if block else None


def can_enter(character, destination):
    return entry_message(character, destination) is None
