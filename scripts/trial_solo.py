"""격리 실서버에서 무보정 솔로 완주와 동일 선행 상태의 세 입력 경로를 검증한다."""

import argparse
import asyncio
import json
import sqlite3
import subprocess
import sys
import traceback
from collections import Counter
from contextlib import closing
from pathlib import Path

from phase7c_fresh import FreshClient, FreshCloseout
from smoke import Scenario, count_item, route, travel_to
from smoke_harness import SETUP_TIMEOUT, Harness, verify_owner

SNAPSHOT = Path(__file__).with_name("trial_snapshot.py").resolve()
DOCK = (("남", "hq_concourse"), ("서", "dock"))
RIDGE = (("북", "grass"), ("북", "trail"), ("북", "marsh"), ("북", "ridge"))
EDGE = RIDGE + (("북", "jungle_edge"),)
ENTRY = DOCK + EDGE + (("북동", "trial_entry"),)
GALLERY = (("동", "trial_gallery"),)
HERO, OTHER = "검증가", "검증나"
PATHS = ("command", "web", "lost")


def snapshot(harness):
    verify_owner(harness.run_dir, harness.env)
    result = subprocess.check_output([sys.executable, str(SNAPSHOT), "snapshot"],
                                     cwd=harness.run_dir / "game", env=harness.env,
                                     encoding="utf-8", timeout=SETUP_TIMEOUT)
    return json.loads(result.splitlines()[-1])


def assets(record):
    quantities = Counter()
    for item, count in record["items"].values():
        quantities[item] += count
    return record["xp"], record["credits"], quantities


async def logout(player):
    player.closing = True
    await player.send("text", ["종료"])
    await asyncio.wait_for(player.socket.wait_closed(), player.command_timeout)
    await player.close()


class ExplorerClient(FreshClient):
    async def send(self, kind, args):
        if kind == "text":
            s = self.state
            print(s["zone"], args[0], s["xp"], s["credits"], s["hp"], count_item(s, "bandage"), flush=True)
        await super().send(kind, args)


