"""등록 시 방 ID와 실물의 방 PK에 동일하게 적용하는 B-1 키 규칙."""


def normalized(value):
    return "".join(str(value).split()).translate(str.maketrans("", "", ".-_")).casefold()


def asset_name(entry, items, currency):
    return currency["name"] if entry["kind"] == "currency" else items[entry["id"]]["name"]


def room_scope(room):
    return f"room:{room}"


def actor_group(actor_id):
    return f"actor:{actor_id}"


def actor(actor_id, name):
    return actor_group(actor_id), name


def facility(definition, name, *, typeclass=None):
    return (f"definition:{definition}" if definition else f"typeclass:{typeclass}"), name


def ground_source(name):
    return "world:ground_source", name


CORPSE = ("world:corpse", "시체")
DOOR = ("world:door", "문")
