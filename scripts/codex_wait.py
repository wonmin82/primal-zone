"""허용된 장기 검사와 CI 대기를 독립 Worker에 맡기는 CLI."""

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import codex_watch as watch

DEFAULT_TIMEOUTS = {"test": 1800, "smoke": 900, "smoke-full": 2700, "ci": 2700, "release": 5400}
_workers = {}


def validate_request(root, *, kind, thread=None, timeout=None, ready_timeout=5, command="test",
                     labels=(), parallel=None, reverse=False, repo=None, run_id=None, sha=None,
                     attempt=None, pr=None, pr_head_sha=None, release=False):
    deadline = time.monotonic() + 30
    identity = watch.store.checkout_identity(root)
    root = Path(identity["checkout"])
    if kind not in {"local", "ci"} or command not in {"test", "smoke", "smoke-full"}:
        raise ValueError("허용되지 않은 검사 종류입니다.")
    if thread is not None and (not thread or len(thread) > 200 or thread.startswith("-")
                               or any(ord(c) < 32 for c in thread)):
        raise ValueError("잘못된 thread입니다.")
    timeout = timeout if timeout is not None else DEFAULT_TIMEOUTS[command if kind == "local" else "release" if release else "ci"]
    if not all(isinstance(v, (int, float)) and math.isfinite(v) and v > 0 for v in (timeout, ready_timeout)):
        raise ValueError("Timeout은 유한한 양수여야 합니다.")
    request = {"repository": str(root), "checkout_identity": identity, "kind": kind,
               "thread": thread, "timeout": timeout, "python": sys.executable, "ready_timeout": ready_timeout}
    watch.store.check_legacy(root)
    if kind == "local":
        if command != "test" and (labels or parallel is not None or reverse):
            raise ValueError("labels/parallel/reverse는 test에만 사용할 수 있습니다.")
        if parallel is not None and (not isinstance(parallel, int) or parallel < 1):
            raise ValueError("parallel은 양의 정수여야 합니다.")
        if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", label) for label in labels):
            raise ValueError("테스트 label은 Python 경로여야 합니다.")
        if command == "test" and parallel is None:
            parallel = min(4, os.process_cpu_count() or 1)
        with watch.auxiliary_execution(request, deadline) as boundary:
            baseline = watch.snapshot(boundary)
        request.update(command=command, labels=list(labels), parallel=parallel, reverse=reverse,
                       baseline=baseline)
    else:
        if pr_head_sha is not None and pr is None:
            raise ValueError("--pr-head-sha에는 --pr이 필요합니다.")
        with watch.auxiliary_execution(request, deadline) as boundary:
            if repo is None:
                code, stdout, _ = watch.call_bounded(boundary,
                    ["git", "-C", str(root), "remote", "get-url", "origin"], 10)
                if code:
                    raise ValueError("origin 확인 실패. --repo owner/name이 필요합니다.")
                match = re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?",
                                     stdout.decode().strip())
                repo = match.group(1) if match else None
            request["ci_target"] = watch.ci.pin(
                lambda args, seconds: watch.call_bounded(boundary, args, seconds), deadline,
                repo=repo, run_id=run_id, sha=sha, attempt=attempt, pr=pr, pr_head_sha=pr_head_sha)
    request["reservation_key"] = watch.store.reservation_key(request)
    return request


def optional_json(path):
    try:
        return watch.read_json(path)
    except FileNotFoundError:
        return None


def ready_state(directory, request):
    state = optional_json(directory / "state.json")
    if state is None:
        return False
    if state != {"job_id": request["job_id"], "nonce": request["nonce"], "ready": True}:
        raise ValueError("READY 기록 무결성 오류")
    return True