class Expedition(FreshCloseout):
    async def hunt(self, name):
        p = self.first
        before = p.state["credits"]
        await self.kill(name)
        await p.act("시체에서 모두 가져", lambda s: s["credits"] > before)

    async def rest(self):
        p = self.first
        await p.act("귀환", lambda s: s["zone"] == "support_roof")
        await self.floor(p, "3층", "support_3f_c")
        await travel_to(p, "recovery_room")
        await self.rest_if_needed()
        await self.dock(p)

    async def supplies(self):
        p = self.first
        await p.act("귀환", lambda s: s["zone"] == "support_roof")
        await self.floor(p, "5층", "support_5f_c")
        await travel_to(p, "weapon_shop")
        await p.act("절단마체테 구매", lambda s: count_item(s, "cutting_machete") == 1)
        await self.equipment_change("explorer_machete", equip=False)
        await self.equipment_change("cutting_machete")
        await travel_to(p, "armor_shop")
        await p.act("강화방호조끼 구매", lambda s: count_item(s, "reinforced_vest") == 1)
        await self.equipment_change("expedition_workwear", equip=False)
        await self.equipment_change("reinforced_vest")

    async def tower(self):
        p = self.first
        await route(p, DOCK)
        await p.act("윤대장에게 수락 말", lambda s: "정비기록" in s["quest"])
        await route(p, (("북", "grass"), ("북", "trail"), ("동", "office")))
        await p.act("정비기록 조사", lambda s: "발전기 수리" in s["quest"])
        await route(p, (("서", "trail"), ("남", "grass"), ("동", "wreck")))
        await p.act("보급상자 조사", lambda s: count_item(s, "generator_repair_part") == 3)
        await route(p, (("서", "grass"), ("북", "trail"), ("동", "office"), ("동", "generator")))
        await p.act("발전기 수리", lambda s: count_item(s, "generator_repair_part") == 0)
        await self.rest()
        # A full circuit yields 84 chips even without random item drops.
        for lap in range(5):
            await route(p, (("북", "grass"),))
            await self.hunt("어린청소룡")
            await route(p, (("동", "wreck"),))
            await self.hunt("어린청소룡")
            await route(p, (("서", "grass"), ("북", "trail")))
            await self.hunt("갈퀴사냥룡")
            await route(p, (("동", "office"), ("동", "generator")))
            await self.hunt("고장난경비기")
            await self.rest()
            await route(p, RIDGE[:3])
            await self.hunt("갈퀴사냥룡")
            await self.hunt("고장난경비기")
            if lap == 1:
                await self.supplies()
            if p.state["credits"] >= 285:
                break
            await self.rest()
        assert p.state["credits"] >= 285 and p.state["level"] >= 5
        await self.prepare_boss()
        await self.dock(p)
        await route(p, RIDGE)
        await self.hunt("능선의우두머리")
        await self.dock(p)
        await p.act("윤대장에게 보고 말", lambda s: "선발대 길잡이" in s["quest"])
        assert count_item(p.state, "outpost_supply_pass") == 1

    async def jungle(self):
        p = self.first
        await self.prepare_boss(advanced=True)
        await self.dock(p)
        await route(p, EDGE)
        await p.expect_text("북동", "깊은 밀림")
        await p.act("선발대 길잡이에게 수락 말", lambda s: "관측소" in s["quest"])
        await route(p, (("북", "jungle_watch"),))
        await p.act("관측 표식 조사", lambda s: "수위 표식" in s["quest"] and "관측소" not in s["quest"])
        await route(p, (("남", "jungle_edge"), ("동", "jungle_road")))
        await p.act("수위 표식 조사", lambda s: count_item(s, "jungle_cell") == 1 and "신호 장치" in s["quest"])
        await route(p, (("북", "jungle_grove"),))
        await p.act("신호 장치 조사", lambda s: count_item(s, "jungle_cell") == 0 and "둥지" in s["quest"])
        assert p.state["level"] >= 7
        await route(p, (("북", "jungle_gate"), ("북", "jungle_nest")))
        await self.hunt("밀림의포식자")
        await route(p, (("남", "jungle_gate"), ("남", "jungle_grove"), ("남", "jungle_road"), ("서", "jungle_edge")))
        await p.act("선발대 길잡이에게 보고 말", lambda s: "시험 안내원" in s["quest"])
        assert count_item(p.state, "special_supply_pass") == 1

    async def read(self):
        return await asyncio.to_thread(snapshot, self.scenario.harness)

    async def qualify(self):
        for p in self.scenario.players:
            s = await p.open()
            assert (s["zone"], s["xp"], s["credits"], s["max_hp"], count_item(s, "bandage")) == (
                "staging_room", 0, 20, 60, 3)
        initial = await self.read()
        for player in initial["players"].values():
            assert not any(any(q.values()) for q in player["quests"].values())
            assert assets(player) == (0, 20, {"explorer_machete": 1, "expedition_workwear": 1, "bandage": 3})
        self.scenario.report("starter", initial["players"])
        await logout(self.second)
        await self.tower()
        await self.jungle()
        await logout(self.first)
        result = (await self.read())["players"]
        assert result[OTHER] == initial["players"][OTHER]
        quests = result[HERO]["quests"]
        assert quests["radio_tower"]["claimed"] and quests["deep_jungle"]["claimed"]
        assert not any(quests["trial"].values())
        self.scenario.report("solo", quests)

    async def trial(self):
        p = self.first
        p.registered = True
        original = (await self.read())["players"]
        assert (await p.open())["zone"] == "staging_room"
        await route(p, ENTRY)
        await p.act("시험 안내원에게 수락 말", lambda s: "시험 표식" in s["quest"])
        await route(p, GALLERY)
        pair = {e["label"]: e["id"] for e in p.state["enemies"]}
        assert set(pair) == {"어린청소룡 1", "어린청소룡 2"} and len(set(pair.values())) == 2
        for label in pair:
            await p.expect_text(label + " 봐", "날카로운 이빨")
        await p.expect_text("동", "시험 표식")
        await p.act("시험 표식 조사", lambda s: "경비룡" in s["quest"])
        inspected = await self.read()
        assert inspected["players"][OTHER] == original[OTHER]
        hero = inspected["players"][HERO]
        assert hero["quests"]["trial"] == dict(started=True, inspected=True, boss_defeated=False, claimed=False)
        assert assets(hero) == assets(original[HERO])
        await p.expect_text("시험 표식 조사", "이미 시험 표식을 조사했습니다")
        assert await self.read() == inspected
        await logout(p)
        assert (await p.open())["zone"] == "staging_room" and "경비룡" in p.state["quest"]
        await route(p, ENTRY + GALLERY)
        assert {e["label"]: e["id"] for e in p.state["enemies"]} == pair
        await route(p, (("동", "trial_chamber"),))
        await self.hunt("경비룡")
        assert "보고" in p.state["quest"]
        await route(p, (("서", "trial_gallery"), ("서", "trial_entry")))
        before = (await self.read())["players"][HERO]
        xp, chips, items = assets(before)
        assert (xp, chips) == (hero["xp"] + 22, hero["credits"] + 8)
        assert before["quests"]["trial"]["boss_defeated"] and not before["quests"]["trial"]["claimed"]
        await p.act("시험 안내원에게 보고 말", lambda s: s["quest"] == "시험 통로 조사를 마쳤습니다.")
        after = await self.read()
        saved = after["players"][HERO]
        assert assets(saved) == (xp, chips, items + Counter(bandage=1))
        assert all(saved["quests"]["trial"].values())
        for q in ("radio_tower", "deep_jungle"):
            assert saved["quests"][q] == original[HERO]["quests"][q]
        assert after["players"][OTHER] == original[OTHER]
        await p.expect_text("시험 안내원에게 보고 말", "해당 키워드를 사용할 수 없습니다")
        await p.expect_text("시험 안내원에게 재발급 말", "해당 키워드를 사용할 수 없습니다")
        assert await self.read() == after
        self.scenario.report("T29", (pair, assets(hero), assets(before), assets(saved)))
        await logout(p)
        await self.scenario.harness.restart()
        assert await self.read() == after
        assert (await p.open())["quest"] == "시험 통로 조사를 마쳤습니다."
        await logout(p)
        assert await self.read() == after
        self.scenario.report("T03", (after["world"], len(after["objects"]), len(after["numbers"]), saved))


