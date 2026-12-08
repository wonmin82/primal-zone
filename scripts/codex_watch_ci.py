"""GitHub Actions에서 고정한 실행 대상만 읽기 전용으로 감시한다."""

import json
import re
import time
from email.utils import parsedate_to_datetime

POLL_INTERVAL = 15
QUERY_TIMEOUT = 10
_RUN_FIELDS = ("repo", "repository_id", "run_id", "attempt", "sha", "workflow_id",
               "workflow_path", "event", "head_repository", "head_repository_id", "head_branch")
_PR_FIELDS = ("pr", "pr_head_sha", "pr_base_ref", "pr_head_ref", "pr_head_repo", "pr_head_repo_id")
_PR_EVENTS = {"pull_request", "pull_request_target"}
_RUN_ONLY_GUIDANCE = ("--pr과 --pr-head-sha를 생략하면 지정 Run만 검증합니다. "
                      "PR의 현재 HEAD와 필수 검사는 GitHub PR 또는 gh pr checks에서 별도로 확인하세요.")
_IN_PROGRESS = {"requested", "waiting", "pending", "queued", "in_progress"}
_CONCLUSIONS = {"success": "PASSED", "failure": "FAILED", "action_required": "FAILED",
                "startup_failure": "FAILED", "cancelled": "CANCELLED", "timed_out": "TIMED_OUT"}


class TargetChanged(ValueError):
    """응답에 있는 검증 대상이 고정된 대상과 다르다."""


class QueryError(RuntimeError):
    """GitHub 조회 결과를 확인할 수 없다."""

    def __init__(self, message, *, category="response", retry_after=None):
        super().__init__(message)
        self.category = category
        self.retry_after = retry_after


def _positive(value):
    return type(value) is int and value > 0


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value) is not None


def _repo(value):
    return (isinstance(value, str) and re.fullmatch(r"[a-z0-9_.-]+/[a-z0-9_.-]+", value) is not None
            and all(part not in {".", ".."} for part in value.split("/")))


def _name(value):
    return isinstance(value, str) and 0 < len(value) <= 1024 and all(ord(char) >= 32 for char in value)


def validate_target(target):
    if not isinstance(target, dict) or target.keys() != set(_RUN_FIELDS + _PR_FIELDS):
        raise ValueError("저장된 CI 검증 대상 형식 오류")
    if (not all(_positive(target[key]) for key in ("repository_id", "run_id", "attempt", "workflow_id"))
            or not _repo(target["repo"]) or not _sha(target["sha"])
            or not _name(target["workflow_path"]) or not _name(target["event"])):
        raise ValueError("저장된 Run 식별 정보 오류")
    if target["head_repository"] is None:
        if target["head_repository_id"] is not None:
            raise ValueError("저장된 Run Source Repository 오류")
    elif not _repo(target["head_repository"]) or not _positive(target["head_repository_id"]):
        raise ValueError("저장된 Run Source Repository 오류")
    if target["head_branch"] is not None and not _name(target["head_branch"]):
        raise ValueError("저장된 Run Source Branch 오류")
    if target["pr"] is None:
        if any(target[key] is not None for key in _PR_FIELDS[1:]):
            raise ValueError("PR 번호 없이 PR 검증 정보가 저장되었습니다.")
    elif (not _positive(target["pr"]) or not _sha(target["pr_head_sha"])
          or not _name(target["pr_base_ref"]) or not _name(target["pr_head_ref"])
          or not _repo(target["pr_head_repo"]) or not _positive(target["pr_head_repo_id"])):
        raise ValueError("저장된 PR 식별 정보 오류")


def _retry_after(headers, *, remaining_zero):
    # 서버 시각을 대기 길이로 바꾼 뒤 실제 대기는 monotonic deadline을 사용한다.
    delay = POLL_INTERVAL
    if remaining_zero:
        try:
            delay = max(delay, int(headers["x-ratelimit-reset"]) - time.time())
        except (KeyError, ValueError, OverflowError):
            delay = max(delay, 60)
    if "retry-after" in headers:
        try:
            value = float(int(headers["retry-after"]))
        except (ValueError, OverflowError):
            try:
                value = parsedate_to_datetime(headers["retry-after"]).timestamp() - time.time()
            except (ValueError, TypeError, OSError, OverflowError):
                value = 60
        delay = max(delay, value)
    elif not remaining_zero:
        delay = max(delay, 60)
    return delay


