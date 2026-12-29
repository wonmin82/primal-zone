"""임무 기반 진입 조건의 읽기 전용 판정. 이동과 관찰은 차단 결과를 따로 사용한다."""

from world.content import DIRECTION_ALIASES, DIRECTION_SHORTCUTS, REGIONS, ROOM_REGION, ROOMS


def blocked_exit_message(zone, direction):
    """폐쇄 방향은 목적지 없이 콘텐츠 문구만 반환한다. 실제 출구 alias를 재사용한다."""
    direction = direction.strip().lower()
    direction = DIRECTION_SHORTCUTS.get(direction, direction)
    for key, message in ROOMS.get(zone, {}).get("blocked_exits", {}).items():
        if direction in (key, DIRECTION_ALIASES.get(key)):
            return message
    return None


def entry_block(profile, destination_zone):
    region = REGIONS.get(ROOM_REGION.get(destination_zone), {})
    quests = profile.get("quests", {})
    for source in (region, ROOMS.get(destination_zone, {})):
        requirement = source.get("requires")
        if not requirement:
            continue
        progress = quests.get(requirement["quest"], {})
        if not progress.get(requirement["flag"]) or any(
            not progress.get(flag) for flag in requirement.get("also", ())
        ):
            return requirement
    return None
