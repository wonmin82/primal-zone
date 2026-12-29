"""지역별 정의와 모든 배치 원본을 검사한 뒤 생성·감사용 인덱스를 만든다."""

from collections.abc import Mapping

from world.actors.catalog import CAPABILITIES, FIXED, shop_definition, trainer_definition
from world.actors.hostile_content import HOSTILE_ACTORS, combat_view
from world.actors.schema import ActorDefinition, ActorSpawn
from world.actors.validation import ActorDefinitionError, valid_identity, validate_definitions
from world.dialogue_intents import SERVICE_INTENTS

from .interactables import ACTIONS


def _rows(packages, field, issues):
    for path, region in packages:
        rows = getattr(region, field)
        if not isinstance(rows, (list, tuple)):
            issues.append(f"{path}.{field}: 목록 형식 오류")
            continue
        for i, row in enumerate(rows):
            yield f"{path}.{field}[{i}]", region.id, row


def _npcs(interactables, issues):
    for identity, actor in FIXED.items():
        yield identity, actor
    for identity, row in interactables.items():
        if not isinstance(row, Mapping):
            continue
        kind = row.get("typeclass")
        try:
            if kind == "Shopkeeper":
                yield identity, shop_definition(identity, row)
            elif kind in ("TrainingManager", "SkillTrainer", "AttributeTrainer"):
                yield identity, trainer_definition(identity, row)
        except (KeyError, TypeError) as error:
            issues.append(f"INTERACTABLES[{identity}]: NPC 형식 오류 {error}")


def _matches_npc(actor, row, kind):
    if not isinstance(kind, str) or kind not in SERVICE_INTENTS or kind not in ACTIONS:
        return False
    if ("dialogue" not in actor.capabilities or actor.profiles["dialogue"]["role"] != kind
            or actor.name != row.get("name") or not isinstance(row.get("aliases"), (tuple, list))
            or actor.aliases != tuple(row["aliases"]) or not isinstance(row.get("actions"), (tuple, list))
            or tuple(row["actions"]) != ACTIONS[kind]):
        return False
    # Shop and trainer definitions are built directly from the linked service row.
    if kind == "Shopkeeper":
        return ("shop" in actor.capabilities and isinstance(row.get("shop_id"), str)
                and actor.action_provider_id == "shop." + row["shop_id"])
    if kind in ("TrainingManager", "SkillTrainer", "AttributeTrainer"):
        if "training" not in actor.capabilities:
            return False
        fields = {"skill_id", "attribute_id"}.intersection(row)
        if kind == "TrainingManager":
            return not fields and actor.action_provider_id == "world.trainingmanager"
        field, prefix = ("skill_id", "skill.") if kind == "SkillTrainer" else ("attribute_id", "attribute.")
        return (fields == {field} and isinstance(row[field], str)
                and actor.action_provider_id == prefix + row[field])
    if kind in ("Doctor", "SettlementOfficer"):
        template = FIXED["doctor" if kind == "Doctor" else "salvage_officer"]
        return (set(template.capabilities) <= set(actor.capabilities)
                and actor.action_provider_id == template.action_provider_id)
    return kind in ("Commander", "Pathfinder") and actor.action_provider_id == "actor.entity"


def _legacy(index, spawn_id):
    for zone, room in index.rooms.items():
        path = index.sources["room", zone]
        enemies = room.get("enemies")
        overrides = room.get("spawn_ids", {})
        if not isinstance(enemies, (list, tuple)) or not isinstance(overrides, dict):
            index.issues.append(f"{path}: 배치 형식 오류, Spawn 검사 생략")
            continue
        for key in overrides:
            if key not in enemies:
                index.issues.append(f"{path}.spawn_ids[{key}]: 사용되지 않는 Spawn ID")
        for i, enemy in enumerate(enemies):
            source = f"{path}.enemies[{i}]"
            if not isinstance(enemy, str) or enemy not in index.enemies:
                index.issues.append(f"{source}: 미등록 적 {enemy!r}")
                continue
            if enemy in overrides:
                source += f" ({path}.spawn_ids[{enemy}])"
            yield source, ActorSpawn(spawn_id(room, zone, enemy), enemy, zone)