def _query(call, deadline, endpoint):
    budget = min(QUERY_TIMEOUT, deadline - time.monotonic())
    if budget <= 0:
        raise QueryError("GitHub 조회 예산이 소진되었습니다.", category="timeout")
    try:
        code, stdout, stderr = call(
            ["gh", "api", "--hostname", "github.com", "--method", "GET", "--include",
             "--header", "Accept: application/vnd.github+json", endpoint], budget)
    except TimeoutError as error:
        raise QueryError("개별 GitHub 조회 시간 초과", category="timeout",
                         retry_after=POLL_INTERVAL) from error
    if time.monotonic() >= deadline:
        raise QueryError("GitHub 조회 예산이 소진되었습니다.", category="timeout")

    parts = re.split(rb"\r?\n\r?\n", stdout, maxsplit=1)
    lines = parts[0].splitlines()
    match = re.fullmatch(rb"HTTP/\d(?:\.\d+)? (\d{3})(?: .*)?", lines[0]) if len(parts) == 2 and lines else None
    status = int(match.group(1)) if match else None
    headers = {}
    if status is not None:
        for line in lines[1:]:
            key, _, value = line.partition(b":")
            headers[key.decode("ascii", errors="replace").lower()] = value.decode("ascii", errors="replace").strip()
    if status == 200 and code == 0:
        try:
            return json.loads(parts[1])
        except (ValueError, UnicodeError) as error:
            raise QueryError("GitHub 응답 JSON 오류") from error

    # 응답에는 프라이빗 저장소와 인증 관련 정보가 있을 수 있으므로 진단에 원문을 넣지 않는다.
    error_text = stderr.lower()
    if status in {403, 429}:
        message = parts[1].lower()
        remaining_zero = headers.get("x-ratelimit-remaining") == "0"
        if (status == 429 or remaining_zero or "retry-after" in headers
                or b"api rate limit exceeded" in message or b"secondary rate limit" in message):
            raise QueryError("GitHub API 요청 제한", category="rate_limit",
                             retry_after=_retry_after(headers, remaining_zero=remaining_zero))
    if status in {401, 403} or (status is None and code and b"gh auth login" in error_text):
        raise QueryError("GitHub 인증 또는 권한 오류", category="authorization")
    if status is not None and 500 <= status <= 599:
        raise QueryError(f"GitHub API 서버 오류(HTTP {status})", category="server",
                         retry_after=_retry_after(headers, remaining_zero=False)
                         if "retry-after" in headers else POLL_INTERVAL)
    if status is None and code and any(indicator in error_text for indicator in (
        b"dial tcp:", b"i/o timeout", b"tls handshake timeout", b"connection reset by peer",
        b"temporary failure in name resolution", b"unexpected eof", b"context deadline exceeded",
    )):
        raise QueryError("GitHub API 연결 오류", category="network", retry_after=POLL_INTERVAL)
    if status is not None:
        raise QueryError(f"GitHub API 조회 오류(HTTP {status})", category="http")
    raise QueryError("GitHub API 응답 헤더를 확인할 수 없습니다.")


def _object(value):
    if not isinstance(value, dict):
        raise QueryError("GitHub 응답 객체 형식 오류")
    return value


def _repo_identity(value):
    value = _object(value)
    name = value.get("full_name")
    normalized = name.lower() if isinstance(name, str) else None
    if not _repo(normalized) or not _positive(value.get("id")):
        raise QueryError("GitHub Repository 식별 정보 오류")
    return normalized, value["id"]


