"""임무 단계의 형식과 실제 배치·선행 플래그를 독립적으로 대조한다."""

import re
from collections import defaultdict
from collections.abc import Mapping

from world.content.interactables import ACTIONS
from world.content.items import ITEMS
from world.content.validation.quest_effects import investigation_errors, reward_errors
from world.dialogue_intents import (
    GREETING,
    MISSION,
    intent_errors,
    intents_for,
    quest_intents,
    recognize,
)

# 기존 서비스가 직접 읽거나 쓰는 저장 키와 실제 제공자만 고정한다.
# 이후 임무의 진행 방식은 이 표로 제한하지 않는다.
LEGACY_BINDINGS = {
    "radio_tower": {
        "started": ("commander", "npc", "Commander", None),
        "record_read": ("maintenance_log", "object", "MaintenanceLog", "조사"),
        "generator_fixed": ("generator", "object", "Generator", "수리"),
        "boss_defeated": ("alpha", "hostile", None, None),
        "claimed": ("commander", "npc", "Commander", None),
    },
    "deep_jungle": {
        "started": ("pathfinder", "npc", "Pathfinder", None),
        "watch_marked": ("watch_marker", "object", "WatchMarker", "조사"),
        "road_marked": ("water_marker", "object", "WaterMarker", "조사"),
        "gate_open": ("signal_device", "object", "SignalDevice", "조사"),
        "boss_defeated": ("jungle_apex", "hostile", None, None),
        "claimed": ("pathfinder", "npc", "Pathfinder", None),
    },
}


def _legacy_contract(identity, quest):
    path = f"quests/{identity}"
    if identity == "radio_tower":
        amount, credential = 100, "outpost_supply_pass"
        if "requires" in quest:
            yield f"{path}/requires: 첫 임무는 선행 조건을 허용하지 않습니다."
    else:
        amount, credential = 120, "special_supply_pass"
        if quest.get("requires") not in (("radio_tower", "claimed"), ["radio_tower", "claimed"]):
            yield f"{path}/requires: 통신탑 최종 보고가 필요합니다."
    rewards = quest.get("rewards")
    if isinstance(rewards, Mapping):
        expected = {"xp": amount, "credits": amount, "items": {"bandage": 3}, "credential": credential}
        for key, value in expected.items():
            if rewards.get(key) != value:
                yield f"{path}/rewards/{key}: 기존 보고 보상 불일치"


def _legacy_errors(identity, steps, interactables):
    actual = {flag: (target, role) for _, flag, target, role in steps}
    for flag, (target, role, kind, action) in LEGACY_BINDINGS.get(identity, {}).items():
        path = f"quests/{identity}/steps/{flag}"
        if actual.get(flag) != (target, role):
            yield f"{path}: 필수 진행 필드와 {target}/{role} 연결 필요"
        if kind is not None:
            provider = interactables.get(target)
            if not isinstance(provider, Mapping) or provider.get("typeclass") != kind:
                yield f"{path}: {target}의 {kind} 역할 누락, 행동 검사 생략"
            elif action:
                actions = provider.get("actions")
                if not isinstance(actions, (list, tuple)) or action not in actions:
                    yield f"{path}: {target}의 {action} 행동 누락"


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _fields(value, size):
    return isinstance(value, (tuple, list)) and len(value) == size and all(map(_text, value))


def _steps(path, quest, issues):
    steps = quest.get("steps")
    if not isinstance(steps, (tuple, list)):
        issues.append(f"{path}/steps: 단계 목록 누락 또는 형식 오류로 단계 검사 생략")
        return []
    hints = quest.get("hints")
    if not isinstance(hints, (tuple, list)) or len(hints) != len(steps) + 1 or not all(map(_text, hints)):
        issues.append(f"{path}/hints: 단계별 안내와 최종 완료 안내가 필요합니다.")
    valid = []
    for index, step in enumerate(steps):
        source = f"{path}/steps[{index}]"
        if not _fields(step, 4) or step[2] not in ("npc", "object", "hostile"):
            issues.append(f"{source}: 플래그·대상·역할·문구 오류로 대상 검사 생략")
            continue
        valid.append((source, *step[:3]))
    flags = [flag for _, flag, _, _ in valid]
    if len(set(flags)) != len(flags):
        issues.append(f"{path}/steps: 임무 플래그 중복")
    if not flags or flags[0] != "started" or flags[-1] != "claimed":
        issues.append(f"{path}/steps: 첫 started와 마지막 claimed가 필요합니다.")
    elif valid[0][2:] != valid[-1][2:] or valid[0][3] != "npc":
        issues.append(f"{path}/steps: 수락과 보고는 같은 담당 NPC가 필요합니다.")
    return valid


