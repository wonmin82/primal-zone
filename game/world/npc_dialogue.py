"""공개 NPC 대화. 조회/상태 변경·개인 결과·수신자별 선택 권한을 분리한다."""

import re
import secrets
import unicodedata
from time import time

from evennia.utils.ansi import strip_ansi

from world import quests, rules
from world import text as ft
from world.dialogue_intents import GUIDE_REQUESTS, MISSION, intents_for, quest_intents, recognize
from world.multiplayer import after_change, object_by_id, world_change
from world.targets import (
    TargetSelector,
    matching,
    names,
    parse_exact_selector,
    parse_selector,
    relation_parts,
    resolve,
    room_objects,
)

CONTEXT_TTL = 180
TOKEN_LIMIT = 256
GUIDE_LIMIT = 32


def validate_message(value):
    if not isinstance(value, str) or any(unicodedata.category(c) in ("Cc", "Cf") for c in value):
        raise rules.RuleError("발화에 개행·제어문자를 사용할 수 없습니다.")
    body = strip_ansi(value.strip())
    if not body:
        raise rules.RuleError("내용을 입력하세요. 예: 안녕 말")
    if len(body) > 300:
        raise rules.RuleError("대화는 300자 이하로 입력하세요.")
    return body


def type_name(npc):
    from typeclasses.actors import Actor

    if isinstance(npc, Actor):
        return npc.definition.profiles["dialogue"].get("role", "") if npc.capability_active("dialogue") else ""
    return ""


def supports(npc):
    return bool(intents_for(type_name(npc)))


def nearby(caller):
    return [obj for obj in room_objects(caller) if supports(obj) and obj.access(caller, "view")]


def accessible(caller, npc):
    from world.observation import can_perceive, context_for

    return bool(caller.location and npc.location == caller.location and supports(npc)
                and npc.access(caller, "view") and can_perceive(npc, context_for(caller))
                and not caller.profile_snapshot().get("combat_target")
                and (not hasattr(npc, "available") or npc.available(caller)))


def _quest_id(npc):
    return next((key for key, data in quests.QUESTS.items() if data["steps"][0][1] == npc.actor_id), None)


def _target(npc, identity):
    from world.actors.spawn import managed_spawn

    spawn = managed_spawn(npc, npc.actor_id)
    if spawn and npc.location.db.zone_id == spawn.room_id:
        target = rules.QuestTarget(npc.actor_id, spawn.room_id, spawn.id)
        if rules.matches_quest_actor(quests.QUESTS[identity], "npc", target):
            return target
    return None


def declared_intents(npc):
    intents = intents_for(type_name(npc))
    if intents is not MISSION:
        return intents
    identity = _quest_id(npc)
    credential = quests.QUESTS[identity].get("rewards", {}).get("credential") if identity else None
    return quest_intents(npc.definition.profiles["dialogue"], identity, credential)


def available_intents(caller, npc):
    from world.credential_service import has_credential

    if not accessible(caller, npc):
        return ()
    intents = declared_intents(npc)
    if intents_for(type_name(npc)) is not MISSION:
        return intents
    identity = _quest_id(npc)
    if not identity or not _target(npc, identity):
        return tuple(item for item in intents if item.intent_id == "greeting")
    status = quests.progress(caller.profile_snapshot(), identity).status
    enabled = {"accessible"}
    if status == "available":
        enabled.add("accept")
    if status == "reportable":
        enabled.add("report")
    if status == "completed" and any(item.intent_id == "reissue" for item in intents):
        if not has_credential(caller, quests.QUESTS[identity]["rewards"]["credential"]):
            enabled.add("reissue")
    return tuple(item for item in intents if item.availability in enabled)


def available(caller, npc, intent):
    return intent in available_intents(caller, npc)


def available_dialogue_topics(caller, npc):
    return tuple(item for item in available_intents(caller, npc)
                 if not item.mutates_state and item.intent_id != "greeting")[:3]