def original_result(directory, request):
    path = directory / "result.json"
    result = optional_json(path)
    if result is None:
        return None
    elapsed = result.get("elapsed_seconds")
    if (result.get("job_id") != request["job_id"] or result.get("nonce") != request["nonce"]
            or result.get("status") not in watch.TERMINAL - {"INTERRUPTED"}
            or not isinstance(elapsed, (int, float)) or not math.isfinite(elapsed) or elapsed < 0
            or result.get("kind") != request["kind"] or result.get("target") != watch.result_target(request)
            or type(result.get("ready")) is not bool or type(result.get("cleanup_verified")) is not bool):
        raise ValueError("최종 결과 무결성 오류")
    if result["status"] == "PASSED":
        finished = result.get("finished_at")
        if (type(result.get("exit_code")) is not int or result["exit_code"] != 0
                or not result["cleanup_verified"] or not result["ready"]
                or not isinstance(finished, (int, float)) or not math.isfinite(finished) or finished <= 0):
            raise ValueError("성공 결과의 종료 코드/정리 근거 오류")
        if request["kind"] == "local":
            if (result.get("baseline") != request["baseline"] or result.get("final_baseline") != request["baseline"]
                    or result.get("test_status") != "PASSED"):
                raise ValueError("성공 결과의 실제 검증 기준 누락")
        else:
            watch.ci.verify_result(request["ci_target"], result["run"])
    return result


def present_result(directory, request, result, deadline, *, revalidate=True):
    value = {**result, "original_status": result["status"], "validation": "NOT_APPLICABLE",
             "result_path": str(directory / "result.json")}
    try:
        value["notification"] = optional_json(directory / "notification.json") or {
            "status": "NOT_REQUESTED" if not request.get("thread") else "PENDING",
            "session_resumed": "UNVERIFIED",
        }
    except (OSError, ValueError) as error:
        value["notification"] = {"status": "UNKNOWN", "error": str(error)}
    if result["status"] != "PASSED":
        return value
    if not revalidate:
        value.update(status="COMPLETED", validation="NOT_CHECKED")
        return value
    try:
        if time.monotonic() >= deadline:
            raise TimeoutError("현재 결과 재검증 시간 제한 초과")
        watch.verify_execution_checkout(request)
        with watch.auxiliary_execution(request, deadline) as boundary:
            if request["kind"] == "local":
                current = watch.snapshot(boundary)
                if current != request["baseline"]:
                    raise watch.ci.TargetChanged("현재 소스 검증 기준 변경")
            else:
                watch.ci.verify(lambda args, seconds: watch.call_bounded(boundary, args, seconds),
                                deadline, request["ci_target"])
        if time.monotonic() >= deadline:
            raise TimeoutError("현재 결과 재검증 시간 제한 초과")
        value["validation"] = "VALID"
    except watch.ci.TargetChanged as error:
        value.update(status="STALE", validation="MISMATCH", reason=str(error))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, watch.StopRequested) as error:
        value.update(status="ERROR", validation="UNVERIFIED", reason=str(error) or "현재 유효성 확인 실패")
    return value


def observed_reservation(directory, request):
    try:
        return watch.store.reservation_status(directory, request)
    except OSError:
        return "UNKNOWN"