def _prerequisite_errors(requires, flags):
    issues, edges = [], {}
    for identity, pair in requires.items():
        source = f"quests/{identity}/requires"
        if not _fields(pair, 2):
            issues.append(f"{source}: 선행 임무와 플래그 쌍이 필요합니다. 참조 검사 생략")
        elif pair[1] not in flags.get(pair[0], ()):
            issues.append(f"{source}: 선행 임무 필드 {pair[0]}/{pair[1]}가 없습니다.")
        else:
            edges[identity] = pair[0]
    checked = set()
    for identity in edges:
        chain = {}
        while identity in edges and identity not in checked:
            if identity in chain:
                cycle = [*list(chain)[chain[identity]:], identity]
                issues.append(f"quests/{identity}/requires: 선행 임무 순환 {' → '.join(cycle)}")
                break
            chain[identity] = len(chain)
            identity = edges[identity]
        checked.update(chain)
    return issues


def _gate_errors(path, requirement, flags, *, allow_empty):
    if not isinstance(requirement, Mapping):
        return [f"{path}: 진입 조건 형식 오류로 참조 검사 생략"]
    if not requirement:
        return [] if allow_empty else [f"{path}: 지역 진입 조건을 비워 둘 수 없습니다."]
    issues = [f"{path}/{key}: 지원하지 않는 진입 조건 필드입니다." for key in requirement
              if key not in ("quest", "flag", "also", "message", "observe_message")]
    quest, flag = requirement.get("quest"), requirement.get("flag")
    if not _text(quest) or not _text(flag) or flag not in flags.get(quest, ()):
        issues.append(f"{path}: Gate 진행 필드 {quest}/{flag}가 없습니다.")
    extra = requirement.get("also", ())
    if not isinstance(extra, (list, tuple)) or not _text(quest) or any(
        not _text(key) or key not in flags.get(quest, ()) for key in extra
    ):
        issues.append(f"{path}/also: 추가 진행 필드 오류")
    if not _text(requirement.get("message")):
        issues.append(f"{path}/message: 진입 거절 문구가 필요합니다.")
    if "observe_message" in requirement and not _text(requirement["observe_message"]):
        issues.append(f"{path}/observe_message: 관찰 차단 문구는 비어 있지 않은 문자열이어야 합니다.")
    return issues


def _dialogue_errors(registry, assignments, quests, rooms):
    for target, spawn_id in registry.npc_links.items():
        actor = registry.actors[target]
        dialogue = actor.profiles["dialogue"]
        if intents_for(dialogue["role"]) is not MISSION:
            continue
        source = f"actors/{target}"
        if any(not _text(dialogue[key]) for key in ("region_alias", "mission", "region") if key in dialogue):
            yield f"{source}: 대사·별칭 형식 오류"
            continue
        # Reserve the full vocabulary before filtering unavailable topics.
        alias = dialogue.get("region_alias")
        if alias and recognize(MISSION, alias):
            yield f"{source}: 지역 별칭 충돌: {alias}"
        identity = assignments.get(target)
        rewards = quests.get(identity, {}).get("rewards")
        credential = rewards.get("credential") if isinstance(rewards, Mapping) else None
        topics = quest_intents(dialogue, identity, credential) if identity else (GREETING,)
        yield from intent_errors(target, topics)
        keywords = {item.keyword for item in topics}
        lines = [(f"{source}/{field}", dialogue.get(field)) for field in ("mission", "region")]
        if identity:
            if "region" not in dialogue:
                lines.append((f"{source}/presentation/description", actor.presentation.description))
            quest = quests[identity]
            lines.append((f"quests/{identity}/name", quest.get("name")))
            hints = quest.get("hints")
            if isinstance(hints, (tuple, list)):
                lines.extend((f"quests/{identity}/hints/{i}", hint) for i, hint in enumerate(hints))
        for path, line in lines:
            if not _text(line):
                continue
            for word in re.findall(r"〈([^〉]*)〉", line):
                if word not in keywords:
                    yield f"{path}: 미지원 대화 키워드 〈{word}〉"
        zone = registry.spawns[spawn_id].room_id
        hints = rooms[zone].get("hints", ())
        if isinstance(hints, (list, tuple)):
            for hint in hints:
                if (isinstance(hint, Mapping) and hint.get("target") == target and "intent" in hint
                        and hint["intent"] not in tuple(item.intent_id for item in topics)):
                    yield f"{zone}: {target}의 미지원 임무 화제 {hint['intent']}"