def explicit_target(caller, original, *, pool=None, numbered=None):
    """발화 앞부분의 조사 경계만 검사. 미발견이면 원문을 그대로 돌려준다."""
    pool = nearby(caller) if pool is None else pool
    known = [name for obj in pool for name in names(obj)]
    for prefix, body in relation_parts(original, "에게", b1=True):
        exact = parse_exact_selector(prefix)
        # 잘못된 0번도 인식된 이름에 한해서 selector의 정상 오류로 끝낸다.
        base = prefix.rsplit(None, 1)
        has_suffix = len(base) == 2 and (base[-1].lstrip("+-").isdecimal() or base[-1] == "모두")
        base_name = base[0] if has_suffix else prefix
        literal = matching(pool, TargetSelector(prefix))
        if not exact and not prefix.startswith('"') and not literal and not matching(pool, TargetSelector(base_name)):
            return None, original
        if not literal and has_suffix and base[-1].startswith(("-", "+")):
            raise rules.RuleError("대상 번호는 1 이상의 정수로 지정하세요.")
        selector = exact or parse_selector(prefix, known, b1=True, literal_names=[obj.key for obj in pool])
        npc = resolve(pool, selector, caller, "말", numbered=numbered)[0]
        if not body:
            raise rules.RuleError("NPC에게 할 말을 입력하세요.")
        return npc, " ".join(body.split())
    return None, original


def dialogue_target_text(caller, npc, *, pool=None, records=None):
    """현재 말 Role에서 같은 NPC로 돌아오는 선택 문자열만 안내한다."""
    from world.selection_display import selection_text
    from world.selection_numbers.api import descriptor, numbered_records

    pool = nearby(caller) if pool is None else pool
    original = [record for obj in pool if (record := descriptor(obj))]
    numbered = ({record.reference: record for record in numbered_records(original)}
                if records is None else records)
    candidates = tuple(numbered.get(record.reference, record) for record in original)
    target = next((record for record in candidates if record.reference.identity == str(npc.pk)), None)
    def resolve_message(value):
        greeting = "안녕"
        message = validate_message(f"{value}에게 {greeting}")
        selected, body = explicit_target(caller, message, pool=pool, numbered=numbered)
        record = descriptor(selected)
        return (record.reference,) if record and body == greeting else ()

    return selection_text(target, resolve_message)


def clear_context(caller):
    caller.ndb.npc_dialogue_context = None


def current_context(caller, now=None):
    now = time() if now is None else now
    context = caller.ndb.npc_dialogue_context
    if not context:
        return None
    npc = object_by_id(context["npc_id"])
    if (not npc or context["location_id"] != getattr(caller.location, "id", None)
            or not 0 <= now - context["at"] < CONTEXT_TTL or not accessible(caller, npc)):
        guides = dict(caller.ndb.npc_dialogue_guides or {})
        guides.pop(context["npc_id"], None)
        caller.ndb.npc_dialogue_guides = guides
        clear_context(caller)
        return None
    return context


def remember(caller, npc, intent):
    caller.ndb.npc_dialogue_context = {
        "npc_id": npc.id, "intent_id": intent.intent_id,
        "active_keywords": tuple(item.keyword for item in available_intents(caller, npc)),
        "at": time(), "location_id": caller.location.id, "failures": 0,
    }


def choose(caller, body, explicit=None):
    pool = nearby(caller)
    if explicit:
        context = current_context(caller)
        if context and context["npc_id"] != explicit.id:
            clear_context(caller)
        return explicit, recognize(declared_intents(explicit), body)
    context = current_context(caller)
    if context:
        npc = object_by_id(context["npc_id"])
        intent = recognize(declared_intents(npc), body)
        if intent:
            return npc, intent
        if body in ("그다음은요", "다음", "그 다음은요"):
            # 후속 질문은 이전 Intent의 읽기 전용 화제만 연결한다.
            intents = {item.intent_id: item for item in declared_intents(npc)}
            previous = intents.get(context["intent_id"], intents["greeting"])
            followup = next((intents[key] for key in previous.next_topics
                            if not intents[key].mutates_state and available(caller, npc, intents[key])), None)
            return npc, followup or (previous if not previous.mutates_state else intents["greeting"])
    candidates = [(npc, recognize(declared_intents(npc), body)) for npc in pool]
    candidates = [(npc, intent) for npc, intent in candidates if intent]
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        caller.msg("이 화제를 다루는 NPC가 여러 명입니다. 'NPC이름에게 " + body + "처럼 상대를 지정하세요.")
    elif context and contextual_question(body):
        return object_by_id(context["npc_id"]), None
    return None, None


def contextual_question(body):
    """지시어를 포함한 짧은 후속 질문만 문맥에 연결한다. 일반 채팅은 그대로 둔다."""
    return bool("에게" not in body
                and re.match(r"^(?:그건|그것|그거|그게|그러면|그럼|그래서|이건|이것|이거|무슨 뜻)", body)
                and re.search(r"(?:[?？]|(?:나요|까요|가요|인지요|는지요)[.!]?)$", body))


