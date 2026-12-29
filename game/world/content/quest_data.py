"""지역 임무의 저장 필드와 표시 순서. 조건식 언어 대신 명시적 진행 상태를 쓴다."""

CREDENTIAL_QUESTS = {"outpost_supply_pass": "radio_tower", "special_supply_pass": "deep_jungle"}

OUTPOST = {
    "radio_tower": {
        "name": "통신탑 복구",
        "rewards": {"xp": 100, "credits": 100, "items": {"bandage": 3},
                    "equipment": "ridge_predator_mark", "credential": "outpost_supply_pass"},
        "visible_from_start": True,
        "steps": (
            ("started", "commander", "npc", "에게 임무 수령"),
            ("record_read", "maintenance_log", "object", " 확인"),
            ("generator_fixed", "generator", "object", " 복구"),
            ("boss_defeated", "alpha", "hostile", " 처치"),
            ("claimed", "commander", "npc", "에게 보고"),
        ),
        "hints": (
            "부두에서 '윤대장에게 수락 말'로 임무를 받으세요.",
            "관리동에서 '정비기록 조사'. 수송차 보급상자에서 정비용 회수부품 3개를 준비하세요.",
            "정비용 회수부품 3개로 발전실에서 '발전기 수리'.",
            "수락 후 능선의 우두머리 처치에 참여하세요. 강화 장비와 붕대를 권장합니다.",
            "부두로 돌아가 '윤대장에게 보고 말'로 보상을 받으세요.",
            "통신탑 복구 완료 · 첫 탐사를 완수했습니다.",
        ),
    },
}

JUNGLE = {
    "deep_jungle": {
        "name": "깊은 밀림 조사",
        "rewards": {"xp": 120, "credits": 120, "items": {"bandage": 3},
                    "equipment": "predator_scale_charm", "credential": "special_supply_pass"},
        "requires": ("radio_tower", "claimed"),
        "steps": (
            ("started", "pathfinder", "npc", "에게 탐사 의뢰"),
            ("watch_marked", "watch_marker", "object", " 확인"),
            ("road_marked", "water_marker", "object", " 확인"),
            ("gate_open", "signal_device", "object", " 가동"),
            ("boss_defeated", "jungle_apex", "hostile", " 처치"),
            ("claimed", "pathfinder", "npc", "에게 보고"),
        ),
        "hints": (
            "밀림 입구에서 '선발대 길잡이에게 수락 말'로 탐사를 시작하세요.",
            "관측소의 관측 표식과 수몰 도로의 수위 표식을 조사하세요.",
            "수몰 도로의 수위 표식을 조사하세요.",
            "거목 군락의 신호 장치를 조사하세요.",
            "수락 후 포식자 둥지의 우두머리 처치에 참여하세요.",
            "밀림 입구로 돌아가 선발대 길잡이에게 보고하세요.",
            "깊은 밀림 조사를 마쳤습니다.",
        ),
    },
}
