"""격리형 Quick Live Smoke / production-timing Full Gameplay E2E."""

import argparse
import asyncio
import json
import sys
import traceback
from dataclasses import dataclass
from time import monotonic, time

from smoke_harness import ROOT, Harness
from websockets.asyncio.client import connect

sys.path.insert(0, str(ROOT / "game"))
from server.conf.smoke_support import smoke_timings  # noqa: E402
from world.recovery import RECOVERY_INTERVAL  # noqa: E402

AUTH_TIMEOUT = 15
STATE_TIMEOUT = 10
TIMING_TOLERANCE = 1.5


@dataclass(frozen=True)
class Timeouts:
    combat: float
    lifecycle: float

    @classmethod
    def for_mode(cls, mode):
        timings = smoke_timings(mode)
        return cls(combat=timings["COMBAT_INTERVAL"] * 20 + STATE_TIMEOUT,
                   lifecycle=timings["LOOT_PROTECTION_SECONDS"] + STATE_TIMEOUT)


class Client:
    def __init__(self, name, password, url, *, command_timeout=STATE_TIMEOUT):
        self.name, self.password, self.url = name, password, url
        self.command_timeout = command_timeout
        self.socket = self.reader = self.state = None
        self.revision = 0
        self.changed = asyncio.Condition()
        self.messages = asyncio.Queue()
        self.prompts = asyncio.Queue()
        self.error = None
        self.closing = False
        self.drop_frame = None
        self.received = []
        self.semantic_logs = []
        self.connected = asyncio.Event()

    async def open(self):
        self.state, self.error, self.closing = None, None, False
        self.connected.clear()
        self.socket = await connect(self.url, subprotocols=["v1.evennia.com"],
                                    open_timeout=AUTH_TIMEOUT)
        self.reader = asyncio.create_task(self.receive())
        # WebSocket handshake와 Portal→Server session 등록 완료는 서로 다르다.
        # 실제 연결 안내를 받은 뒤 인증한다. 고정 sleep/인증 재시도는 하지 않는다.
        async with asyncio.timeout(AUTH_TIMEOUT):
            await self.connected.wait()
        if self.error:
            raise self.error
        await self.send("pz_auth", [{"mode": "login", "username": self.name,
                                    "password": self.password}])
        return await self.until(lambda state: state["name"] == self.name, AUTH_TIMEOUT)

    async def receive(self):
        try:
            async for raw in self.socket:
                kind, args, _ = json.loads(raw)
                # Drop selected frames before updating client state, logs or prompts.
                if self.drop_frame and await self.drop_frame(kind, args):
                    continue
                self.received = (self.received + [kind])[-10:]
                async with self.changed:
                    if kind == "pz_auth" and not args[0]["ok"]:
                        self.error = AssertionError("fixture login 실패: " + args[0]["message"])
                    elif kind == "pz_state":
                        self.state = args[0]
                        self.revision += 1
                    elif kind == "pz_log":
                        self.semantic_logs = (self.semantic_logs + [args[0]])[-100:]
                        if args[0].get("kind") == "prompt":
                            self.prompts.put_nowait(args[0])
                        self.messages.put_nowait(
                            "".join(part["text"] for part in args[0]["segments"]))
                    elif kind == "text":
                        self.messages.put_nowait(args[0])
                        self.connected.set()
                    self.changed.notify_all()
        except Exception as error:
            self.error = error
        finally:
            async with self.changed:
                if not self.closing and not self.error:
                    self.error = ConnectionError("WebSocket이 조기에 종료되었습니다.")
                self.connected.set()
                self.changed.notify_all()

    async def send(self, kind, args):
        await self.socket.send(json.dumps([kind, args, {}], ensure_ascii=False))

    async def until(self, predicate, timeout=STATE_TIMEOUT, after=-1):
        async with asyncio.timeout(timeout), self.changed:
            while not self.state or self.revision <= after or not predicate(self.state):
                if self.error:
                    raise self.error
                await self.changed.wait()
            return self.state

    async def act(self, text, predicate=lambda state: True, timeout=None):
        before = self.revision
        await self.send("text", [text])
        return await self.until(predicate, self.command_timeout if timeout is None else timeout, before)

    async def action(self, payload, predicate=lambda state: True, timeout=STATE_TIMEOUT):
        """실제 구조화 웹 요청을 보내고 같은 Gateway의 최종 상태를 기다린다."""
        before = self.revision
        await self.send("pz_action", [payload])
        return await self.until(predicate, timeout, before)

    async def expect_text(self, command, expected):
        while not self.messages.empty():
            self.messages.get_nowait()
        await self.send("text", [command])
        await self.wait_message(expected, command)

    async def wait_message(self, expected, command="pz_dialogue"):
        observed = []
        try:
            async with asyncio.timeout(STATE_TIMEOUT):
                while True:
                    message = await self.messages.get()
                    observed = (observed + [message])[-5:]
                    if expected in message:
                        return
        except TimeoutError as error:
            raise AssertionError((self.name, command, expected, observed)) from error

    async def expect_prompt(self, command):
        while not self.prompts.empty():
            self.prompts.get_nowait()
        await self.send("text", [command])
        async with asyncio.timeout(STATE_TIMEOUT):
            return await self.prompts.get()

    def summary(self):
        return {"player": self.name, "revision": self.revision,
                "received": self.received, "error": str(self.error) if self.error else None,
                "state": {key: self.state.get(key) for key in
                          ("zone", "hp", "mental", "xp", "credits", "combat_target")} if self.state else None,
                "inventory": [{key: row.get(key) for key in ("id", "identity", "count", "equipped")}
                              for row in self.state.get("inventory", ())] if self.state else None,
                "public_errors": ["".join(part["text"] for part in log["segments"])
                                  for log in self.semantic_logs if log.get("kind") == "error"][-3:]}

    async def close(self):
        self.closing = True
        if self.socket:
            await self.socket.close()
        if self.reader:
            await self.reader


