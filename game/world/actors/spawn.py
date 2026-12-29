"""명시적 Actor Spawn 생성. 기존 실물의 위치·진행 상태는 재설정하지 않는다."""

from copy import deepcopy

from django.db.models import Q
from evennia import create_object
from evennia.objects.models import ObjectDB
from evennia.objects.objects import DefaultRoom

from world.content import REGISTRY
from world.multiplayer import world_change
from world.selection_numbers import keys

from . import content
from .validation import ActorDefinitionError, validate_definitions, validate_initial_hp


def _mutable(value):
    if hasattr(value, "items"):
        return {key: _mutable(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_mutable(item) for item in value]
    return deepcopy(value)


def ensure_spawn(spawn, room, *, index=None):
    """개별 배치 선언을 검증한 뒤 실물을 확보한다."""
    validate_definitions(content.ACTORS, content.CAPABILITIES, (spawn,), index=index)
    return _ensure_spawn(spawn, room)


def ensure_registered_spawns(rooms):
    """Bootstrap에서 정적 배치 집합을 한 번 검증한다."""
    from world.actions.manifest import get_index

    validate_definitions(content.ACTORS, content.CAPABILITIES, content.ACTOR_SPAWNS,
                         index=get_index(), room_ids=rooms)
    with world_change():
        for spawn in content.ACTOR_SPAWNS.values():
            _ensure_spawn(spawn, rooms[spawn.room_id])


def _ensure_spawn(spawn, room):
    from typeclasses.actors import Actor

    from world.bootstrap import CATEGORY

    if not isinstance(room, DefaultRoom) or not room.pk:
        raise ActorDefinitionError("실제 Room이 필요합니다.")
    definition = content.ACTORS[spawn.actor_id]
    with world_change():
        room_ids = ObjectDB.objects.filter(db_tags__db_key=spawn.room_id, db_tags__db_category=CATEGORY)
        if (room.db.zone_id != spawn.room_id
                or room.tags.get(category=CATEGORY, return_list=True) != [spawn.room_id]
                or list(room_ids.values_list("pk", flat=True).distinct()) != [room.pk]):
            raise ActorDefinitionError("Spawn의 Room 정체성이 일치하지 않습니다.")
        existing = list(ObjectDB.objects.filter(db_tags__db_key=spawn.id,
                                              db_tags__db_category="primal_actor_spawn").distinct())
        if len(existing) > 1:
            raise ActorDefinitionError("동일 Spawn 실물이 중복되어 있습니다.")
        if existing:
            actor = existing[0]
            if not isinstance(actor, Actor) or actor.actor_id != spawn.actor_id or actor.spawn_id != spawn.id:
                raise ActorDefinitionError("기존 Spawn의 Actor 정체성이 일치하지 않습니다.")
            if spawn.actor_id in REGISTRY.fixed:
                _require_fixed_position(actor, spawn)
            if actor.supports_shared_combat:
                actor.attributes.remove("suppression")
                if actor.db.suppressions is None or not actor.db.combatants:
                    actor.db.suppressions = {}
                from world.loot_rules import boss_hp, updated_enemy_hp

                profile = actor.combat_profile
                maximum = profile["hp"]
                if profile.get("boss"):
                    maximum = boss_hp(maximum, actor.db.scaling_participants or 1)
                if actor.max_hp != maximum:
                    actor.db.combat_state = {
                        **actor.db.combat_state,
                        "max_hp": maximum,
                        "hp": updated_enemy_hp(actor.hp, actor.max_hp, maximum,
                                               actor.db.state, bool(actor.db.combatants)),
                    }
            if actor.capability_active("shop") and actor.db.shop_id != definition.defaults["shop_id"]:
                actor.db.shop_id = definition.defaults["shop_id"]
            if actor.home != room:
                previous_home = actor.home
                actor.home = room
                if actor.location == previous_home and not actor.db.combatants:
                    actor.location = room
            return actor
        return create_actor(definition.id, room, spawn_id=spawn.id)


def create_actor(actor_id, location, *, name=None, spawn_id=None, selection_group=None):
    """같은 정의로 관리 Spawn과 격리 검증 실물을 생성한다."""
    from typeclasses.actors import Actor

    definition = content.ACTORS[actor_id]
    validate_initial_hp(definition)
    attributes = [("actor_id", actor_id),
                  ("selection_definition_id", actor_id),
                  ("selection_group_id", selection_group or keys.actor_group(actor_id)),
                  ("action_provider_id", definition.action_provider_id),
                  *((key, _mutable(value)) for key, value in definition.defaults.items())]
    tags = ()
    if spawn_id is not None:
        attributes.append(("spawn_id", spawn_id))
        tags = ((spawn_id, "primal_actor_spawn"),)
    with world_change():
        actor = create_object(Actor, key=name or definition.name, location=location,
                              home=location, aliases=definition.aliases,
                              attributes=attributes, tags=tags)
        if actor.supports_shared_combat:
            if spawn_id is not None:
                actor.locks.add("delete:false()")
            actor.initialize_shared_combat()
            actor.max_hp = actor.combat_profile["hp"]
        return actor


def legacy_spawn_issues():
    """운영 배치와 충돌하는 이전 형식을 읽기 전용으로 검사한다."""
    issues = []
    if ObjectDB.objects.filter(Q(db_typeclass_path="typeclasses.enemies.Enemy")
                               | Q(db_tags__db_category="primal_spawn")).exists():
        issues.append("이전 적 Spawn이 남아 있는 월드는 자동 변환할 수 없습니다.")
    npc_types = ("Commander", "Pathfinder", "Doctor", "SettlementOfficer", "Shopkeeper",
                 "GrowthTrainer", "SkillTrainer", "AttributeTrainer", "TrainingManager")
    if ObjectDB.objects.filter(
        Q(db_typeclass_path__in=[f"typeclasses.interactables.{name}" for name in npc_types])
        | Q(db_tags__db_category="primal_interactable", db_tags__db_key__in=content.NPC_LINKS.keys()),
    ).exists():
        issues.append("이전 NPC 실물이 남아 있는 월드는 자동 변환할 수 없습니다.")
    return issues


def _unique_tag(obj, identity, category):
    if obj.tags.get(category=category, return_list=True) != [identity]:
        return False
    matches = ObjectDB.objects.filter(db_tags__db_key=identity, db_tags__db_category=category)
    return list(matches.values_list("pk", flat=True).distinct()[:2]) == [obj.pk]


def _registered_identity(actor, actor_id):
    from typeclasses.actors import Actor

    if not isinstance(actor, Actor) or not actor.pk or actor.actor_id != actor_id:
        return None
    identity = actor.spawn_id
    spawn = content.ACTOR_SPAWNS.get(identity) if isinstance(identity, str) else None
    if (not spawn or spawn.actor_id != actor_id or actor_id not in content.ACTORS
            or not _unique_tag(actor, identity, "primal_actor_spawn")):
        return None
    return spawn


def _matches_position(actor, spawn):
    from world.bootstrap import CATEGORY

    room = actor.location
    if not isinstance(room, DefaultRoom) or not isinstance(room.db.zone_id, str):
        return False
    zone = room.db.zone_id
    if zone not in REGISTRY.rooms or not _unique_tag(room, zone, CATEGORY):
        return False
    return spawn.actor_id not in REGISTRY.fixed or (zone == spawn.room_id and actor.home == room)


def managed_spawn(actor, actor_id):
    """지정 정의와 유일한 관리 실물의 대응을 확인한다. 비관리 동명 대상은 제외한다."""
    spawn = _registered_identity(actor, actor_id)
    return spawn if spawn and _matches_position(actor, spawn) else None


def _require_fixed_position(actor, spawn):
    if managed_spawn(actor, spawn.actor_id) != spawn:
        raise ActorDefinitionError(f"{spawn.id}: 고정 Actor 정체성 불일치 또는 위치 이탈 (#{actor.pk})")


def check_existing_fixed_spawns():
    """최초 생성은 허용하되 기존 고정 실물은 변경 전에 대조한다."""
    fixed = {s.id: s for s in content.ACTOR_SPAWNS.values() if s.actor_id in REGISTRY.fixed}
    existing = ObjectDB.objects.filter(db_tags__db_category="primal_actor_spawn",
                                       db_tags__db_key__in=fixed).distinct()
    for actor in existing:
        tags = actor.tags.get(category="primal_actor_spawn", return_list=True)
        if len(tags) != 1 or tags[0] not in fixed:
            raise ActorDefinitionError(f"고정 Actor 관리 태그 불일치: #{actor.pk}")
        _require_fixed_position(actor, fixed[tags[0]])


def audit_registered_spawns():
    """일반 적의 이동은 보존하고 지정 대상의 이탈과 복제 실물을 진단한다."""
    found = set()
    issues = legacy_spawn_issues()
    objects = ObjectDB.objects.filter(db_tags__db_category="primal_actor_spawn").distinct()
    for actor in objects:
        spawn = _registered_identity(actor, actor.db.actor_id)
        if spawn is None:
            issues.append(f"Actor Spawn 정체성 불일치: #{actor.pk}")
            continue
        found.add(spawn.id)
        if not _matches_position(actor, spawn):
            issues.append(f"Actor Spawn 위치 이탈: {spawn.id} (#{actor.pk})")
    issues.extend(f"Actor Spawn 누락: {spawn_id}" for spawn_id in sorted(content.ACTOR_SPAWNS.keys() - found))
    return issues
