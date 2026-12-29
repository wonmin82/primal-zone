"""격리 실서버에서 무보정 솔로 완주와 동일 선행 상태의 세 입력 경로를 검증한다."""

import argparse
import asyncio
import hashlib
import json
import runpy
import signal
import sqlite3
import subprocess
import sys
import traceback
from collections import Counter
from contextlib import closing
from pathlib import Path
from time import monotonic

from phase7c_fresh import FreshClient, FreshCloseout
from smoke import Scenario, count_item, route, travel_to
from smoke_harness import SETUP_TIMEOUT, Harness, verify_owner

if not __debug__:
    raise SystemExit("최적화 모드에서는 인수 검사를 실행할 수 없습니다.")

SNAPSHOT = Path(__file__).with_name("trial_snapshot.py").resolve()
DOCK = (("남", "hq_concourse"), ("서", "dock"))
RIDGE = (("북", "grass"), ("북", "trail"), ("북", "marsh"), ("북", "ridge"))
EDGE = RIDGE + (("북", "jungle_edge"),)
ENTRY = DOCK + EDGE + (("북동", "trial_entry"),)
GALLERY = (("동", "trial_gallery"),)
HERO, OTHER = "검증가", "검증나"
PATHS = ("command", "web", "lost")


def trial_owner(harness):
    owner = verify_owner(harness.run_dir, harness.env)
    if (owner[1] != "trial" or harness.mode != "full" or harness.env.get("PRIMAL_SMOKE_MODE") != "full"
            or not (harness.run_dir / "game/world/content/trial/__init__.py").is_file()):
        raise RuntimeError("시험 전용 full 구성만 허용합니다.")
    return owner


def snapshot(harness):
    trial_owner(harness)
    result = subprocess.check_output([sys.executable, str(SNAPSHOT), "snapshot"],
                                     cwd=harness.run_dir / "game", env=harness.env,
                                     encoding="utf-8", timeout=SETUP_TIMEOUT)
    return json.loads(result.splitlines()[-1])


def assets(record):
    quantities = Counter()
    for item, count in record["items"].values():
        quantities[item] += count
    return record["xp"], record["credits"], quantities


def balance(record):
    xp, chips, items = assets(record)
    return [items["bandage"], xp, chips]


def managed(record, tag):
    identity, = [pk for pk, key, _ in record["objects"] if key == tag]
    return identity


def verify_target(player, name, identity):
    row, = [item for item in player.state["interactables"] if item["name"] == name]
    assert row["look_action"]["roles"]["subject"][0]["identity"] == str(identity)


