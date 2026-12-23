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

`--sha`는 Run SHA다. `--pr-head-sha`는 `--pr`과 함께 지정하고 합성 Merge SHA와 구별한다. 생략한 Attempt는 접수 전에 고정한다. PR HEAD가 생략되면 Run과 현재 HEAD의 연관 근거가 확인되어야 한다. 감시기는 기존 gh 인증으로 저장소, Run, Attempt, Workflow 및 Event와 필요한 PR·소스·대상 연결을 확인한다. 일시 연결 오류, 5xx, 확인된 Rate limit, 개별 조회 제한은 같은 Run과 Attempt에서 전체 실행 기한까지 재시도한다. 서버 대기 지시와 개별 조회 기한을 적용하고 취소 요청을 확인한다. 조회 실패는 ERROR, 검증 대상 변경은 STALE이다. 원격 실패·취소·시간 초과는 각각 FAILED·CANCELLED·TIMED_OUT으로 표시한다. Run이 PR 이벤트에서 시작됐고 직접 연결이 생략된 경우 PR별 합성 Merge ref로 연결을 입증해야 한다. GitHub가 Run HEAD와 커밋의 관련 PR 목록만 제공한 경우 `--pr`과 `--pr-head-sha`를 생략해 해당 Run만 추적할 수 있다. Run 단독 성공은 해당 PR의 귀속이나 현재 PR HEAD를 증명하지 않는다. 현재 PR HEAD와 GitHub의 필수 Job은 PR의 Checks 탭 또는 `gh pr checks PR_NUMBER --required`로 별도 확인한다.

GitHub가 충분한 연결 근거를 제공하지 않는 경우의 PR 귀속 거절은 수용한 제한이다(R26, `ACCEPTED_LIMITATION`). SHA가 같아도 추가 귀속 근거가 필요하다.

## 접수와 상태

불변 `request.json`과 같은 파일을 Hard link로 `active/KEY.json`에 예약한다. 동일한 물리 Execution checkout의 로컬 검사는 하나만 예약된다. Git 공용 디렉터리, Checkout, Git 관리 디렉터리의 파일시스템 정체성을 예약 키로 사용한다. 실행 경로를 재사용한 경우 이전 활성 예약과도 충돌을 검사한다. CI 키는 저장소와 Run ID 및 Attempt다. 활성 요청과 실행 의미가 같으면 Job을 재사용하고 설정이 충돌하면 시작을 거절한다. 최초 알림 대상과 준비 제한은 재사용 시 유지된다.

Worker는 예약과 `worker.lock` 배타 Lease를 확보한 뒤 실행 경계를 준비한다. READY는 준비 기한 안에 검사 책임을 인수하고 그 사실을 기록한 상태다. 실제 검사 프로세스 시작은 이후에 일어난다. 조회자는 READY 전에 잠금을 시도하지 않는다. READY 이후 POSIX flock 또는 Windows LockFileEx의 비차단 공유 잠금으로 관측한다. 잠금 충돌은 Worker 활동의 근거이며 공유 조회자끼리는 충돌하지 않는다.

| 상태 | 의미 |
| --- | --- |
| STARTING | 준비 기한 내 READY 대기 |
| RUNNING | READY 및 배타 Lease 확인 |
| UNKNOWN | 준비 여부 또는 Lease 관측 불가 |
| INTERRUPTED | Worker 종료 또는 READY 이후 Lease 해제가 확인되었고 결과 파일이 없음 |
| COMPLETED | 접수 또는 완료 취소 응답에서 원래 성공을 확인함. 현재 유효성은 NOT_CHECKED |
| PASSED | 원래 성공과 현재 검증 대상 일치. 현재 유효성은 VALID |
| STALE | 확정 검증 기준 불일치 |
| ERROR | 실행, 무결성, 또는 현재 유효성 검증 오류 |

- `local`과 `ci`의 0과 `accepted: true`는 준비된 Job의 접수 또는 일치하는 기존 Job을 받았다는 뜻이다. 이미 결과가 있어도 성공 여부의 현재 재검증은 `status`와 `wait`에서 수행한다.
- `status`는 STARTING, RUNNING, 현재 PASSED에서 0을 반환한다. `wait`는 현재 PASSED에서만 0을 반환한다.
- `cancel`은 활성 Job의 취소 요청이 접수됐거나 이미 원래 성공이 기록된 Job이면 0을 반환한다. 완료 Job에는 `already_completed: true`, `cancel_requested: false`를 반환하며 기존 실패 Job의 종료 코드는 1이다.
- 그 밖의 비성공은 1, CLI 구문 오류는 2다. 원래 검사 종료 코드는 결과의 `exit_code`에서 확인한다.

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