def status(root, job_id, *, deadline=None, revalidate=True):
    deadline = min(deadline if deadline is not None else math.inf, time.monotonic() + 30)
    try:
        directory = watch.job_directory(root, job_id)
        request = watch.read_json(directory / "request.json")
        watch.validate_saved_request(request)
        watch.store.validate_request_location(root, directory, request)
        if request["job_id"] != job_id:
            raise ValueError("Job 식별 정보 불일치")
        result = original_result(directory, request)
        if result is None:
            reservation = observed_reservation(directory, request)
            ready = ready_state(directory, request)
            child = _workers.get(job_id)
            if child is not None and child.poll() is not None:
                observed = "INTERRUPTED"
            elif not ready:
                observed = "STARTING" if reservation == "HELD" and time.monotonic() < request["ready_deadline"] else "UNKNOWN"
            else:
                try:
                    lease = watch.store.observe_lease(directory, request)
                except ValueError:
                    if (result := original_result(directory, request)) is None:
                        raise
                else:
                    observed = {"HELD": "RUNNING", "AVAILABLE": "INTERRUPTED", "UNKNOWN": "UNKNOWN"}[lease]
                    if observed == "RUNNING" and reservation != "HELD":
                        observed = "UNKNOWN"
            if result is None:
                result = original_result(directory, request)
        if result is not None:
            return {**present_result(directory, request, result, deadline, revalidate=revalidate),
                    "reservation": observed_reservation(directory, request)}
        value = {"job_id": job_id, "status": observed, "ready": ready, "reservation": reservation,
                 "result_path": str(directory / "result.json")}
        if observed == "INTERRUPTED":
            value.update(result_missing=True, cleanup_verified=False)
        if observed == "UNKNOWN":
            value["reason"] = "Worker 활동을 확인할 수 없습니다."
        return value
    except (OSError, ValueError, KeyError, RuntimeError, TypeError) as error:
        return {"job_id": job_id, "status": "ERROR", "error": str(error)}


def spawn_worker(request, directory):
    options = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS}
               if os.name == "nt" else {"start_new_session": True})
    with (directory / "output.log").open("xb") as log:
        _workers[request["job_id"]] = subprocess.Popen(
            [request["python"], str(Path(__file__).with_name("codex_watch.py")),
             request["repository"], request["job_id"]],
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            cwd=request["repository"], close_fds=True, **options)


def await_ready(request, duplicate):
    root, job_id = Path(request["repository"]), request["job_id"]
    while True:
        value = status(root, job_id, revalidate=False)
        if "original_status" in value or value["status"] == "RUNNING" or value["status"] in watch.TERMINAL:
            accepted = value["status"] == "RUNNING" or ("original_status" in value and value["ready"])
            return {**value, "accepted": accepted, "duplicate": duplicate}
        remaining = request["ready_deadline"] - time.monotonic()
        if remaining <= 0:
            return {**value, "status": "UNKNOWN", "duplicate": duplicate,
                    "error": "READY 제한 내 인수를 확인하지 못했습니다. 같은 Job의 결과를 확인하세요."}
        time.sleep(min(0.02, remaining))


def equivalent(request, existing):
    fields = ("kind", "timeout", "python")
    fields += (("command", "labels", "parallel", "reverse", "baseline", "checkout_identity")
               if request["kind"] == "local" else ("ci_target",))
    return all(request[name] == existing[name] for name in fields)


def start(request):
    root = Path(request["repository"])
    watch.store.check_legacy(root)
    job_id = uuid.uuid4().hex
    directory = watch.job_directory(root, job_id)
    request = {**request, "schema_version": 1, "job_id": job_id, "nonce": uuid.uuid4().hex,
               "ready_deadline": time.monotonic() + request["ready_timeout"]}
    watch.validate_saved_request(request)
    directory.mkdir(mode=0o700)
    watch.store.prepare_job(directory, request)
    existing = watch.store.reserve(directory, request)
    if existing is not None:
        shutil.rmtree(directory)
        watch.validate_saved_request(existing)
        if not equivalent(request, existing):
            raise ValueError(f"활성 Job {existing['job_id']}과 실행 대상이 충돌합니다.")
        return await_ready(existing, True)
    try:
        spawn_worker(request, directory)
    except (FileNotFoundError, PermissionError) as error:
        if job_id in _workers:
            raise
        result = watch.write_result(directory, request, {"status": "ERROR", "ready": False, "exit_code": None,
                 "cleanup_verified": True, "error": str(error), "phase": "worker_start"}, time.monotonic())
        watch.store.release_reservation(directory, request)
        return result
    except OSError as error:
        return {"job_id": job_id, "status": "UNKNOWN", "reservation": "HELD", "error": str(error)}
    return await_ready(request, False)