async def settle(operation):
    # Do not stop or discard a harness while its worker is still using it.
    task = asyncio.create_task(operation)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await task
        raise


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
        await p.act("모든 시체에서 모두 가져", lambda s: s["credits"] > before)

    async def rest(self):
        p = self.first
        await p.act("귀환", lambda s: s["zone"] == "support_roof")
        await self.floor(p, "3층", "support_3f_c")
        await travel_to(p, "recovery_room")
        await self.rest_if_needed()
        await self.dock(p)

    async def prepare_trial(self):
        p = self.first

        def resources():
            return count_item(p.state, "bandage"), p.state["xp"], p.state["credits"]

        before = resources()
        hp = p.state["hp"]
        await self.rest()
        assert p.state["hp"] == p.state["max_hp"] > 0
        assert p.state["mental"] == p.state["max_mental"]
        assert resources() == before
        self.scenario.report("trial-rest", (hp, p.state["hp"], before))

    async def attack_guard(self):
        # Match the browser's one attack request and wait for automatic rounds.
        p = self.first
        state = p.state
        hp = state["hp"]
        assert hp == state["max_hp"] > 0 and state["combat_target"] is None
        stock = count_item(state, "bandage")
        await p.act("경비룡 공격", lambda s: s["combat_target"] is not None)
        await p.until(lambda s: s["combat_target"] is None, self.scenario.timeouts.combat)
        assert p.state["zone"] == "trial_chamber" and p.state["hp"] > 0
        assert p.state["xp"] == state["xp"] + 22 and p.state["credits"] == state["credits"]
        assert count_item(p.state, "bandage") == stock
        self.scenario.report("guard", (hp, p.state["hp"], stock, count_item(p.state, "bandage")))
        return hp

    async def supplies(self):
        p = self.first
        await p.act("귀환", lambda s: s["zone"] == "support_roof")
        await self.floor(p, "5층", "support_5f_c")
        await travel_to(p, "weapon_shop")
        await p.act("절단마체테 사", lambda s: count_item(s, "cutting_machete") == 1)
        await self.equipment_change("explorer_machete", equip=False)
        await self.equipment_change("cutting_machete")
        await travel_to(p, "armor_shop")
        await p.act("강화방호조끼 사", lambda s: count_item(s, "reinforced_vest") == 1)
        await self.equipment_change("expedition_workwear", equip=False)
        await self.equipment_change("reinforced_vest")

    async def illuminate(self, *, collect=False):
        p = self.first
        if collect:
            assert p.state["zone"] == "wreck" and count_item(p.state, "flashlight") == 0
            batteries = count_item(p.state, "battery")
            await p.act("비상장비함 조사", lambda s: count_item(s, "flashlight") == 1
                        and count_item(s, "battery") == batteries + 2)
            await p.act("탐사용손전등에 건전지 넣어", lambda s: count_item(s, "battery") == batteries + 1)
        light = p.state["observation"]["light_source"]
        assert light["id"] == "flashlight" and not light["active"]
        if not light["remaining_minutes"]:
            assert count_item(p.state, "battery")
            await p.act("탐사용손전등에 건전지 넣어", lambda s: s["observation"]["light_source"]["remaining_minutes"])
        await p.act("탐사용손전등 켜", lambda s: s["observation"]["light_source"]["active"])
        view = p.state["observation"]
        light = view["light_source"]
        assert light["power_source"]["id"] == "battery" and light["remaining_minutes"] > 0
        assert view["effective_visibility"]["id"] == "clear"
        self.scenario.report("light", (p.state["zone"], collect, light["remaining_minutes"], "clear"))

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
        await p.act("귀환", lambda s: s["zone"] == "support_roof")
        await self.floor(p, "4층", "support_4f_c")
        await travel_to(p, "survival_training_room")
        await p.act("체질 4 배분", lambda s: s["max_hp"] == 76)
        await self.rest()
        # A full circuit yields 84 chips even without random item drops.
        for lap in range(5):
            await route(p, (("북", "grass"),))
            await self.hunt("어린청소룡")
            await route(p, (("동", "wreck"),))
            await self.hunt("어린청소룡")
            await route(p, (("서", "grass"), ("북", "trail")))
            await self.hunt("갈퀴사냥룡")
            if p.state["hp"] < 60:
                await self.rest()
                await route(p, RIDGE[:2])
            await route(p, (("동", "office"), ("동", "generator")))
            await self.hunt("고장난경비기")
            if p.state["hp"] < 90 or p.state["mental"] < 16:
                await self.rest()
                await route(p, RIDGE[:3])
            else:
                await route(p, (("서", "office"), ("서", "trail"), ("북", "marsh")))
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

    async def approach_jungle(self):
        p = self.first
        await route(p, EDGE[:1])
        # Clear weather can change after 1,200 seconds. Never alter the game clock.
        if monotonic() - self.scenario.harness.started_at >= 1200 or (
                p.state["observation"]["effective_visibility"]["id"] != "clear"):
            await route(p, (("동", "wreck"),))
            await self.illuminate(collect=True)
            await route(p, (("서", "grass"),))
        await route(p, EDGE[1:])

    async def jungle(self):
        p = self.first
        await self.prepare_boss(advanced=True)
        await self.dock(p)
        await self.approach_jungle()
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
        return await settle(asyncio.to_thread(snapshot, self.scenario.harness))

    async def qualify(self):
        for p in self.scenario.players:
            s = await p.open()
            assert (s["zone"], s["xp"], s["credits"], s["max_hp"], count_item(s, "bandage")) == (
                "staging_room", 0, 20, 60, 3)
        initial = await self.read()
        for player in initial["players"].values():
            assert not any(any(q.values()) for q in player["quests"].values())
            assert assets(player) == (0, 20, {"explorer_machete": 1, "expedition_workwear": 1, "bandage": 3})
        self.scenario.report("starter", [(row["account"], row["id"], balance(row))
                                         for row in initial["players"].values()])
        await logout(self.second)
        await self.tower()
        await self.jungle()
        await self.prepare_trial()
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
        baseline = await self.read()
        original = baseline["players"]
        guide = managed(baseline, "trial_entry:guide")
        marker = managed(baseline, "trial_marker")
        guard = managed(baseline, "trial_chamber:guard")
        state = await p.open()
        assert state["zone"] == "staging_room" and "시험 안내원" in state["quest"]
        if count_item(state, "flashlight"):
            await self.illuminate()
            await route(p, ENTRY)
        else:
            await route(p, DOCK + (("북", "grass"), ("동", "wreck")))
            await self.illuminate(collect=True)
            await route(p, (("서", "grass"),) + ENTRY[len(DOCK) + 1:])
        prepared = (await self.read())["players"][HERO]
        assert balance(prepared) == balance(original[HERO])
        verify_target(p, "시험 안내원", guide)
        await p.expect_text("시험 안내원에게 안녕 말", "시험 통로 조사")
        await p.act("시험 안내원에게 수락 말", lambda s: "시험 표식" in s["quest"])
        await route(p, GALLERY)
        verify_target(p, "시험 표식", marker)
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
        assert assets(hero) == assets(prepared)
        await p.expect_text("시험 표식 조사", "이미 시험 표식을 조사했습니다")
        repeated = await self.read()
        assert repeated == inspected
        await logout(p)
        state = await p.open()
        assert state["zone"] == "staging_room" and "경비룡" in state["quest"]
        await self.illuminate()
        await route(p, ENTRY + GALLERY)
        assert {e["label"]: e["id"] for e in p.state["enemies"]} == pair
        await route(p, (("동", "trial_chamber"),))
        assert [e["id"] for e in p.state["enemies"]] == [guard]
        attack_hp = await self.attack_guard()
        combat = (await self.read())["players"][HERO]
        assert assets(combat) == (hero["xp"] + 22, hero["credits"], assets(hero)[2])
        await p.act("시체에서 모두 가져", lambda s: s["credits"] == hero["credits"] + 8)
        loot = (await self.read())["players"][HERO]
        assert assets(loot) == (combat["xp"], combat["credits"] + 8, assets(combat)[2])
        assert "보고" in p.state["quest"]
        await route(p, (("서", "trial_gallery"), ("서", "trial_entry")))
        verify_target(p, "시험 안내원", guide)
        before = (await self.read())["players"][HERO]
        assert assets(before) == assets(loot)
        xp, chips, items = assets(before)
        assert (xp, chips) == (hero["xp"] + 22, hero["credits"] + 8)
        assert before["quests"]["trial"]["boss_defeated"] and not before["quests"]["trial"]["claimed"]
        def deliveries():
            logs = [(row["kind"], "".join(segment["text"] for segment in row["segments"]))
                    for row in p.semantic_logs]
            return (sum(kind == "chat" and "시험 안내원: 탐사를 마쳤습니다. 수고했습니다." in text
                        for kind, text in logs),
                    sum("받은 보상: 붕대 1개" in text for _, text in logs))

        p.semantic_logs.clear()
        while not p.messages.empty():
            p.messages.get_nowait()
        await p.act("시험 안내원에게 보고 말", lambda s: s["quest"] == "시험 통로 조사를 마쳤습니다.")
        await p.wait_message("받은 보상: 붕대 1개")
        assert deliveries() == (1, 1)
        after = await self.read()
        saved = after["players"][HERO]
        assert assets(saved) == (xp, chips, items + Counter(bandage=1))
        assert all(saved["quests"]["trial"].values())
        for q in ("radio_tower", "deep_jungle"):
            assert saved["quests"][q] == original[HERO]["quests"][q]
        assert after["players"][OTHER] == original[OTHER]
        for keyword, denial in (("보고", "해당 키워드를 사용할 수 없습니다"),
                                ("출입증", "그 질문은 잘 이해하지 못했습니다"),
                                ("재발급", "그 질문은 잘 이해하지 못했습니다")):
            await p.expect_text(f"시험 안내원에게 {keyword} 말", denial)
            refused = await self.read()
            assert refused == after, keyword
            self.scenario.report("T24", (keyword, "거부", balance(saved), "두 캐릭터 불변"))
        counts = deliveries()
        assert counts == (1, 1)
        self.scenario.report("T51", dict(public_completion=counts[0], private_reward=counts[1]))
        await logout(p)
        await settle(self.scenario.harness.restart())
        restarted = await self.read()
        assert restarted == after
        state = await p.open()
        assert state["quest"] == "시험 통로 조사를 마쳤습니다."
        await self.illuminate()
        await logout(p)
        final = await self.read()
        assert final == after and deliveries() == counts
        self.scenario.report("T03", (after["world"], len(after["objects"]), len(after["numbers"]), pair))
        self.scenario.harness.evidence = dict(
            account=hero["account"], hero=hero["id"], witness=original[OTHER]["id"], guide=guide,
            attackHP=attack_hp, start=balance(hero), combat=balance(combat), loot=balance(loot), before=balance(before),
            after=balance(saved), final=balance(final["players"][HERO]))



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
    await settle(asyncio.to_thread(harness.graceful_stop))


