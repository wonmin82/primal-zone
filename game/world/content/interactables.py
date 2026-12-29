"""실물 Typeclass를 읽지 않고 조립하는 시설·상인·교관 메타데이터."""

SHOP_DESCRIPTION = "탐사자를 위한 물품을 보급칩으로 판매하는 상인이다."
SHOP_DETECTABILITY = "conspicuous"
SHOP_PRESENCE = "판매대에서 탐사 장비와 보급품을 정리하고 있다."

ACTIONS = {
    "AdminKeyCabinet": ("조사",),
    "Commander": (),
    "Container": ("넣어", "꺼내"),
    "QuestInspection": ("조사",),
    "MaintenanceLog": ("조사",),
    "SupplyCache": ("조사",),
    "Generator": ("수리",),
    "SkillTrainer": ("배워",),
    "AttributeTrainer": ("배분",),
    "TrainingManager": ("재분배",),
    "Doctor": ("회복",),
    "Bed": ("휴식",),
    "SettlementOfficer": ("환율", "교환"),
    "Shopkeeper": ("목록", "사", "가치", "팔아"),
    "Incinerator": ("봐",),
    "Pathfinder": (),
    "JungleMarker": ("조사",),
    "SignalDevice": ("조사",),
    "JungleCache": ("조사",),
    "EmergencyLightCache": ("조사",),
}
ACTIONS["PersonalLocker"] = ACTIONS["Container"]
ACTIONS["WatchMarker"] = ACTIONS["WaterMarker"] = ACTIONS["JungleMarker"]


INTERACTABLES = {
    "hq_admin_key_cabinet": {"room": "hq_lounge", "typeclass": "AdminKeyCabinet", "name": "관리실 열쇠함", "aliases": ["예비열쇠함", "관리실 예비열쇠함"]},
    "outpost_equipment_shopkeeper": {"room": "outpost_equipment", "typeclass": "Shopkeeper", "name": "전초 장비관", "aliases": ["장비관"], "shop_id": "outpost_equipment"},
    "outpost_weapon_shopkeeper": {"room": "outpost_weapon", "typeclass": "Shopkeeper", "name": "전초 병기관", "aliases": ["병기관"], "shop_id": "outpost_weapon"},
    "incinerator": {"room": "salvage_office", "typeclass": "Incinerator", "name": "폐기물 소각기", "aliases": ["소각기"]},
    "supply_shopkeeper": {"room": "supply_shop", "typeclass": "Shopkeeper", "name": "보급관", "aliases": ["보급상인"], "shop_id": "supply"},
    "weapon_shopkeeper": {"room": "weapon_shop", "typeclass": "Shopkeeper", "name": "무기상", "aliases": ["무기 상인"], "shop_id": "weapon"},
    "armor_shopkeeper": {"room": "armor_shop", "typeclass": "Shopkeeper", "name": "방어구상", "aliases": ["방어구 상인"], "shop_id": "armor"},
    "salvage_officer": {"room": "salvage_office", "typeclass": "SettlementOfficer", "name": "자원 정산관", "aliases": ["정산관"]},
    "doctor": {"room": "infirmary", "typeclass": "Doctor", "name": "의무관", "aliases": ["의사"]},
    "infirmary_bed": {"room": "recovery_room", "typeclass": "Bed", "name": "침대", "aliases": ["병상"]},
    "emergency_light_cache": {"room": "wreck", "typeclass": "EmergencyLightCache", "name": "비상장비함", "aliases": ["비상함", "장비함"]},
    "shared_container": {"room": "storage_room", "typeclass": "Container", "name": "보관상자", "aliases": []},
    "personal_locker": {"room": "storage_room", "typeclass": "PersonalLocker", "name": "개인 보관함", "aliases": ["보관함"]},
    "commander": {"room": "dock", "typeclass": "Commander", "name": "윤대장", "aliases": ["대장"]},
    "instructor": {"room": "training_office", "typeclass": "TrainingManager", "name": "훈련관리관", "aliases": ["훈련관", "관리관"]},
    "maintenance_log": {"room": "office", "typeclass": "MaintenanceLog", "name": "정비기록", "aliases": ["기록"]},
    "supply_cache": {"room": "wreck", "typeclass": "SupplyCache", "name": "보급상자", "aliases": ["상자"]},
    "generator": {"room": "generator", "typeclass": "Generator", "name": "발전기", "aliases": []},
    "pathfinder": {"room": "jungle_edge", "typeclass": "Pathfinder", "name": "선발대 길잡이", "aliases": ["길잡이"]},
    "watch_marker": {"room": "jungle_watch", "typeclass": "WatchMarker", "name": "관측 표식", "aliases": ["표식"]},
    "water_marker": {"room": "jungle_road", "typeclass": "WaterMarker", "name": "수위 표식", "aliases": ["표식"]},
    "signal_device": {"room": "jungle_grove", "typeclass": "SignalDevice", "name": "신호 장치", "aliases": ["장치"]},
    "jungle_cache": {"room": "jungle_fen", "typeclass": "JungleCache", "name": "늪지 보급품", "aliases": ["보급품"]},
}


def _add_trainer(identity, room, name, role, **attributes):
    if identity in INTERACTABLES:
        raise ValueError(f"interactables.INTERACTABLES[{identity}]와 {role} {attributes}의 ID 중복")
    INTERACTABLES[identity] = {
        "room": room, "typeclass": role, "name": name, "aliases": [], **attributes,
    }


