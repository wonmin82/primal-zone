"""본부에만 적용하는 고정 배치와 연결 정책."""

from ..directions import OPPOSITE_DIRECTIONS
from ..headquarters import ELEVATOR_ROOM, HQ_LANDINGS, ROOF_ROOMS, ROOF_SIDES

SUPPLY_ACCESS = {
    "outpost_equipment": ("outpost_supply_pass", True),
    "outpost_weapon": ("outpost_supply_pass", True),
    "reserved_equipment": ("special_supply_pass", False),
    "reserved_weapon": ("special_supply_pass", False),
}


def _outgoing(rooms):
    for zone, room in rooms.items():
        exits = room.get("exits")
        if isinstance(exits, dict):
            for direction, target in exits.items():
                yield zone, direction, target


def headquarters_errors(rooms, regions):
    """본부 평면 동선·시설·수직 이동을 검사한다."""
    expected = {
        "staging_room": {"남": "hq_concourse"},
        "hq_concourse": {"북": "staging_room", "서": "dock", "동": "hq_admin_office", "남": "hq_lounge"},
        "hq_admin_office": {"서": "hq_concourse"}, "hq_lounge": {"북": "hq_concourse"},
        "dock": {"북": "grass", "동": "hq_concourse"},
        "support_roof": dict(ROOF_SIDES),
    }
    for direction, zone in ROOF_SIDES.items():
        expected[zone] = {OPPOSITE_DIRECTIONS[direction]: "support_roof"}
    corridors = []
    for floor in (2, 3, 4, 5):
        positions = ("w2", "w1", "c", "e1", "e2") if floor == 5 else ("w1", "c", "e1")
        row = [f"support_{floor}f_{position}" for position in positions]
        corridors.extend(row)
        for index, zone in enumerate(row):
            expected[zone] = {}
            if index:
                expected[zone]["서"] = row[index - 1]
            if index + 1 < len(row):
                expected[zone]["동"] = row[index + 1]
    facilities = (
        ("storage_room", "support_2f_w1", "북"), ("supply_shop", "support_2f_c", "북"),
        ("salvage_office", "support_2f_e1", "북"),
        ("medical_waiting", "support_3f_w1", "북"), ("infirmary", "support_3f_c", "북"),
        ("recovery_room", "support_3f_e1", "북"),
        ("training_room", "support_4f_w1", "북"), ("survival_training_room", "support_4f_w1", "남"),
        ("training_office", "support_4f_c", "북"), ("tactics_room", "support_4f_c", "남"),
        ("shooting_range", "support_4f_e1", "북"), ("medical_training_room", "support_4f_e1", "남"),
        ("armor_shop", "support_5f_w1", "북"), ("weapon_shop", "support_5f_e1", "북"),
        ("outpost_equipment", "support_5f_w2", "북"), ("outpost_weapon", "support_5f_e2", "북"),
        ("reserved_equipment", "support_5f_w2", "남"), ("reserved_weapon", "support_5f_e2", "남"),
    )
    for facility, corridor, direction in facilities:
        expected[facility] = {OPPOSITE_DIRECTIONS[direction]: corridor}
        expected[corridor][direction] = facility
    for index, (_, landing, stairs) in enumerate(HQ_LANDINGS):
        expected[landing].update({"계단": stairs, "승강기": ELEVATOR_ROOM})
        expected[stairs] = {"나가기": landing}
        if index + 1 < len(HQ_LANDINGS):
            expected[stairs]["위"] = HQ_LANDINGS[index + 1][2]
        if index:
            expected[stairs]["아래"] = HQ_LANDINGS[index - 1][2]
    issues = []
    for zone, (credential, available) in SUPPLY_ACCESS.items():
        access = rooms.get(zone, {}).get("access")
        if not isinstance(access, dict):
            issues.append(f"headquarters.room[{zone}].access: 필수 출입 조건 누락 또는 형식 오류")
            continue
        if access.get("credential") != credential:
            issues.append(f"headquarters.room[{zone}].access.credential: {credential} 필요")
        if access.get("available") is not available:
            issues.append(f"headquarters.room[{zone}].access.available: {available} 필요")
    for zone in sorted(ROOF_ROOMS):
        room = rooms.get(zone, {})
        if zone not in regions.get("headquarters", {}).get("rooms", ()) or room.get("safe") is not True or room.get("enemies") != []:
            issues.append(f"{zone}: 옥상은 headquarters의 안전한 비전투 Room이어야 합니다.")
        if room.get("exposure") != "outdoor" or room.get("light_profile") != "natural":
            issues.append(f"{zone}: 옥상 환경은 outdoor/natural이어야 합니다.")
        for field in ("hints", "requires", "quest", "items", "rewards"):
            if room.get(field):
                issues.append(f"{zone}: 옥상 검증 Room에는 {field}를 둘 수 없습니다.")
    for zone, exits in expected.items():
        if rooms.get(zone, {}).get("exits") != exits:
            issues.append(f"{zone}: 본부 5층 출구 배치가 올바르지 않습니다.")
    for zone in corridors:
        blocked = rooms.get(zone, {}).get("blocked_exits", {})
        if not isinstance(blocked, dict) or set(blocked) != {"북", "남"} - set(expected[zone]):
            issues.append(f"{zone}: 본부 폐쇄 출입구 배치가 올바르지 않습니다.")
    incoming_by_target = {}
    for zone, direction, target in _outgoing(rooms):
        if isinstance(target, str):
            incoming_by_target.setdefault(target, []).append((zone, direction))
    for facility, corridor, direction in facilities:
        incoming = incoming_by_target.get(facility, [])
        if incoming != [(corridor, direction)]:
            issues.append(f"{facility}: 시설 Room은 지정 복도에서만 연결되어야 합니다.")
    return issues


def elevator_errors(rooms, regions):
    issues, region = [], regions.get("headquarters", {}).get("rooms", ())
    if rooms.get(ELEVATOR_ROOM, {}).get("exits") != {label: landing for label, landing, _ in HQ_LANDINGS}:
        issues.append("승강기 Room은 여섯 층별 실제 출구만 가져야 합니다.")
    if ELEVATOR_ROOM not in region:
        issues.append("승강기 Room은 headquarters Region에 속해야 합니다.")
    for _, landing, stairs in HQ_LANDINGS:
        exits = rooms.get(landing, {}).get("exits")
        if not isinstance(exits, dict):
            issues.append(f"{landing}.exits: 출구 형식 오류로 승강기 진입 검사 생략")
        elif exits.get("승강기") != ELEVATOR_ROOM:
            issues.append(f"{landing}: 승강기 진입 출구가 올바르지 않습니다.")
        room = rooms.get(stairs, {})
        if (stairs not in region or not room.get("safe") or room.get("enemies") != []
                or room.get("exposure") != "indoor" or room.get("light_profile") != "artificial"
                or room.get("recovery") or room.get("hints")):
            issues.append(f"{stairs}: 안전한 실내 계단 Room이며 추가 서비스/회복이 없어야 합니다.")
    incoming = {(zone, direction) for zone, direction, target in _outgoing(rooms)
                if target == ELEVATOR_ROOM}
    if incoming != {(landing, "승강기") for _, landing, _ in HQ_LANDINGS}:
        issues.append("승강기 진입은 여섯 중앙 공간의 실제 승강기 출구만 허용합니다.")
    return issues
