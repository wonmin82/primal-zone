"""지역 임무의 저장 필드와 표시 순서. 조건식 언어 대신 명시적 진행 상태를 쓴다."""

from world.content import QUESTS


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
