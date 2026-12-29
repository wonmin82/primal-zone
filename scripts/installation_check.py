"""일반 → 단일 방 시험 → 일반의 새 설치·실서버 재접속·재기동 인수 검사."""

import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from time import monotonic

from smoke import Client, route
from smoke_harness import Harness, bind_database

FIXTURE = Path(__file__).with_name("installation_fixture.py").resolve()


def run(harness, mode):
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
        if mode not in ("history", "damage", "crossed"):
            record = json.loads(lines.pop())
            print(*lines, sep="\n")
            return record
        print(*lines, sep="\n")


async def login(harness, first):
    harness.start()
    await harness.ready()
    for index, credentials in enumerate(harness.credentials[:2]):
        client = Client(*credentials, harness.ws_url)
        try:
            state = await client.open()
            assert state["zone"] == "staging_room"
            if first and index == 0:
                await route(client, (("남", "hq_concourse"), ("서", "dock")))
                state = await client.act("윤대장에게 수락 말", lambda s: "정비기록" in s["quest"])
            assert ("정비기록" in state["quest"]) == (index == 0)
            if harness.env["PRIMAL_SMOKE_CONTENT"] == "normal":
                assert "검사 안내원" not in json.dumps(state, ensure_ascii=False)
        finally:
            await client.close()
    await asyncio.to_thread(harness.graceful_stop)
    harness.processes.clear()
    harness.handles.clear()
    harness.inherited.clear()
    print("T08 WebSocket 로그인", first)


def same(before, after):
    for key in before:
        assert before[key] == after[key], key


def check_copy(project, source, mode):
    source.owned_database_fingerprint()
    with tempfile.TemporaryDirectory(dir=project.run_dir.parent) as temp:
        copy = Harness("quick")
        copy.run_dir = Path(temp)
        shutil.copytree(project.run_dir / "game", copy.run_dir / "game")
        copy.env = dict(project.env, PRIMAL_SMOKE_RUN_DIR=temp, PYTHONPATH=str(copy.run_dir / "game"))
        bind_database(copy.run_dir, copy.env, project.env["PRIMAL_SMOKE_CONTENT"])
        database = "evennia-smoke.sqlite3"
        shutil.copyfile(source.run_dir / database, copy.run_dir / database)
        before = copy.owned_database_fingerprint()
        run(copy, mode)
        if mode == "crossed":
            assert before == copy.owned_database_fingerprint()


def scenario(harness, content):
    start = monotonic()
    harness.prepare(FIXTURE, content=content)
    print(content, harness.run_dir)
    if content == "probe":
        run(harness, "create")
        run(harness, "number")
    run(harness, "delivery")
    initial = run(harness, "initial")
    if content == "probe":
        check_copy(harness, harness, "damage")
    asyncio.run(login(harness, True))
    same(initial, run(harness, "restart"))
    before = run(harness, "move") if content == "probe" else initial
    asyncio.run(login(harness, False))
    same(before, run(harness, "restart"))
    run(harness, "history")
    print(content, "통과", round(monotonic() - start, 2), "s")
    return initial


def main():
    if not __debug__:
        raise RuntimeError("검사에는 assert가 필요합니다.")
    normal, probe = Harness("quick"), Harness("quick")
    try:
        first = scenario(normal, "normal")
        original = normal.owned_database_fingerprint()
        second = scenario(probe, "probe")
        check_copy(normal, probe, "crossed")
        check_copy(probe, normal, "crossed")
        assert original == normal.owned_database_fingerprint()
        for key in ("actions", "bindings"):
            assert first[key] == second[key]
        same(first, run(normal, "restart"))
        print("T02 T06 T30 일반 → 시험 → 일반, 일반 DB 불변")
    finally:
        for harness in (normal, probe):
            harness.stop()
    for harness in (normal, probe):
        harness.discard()


if __name__ == "__main__":
    main()