def _read_run(call, deadline, repo, run_id):
    value = _object(_query(call, deadline, f"repos/{repo}/actions/runs/{run_id}"))
    actual_repo, repository_id = _repo_identity(value.get("repository"))
    source = value.get("head_repository")
    source_repo, source_id = _repo_identity(source) if source is not None else (None, None)
    run = {"repo": actual_repo, "repository_id": repository_id, "run_id": value.get("id"),
           "sha": value.get("head_sha"), "attempt": value.get("run_attempt"),
           "workflow_id": value.get("workflow_id"), "workflow_path": value.get("path"),
           "event": value.get("event"), "head_repository": source_repo, "head_repository_id": source_id,
           "head_branch": value.get("head_branch"), "status": value.get("status"),
           "conclusion": value.get("conclusion")}
    try:
        validate_target({field: run.get(field) for field in _RUN_FIELDS + _PR_FIELDS})
    except ValueError as error:
        raise QueryError("GitHub Run 식별 정보 오류") from error
    status, conclusion = run["status"], run["conclusion"]
    if (not isinstance(status, str) or status not in _IN_PROGRESS | {"completed"}
            or (status == "completed" and not _name(conclusion))
            or (status != "completed" and conclusion is not None and conclusion != "")):
        raise QueryError("GitHub Run 상태 또는 Conclusion 응답 오류")
    links = value.get("pull_requests")
    if not isinstance(links, list) or not all(isinstance(link, dict) and _positive(link.get("number"))
                                              for link in links):
        raise QueryError("GitHub Run의 PR 연결 응답 오류")
    return run, links


def _match(expected, actual, fields):
    if any(expected[key] != actual[key] for key in fields):
        raise TargetChanged("고정된 GitHub Run 또는 PR 검증 대상이 변경되었습니다.")


def _read_pr(call, deadline, run, number, head_sha):
    repo = run["repo"]
    value = _object(_query(call, deadline, f"repos/{repo}/pulls/{number}"))
    head, base = _object(value.get("head")), _object(value.get("base"))
    head_repo, head_id = _repo_identity(head.get("repo"))
    base_repo, base_id = _repo_identity(base.get("repo"))
    if (not _positive(value.get("number")) or not _sha(head.get("sha")) or not _sha(base.get("sha"))
            or not _name(head.get("ref")) or not _name(base.get("ref"))):
        raise QueryError("GitHub PR 식별 정보 오류")
    if (value["number"] != number or (base_repo, base_id) != (repo, run["repository_id"])
            or (head_sha is not None and head_sha != head["sha"])):
        raise TargetChanged("PR 번호, Base Repository 또는 HEAD SHA가 일치하지 않습니다.")
    return ({"pr": number, "pr_head_sha": head["sha"], "pr_base_ref": base["ref"],
             "pr_head_ref": head["ref"], "pr_head_repo": head_repo, "pr_head_repo_id": head_id},
            base["sha"])


def _matches_direct_link(link, run, pr):
    head, base = _object(link.get("head")), _object(link.get("base"))
    head_id, base_id = _object(head.get("repo")).get("id"), _object(base.get("repo")).get("id")
    if (not _positive(head_id) or not _positive(base_id) or not _sha(head.get("sha"))
            or not _name(head.get("ref")) or not _name(base.get("ref"))):
        raise QueryError("GitHub Run과 PR의 직접 연결 응답 오류")
    return (link["number"] == pr["pr"] and head["sha"] == pr["pr_head_sha"]
            and head["ref"] == pr["pr_head_ref"] and head_id == pr["pr_head_repo_id"]
            and base["ref"] == pr["pr_base_ref"] and base_id == run["repository_id"])


def _verify_pr_link(call, deadline, run, links, pr, base_sha):
    if links:
        if run["event"] in _PR_EVENTS and len({link["number"] for link in links}) > 1:
            raise TargetChanged(f"Run에 여러 PR 연결이 있어 트리거 PR을 확정할 수 없습니다. {_RUN_ONLY_GUIDANCE}")
        direct = next((link for link in links if link["number"] == pr["pr"]
                       and _matches_direct_link(link, run, pr)), None)
        if direct is None:
            raise TargetChanged("Run의 직접 PR 연결이 현재 PR HEAD 및 Base와 일치하지 않습니다.")
        if run["sha"] != pr["pr_head_sha"]:
            base_sha = direct["base"].get("sha")
            if not _sha(base_sha):
                raise QueryError("Run에 합성 Merge를 확인할 Base SHA가 없습니다.")
            _verify_merge(call, deadline, run, pr, base_sha)
        return
    _verify_commit_link(call, deadline, run, pr)
    if run["sha"] != pr["pr_head_sha"]:
        _verify_merge(call, deadline, run, pr, base_sha)