def token_store(caller):
    now = time()
    store = dict(caller.ndb.npc_dialogue_tokens or {})
    store = {key: value for key, value in store.items() if value["expires_at"] > now}
    caller.ndb.npc_dialogue_tokens = store
    return store


def issue_token(caller, npc, intent, *, session=None):
    if not available(caller, npc, intent):
        return None
    if session is None:
        sessions = caller.sessions.all()
        session = sessions[0] if len(sessions) == 1 else None
    if session is None:
        return None
    store = token_store(caller)
    while len(store) >= TOKEN_LIMIT:
        del store[next(iter(store))]
    token = secrets.token_urlsafe(24)
    now = time()
    store[token] = {"character_id": caller.id, "npc_id": npc.id, "intent_id": intent.intent_id,
                    "keyword": intent.keyword, "session": session, "location_id": caller.location.pk,
                    "actor_id": npc.actor_id, "spawn_id": npc.spawn_id,
                    "issued_at": now, "expires_at": now + CONTEXT_TTL}
    caller.ndb.npc_dialogue_tokens = store
    return token


def description(npc):
    from typeclasses.actors import Actor

    return npc.definition.presentation.description if isinstance(npc, Actor) else npc.description


def response(caller, npc, intent):
    """원문을 한 번 확정한다. 수신자별 상태로 대사를 다시 생성하지 않는다."""
    kind = type_name(npc)
    if intent.handler == "greet":
        if intents_for(kind) is MISSION:
            identity = _quest_id(npc)
            if not identity or not _target(npc, identity):
                return "안녕하세요."
            return f"{quests.QUESTS[identity]['name']} 〈임무〉와 〈진행〉, 〈지역〉을 안내하겠습니다."
        topic = intents_for(kind)[1]
        particle = ft.particle(topic.keyword, "을/를")
        return (npc.db.dialogue or description(npc)) + f" 〈{topic.keyword}〉{particle} 물어보세요."
    if intents_for(kind) is MISSION:
        from world.content import ITEMS

        identity = _quest_id(npc)
        data = quests.QUESTS[identity]
        dialogue = npc.definition.profiles["dialogue"]
        if intent.intent_id == "mission":
            detail = dialogue.get("mission", data["name"])
            if any(role == "hostile" for _, _, role, _ in data["steps"]):
                detail += " 〈수락〉한 뒤에 참여한 처치만 인정됩니다."
            else:
                detail += " 〈수락〉으로 시작하세요."
            return detail + " 〈진행〉으로 목표를 확인하세요."
        if intent.intent_id == "progress":
            view = quests.progress(caller.profile_snapshot(), identity)
            suffix = {"available": " 〈수락〉으로 시작하세요.", "reportable": " 〈보고〉할 수 있습니다."}
            return (view.hint or "선행 임무를 먼저 진행하세요.") + suffix.get(view.status, "")
        if intent.intent_id == "region":
            return dialogue.get("region", description(npc)) + " 〈임무〉를 물어보세요."
        if intent.intent_id == "credential":
            credential = data["rewards"]["credential"]
            raw = f"최종 보고를 마치면 {ITEMS[credential]['name']}을 지급합니다."
            if "reissue" in intent.next_topics:
                raw += " 분실·소각 후에는 무료 〈재발급〉이 가능합니다."
            return raw
    if intent.handler == "training":
        offer, commands = npc.training_offer()
        return (npc.db.dialogue or description(npc)) + " " + offer + " 서비스 명령: " + " · ".join(commands)
    if intent.handler == "supply":
        from world.content import ITEMS, SHOP_CATALOGS

        products = " · ".join(ITEMS[item]["name"] for item in SHOP_CATALOGS[npc.db.shop_id]["purchase_catalog"])
        return "필요한 물품과 구매 단위는 판매 목록을 살펴보세요. " + products + " / 목록 · 사 · 가치 · 팔아를 사용하세요."
    if intent.handler == "medical":
        return "의무실의 회복은 자신만 HP를 회복하며 보급칩을 받습니다. H=회복 HP, L=레벨, 비용=max(1, ceil((2*H+(L if L<100 else 2*L))/10))칩입니다. 20 회복처럼 요청하세요. 3층 회복실 침대 휴식은 무료로 HP·정신력을 모두 회복합니다."
    if intent.handler == "settlement":
        from world.content import SALVAGE_CREDIT_RATE

        return f"회수부품 1개는 {SALVAGE_CREDIT_RATE}칩입니다. 환율 · 회수부품 모두 교환 명령으로 정산하세요."
    raise rules.RuleError("지원하지 않는 대화 화제입니다.")


