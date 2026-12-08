# Codex 비동기 검사 감시기

감시기는 `scripts/dev.py`의 로컬 검사와 고정 GitHub Actions Run 감시를 독립 Python Worker에서 실행한다. 저장소 루트에서 프로젝트 Python으로 호출한다. Windows에서는 `.\.venv\Scripts\python.exe`로 `uv run python`을 대체할 수 있다.

## 실행

```bash
uv run python scripts/codex_wait.py local tests.test_targets --parallel 1
uv run python scripts/codex_wait.py local --command smoke --thread THREAD_ID
uv run python scripts/codex_wait.py local --command smoke-full
uv run python scripts/codex_wait.py ci --repo wonmin82/primal-zone --run-id RUN_ID --sha RUN_SHA --attempt 1 --pr PR_NUMBER --pr-head-sha PR_HEAD_SHA
uv run python scripts/codex_wait.py wait JOB_ID
uv run python scripts/codex_wait.py status JOB_ID
uv run python scripts/codex_wait.py cancel JOB_ID
```

로컬 기본 명령은 `test`이며 label, `--parallel`, `--reverse`는 테스트에만 적용된다. `--release`는 CI 감시 제한을 90분으로 설정한다. 취소는 소유권이 확인된 Job에 협력적 요청을 남긴다. 원격 Run은 그대로 실행된다.

`--sha`는 Run SHA다. `--pr-head-sha`는 `--pr`과 함께 지정하고 합성 Merge SHA와 구별한다. 생략한 Attempt는 접수 전에 고정한다. PR HEAD가 생략되면 Run과 현재 HEAD의 연관 근거가 확인되어야 한다. 감시기는 기존 gh 인증으로 저장소, Run, Attempt, Workflow 및 Event와 필요한 PR·소스·대상 연결을 확인한다. 일시 연결 오류, 5xx, 확인된 Rate limit, 개별 조회 제한은 남은 시간 안에서 재시도한다. 조회 실패는 ERROR, 검증 대상 변경은 STALE이다. 원격 실패·취소·시간 초과는 각각 FAILED·CANCELLED·TIMED_OUT으로 표시한다. Run이 PR 이벤트에서 시작됐고 직접 연결이 생략된 경우 PR별 합성 Merge ref로 연결을 입증해야 한다. GitHub가 Run HEAD와 커밋의 관련 PR 목록만 제공한 경우 `--pr`을 생략해 해당 Run만 추적할 수 있다. Run 성공의 범위는 지정한 Run 하나다. PR 필수 검사는 별도 확인한다.

## 접수와 상태

불변 `request.json`과 같은 파일을 Hard link로 `active/KEY.json`에 예약한다. 동일 Execution checkout의 로컬 검사는 하나만 예약된다. CI 키는 저장소와 Run ID 및 Attempt다. 활성 요청과 실행 의미가 같으면 Job을 재사용하고 설정이 충돌하면 시작을 거절한다. 최초 알림 대상과 준비 제한은 재사용 시 유지된다.

Worker는 예약과 `worker.lock` 배타 Lease를 확보한 뒤 실행 경계를 준비한다. READY는 준비 기한 안에 검사 책임을 인수하고 그 사실을 기록한 상태다. 실제 검사 프로세스 시작은 이후에 일어난다. 조회자는 READY 전에 잠금을 시도하지 않는다. READY 이후 POSIX flock 또는 Windows LockFileEx의 비차단 공유 잠금으로 관측한다. 잠금 충돌은 Worker 활동의 근거이며 공유 조회자끼리는 충돌하지 않는다.

| 상태 | 의미 |
| --- | --- |
| STARTING | 준비 기한 내 READY 대기 |
| RUNNING | READY 및 배타 Lease 확인 |
| UNKNOWN | 준비 여부 또는 Lease 관측 불가 |
| INTERRUPTED | Worker 종료 또는 READY 이후 Lease 해제가 확인되었고 결과 파일이 없음 |
| PASSED | 원래 성공과 현재 검증 대상 일치 |
| STALE | 확정 검증 기준 불일치 |
| ERROR | 실행, 무결성, 또는 현재 유효성 검증 오류 |

