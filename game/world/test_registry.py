"""기존 공개 조회와 추가 지역 등록, 실패 시 원본 진단을 비교한다."""

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from unittest import TestCase

from world.actors.hostile_content import enemy_view
from world.content import DECLARATIONS, ITEMS, LOOT, REGISTRY, SHOP_CATALOGS
from world.content.doors import DOORS
from world.content.headquarters import RETIRED_ROOMS
from world.content.interactables import INTERACTABLES
from world.content.loot_v1 import LOOT as PUBLIC_LOOT
from world.content.probe import PROBE
from world.content.registry import register
from world.content.schema import Link
from world.content.validation.literals import literal_errors
from world.map_metadata import build_catalog
from world.quests import QUESTS
from world.registry_snapshot import snapshot


def inspect(*regions):
    return register(regions, INTERACTABLES, ITEMS, SHOP_CATALOGS, DOORS)


class RegistryTests(TestCase):
    def test_public_baseline(self):
        self.assertIs(LOOT, PUBLIC_LOOT)
        self.assertIs(QUESTS, REGISTRY.quests)
        self.assertEqual(snapshot(), BASELINE)

    def test_literals(self):
        root = Path(__file__).parent
        files = [root / "actors" / "hostile_content.py", root / "actors" / "content.py", root / "actors" / "catalog.py"]
        files.extend(sorted((root / "content").rglob("*.py")))
        for path in files:
            self.assertEqual(literal_errors(path.read_text(encoding="utf-8"), str(path)), [])
        self.assertEqual(literal_errors("x={'a': {'동': 1, '동': 2}}", "sample.py"),
                         ["sample.py:1: '동' 중복 (최초 1행)"])

    def test_spawn_and_facility_share_namespace_but_rooms_do_not(self):
        self.assertIn(("room", "generator"), REGISTRY.sources)
        for identity in ("doctor", "generator"):
            regions = deepcopy(DECLARATIONS)
            regions[1].rooms["grass"]["spawn_ids"] = {"scavenger": identity}
            issues = inspect(*regions).issues
            self.assertTrue(any("grass" in s and f"INTERACTABLES[{identity}]" in s for s in issues))

    def test_species_ownership_and_reuse(self):
        regions = deepcopy(DECLARATIONS)
        jungle = regions[-1]
        jungle.rooms["jungle_watch"]["enemies"].append("scavenger")
        index = inspect(*regions).require_valid()
        self.assertIn(("spawn", "jungle_watch:scavenger"), index.sources)
        self.assertNotIn("scavenger", index.region_enemies["deep_jungle"])
        jungle.enemies["scavenger"] = regions[1].enemies["scavenger"]
        self.assertTrue(any("starter" in s and "deep_jungle" in s and "중복" in s
                            for s in inspect(*regions).issues))
        with self.assertRaisesRegex(ValueError, "scavenger 중복"):
            enemy_view(("scavenger", "scavenger"))

    def test_links_are_atomic_and_do_not_edit_sources(self):
        extra = replace(PROBE, links=(Link("grass", "서", "probe"),))
        index = inspect(*DECLARATIONS, extra).require_valid()
        self.assertEqual(index.rooms["grass"]["exits"]["서"], "probe")
        self.assertEqual(index.rooms["probe"]["exits"], {"동": "grass"})
        self.assertNotIn("서", REGISTRY.rooms["grass"]["exits"])
        self.assertFalse(extra.rooms["probe"]["exits"])
        self.assertIn("probe", build_catalog(index.rooms, index.regions, index.room_region).sheets)
        for link in (Link("grass", "북", "probe"), Link("probe", "남", "grass")):
            index = inspect(*DECLARATIONS, replace(extra, links=(link,)))
            self.assertIn("출구 소유 중복", str(index.issues))
            self.assertFalse(index.rooms["probe"]["exits"])

    def test_room_ids_directions_and_shortcuts(self):
        self.assertEqual((len(RETIRED_ROOMS), len(set(RETIRED_ROOMS.values()))), (9, 5))
        self.assertTrue(set(RETIRED_ROOMS.values()) <= REGISTRY.rooms.keys())
        self.assertIn(("spawn", "grass:scavenger"), REGISTRY.sources)
        for key in (*RETIRED_ROOMS, "bad:name"):
            bad = replace(PROBE, rooms={key: PROBE.rooms["probe"]})
            self.assertIn("폐지 또는 구분자", str(inspect(*DECLARATIONS, bad).issues))
        for alias in ("n", "ㅂ", "북돋"):
            regions = deepcopy(DECLARATIONS)
            room = regions[1].rooms["grass"]
            room["exits"][alias] = "trail"
            self.assertIn("정식 방향", str(inspect(*regions).issues))
        regions = deepcopy(DECLARATIONS)
        regions[1].rooms["grass"]["blocked_exits"] = {"ㅂ": "폐쇄"}
        self.assertTrue(any("exits[북]" in s and "blocked_exits[ㅂ]" in s
                            for s in inspect(*regions).issues))

    def test_registration_collects_independent_failures(self):
        regions = deepcopy(DECLARATIONS)
        starter, jungle = regions[1:]
        jungle.quests["deep_jungle"]["requires"] = ("radio_tower",)
        quest = starter.quests["radio_tower"]
        quest["steps"] = quest["steps"][1:]
        starter.loot["missing"] = {}
        starter.loot["scavenger"]["resource"] = (1, ())
        starter.loot["sentinel"]["quantities"]["ammo_556"] = (3, 1)
        starter.loot["sentinel"]["firearms"]["guard_carbine"] = ("mag_9_standard", 2, 5)
        index = inspect(*regions)
        self.assertEqual(index.issues, inspect(*regions).issues)
        for reason in ("LOOT.missing", "빈 후보", "최소 ≤ 최대", "총기·탄창 불일치",
                       "quests/deep_jungle/requires", "첫 started", "참조 검사 생략"):
            self.assertIn(reason, str(index.issues))
        with self.assertRaises(ValueError):
            index.require_valid()