def stopped_source(source):
    owner = trial_owner(source)
    if ({name for name, _ in source.processes} != {"portal", "server"}
            or any(p.poll() != 0 for _, p in source.processes)):
        raise RuntimeError("원본의 정상 종료를 확인할 수 없습니다.")
    return owner


def branch(source, fork):
    original = stopped_source(source)
    if fork is source or fork.mode != "full" or fork.run_dir is not None or fork.processes:
        raise RuntimeError("새 full 실행기만 사본을 만들 수 있습니다.")
    before = source.owned_database_fingerprint()
    origin = snapshot(source)
    fork.prepare(SNAPSHOT.with_name("trial_copy.py"), content="trial")
    destination = trial_owner(fork)
    if (stopped_source(source) != original or fork.processes or original[0] == destination[0]
            or original[-2:] == destination[-2:]):
        raise RuntimeError("정지된 별도 소유 DB가 필요합니다.")
    with closing(sqlite3.connect((source.run_dir / "evennia-smoke.sqlite3").as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect((fork.run_dir / "evennia-smoke.sqlite3").as_uri() + "?mode=rw", uri=True)) as dst:
            src.backup(dst)
    if trial_owner(fork) != destination or stopped_source(source) != original:
        raise RuntimeError("복사 중 DB 소유권이 바뀌었습니다.")
    copied = snapshot(fork)
    fingerprint = source.owned_database_fingerprint()
    assert fingerprint == before and origin == copied
    fork.credentials = source.credentials[:2]


def finish(harness, owner, success):
    try:
        harness.stop()
    finally:
        if harness.run_dir is not None and hasattr(harness, "env"):
            verified = trial_owner(harness)
            if owner is not None and owner != verified:
                raise RuntimeError("정리 전 소유권이 바뀌었습니다.")
            (harness.run_dir / "browser-credentials.json").unlink(missing_ok=True)
    if success:
        if owner is None or stopped_source(harness) != owner or not getattr(harness, "browser_processes_stopped", True):
            raise RuntimeError("종료 확인 실패로 진단 자료를 보존합니다.")
        harness.discard()
    elif harness.run_dir is not None:
        print("실패 자료 보존", harness.run_dir, flush=True)


def web_driver():
    # Execute the source file even if an earlier attempt cached the module.
    return runpy.run_path(str(SNAPSHOT.with_name("trial_web.py")))["run_web"]


async def exercise(source, path):
    fork = Harness("full")
    owner, success = None, False
    try:
        await settle(asyncio.to_thread(branch, source, fork))
        owner = trial_owner(fork)
        print(path, fork.run_dir, flush=True)
        if path == "command":
            await play(fork, Expedition.trial)
            evidence = fork.evidence
        else:
            import tempfile

            run_web = web_driver()

            with tempfile.TemporaryDirectory() as cache:
                fork.env.pop("PYTHONDONTWRITEBYTECODE", None)
                fork.env["PYTHONPYCACHEPREFIX"] = cache
                evidence = await run_web(fork, lost=path == "lost")
        print("T23/T29", path, json.dumps(evidence), flush=True)
        if hasattr(source, "reference"):
            assert evidence == source.reference, (path, evidence, source.reference)
        else:
            source.reference = evidence
        success = True
    finally:
        finish(fork, owner, success)


def revision(paths):
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.relative_to(SNAPSHOT.parents[1]).as_posix().encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def qualification_revision():
    root = SNAPSHOT.parents[1]
    paths = [root / "game/tests/trial/region.py"]
    for folder in ("commands", "typeclasses", "world", "web", "server/conf"):
        paths.extend(p for p in (root / "game" / folder).rglob("*") if p.is_file()
                     and p.name != "secret_settings.py" and p.suffix != ".pyc" and "__pycache__" not in p.parts)
    paths.extend(p for p in SNAPSHOT.parent.glob("*.py") if p.name != "trial_web.py")
    return revision(paths)


def driver_revision(path):
    scripts = SNAPSHOT.parent
    paths = [scripts / "trial_solo.py"]
    if path != "command":
        paths.extend((scripts / "trial_web.py", scripts.parent / "playwright.config.cjs"))
        paths.extend((scripts / "browser").glob("*.cjs"))
    return revision(paths)


def next_path():
    # A synchronous input wait cannot service cancellation scheduled on the loop.
    previous = signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        return input("command / web / lost / done > ").strip()
    finally:
        signal.signal(signal.SIGINT, previous)


async def checked_path(source, path, frozen):
    if qualification_revision() != frozen:
        raise RuntimeError("선행 검증 입력이 달라졌습니다.")
    version = driver_revision(path)
    print("경로 시작", path, version, flush=True)
    await exercise(source, path)
    assert driver_revision(path) == version and qualification_revision() == frozen
    print("경로 완료", path, version, flush=True)
    return version


async def run_paths(source, frozen, interactive):
    passed = {}
    if interactive:
        while (path := next_path()) != "done":
            if path in PATHS:
                passed.pop(path, None)
                try:
                    passed[path] = await checked_path(source, path, frozen)
                except Exception:
                    traceback.print_exc()
    else:
        for path in PATHS:
            passed[path] = await checked_path(source, path, frozen)
    assert qualification_revision() == frozen
    assert passed == {path: driver_revision(path) for path in PATHS}, passed


async def main(interactive):
    frozen = qualification_revision()
    print("선행 검증 버전", frozen, flush=True)
    source = Harness("full")
    source.started_at = monotonic()
    owner, success = None, False
    try:
        await settle(asyncio.to_thread(source.prepare, SNAPSHOT, content="trial"))
        owner = trial_owner(source)
        print("solo", source.run_dir, flush=True)
        with (source.run_dir / "game/server/conf/settings_smoke.py").open("a", encoding="utf-8") as stream:
            stream.write("\nNEW_ACCOUNT_REGISTRATION_ENABLED = True\n")
        await play(source, Expedition.qualify)
        if qualification_revision() != frozen:
            raise RuntimeError("선행 임무 실행 중 검증 입력이 달라졌습니다.")
        await run_paths(source, frozen, interactive)
        success = True
    finally:
        finish(source, owner, success)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--interactive", action="store_true")
    from smoke_harness import termination_guard

    with termination_guard():
        asyncio.run(main(parser.parse_args().interactive))