`status`는 STARTING, RUNNING, 현재 PASSED에서 0을 반환한다. `local`과 `ci`의 0은 접수 또는 유효한 기존 Job 재사용을 뜻한다. `wait`는 현재 PASSED에서만 0을 반환한다. `cancel`은 취소 요청 접수 또는 이미 성공한 Job에서 0을 반환한다. 그 밖의 비성공은 1, CLI 구문 오류는 2다. 원래 검사 종료 코드는 결과의 `exit_code`에서 확인한다.

같은 턴에서 결과까지 필요하면 Job ID를 기록하고 `wait JOB_ID`를 사용한다. STARTING, RUNNING, UNKNOWN은 같은 Job에서 기다린다. 대기 만료는 `wait_expired: true`로 표시된다. Launcher 준비 대기와 조회 대기 만료 뒤에도 같은 Job ID로 결과를 확인할 수 있다.

## 저장, 유효성, 알림

공용 저장 위치는 Primary checkout의 `work/codex-watch/`다. 같은 Git 저장소의 Linked worktree에서도 동일 Job을 조회한다. 로컬 실행과 현재 유효성은 요청에 고정한 원래 Execution checkout을 사용한다. 이동·삭제·경로 재사용은 자동 연결되지 않는다. 표준 checkout과 검증할 수 있는 Linked worktree, Hard link와 잠금을 지원하는 파일시스템을 사용한다.

`request.json`은 schema와 실행 대상을, `state.json`은 READY를 보존한다. `result.json`은 원래 결과, `output.log`는 실행 출력, `notification.json`은 요청한 알림 결과와 정리 여부를 보존한다. 조회는 최종 결과를 우선한다. `original_status`, `validation`, `reservation`과 `notification`은 각각 원래 결과, 현재 유효성, 활성 예약, 알림의 관측값이다. 현재 조회로 원래 결과가 변경되지 않는다.

성공은 현재 Git·GitHub 기준으로 재검증한다. 지문은 원래 Checkout의 HEAD, 선택된 소스·설정의 내용·유형과 실행 권한을 검증한다. 비밀 설정, 플레이 DB, 가상환경, 로그, 생성 정적 파일은 제외한다. 링크 대상 내용 및 특수 파일은 읽지 않는다. 실행 중 변경 후 복원되는 모든 상황의 탐지는 보장하지 않는다. STALE이면 AGENTS.md에 따라 이후 변경 영향을 평가하고 과거 검증의 시점과 기준을 명시한다.

Worker는 검사 자원 정리 후 결과를 확정한다. 이후 최초 요청의 `--thread`에 한해 Codex Queue를 시도한다. Queue의 ACCEPTED_UNCONFIRMED는 명령 수락을 뜻하며 실제 세션 재개는 UNVERIFIED다. 일반 알림 실패와 미지원은 별도로 기록한다. 알림 자원 정리가 미확인이면 검사 성공 결과가 있어도 활성 예약을 유지한다.

## 시간 및 프로세스 경계

| 대상 | 기본 제한 |
| --- | --- |
| test / smoke / smoke-full | 30 / 15 / 45분 |
| CI / Release | 45 / 90분 |
| 준비 / 개별 wait | 5 / 45초 |
| CI 조회 간격 / 개별 GitHub 조회 | 15 / 최대 10초 |
| Fingerprint / 접수 전 전체 / status 재검증 | 최대 10 / 30 / 30초 |
| 실행 또는 조회 정리 / 알림 정리 | 각각 총 15초 |
| 알림 지원 조회 / Queue 호출 | 5 / 10초 |

준비와 실행 제한은 READY 책임 인수 시점으로 구분한다. `wait` 제한에는 현재 유효성 재검증이 포함된다. 하위 명령은 상위 남은 시간과 자체 제한을 적용하며 이미 시작한 소유 자원의 정리에 별도 예산을 사용한다. OS 스케줄링, 파일시스템 정체, 프로세스 생성이 지연되면 실제 반환 시간이 달라질 수 있다.

