"""일반 → 격리 시험 → 일반의 새 설치·실서버 재접속·재기동 인수 검사."""

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from time import monotonic

from smoke import STATE_TIMEOUT, Client, route
from smoke_harness import Harness, bind_database, termination_guard

FIXTURE = Path(__file__).with_name("installation_fixture.py").resolve()


def run(harness, mode):
    harness.owned_database_fingerprint()
    result = subprocess.run([sys.executable, str(FIXTURE), mode], cwd=harness.run_dir / "game",
                            input=json.dumps(harness.credentials), env=harness.env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180, encoding="utf-8")
    lines = result.stdout.strip().splitlines()
    if mode in ("create", "number", "delivery"):
        assert result.returncode and lines[-1].endswith(f"Injected: {mode}"), result.stdout
        assert "T05 관리자 1, READY·실물·번호 0" in lines
        print(lines[0], "실패 주입", mode)
    else:
        assert not result.returncode, result.stdout
        if mode not in ("history", "damage", "crossed", "install"):
            record = json.loads(lines.pop())
            print(*lines, sep="\n")
            return record
        print(*lines, sep="\n")


async def normal_frames(kind, args):
    # Check web payloads without recording user text, tokens or credentials.
    if kind in ("pz_state", "text", "pz_log"):
        content = json.dumps(args, ensure_ascii=False)
        if kind == "pz_log":
            content += "".join(part["text"] for part in args[0]["segments"])
        forbidden = ("trial", "시험 유적", "시험 입구", "시험 통로", "시험실", "시험 안내원", "시험 표식",
                     "시험 임무", "경비룡", "검사 안내원")
        if any(word in content for word in forbidden):
            raise AssertionError(f"T06 일반 {kind} 응답에 시험 콘텐츠 노출")
    return False


async def normal_public(client):
    await route(client, (("남", "hq_concourse"), ("서", "dock")))
    assert "action_controls" in client.state and "hint" in client.state
    assert any(row["name"] == "윤대장" and row["actions"] for row in client.state["interactables"])
    for command, expected in (("지도 목록", "방문한 장소만 표시"), ("임무", "통신탑 복구"),
                              ("윤대장에게 임무 말", "〈수락〉")):
        while not client.messages.empty():
            client.messages.get_nowait()
        await client.send("text", [command])
        async with asyncio.timeout(STATE_TIMEOUT):
            while expected not in await client.messages.get():
                pass


async def login(harness, first, *, final=False):
    harness.start()
    await harness.ready()
    for index, credentials in enumerate(harness.credentials[:2]):
        client = Client(*credentials, harness.ws_url)
        if harness.env["PRIMAL_SMOKE_CONTENT"] == "normal":
            client.drop_frame = normal_frames
        try:
            state = await client.open()
            assert state["zone"] == "staging_room"
            if first and index == 0:
                await route(client, (("남", "hq_concourse"), ("서", "dock")))
                state = await client.act("윤대장에게 수락 말", lambda s: "정비기록" in s["quest"])
            assert ("정비기록" in state["quest"]) == (index == 0)
            if final and index == 1:
                await normal_public(client)
        finally:
            await client.close()
        if client.error:
            raise client.error
    await asyncio.to_thread(harness.graceful_stop)
    harness.processes.clear()
    harness.handles.clear()
    harness.inherited.clear()
    print("T08 WebSocket 로그인", first)


def same(before, after):
    for key in before:
        assert before[key] == after[key], key


def reject_foreign(project, source):
    before = source.owned_database_fingerprint()
    for overrides in ({"PRIMAL_SMOKE_RUN_DIR": str(source.run_dir)},
                      {"PRIMAL_SMOKE_OWNER": source.env["PRIMAL_SMOKE_OWNER"]},
                      {"PRIMAL_SMOKE_CONTENT": source.env["PRIMAL_SMOKE_CONTENT"]}):
        result = subprocess.run(
            [sys.executable, "-c", "from server.conf.smoke_support import owned_run; owned_run()"],
            cwd=project.run_dir / "game", env=dict(project.env, **overrides),
            capture_output=True, timeout=30, encoding="utf-8")
        assert result.returncode and "RuntimeError: " in result.stderr and "smoke" in result.stderr, result.stderr
    assert source.owned_database_fingerprint() == before
    print("T04 T30 연결 전 경로·소유자·등록 거부", project.env["PRIMAL_SMOKE_CONTENT"])


