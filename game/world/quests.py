"""지역 임무의 저장 필드와 표시 순서. 조건식 언어 대신 명시적 진행 상태를 쓴다."""

from dataclasses import dataclass

from world.content import ITEMS, QUESTS
from world.content.validation.quest_effects import permits


def progress_defaults():
    return {
        identity: {flag: False for flag, *_ in data["steps"]} for identity, data in QUESTS.items()
    }


def next_step(profile, identity):
    state = profile["quests"][identity]
    return next(
        (
            index
            for index, (flag, *_rest) in enumerate(QUESTS[identity]["steps"])
            if not state[flag]
        ),
        len(QUESTS[identity]["steps"]),
    )


def available(profile, identity):
    requirement = QUESTS[identity].get("requires")
    return not requirement or profile["quests"][requirement[0]][requirement[1]]


def current_hint(profile):
    for identity, data in QUESTS.items():
        if available(profile, identity) and not profile["quests"][identity]["claimed"]:
            return data["hints"][next_step(profile, identity)]
    last = next(reversed(QUESTS))
    return QUESTS[last]["hints"][-1]


@dataclass(frozen=True)
class Progress:
    status: str
    step: int | None
    hint: str
    listed: bool


def objectives(identity, data, *, report):
    if identity == "radio_tower":
        return ("generator_fixed", "boss_defeated") if report else ()
    if identity == "deep_jungle":
        return ("boss_defeated",) if report else ()
    return tuple(flag for flag, _, role, _ in data["steps"]
                 if role == "object" or (report and role == "hostile"))


def investigation_block(identity, flag, target, state, bag, effect):
    if state[flag]:
        return effect["repeat"]
    if not all(state[key] for key in effect.get("requires", ())):
        return "선행 조사를 먼저 마치세요."
    for operation in ("hold", "submit", "give"):
        for item, count in effect.get(operation, {}).items():
            if not permits(item, ITEMS.get(item), operation, identity, target, count):
                return "허용되지 않은 조사 물품입니다."
            if operation != "give" and bag.get(item, 0) < count:
                return f"{ITEMS[item]['name']} {count}개가 필요합니다."
    return ""


def _pending(identity, data, state, inventory):
    if identity == "deep_jungle":
        if state["gate_open"]:
            return 4, data["hints"][4]
        if state["road_marked"]:
            if not inventory.get("jungle_cell", 0):
                return 2, "수위 표식을 다시 조사해 밀림 신호전지를 확보하세요."
            if not state["watch_marked"]:
                return 1, "관측소의 관측 표식을 조사하세요."
    blocked = None
    for index, (flag, target, role, _) in enumerate(data["steps"]):
        if state[flag]:
            continue
        step = index, data["hints"][index]
        if role != "object" or identity in ("radio_tower", "deep_jungle"):
            return blocked or step
        effect = data["investigations"][flag]
        if not investigation_block(identity, flag, target, state, inventory, effect):
            return step
        if blocked is None:
            blocked = step
    return blocked


def progress(profile, identity):
    data = QUESTS[identity]
    state = profile["quests"][identity]
    listed = data.get("visible_from_start", False) or state["started"]
    if state["claimed"]:
        return Progress("completed", None, data["hints"][-1], listed)
    unlocked = available(profile, identity)
    if state["started"]:
        if unlocked and all(state[key] for key in objectives(identity, data, report=True)):
            return Progress("reportable", len(data["steps"]) - 1, data["hints"][-2], listed)
        if not unlocked:
            return Progress("active", None, "선행 임무를 먼저 진행하세요.", listed)
        step, hint = _pending(identity, data, state, profile["inventory"])
        return Progress("active", step, hint, listed)
    if unlocked:
        return Progress("available", 0, data["hints"][0], listed)
    return Progress("locked", None, "", listed)


def guidance(profile):
    completed = True
    for identity in QUESTS:
        view = progress(profile, identity)
        if view.status != "completed":
            completed = False
            if view.step is not None:
                return view.hint
    return QUESTS[next(reversed(QUESTS))]["hints"][-1] if completed else ""
