"""공통 행동을 받는 영속 콘텐츠 객체. 진행 상태는 개인 규칙으로 변경한다."""

from functools import wraps

from evennia.objects.objects import DefaultObject
from world import rules
from world import text as ft
from world.content import ROOMS, SHOP_CATALOGS
from world.content.interactables import (
    ACTIONS,
    INTERACTABLES,
    SHOP_DESCRIPTION,
    SHOP_DETECTABILITY,
    SHOP_PRESENCE,
)
from world.distant_presentation import DistantPresence, DistantPresenceMixin
from world.progression import ATTRIBUTES, SKILLS
from world.selection_numbers.mixins import NumberedObjectMixin


def dialogue_appearance(method):
    @wraps(method)
    def appearance(self, looker, **kwargs):
        result = method(self, looker, **kwargs)
        from world.npc_dialogue import discovery, supports
        from world.observation import can_perceive, context_for

        if supports(self) and self.location == looker.location and self.access(looker, "view") and can_perceive(self, context_for(looker)):
            return ft.text(result, "\n", discovery(self, looker))
        return result
    return appearance


def service_usage(provider, looker, observed_at, *, shop=False):
    from world.actions.presentation import ItemActionControl, provider_action_rows, provider_verbs
    from world.content import ITEMS
    from world.selection_display import action_command, provider_command, room_snapshot

    snapshot = room_snapshot(looker, observed_at)
    record = snapshot.records.get(snapshot.references.get(provider.pk))
    rows = provider_action_rows(looker, provider, observed_at, snapshot=snapshot)
    actions = set(provider_verbs(looker, provider, observed_at, rows=rows))
    sale = None
    if shop:
        items = SHOP_CATALOGS.get(provider.db.shop_id, {}).get("purchase_catalog", ())
        examples = [("목록", lambda target: target)]
        if items:
            name = ITEMS[items[0]]["name"]
            examples.extend((verb, lambda target: f"{target}에게 {name}") for verb in ("사", "가치"))
        candidate = next((row for row in rows if isinstance(row, ItemActionControl)
                          and row.action_id.startswith("shop.sell.") and row.count == "1"), None)
        if candidate is not None:
            sale = action_command(looker, {"provider": record, "subject": candidate.subject}, "팔아",
                                  lambda seller, name: f"{seller}에게 {name}")
    else:
        examples = [
            ("환율", lambda target: target), ("교환", lambda _: "회수부품"),
            ("교환", lambda _: "회수부품 10개"), ("교환", lambda _: "회수부품 모두"),
            ("교환", lambda target: f"{target}에게 회수부품 10개"),
        ]
    commands = [command for verb, arguments in examples if verb in actions
                and (command := provider_command(looker, record, verb, arguments))]
    if sale:
        commands.append(sale)
    return ft.join([ft.usage(command, actions) for command in commands], " · ")


class ActionObject(NumberedObjectMixin, DistantPresenceMixin, DefaultObject):
    distant_visible = False
    detectability = "subtle"
    actions = ()
    semantic_role = "object"
    presence = "가까이에서 살펴볼 수 있다."
    description = "탐사 중에 발견한 물건이다."

    def get_distant_presence(self, context):
        return DistantPresence(
            self.key,
            self.semantic_role,
            "명" if self.semantic_role == "npc" else "개",
            "멀리 서 있다." if self.semantic_role == "npc" else "멀리 보인다.",
        )

    @dialogue_appearance
    def return_appearance(self, looker, **kwargs):
        return ft.sheet(
            ft.token(self.semantic_role, self.key), self.description, "",
            ft.actions(self.current_actions(looker, kwargs.get("observed_at")))
        )

    def current_actions(self, caller, observed_at=None, *, verb_key=None):
        from world.actions.presentation import provider_verbs

        return provider_verbs(caller, self, observed_at, verb_key=verb_key)

    def at_object_creation(self):
        self.locks.add("get:false();puppet:false()")

    def supports_action(self, action):
        return action in self.actions

    def web_actions(self, caller, target, observed_at=None):
        from world.actions.room_npc_presentation import controls_for
        return controls_for(caller, self, observed_at)



class AdminKeyCabinet(ActionObject):
    action_provider_definition = "world.adminkeycabinet"
    detectability = "normal"
    actions = ACTIONS["AdminKeyCabinet"]
    presence = "벽에 고정되어 있다. 관리실 예비열쇠를 보관한다."
    description = "관리실 열쇠가 없는 탐사자에게 개인 열쇠 하나를 무료로 지급한다."