로컬 검사와 CI의 단기 명령 모두 기존 실행 경계의 자손 정리 방식을 사용한다. macOS는 Supervisor 및 Session/Process Group, Linux는 Subreaper와 자손 추적, Windows는 Job Object를 사용한다. macOS Smoke는 활성 예약, 원래 checkout, 실행 경계 nonce, Supervisor 소유권 및 현재 Session/Group을 확인한 뒤 그룹을 상속한다. 조회자만 `ps`가 제한된 경우 READY 이후 활동 관측은 파일 잠금으로 수행한다. 소유 경계를 확인할 수 없는 Worker나 재검증 환경은 오류를 보고한다.

## 전환과 복구

전환 전 관련 Worktree 전체의 구버전 `.active-KEY.json`을 확인하고 해당 Job의 완료 또는 안전한 취소와 검사·알림 자원 정리를 확인한다. 기존 기록을 보존한 뒤 버전을 통일한다. 구버전 활성 등록 또는 정리를 확인할 수 없는 등록이 남아 있으면 신규 접수가 거절된다. 구버전 결과는 과거 이력으로 보존한다. 전환 후 구버전은 실행하지 않는다. 혼합 버전의 동시 실행은 서로의 예약을 완전히 인식하지 못한다.

강제 종료, 손상, 불명확한 예약 생성 또는 정리 미확인 상태에서 자동 재실행과 자동 예약 제거는 수행하지 않는다. 운영자는 해당 요청·로그·결과와 소유 자원의 종료를 확인하고 관련 실행이나 예약 변경과의 경합을 중단한 뒤 해당 예약 하나만 보존·정리한다. 롤백 전에도 신규 Worker 종료와 소유 자원 정리를 확인하고 기록을 보존한다.

## 검증

```bash
uv run python -m unittest discover -s scripts/tests -p 'test_codex_w*.py'
uv run python scripts/dev.py check
git diff --check
```

플랫폼별 Native 검증, 실제 샌드박스 및 CI 근거는 #131의 검증 기록을 확인한다. Mock은 Windows Native LockFileEx, Linux Subreaper 및 macOS 실제 Smoke 검증과 구별한다.

## 과거 Issue #76 검증 기록

구현 착수 환경은 Windows Native/Python3.13.15, gh2.97.0, codex-cli0.164.0이다. 이 gh는 `run view --json`의 `attempt`와 `run watch --exit-status`를 제공하며 실제 Codex 도움말은 `queue --thread --message`를 제공했다. 설치 버전의 구문 확인과 실제 알림 전달은 다른 검사다. Linux 실행 환경은 WSL 서비스 불가, macOS 실행 환경도 없어 실환경 검증은 NOT RUN이다. 이 한계를 Mock 통과나 기존 Ubuntu 게임 CI 성공으로 대체하지 않는다.

최초 형상 `05b888a`의 Windows 자동 검증은 T01~T06 전체6개 PASS, unittest 측정12.331초(명령 전체13.070초)였다. 독립 CLI 부모 종료 후 Worker 완료, 실제 소유 자식 Timeout/Cancel 정리와 타 프로세스 보호, Junction 경계 및 복구 실패를 포함했다. 10초 목표는 초과했으며 감사 전 형상의 더 짧은 실행시간으로 대체하지 않는다. 당시 `scripts/dev.py check`도 통과했다. 이 결과는 이번 A안·READY 보완의 새 실행 결과와 구분한다.