# af8f59e의 삽입 순서를 포함한 JSON 지문. 현재 선언에서 자동 갱신하지 않는다.
BASELINE = {
    "REGIONS": (3, "c9c46cab937a6135e9be9c8c0b92eb0318fa8194a704211ee79ba9a0b9c14d8e"),
    "ROOMS": (67, "45809501cdc0b115e92a66150d72d7759dc23172990df26193e18f16fbff7986"),
    "ROOM_REGION": (67, "51b05fa2ecb5eb8523b4c4f79dfe8fc7bc919a8cfd31fa307ebf5eed4dbd6daf"),
    "REGION_ENEMIES": (2, "9d55f7f9f250c01b0319bb7d5d02cfe9da2a9cdb91304214a223c16e2e8823f4"),
    "ENEMIES": (8, "a7f69d5b7d54526ef451c2d8f5625b8e6bcecd7656444b937b41518afd87f609"),
    "ITEMS": (72, "43e173ed42e8ed00989766d854537b3eb0c8c0efabfba9363ded7a21590adac3"),
    "SHOP_CATALOGS": (5, "ea8758adc375560b8f55f4551a27f9a2539f2823d126cec332ae4caa6d78216a"),
    "doors": (2, "4d32de6cd59de25fcdcfbfb63d51870416f356ca1cd06080dff30382ad09c798"),
    # Phase 4A adds report rewards without changing saved steps.
    "quests": (2, "b678d9417f1064124158a496520ebc5f31b9ad72e16c646cff2320ea7986cead"),
    "drops": (8, "68005dc07b22c106a0533dac82d6643c00e24eb843f362a45e4e86fcff25dc5a"),
    "spawns": (15, "e0f8d2c88dfc4b56636713f8c2b9eaf7f079d40d4224bef60e52bf5b19db80aa"),
    "sheets": (8, "dedec87a65399f5ace64fbade062f7bde3950bf010f0c2af0a5052ee31f91535"),
    "exports": (19, "b8c97d76cb39858a8bde72c0e4bac0c59e9b4d77de7e196a55738a62b74d8791"),
    "exits": (144, "7c964dd953d9294ec19ed6dfc693828bba3f59506aba6ebcd38e74677b831b37"),
}


class AccessDeclarationTests(TestCase):
    def test_region_and_room_flags_and_messages(self):
        regions = deepcopy(DECLARATIONS)
        regions[-1].metadata["requires"]["message"] = " "
        regions[-1].rooms["jungle_gate"]["requires"]["also"] = ("absent",)
        issues = "\n".join(inspect(*regions).issues)
        self.assertIn("regions/deep_jungle/requires/message", issues)
        self.assertIn("rooms/jungle_gate/requires/also", issues)

    def test_empty_region_and_unknown_gate_fields_fail_registration(self):
        typo = dict(quest="deep_jungle", flag="started", alos=["gate_open"], message="test")
        for requirement, suffix in (({}, "requires"), (typo, "requires/alos")):
            regions = deepcopy(DECLARATIONS)
            regions[-1].metadata["requires"] = requirement
            regions[-1].rooms["jungle_gate"]["requires"] = typo
            result = inspect(*regions)
            self.assertIn("regions/deep_jungle/" + suffix, "\n".join(result.issues))
            self.assertIn("rooms/jungle_gate/requires/alos", "\n".join(result.issues))
        regions = deepcopy(DECLARATIONS)
        regions[-1].rooms["jungle_gate"]["requires"] = {}
        self.assertEqual(inspect(*regions).issues, [])

    def test_region_then_acceptance_and_investigation(self):
        from unittest.mock import patch

        from world import navigation

        region = dict(quest="deep_jungle", flag="claimed", message="보고 필요")
        room = dict(quest="extra", flag="started", also=["checked"], message="수락과 조사 필요")
        with (patch.dict(navigation.ROOM_REGION, probe="probe"),
              patch.dict(navigation.REGIONS, probe={"requires": region}),
              patch.dict(navigation.ROOMS, probe={"requires": room})):
            profile = {"quests": {"deep_jungle": {}, "extra": {}}}
            self.assertEqual(navigation.entry_block(profile, "probe"), region)
            profile["quests"]["deep_jungle"]["claimed"] = True
            for started, checked in ((True, False), (False, True), (False, False), (True, True)):
                profile["quests"]["extra"].update(started=started, checked=checked)
                self.assertEqual(navigation.entry_block(profile, "probe"), None if started and checked else room)
