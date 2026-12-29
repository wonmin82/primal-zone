"""Run Chromium against one stopped, independent copy of the solo checkpoint."""

import asyncio
import json
import tempfile
from pathlib import Path

from browser_e2e import browser, sanitize_artifacts
from smoke_harness import ROOT, verify_owner


async def run_web(harness, *, lost=False):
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
        print(scenario, json.loads((results / "trial.json").read_text(encoding="utf-8")), flush=True)
    finally:
        harness.stop()
        sanitize_artifacts(results, [password for _, password in harness.credentials])