def _verify_commit_link(call, deadline, run, pr):
    # Fork 및 일부 PR Run에서는 pull_requests가 비어 있다. Source와 Commit→PR 연결을
    # 함께 확인하고 과거 PR 조상 커밋으로 현재 HEAD를 대체하지 않는다.
    if ((run["head_repository"], run["head_repository_id"], run["head_branch"])
            != (pr["pr_head_repo"], pr["pr_head_repo_id"], pr["pr_head_ref"])):
        raise TargetChanged("Run의 Source Repository 또는 Branch가 PR과 일치하지 않습니다.")
    repo, sha = run["repo"], run["sha"]
    if run["event"] in _PR_EVENTS and sha == pr["pr_head_sha"]:
        # 커밋 목록에는 닫힌 PR이 빠질 수 있어 트리거의 귀속을 증명할 수 없다.
        raise TargetChanged(f"Run의 직접 PR 연결이 없고 Run SHA가 PR HEAD와 같습니다. "
                            f"PR 귀속을 확인할 수 없습니다. {_RUN_ONLY_GUIDANCE}")
    associated = _query(call, deadline, f"repos/{repo}/commits/{sha}/pulls?per_page=100")
    if not isinstance(associated, list) or not all(isinstance(link, dict) and _positive(link.get("number"))
                                                   for link in associated):
        raise QueryError("GitHub Commit과 PR의 연결 응답 오류")
    if run["event"] in _PR_EVENTS:
        merge_ref = _object(_query(call, deadline, f"repos/{repo}/git/ref/pull/{pr['pr']}/merge"))
        if (merge_ref.get("ref") != f"refs/pull/{pr['pr']}/merge"
                or _object(merge_ref.get("object")).get("sha") != sha):
            raise TargetChanged("Run SHA가 지정한 PR의 합성 Merge ref와 일치하지 않습니다.")
    if not any(_matches_direct_link(link, run, pr) for link in associated if link["number"] == pr["pr"]):
        raise TargetChanged("GitHub Commit과 지정한 PR의 연결을 확인할 수 없습니다.")


def _verify_merge(call, deadline, run, pr, base_sha):
    repo, sha = run["repo"], run["sha"]
    merge = _object(_query(call, deadline, f"repos/{repo}/commits/{sha}"))
    parents = merge.get("parents")
    if (not _sha(merge.get("sha")) or not isinstance(parents, list)
            or not all(isinstance(parent, dict) and _sha(parent.get("sha")) for parent in parents)):
        raise QueryError("GitHub 합성 Merge Commit 응답 오류")
    if merge["sha"] != sha or [parent["sha"] for parent in parents] != [base_sha, pr["pr_head_sha"]]:
        raise TargetChanged("합성 Merge Commit이 현재 PR HEAD와 Base를 연결하지 않습니다.")


def _observe_pr(call, deadline, run, links, number, head_sha):
    if number is None:
        return {field: None for field in _PR_FIELDS}
    pr, base_sha = _read_pr(call, deadline, run, number, head_sha)
    _verify_pr_link(call, deadline, run, links, pr, base_sha)
    # PR 조회와 연결 확인 중 Run이 재실행되는 경합을 확인한다.
    current, current_links = _read_run(call, deadline, run["repo"], run["run_id"])
    _match(run, current, _RUN_FIELDS)
    if links != current_links:
        raise TargetChanged("Run의 PR 연결이 조회 중 변경되었습니다.")
    if run["status"] == "completed" and (current["status"], current["conclusion"]) != (
            run["status"], run["conclusion"]):
        raise TargetChanged("Run의 완료 결과가 조회 중 변경되었습니다.")
    confirmed, confirmed_base = _read_pr(call, deadline, current, number, pr["pr_head_sha"])
    _match(pr, confirmed, _PR_FIELDS)
    if not links and run["sha"] != pr["pr_head_sha"] and base_sha != confirmed_base:
        raise TargetChanged("합성 Merge를 확인하는 동안 PR의 Base SHA가 변경되었습니다.")
    return pr


