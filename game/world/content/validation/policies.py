"""공통 판매·설치 계약과 기존 월드에 필요한 고정 정책."""

from collections.abc import Mapping

REQUIRED_SHOPS = ("supply", "weapon", "armor", "outpost_weapon", "outpost_equipment")
CATEGORIES = {"weapon", "hand_equipment", "armor", "equipment", "tool", "consumable", "magazine", "ammo"}
FIXED_ENDPOINTS = {
    "hq_admin_door": (("hq_concourse", "동", "hq_admin_office"), ("hq_admin_office", "서", "hq_concourse")),
    "recovery_room_door": (("support_3f_e1", "북", "recovery_room"), ("recovery_room", "남", "support_3f_e1")),
}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def shop_errors(shops, items):
    issues = [f"shops/{key}: 필수 상점 누락" for key in REQUIRED_SHOPS if key not in shops]
    for shop_id, definition in shops.items():
        path = f"shops/{shop_id}"
        if not _text(shop_id):
            issues.append(f"{path}: 상점 ID가 올바르지 않습니다.")
        if not isinstance(definition, Mapping) or set(definition) != {"purchase_catalog", "accepts"}:
            issues.append(f"{path}: purchase_catalog와 accepts가 필요합니다. 상품 검사 생략")
            continue
        accepts = definition["accepts"]
        if not isinstance(accepts, (tuple, list)) or not accepts or any(
            not _text(category) or category not in CATEGORIES for category in accepts
        ):
            issues.append(f"{path}: 매입 category가 올바르지 않습니다.")
        catalog = definition["purchase_catalog"]
        if not isinstance(catalog, (tuple, list)):
            issues.append(f"{path}: catalog는 가격 없이 item ID 목록만 가져야 합니다. 상품 검사 생략")
            continue
        if not catalog:
            issues.append(f"{path}: 상점 판매 목록이 비었습니다.")
        seen = set()
        for index, item in enumerate(catalog):
            source = f"{path}/purchase_catalog[{index}]/{item}"
            if not _text(item) or not isinstance(items.get(item), Mapping):
                issues.append(f"{source}: 상점 아이템 정의가 없습니다. 가격 검사 생략")
                continue
            if item in seen:
                issues.append(f"{source}: 같은 catalog에서 아이템이 중복되었습니다.")
            seen.add(item)
            row = items[item]
            price = row.get("purchase_unit_value", row.get("value"))
            quantity = row.get("purchase_quantity", 1)
            if type(price) is not int or price <= 0 or type(quantity) is not int or quantity <= 0:
                issues.append(f"{source}: 가격과 구매 수량은 양의 정수여야 합니다.")
    return issues


def _endpoint_errors(path, pair, rooms, owners):
    if not isinstance(pair, (tuple, list)) or len(pair) != 2:
        return [f"{path}: endpoint 두 개가 필요합니다. 왕복 검사 생략"]
    issues = []
    for index, endpoint in enumerate(pair):
        source = f"{path}/endpoints[{index}]"
        if not isinstance(endpoint, (tuple, list)) or len(endpoint) != 3 or not all(map(_text, endpoint)):
            issues.append(f"{source}: 출발지·방향·목적지가 필요합니다. 연결 검사 생략")
            continue
        origin, direction, destination = endpoint
        previous = owners.setdefault((origin, direction), source)
        if previous != source:
            issues.append(f"{source}: {origin}/{direction} endpoint 중복 ({previous})")
        room = rooms.get(origin)
        exits = room.get("exits") if isinstance(room, Mapping) else None
        if not isinstance(exits, Mapping) or exits.get(direction) != destination:
            issues.append(f"{source}: {origin}/{direction} → {destination} 정적 연결 손상")
    if not issues and (pair[0][0] == pair[0][2] or pair[0][0] != pair[1][2] or pair[0][2] != pair[1][0]):
        issues.append(f"{path}: 서로 다른 두 방을 왕복하는 endpoint가 필요합니다.")
    return issues


def door_errors(doors, rooms, items, interactables):
    issues = [f"doors/{key}: 필수 문 누락" for key in FIXED_ENDPOINTS if key not in doors]
    owners = {}
    for identity, definition in doors.items():
        path = f"doors/{identity}"
        if not _text(identity) or len(identity) > 80:
            issues.append(f"{path}: 문 ID가 올바르지 않습니다.")
        if not isinstance(definition, Mapping):
            issues.append(f"{path}: 문 정의가 필요합니다. endpoint 및 정책 검사 생략")
            continue
        name, aliases = definition.get("name"), definition.get("aliases")
        if not _text(name) or len(name) > 100 or not isinstance(aliases, (tuple, list)) or not all(map(_text, aliases)):
            issues.append(f"{path}: 문 이름과 별칭 목록이 올바르지 않습니다.")
        pair = definition.get("endpoints")
        issues.extend(_endpoint_errors(path, pair, rooms, owners))
        if identity in FIXED_ENDPOINTS and pair != FIXED_ENDPOINTS[identity]:
            issues.append(f"{path}: 고정 endpoint가 다릅니다.")
        state = definition.get("initial_state")
        if identity == "hq_admin_door":
            if (state != "LOCKED" or definition.get("lockable") is not True
                    or definition.get("key_id") != "hq_admin_key" or definition.get("inside_room_id") != "hq_admin_office"):
                issues.append(f"{path}: 관리실 문 정책 불일치")
        else:
            if (state not in ("OPEN", "CLOSED") or definition.get("lockable") is not False
                    or definition.get("key_id") != "" or definition.get("inside_room_id") != ""):
                issues.append(f"{path}: 일반 문은 잠금·열쇠를 지원하지 않습니다.")
            if identity == "recovery_room_door" and state != "OPEN":
                issues.append(f"{path}: 회복실 문 정책 불일치")
    cabinet = interactables.get("hq_admin_key_cabinet")
    if (not isinstance(cabinet, Mapping) or cabinet.get("room") != "hq_lounge"
            or cabinet.get("typeclass") != "AdminKeyCabinet" or cabinet.get("actions") not in (("조사",), ["조사"])):
        issues.append("interactables/hq_admin_key_cabinet: 관리실 열쇠함 배치/조사 불일치")
    key = items.get("hq_admin_key")
    if not isinstance(key, Mapping) or key.get("item_type") != "key":
        issues.append("items/hq_admin_key: 관리실 열쇠 타입 불일치")
    return issues