def keyword_guide(recipient, npc, active, *, force=False):
    now = time()
    present = {obj.id for obj in recipient.location.contents if supports(obj)} if recipient.location else set()
    store = {key: row for key, row in dict(recipient.ndb.npc_dialogue_guides or {}).items()
             if key in present and row["location_id"] == getattr(recipient.location, "id", None)
             and 0 <= now - row["at"] < CONTEXT_TTL}
    words = tuple(dict.fromkeys(item.keyword for item in active if item.intent_id != "greeting"))
    target = dialogue_target_text(recipient, npc)
    if target is None:
        words = ()
    previous = store.get(npc.id)
    if force or not previous or previous["keywords"] != words or previous["target"] != target:
        if words:
            guide = ft.text(ft.token("muted", "현재 사용 가능: "),
                            ft.join([ft.token("command", f"'{target}에게 {word}") for word in words], " · "),
                            kind="event")
        else:
            guide = ft.text(ft.token("muted", "현재 사용 가능: 없음 (NPC 식별·접근·비전투 조건을 확인하세요.)"),
                            kind="event")
        recipient.msg(guide)
        store.pop(npc.id, None)
        while len(store) >= GUIDE_LIMIT:
            del store[next(iter(store))]
        store[npc.id] = {"keywords": words, "target": target, "at": now,
                         "location_id": getattr(recipient.location, "id", None)}
    recipient.ndb.npc_dialogue_guides = store


def broadcast(caller, npc, raw, *, guide_requested=False, private=False):

    from typeclasses.explorers import Explorer

    intents = {item.keyword: item for item in declared_intents(npc)}
    # 같은 raw를 사용하면서 수신자마다 새 Text와 선택 토큰을 만든다.
    for recipient in ((caller,) if private else tuple(caller.location.contents)):
        if not isinstance(recipient, Explorer):
            continue
        active = available_intents(recipient, npc)
        active_ids = {item.intent_id for item in active}
        for session in recipient.sessions.all() or (None,):
            parts = [ft.token("npc", npc.key), ": "]
            for part in re.split(r"(〈[^〉]+〉)", raw):
                intent = intents.get(part[1:-1]) if part.startswith("〈") and part.endswith("〉") else None
                if intent:
                    enabled = session is not None and intent.intent_id in active_ids
                    selection = issue_token(recipient, npc, intent, session=session) if enabled else None
                    parts.append(ft.dialogue_keyword(intent.keyword, intent.kind, selection))
                else:
                    parts.append(part)
            recipient.msg(ft.text(*parts, kind="chat"), session=session)
        keyword_guide(recipient, npc, active, force=guide_requested and recipient.id == caller.id)


def public_speech(caller, original):
    message = ft.text(ft.token("player", caller.key), ": ", original, kind="chat")
    for recipient in tuple(caller.location.contents):
        recipient.msg(message)


def deliver(caller, npc, intent, raw, personal="", selection=None, *, guide_requested=False):
    if selection:
        store = token_store(caller)
        store.pop(selection, None)
        caller.ndb.npc_dialogue_tokens = store
    remember(caller, npc, intent)
    # 진행 안내만 개인 프로필에서 계산된다. 공공 대사와 개인 보상 경계는 유지한다.
    private = intent.intent_id == "progress"
    broadcast(caller, npc, raw, guide_requested=guide_requested, private=private)
    if personal:
        caller.msg(ft.text(ft.token("reward", personal)))
    if not caller.ndb.npc_dialogue_guided:
        caller.ndb.npc_dialogue_guided = True
        caller.msg(ft.text(ft.token("muted", "대사의 꺾쇠 안 단어로 NPC에게 말할 수 있습니다. "),
                           ft.token("command", "화제 안내 말"),
                           ft.token("muted", "로 현재 입력을 다시 확인하세요. 개인 메시지는 "),
                           ft.token("command", "대화"), ft.token("muted", "를 사용하세요."), kind="event"))


def reward_message(change):
    from world.content import ITEMS

    parts = []
    if change.xp:
        parts.append(f"경험치 {change.xp}")
    if change.credits:
        parts.append(f"보급칩 {change.credits}개")
    parts.extend(f"{ITEMS[item]['name']} {count}개" for item, count in change.give)
    parts.extend(ITEMS[item]["name"] for item in (change.equipment, change.credential) if item)
    return "받은 보상: " + ", ".join(parts) if parts else ""