for skill, room, name in (
    ("attack", "training_room", "전투교관"), ("defense", "survival_training_room", "방호교관"),
    ("heavy", "training_room", "타격교관"), ("heal", "medical_training_room", "의무교관"),
    ("shooting", "shooting_range", "사격교관"), ("insight", "shooting_range", "정밀전술교관"),
    ("suppress", "tactics_room", "전술교관"), ("breathing", "survival_training_room", "정신훈련관"),
):
    _add_trainer("trainer_" + skill, room, name, "SkillTrainer", skill_id=skill)
for attribute, room, name in (
    ("strength", "training_room", "근력교관"), ("agility", "shooting_range", "기동교관"),
    ("constitution", "survival_training_room", "체력교관"), ("wisdom", "tactics_room", "분석교관"),
):
    _add_trainer("trainer_" + attribute, room, name, "AttributeTrainer", attribute_id=attribute)


for identity, presence, description, dialogue in (
    ("trainer_attack", "훈련생의 자세를 바로잡으며 기본 동작을 반복시키고 있다.", "기본 공격과 실전 동작을 다듬는 전투 훈련을 담당한다.", "서두르지 말고 발부터 안정시키세요. 익숙한 동작을 정확히 반복하는 것이 실전의 시작입니다."),
    ("trainer_defense", "보호판을 두드리며 충격을 흘리는 자세를 보여 주고 있다.", "피해를 흘리고 충격을 줄이는 방호 훈련을 담당한다.", "충격을 정면으로 버티려고만 하지 마세요. 몸의 각도와 발의 위치가 버틸 힘을 만들어 줍니다."),
    ("trainer_heavy", "무게추를 옮기며 짧게 힘을 모으는 동작을 보여 주고 있다.", "순간적으로 힘을 집중하는 전투 훈련을 담당하는 교관이다.", "세게 휘두르는 것과 강하게 때리는 건 다릅니다. 힘을 모으는 순간이 짧을수록 빈틈도 줄어듭니다."),
    ("trainer_heal", "처치 모형 곁에서 부상 대응 절차를 지도하고 있다.", "전투 중 부상을 살피고 치료하는 훈련을 담당한다.", "상처가 깊어지기 전에 동료의 상태를 살피세요. 무리한 공격보다 제때의 치료가 탐사대를 지켜 줍니다."),
    ("trainer_shooting", "사격선에서 총기 자세와 표적을 번갈아 확인하고 있다.", "안전한 총기 취급과 정확한 사격 동작을 지도한다.", "방아쇠를 당기기 전에 자세와 사선을 확인하세요. 흔들리지 않는 한 발이 급한 여러 발보다 낫습니다."),
    ("trainer_insight", "표적에 표시된 취약 지점을 짚으며 움직임을 설명하고 있다.", "상대의 움직임과 취약 지점을 읽는 전투 분석을 지도한다.", "공격을 잠시 멈추고 상대의 버릇을 보세요. 작은 빈틈을 읽으면 다음 공격의 기회를 더 잘 살릴 수 있습니다."),
    ("trainer_suppress", "모형 사이를 움직이며 상대를 압박하는 동작을 설명하고 있다.", "상대의 공격 흐름을 끊고 압박하는 전술 훈련을 담당한다.", "견제는 상대의 다음 행동을 어렵게 만드는 일입니다. 동료와 압박을 나누되 자신의 빈틈도 살피세요."),
    ("trainer_breathing", "조용히 호흡을 맞추며 훈련생의 긴장을 풀어 주고 있다.", "전투 중 호흡과 정신 집중을 유지하는 훈련을 담당한다.", "정신력이 바닥난 뒤에 숨을 고르려 하면 늦습니다. 공격할 순간과 호흡을 가다듬을 순간을 구분하세요."),
    ("trainer_strength", "들어 올린 중량을 천천히 내려놓으며 자세를 보여 주고 있다.", "근력과 힘 전달을 효율적으로 사용하는 훈련을 담당한다.", "무게를 버티는 힘과 전달하는 힘을 함께 기르세요. 기본 자세를 지켜야 몸을 다치지 않습니다."),
    ("trainer_agility", "표적 사이에 놓인 발판을 빠르게 오가고 있다.", "균형을 잡고 빠르게 움직이는 기동 훈련을 담당한다.", "빠른 발보다 먼저 필요한 건 다음 발을 둘 자리입니다. 시선을 들고 균형을 유지하세요."),
    ("trainer_constitution", "훈련생의 호흡과 회복 상태를 살피고 있다.", "긴 탐사를 버틸 체력과 몸의 안정성을 기르는 훈련을 담당한다.", "지치기 전에 자신의 몸을 알아야 합니다. 꾸준한 훈련과 충분한 휴식이 긴 탐사를 버티게 해 줍니다."),
    ("trainer_wisdom", "지형 모형에 표시를 옮기며 주변 상황을 설명하고 있다.", "위험한 상황에서 주변 정보를 빠르게 정리하고 올바른 판단을 내리는 훈련을 담당한다.", "눈앞의 움직임만 쫓지 마세요. 상대와 주변 상황을 함께 읽어야 다음 행동을 먼저 준비할 수 있습니다."),
    ("instructor", "탐사자의 훈련 기록을 펼쳐 놓고 다음 계획을 정리하고 있다.", "탐사자들의 훈련 기록과 성장 계획을 관리한다.", "투자 방향을 다시 정하고 싶다면 찾아오세요. 특성 재분배, 기술 재분배와 전체 재훈련에는 비용이 들지 않습니다."),
):
    INTERACTABLES[identity].update(presence=presence, description=description, dialogue=dialogue)


for definition in INTERACTABLES.values():
    # Keep invalid roles available for aggregate diagnostics during registration.
    role = definition.get("typeclass")
    if isinstance(role, str) and role in ACTIONS:
        definition["actions"] = ACTIONS[role]
