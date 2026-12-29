"""Run Chromium against one stopped, independent copy of the solo checkpoint."""

import asyncio
import json
import tempfile
from pathlib import Path

from browser_e2e import browser, sanitize_artifacts
from smoke_harness import ROOT, verify_owner

if not __debug__:
    raise RuntimeError("최적화 모드에서는 시험 검증을 실행할 수 없습니다.")


async def run_web(harness, *, lost=False):
    if harness.env.get("PYTHONOPTIMIZE", "") not in ("", "0"):
        raise RuntimeError("최적화 모드에서는 스냅샷을 검증할 수 없습니다.")
    if "PYTHONDONTWRITEBYTECODE" in harness.env or not Path(harness.env["PYTHONPYCACHEPREFIX"]).is_dir():
        raise RuntimeError("웹 검증용 임시 캐시가 필요합니다.")
    owner = verify_owner(harness.run_dir, harness.env)
    if harness.mode != "full" or owner[1] != "trial" or harness.processes:
        raise RuntimeError("정지 상태의 독립 시험 사본이 필요합니다.")
    scenario = "TRIAL-LOSS" if lost else "TRIAL"
    parent = ROOT / "work/browser-e2e"
    parent.mkdir(exist_ok=True)
    results = Path(tempfile.mkdtemp(prefix="trial-", dir=parent)).resolve()
    harness.env["PRIMAL_INTEGRATION_SCENARIO"] = scenario
    print(scenario, results, flush=True)
    try:
        harness.start()
        await harness.supervise(browser(harness, results))
        await asyncio.to_thread(harness.graceful_stop)
        if (not harness.browser_processes_stopped or (harness.run_dir / "browser-credentials.json").exists()
                or verify_owner(harness.run_dir, harness.env) != owner):
            raise RuntimeError("시험 브라우저 정리 또는 소유권 확인 실패")
        evidence = json.loads((results / "trial.json").read_text(encoding="utf-8"))
        if evidence["step"] != "완료" or evidence["scenario"] != scenario:
            raise RuntimeError("시험 브라우저 결과 불일치")
        print(scenario, evidence, flush=True)
        return {key: evidence[key] for key in (
            "account", "hero", "witness", "guide", "start", "combat", "loot", "before", "after", "final",
        )}
    finally:
        harness.stop()
        sanitize_artifacts(results, [password for _, password in harness.credentials])
