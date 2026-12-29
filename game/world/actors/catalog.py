"""Actor 및 시설의 정적 등록."""

from types import MappingProxyType

from world.actions.schema import ArgumentDefinition

from .schema import (
    ActorDefinition,
    ActorPresentation,
    CapabilityDescriptor,
    Classification,
)


def trainer_definition(identity, row):
    provider = "world.trainingmanager"
    if "skill_id" in row:
        provider = "skill." + row["skill_id"]
    elif "attribute_id" in row:
        provider = "attribute." + row["attribute_id"]
    return ActorDefinition(
        identity, row["name"], Classification.HUMAN,
        ActorPresentation(row["description"], row["presence"], detectability="conspicuous", distant_visible=True),
        aliases=row["aliases"], capabilities=("dialogue", "training"),
        profiles={"dialogue": {"role": row["typeclass"]}},
        defaults={key: row[key] for key in ("skill_id", "attribute_id", "dialogue") if key in row},
        action_provider_id=provider,
    )


FIXED = MappingProxyType({
    "salvage_officer": ActorDefinition(
        "salvage_officer", "자원 정산관", Classification.HUMAN,
        ActorPresentation("회수부품을 보급칩으로 정산하는 담당자다.",
                          "탐사에서 회수한 물자를 확인하며 정산을 준비하고 있다.", detectability="conspicuous"),
        aliases=("정산관",), capabilities=("dialogue", "settlement"),
        profiles={"dialogue": {"role": "SettlementOfficer"}},
        action_provider_id="world.settlementofficer",
    ),
    "doctor": ActorDefinition(
        "doctor", "의무관", Classification.HUMAN,
        ActorPresentation("보급칩을 받고 부족한 HP를 회복하는 의무관이다. 정신력은 회복하지 않는다.",
                          "탐사자의 부상을 살피며 회복을 준비하고 있다.", detectability="conspicuous"),
        aliases=("의사",), capabilities=("dialogue", "medical"), profiles={"dialogue": {"role": "Doctor"}},
        action_provider_id="world.doctor",
    ),
    "commander": ActorDefinition(
        "commander", "윤대장", Classification.HUMAN,
        ActorPresentation("탐사대를 지휘하는 책임자다. 낡은 지도와 무전기를 늘 곁에 두고 있다.",
                          "낡은 지도를 펼쳐 놓고 탐사대를 기다리고 있다.", detectability="conspicuous",
                          distant_visible=True),
        aliases=("대장",), capabilities=("dialogue",), profiles={"dialogue": {
            "role": "Commander", "region_alias": "통신탑",
            "mission": "정비기록을 확인하고 발전기를 복구한 뒤 능선 우두머리를 처치하게.",
            "region": "초지·수송차·관리동·발전실·능선이 첫 탐사로네.",
        }},
    ),
    "pathfinder": ActorDefinition(
        "pathfinder", "선발대 길잡이", Classification.HUMAN,
        ActorPresentation("밀림에서 돌아온 선발대 길잡이다. 두 갈래 탐사로의 표식을 찾고 있다.",
                          "젖은 지도 위에 선발대의 이동 경로를 표시하고 있다.", detectability="conspicuous",
                          distant_visible=True),
        aliases=("길잡이",), capabilities=("dialogue",), profiles={"dialogue": {
            "role": "Pathfinder", "region_alias": "밀림",
            "mission": "관측소와 수몰 도로의 표식을 확인하고 신호 장치를 가동한 뒤 포식자를 처치해 주세요.",
            "region": "관측소와 수몰 도로에서 좌표를 맞춰 거목 군락을 지나 연구구역으로 가세요.",
        }},
    ),
})


def shop_definition(identity, row):
    from world.content.interactables import (
        SHOP_DESCRIPTION,
        SHOP_DETECTABILITY,
        SHOP_PRESENCE,
    )

    return ActorDefinition(
        identity, row["name"], Classification.HUMAN,
        ActorPresentation(SHOP_DESCRIPTION, SHOP_PRESENCE, detectability=SHOP_DETECTABILITY),
        aliases=row["aliases"], capabilities=("dialogue", "shop"),
        profiles={"dialogue": {"role": "Shopkeeper"}}, defaults={"shop_id": row["shop_id"]},
        action_provider_id="shop." + row["shop_id"],
    )


CAPABILITIES = MappingProxyType({
    "training": CapabilityDescriptor("training"),
    "shop": CapabilityDescriptor("shop"),
    "settlement": CapabilityDescriptor("settlement", binding_ids=(
        "settlement.rate.binding", "settlement.exchange.binding", "settlement.all.binding",
    )),
    "medical": CapabilityDescriptor("medical", binding_ids=("medical.treat.binding",)),
    "dialogue": CapabilityDescriptor(
        "dialogue", ("dialogue",), (("dialogue", (
            ArgumentDefinition("role"), ArgumentDefinition("mission", required=False),
            ArgumentDefinition("region", required=False), ArgumentDefinition("region_alias", required=False),
        )),),
    ),
    "combat": CapabilityDescriptor(
        "combat", ("combat",), (("combat", (
            ArgumentDefinition("combat_mode", choices=("claimed", "public")),
            ArgumentDefinition("hp", int, minimum=1),
            ArgumentDefinition("attack", int, minimum=0),
            ArgumentDefinition("defense", int, minimum=0),
            ArgumentDefinition("xp", int, minimum=0),
            ArgumentDefinition("currency", int, minimum=0),
            ArgumentDefinition("boss", bool, required=False),
            ArgumentDefinition("boss_quest", required=False),
            ArgumentDefinition("special_period", int, required=False, minimum=1),
        )),), active_states=("alive",),
    ),
    "duel": CapabilityDescriptor("duel", active_states=("alive",)),
})