class Commander(ActionObject):
    detectability = "conspicuous"
    distant_visible = True
    semantic_role = "npc"
    presence = "낡은 지도를 펼쳐 놓고 탐사대를 기다리고 있다."
    description = "탐사대를 지휘하는 책임자다. 낡은 지도와 무전기를 늘 곁에 두고 있다."
    actions = ACTIONS["Commander"]


class Container(ActionObject):
    action_provider_definition = "world.container"
    """공용 스택 보관 공간. 개인 보관함은 caller의 profile만 사용한다."""

    distant_visible = True
    detectability = "conspicuous"
    personal = False
    actions = ACTIONS["Container"]
    presence = "벽을 따라 놓여 있다. 물품을 맡기거나 꺼낼 수 있다."
    description = "탐사자들이 함께 쓰는 보관상자다. 넣은 물건은 누구나 꺼낼 수 있다."

    def at_object_creation(self):
        super().at_object_creation()
        self.db.items = {}

    def return_appearance(self, looker, **kwargs):
        from evennia.utils.dbserialize import deserialize
        from world.actions.presentation import ItemActionControl, provider_action_rows
        from world.equipment_service import entity_runtime
        from world.selection_display import action_command, room_snapshot

        if entity_runtime(looker):
            from world.item_transfer_native import stored_items

            contents = {}
            for row in stored_items(looker, self):
                contents[row.definition_id] = contents.get(row.definition_id, 0) + row.quantity
        else:
            contents = looker.profile_snapshot()["storage"] if self.personal else deserialize(self.db.items)
        observed_at = kwargs.get("observed_at")
        snapshot = room_snapshot(looker, observed_at)
        label = snapshot.labels.get(self.pk)
        lines = [self.description]
        lines.extend(
            ft.text(ft.item(identity), f" ×{quantity}") for identity, quantity in contents.items()
        )
        if not contents:
            lines.append("비어 있다.")
        controls = provider_action_rows(looker, self, observed_at, snapshot=snapshot)
        provider_record = snapshot.records.get(snapshot.references.get(self.pk))
        for operation, verb, particle, prompt in (("store", "넣어", "에", "보관"), ("retrieve", "꺼내", "에서", "회수")):
            row = next((row for row in controls if isinstance(row, ItemActionControl)
                        and row.action_id == f"storage.{operation}" and row.count == "1"), None)
            if row is None:
                continue
            command = action_command(looker, {"provider": provider_record, "subject": row.subject},
                                     verb, lambda source, name: f"{source}{particle} {name}")
            if command:
                lines.append(ft.text(prompt, ": ", ft.usage(command, {verb})))
        return ft.compact(ft.token("object", label or self.key), *lines)


class PersonalLocker(Container):
    action_provider_definition = "world.personal_locker"
    distant_visible = True
    personal = True
    description = "탐사자 개인의 물품을 보관한다. 같은 보관함을 사용해도 내용은 각자에게만 보인다."


class QuestInspection(ActionObject):
    action_provider_definition = "world.quest_inspect"
    actions = ACTIONS["QuestInspection"]


class MaintenanceLog(ActionObject):
    action_provider_definition = "world.maintenancelog"
    distant_visible = False
    presence = "젖은 책상 위에 펼쳐져 있다."
    description = "발전기 복구 절차와 현장 전투 기록이 남아 있는 문서다."
    actions = ACTIONS["MaintenanceLog"]



class SupplyCache(ActionObject):
    action_provider_definition = "world.supplycache"
    presence = "뒤집힌 수송차 틈에 걸려 있다."
    description = "누군가 남긴 보급품이 들어 있는 튼튼한 상자다."
    actions = ACTIONS["SupplyCache"]



class Generator(ActionObject):
    action_provider_definition = "world.generator"
    detectability = "conspicuous"
    distant_visible = True
    presence = "낡은 외벽 너머로 희미한 경고등을 깜빡이고 있다."
    description = "능선 진입문에 전력을 공급하는 설비다. 정비기록과 부품이 필요하다."
    actions = ACTIONS["Generator"]



def _service_available(obj, caller, observed_at=None, *, get_profile=None, get_observation=None):
    from world.observation import can_perceive, context_for

    return (
        obj.location is not None and obj.location == caller.location
        and ROOMS.get(caller.zone, {}).get("safe", False)
        and not (get_profile or caller.profile_snapshot)().get("combat_target")
        and can_perceive(obj, get_observation() if get_observation is not None else
                         context_for(caller, observed_at=observed_at))
    )