def execute(caller, npc, intent, *, selection=None, guide_requested=False):
    if not available(caller, npc, intent):
        raise rules.RuleError("지금은 이 NPC의 해당 키워드를 사용할 수 없습니다. 위치·시야·비전투·임무 조건을 확인하세요.")
    if not intent.mutates_state:
        deliver(caller, npc, intent, response(caller, npc, intent), selection=selection,
                guide_requested=guide_requested)
        return
    from world.actions.effects import deliver_read_only
    from world.credential_service import issuer_talk

    identity = _quest_id(npc)

    def resolve_target():
        if not accessible(caller, npc) or _quest_id(npc) != identity or intent not in declared_intents(npc):
            raise rules.RuleError("현재 상태에서 사용할 수 없는 행동입니다.")
        target = _target(npc, identity)
        if not target:
            raise rules.RuleError("지정된 담당자가 아닙니다.")
        return target

    with world_change():
        change = issuer_talk(caller, identity, intent.intent_id, resolve_target)
        if intent.intent_id == "reissue":
            raw = "출입증을 무료로 재발급했습니다. 〈출입증〉 안내를 확인하세요."
        elif intent.intent_id == "accept":
            raw = "임무를 맡겼습니다. 〈진행〉으로 다음 목표를 확인하세요."
        else:
            raw = "탐사를 마쳤습니다. 수고했습니다."
            if "credential" in intent.next_topics:
                raw += " 〈출입증〉을 안내하겠습니다."
        personal = reward_message(change)
        after_change(lambda: deliver_read_only(
            lambda: deliver(caller, npc, intent, raw, personal, selection),
        ))


def react(caller, body, explicit, *, invoke):
    npc, intent = choose(caller, body, explicit)
    if not npc:
        return
    if not intent:
        if not accessible(caller, npc):
            caller.msg("지금은 이 NPC에게 질문할 수 없습니다. 위치·시야·비전투 조건을 확인하세요.")
            return
        context = current_context(caller)
        if context and context["npc_id"] == npc.id:
            context["failures"] += 1
            caller.ndb.npc_dialogue_context = context
            if not explicit and context["failures"] > 1:
                return
        topics = available_dialogue_topics(caller, npc)
        opening = {"Commander": "무엇을 묻는지 잘 모르겠군.",
                   "Pathfinder": "그 질문은 잘 이해하지 못했습니다.",
                   "Shopkeeper": "어떤 물품 이야기인지 잘 모르겠어요.",
                   "Doctor": "어떤 의료 안내가 필요한지 잘 모르겠습니다.",
                   "SettlementOfficer": "어떤 정산 안내를 원하시는지 잘 모르겠습니다."}.get(
                       type_name(npc), "어떤 훈련 안내가 필요한지 잘 모르겠습니다.")
        guidance = (" " + " · ".join(f"〈{item.keyword}〉" for item in topics) + "에 관해 물어보세요."
                    if topics else " 지금은 이곳에서 더 안내할 내용이 없습니다.")
        broadcast(caller, npc, opening + guidance, guide_requested=True)
        return
    invoke(caller, npc, intent, guide_requested=" ".join(body.split()) in GUIDE_REQUESTS)


def resolve_keyword(caller, token, session):
    if not isinstance(token, str) or len(token) > 128:
        raise rules.RuleError("잘못된 대화 선택입니다.")
    row = token_store(caller).get(token)
    if (not row or row["character_id"] != caller.id or row.get("session") is not session
            or not row["issued_at"] <= time() < row["expires_at"]):
        raise rules.RuleError("대화 선택이 만료되었거나 유효하지 않습니다. NPC에게 다시 말을 걸어 주세요.")
    npc = object_by_id(row["npc_id"])
    intent = next((item for item in declared_intents(npc) if item.intent_id == row["intent_id"] and item.keyword == row["keyword"]), None) if npc else None
    if (not npc or not intent or row["location_id"] != getattr(caller.location, "pk", None)
            or (row["actor_id"], row["spawn_id"]) != (npc.actor_id, npc.spawn_id)
            or not available(caller, npc, intent)):
        raise rules.RuleError("원래 NPC 또는 해당 키워드를 지금 사용할 수 없습니다.")
    return npc, intent


def discovery(npc, caller):
    target = dialogue_target_text(caller, npc)
    if target is None:
        return "선택 번호를 확인할 수 없어 말 걸기 안내를 제공하지 않습니다."
    topics = " · ".join(item.keyword for item in available_intents(caller, npc) if not item.mutates_state)
    return f"말 걸기: '{target}에게 안녕 · {target}에게 안녕 말 / 화제: {topics}"