def check_copy(project, source, mode):
    project.owned_database_fingerprint()
    source.owned_database_fingerprint()
    copy = Harness("quick")
    copy.run_dir = Path(tempfile.mkdtemp(prefix="installation-", dir=project.run_dir.parent))
    print("설치 검사 사본", mode, copy.run_dir, flush=True)
    try:
        shutil.copytree(project.run_dir / "game", copy.run_dir / "game")
        copy.env = dict(project.env, PRIMAL_SMOKE_RUN_DIR=str(copy.run_dir),
                        PYTHONPATH=str(copy.run_dir / "game"))
        bind_database(copy.run_dir, copy.env, project.env["PRIMAL_SMOKE_CONTENT"])
        database = "evennia-smoke.sqlite3"
        shutil.copyfile(source.run_dir / database, copy.run_dir / database)
        before = copy.owned_database_fingerprint()
        run(copy, mode)
        if mode in ("create", "number", "delivery"):
            if mode != "delivery":
                # Retry prepare_world on the original failed database, without migrating.
                run(copy, "install")
            result = run(copy, "committed")
            print("T05", mode, "커밋 후 독립 조회", result["world"])
        if mode == "crossed":
            assert before == copy.owned_database_fingerprint()
    finally:
        copy.stop()
    # Preserve diagnostic copies on any failure, including an ownership mismatch.
    copy.owned_database_fingerprint()
    copy.discard()


def scenario(harness, content):
    start = monotonic()
    harness.prepare(FIXTURE, content=content)
    print(content, harness.run_dir)
    if content == "probe":
        run(harness, "create")
        run(harness, "number")
    if content == "trial":
        schema = harness.owned_database_fingerprint()
        for fault in ("create", "number", "delivery"):
            check_copy(harness, harness, fault)
        assert schema == harness.owned_database_fingerprint()
        run(harness, "install")
    else:
        run(harness, "delivery")
    initial = run(harness, "initial")
    if content != "normal":
        check_copy(harness, harness, "damage")
    asyncio.run(login(harness, True))
    same(initial, run(harness, "restart"))
    before = run(harness, "move") if content != "normal" else initial
    asyncio.run(login(harness, False))
    same(before, run(harness, "restart"))
    run(harness, "history")
    print(content, "통과", round(monotonic() - start, 2), "s")
    return initial


def main():
    if not __debug__:
        raise RuntimeError("검사에는 assert가 필요합니다.")
    parser = argparse.ArgumentParser()
    parser.add_argument("--trial", action="store_true", help="단일 방 대신 실제 3개 방으로 검사")
    content = "trial" if parser.parse_args().trial else "probe"
    normal, extra = Harness("quick"), Harness("quick")
    try:
        first = scenario(normal, "normal")
        original = normal.owned_database_fingerprint()
        second = scenario(extra, content)
        if content == "trial":
            reject_foreign(normal, extra)
            reject_foreign(extra, normal)
            assert first["world"] != second["world"]
            for key in ("spawns", "facilities", "exits"):
                assert first[key].items() <= second[key].items()
            assert second["spawns"].keys() - first["spawns"].keys() == {
                "trial_entry:guide", "trial_gallery:scavenger", "trial_gallery:scavenger_02", "trial_chamber:guard"}
            assert second["facilities"].keys() - first["facilities"].keys() == {"trial_marker"}
        check_copy(normal, extra, "crossed")
        check_copy(extra, normal, "crossed")
        assert original == normal.owned_database_fingerprint()
        for key in ("actions", "bindings"):
            assert first[key] == second[key]
        same(first, run(normal, "restart"))
        print("T02 T06 T30 일반 → 시험 → 일반, 교차 검사 직후 일반 DB 지문 불변")
        if content == "trial":
            asyncio.run(login(normal, False, final=True))
            same(first, run(normal, "restart"))
            run(normal, "history")
            print("T06 T11 최종 일반 실서버 재로그인·지도 목록·임무·대화·웹 행동·힌트 시험 노출 0")
    finally:
        for harness in (normal, extra):
            harness.stop()
    for harness in (normal, extra):
        harness.discard()


if __name__ == "__main__":
    with termination_guard():
        main()
