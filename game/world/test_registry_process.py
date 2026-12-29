"""설정·등록·지도·실제 행동 목록을 일반 → 시험 → 일반 새 프로세스에서 대조한다."""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import TestCase


def inspect_process(probe):
    from world.content_selection import select_probe, selected_regions

    if probe:
        select_probe()
    # 하위 모듈이 첫 진입점이어도 같은 등록 결과를 사용한다.
    from world.content.interactables import INTERACTABLES

    loaded_regions = selected_regions()
    from world.actors.content import ACTOR_SPAWNS, ACTORS, CAPABILITIES
    from world.actors.validation import validate_definitions
    from world.content import ENEMIES, LOOT, REGIONS, ROOMS, spawn_id_for
    from world.map_metadata import catalog
    from world.quests import QUESTS

    if probe:
        for identity in ("scavenger", "probe_enemy"):
            try:
                spawn_id_for("probe", identity)
            except ValueError:
                continue
            raise AssertionError("명시적 배치의 단일 ID 합성 허용")
    sheets = catalog().sheets
    loaded = {"django", "evennia", "typeclasses", "twisted", "world.actions.synchronous"} & sys.modules.keys()
    if loaded:
        raise AssertionError(f"순수 선언에 런타임 종속성 유입 {loaded}")
    try:
        select_probe()
    except RuntimeError:
        pass
    else:
        raise AssertionError("등록 후 설정 교체 허용")

    import django
    from django.conf import settings

    django.setup()
    import evennia

    evennia._init()
    from typeclasses import interactables

    from world.actions.manifest import get_index

    index = get_index()  # 실제 CmdSet의 예약어와 설정에 지정된 행동 패키지를 컴파일한다.
    validate_definitions(ACTORS, CAPABILITIES, ACTOR_SPAWNS, index=index, room_ids=ROOMS)
    for key, row in INTERACTABLES.items():
        if getattr(interactables, row["typeclass"]).actions != row["actions"]:
            raise AssertionError(f"{key} 시설 행동 불일치")
    if get_index() is not index or catalog().sheets is not sheets:
        raise AssertionError("같은 프로세스의 초기 캐시가 교체됨")
    return {
        "settings": settings.SETTINGS_MODULE,
        "database": settings.DATABASES["default"]["NAME"],
        "selected": loaded_regions,
        "regions": list(REGIONS),
        "sheets": list(sheets),
        "quests": list(QUESTS),
        "spawns": list(ACTOR_SPAWNS),
        "actors": list(ACTORS),
        "enemies": list(ENEMIES),
        "loot": list(LOOT),
        "hostiles": {key: s.actor_id for key, s in ACTOR_SPAWNS.items() if s.actor_id in ENEMIES},
        "packages": settings.ACTION_CONTENT_PACKAGES,
        "actions": sorted(index.actions),
        "bindings": sorted(index.bindings),
    }


class RegistryProcessTests(TestCase):
    def test_isolated_selection(self):
        def run(mode):
            result = subprocess.run(
                [sys.executable, "-m", "world.test_registry_process", mode],
                cwd=Path(__file__).resolve().parents[1],
                env={**os.environ, "DJANGO_SETTINGS_MODULE": "server.conf.settings_test", "PYTHONUTF8": "1"},
                capture_output=True, encoding="utf-8", timeout=90,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            record = json.loads(result.stdout.splitlines()[-1])
            self.assertEqual(record["database"], ":memory:")
            self.assertEqual(record["settings"], "server.conf.settings_test")
            self.assertEqual(record["selected"], record["regions"])
            self.assertTrue(record["packages"] and record["actions"] and record["bindings"])
            return record

        first = run("normal")
        probe = run("probe")
        self.assertEqual(first, run("normal"))
        self.assertEqual(first["regions"], ["headquarters", "outpost", "deep_jungle"])
        self.assertEqual(probe["regions"], [*first["regions"], "probe"])
        self.assertNotIn("probe:scavenger", first["spawns"])
        self.assertEqual(probe["spawns"], [*first["spawns"], "probe:scavenger", "probe:second", "probe:new"])
        for field in ("actors", "enemies", "loot"):
            self.assertNotIn("probe_enemy", first[field])
            self.assertEqual(probe[field], [*first[field], "probe_enemy"])
        self.assertEqual((len(first["enemies"]), len(first["hostiles"])), (8, 15))
        self.assertEqual((len(probe["enemies"]), len(probe["hostiles"])), (9, 18))
        self.assertEqual(probe["hostiles"]["probe:new"], "probe_enemy")
        self.assertNotIn("probe", first["sheets"])
        self.assertCountEqual(probe["sheets"], [*first["sheets"], "probe"])
        for key in ("quests", "packages", "actions", "bindings"):
            self.assertEqual(first[key], probe[key])


if __name__ == "__main__":
    print(json.dumps(inspect_process(sys.argv[1] == "probe")))