최초 형상 `05b888a`에 대한 당시 독립 Auditor는 동결 코드·실제 Assertion·원로그를 대조하여 A — Ready for Review, 잔여 P0/P1/P2 0건으로 판정했다. 이후 해당 코드로 기존 완료 [Run40093727301](https://github.com/wonmin82/primal-zone/actions/runs/40093727301), Attempt1, SHA `f9b6f474ffac477125da168c56d65efc9ff6cddb`, PR75 HEAD를 읽기 전용 확인했다. Worker의 실제 READY 후 PASSED/종료 코드0/3.164초와 소유 자손 정리를 확인했으며 새로운 CI Run은 생성하지 않았다. 실제 Queue 명령은 종료 코드0·ACCEPTED_UNCONFIRMED, 알림 자손 정리 확인으로 기록됐다. 실제 세션 재개는 UNVERIFIED이며, 완료 결과는 `status`로 복구 확인했다. 이 과거 Run과 감사는 A안 보완의 최신 코드 검증을 대신하지 않는다.

### A안·READY·CI 연결 보완의 로컬 결과

Windows Native에서 기존 T01~T06 여섯 테스트군 전체가 PASS, 23.711초였다. 이후 정리 미확인 시 활성 등록을 보존하는 마지막 변경은 T06(1개 PASS, 8.698초)과 T02/T03(2개 PASS, 4.280초)만 재검증했다. 나머지 군은 해당 변경의 정상 정리 경로가 같아 기존 성공을 재사용했다. Smoke ownership 단위 테스트 5개는 0.051초에 PASS했고 `scripts/dev.py check`, `git diff --check`도 통과했다. 초기 Fixture 실패와 보완 원로그는 ignored `work/issue76/supplement-*`에 보존한다. 10초 목표를 맞추려고 중요한 안정성 검증을 제거하지 않았다.

Windows에서 macOS의 Supervisor 소유권·Session/PGID·marker·Smoke 상속/개별 종료·세션 이탈·정리 실패·CI/Queue 차단 제거는 Mock으로 확인했다. T01의 POSIX Supervisor 커널 하위 사례는 Windows에서 실행하지 않았으며 여섯 테스트군 자체를 SKIP하지 않았다. 같은 명령을 실행하는 Ubuntu `contracts` Step에서 이 조건부 자동 사례도 수행하도록 연결했다. 별도 Linux/macOS 수동 실환경 검증과 실제 게임 서버·로컬 Smoke/E2E 실행은 이번 보완에서 수행하지 않았다. 최신 Source HEAD CI의 실제 결과와 감사 판정은 PR Validation에 기록한다.

독립 감사에서 marker와 환경변수의 nonce가 양쪽 모두 누락되거나 비어 있을 때 비교가 통과하는 P2를 발견했다. T04의 수정 전 실행으로 3개 실패를 재현(6.409초)한 뒤 각각 문자열·32자리 소문자 hex인지 양성 검증하고 일치 여부를 확인하도록 수정했다. 누락·빈 값·잘못된 형식·한쪽 누락·불일치 거절을 추가한 T04 재검증은 PASS(6.322초)였다. 나머지 계약과 여섯 테스트군 구성은 유지했다.

보완 회차의 독립 Auditor는 실제 동결 Diff·Assertion·원로그를 확인하고 위 P2 해결 후 A — Ready for Review, 잔여 P0/P1/P2 0건으로 판정했다. 별도 Linux/macOS 실환경 검증이나 최신 PR CI를 수행한 판정으로 확대하지 않으며, PR 최신 Source의 자동 CI 결과는 별도로 확인한다.

첫 보완 Source `8ea3d6b`의 [Run40144967343](https://github.com/wonmin82/primal-zone/actions/runs/40144967343)에서는 새 `contracts` Step이 실패했다. Git 자동 maintenance가 임시 template의 `.git/objects/maintenance.lock`을 제거하는 동안 복사해 T01 setUp에서 ENOENT가 발생했고 다른 다섯 군은 통과했다. T01 본문과 그 POSIX 하위 사례는 이 실패 실행에서 검증되지 않았다. 테스트 전용 template 저장소에만 commit 전 `maintenance.auto=false`, `gc.auto=0`을 설정하고 복사 후에도 그 설정을 검증하도록 고쳤다. Windows T01 재검증은 PASS(4.692초)였으며 lock 파일 무시·재시도·Sleep·사용자 글로벌 Git 설정 변경은 하지 않았다. 실패 원로그를 보존하고 다음 Source의 자동 CI를 별도 근거로 확인한다.

프로세스 API 근거는 [Python3.13 subprocess](https://docs.python.org/3.13/library/subprocess.html), [Python3.13 os](https://docs.python.org/3.13/library/os.html), [Windows Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)를 따른다. Session/Process Group과 Job Object의 정리 결과를 프로세스 생성 성공만으로 추정하지 않고 소유 경계와 회귀로 확인한다.