class GrowthTrainer(ActionObject):
    detectability = "conspicuous"
    distant_visible = True
    semantic_role = "npc"
    available = _service_available

    @property
    def presence(self):
        return self.db.presence or "탐사자의 훈련을 지도하고 있다."

    @property
    def description(self):
        return self.db.description or "담당 분야의 훈련을 돕는 탐사대 교관이다."

    @dialogue_appearance
    def return_appearance(self, looker, **kwargs):
        offer, commands = self.training_offer()
        actions = self.current_actions(looker, kwargs.get("observed_at"))
        commands = [command for command in commands if command.rsplit(" ", 1)[-1] in actions
                    or command.endswith(" 재훈련") and "재분배" in actions]
        return ft.sheet(ft.token("npc", self.key), self.description, "", offer, "",
                        ft.join([ft.usage(command, set(actions) | {"재훈련"}) for command in commands], "\n"))



class SkillTrainer(GrowthTrainer):
    @property
    def action_provider_definition(self):
        return "skill." + str(self.db.skill_id)

    actions = ACTIONS["SkillTrainer"]

    def training_offer(self):
        name = SKILLS[self.db.skill_id]["name"]
        return f"이 교관에게서 {name}{ft.particle(name, '을/를')} 배울 수 있다.", (name + " 배워",)




class AttributeTrainer(GrowthTrainer):
    @property
    def action_provider_definition(self):
        return "attribute." + str(self.db.attribute_id)

    actions = ACTIONS["AttributeTrainer"]

    def training_offer(self):
        name = ATTRIBUTES[self.db.attribute_id]["name"]
        return f"이 교관에게서 {name}{ft.particle(name, '을/를')} 배분할 수 있다.", (name + " 배분",)




class TrainingManager(GrowthTrainer):
    action_provider_definition = "world.trainingmanager"
    actions = ACTIONS["TrainingManager"]

    def training_offer(self):
        return "이 관리관에게서 특성이나 기술 투자를 다시 정리할 수 있다.", ("특성 재분배", "기술 재분배", "전체 재훈련")




class Doctor(ActionObject):
    action_provider_definition = "world.doctor"
    semantic_role = "npc"
    detectability = "conspicuous"
    presence = "탐사자의 부상을 살피며 회복을 준비하고 있다."
    description = "보급칩을 받고 부족한 HP를 회복하는 의무관이다. 정신력은 회복하지 않는다."
    actions = ACTIONS["Doctor"]
    available = _service_available

    def quote(self, caller, requested=None):
        return rules.treatment_quote(caller.profile_snapshot(), requested,
                                     safe=ROOMS.get(caller.zone, {}).get("safe", False))

    @dialogue_appearance
    def return_appearance(self, looker, **kwargs):
        lines = [self.description]
        actions = self.current_actions(looker, kwargs.get("observed_at"))
        if "회복" in actions:
            try:
                restored, cost = self.quote(looker)
                lines.append(f"현재 HP {restored} 전체 회복 예상 비용: {cost}칩 (실행 시 재계산)")
            except rules.RuleError as error:
                lines.append(str(error))
            lines.append("회복 · 20 회복 · 의무관에게 20 회복 / 회복실 침대 휴식은 무료")
            lines.append(ft.actions(actions))
        return ft.sheet(ft.token(self.semantic_role, self.key), *lines)




class Bed(ActionObject):
    action_provider_definition = "world.bed"
    detectability = "conspicuous"
    presence = "깨끗한 시트와 담요로 정돈되어 있다."
    description = "몸을 눕히고 회복할 수 있는 의료용 침대다."
    actions = ACTIONS["Bed"]
    available = _service_available

    def return_appearance(self, looker, **kwargs):
        return ft.sheet(ft.token(self.semantic_role, self.key), self.description, "",
                        ft.actions(self.current_actions(looker, kwargs.get("observed_at"))))



class SettlementOfficer(ActionObject):
    action_provider_definition = "world.settlementofficer"
    semantic_role = "npc"
    detectability = "conspicuous"
    presence = "탐사에서 회수한 물자를 확인하며 정산을 준비하고 있다."
    description = "회수부품을 보급칩으로 정산하는 담당자다."
    actions = ACTIONS["SettlementOfficer"]

    available = _service_available


    @dialogue_appearance
    def return_appearance(self, looker, **kwargs):
        usage = service_usage(self, looker, kwargs.get("observed_at"))
        return ft.sheet(ft.token(self.semantic_role, self.key), self.description, "", usage)