def collect(index, packages, interactables, reserve, spawn_id):
    issues = index.issues

    def define(actor, source):
        if not isinstance(actor, ActorDefinition) or not reserve("actor", actor.id, source):
            issues.append(f"{source}: Actor 정의 오류")
            return False
        try:
            validate_definitions((actor,), CAPABILITIES)
        except ActorDefinitionError as error:
            issues.append(f"{source}: {error}")
            return False
        index.actors[actor.id] = actor
        return True

    for identity, row in index.enemies.items():
        source = index.sources["enemy", identity]
        actor = HOSTILE_ACTORS.get(identity)
        if actor is None or combat_view(actor) != row:
            issues.append(f"{source}: 기존 Actor 정의와 불일치")
        else:
            define(actor, source)
    candidates = []
    for identity, actor in _npcs(interactables, issues):
        source = f"actors.catalog[{identity}] ↔ interactables.INTERACTABLES[{identity}]"
        if define(actor, source):
            row = interactables.get(identity)
            if isinstance(row, Mapping):
                candidates.append((source, ActorSpawn(identity, identity, row.get("room"))))
            else:
                issues.append(f"{source}: INTERACTABLES[{identity}] 누락")
    for source, region, actor in _rows(packages, "actors", issues):
        if define(actor, source) and "combat" in actor.capabilities and reserve("enemy", actor.id, source):
            row = combat_view(actor)
            index.enemies[actor.id] = row
            index.region_enemies.setdefault(region, {})[actor.id] = row

    legacy = {}
    for path, spawn in _legacy(index, spawn_id):
        legacy[spawn.room_id, spawn.actor_id] = path
        candidates.append((path, spawn))
    for path, _, spawn in _rows(packages, "spawns", issues):
        if not isinstance(spawn, ActorSpawn):
            issues.append(f"{path}: ActorSpawn 형식 오류")
            continue
        if isinstance(spawn.room_id, str) and isinstance(spawn.actor_id, str):
            previous = legacy.get((spawn.room_id, spawn.actor_id))
            if previous:
                issues.append(f"{path}: 신구 배치 혼합 ({previous})")
        candidates.append((path, spawn))

    for identity in interactables:
        source = f"interactables.INTERACTABLES[{identity}]"
        reserve("facility", identity, source)
        if identity in index.enemies:
            issues.append(f"{source}: 적 정의와 ID 중복 ({index.sources['enemy', identity]})")
    validated = []
    for path, spawn in candidates:
        if not reserve("spawn", spawn.id, path):
            continue
        if not valid_identity(spawn.id):
            issues.append(f"{path}: Spawn ID 형식 오류 {spawn.id!r}")
            continue
        actor_id, zone = spawn.actor_id, spawn.room_id
        actor = index.actors.get(actor_id) if isinstance(actor_id, str) else None
        if not actor or not valid_identity(zone) or zone not in index.rooms:
            issues.append(f"{path}: Spawn Actor/Room 참조 오류 {spawn}")
            continue
        facility = index.sources.get(("facility", spawn.id))
        if facility and (spawn.id != actor_id or actor_id in index.enemies):
            issues.append(f"{path}: Spawn {spawn.id} 시설 ID 침범 ({facility})")
            continue
        if actor_id in index.enemies and index.rooms[zone].get("safe"):
            issues.append(f"{path}: 안전 지역 {zone} 적 배치 ({index.sources['room', zone]})")
        index.by_actor.setdefault(actor_id, []).append(spawn)
        index.by_room.setdefault(zone, []).append(spawn)
        validated.append(spawn)

    for identity, row in interactables.items():
        if not isinstance(row, Mapping):
            continue
        actor = index.actors.get(identity)
        kind = row.get("typeclass")
        if actor is None and (not isinstance(kind, str) or kind not in SERVICE_INTENTS):
            continue
        matches = index.by_actor.get(identity, [])
        if (actor and len(matches) == 1 and matches[0].room_id == row.get("room")
                and _matches_npc(actor, row, kind)):
            index.npc_links[identity] = matches[0].id
        else:
            origins = [index.sources["spawn", s.id] for s in matches]
            issues.append(f"INTERACTABLES[{identity}]: NPC 정의·배치 불일치 {origins}")
    for spawn in validated:
        if spawn.actor_id not in index.enemies and spawn.actor_id not in index.npc_links:
            issues.append(f"{index.sources['spawn', spawn.id]}: NPC {spawn.actor_id} 연결 누락")
    index.spawns.update((s.id, s) for s in validated)
    try:
        validate_definitions(index.actors, CAPABILITIES, validated, room_ids=index.rooms)
    except ActorDefinitionError as error:
        issues.append(f"ActorSpawn: {error}")