async def play(harness, stage):
    harness.start()
    await harness.ready()
    with (harness.run_dir / "solo.log").open("x", encoding="utf-8") as log:
        scenario = Scenario(harness, log)
        scenario.players = [ExplorerClient(*creds, harness.ws_url) for creds in harness.credentials[:2]]
        try:
            await harness.supervise(stage(Expedition(scenario)))
        finally:
            await asyncio.gather(*(p.close() for p in scenario.players))
    await asyncio.to_thread(harness.graceful_stop)


def branch(source, fork):
    assert source.processes and all(p.returncode == 0 for _, p in source.processes)
    before = source.owned_database_fingerprint()
    fork.prepare(SNAPSHOT, content="trial")
    verify_owner(fork.run_dir, fork.env)
    assert not fork.processes and source.run_dir != fork.run_dir
    with closing(sqlite3.connect((source.run_dir / "evennia-smoke.sqlite3").as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect((fork.run_dir / "evennia-smoke.sqlite3").as_uri() + "?mode=rw", uri=True)) as dst:
            src.backup(dst)
    verify_owner(fork.run_dir, fork.env)
    assert source.owned_database_fingerprint() == before and snapshot(source) == snapshot(fork)
    fork.credentials = source.credentials[:2]


async def exercise(source, path):
    fork = Harness("full")
    try:
        await asyncio.to_thread(branch, source, fork)
        print(path, fork.run_dir, flush=True)
        if path == "command":
            await play(fork, Expedition.trial)
        else:
            from trial_web import run_web

            await run_web(fork, lost=path == "lost")
    finally:
        fork.stop()
        if fork.run_dir and (fork.run_dir / ".primal-smoke").is_file():
            fork.discard()


async def main(interactive):
    source = Harness("full")
    try:
        await asyncio.to_thread(source.prepare, SNAPSHOT, content="trial")
        print("solo", source.run_dir, flush=True)
        with (source.run_dir / "game/server/conf/settings_smoke.py").open("a", encoding="utf-8") as stream:
            stream.write("\nNEW_ACCOUNT_REGISTRATION_ENABLED = True\n")
        await play(source, Expedition.qualify)
        if not interactive:
            for path in PATHS:
                await exercise(source, path)
            return
        passed = set()
        while (path := input("command / web / lost / done > ").strip()) != "done":
            if path in PATHS:
                try:
                    await exercise(source, path)
                    passed.add(path)
                except Exception:
                    traceback.print_exc()
        assert passed == set(PATHS), passed
    finally:
        source.stop()
        if source.run_dir and (source.run_dir / ".primal-smoke").is_file():
            source.discard()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--interactive", action="store_true")
    asyncio.run(main(parser.parse_args().interactive))