def count_item(state, item):
    return sum(entry["count"] for entry in state["inventory"] if entry["id"] == item)


async def travel_to(player, target):
    """현재 정의의 실제 방향·계단 명령으로 목적지까지 이동한다."""
    from collections import deque

    from world.content import ROOMS

    pending = deque([(player.state["zone"], [])])
    visited = set()
    while pending:
        zone, steps = pending.popleft()
        if zone == target:
            await route(player, steps)
            return
        if zone in visited:
            continue
        visited.add(zone)
        edges = list(ROOMS[zone]["exits"].items())
        pending.extend((destination, steps + [(command, destination)]) for command, destination in edges)
    raise AssertionError(f"실제 이동 경로 없음: {player.state['zone']} → {target}")


async def route(player, steps):
    for command, zone in steps:
        if zone == 'recovery_room' or player.state['zone'] == 'recovery_room':
            # Full에서는 초기 OPEN의60초가 이미 지날 수 있다. 양쪽에서 실제 사용자 명령으로 연다.
            await player.expect_prompt('회복실 문 열어')
        await player.act(command, lambda state, zone=zone: state["zone"] == zone)


class Scenario:
    def __init__(self, harness, log):
        self.harness, self.log = harness, log
        self.phase = "auth"
        # Full에서 관측한 10.073초 상태 전달을 위한 유한 수신 예산이다. 게임 타이밍 상한은 유지한다.
        self.players = [Client(name, password, harness.ws_url,
                               command_timeout=15 if harness.mode == "full" else STATE_TIMEOUT)
                        for name, password in harness.credentials]
        self.timings = smoke_timings(harness.mode)
        self.timeouts = Timeouts.for_mode(harness.mode)

    def report(self, phase, result):
        line = f"PASS [{phase}] {result}"
        print(line, flush=True)
        self.log.write(line + "\n")
        self.log.flush()

    def elapsed(self, name, since, expected):
        duration = monotonic() - since
        if self.harness.mode == "full":
            assert expected - TIMING_TOLERANCE <= duration <= expected + STATE_TIMEOUT, (
                name, duration, expected)
        self.report("timing", f"{name}: {duration:.3f}s (configured {expected}s)")

    async def run(self):
        first, second, outsider = self.players
        try:
            for player in self.players:
                await player.open()
                assert player.state["zone"] == "staging_room"
                assert player.state["party"] is None and player.state["combat_target"] is None
                assert player.state["max_mental"] == 40 and 10 <= player.state["mental"] <= 40
            self.report("auth", "fixture login / 출정 대기실")
            for raw in ("상태", "", "   ", "없는명령", "누구"):
                prompt = await first.expect_prompt(raw)
                assert prompt["kind"] == "prompt"
                assert "".join(part["text"] for part in prompt["segments"]).endswith(" ] >")
            self.report("prompt", "일반/계정/실패 명령과 빈·공백 Enter의 실제 semantic prompt")
            for player in self.players:
                await route(player, (("남", "hq_concourse"), ("서", "dock")))
            self.phase = "dialogue"
            await first.expect_text("윤대장에게 임무 말", "〈수락〉")
            token = next(part["dialogue_selection"] for message in reversed(first.semantic_logs)
                         for part in message["segments"] if part["text"] == "〈수락〉"
                         and "dialogue_selection" in part)
            before = first.revision
            await first.send("pz_dialogue", [token])
            await first.until(lambda state: "정비기록" in state["quest"], after=before)
            await second.expect_text("'윤대장에게 진행", "부두에서")
            await first.expect_text("'없는NPC에게 안녕", "없는NPC에게 안녕")
            await first.expect_text(second.name + " 연락 확인 대화", "[개인]")
            await second.expect_text("알겠습니다 대답", "[개인]")
            await first.expect_text(second.name + " 대화거부", "설정")
            await second.expect_text(first.name + " 차단 확인 대화", "전달할 수 없습니다")
            await first.expect_text(second.name + " 대화거부", "해제")
            self.report("dialogue", "NPC 공개 조회/원래 NPC 선택 토큰 수락/미발견 원문 fallback/개인 대화·답장·차단")
            self.phase = "party"
            await first.act(second.name + " 일행초청", lambda state: state["party"] is not None)
            await second.until(lambda state: state["invitation"] is not None)
            await second.act("일행합류", lambda state: state["party"] is not None)
            await first.act(second.name + " 일행방어", lambda state: state["party"]["defender"] is not None)
            await first.expect_text("모여 주세요 무", "[일행]")
            await outsider.act(first.name + " 일행요청", lambda state: state["join_request"] is not None)
            await first.until(lambda state: bool(state["party"]["join_requests"]))
            await first.expect_text(outsider.name + " 일행거절", "가입 요청을 거절")
            self.report("party", "invite / accept / persistent defense / member chat / request-reject")
            for player in self.players:
                await route(player, (("북", "grass"),))
            self.phase = "combat"
            initial_credits = {player.name: player.state["credits"] for player in self.players}
            enemy_id = first.state["enemies"][0]["id"]
            started = monotonic()
            await first.act("어린청소룡 일공", lambda state: state["combat_target"] is not None)
            # 단축 전투에서 두 번째 플레이어의 화면 전송을 기다리는 사이 적이 죽지 않도록
            # 참여와 outsider 거절 요청을 같은 시점에 보낸다. 권한은 서버가 판정한다.
            await asyncio.gather(
                second.act("어린청소룡 때려", lambda state: state["combat_target"] is not None),
                outsider.expect_text("어린청소룡 때려", "다른 일행"),
            )
            await first.until(lambda state: state["player_round"] >= 1, self.timeouts.combat)
            first_round = monotonic() - started
            if self.harness.mode == "full":
                assert first_round >= self.timings["COMBAT_INTERVAL"] - 0.5, first_round
            self.report("combat", f"claim outsider 거절 / actual first round {first_round:.3f}s")
            for player in (first, second):
                await player.until(lambda state: state["xp"] == 11 and state["combat_target"] is None,
                                   self.timeouts.combat)
                assert player.state["credits"] == initial_credits[player.name]
                assert player.state["party"]["defender"]["name"] == second.name
                assert not player.state["party"]["defender"]["active"]
            self.report("combat", "shared enemy defeated / 양쪽 참여 보상")
            self.phase = "corpse"
            await first.until(lambda state: bool(state["corpses"]))
            death_seen = monotonic()
            corpse_id = first.state["corpses"][0]["id"]
            if self.harness.mode == "full":
                # 화면 전송/참여자 응답 지연을 타이머 시작으로 오인하지 않는다.
                # 서버가 저장한 실제 사망/시체 생성 시각을 같은 호스트 시계에 연결한다.
                checkpoint = await asyncio.to_thread(self.harness.checkpoint)
                created_at = checkpoint["loot"][str(corpse_id)]["created_at"]
                assert isinstance(created_at, (int, float)) and created_at <= time()
                death_seen = monotonic() - (time() - created_at)
            await second.until(lambda state: any(c["id"] == corpse_id for c in state["corpses"]))
            physical = [entry for entry in second.state["corpses"][0]["loot"] if entry["kind"] == "item"]
            # 자원과 special이 함께 드롭되면 가입 순서로 번갈아 배정된다.
            # 모두 첫 참가자에게 배정된다고 가정하면 정상 RNG 결과에도 실패한다.
            assignees = (first.name, second.name)
            assert [entry["assigned_name"] for entry in physical] == [
                assignees[index % len(assignees)] for index in range(len(physical))
            ], physical
            assert all(entry["can_take"] and entry["protected"] for entry in physical), physical
            await outsider.until(lambda state: bool(state["corpses"]))
            # Quick corpse 구간에서 두 command 왕복을 직렬 대기하지 않는다.
            # 부분 지급 후에도 남은 loot의 권한은 동일하므로 서버 처리 순서와 무관하다.
            if self.harness.mode == "quick":
                await asyncio.gather(
                    outsider.expect_text("시체에서 모두 가져", "보호된 전리품"),
                    first.act("시체에서 2칩 가져", lambda state: state["credits"] == initial_credits[first.name] + 1),
                )
            else:
                await outsider.expect_text("시체에서 모두 가져", "보호된 전리품")
                await first.act("시체에서 2칩 가져", lambda state: state["credits"] == initial_credits[first.name] + 1)
            await second.until(lambda state: state["credits"] == initial_credits[second.name] + 1)
            self.report("corpse", "currency 즉시 지급 없음 / 부분 회수 1칩씩 분배 / outsider blocked")
            self.phase = "lifecycle"
            await outsider.until(lambda state: not state["corpses"] and bool(state["ground_loot"]),
                                 self.timeouts.lifecycle)
            self.elapsed("corpse → ground", death_seen, self.timings["CORPSE_TTL_SECONDS"])
            # 보호 정보는 권리 있는 참여자에게만 보이며 외부인에게는 숨긴다.
            await first.until(lambda state: bool(state["ground_loot"]) and any(
                entry["protected"] for ground in state["ground_loot"] for entry in ground["loot"]))
            assert all(not ground["loot"] for ground in outsider.state["ground_loot"])
            assert outsider.state["loot_actions"]["ground"] is None
            await outsider.expect_text("모두 가져", "보호된 전리품")
            self.report("lifecycle", "ground loot / protection 유지")
            self.phase = "respawn"
            await outsider.until(lambda state: any(e["id"] == enemy_id and e["hp"] == e["max_hp"]
                                                  and e["can_attack"] for e in state["enemies"]),
                                 self.timeouts.lifecycle)
            self.elapsed("enemy respawn", death_seen,
                         self.timings["CORPSE_TTL_SECONDS"] + self.timings["RESPAWN_DELAY_SECONDS"])
            self.report("respawn", "같은 spawn / max HP / attack 가능")
            self.phase = "protection"
            await outsider.until(lambda state: any(ground["loot"] for ground in state["ground_loot"]) and all(
                not entry["protected"] for ground in state["ground_loot"] for entry in ground["loot"]),
                self.timeouts.lifecycle)
            self.elapsed("loot protection expiry", death_seen, self.timings["LOOT_PROTECTION_SECONDS"])
            await outsider.act("모두 가져", lambda state: not state["ground_loot"])
            assert outsider.state["credits"] == 156
            self.report("protection", "outsider blocked → allowed / 미회수 6칩 자유 획득")
            self.phase = "shop"
            await route(first, (("귀환", "support_roof"), ("승강기", "support_elevator")))
            await first.act("5층", lambda state: state["zone"] == "support_5f_c")
            await route(first, (("동", "support_5f_e1"),
                                ("북", "weapon_shop")))
            assert any(obj["name"] == "무기상" for obj in first.state["interactables"])
            await first.expect_text("무기상 목록", "55칩")
            before_credits = first.state["credits"]
            # RNG drop은 남겨 둔 ground에서 outsider만 회수한다. 구매 결과는 미리 지급하지 않는다.
            assert count_item(first.state, "cutting_machete") == 0
            await first.act("무기상에게 절단마체테 사", lambda state: count_item(state, "cutting_machete") == 1)
            assert first.state["credits"] == before_credits - 55
            await first.expect_text("절단마체테 가치", "매입가는 27칩")
            # 격리 DB의 실제 구매 UUID와 버튼의 Typed Subject가 일치해야 한다.
            snapshot = await asyncio.to_thread(self.harness.checkpoint)
            bought = {identity: item for identity, item in snapshot["players"][first.name]["items"].items()
                      if item["definition"] == "cutting_machete" and item["location"] == "inventory"}
            assert len(bought) == 1
            item_id = next(iter(bought))
            assert bought[item_id]["quantity"] == 1
            single_sale = next(action for obj in first.state["interactables"] for action in obj["actions"]
                               if action.get("action", {}).get("action_id") == "shop.sell.weapon"
                               and action["action"]["roles"].get("subject", [{}])[0].get("identity") == item_id)
            assert single_sale["label"] == "절단마체테 · 27칩 팔아"
            assert "command" not in single_sale
            subject = single_sale["action"]["roles"]["subject"]
            assert subject == [{"kind": "item", "identity": item_id,
                                "scope_id": f"character:{snapshot['players'][first.name]['id']}"}]
            assert single_sale["action"]["arguments"]["count"] == "1"
            payload = {**single_sale["action"], "request_id": "smoke-single-sale"}
            await first.action(payload, lambda state: count_item(state, "cutting_machete") == 0
                               and state["credits"] == before_credits - 28)
            assert first.state["credits"] == before_credits - 28
            assert count_item(first.state, "cutting_machete") == 0
            # 같은 request ID를 재전송한 뒤 다음 가진거 응답까지 기다려 중복 지급이 없음을 확인한다.
            await first.send("pz_action", [payload])
            await first.expect_text("가진거", "가진거")
            assert first.state["credits"] == before_credits - 28
            assert count_item(first.state, "cutting_machete") == 0
            after_sale = await asyncio.to_thread(self.harness.checkpoint)
            assert item_id not in after_sale["players"][first.name]["items"]
            assert after_sale["players"][first.name]["profile"]["credits"] == before_credits - 28
            await first.act("무기상에게 절단마체테 사", lambda state: count_item(state, "cutting_machete") == 1)
            self.report("shop", "옥상 귀환 / 승강기 / 가치·구매·판매 / 재구매")
            self.phase = "persistence"
            saved = {key: first.state[key] for key in
                     ("name", "xp", "credits", "inventory", "quest")}
            saved_resources = {key: first.state[key] for key in ("hp", "mental")}
            first.closing = True
            await first.send("text", ["종료"])
            await asyncio.wait_for(first.socket.wait_closed(), STATE_TIMEOUT)
            await first.close()
            await first.open()
            assert first.state["zone"] == "staging_room"
            assert saved == {key: first.state[key] for key in saved}
            assert all(value <= first.state[key] <= first.state["max_" + key]
                       for key, value in saved_resources.items())
            await first.expect_prompt("누구")
            # 빠른 CI에서는 전체 흐름이 첫 지급 전에 끝날 수 있다. 부분 경계의
            # 소수 기여까지 쌓여 정수가 지급되는 실제 상태를 두 경계 안에서 기다린다.
            await first.until(lambda state: state["mental"] > 10,
                              RECOVERY_INTERVAL * 2 + STATE_TIMEOUT)
            assert first.state["mental"] > 10
            self.report("recovery", "10초 경계의 실제 정신력 회복 / 재로그인 회복·진행 보존")
            self.report("persistence", "종료 명령 / fixture relogin / prompt 복원 / 대기실 및 진행 보존")
            if self.harness.mode == "full":
                from smoke_closeout import Closeout

                await Closeout(self).run()
        except BaseException:
            details = {"mode": self.harness.mode, "scenario": self.phase,
                       "players": [player.summary() for player in self.players],
                       "server_logs": str(self.harness.run_dir)}
            message = json.dumps(details, ensure_ascii=False)
            print("FAIL " + message, flush=True)
            self.log.write("FAIL " + message + "\n")
            raise
        finally:
            await asyncio.gather(*(player.close() for player in self.players))