def pin(call, deadline, *, repo, run_id, sha, attempt=None, pr=None, pr_head_sha=None):
    repo = repo.lower() if isinstance(repo, str) else repo
    sha = sha.lower() if isinstance(sha, str) else sha
    pr_head_sha = pr_head_sha.lower() if isinstance(pr_head_sha, str) else pr_head_sha
    if (not _repo(repo) or not _positive(run_id) or not _sha(sha)
            or (attempt is not None and not _positive(attempt)) or (pr is not None and not _positive(pr))
            or (pr_head_sha is not None and (pr is None or not _sha(pr_head_sha)))):
        raise ValueError("GitHub CI 대상 입력 형식 오류")
    run, links = _read_run(call, deadline, repo, run_id)
    if (run["repo"], run["run_id"], run["sha"]) != (repo, run_id, sha) or (
            attempt is not None and run["attempt"] != attempt):
        raise TargetChanged("명시한 Repository, Run ID, Run SHA 또는 Attempt가 일치하지 않습니다.")
    proof = _observe_pr(call, deadline, run, links, pr, pr_head_sha)
    return {**{key: run[key] for key in _RUN_FIELDS}, **proof}


def verify_result(target, run):
    validate_target(target)
    if not isinstance(run, dict) or run.keys() != target.keys() | {"status", "conclusion"}:
        raise ValueError("저장된 CI 성공 결과 형식 오류")
    validate_target({key: run[key] for key in _RUN_FIELDS + _PR_FIELDS})
    _match(target, run, _RUN_FIELDS + _PR_FIELDS)
    if (run["status"], run["conclusion"]) != ("completed", "success"):
        raise ValueError("저장된 CI 성공 결과에 완료 근거가 없습니다.")


def verify(call, deadline, target):
    validate_target(target)
    run, links = _read_run(call, deadline, target["repo"], target["run_id"])
    _match(target, run, _RUN_FIELDS)
    if (run["status"], run["conclusion"]) != ("completed", "success"):
        raise TargetChanged("현재 Run에서 고정 Attempt의 성공을 확인할 수 없습니다.")
    pr = _observe_pr(call, deadline, run, links, target["pr"], target["pr_head_sha"])
    _match(target, pr, _PR_FIELDS)
    return {**run, **pr}


def poll(call, check, deadline, target):
    validate_target(target)
    checked_pr = False
    result = {"exit_code": None, "scope": "specified_run_only", "attempt": target["attempt"]}
    last_error = None
    while time.monotonic() < deadline:
        check()
        delay = POLL_INTERVAL
        try:
            run, links = _read_run(call, deadline, target["repo"], target["run_id"])
            _match(target, run, _RUN_FIELDS)
            if not checked_pr or run["status"] == "completed":
                pr = _observe_pr(call, deadline, run, links, target["pr"], target["pr_head_sha"])
                _match(target, pr, _PR_FIELDS)
                checked_pr = True
            if run["status"] == "completed":
                outcome = _CONCLUSIONS.get(run["conclusion"])
                if outcome is None:
                    raise QueryError("원격 CI Conclusion에 대한 명확한 검사 결과가 없습니다.")
                return {**result, "status": outcome, "exit_code": 0 if outcome == "PASSED" else 1,
                        "run": {**run, **pr}}
            last_error = None
        except TargetChanged as error:
            return {**result, "status": "STALE", "error": str(error)}
        except QueryError as error:
            last_error = error
            if error.retry_after is None:
                break
            delay = error.retry_after
        wake = min(deadline, time.monotonic() + delay)
        while (remaining := wake - time.monotonic()) > 0:
            check()
            time.sleep(min(0.2, remaining))
    if last_error is not None:
        message = str(last_error)
        if time.monotonic() >= deadline:
            message = f"CI 감시 기한까지 조회를 완료하지 못했습니다. 마지막 오류는 {message}입니다."
        return {**result, "status": "ERROR", "error": message, "query_error": last_error.category}
    return {**result, "status": "TIMED_OUT", "error": "CI 감시 실행 제한에 도달했습니다."}