class Shopkeeper(ActionObject):
    @property
    def action_provider_definition(self):
        return "shop." + str(self.db.shop_id)

    semantic_role = "npc"
    detectability = SHOP_DETECTABILITY
    presence = SHOP_PRESENCE
    description = SHOP_DESCRIPTION
    actions = ACTIONS["Shopkeeper"]

    def available(self, caller, observed_at=None, *, get_profile=None, get_observation=None):
        return (_service_available(self, caller, observed_at, get_profile=get_profile, get_observation=get_observation)
                and self.db.shop_id in SHOP_CATALOGS)


    @dialogue_appearance
    def return_appearance(self, looker, **kwargs):
        usage = service_usage(self, looker, kwargs.get("observed_at"), shop=True)
        return ft.sheet(ft.token("npc", self.key), self.description, "", usage)



class Incinerator(ActionObject):
    action_provider_definition = "world.incinerator"
    detectability = "conspicuous"
    description = "불필요한 물품을 폐기한다. 출입증은 소각 확정이 필요하며 원래 발급자에게 재발급받을 수 있다."
    presence = "밀폐된 소각로에서 낮은 열기가 느껴진다."
    actions = ACTIONS["Incinerator"]

class Pathfinder(ActionObject):
    detectability = "conspicuous"
    distant_visible = True
    semantic_role = "npc"
    presence = "젖은 지도 위에 선발대의 이동 경로를 표시하고 있다."
    description = "밀림에서 돌아온 선발대 길잡이다. 두 갈래 탐사로의 표식을 찾고 있다."
    actions = ACTIONS["Pathfinder"]


class JungleMarker(ActionObject):
    action_provider_definition = "world.junglemarker"
    distant_visible = False
    presence = "나무와 돌에 선발대의 흔적이 남아 있다."
    description = "선발대가 길을 잃지 않도록 남긴 현장 표식이다."
    actions = ACTIONS["JungleMarker"]
    quest_flag = None



class WatchMarker(JungleMarker):
    quest_flag = "watch_marked"


class WaterMarker(JungleMarker):
    action_provider_definition = "world.watermarker"
    quest_flag = "road_marked"



class SignalDevice(ActionObject):
    action_provider_definition = "world.signaldevice"
    detectability = "conspicuous"
    distant_visible = True
    presence = "출입문 옆에서 신호등을 깜빡이고 있다."
    description = "두 탐사 표식의 좌표를 맞추면 연구구역의 문을 열 수 있다."
    actions = ACTIONS["SignalDevice"]



class JungleCache(ActionObject):
    action_provider_definition = "world.junglecache"
    presence = "검은 물가에 반쯤 잠겨 있다."
    description = "선발대가 늪을 지날 때 남긴 작은 보급 주머니다."
    actions = ACTIONS["JungleCache"]



class EmergencyLightCache(ActionObject):
    action_provider_definition = "world.emergencylightcache"
    detectability = "conspicuous"
    presence = "수송차 옆에 놓여 있다. 어둠 속에서도 큼직한 반사 표식이 눈에 띈다."
    description = "탐사자용 손전등과 예비 전원이 든 비상 장비함이다. 각 탐사자가 한 번씩 받을 수 있다."
    actions = ACTIONS["EmergencyLightCache"]



def action_objects(room):
    from world.targets import ordered

    from typeclasses.actors import Actor

    return ordered(obj for obj in room.contents if isinstance(obj, ActionObject)
                   or isinstance(obj, Actor) and not obj.supports_shared_combat) if room else []


def is_trainer(obj):
    from typeclasses.actors import Actor

    return isinstance(obj, Actor) and obj.capability_active("training")


def instructor_for(caller, observed_at=None):
    from world.targets import room_objects

    return next(
        (obj for obj in room_objects(caller, observed_at=observed_at)
         if is_trainer(obj) and obj.available(caller, observed_at=observed_at)), None
    )


def growth_controls(caller, observed_at=None, *, objects=None, action_rows=None):
    """전용 패널에 실제 NPC의 행동을 표시한다."""
    from world.actions.presentation import provider_controls
    from world.actions.room_npc_presentation import sort_controls
    from world.targets import room_objects

    objects = room_objects(caller, observed_at=observed_at) if objects is None else objects
    grouped = {}
    for obj in objects:
        if not is_trainer(obj) or not obj.available(caller, observed_at):
            continue
        key = obj.db.skill_id or obj.db.attribute_id or "reset"
        rows = provider_controls(caller, obj, observed_at, rows=action_rows)
        grouped.setdefault(key, []).append(sort_controls(obj, rows))
    return {key: values[0] for key, values in grouped.items() if len(values) == 1}


def content_name(identity):
    """콘텐츠 정의의 실제 이름과 타입으로 대화/임무에서 대상을 표현한다."""
    definition = INTERACTABLES[identity]
    cls = globals()[definition["typeclass"]]
    return ft.token(cls.semantic_role, definition["name"])