def quest_errors(quests, rooms, enemies, interactables, *, registry=None, fixed=None, items=ITEMS):
    issues, flags, requires = [], {}, {}
    spawns, targets = defaultdict(list), defaultdict(list)
    if registry is not None:
        for spawn in registry.spawns.values():
            spawns[spawn.actor_id].append((spawn.room_id, registry.sources["spawn", spawn.id]))
    else:
        for zone, room in rooms.items():
            if isinstance(room, Mapping) and isinstance(room.get("enemies"), (tuple, list)):
                for enemy in room["enemies"]:
                    if _text(enemy):
                        spawns[enemy].append(zone)

    owners = {}
    assignments = {}
    for identity in LEGACY_BINDINGS:
        if identity not in quests:
            issues.append(f"quests/{identity}: 기존 임무 누락")
    for identity, quest in quests.items():
        path = f"quests/{identity}"
        if not isinstance(quest, Mapping):
            issues.append(f"{path}: 임무 형식 오류로 단계 검사 생략")
            continue
        if not _text(quest.get("name")):
            issues.append(f"{path}/name: 임무 이름이 필요합니다.")
        if "requires" in quest:
            requires[identity] = quest["requires"]
        steps = _steps(path, quest, issues)
        issues.extend(_legacy_errors(identity, steps, interactables))
        for key in quest:
            if key not in ("name", "steps", "requires", "visible_from_start", "hints",
                           "rewards", "investigations"):
                issues.append(f"{path}/{key}: 지원하지 않는 임무 필드")
        if type(quest.get("visible_from_start", False)) is not bool:
            issues.append(f"{path}: 공개 조건 형식 오류")
        objects = {flag: target for _, flag, target, role in steps if role == "object"}
        if identity in LEGACY_BINDINGS:
            issues.extend(_legacy_contract(identity, quest))
            if [step[1] for step in steps] != list(LEGACY_BINDINGS[identity]):
                issues.append(f"{path}: 기존 단계 순서 불일치")
            objects = {}
        issues.extend(investigation_errors(identity, quest.get("investigations", {}), objects, items))
        issues.extend(reward_errors(identity, quest.get("rewards", {}), items))
        flags[identity] = {flag for _, flag, _, _ in steps}
        seen_kill = False
        for source, flag, target, role in steps:
            if role == "hostile":
                seen_kill = True
            if role == "object" and seen_kill:
                issues.append(f"{source}: 처치 전에 조사 단계를 선언해야 합니다.")
            if role == "npc" and flag not in ("started", "claimed"):
                issues.append(f"{source}: 중간 NPC 단계는 지원하지 않습니다.")
            if role == "object" and (flag == "boss_defeated" or target in (
                    "supply_cache", "hq_admin_key_cabinet", "emergency_light_cache", "jungle_cache")):
                issues.append(f"{source}: 조사 단계와 전용 대상 불일치")
            if role == "object" or flag == "started":
                if target in owners:
                    issues.append(f"{source}: {target} 중복 연결 {owners[target]}")
                owners[target] = source
            if registry is not None:
                if fixed is not None and role in ("hostile", "npc"):
                    fixed.add(target)
                if role == "npc" and target not in registry.npc_links:
                    issues.append(f"{source}: {target} 담당 NPC 관리 배치 불일치 {spawns[target]}")
                if role == "object" and target in registry.npc_links:
                    issues.append(f"{source}: {target} 조사 시설과 NPC 중복")
            if role == "hostile":
                targets[target].append(identity)
                enemy = enemies.get(target)
                if not isinstance(enemy, Mapping):
                    issues.append(f"{source}: 단계 대상 {target} 정의가 없습니다. 보스 검사 생략")
                    continue
                if flag != "boss_defeated" or enemy.get("boss") is not True or enemy.get("boss_quest") != identity:
                    issues.append(f"{source}: enemies/{target}/boss_quest와 boss_defeated 연결 불일치")
                if len(spawns[target]) != 1:
                    issues.append(f"{source}: 보스 {target} 배치가 1개여야 합니다. 현재 {spawns[target]}")
                continue
            row = interactables.get(target)
            if not isinstance(row, Mapping) or not _text(row.get("room")) or row["room"] not in rooms:
                issues.append(f"{source}: 단계 대상 {target} 정의 또는 배치가 없습니다.")
            elif role == "npc":
                kind = row.get("typeclass")
                intents = {intent.intent_id for intent in intents_for(kind)} if _text(kind) else set()
                if not {"accept", "report"} <= intents:
                    issues.append(f"{source}: {target}의 수락·보고 역할이 없습니다.")
                elif flag == "started":
                    assignments[target] = identity
            elif identity not in LEGACY_BINDINGS and (
                    not isinstance(row.get("actions"), (tuple, list)) or "조사" not in row["actions"]
                    or not _text(row.get("typeclass")) or "조사" not in ACTIONS.get(row["typeclass"], ())):
                issues.append(f"{source}: {target} 조사 행동 누락")
            elif not row.get("actions"):
                issues.append(f"{source}: 조사 대상 {target}의 행동이 없습니다.")

    if registry is not None:
        issues.extend(_dialogue_errors(registry, assignments, quests, rooms))

    for facility, row in interactables.items():
        if isinstance(row, Mapping) and row.get("typeclass") == "QuestInspection" and facility not in owners:
            issues.append(f"interactables/{facility}: 임무 조사 단계 연결 누락")

    for enemy_id, enemy in enemies.items():
        if isinstance(enemy, Mapping) and (enemy.get("boss") or "boss_quest" in enemy):
            if targets[enemy_id] != [enemy.get("boss_quest")]:
                issues.append(f"enemies/{enemy_id}/boss_quest: 임무의 처치 대상과 일치해야 합니다.")
    issues.extend(_prerequisite_errors(requires, flags))
    groups = {"rooms": rooms}
    if registry is not None:
        groups["regions"] = registry.regions
    for kind, definitions in groups.items():
        for key, definition in definitions.items():
            if isinstance(definition, Mapping) and "requires" in definition:
                issues.extend(_gate_errors(f"{kind}/{key}/requires", definition["requires"], flags,
                                           allow_empty=kind == "rooms"))
    return issues