def wait_for_result(root, job_id, timeout):
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("결과 대기 시간은 0보다 큰 유한한 초 단위 값이어야 합니다.")
    deadline = time.monotonic() + timeout
    while True:
        value = status(root, job_id, deadline=deadline)
        if value["status"] in watch.TERMINAL:
            if value.get("validation") == "UNVERIFIED" and time.monotonic() >= deadline:
                value["wait_expired"] = True
            return value
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return {**value, "wait_expired": True}
        time.sleep(min(1, remaining))


def cancel(root, job_id):
    value = status(root, job_id, revalidate=False)
    if value["status"] in {"STARTING", "RUNNING"} and value.get("reservation") == "HELD":
        directory = watch.job_directory(root, job_id)
        request = watch.read_json(directory / "request.json")
        result = original_result(directory, request)
        path = directory / "cancel"
        if result is None:
            created = False
            try:
                path.touch(exist_ok=False)
                created = True
            except FileExistsError:
                pass
            result = original_result(directory, request)
            if result is None:
                return {**value, "cancel_requested": True, "remote_run_cancelled": False}
            if created:
                path.unlink(missing_ok=True)
        value = {**present_result(directory, request, result, 0, revalidate=False),
                 "reservation": observed_reservation(directory, request)}
    if "original_status" in value:
        return {**value, "already_completed": True, "cancel_requested": False}
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="local/ci의 종료 코드 0은 접수입니다. 현재 성공은 status/wait로 확인하세요.",
    )
    commands = parser.add_subparsers(dest="kind", required=True)
    local = commands.add_parser("local")
    local.add_argument("--command", choices=("test", "smoke", "smoke-full"), default="test")
    local.add_argument("labels", nargs="*")
    local.add_argument("--parallel", type=int)
    local.add_argument("--reverse", action="store_true")
    ci = commands.add_parser("ci")
    ci.add_argument("--repo")
    ci.add_argument("--run-id", type=int, required=True)
    ci.add_argument("--sha", required=True, help="GitHub Actions Run의 전체 SHA")
    ci.add_argument("--pr-head-sha", help="--pr과 함께 지정하는 PR HEAD 전체 SHA")
    ci.add_argument("--attempt", type=int)
    ci.add_argument("--pr", type=int)
    ci.add_argument("--release", action="store_true")
    for command in (local, ci):
        command.add_argument("--thread")
        command.add_argument("--timeout", type=float)
        command.add_argument("--ready-timeout", type=float, default=5)
    commands.add_parser("status", help="현재 상태를 조회하고 성공 결과를 재검증합니다.").add_argument("job_id")
    commands.add_parser("cancel", help="활성 Job의 취소를 요청합니다. 완료 Job은 조회만 합니다.").add_argument("job_id")
    wait = commands.add_parser("wait", help="기존 Job의 최종 결과를 기다립니다.")
    wait.add_argument("job_id")
    wait.add_argument("--timeout", type=float, default=45, help="이번 결과 대기의 최대 초 (기본 45)")
    args = vars(parser.parse_args(argv))
    try:
        root = Path.cwd()
        kind = args.pop("kind")
        if kind in {"status", "cancel"}:
            result = (status if kind == "status" else cancel)(root, args["job_id"])
        elif kind == "wait":
            result = wait_for_result(root, args["job_id"], args["timeout"])
        else:
            result = start(validate_request(root, kind=kind, **args))
        print(json.dumps(result, ensure_ascii=False))
        if kind == "wait":
            return int(result["status"] != "PASSED")
        if kind == "cancel":
            return int(not result.get("cancel_requested") and result.get("original_status") != "PASSED")
        if kind in {"local", "ci"}:
            return int(not result.get("accepted"))
        return int(result["status"] not in {"STARTING", "RUNNING", "PASSED"})
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError, watch.StopRequested) as error:
        print(json.dumps({"status": "ERROR", "error": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