로컬 검사와 CI의 단기 명령 모두 기존 실행 경계의 자손 정리 방식을 사용한다. macOS는 Supervisor 및 Session/Process Group, Linux는 Subreaper와 pidfd 기반 자손 추적, Windows는 Job Object를 사용한다. macOS Smoke는 활성 예약, 원래 checkout, 실행 경계 nonce, Supervisor 소유권 및 현재 Session/Group을 확인한 뒤 그룹을 상속한다. 조회자만 `ps`가 제한된 경우 READY 이후 활동 관측은 파일 잠금으로 수행한다. 소유 경계를 확인할 수 없는 Worker나 재검증 환경은 오류를 보고한다. 정리 기한까지 Worker 자손의 종료 또는 회수가 확인되지 않으면 비성공 결과를 남기고 예약을 유지한다.

### Linux 지원 환경

프로젝트 Python은 3.13이다. 감시기 전체에 필요한 upstream 커널 기능은 일반적으로 Linux 5.4부터 갖춰진다. 다음 버전은 각 API가 처음 제공된 버전이며 배포판별 지원 검증 범위를 나타내지 않는다.

| 필요한 기능 | Linux 최초 지원 | 감시기에서 사용하는 API |
| --- | --- | --- |
| PID에 대응하는 파일 디스크립터 열기 | 5.3 | `os.pidfd_open()`은 Python 3.9부터 제공한다. [Python os 문서](https://docs.python.org/3.13/library/os.html#os.pidfd_open), [Linux pidfd_open](https://man7.org/linux/man-pages/man2/pidfd_open.2.html) |
| pidfd 대상에 신호 전송 | 5.1 | `signal.pidfd_send_signal()`은 Python 3.9부터 제공한다. [Python signal 문서](https://docs.python.org/3.13/library/signal.html#signal.pidfd_send_signal), [Linux pidfd_send_signal](https://man7.org/linux/man-pages/man2/pidfd_send_signal.2.html) |
| pidfd로 입양한 자손 대기 및 회수 | 5.4 | `waitid()` 시스템 호출은 Linux 2.6.9부터 제공한다. 감시기가 사용하는 `P_PIDFD` 대상은 Linux 5.4와 Python 3.9부터 제공한다. [Python waitid 문서](https://docs.python.org/3.13/library/os.html#os.waitid), [Linux waitid](https://man7.org/linux/man-pages/man2/waitpid.2.html) |
| 고아 자손을 입양하는 Subreaper 사용 | 3.4 | `prctl`로 설정을 조회하고 변경하며 보조 조회가 잠시 변경한 설정은 끝날 때 복원한다. [Linux Subreaper 설정](https://man7.org/linux/man-pages/man2/PR_SET_CHILD_SUBREAPER.2const.html), [Linux Subreaper 조회](https://man7.org/linux/man-pages/man2/PR_GET_CHILD_SUBREAPER.2const.html) |

실제 사용 가능 여부가 지원 기준이다. 배포판 Backport로 필요한 기능이 제공될 수 있으며, 최신 커널에서도 컨테이너의 Seccomp·권한·procfs 정책으로 호출이나 조회가 실패할 수 있다. `/proc/self`와 `NSpid`는 실행 프로세스의 PID namespace를 반영해야 한다. 보조 조회는 단일 네이티브 태스크에서 실행하며, 감시기가 자신과 소유 자손의 `/proc` 식별·자식 목록을 읽고 필요한 자손에 신호를 보내고 회수할 수 있어야 한다. [Linux PID namespace](https://man7.org/linux/man-pages/man7/pid_namespaces.7.html), [Linux NSpid](https://man7.org/linux/man-pages/man5/proc_pid_status.5.html)

감시기와 브라우저 보호 프로세스는 먼저 각 스레드의 `/proc/<pid>/task/<tid>/children`을 조회한다. 살아 있는 스레드와 현재 스레드에 모두 이 파일이 없는 Linux에서는 `/proc/<pid>/status`의 `PPid`로 직접 자식 후보를 찾는다. 이 경로에서는 프로세스 목록과 부모 정보가 보여야 한다. 후보가 사라진 경우 pidfd로 종료 여부를 확인한다. 신호 전송은 기존 소유권 검사와 pidfd를 거친다. 브라우저 보호 프로세스는 Node 종료 후 커널이 `waitid`에서 자식이 없음을 확인해야 정리 증거를 남긴다.

필요한 시작 조건을 확인할 수 없으면 검사 명령을 시작하기 전에 오류가 발생한다. 실행 후 조회할 수 없는 자손은 종료된 것으로 처리하지 않으며, 정리 미확인은 비성공으로 보고한다. 해당 API와 접근을 제공하는 환경에서 실행하거나 기존 Job ID로 현재 성공을 재검증한다. 숫자 PID 기반 종료 경로와 자동 권한 상승은 제공하지 않는다.

PR #132의 앞선 `64ae223` 검증은 GitHub-hosted Ubuntu 26.04.1 러너의 `ubuntu-26.04` 이미지 `20261129.15.1`에서 CPython 3.13.18로 실제 입양·회수 및 Subreaper 복원 테스트를 통과했다. 이 결과의 범위는 해당 러너와 구성이다. [Ubuntu contracts Run 48041062019, Attempt 1](https://github.com/wonmin82/primal-zone/actions/runs/48041062019/job/147390190802)

### macOS Codex 기본 샌드박스에서 결과 확인

실행 중인 Job은 기본 샌드박스의 여러 조회자가 `status JOB_ID`와 `wait JOB_ID`로 관측할 수 있다. 종료 후 Git 또는 GitHub 보조 조회에는 자손 정리 경계가 필요하다. 보조 조회를 시작하는 환경에서 `ps`가 제한되면 원래 성공은 `original_status: PASSED`, 현재 응답은 `status: ERROR`와 `validation: UNVERIFIED`로 표시된다. `reason`에서 재검증을 막은 원인을 확인한다.

같은 Job ID를 기록해 두고, 기존 Supervisor 경계를 구성할 수 있는 macOS 터미널 또는 사용자가 승인한 실행 환경에서 같은 `status JOB_ID`나 `wait JOB_ID`를 실행한다. 별도 실행 권한이 필요한 경우 그 환경의 일반 승인 절차를 따른다. 이 조회는 저장된 결과와 현재 검증 대상만 확인하며, 검사를 재실행하거나 예약 정리를 요청할 필요가 없다.

현재 결과를 재검증할 수 없는 기본 샌드박스의 제한은 수용했다(R25, `ACCEPTED_LIMITATION`). 원래 결과는 보존하며 활동 조회는 계속 파일 잠금으로 확인한다.

## 전환과 복구

### 보조 조회 정리 실패

접수 전 검사나 성공 결과 재검증에서 자원 정리를 확인하지 못하면, 오류에 표시된 `primal-watch-query-*` 임시 실행 경계 디렉터리를 확인한다. 정리가 확인된 조회는 평소대로 임시 디렉터리를 제거한다. 완료 Job의 현재 유효성 재검증이 실패하면 `ERROR / UNVERIFIED`이고, 원래 결과와 활성 예약은 조회로 변경되지 않는다.

1. 오류에 표시된 경로, 실행 Checkout, 조회 실패 시점과 해당 Job ID가 있다면 함께 기록한다. 원래 조회를 실행한 호스트에서 `cleanup.json`에 기록된 실행 식별자, 정리 기한 소진 여부, 분리된 실행·정리 오류 분류를 확인한다. macOS에서는 남아 있는 Supervisor 실행 경계와 종료 기록도 대조한다. 진단 파일을 기록하지 못했으면 오류와 보존된 실행 경계 기록으로 확인 가능한 범위만 판단한다.
2. 직접 자식의 `popen_returncode`는 Popen이 보관한 반환 코드이며 그 값만으로 독립적인 회수 증거가 되지 않는다. Linux에서 추적한 자손의 PID·시작 정보는 Handle을 해제하기 전에 감시기가 확보한 과거 관측이다. `remaining_processes: UNVERIFIED`인 경우 조회 종료와 추적 Handle 해제만으로 정리 완료를 판단할 수 없다. 기록된 PID는 재사용될 수 있으므로 현재 실행 경계, 시작 정체성 및 실제 소유 관계를 독립적으로 대조한다.
3. 기록에 있는 PID만으로 신호를 보내면 다른 프로세스를 종료할 수 있다. 실제 소유나 정리를 확인할 수 없으면 임시 기록을 보존하고 운영 담당자가 원래 환경에서 확인하도록 한다. 정리가 확인된 뒤 필요한 경우 같은 Job ID를 다시 조회한다. 보조 조회의 정리 실패는 검사 자동 재실행이나 활성 예약 삭제를 유발하지 않는다.

### 감시기 전환과 롤백

전환 작업은 감시기를 시작하는 Launcher를 모두 중지하고, 관련 Worktree에서 예약을 추가·변경하는 작업도 일시 중단한 뒤 진행한다. `git worktree list --porcelain`에서 Primary checkout과 각 Linked worktree의 경로를 확인한다. 이동했거나 접근할 수 없는 등록 Worktree는 먼저 원래 위치와 Job 기록을 확인한다.

1. 각 Checkout의 `work/codex-watch/`에서 구버전 `.active-KEY.json` 파일을 한 건씩 읽어 `job_id`를 확인한다. 같은 Checkout의 `work/codex-watch/JOB_ID/`에서 `request.json`, `result.json`, `output.log`, 알림 및 실행 경계 기록을 대조한다. 공용 저장소의 `active/KEY.json`은 해당 Job `request.json`의 Hard link다. 경로 문자열이나 파일명만으로 소유를 판단하지 않는다.
2. 원래 감시기와 원래 실행 환경에서 Worker의 완료 또는 승인된 취소와 검사·알림 자원의 정리를 확인한다. `ERROR`, 결과 누락 또는 Lease 해제만으로는 정리 완료를 판단할 수 없다. 기록에 나오는 PID는 시작 정체성과 소유 실행 그룹이나 Job Object를 함께 대조하고, 원래 Worker와 생성한 자손이 종료됐는지 확인한다.
3. 원래 요청과 활성 등록이 여전히 같은 Job을 가리키며 관련 Launcher·Worker가 해당 등록을 변경하지 않는지 다시 확인한다. 정리 근거를 확보한 개별 등록 하나의 사본을 안전한 보관 위치에 저장한 뒤 확인한 그 등록만 제거한다. Job 요청, 결과 및 로그는 보관한다. 정리를 확인할 수 없는 등록은 유지하고 추가 실행을 보류한다.
4. 관련 Worktree의 감시기를 같은 버전으로 맞춘 뒤 원래 실행 Checkout에서 필요한 Job 하나를 접수한다. 반환된 Job ID와 READY를 확인하고 Primary checkout에서 동일 ID를 `status` 또는 `wait`로 확인한다. 구버전 결과는 과거 이력으로 보존한다.

이전 경로 기반 키로 작성한 불변 요청도 원래 Job ID로 조회할 수 있다. 활성 등록과 정리 여부를 먼저 확인한 뒤 새 감시기로 통일한다.

롤백할 때도 먼저 모든 관련 Launcher를 중지하고 공용 `active/`에 남은 Job을 같은 절차로 확인한다. 신규 Worker, 검사 및 알림 자원이 모두 정리된 뒤 기록을 보관하고 관련 Worktree의 버전을 함께 되돌린다. 혼합 버전의 감시기는 서로 다른 예약을 모두 인식할 수 없으므로 버전을 맞춘 뒤 접수를 재개한다.

## 검증

```bash
uv run python -m unittest discover -s scripts/tests -p 'test_codex_w*.py'
uv run python -m unittest discover -s scripts/tests -p test_smoke_ownership.py
uv run python scripts/dev.py check
git diff --check
```

### Windows Native 추후 검증

PR #132의 Windows Native 실행은 `NOT RUN`이며 실제 Windows 동작은 `UNVERIFIED`다. 사용자 결정에 따라 이번 PR의 병합 차단 조건에서 제외했으며, 추후 Windows Native에서 확인한다. 과거 Issue #76의 실행 결과는 아래 별도 기록에서 확인한다.

| 영역 | 추후 검증 항목 |
| --- | --- |
| Lease·동시 조회 | `LockFileEx`와 `UnlockFileEx`의 배타·공유 잠금, 복수 공유 조회와 배타 Worker 충돌 |
| Handle | 비상속, 오류 분류, 종료 후 잠금 해제 |
| 예약 | Hard link 및 물리적 Checkout 정체성 |
| 파일 접근 | `CreateFileW` 및 `NtCreateFile` 기반 안전한 접근 |
| Fingerprint | Junction, Reparse Point 및 Checkout 외부 파일 보호 |
| 실행 경계 | Windows Job Object 할당 전 보조 명령 Gate |
| 정리 | Timeout·Cancel과 소유 자손의 종료·회수 |

프로젝트 Python으로 저장소 루트에서 다음을 실행한다.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s scripts/tests -p 'test_codex_w*.py'
.\.venv\Scripts\python.exe -m unittest discover -s scripts/tests -p test_smoke_ownership.py
.\.venv\Scripts\python.exe scripts/dev.py check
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