async def live(harness):
    await harness.ready()
    with (harness.run_dir / "client.log").open("w", encoding="utf-8") as log:
        await harness.supervise(Scenario(harness, log).run())


def main():
    parser = argparse.ArgumentParser(description="격리형 실제 Evennia/WebSocket smoke")
    parser.add_argument("--mode", choices=("quick", "full"), default="quick")
    args = parser.parse_args()
    harness = Harness(args.mode)
    started = monotonic()
    before = None
    print(f"SMOKE {args.mode.upper()} — isolated SQLite / fixture accounts / actual scheduler", flush=True)
    success = False
    try:
        harness.prepare()
        before = harness.owned_database_fingerprint()
        print(f"환경: {harness.run_dir}, 전용 포트: {harness.ports}", flush=True)
        harness.start()
        asyncio.run(live(harness))
        success = True
    except BaseException:
        if harness.run_dir:
            print(f"실패 진단 DB/로그 보존: {harness.run_dir}", flush=True)
            (harness.run_dir / "failure.log").write_text(traceback.format_exc(), encoding="utf-8")
        raise
    finally:
        try:
            harness.stop()
        except BaseException:
            print(f"process cleanup 실패 — DB/로그 보존: {harness.run_dir}", flush=True)
            raise
        after = harness.owned_database_fingerprint() if before is not None else None
        print("PASS [isolation] owned test DB fingerprints (gameplay changes expected): "
              + json.dumps({"before": before, "after": after}), flush=True)
        if success:
            harness.discard()
            print(f"PASS [{args.mode}] 완료 / process stop / temp cleanup: "
                  f"{monotonic() - started:.3f}s", flush=True)


if __name__ == "__main__":
    main()
