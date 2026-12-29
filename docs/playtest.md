# 테스트와 검증

## Issue #66 PR D — M06 검증 범위

M06은 전역 `봐`·`말`·`도움`과 `pz_dialogue`를 유지하면서 객체 상세·Contextual Help·웹 Typed Action을 현재 Compiled Index와 Binding에 맞춘다. 기능별 운영 경로와 G01~G06의 판정은 [Action 전환표](action-migration.md#pr-d--m06-최종-통합과-운영-경로)에 기록한다. 아래 과거 Issue/Phase 검증은 당시 기준을 보존하며 PR D에서 새로 실행한 결과로 합산하지 않는다.

직접 영향 검사에는 현재 Provider 변화·숨김·중복 UI/Help·Corpse ALL의 B-1 결번, 실제 Command와 Typed Web 효과 1회/거절 0회, 개인 임무 진행 비공개·다른 Session 토큰 거절·Prompt 중 대화 거절을 포함한다. 개인 진행 누출과 Session/Prompt 우회는 수정 전 공개 경로의 실패를 확인한 뒤 같은 회귀로 재검증한다. 최종 명령·건수·기준 SHA·Quick Smoke·Chromium·필수 CI 결과는 실제 실행 후 PR Validation과 전환표에 기록한다. 미실행 검사를 PASS로 간주하지 않는다.

운영 DB Migration/Seed/복원과 Full Smoke는 실행하지 않는다. Issue #67의 38개 종합 회귀·Windows 실제 한글 IME는 Phase 3, 실제 모바일·PostgreSQL·다중 서버는 별도 미검증 범위다. PR D의 기술 검증 성공도 사용자 승인 병합과 정확한 main CI를 요구하는 G06을 대신하지 않는다.

## Issue #59 Favicon 및 브라우저 오류 검증

웹 클라이언트는 Django `{% static %}`으로 `/static/website/images/favicon.ico`를 명시한다. ICO는 16×16과 32×32 이미지를 포함한다. 기존 #50의 favicon 404 허용 및 실행 결과는 당시 이력으로 보존하며, 현재 검증에서는 favicon을 포함한 HTTP 400 이상 응답, 요청 전송 실패, Console error와 JavaScript 오류를 모두 실패로 처리한다. 오류 원문·URL·인증정보는 Artifact에 보존하지 않는다.

`npm run test:contracts`로 오류 분류와 원문 비수집 경계를 확인하고 `npm run test:browser`로 기존 격리 SQLite·Fixture·정적 수집 환경에서 검증한다. TEST-50A-01은 새 Chromium Context에서 최종 DOM의 favicon 참조를 확인하고, 같은 경로에 고정 검증 query `?favicon-check=1`을 붙여 자동 favicon 요청의 캐시와 구분한다. 이 URL을 `Image`로 로드하여 실제 HTTP 200, ICO 헤더의 두 크기와 이미지 decode를 확인한다. 응답을 가로채거나 대체하지 않으며 Headless Chromium의 자동 favicon 요청을 완료 조건으로 삼지 않는다. 이번 실행 결과와 최신 PR HEAD의 CI는 Issue #59 PR Validation에 기록한다.

## Issue #50 Phase 50-A

2026-10-12, 최신 main `7afc09d064ea0e45dc68f77ab7ede6c5e7237202`에서 `codex/issue-50-integration-validation`로 시작했다. v1.2 DESIGN FREEZE 및 선행 #46~49/#54의 실제 PR HEAD·Merge·CI를 감사했다. 아래 최초 구현·실패·병합 전 이력은 삭제하지 않는다. 이번 범위는 50-A 기반이며 50-B~F와 최종 RELEASE를 완료했다고 표현하지 않는다.

### PR #57 P2 리뷰 보완

2026-10-12, 리뷰 HEAD `7ddf8d5de5d2437de14d06f91a4cc38c5e1fda22`, 최신 base `7afc09d` 및 OPEN/Ready PR #57을 재조회했다. 기존 구현·실패 기록과 Issue #50 v1.2 D01~D28/P-01/P-02는 보존한다. 아래 검사는 해당 HEAD + 코드 커밋 `b0fd1b2a4fe776d6d173793854eddc54ac352f42`에 대응하는 수정 diff이며 커밋 후 새 실행으로 표현하지 않는다.

| 실제 실행 | 결과 |
| --- | --- |
| `uv run python -m unittest discover -s scripts/tests -p test_browser_runner.py` | 12 PASS·종료 0, 0.544초. Popen/정상·비정상/stop·unlink 오류/Timeout·취소/엄격한 export·자동 context 폐기를 포함한다. |
| `npm run test:contracts` | 기존 16 + 신규 10 = 26 PASS·종료 0, 0.229초. 입력·URL·보고서 비수집 및 소유 세션·정리 오류 회귀다. |
| `uv run python scripts/dev.py test world.test_smoke tests.test_smoke_infrastructure --parallel 2` | 기존 18 PASS·종료 0, 12.533초 / runner 23.506초. |
| `npm run test:browser` 3회 연속 | 매회 기존 6 + 신규 3 = 9 PASS. E2E 62.703/62.624/62.652초, 준비·종료 포함 106.081/106.446/106.320초. 실제 소유 ID 해제·A 종료/B 유지·Desktop 후 Narrow·재접속을 Assert한다. |
| 최종 정상 `npm run test:browser` | 9 PASS·종료 0, E2E 62.735초 / 전체 105.839초. 이후 보안 경계/보고서 정리 판정을 추가로 확인했다. |
| `PRIMAL_BROWSER_FAILURE_PROBE=1`의 별도 `npm run test:browser` | 실제 TEST-P2-02-D Assertion 1개 예상 FAIL·종료 1. E2E 8.943초 / 전체 50.316초. 실패 JSON 상태를 유지하며 Context/Puppet·인증 파일·소유 프로세스 정리와 비공개 입력 비수집·자동 context 부재를 별도 확인했다. |
| `uv run python scripts/dev.py check`, 변경 JS/설정 `node --check`, `git diff --check` | PASS. |

P2-01은 프로세스 생성 이전부터 인증 파일의 finally를 적용하고 stop·unlink를 독립적으로 실행한다. P2-02는 입력 원문·인증 프레임·자유 오류 대신 안전한 메타데이터만 저장하며 Playwright 자체 DOM snapshot도 중지하고 자동 오류 context를 폐기한다. P2-03은 실제 인증 전후 ID 차이만 추적하고 Context 종료 뒤 읽기 전용 DB Probe로 소유 Puppet 해제를 확인한다. 다른 세션을 종료하거나 공통 helper에서 캐릭터 전체 0을 강요하지 않는다.

수정 과정의 실패는 다음과 같다.

- `run-8mljvy1u`: 9 FAIL·종료 1, 전체 278.124초. Context 종료 뒤 Playwright WebSocket close 이벤트가 전달되지 않아 10초 대기가 실패했다. 실제 DB에는 Puppet이 남지 않았다. 브라우저 채널 종료는 닫힌 Page도 인정하되 실제 서버 해제는 별도 Probe로 계속 확인하도록 보정했다.
- `run-7kwsxcfv`: 6 FAIL/3 PASS·종료 1, 전체 107.575초. URL 허용 경로가 기존 static favicon 404를 일반 오류로 오분류했다. 원래 suffix/404 조건을 복원하고 비수집 메타데이터 및 분류 회귀를 유지했다.
- 첫 정상 증거의 마스킹 PNG는 Playwright가 붙인 digest 파일명 때문에 업로드에서 빠졌다. 임의 파일·외부 경로를 계속 거절하면서 승인 PNG의 digest 형식만 허용했고 단위 검사와 실제 마스킹 이미지 검사를 추가했다.
- `run-jq8jxz0j`: 음성 옵션의 정규식이 전체 제목의 파일명 prefix와 맞지 않아 0개 실행/전역 오류·종료 1, 50.636초였다. Assertion 음성 검사 성공으로 인정하지 않고 선택 패턴을 수정했다.
- `run-381hl7qw`: 실제 Assertion 1개 FAIL·종료 1, E2E 10.199초/전체 52.779초. 원문이 업로드되지 않음은 확인했으나 로컬 자동 오류 context에 합성 메시지가 포함되는 경로를 발견했다. snapshot 중지와 Reporter/Python 폐기를 추가한 후 `run-92kr783d`에서 실제 음성 검사와 원문 비수집을 다시 확인했다.

모든 실제 실행의 플레이 DB hash/mtime/size 불변, 소유 Portal/Server 종료, 인증 파일 부재를 확인했다. 정상 실행은 격리 DB를 제거하며 실패 시 로컬 원본 로그/DB를 보존한다. 이 로컬 원본은 업로드하지 않는다. 최종 정상 증거의 JSON/HTML/로그와 두 마스킹 PNG, 실제 음성 검사 증거의 7개 텍스트를 검사했다. Trace/영상/임의 실패 화면은 수집하지 않는다.

전체 로컬 Python suite는 게임·공통 Harness가 변경되지 않아 반복하지 않았으며 최신 원격 `test`의 전체 회귀와 구분한다. 정확한 최종 Push HEAD의 Quick/Smoke와 원격 네 Job은 커밋 후 별도 실행하여 PR/Issue에 SHA·URL로 확정한다. RF-01~20과 실제 경로는 [리뷰 추적](issue50-integration-matrix.md#pr-57-리뷰-보완)에 연결한다. PR·Issue OPEN, Source 유지, Merge/Close 미수행이며 50-B~F·IME/장기 운영 범위는 기존 기록과 같다.

### 실제 실행과 결과

Windows 10, Python 3.13.15, uv 0.12.13, Node 24.19.0, npm 11.17.0, Playwright 1.64.0 / Chromium 156.0.8078.4 (revision 1248). 성공 실행은 착수 HEAD + 미커밋 코드 기준이며 이후 `f63a12756346aae5dc841b208bacc3113267436d`와 코드가 동일하다. 이후 문서만 바뀌므로 같은 검사를 반복하지 않는다. 최종 Push HEAD Quick/Smoke와 원격 CI는 실제 실행 후 PR Validation 및 Issue #50 진행 구역에 별도 SHA·URL로 확정한다.

| 실제 명령 | 결과·시간 |
| --- | --- |
| `npm ci` | Lockfile 설치 성공, 취약점 0 |
| `npx playwright install --no-shell chromium` | 성공, 실제 Chromium 설치. 첫 CDN 인증서 오류는 아래 기록 |
| `npm run test:browser` | TEST-50A-01~06 6개 PASS, 0 skip/flaky, Playwright 41.921초 / 전체 89.154초 |
| `npm run test:contracts` | 기존 Node DOM/프로토콜 16개 PASS, 0.486초 |
| `uv run python -m unittest discover -s scripts/tests -p test_browser_runner.py` | 신규 격리·비밀 제거 3개 PASS, 최종 0.173초 |
| `uv run python scripts/dev.py test world.test_smoke tests.test_smoke_infrastructure --parallel 2` | 기존 18개 PASS, 테스트 12.545초 / runner 27.741초 |
| `uv run python scripts/dev.py check` | PASS, 종료 0 |
| `node --check playwright.config.cjs` 및 `scripts/browser/fixtures.cjs`, `scripts/browser/phase50a.spec.cjs` | 모두 PASS, 종료 0 |
| `git diff --check` | PASS |

실제 UI 로그인·Enter 점수 1회·서버 sheet/Prompt·독립 두 Account/Context/WS·공개 메시지 각 1회·HTML 안전성·Puppet 1→0→1 재접속·두 Viewport 구조/입력을 검사했다. [각 테스트 시간과 Gate 추적](issue50-integration-matrix.md), [실행 구조·Artifact 보안](issue50-browser-validation.md), [성능 기록](issue50-test-performance.md)을 연결한다.

`work/browser-e2e/run-8m2ki8dx`의 JSON·로그·Desktop 1366×768 / Narrow 390×844 PNG를 확인했다. 최초 PNG는 리뷰 증거이며 승인 Visual Baseline이 아니다. 총 실행 시간은 DB/Fixture/정적 파일 준비 및 종료를 포함한다. 성공 후 소유 Portal/Server가 종료되고 격리 DB 디렉터리가 제거됐다. 실제 플레이 DB hash/mtime/size는 실행 전후 같았다. 업로드 대상에는 DB/인증 파일/secret 설정/Trace/영상이 없다.

### 개발 중 실패와 수정 이력

- Chromium 설치의 첫 CDN에서 `SELF_SIGNED_CERT_IN_CHAIN`이 발생했다. 공식 대체 CDN의 Chromium/FFmpeg/Winldd와 `--no-shell` 설치로 성공했으며 TLS 검증을 끄지 않았다.
- 첫 실제 브라우저 실행은 Playwright Worker에 전달한 stdin이 비어 인증 Fixture JSON 읽기에 실패했다(1개 실패/5개 미실행). 비공개 임시 파일로 전달하고 Node 종료 후 삭제하도록 고쳤다.
- 다음 실행은 실제 인증 성공 후 WS URL의 브라우저 정규화(`/`) 때문에 6개 실패했다. URL을 같은 방식으로 정규화해 비교하며 실제 WS 확인은 유지했다.
- 다음 실행은 기존 `/favicon.ico` 404만 Console 오류 검사에 걸렸다(6개 실패). 이 비차단 리소스 경고는 원 URL과 내용을 증거에 보존하고 다른 Console/JS 오류는 계속 실패로 처리한다. 리소스 누락의 정리는 50-E에서 평가하며 게임 코드에 섞지 않는다.
- 다음 실행은 5개 성공/1개 실패였다. Narrow CSS가 원래 숨기는 탐사 수첩 버튼을 검사했고, 닫힌 Page에서 실패 스크린샷을 만들려다 부수 오류가 발생했다. 실제 공유 실행/전투 버튼과 모든 노출 버튼의 접근 가능한 이름을 검사하고 실패 증거 수집은 닫힌 Page를 구분한다. 기존 CSS와 수용 조건은 바꾸지 않았다.
- 격리 SQLite Probe 단위 검사 첫 실행은 연결 context가 DB 연결 자체를 닫지 않아 Windows 임시 파일 정리가 실패했다. `closing()`으로 연결 종료를 보장한 후 3개 성공했다.

### CI 및 미실행 범위

기존 `test`/`smoke`는 그대로 유지한다. 새 `browser-e2e`는 실제 Chromium/production 타이머 Harness·3개 격리 검사를 실행하고, `contracts`는 실제 기존 Node 16개를 실행한다. 공식 Actions SHA를 고정했다. 저장소 Actions 허용목록은 사용자 승인 후 기존 checkout/setup-uv에 setup-node/upload-artifact 두 항목만 추가했다. 브랜치 보호를 변경하지 않았다. 성공 증거 14일/실패 30일이며 cleanup·비밀 제거를 완료한 디렉터리만 업로드한다.

로컬 전체 Python 회귀는 게임·공통 Harness 코드가 동일해 반복하지 않았다. 최종 원격 `test`가 기존 전체 회귀를 실행한다. 50-B 전수 계약, 50-C E2E-01~14, 50-D 실제 60초/600초·정상 서버 재시작, 50-E 기능 결함 Closeout, 50-F RELEASE/Issue 종료는 NOT RUN이다. OS 한글 IME는 기존 사용자 수동 성공 PRIOR VERIFIED이며 신규 PASS 합산·재검증 대상이 아니다. PR 제출 후 Merge·브랜치 삭제·Issue Close는 수행하지 않는다.

## Issue #49 문과 열쇠 검증

### PR #56 D13 장애 격리 P1 보완

아래는 최초 구현 기록 이후의 리뷰 수정이다. 기준 PR HEAD는 `c90866cdef44035543c04e780b193d2801c83d9b`, base는 `bd18e6ff4e9f1d2e345015eba805353be0e1cae1`이다. 실제 운영 장애 발생 건수가 아닌 격리 DB의 재현이며 기존 실패·검증 기록은 보존한다.

수정 전 `uv run python scripts/dev.py test tests.test_doors.DoorTest.test_p1_01_installed_typeclass_damage_is_local_after_bootstrap --parallel 1`은 **1개 ERROR·종료 1, 5.021초**였다. 정상 설치된 관리실 Door 원본 Exit를 `DefaultExit`로 손상시키고 `build_world()`를 실행하면 `validate_managed_exits()`의 `관리 Exit 태그/위치 충돌` ValueError가 전체 Bootstrap을 중단했다. 수정 후 같은 검사는 **1개 PASS·종료 0, 8.279초**이며 손상 상태 보존과 양쪽 실제 이동/조작/원거리 차단, 회복실·일반 Exit 실제 이동을 검증했다.

`doors.proven_installed_endpoint()`는 독립 설치 이력·원본 Door/양쪽 Exit PK·유일 Room 증거·다른 이력과의 중복 소유 부재를 읽기 전용으로 입증한다. `validate_managed_exits()`는 입증된 endpoint 속성 손상만 진단 후 국소 격리한다. `_build_world()`는 격리 원본을 폐지 방의 일반 콘텐츠로 이전하지 않는다. Typeclass·PK·목적지·상태·예약·설치 이력을 자동 복구/리셋하지 않는다. 일반 관리 Exit 오류·identity/Tag·방향/Alias 충돌과 불명확한 설치 증거는 기존 전역 차단을 유지한다.

신규 8개 메서드는 TEST-P1-01~08을 실제 API로 검사하며 [추적표](issue49-requirement-tests.md#pr-56-d13-p1-추가-검사)에 RT-07~11/59·CV-08/17을 연결했다. TEST-P1-08은 첫 OS 프로세스에서 임시 SQLite를 설치하고 손상을 저장한 뒤, 별도 OS 프로세스가 같은 DB를 다시 열어 실제 `at_server_start()`를 실행한다. Script 생성과 외부 메시지만 격리하며 Bootstrap·runtime·restart reconcile·Door 검증·실제 통과는 대체하지 않는다.

| 실제 실행 | 결과 |
| --- | --- |
| `uv run python scripts/dev.py test tests.test_doors tests.test_bootstrap_exits --parallel 2` | 61개 PASS·종료 0, 90.693초. 기존 일반 관리 Exit 보호와 손상 분류·재Bootstrap·실제 시작 Hook을 검사했다. |
| `uv run python scripts/dev.py test tests.test_door_schema.DoorSchemaTests.test_p1_08_damaged_door_survives_new_process_server_start --parallel 1` | 1개 PASS·종료 0, 28.171초. 실제 새 프로세스의 영속 손상/정상 기능 분리를 검사했다. |
| `uv run python scripts/dev.py test tests.test_doors tests.test_bootstrap_exits tests.test_door_schema tests.test_headquarters tests.test_medical tests.test_exit_policy tests.test_distant_view tests.test_party_overhaul --parallel 4` | 143개 PASS·종료 0, 158.024초(runner 169.096초). 기존 스키마/빈 DB·본부·의료·Exit/원거리·일행 회귀를 포함했다. |

폐지 방으로 옮겨지고 목적지도 소실된 원본 endpoint의 이전 금지 검사를 추가하는 과정에서 새 테스트의 `create_object` import 누락을 코드 검사가 발견했다. import만 보완했으며 실행된 확장 검사의 결과와 최종 전체 검사를 아래에 구분해 기록한다. 운영 DB의 hash·size·mtime은 전후 대조한다. JavaScript·CSS·프로토콜은 변경하지 않아 Node·정적 수집/브라우저 검사는 새로 반복하지 않는다. 실제 OS 브라우저/IME·복수 실세션·장기 restart·Cross-Issue 수동 E2E는 #50의 별도 범위다. 최종 커밋 Quick과 최신 원격 CI는 실제 SHA·URL과 함께 PR/Issue 기록에 확정한다.

최종 안정 코드의 `uv run python scripts/dev.py test --parallel 4`: **순수 229개(3.471초) + 통합 811개(516.224초) PASS·종료 0**, 통합 runner 527.342초. 기존 전체 1,032개에 이번 신규 8개를 더한 총 1,040개이며 TEST-P1-01~08·RT-07~11/59·D04/D11/D12·VIEW·Quest/Credential·일행/전투/전리품 회귀를 포함한다. `uv run python scripts/dev.py check`·`git diff --check`와 실제 추적 테스트 경로 검사를 통과했다. Markdown GFM 렌더링·상대 링크/앵커도 확인하며 결과 기록 이후 실행 코드/테스트는 변경하지 않는다. 커밋 후 정확한 HEAD Quick·최신 GitHub test/smoke는 PR/Issue에 실제 SHA와 함께 확정한다.

### 최초 구현 기준과 검증 기록

2026-10-11 Windows, Python 3.13.15, uv 0.12.13. 기준 main은 `bd18e6ff4e9f1d2e345015eba805353be0e1cae1`이며 아래 개발 검사는 해당 기준에서 Issue #49의 미커밋 코드/테스트 diff를 대상으로 실행했다. `settings_test` SQLite·기존 fixture·주입 시각을 사용하고 실제 지급/이동/권한을 검사한다. 실제 60초 sleep·운영 DB bootstrap/migration은 하지 않았다. [RT/CV 연결](issue49-requirement-tests.md)과 [운영 계약](doors-and-keys.md)을 따른다.

### 경량 검사와 실패 보정

| 실제 실행 | 결과 |
| --- | --- |
| `uv run python scripts/dev.py test tests.test_doors.DoorTest --parallel 1` (49-A 당시) | 10개 PASS·종료 0, 테스트 28.917초 |
| `uv run python scripts/dev.py test tests.test_doors.DoorKeyTests --parallel 1` | 6개 PASS·종료 0, 8.455초 |
| 초기 49-C/D 22개 | 2실패·2오류·종료 1. 기존 Legacy inventory fixture와 Native 경로 혼용, 주입 clock 기대값을 보정했다. 지급·이동 규칙을 완화하지 않았다. |
| 49-C/D 관련 5개 재검사 | PASS·종료 0, 7.280초 |
| 최초 49-E 39개 | 1실패·1오류. 기존 원거리 익명 탐사자 정책과 커밋 후 전송 예외 전파를 새 테스트가 잘못 가정했다. DB 커밋/익명 정책을 유지하도록 assertion을 보정했다. |
| 49-E 관련 35개 | 1실패·1오류. 비Exit 센서 관찰까지 막던 가드를 실제 Exit 경계로 제한했고, 구 bootstrap의 출구 재생성 검사를 D13 관리 Door 대신 Door 없는 출구 fixture에서 유지했다. |
| 직접 영향 통합 최초 실행 | Room tag category 오류로 클래스 설정 6오류. 실제 `primal_zone_room` tag로 수정했다. |
| `uv run python scripts/dev.py test tests.test_doors tests.test_exit_policy tests.test_exit_presentation tests.test_distant_view tests.test_bootstrap_exits --parallel 2` (보정 후) | 72개 PASS·종료 0, 60.968초 |
| `uv run python scripts/dev.py test tests.test_door_schema --parallel 1` | 처음 신규 DB home/기존 content type fixture 오류 2개. TEST_ENVIRONMENT와 구 schema post_migrate fixture를 보정한 후 2개 PASS·종료 0, 45.941초. 빈 DB와 실제 기존 schema/Room·Exit·Explorer·ItemEntity를 가진 복제 DB의 새 migration·기존 행 보존·Exit PK·재Bootstrap을 검사했다. |
| 실제 이동 Hook 오류·두 플레이어 e/w·표시 동기화/endpoint 소실 신규 3개 | PASS·종료 0, 12.005초 |
| 일행 구성원의 실제 Door 이동·영속 전술/비교전 제한 교차 1개 | PASS·종료 0, 4.876초 |
| `node --test scripts/tests/test_web_prompt.cjs` | 16개 PASS·종료 0. 기존 DOM/명령 전송/한글 조합 이벤트 계약·Door 조작 버튼·새 상태 교체를 검사했다. |
| `uv run python scripts/dev.py check` | 통과·종료 0. 원거리 경계 보완 중 import 정렬 경고 1개는 정렬 후 통과했다. |

### 전체 검사와 최종 리뷰

첫 `uv run python scripts/dev.py test --parallel 2`는 순수 227개에서 15개 실패·종료 1이었다. 공유 정적 fixture에 새 열쇠함이 없고 새 key에도 일반 max_stack 기대값을 적용하던 문제였다. fixture를 추가하고 key의 1개/비이동 정책을 명시적으로 검증했다. 이어 순수 229개 PASS·종료 0을 확인했다.

전체 재검사 진행 중 최종 리뷰에서 **설치된 Door의 Exit Typeclass가 기본 Exit로 손상되면 실제 엔진 Traverse가 문을 우회**하는 경계를 발견했다. `tests.test_doors.DoorTest.test_damaged_exit_typeclass_cannot_bypass_guard_with_engine_traverse` 수정 전 1실패·종료 1로 실제 이동을 재현했다. 진행 중이던 이전 코드 전체 검사는 중단했으며 통과로 기록하지 않는다. Explorer의 실제 Exit 이동 Hook과 원거리 경계에 안전 가드를 추가했다. 직접 영향 77개 재검사에서는 clock 호출 횟수에 의존하던 새 fixture 1오류가 남아 완료 Hook이 모의 시각을 갱신하도록 바꿨다. 이 보정 중 진행하던 전체 검사도 중단했으며 아래 최종 실행과 구분한다.

이동 완료 Hook으로 모의 시각을 주입하도록 보정한 직접 영향 77개는 PASS·종료 0, 62.278초였다. 이어 실제 `Investigate.func()`를 외부 변경에서 실행하는 새 검사에서 공통 GameCommand의 직접 상태 전송 1회를 격리 재현했다(1실패·종료 1). 이때 진행하던 이전 코드 전체 검사는 중단했으며 통과로 기록하지 않는다. 공통 상태 전송을 기존 `after_change()`에 등록하도록 최소 수정해 정상 단독 전송의 대상/횟수를 유지하고 상위/Savepoint 실패에서는 폐기하게 했다.

`uv run python scripts/dev.py test tests.test_doors tests.test_loot tests.test_loot_entities tests.test_command_shortcuts tests.test_exit_policy tests.test_distant_view --parallel 2`: 최종 직접 영향 191개 PASS·종료 0, 105.836초(전체 runner 115.525초). 실제 열쇠함 명령의 커밋 후 전송, 손상된 Exit 엔진/관찰 우회 차단, Native/Legacy 지급, v14 개인 줄임말과 기존 출구/관찰을 함께 확인했다.

완료된 첫 전체 실행(`uv run python scripts/dev.py test --parallel 2`)은 순수 229개 PASS, 통합 803개에서 10실패·종료 1(974.554초, runner 985.715초)이었다. 2건은 문 조회가 기존 Quest 차단보다 먼저 환경 snapshot을 읽던 회귀로, 문 이름에 해당하는 입력만 감지를 조회하고 기존 방향/객체 입력은 원래 경로로 먼저 보내도록 수정했다. 기존 환경/조명 검사의 '차단 전 환경 읽기 없음' assertion은 유지했다. 나머지는 관리실 최초 잠금과 자유 통과 기대값 5건, 회복실 새 문 컨트롤과 기존 의료/서비스 목록 기대값 2건, v13 당시 목록에 새 Door 명령을 포함한 비교 1건이었다. 실제 내부 래치/열기 명령으로 이동 조건을 준비하고 문 UI를 포함한 정확한 기대값을 검사하며 역사적 v13 어휘를 변경하지 않았다.

실패한 7개 메서드(10개 실패 assertion/subtest)와 Door 45개를 묶은 `uv run python scripts/dev.py test <해당 7개 테스트 경로> tests.test_doors --parallel 4`는 52개 PASS·종료 0, 74.254초였다. 실행 경로는 test_environment의 blocked_exit_never_queries_environment_or_hidden_target, test_lighting의 exit_navigation_and_locked_privacy_before_observation, test_headquarters의 first_puppet/real_graph 두 메서드, test_medical의 hidden_and_removed_medical_objects, test_party_overhaul의 rt01_all_sixteen_commands, test_shops의 server_purchase_actions_and_existing_capabilities다.

추가 선택기 경계에서 문 없는 방의 일반 객체 이름이 '관리실 문'인 경우 잘못된 모호성 거절을 격리 재현했다(개별 봐 기존 검사 확장, 1실패·종료 1). 실제 Door 후보와 객체가 함께 있을 때만 모호성을 거절하고 Door가 없으면 기존 객체 조회로 보내도록 보완했다. 이 메서드와 앞의 환경/조명 2개를 묶은 `uv run python scripts/dev.py test tests.test_doors.DoorTest.test_individual_look_direction_actual_exit_and_object_collision tests.test_environment.EnvironmentTests.test_blocked_exit_never_queries_environment_or_hidden_target tests.test_lighting.LightingTests.test_exit_navigation_and_locked_privacy_before_observation --parallel 2`는 3개 PASS·종료 0, 14.915초다.

최종 `uv run python scripts/dev.py test --parallel 4`: **순수 229개(2.665초) + 통합 803개(474.796초) PASS·종료 0**, 통합 runner 485.349초. 신규 Python 49개(통합/스키마 47개 + 순수 2개)를 포함하며 Native/Legacy 전리품·일행·NPC·명령·관찰·도움·v14 및 격리 migration 전체 회귀를 확인했다. 검사 뒤에는 실행 코드/테스트 변경 없이 문서의 결과 기록만 정리했다. 커밋 이후 정확한 Push HEAD에서 `uv run python scripts/dev.py smoke`를 실행해 종료 코드·격리 PASS·서버 종료·플레이 DB 불변을 확인하고, 해당 SHA의 GitHub test/smoke를 확인한다. 실제 SHA·Quick/CI URL은 PR Validation/Issue 진행 구역에 기록한다. 이전 HEAD의 성공을 새 HEAD로 대체하지 않는다.

### 원격 CI 시간 제한 보정

소스 `66e67305836b2e65935849c4c404ef1d2453405e`에서 로컬 `uv run python scripts/dev.py smoke`는 107.708초 PASS·종료 0, 임시 서버 종료/정리 및 실제 플레이 DB 지문 불변이었다. [첫 GitHub CI](https://github.com/wonmin82/primal-zone/actions/runs/38130666239)는 smoke 성공(1분 6초)이었으나 test Job이 기존 10분 제한을 초과해 CANCELLED였다. 원격 로그에서 순수 229개 성공은 확인했지만 통합 803개의 최종 결과는 없으므로 이 실행의 전체 CI를 성공으로 기록하지 않는다.

기준 main의 직전 test Job도 8분 13초였고 Door/스키마 검사와 공유 월드 검증이 추가되었다. `.github/workflows/tests.yml`의 test 시간 제한만 20분으로 조정한다. 전체 검사 명령·병렬 2·수용 assertion·필수 Job·smoke 제한은 그대로이며 검사 생략이나 성공 강제 처리를 추가하지 않는다. 실행 코드와 테스트가 동일하므로 로컬 전체 PASS 근거는 재사용하고, 새 커밋의 정확한 HEAD에서는 사용자 제출 게이트에 따라 Quick/Smoke를 다시 실행한다. 새 SHA와 실제 Quick/원격 결과는 PR/Issue에 확정한다.

### 미실행과 #50 이관

실 브라우저·OS 한글 IME·비색상 터미널·복수 실제 puppet 세션/네트워크 동시성·장기 reload/restart·production Full timing·Cross-Issue 수동 E2E는 미실행이다. 자동 DOM/세션 fixture·시각 주입·격리 schema 검증은 이 수동 검증의 완료 증거가 아니다. 정적 JS/CSS 자체는 변경하지 않았으므로 수집/실 브라우저 레이아웃 확인은 이번 자동 검증과 구분해 #50에서 수행한다. 실제 플레이 DB의 파일 hash·size·mtime을 전후 대조하며 테스트 DB와 정적 수집 결과물을 커밋하지 않는다.

## Issue #54 전리품 알림 커밋 경계

Windows, Python 3.13.15, uv 0.12.13에서 `settings_test` 격리 SQLite/fixture와 실제 `take_loot()`을 사용했다. 메시지와 `push_state()`만 관찰하고 지급·권한·지분 계산은 실제 서비스를 사용한다. 지급 저장 후 예외를 주입하는 검사는 원래 저장을 실행한 다음 실패시킨다. main 기준은 `f48a632a1dd6a56b283f3864d6a4ace7e0f3b355`이다.

### 실제 재현 및 보정 이력

수정 전 `uv run python scripts/dev.py test tests.test_loot.LootNotificationTests.test_test01_legacy_item_outer_rollback_has_no_success_effects --parallel 1`은 1개 실패·종료 1이었다. 외부 변경을 의도적으로 롤백했을 때 데이터 복구는 성공했지만 그 전에 수령 성공 메시지 1회와 방 상태 갱신 2회가 이미 전달된 것을 확인했다. 운영에서 발생했다고 주장하는 사례가 아닌 자동 격리 재현이다.

확장한 최초 11개 검사는 9개 실패·종료 1이었다. 그중 정상 단독 수령 1개는 테스트가 기존 `save_profile()`의 커밋 후 상태 갱신을 누락한 기대값 오류였다. 최소 수정 후 11개 검사에서 남은 5개 실패는 모두 기존 profile 갱신 횟수/순서 또는 Savepoint 이후 별도 정상 저장의 갱신을 잘못 제외한 새 관찰 기대값이었다. 원래 구현의 출력 횟수를 유지하도록 기대값을 보정했고 기존 assertion을 삭제하거나 지급 규칙을 완화하지 않았다. 보정 재검사 13개는 통과·종료 0 (13.890초, runner 24.505초)였다. 이후 보호 만료 경계 공통 명령 검사를 추가하여 최종 직접 영향 검사에 포함했다.

### 수용 검사 추적

| 수용 기준 | 실제 검사/추가 검증 |
| --- | --- |
| TEST-01 | `tests.test_loot.LootNotificationTests.test_test01_legacy_item_outer_rollback_has_no_success_effects`: Legacy 실물 실제 지급·원본/profile 롤백·커밋 전후 외부 효과 없음 |
| TEST-02 | 같은 클래스 `test_test02_legacy_currency_outer_rollback_has_no_recipient_effects`: 두 수령인의 실제 화폐 지급/롤백·분배 알림과 상태 갱신 없음 |
| TEST-03 | `tests.test_loot_entities.NativeLootNotificationTests.test_test03_native_common_command_outer_rollback_preserves_all_assets`: 공통 take_loot 경로의 ItemEntity·LootClaim·화폐/share·profile 전체 복구 |
| TEST-04 | 두 클래스 `test_test04_*`: 단독 수령 반환·실제 DB 지급·원래 Semantic Text/대상/횟수/순서·알림 시점 커밋된 데이터 |
| TEST-05 | 두 클래스 `test_test05_test07_*`: 상위 정상 커밋 전에 알림 없음, 이후 정확한 지급·수신·횟수; 반환 목록 변경으로 예약 알림이 바뀌지 않음 |
| TEST-06 | 두 클래스 `test_test06_*`: 내부 Savepoint 롤백 콜백 폐기, 상위의 별도 정상 수령/profile 저장만 성공 |
| TEST-07 | `test_test05_test07_*`, Legacy `test_test07_multiple_awards_outer_rollback_leaves_no_partial_success`: 여러 실물·수량·화폐/다수 수령인·집계·순서·상위 롤백시 부분 성공 누출 없음 |
| TEST-08 | 새 `test_test08_*`: 재고 부족·지급 후 예외·실제 없는 수령인·비정상 지분 합·Native 보호 실패/정확한 만료. 기존 loot/loot_entities의 비권리자·중복 회수·지분·수량·실패 검사와 party_overhaul의 RT-15/16 Native/Legacy 해체 후 실제 개인 수령/보존을 재실행 |

### 최종 직접 영향 검사와 제출 게이트

- `uv run python scripts/dev.py test tests.test_loot tests.test_loot_entities tests.test_party_overhaul tests.test_item_entities --parallel 2`: 신규 14개를 포함한 119개 통과·종료 0 (57.286초, runner 67.404초). 기존 공통 커밋 후 출력 검사와 일행 해체의 실제 개인 수령도 포함한다.
- `uv run python scripts/dev.py test tests.test_currency_loot --parallel 1`: 화폐 지분·잘못된 수령인·부분/만료·오프라인 지급·저장 실패 기존 16개 통과·종료 0 (7.522초, runner 16.890초).
- `uv run python scripts/dev.py test tests.test_loot.LootNotificationTests.test_test08_invalid_shares_or_missing_recipient_preserve_data_without_effects --parallel 1`: 잘못된 지분 합과 실제로 없는 수령인 검사 1개(2개 하위 사례) 통과·종료 0 (5.440초, runner 14.825초). 신규 15개를 포함해 직접 영향 검사는 총 136개 성공이다. 앞선 성공 이후 지급 코드 변경은 없으며 추가 검사만 실행했다.
- `uv run python scripts/dev.py check`: 코드 검사 통과·종료 0.
- `git diff --check`: 통과·종료 0. GitHub GFM으로 변경 Markdown 4개 렌더링, 저장소 Markdown 52개·상대 링크 511개·앵커 링크 168개 검사 오류 0.

전체 로컬 회귀·실 브라우저·OS IME·복수 실제 세션·production Full timing은 이번 좁은 수정에서 실행하지 않으며 수동/Cross-Issue 통합은 #50의 범위다. 새 커밋 이후 정확한 HEAD에서 `uv run python scripts/dev.py smoke`가 종료 0인 경우에만 Push한다. 커밋 후 Quick 소요 시간·SHA·최신 GitHub 전체 test/smoke 실행 URL과 결과는 PR Validation에 남기며 이전 HEAD의 성공으로 대체하지 않는다. 실제 플레이 DB의 SHA-256·크기·수정 시각을 검사 전후 대조한다.

## Issue #48 일행과 전술 검증

v2.2 FREEZE를 기준으로 48-A/B/B2/C/D/E/F를 단일 브랜치에서 구현했다. [RT-01~RT-47](issue48-requirement-tests.md)에 Decision·실제 코드·테스트 이름을 연결한다. 아래 #47/#46/과거 Phase 기록은 당시 결과를 보존하며 현재 일행 정책과 혼동하지 않는다.

### 실행 환경과 정책

Windows, Python 3.13.15, uv 0.12.13. 저장소 루트의 uv 환경과 settings_test 격리 DB/fixture를 사용했다. 단계별 경량 검사만 실행하고 최종 Push할 커밋 HEAD에서 `uv run python scripts/dev.py smoke`의 격리 Quick 성공을 확인한 뒤 Push한다. 이후 최신 HEAD의 원격 전체 test/smoke를 확인한다. 로컬 전체 회귀·실 브라우저·OS IME·장기 production Full timing은 이번에 실행하지 않는다.

### 실제 개발 검사와 실패 보정

| 범위 | 실제 명령·결과 |
| --- | --- |
| 48-A | `uv run python scripts/dev.py test tests.test_party_overhaul --parallel 2`: 최초 2개 통과. Alias의 Evennia 정렬 및 반대 순서 해체 입력의 다른 실제 명령 선택을 반영해 검사를 보정했다. |
| 48-B | 같은 명령으로 누적 11개 통과. 실제 puppet 세션 fixture에 필요한 전달 속성을 보완했다. 해당 커밋의 diff 검사에는 파일 끝 빈 줄 경고가 있었으며 다음 B2에서 제거했다. |
| 48-B2 | 같은 명령 누적 17개 통과. 세션 0/1/2개·주입 시각·reload 표지·cold restart/world tick·승계 보존을 확인했다. |
| 48-C/D/E | 각각 PartyChatTests 2개, PartyAttackTests 4개, PartyDefenseTests 5개 통과. D 첫 실행의 주입 시각 불일치로 만료된 fixture Claim을 월드 시각과 맞춘 뒤 재검사했다. |
| 초기 F | `... test tests.test_party_overhaul tests.test_parties world.test_party_migration world.test_dialogue_migration --parallel 2` 계열 42개 통과. 처음의 $9 단독 fixture를 기존 연속 변수 문법에 맞게 수정했다. |
| 직접 영향 회귀 | access/economy/growth/growth_review/lifecycle/loot/loot_entities/rewards/text/targets/regions/web_state/vocabulary/equipment_entities 및 world.command_shortcuts/progression 207개 실행: 최초 5실패·1오류. 이미 잘못된 구 프로필 저장 원본을 v14에서 감싸던 회귀와 온라인 세션 fixture를 수정했다. 실패 기록을 로컬 전체 회귀 성공으로 바꾸지 않는다. |
| 보정 재검사 | `... test world.test_command_shortcuts tests.test_web_state tests.test_loot_entities world.test_party_migration --parallel 2`: 54개 중 Native 3개에 실제 온라인 fixture 누락 오류. 해당 테스트에만 접속 fixture를 연결했다. 런타임 온라인 조건을 완화하지 않았다. |
| F 재검사 | `uv run python scripts/dev.py test tests.test_party_overhaul tests.test_loot_entities tests.test_web_state world.test_party_migration world.test_command_shortcuts --parallel 2`: 83개 통과·종료 0 (44.197초). |
| 최종 경계 | `uv run python scripts/dev.py test tests.test_party_overhaul tests.test_rewards tests.test_parties tests.test_distant_view world.test_party_migration --parallel 2`: 60개 통과·종료 0 (49.220초). 도움 정식/Alias·동명/거절 분기·해체 변경·승계 경합·보상·관찰을 확인했다. |
| 해체 권리 최종 | `uv run python scripts/dev.py test tests.test_party_overhaul.PartyLootRightsTests world.test_party_migration --parallel 2`: 7개 통과·종료 0. 만료/Legacy 화폐와 공동 회수 종료, 비정상 Native 지분 합 중단·원본 보존을 확인했다. |
| 보스 회귀 | `uv run python scripts/dev.py test tests.test_combat.SharedCombatTests.test_enemy_timer_unique_threat_and_shared_boss_round tests.test_phase6_runtime.Phase6RuntimeTests.test_boss_late_eligible_join_preserves_damage_and_no_downscale --parallel 1`: 2개 통과·종료 0. 기존 단일 타이머·위협도·보스 추가 참가 스케일과 피해/이탈 비축소를 확인했다. |
| 저장 우선순위 | CommandShortcutsTests의 runtime_real_and_locked_command_precedence_over_personal, cycles_register_and_sibling_calls_do_not_share_reference_paths 2개 통과. 같은 명령의 출입증 테스트 이름 오기로 1개 로딩 오류가 있었고 올바른 AccessTests.test_party_does_not_share_credential 단독 재실행 1개 통과·종료 0. |
| DB 없는 이전 | game에서 `uv run python -m unittest world.test_party_migration world.test_dialogue_migration`: 7개 통과·종료 0. 이후 최종 경계 검사에도 v14 변환 3개를 포함했다. |
| 웹 | `node --check game/web/static/webclient/js/primal.js` 성공; `node --test scripts/tests/test_web_prompt.cjs`: 13개 통과·종료 0. 상태/영속 효과 구분·멤버별 버튼·16개 명령 접근·안전한 DOM·기존 입력/IME 이벤트 자동 계약을 확인했다. |
| 문서 | 일회성 GitHub GFM 렌더링 검사 13개 변경 Markdown, 저장소 Markdown 52개·상대 링크 502개·앵커 링크 159개 검사 오류 0. README 기존 11개 제목 앵커와 명시적 이전 앵커를 유지한다. `git diff --check` 통과. |
| 코드 | `uv run python scripts/dev.py check`: 통과·종료 0. 최종 변경 이후 코드 검사와 diff를 다시 확인한다. |

### 최종 자체 리뷰 보정

웹 구성원 버튼의 번호를 전체 탐사자 목록이 아니라 실제 구성원 선택기와 같은 순서로 생성하도록 수정했다. 외부 동명 탐사자가 있어도 정확한 멤버를 방어 담당·리더로 지정하는 회귀 검사를 추가했다. `uv run python scripts/dev.py test tests.test_web_state --parallel 1` 5개 통과·종료 0 (7.237초), 코드 검사와 diff 검사 통과.

이전 `6201a7a711a5f1a5593adf2626072e82f07bd811`의 격리 Quick은 125.319초·종료 0으로 성공했다. 웹 선택기 코드/테스트가 이후 변경됐으므로 이 결과를 새 HEAD의 검증으로 대신하지 않으며 새 커밋에서 다시 Quick을 실행한다.

추가 저장 검토에서 실행 불가능한 v13 목록을 새 동사로 부분 변환하지 않고 전체 원문/이유를 보존하도록 보강했다. game에서 `uv run python -m unittest world.test_party_migration world.test_command_shortcuts world.test_dialogue_migration` 24개 통과·종료 0 (0.088초). 직전 `429166505e5494a0b173a6929dcc00653a01fc7c` Quick은 104.028초·종료 0이며, 마지막 저장 변환 변경 후 새 HEAD에서 다시 Quick을 수행한다.

실제 명령·별칭 우선권을 v13 등록 어휘 전체와 전수 대조했다. 첫 스냅샷 검사에서 상속된 장착 명령/별칭과 내부 fallback 10개 누락을 발견해 보완했으며, `uv run python scripts/dev.py test tests.test_party_overhaul.PartyCommandContractTests world.test_party_migration world.test_command_shortcuts --parallel 2` 23개 통과·종료 0이다. 위험한 동명 개인 정의가 실제 명령 호출을 비활성화하지 않는지 모든 기존 명령/별칭으로 검사했다. 직전 `8ffebbaaca49956163aa41bd1beab255e4d3a213` Quick은 102.513초·종료 0이며 이 변경 이후 최종 HEAD에서 Quick을 다시 실행한다.

### 최종 Push 및 원격 검증 기록

첫 [PR #53 CI 38109537219](https://github.com/wonmin82/primal-zone/actions/runs/38109537219)는 `ed4690d03b27102ee7177c50e967ac2b018ce534`에서 코드 검사와 Quick smoke가 성공했으나 순수 227개 중 경제 검사의 현재 프로필 버전 기대값이 v13으로 남아 1개 실패했다. Issue #48의 확정 v14 전환에 맞게 경제 검사와 같은 기대값이 남은 #46 명령 검사를 v14로 정정했다. 가격·보급칩·이전 변환 원본·명령 동작 assertion은 유지하며 게임 구현을 바꾸지 않았다. 보정 후 실제 경량 검사와 새 HEAD의 Quick 및 CI 결과를 아래/PR Validation에 구분해 기록한다.

보정 후 `game`에서 `uv run python -m unittest discover -s world -p 'test_*.py'`: 실패한 순수 검사 단계 전체 227개 성공·종료 0 (2.562초). 저장소 루트의 `uv run python scripts/dev.py test tests.test_command_overhaul --parallel 1`: 5개 성공·종료 0 (36.381초, runner 45.546초). 코드 검사·Markdown 렌더링/링크/앵커·diff 검사도 통과했다. 전체 로컬 게임 통합 검사는 실행하지 않았으며 새 HEAD의 Quick과 원격 CI는 이 기록 커밋 이후 별도로 확인한다.

이 문서 커밋 시점에는 최종 HEAD의 Quick/Smoke와 원격 CI를 아직 성공으로 확정하지 않는다. 커밋 후 정확한 SHA에서 Quick을 실행하며, 실제 명령·종료 코드·소요 시간·SHA와 최신 GitHub Actions 전체 CI URL/결과는 구현 PR의 Validation에 기록한다. 검사 이후 실행 코드/테스트 변경이 있으면 새 HEAD에서 다시 Quick을 통과해야 한다.

RT-47의 실 브라우저·한글 IME·좁은 화면/접근성·복수 실제 세션·장기 reload/restart·Cross-Issue 및 최종 통합은 #50에서 수행한다. #49 문/열쇠 기능은 이번에 구현하지 않는다. 플레이 DB를 테스트로 초기화하거나 변경하지 않는다.

### PR #53 최종 리뷰 보완

기준 `8e49f964c72554a81b032fb40667bd270f3a2165`의 [CI 38109881214](https://github.com/wonmin82/primal-zone/actions/runs/38109881214)는 성공이었다. 이 결과를 아래 새 변경 HEAD의 성공으로 대신하지 않는다. 테스트 환경은 위 Windows/Python/uv 및 격리 settings_test DB를 유지했다.

- `uv run python scripts/dev.py test tests.test_party_overhaul tests.test_web_state world.test_party_migration tests.test_loot_entities tests.test_loot --parallel 2`: 90개 통과, 종료 0 (테스트 51.891초, runner 61.128초). 실제 Native/Legacy 수령 API의 보호·지분·부분 지급·중복 차단·만료·해체/수령 롤백과 승계 세션·읽기 전용 상태·TTL/UI 정리를 확인했다. 권한·지급 계산을 Mock으로 대체하지 않았다.
- 앞선 직접 검사 17개는 Legacy fixture 2개 오류였다. 시체 선택 문법을 기존 공통 문법으로 맞추고 초기 관찰이 가짜 시각의 시체를 만료시키지 않도록 fixture 생성 순서를 보정했다. Legacy 재검사 3개 통과 후 위 90개를 실행했다. 이는 게임 지급 결함 수정이 아니며 지급 정책은 유지한다.
- `node --test scripts/tests/test_web_prompt.cjs`: 15개 통과, 종료 0. 서버 수신 시각의 잔여 시간·정확한 만료·새 상태·극단적인 로컬 시계 차이·승계 버튼/설명·기존 입력 경로를 확인했다. 실시간 카운트다운 대신 수신 기준 스냅샷을 사용하며 추가 interval은 없다.
- `node --check game/web/static/webclient/js/primal.js`, `uv run python scripts/dev.py check`, `git diff --check`: 통과. 문서 보완 후 GitHub GFM 렌더링·상대 링크·앵커 검사도 오류 0으로 통과했다.
- 이 기록은 커밋 전 실제 검사다. 최종 Push HEAD의 Quick/Smoke·GitHub 전체 CI는 아직 선기록하지 않으며 커밋 이후 PR Validation에 실제 SHA·종료 코드·실행 URL을 확정한다. 로컬 전체 회귀·OS 브라우저/IME·복수 세션 수동 E2E는 미실행이며 RT-47/#50 범위를 유지한다.

## Issue #47 NPC 대화·개인 메시지 검증

[Issue #47 v3.5 FINAL](https://github.com/wonmin82/primal-zone/issues/47)의 개발·검증 기록이다. 현재 사용자 입력은 [플레이 가이드](gameplay.md#npc-대화와-개인-메시지), 기술 계약은 [NPC 대화 설계](npc-dialogue.md)를 따른다. 아래 과거 PR/Phase 기록의 NPC `대화`·프로필 버전·당시 테스트 결과는 역사적 근거로 유지한다.

### 검증 정책

개발 중 직접 영향을 받는 순수·격리 기능·콘텐츠·웹 자동 테스트만 실행한다. 실제 Push할 커밋 HEAD에서 `uv run python scripts/dev.py smoke`의 격리 Quick을 통과한 뒤 Push한다. 실행 코드·테스트 변경 후에는 새 HEAD에서 다시 Quick을 수행한다. 실패·미실행이면 Push하지 않는다. 로컬 전체 회귀를 중복 실행하지 않으며, Push 후 최신 HEAD의 GitHub Actions 전체 `test`·`smoke`를 확인한다. Issue #46의 사전 전체 로컬 CI 정책은 #46 당시의 별도 기록이다.

### PR #52 최종 문서 마감 (2026-10-11)

마감 시작 HEAD `7f6db0e332a865fbb56e1e0b5950b339ff6de479`의 실제 결과를 재확인했다. 아래 이전 경량 검사·실패·수정 기록은 당시 결과로 유지한다. 이번 문서 마감에는 작업 상태/마감 기록과 줄임말 문서 서두의 현행 v13 정정만 포함하며 실행 코드·테스트·UI·가격·퀘스트·저장 규칙은 변경하지 않는다.

| 구분 | 실제 결과와 실행 시점 |
| --- | --- |
| 개발 중 관련 검사 | 동일한 코드·테스트의 `7f6db0e` 커밋 직전 NPC/Text 25개·Node 웹 12개 및 코드 검사 성공. 전체 명령·123.900초 결과는 [출력 형식 기록](#pr-52-대화-출력-형식-검증-2026-10-11)에 보존한다. 문서만 추가되어 이번에 게임 검사를 반복하지 않으며 새 실행으로 합산하지 않는다. |
| 시작 HEAD 로컬 Quick | `uv run python scripts/dev.py smoke`, 정확한 `7f6db0e`에서 103.335초·종료 0. 기존 격리 SQLite/fixture/실제 WebSocket·scheduler를 사용했고 플레이 DB SHA256·mtime·크기는 불변이었다. |
| 시작 HEAD GitHub 전체 CI | [Game checks 38092369126](https://github.com/wonmin82/primal-zone/actions/runs/38092369126), `7f6db0e` 대상 test·smoke 성공. Ubuntu/Python 3.13.16, 코드 검사·순수 223개/1.285초·통합 697개/501.392초(총 920개), 원격 Quick 55.688초. |
| 새 문서 마감 검증 | Markdown/GFM 렌더링·상대 링크/앵커 검사 오류 0, 현행 명령/출력/버전과 historical 기록의 구분 확인, `git diff --check` 종료 0. 상세 결과는 PR Closeout에 기록한다. |
| 새 문서 HEAD Push 게이트 | 커밋 후 정확한 HEAD의 `uv run python scripts/dev.py smoke` 성공·종료 0 확인 뒤에만 Push한다. 새 HEAD의 GitHub test·smoke를 다시 확인하며 SHA·실행 결과·링크는 [PR #52 Closeout](https://github.com/wonmin82/primal-zone/pull/52)에 별도로 확정한다. 위 시작 HEAD의 성공은 새 HEAD의 성공이 아니다. |

로컬 전체 회귀·실 브라우저·OS 한글 IME·비색상 터미널 수동 접근성·실제 복수 플레이어/세션 경합·장기 재시작·production Full timing은 이번 마감에서 미실행이다. #50의 Cross-Issue·도움말/UI 종단 간·수동 통합 범위와 자동 검사 성공을 구분한다. 실제 병합 결과·main CI·브랜치 삭제는 Merge 후 PR/Issue 진행 기록에 남기며 선기록하지 않는다. Issue #47은 열린 상태로 유지한다.

### 실제 개발 중 검사

#### PR #52 대화 출력 형식 검증 (2026-10-11)

기준 HEAD `c74437194fa6fbbcd7bb1855448923663cb4574a` 이후 개인 활성 키워드·최초 사용 안내의 출력 객체만 `Text(kind="event")`로 통일했다. 설명은 `muted`, 실제 입력 예시는 `command`, 사이 구분자는 `text`이며 원문·안내 시점·반복 억제·빈 목록 처리를 유지한다. 공개 발화의 `Text(kind="chat")`·화자 역할과 프롬프트 기록은 변경하지 않았다. 아래 이전 후속 검증과 실패 이력은 당시 결과로 보존한다.

| 실제 실행한 출력 형식 검사 | 결과 |
| --- | --- |
| `uv run python scripts/dev.py test tests.test_npc_dialogue tests.test_text.SemanticTextTests.test_web_wire_preserves_literal_untrusted_text_without_markup tests.test_text.SemanticTextTests.test_npc_quest_rewards_and_player_movement_keep_roles tests.test_text.SemanticTextTests.test_chat_body_never_acquires_entity_or_command_roles --parallel 1` | 25개 성공, 종료 0, 123.900초(runner 137.171초). 실제 공개 경로의 플레이어/NPC 공통 이름·콜론·본문 역할, 수신자별 키워드·동일 원문·청취자 문맥 불변, 개인 안내/빈 목록/최초 사용법의 event 역할과 반복 억제, 실제 Explorer.msg의 ANSI 및 웹 kind/segments 전달을 확인했다. |
| `node --test scripts/tests/test_web_prompt.cjs` | 12개 성공, 종료 0. 기존 렌더러의 안내 semantic 클래스·문자열 보존·안전한 DOM 및 입력 프롬프트/플레이어 발화/NPC 발화의 별도 행 유지 검사를 보강했다. JS/CSS 실행 파일은 변경하지 않았다. |
| `uv run python scripts/dev.py check` / `git diff --check` | 성공, 종료 0. |

기존 격리 SQLite/ItemEntity fixture를 사용했다. 로컬 전체 회귀·실 브라우저·OS 한글 IME·수동 다중 세션 E2E는 실행하지 않았다. 문서 GFM 렌더링/상대 링크/앵커와 확정 커밋 HEAD의 Quick 결과·최신 원격 전체 CI는 [PR #52](https://github.com/wonmin82/primal-zone/pull/52)의 대화 출력 형식 Validation에 기록한다. Quick 성공 전에는 Push하지 않으며 이전 HEAD의 성공을 새 HEAD 검증으로 대신하지 않는다. 실제 브라우저·비색상 터미널의 수동 접근성·복수 세션 및 통합 시나리오는 #50에서 추가 확인한다.

#### PR #52 리뷰 후속 검증 (2026-10-11)

기준 HEAD `ccbe9f0b2d3f132116764d176098becd431ed7a2` 이후 P2 세 건을 보완했다. 명시적 NPC·유효 문맥의 후속 질문에 짧은 이해 실패 응답을 제공하고, 일반 채팅·다른 NPC의 화제 선택은 보호한다. 안내는 현재 활성 읽기 전용 Intent 1~3개에서 만들며 가짜 꺾쇠 키워드를 제거했다. 개인 안내는 NPC별 첫 안내·활성 목록/대상 번호 변경·명시적 요청·필요한 실패 안내 때만 출력한다. 32개/180초 비영속 캐시와 기존 이동·접속 해제·서버 종료 생명주기를 사용하며 공개 NPC 원문·행동 원자성·개인 메시징·v13은 유지한다.

| 실제 실행한 후속 검사 | 결과 |
| --- | --- |
| `uv run python scripts/dev.py test tests.test_npc_dialogue --parallel 1` | 초기 20개 성공, 종료 0, 118.001초. |
| `uv run python scripts/dev.py test tests.test_npc_dialogue tests.test_text.SemanticTextTests.test_npc_quest_rewards_and_player_movement_keep_roles tests.test_text.SemanticTextTests.test_web_wire_preserves_literal_untrusted_text_without_markup tests.test_text.SemanticTextTests.test_chat_body_never_acquires_entity_or_command_roles --parallel 1` | 최종 코드 24개 성공, 종료 0, 122.804초. 후속 질문/반복 실패/정상 입력 초기화/다른 NPC/만료/원문 공개/상태 불변, 22개 NPC 출력의 SSOT 키워드, 개인 안내/상태 변화/번호 변화/접속 해제/종료/상한/빈 화제, 도움말 및 기존 Text 경계를 확인했다. |
| `uv run python -m unittest world.test_dialogue_intents world.test_dialogue_migration` (`game`에서) | 7개 성공, 종료 0. Intent 충돌·읽기 전용 안내 별칭·ANSI/웹 의미 세그먼트·기존 방법 B를 확인했다. |
| `node --test ../scripts/tests/test_web_prompt.cjs` (`game`에서) | 기존 웹 자동 검사 12개 성공, 종료 0. 렌더링·클릭/키보드·비활성·안전한 DOM·대비/포커스 계약을 확인했다. JS/CSS는 수정하지 않았다. |
| `uv run python scripts/dev.py check` / `git diff --check` | 코드 정리 후 모두 성공, 종료 0. 초기 검사에서 새 테스트의 import 순서 오류 1건을 정리했다. |
| GitHub GFM 렌더링과 저장소 Markdown 상대 링크/앵커 | 오류 0. 새 설계 절과 가이드·어휘 문서 연결, 예시 코드 블록을 확인했다. |

초기 순수 검사 선택에 존재하지 않는 `world.test_text` label이 포함되어 로드 실패했다. 실제 `tests.test_text`의 관련 label 3개로 정정해 위 최종 기능 검사에 포함했다. 실패를 게임 회귀 또는 통과로 기록하지 않는다. 환경은 아래와 동일한 Windows 10 Pro 10.0.19045 / Python 3.13.15 / uv 0.12.13이다. 기존 격리 fixture를 사용했으며 플레이 DB 초기화·삭제는 없다.

위 표는 후속 커밋 전 경량 검증 기록이다. 확정 커밋 HEAD의 Quick 성공 뒤에만 Push하며 해당 SHA·실제 Quick 결과·최신 전체 CI 링크는 [PR #52](https://github.com/wonmin82/primal-zone/pull/52)의 Review Follow-up/Validation에 기록한다. 아래 기존 Quick/CI 결과는 과거 HEAD의 기록으로 보존하며 새 HEAD의 성공으로 대신하지 않는다. 로컬 전체 회귀·실 브라우저·OS IME·수동 E2E는 이번 후속 검사에서 실행하지 않았다. 실제 브라우저·다중 세션·장기 재시작 통합은 #50의 별도 검증이다.

환경은 Windows 10 build 19045, Python 3.13.15, uv 0.12.13이다. 테스트는 기존 독립 SQLite/ItemEntity fixture를 사용한다. 플레이 DB 초기화·삭제·기존 인증 정책 변경은 없다.

| 실행 명령·범위 | 실제 결과 |
| --- | --- |
| `uv run python -m unittest world.test_dialogue_intents world.test_dialogue_migration world.test_command_shortcuts world.test_progression world.test_economy world.test_headquarters` (`game`에서) | 최종 순수 65개 성공(종료 0). Intent/방법 B/기존 어휘·성장·경제·힌트의 NPC 지원·방·문자열 스키마 경계를 확인했다. |
| `uv run python scripts/dev.py test` + NPC·개인 메시지·웹·상점·출입증·소각·훈련 및 실제 보고/지역의 명시적 관련 label (`--parallel 1`) | 56개 중 55개 성공, Text 테스트 1개는 새 개인 안내의 일반 문자열을 Text로 가정해 실패했다. 세그먼트 검사 대상을 Text로 한정했다. |
| `uv run python scripts/dev.py test` + NPC 전체·수정한 Text 검사·#46 명령 전체 및 힌트/밀림 보고/프로필 저장의 관련 label (`--parallel 1`) | 수정 후 23개 모두 성공. 두 임무 조회·수락·보고·재발급, 개인 결과 분리, rollback, 제어 세션·원래 NPC 토큰, 기존 가격/회복/저장·콘텐츠 경계를 확인했다. |
| 기존 서비스/본부의 관련 검사 | 19개 중 18개 성공, 호환 `commands.gameplay`의 삭제된 Talk import 때문에 해당 통합 모듈 1개 로드 실패. 구형 export를 제거하고 새 social 명령 export·임무 검사 입력을 반영했다. |
| `uv run python scripts/dev.py test` + 위 임무/실제 입력/원문 채팅/300자 경계 4개 label (`--parallel 1`) | 수정 후 4개 성공(종료 0). |
| NPC와 일반 물건이 동명인 말 걸기·방 힌트 / 기존 view lock 안내 | 관련 2개 성공(종료 0). NPC 전용 번호 집합으로 실제 입력 목적지를 확인했다. |
| `uv run python scripts/dev.py test tests.test_environment.EnvironmentWebTemplateTests --parallel 1` | 1개 성공(종료 0). 새 `npc-dialogue-phase47` CSS/JS 캐시 버전 및 기존 환경 버튼을 확인했다. |
| `uv run python -m evennia collectstatic --noinput` (`game`에서) | 성공(종료 0). 변경 정적 파일 2개 수집. 실 브라우저 검증은 #50으로 분리했다. |
| 동일 상태에서 발급한 서로 다른 세션의 보고 토큰 2개 | 관련 1개 성공(종료 0). 바깥 커밋 전 두 번째 요청 거절, 커밋 뒤 XP/칩 각 100·성공 공개 발화 1회·개인 보상 분리를 확인했다. 실제 세션 경합 E2E는 #50에서 추가한다. |
| `node --check game/web/static/webclient/js/primal.js` | 성공(종료 0). |
| `node --test scripts/tests/test_web_prompt.cjs` | 12개 성공(종료 0). NPC 키워드 버튼/비활성/토큰 요청/Enter·Space/IME 이벤트·안전한 DOM·색상 대비와 기존 prompt를 확인했다. |

초기 NPC 검사에서 fixture 전용 아이템의 획득 경로 검사, 발전기 수리 누락 보고 fixture, 상점 catalog의 dict/list 접근을 발견했다. 테스트 fixture와 실제 catalog 조회·보고 최종 조건을 정정하고 관련 범위를 재검증했다. 과거 실패를 성공으로 소급하지 않는다. 최종 코드 검사·문서 링크·diff 검사와 커밋 HEAD의 Quick/원격 CI 실제 결과·전체 SHA는 PR Validation에 기록하며 결과를 확인하기 전 완료로 기록하지 않는다.

### PR #52의 최종 Quick 및 CI 보정

- 커밋 `db5a41baa0b776ac9313821d3173c57a97d440b4`의 첫 로컬 Quick은 NPC·개인 메시징 성공 후 기존 시체 보호 요청에 대상 없음이 반환되어 종료 1이었다. 시체의 단축 수명은 10초이며 서버 예외는 없었다. 코드·설정·타이머·assertion 변경 없이 동일 HEAD 재실행은 전체 성공(종료 0, 109.732초)했다. 두 실행 모두 플레이 DB 해시·mtime·크기는 불변이며 실패 격리 DB/로그는 보존했다. 단축 관찰 창의 지연 가능성은 재발 시 별도 진단한다.
- 이 성공 뒤 Push하고 [PR #52](https://github.com/wonmin82/primal-zone/pull/52)를 생성했다. [최초 CI 38059757263](https://github.com/wonmin82/primal-zone/actions/runs/38059757263)의 Smoke는 새 대화 시나리오 성공 뒤 기존 물리 전리품 배정 assertion에서 실패했다. 기존 검사는 모든 드롭의 배정자를 첫 참가자로 가정했으나 자원·special 독립 드롭은 두 아이템을 만들 수 있고 실제 규칙은 파티 가입 순서대로 번갈아 배정한다.
- `scripts/smoke.py`의 기대값을 물리 entry 순서별 round-robin으로 정정했다. 파티원의 회수 권한·보호 상태 assertion과 실제 outsider 거절·부분 칩 분배는 유지한다. 게임 드롭·배정·가격·타이머 코드는 변경하지 않았다.
- `uv run python scripts/dev.py test tests.test_loot.LootTests.test_party_round_robin_delivers_to_assignees tests.test_loot_entities.LootEntityTests.test_explicit_native_generation_reuses_round_robin_and_currency_allocation --parallel 1`: 두 아이템을 확정 드롭하는 기존 legacy/native 검사 2개 성공(종료 0, 5.860초). 새 커밋의 Quick 성공 전 추가 Push하지 않으며 최신 원격 CI 결과는 PR Validation에 확정한다.
- 최초 원격 전체 `test`는 순수 223개 성공, 통합 687개 중 685개 성공·2개 실패(456.009초, 종료 1)였다. 의무관·정산관의 기존 웹 버튼 기대값에 신규 말 걸기 버튼이 없었다. 새 버튼을 정확한 기대 목록에 포함하고, 정산 검사는 마지막 버튼이라는 위치 가정 대신 실제 교환 명령을 선택했다. 기존 칩·자원 상태 검사와 먼 방의 비공개 서비스 노출 금지 검사는 유지했다.
- `uv run python scripts/dev.py test tests.test_medical.MedicalCommandsTests.test_web_presentation_and_distant_privacy_use_real_objects tests.test_settlement.SettlementWorldTests.test_server_actions_resource_snapshot_and_settlement_push --parallel 1`: 실패 영역 2개 재검사 성공(종료 0, 9.779초). 새 테스트 커밋 HEAD의 Quick과 원격 전체 CI를 다시 확인한다. 로컬 전체 회귀는 실행하지 않았다.

### 추가 수동 확인 범위

#47의 자동 검사는 말/작은따옴표·에게 미발견 공개 fallback·복수/잘못된 번호 오류·300자/제어문자·문맥/만료/이동·원문 동일/수신자별 강조·조회 무부작용·행동 원자성·토큰·22개 NPC·비공개 메시지/차단/최근 상대·실제 CmdSet page/tell/whisper 제거·v13 원본 보존/묶음/간접 참조/충돌/멱등성을 확인한다. Quick은 실제 WebSocket으로 임무 조회·선택 토큰 수락·공개 fallback·개인 메시지/답장/차단과 기존 공유 전투/전리품을 연결한다.

실 브라우저·OS 한글 IME·Tab/키보드/시각·좁은 화면·복수 플레이어/세션 경합·장기 서버 재시작·Cross-Issue 도움말/UI 종단 간 검증과 최종 통합 회귀는 #50에서 추가 수행한다. 해당 수동 검사는 이번 로컬 자동 검사/CI 성공으로 대신하지 않는다. #48 기능은 구현하지 않는다.

## PR #43 README·플레이 가이드 최종 문서 검증 (2026-10-10)

아래는 [PR #43](https://github.com/wonmin82/primal-zone/pull/43)의 병합 전 문서 마감 기록이다. README는 204줄의 진입점, [gameplay](gameplay.md)는 494줄·15개 주제의 공식 플레이 안내다. 현재 개인 줄임말 v1.14·프로필 v11, 데이터 보존/migration·네트워크 보안·지원 환경 안내와 원본 유효 정보의 보존 위치를 대조했다. 이전 실행의 실패·미실행·당시 정책은 아래 historical 기록에 유지한다.

| 검사 | 실제 확인 결과와 근거 |
| --- | --- |
| Markdown 문법·렌더링 | 일회성 문서 검사와 `gh api markdown`으로 PR 변경 Markdown 10개의 제목·표·코드 fence 렌더링 확인 성공. 마감 기록 추가 후 다시 검사했다. |
| 상대경로·내부 링크 | 저장소 Markdown 48개 전체의 상대 링크 372개·앵커 링크 118개 검사 오류 0. README·gameplay 내부 링크 및 installation·game/README 등 다른 문서의 진입 링크도 포함한다. |
| GitHub 자동·명시적 앵커 | `fa8d6ff458c9de543650ac5c213430300b0bdd6b`의 GitHub Contents API HTML에서 README 자동 ID 11개·명시적 ID 17개와 gameplay 자동 ID 29개 확인 성공. 마감 변경에서 두 파일은 불변이다. 전체 문서 실제 HTML 추가 검사에서 기존 playtest 제목과 명시적 ID의 충돌 1건을 발견해 중복 명시적 앵커만 제거했다. 동일 ID의 자동 제목 앵커와 과거 본문·외부/내부 참조는 유지하며 수정 후 중복·충돌을 다시 검사했다. |
| 기존 README 호환성·의미 | 원본 주요 앵커 21개 보존. 상세 항목 13개의 앵커·항목 이름·정확한 가이드 절 링크가 같은 표 행에 있고, 나머지 명시적 앵커 4개는 관련 제목 바로 앞이다. P2/P3 해결 완료, `#개발`과 `#개발-및-테스트` 모두 개발·테스트 시작 위치다. |
| 정보·문서 역할 보존 | 원본 주요 절의 유효 정보는 [보존 표](CODEX_TASK_STATE.md#원본-readme-정보-보존-대조)에서 README 유지·gameplay 이동·상세 문서 연결·정정·중복 통합으로 확인한다. 앵커 보완 전후의 기존 본문·제목·명령·수치·링크는 동일하다. |
| 주요 명령 예시·구현 | 이전 `a42a794de015cce49925fc61129ac52a4eb8c3b0`에서 구현·기존 테스트 정적 대조와 DB 없는 순수 helper 확인 21개 그룹 성공. 첫 사냥/임무 경로·가격·회복/전리품/환경·등록 명령/Exit·CLI, README/가이드 코드 블록 안의 명령 예시 15개/38개와 줄임말 예시 4개를 대조했다. 이후 코드·해당 본문이 동일해 재사용하며 실제 서버 명령 실행이나 이번 새 게임 테스트로 표현하지 않는다. |
| 변경 범위·diff | 이번 마감은 CODEX_TASK_STATE·playtest만 수정했고 PR 전체는 Markdown 10개다. 게임 소스·콘텐츠·테스트 assertion·DB schema·CI·의존성 변경 없음. `git diff --check` 통과. |

문서 검사는 저장소에 추가하지 않은 ignored 임시 Python 도구로 수행했다. `fa8d6ff` 시점의 링크 수는 상대경로 367개·앵커 115개였으며, 마감 기록의 링크 추가 후에는 전체 오류 여부를 다시 확인했다. 브라우저 클릭·화면·실제 OS IME와 로컬 `check`·전체 게임 테스트·Quick/Full smoke·정적 수집은 문서 전용 변경으로 미실행했다. 실제 서버·지원하지 않는 운영 환경을 새로 검증했다고 주장하지 않는다.

확인된 기존 source `fa8d6ff`의 [GitHub Actions 38026673678](https://github.com/wonmin82/primal-zone/actions/runs/38026673678)는 코드 검사·`test --parallel 2`·smoke 성공이다. 이 결과는 마감 문서 커밋 이전 HEAD에 한정한다. 새 마감 HEAD의 CI 성공과 병합 후 main CI는 [PR #43 Validation](https://github.com/wonmin82/primal-zone/pull/43) 및 최종 보고에서 각각 확인하며, 성공 확인 전에는 병합하지 않는다. 현재 확인된 미해결 문서 문제는 없다.

## 현재 안내와 PR #42 병합 결과

플레이 방법은 [플레이 가이드](gameplay.md), 현재 자동 검사 명령은 [6절](#6-자동-테스트-실행)을 따른다. 개인 줄임말 v1.14의 현재 저장 프로필은 [v13](command-shortcuts.md#프로필-v13의-npc-대화-이전)이다. Issue #46의 Push/PR 업데이트 전에는 [전체 로컬 CI 정책](#issue-46-pr-51-리뷰-후-검증-정책-2026-10-10)을 추가로 적용한다. 아래 과거 실행의 버전·가격·미실행 결과를 현재 안내로 해석하지 않는다.

[PR #42](https://github.com/wonmin82/primal-zone/pull/42)는 2026-10-10 12:49:53 KST에 merge commit `f50d940d6222e73eda4e5404c312d61b134f1ad4`로 병합되었다. 최종 문서 HEAD `ac1130c5d1f8d5f510799cc4921e2126b8fcdea1`의 [CI 38021535424](https://github.com/wonmin82/primal-zone/actions/runs/38021535424)와 병합 main의 [CI 38021936000](https://github.com/wonmin82/primal-zone/actions/runs/38021936000)는 성공했다. 2026-10-10 GitHub 조회로 재확인한 기존 결과이며 이번 문서 정리에서 게임 검사를 새로 실행한 결과가 아니다. 소스 브랜치의 로컬·원격 삭제도 완료 상태다.

## PR #42 최종 문서 Closeout 검증 (2026-10-10)

이 절은 병합 전 Closeout 시점의 기록이다. 당시의 후속 CI 확인 계획은 위 병합 결과로 완료되었으며 실행 수치·실패·미실행 이력은 그대로 보존한다.

- 시작 source `baf817213a1436a8d6367e4fe67cd6609f1fdeb4`와 base `f09c40f4ef9cee9390ddff93bbb01c5845df5ba5`를 원격에서 재확인했다. 예상 밖 커밋·미해결 리뷰 스레드는 없다. v1.14 현재 계약·도움말·프로필v11과 README·architecture·command-shortcuts·text-examples·progression·작업 상태를 대조했다.
- 최종 방어 테스트 HEAD의 [Game checks 38020408849](https://github.com/wonmin82/primal-zone/actions/runs/38020408849)는 순수215개/1.276초·통합665개/414.740초 PASS, check PASS, Quick44.298초 PASS다. 아래 관련88개 로컬 결과와 합산하지 않는다. 문서 HEAD의 CI와 병합 후 main CI는 PR Validation 및 최종 보고에서 별도로 확인한다.
- 브라우저·실제 한글 IME·Telnet은 사용자가 이번 Closeout 요청에서 수동 확인 완료로 알려 주었다. Codex 자동 테스트·WebSocket 결과 또는 이번 직접 수동 실행으로 기록하지 않는다. 당시 미검증 기록은 아래에 그대로 유지한다.
- 이번 수정은 문서만 포함한다. 숨겨진 helper 반환의 사후 탐지와 명시적 완료 미보장의 사전 차단을 구분하고 동적 처리기 회귀를 개발자 계약에 반영했다. 로컬 게임 검사·Quick/Full·브라우저·정적 파일 수집은 반복하지 않는다. Full의 신규 성공 결과는 없다.
- 문서 검사: README와 docs의 Markdown23개·상대 링크/앵커270개·code fence·기재한 소스 경로를 확인했고 오류0이었다. `git diff --check` PASS이며 변경 파일은 문서5개뿐이다.

아래는 각 실행 시점의 historical 검증이며 실패·기대값 보정·미실행 기록을 소급 변경하지 않는다.

## PR #42 최종 방어 테스트 보강 (2026-10-10)

기준 HEAD `37f9fe9c2bda0f5df0fbad5daed29ca911d67a6e`, branch `codex/shortcut-v114-lazy-execution`. 실행 구현·정책은 변경하지 않고 `tests.test_command_shortcuts`에 두 회귀 메서드를 추가했다. 아래 기존 리뷰 결과는 당시 검증 이력으로 유지한다.

- 앞선 명령이 custom `CMD_MULTIMATCH`를 추가/교체하고 post Deferred 완료 후 실제 두 후보를 만나는 조합을 검사한다. 완료 계약 검사에 전달된 새 핸들러 타입까지 확인하며 custom `func()`·일반 후보·Sequence 후보 미실행, 앞선 프로필 변경 보존, FINISHED·출력 깊이0·간접 최종 프롬프트1회를 검증한다. 직접 입력은 갱신된 custom 핸들러를 호출한다.
- 명시적 완료 미보장False helper의 부작용 전 차단은 기존 테스트를 재사용한다. 새 테스트는 숨겨진 helper가 Deferred/generator/coroutine을 실제 반환했을 때의 방어 중단·이전 귀환 보존·출력/컨텍스트 정리와 늦은 Deferred 완료 후 미재개를 검사한다. helper 자체는 이미 호출되었음을 검증하여 사전 탐지로 오인하지 않으며 generator/coroutine 본문은 실행하지 않는다. 메타데이터 없는 별도 비동기 작업을 모두 정적으로 알아낸다는 보장은 없다.
- 새 두 메서드 최초 실행: `scripts/dev.py test tests.test_command_shortcuts.CommandShortcutsTests.test_dynamic_custom_multimatch_addition_and_replacement_stop_indirect_execution tests.test_command_shortcuts.CommandShortcutsTests.test_hidden_helper_return_types_stop_queue_after_runtime_detection --parallel 2`, 2개/7.682초 PASS. 이후 직접 custom 시스템 명령의 프롬프트 기대를 추가한 관련88개 실행에서 동일 메서드의 두 subcase가 실패했다(71.902초). bare `Command`의 시스템 경로는 프로젝트 PromptLifecycle을 거치지 않는 기존 동작이었다. 직접 경로의 정확한 기대를0회로 정정하고 간접1회·출력 깊이·핸들러/후보 미실행 assertion은 유지했다. 실제 갱신 핸들러 선택 확인을 보강한 해당 메서드 재실행: 1개/6.924초 PASS.
- 최종 `scripts/dev.py test tests.test_command_shortcuts tests.test_prompt --parallel 2 --reverse`: 88개/79.780초 PASS(runner96.716초), failure0/error0·DB teardown 포함 exit0. 명시적 완료 미보장False·Deferred pre/post·progressive·세션 종료/늦은 callback·잠긴 명령 우선권·부분 실행·깊이/실행량·프롬프트 기존 회귀도 함께 검사했다. 선별 실행 수를 이 결과에 합산하지 않는다.
- `scripts/dev.py check`, `git diff --check`: PASS. 명령은 저장소 루트에서 `.venv\Scripts\python.exe -X utf8`로 실행하며 `settings_test`의 격리 DB를 사용한다. 테스트를 건너뛰거나 실제 플레이 DB를 초기화하지 않았다.
- 실행 코드·JS·밸런스·저장/이동 정책 변경이 없어 로컬 전체 테스트·Quick/Full·브라우저·Telnet은 반복하지 않는다. 새 최종 HEAD의 전체 test/smoke CI는 PR Validation에서 별도로 확인한다.

## PR #42 치환·선택 경계와 도움말 리뷰 검증 (2026-10-10)

기준 source `18f61fb7f453ae263a029a369ceab151deee90ac`, main `f09c40f4ef9cee9390ddff93bbb01c5845df5ba5`, branch `codex/shortcut-v114-lazy-execution`. 아래는 이번 리뷰 수정 코드의 새 검사 결과다. 제거된 도움말 commit은 복원하지 않았고 기존 실행 이력은 아래에 보존했다.

### 재현·보정·재검증

1. 원본2,000자(`$*`1,000회)와 호출 인자2,000자로 약200만 자 치환을 만드는 경계를 재현했다. 수정 전 순수 두 검사에서 크기 초과 거절 누락1FAIL·새 지연 API 부재1ERROR였다. `BoundSegment`의 예상 길이·축적 중 검사와 세그먼트별 지연 치환으로 수정하고 순수 줄임말17개/0.101초 PASS를 확인했다. 최종 순수 회귀에는 `tracemalloc`으로 이 입력의 치환 준비·거절이 128KiB 미만인 검사도 포함한다.
2. P1 실제 dispatcher4개/14.940초 PASS: 대용량 결과가 parser에 전달되지 않음, 앞선 귀환 후 다음 치환 실패의 부분 실행, 중첩·전역 변환·깊이5, 10회 실행 뒤11번째 중단·최종 합계1,000/1,001자 경계. 전체 profile 불변과 완료된 이동의 보존을 함께 검사했다.
3. 초기 다중 후보 fixture는 Evennia의 동일 별칭 교체 때문에 실제 다중 매칭을 만들지 못했다. `allow_duplicates=True`와 별도 Command identity를 사용해 진짜 후보 두 개를 구성한 뒤, 수정 전 사용자 정의 multimatch `func()`가 호출되는1FAIL/8.532초를 재현했다. 기본 후보 안내의 구현 identity를 검사하고 안전한 선택·완료를 확인할 수 없는 간접 핸들러를 실행 전에 거절하도록 보완했다.
4. P2·도움말 선별10개에서9PASS/1FAIL(15.933초)을 확인했다. 실패는 기본 후보 안내가 실제 key 대신 입력 별칭의 `겹침-1`·`겹침-2`를 표시하는 기대 차이였다. 실제 안내를 기대하되 후보 미실행·다음 명령 계속·위치 assertion을 유지한 뒤 기본/동적 다중 후보2개/9.472초 PASS를 확인했다.
5. 명시적인 완료 보장False의 간접 비동기 helper는 `func()`·helper 모두 호출되지 않는다. 기존 동기 명령·pre/post Deferred 순서와 세션 종료 후 늦은 callback 중단을 재검증했다. 숨겨진 helper 작업의 범용 정적 탐지는 지원한다고 주장하지 않는다.
6. 네 편의 도움말의 실제 dispatcher 출력·섹션 순서·semantic 명령 강조·ANSI 제거 후 내용과 일반 공격/보기/상태·입력/편의 분류의 기존 형식을 검사했다. 관련 통합102개/89.535초 PASS이며 전체 실행으로 재합산하지 않는다.

### 실행 명령과 결과

명령은 저장소 루트에서 `.venv\Scripts\python.exe -X utf8`로 실행했다. 테스트는 `settings_test`의 격리 DB를 사용했고 Django DB 검사 두 실행을 겹치지 않았다.

- `-m unittest world.test_command_shortcuts` (`PYTHONPATH=game`): 순수17개/0.101초 PASS. 이후 추가한 메모리 assertion은 최종 전체 순수 검사에 포함한다.
- `scripts/dev.py test`의 P1 직접 영향4개: PASS/14.940초. 반복 변수·중첩·전역·11번째·문자열 누적 한도 메서드를 지정했다.
- `scripts/dev.py test`의 다중 후보/동적 CmdSet2개: PASS/9.472초. 정상 후보 선택과 간접 새 묶음 차단·사용자 입력 대기 차단을 함께 검사했다.
- `scripts/dev.py test tests.test_command_shortcuts tests.test_shortcut_help tests.test_prompt tests.test_vocabulary tests.test_exit_policy --parallel 2 --reverse`: 통합102개/89.535초 PASS(runner102.928초).
- `scripts/dev.py check`: PASS.
- `scripts/dev.py test --parallel 2`: 순수215개/4.445초·통합663개/807.136초 PASS(runner820.507초), failure0/error0·DB teardown 포함 exit0. 기준 코드는 위 두 리뷰 수정 commit이며 이후 변경은 문서-only다. 이 전체 수에 선별 테스트 수를 합산하지 않는다.
- `scripts/shortcut_smoke.py`: 격리 실제 Portal/Server·WebSocket35단계/93.787초 PASS. 네 상세 도움말·일반 도움말·대용량 거절을 추가하고 기존 관리/변수/순차 부분 실행/Exit/전체 삭제/restart/relogin도 검증했다. 성공 fixture를 정리하고 소유 프로세스를 종료했으며 플레이 DB fingerprint는 전후 동일했다. 도구가 ignored `work/shortcut-v114/live-shortcuts.json`에 실행 근거를 저장한다.
- 문서23개·상대 링크/앵커267개·code fence 오류0, `git diff --check` PASS. 실제 한도·실행 명령·개발자 계약과 출력 예시를 대조했다.

### 수동 검증 경계

WebSocket으로 수신한 실제 도움말 본문은 [출력 예시](text-examples.md#편의-상세-도움말-실제-출력)에 옮겼다. 자동 semantic/ANSI 검사는 색상을 제거해도 섹션·명령을 이해할 수 있는 텍스트를 확인한다. 실제 브라우저·모바일 폭·OS IME·수동 Telnet은 이번 작업에서 확인하지 않았다. JS/CSS/정적 자산을 바꾸지 않았고 Full production timing은 영향이 없어 반복하지 않았다. 임의 helper의 비동기 완료는 [개발자 계약](architecture.md#새-명령의-완료-계약)과 별도 회귀로 보호해야 한다.

이후 최종 문서 HEAD의 CI는 [PR #42 Validation](https://github.com/wonmin82/primal-zone/pull/42)에 기록한다. 아래 최초 v1.14 구현 기록의 실패·수치·미검증 항목은 당시 사실로 유지한다.

## 개인 줄임말 v1.14 검증 기록 (2026-10-09)

기준 main `f09c40f4ef9cee9390ddff93bbb01c5845df5ba5`, branch `codex/shortcut-v114-lazy-execution`. 아래는 이 branch의 미커밋 구현 전체를 사용한 검증이며 최종 커밋 CI는 PR에서 별도로 대조한다. 과거 작업의 prefix 관리·리스트 저장·사전 확장 결과를 소급 변경하지 않는다. 현재 사용법은 [줄임말 계약](command-shortcuts.md)을 따른다.

### 시행착오와 수정

1. 순수 새 파서 9개/0.068초 PASS 후 기존 리스트 기대값 두 건을 신규 문자열 정책으로 보정했다. 기존 경계·순서·게임 진행 보존 assertion은 유지했다.
2. 초기 22개 통합의 잔여 MAX_COMMANDS 참조 ERROR를 새 순차 한도 테스트로 교체했다. 관리/저장 targeted 7개/10.009초 PASS.
3. 실행기 통합에서 실제 `확인` 명령과 테스트용 개인 이름의 충돌을 발견해 fixture 이름을 바꿨다. 엔진 전치형 매칭이 최상위 묶음을 먼저 잡는 경우는 `해`의 기존 묶음 선택 경계로 수정했다. 동적 instance hook의 프롬프트 래퍼 우회도 원본 hook 보존으로 수정했다.
4. 로그아웃 fixture의 SESSION_HANDLER.disconnect Mock을 실제 소유 세션의 종료 경로로 대체했다. 동적 CmdSet 제거는 엔진의 key 경로를 사용하고, 동일 identity로 함수만 바꿀 때의 엔진 merge cache 대신 실제 새 CmdSet identity로 progressive 전환을 검증했다. 캐시/라이브러리를 monkeypatch하지 않았다.
5. 관련 87개/76.168초 PASS. 엔진 help paging 거절 검사에서 선택 전 session 미설정 ERROR를 실행 컨텍스트의 실제 session으로 보정한 뒤 해당 1개/4.785초 PASS.
6. 첫 전체 실행은 순수 212개 중 성장 마이그레이션의 구형 리스트 기대 1FAIL로 통합 전 중단했다. 기대 형식을 v11 문자열로 바꾸고 성장/재화/방문 보존 검사는 유지했다. 전체 결과를 성공으로 소급 기록하지 않는다.
7. 실제 WebSocket 첫 실행은 관찰 출력에 없는 단어 `관찰`을 기대해 실패했다. 실제 목적지 설명을 검사하고 위치 불변 assertion은 유지했다. 후속 26단계 PASS/114.739초: 등록·치환·스냅샷·순환 전 귀환·계단/Exit·삭제 출처·재시작·재로그인. 실패 fixture 로그는 ignored work 경로에 보존했다.
8. dispatcher helper 재진입이 직접 입력으로 승격되지 않도록 ContextVar 출처를 보강했다. 별개 직접 입력은 비동기 실행 중에도 정상 허용하며 최초 개인 snapshot을 유지한다. 실행/프롬프트 72개/67.968초, 순수 관련 40개/0.237초 PASS.

9. Windows 병렬 DB 검사 두 실행을 겹쳐 clone 파일명 `default_1.sqlite3` 정리 충돌이 발생했다. 해당 전체 run은 본문 643개 PASS였지만 teardown ERROR/exit1이므로 성공 근거에서 제외했다. 검사 실행을 직렬화한 후 전체 run을 새로 수행했다. 플레이 DB를 삭제하거나 초기화하지 않았다.
10. 자체 리뷰에서 인스턴스 bound hook의 실제 실행 객체 바인딩과 엔진 trim 전 제어문자 보호를 보완했다. 해당 targeted 3개/5.536초 PASS. 마지막 완료 계약의 bare async hook·엔진 batch 재확장 차단·인자형 전역 예약은 관련 suite로 별도 검증한다.

11. 방향 인자를 사용하는 줄임말과 인자를 허용한 미관리 custom Exit의 경계를 재현했다. 일반 Evennia Exit는 이미 무인자 arg_regex로 구분되지만 custom Exit는 공통 인자 거절 뒤 개인 호출도 숨겼다(재현 1FAIL/4.455초). 유효한 후치형 개인 호출은 선택하되 실제 Exit hook에는 인자를 보내지 않도록 보정했다. 무인자 이동·traverse 제한·추가 인자 무변경은 함께 검사한다. 초기 fixture의 cmd lock 변경은 엔진 cmdset 캐시와 구분해 live traverse lock으로 검사했다.

12. 마지막 관련 suite 105개/54.450초에서 batch 차단 안내 기대 1FAIL을 확인했다. 후속 단독 실행에서 두 번째 batch fixture의 사후 `locks` 문자열 변경이 lockhandler를 갱신하지 않는다는 점도 확인했다. 생성자에 테스트 권한을 지정하고 실제 거절 안내를 검사한 뒤 해당 1개/4.406초 PASS다. 파일 로드·실행 전 차단과 위치 불변 assertion을 유지했고 최종 전체 회귀에 포함했다.

13. 첫 PR HEAD `6ca95b2f1a48237398818d5188bea2664a8c943a`의 Game checks37932812711은 check/test/smoke SUCCESS(순수213개/1.276초·통합651개/419.500초)다. 대기 중 자체 리뷰에서 인자 없는 정확한 다단어 행동 별칭이 개인 fallback으로 선택되는 사례를 발견했다. 잠긴 `여러 단어`가 개인 `단어`의 채팅을 보내는 1FAIL/4.739초를 재현한 뒤 실제 다단어 별칭의 정확한 입력도 lock 검사 전 선택하도록 수정했다. 인자 없음/있음·묶음·잠긴 명령을 포함한 관련106개/52.885초(runner62.295초) PASS 후 최종 전체 회귀를 다시 수행했다. 다음 항목에서 실제 실패/보정 결과를 구분한다. 이전 HEAD CI를 추가 수정 HEAD의 성공으로 대체하지 않는다.

14. 추가 전체 run의 대각선 보기 1FAIL은 184ms 사이 정상 10초 회복 경계를 넘은 fixture였다. 동작·방문·자원 회귀는 관측되지 않았고 생산 회복/관찰 코드는 바꾸지 않았다. 전체 profile 비교에서 필드를 제외하거나 sleep/retry를 넣지 않고 관찰 시각만 고정했다. fixture만 변경한 뒤 실패 영역 및 공통 parser 관련117개/63.655초를 통과했고 최종 HEAD의 GitHub 전체 검사 결과를 PR에 기록한다. 로컬 실패 run을 PASS로 소급 변경하지 않는다.

### 요구사항별 검증 근거

| 영역 | 구현·회귀 근거 |
| --- | --- |
| A 저장·문법 | 문자열/내부 공백/후치형/도움말/100~101개/2000자/조회 저장 없음 |
| B 변수 | 위치1~9·전체·이스케이프·최장 오류·연속성·부족/초과·반복/혼합·행동 변경·재치환 금지·인자 상한 |
| C 선택 | 실제/잠긴/다단어 명령 우선·이동 전후 CmdSet·같은 선택 인스턴스·미선택 오류 정의 격리 |
| D 실행량 | 형제 반복/조상 순환·깊이5/6·10/11·엔진/관리/채팅/Exit/unknown·1000/1001자·부분 실행 |
| E 묶음·관리 | 새 묶음 선택 금지·콤마 채팅·단일 정의 내부 등록·콤마 정의 직접 등록·간접 전체 삭제 출처 |
| F 세션·프롬프트 | 캐릭터/두 세션 중복·일반 입력·진짜 logout·unpuppet·세션 제거·늦은 callback·오류 정리·최종 prompt |
| G 완료·오류 | 동기/비동기 pre/post·generator/coroutine/Deferred func/위험 helper·동적 progressive·일반 오류 계속·치명 오류 중단 |
| H 구형 데이터 | v7~v11·safe/unsafe 리스트·잘못된 store/key/value·casefold 충돌·역사적 이름/어휘·bounded 조회·진행 불변 |
| I 전체 삭제 | 요청/만료/fingerprint/직접 one-shot/간접 pending 불변/혼합 clear/빈 dict/캐릭터 격리/logout·restart |

사용자 정의 명령의 숨겨진 별도 대기는 완료 보장 metadata로 금지해야 한다. 일반 Python 함수의 모든 별도 작업을 증명하지 않는다. `look 도움`은 실제 엔진 `look`이 우선해 기획의 예시 변환과 양립하지 않으며 실제 명령 우선 계약을 유지한다. 브라우저 실제 조작·OS IME는 미검증이다.

### 최종 검사

- `scripts/dev.py check`: 다단어 추가 수정 후에도 PASS.
- 다단어 별칭 보강 후 전체 회귀: 순수213개/2.523초 PASS, 통합652개/580.477초(runner590.322초) 중 대각선 보기 fixture 1FAIL. 전체 성공으로 기록하지 않는다. 차이는 recovery.updated_at 1791551049.8376234→1791551050.0214572와 boundary 1791551040→1791551050뿐이었다. 정상 회복 경계와 무관한 관찰 불변 테스트의 시간을 기존 EnvironmentTests 패턴으로 고정하고 전체 profile assertion은 유지했다. fixture 수정 후 방향/파서/줄임말/프롬프트/Exit 관련117개/63.655초(runner73.598초)와 check PASS. test-only 시각 고정 뒤 로컬 전체 검사는 반복하지 않고 최종 HEAD의 GitHub 전체 검사로 대조한다.
- `scripts/dev.py test --parallel 2`: 다단어 추가 보강 전 순수213개/2.632초·통합651개/613.216초(runner623.737초), total864개, failure0/error0, teardown 포함 exit0 PASS. 마지막 관련105개 중 batch fixture/안내 기대 실패1건은 해당 단독1개/4.406초를 통과한 뒤 이 전체 run에서 재검증했다.
- `scripts/dev.py smoke`: Quick PASS/137.657초. 공유 전투·전리품·상점·실제 회복 경계·재로그인·prompt를 검증했다.
- `scripts/shortcut_smoke.py`: 실제 격리 Portal/Server·WebSocket 26단계 PASS/114.739초. 재시작·재로그인 후 문자열 정의 유지 및 pending 무효를 확인했다.
- `node --check game/web/static/webclient/js/primal.js`: PASS. `node --test scripts/tests/test_web_prompt.cjs`: 10 PASS/889.0218ms.
- 두 실제 서버 검증 뒤 raw 제어문자·instance hook·custom Exit/관리 경계를 보강했다. 기존 정상 입력 경로·Harness·게임 타이머는 동일하여 해당 실제 서버 결과를 그 범위의 근거로 재사용하고 보강 사항은 직접 회귀·최종 전체 검사로 확인했다.
- Markdown23개/상대 링크·앵커262개/fence 오류0, 기존 링크 audit226개·git diff --check PASS. 최신 커밋 GitHub CI는 PR Validation에서 대조한다.
- 일반 플레이 DB의 SHA256/mtime_ns/size 동일. 두 smoke 성공 후 소유 프로세스·임시 DB 정리 완료.
- Full/브라우저/OS IME/정적 파일 수집: UI·asset·balance·production timer 변경이 없어 미실행. 이번 WebSocket 자동 입력은 실제 IME 검증을 대신하지 않는다.

## PR #41 — 최종 문서 Closeout (2026-10-09)

리뷰 수정 HEAD `e2d2ca4f275cae90e79d2de317128579892f5e46`에서 [Game checks 37811678991](https://github.com/wonmin82/primal-zone/actions/runs/37811678991), event=pull_request, check/test/smoke SUCCESS를 확인했다. 순수206개/1.179초·통합606개/372.269초·Quick51.634초 PASS다. 기존 local 전체 회귀와 리뷰 수정 후 Quick 결과는 아래 기록을 그대로 유지한다.

문서 Closeout은 현재 구조·명령·공개/권한 정책을 코드와 대조하고 줄임말 문서의 엔진 매칭 후 공통 Exit 검사 설명 및 본부 설계의 최신 리뷰 검증 링크를 보완했다. Room/Exit identity·저장 데이터·코드·밸런스는 변경하지 않았다. 문서만 바뀌므로 local 전체 테스트·Full·브라우저·정적 파일 수집은 반복하지 않는다. 문서 링크/앵커/fence·콘텐츠/Room ID·파일 경로·git diff --check를 확인하고 최종 HEAD의 CI는 PR Validation에 기록한다. 병합 SHA·main CI·브랜치 정리는 실제 병합 뒤 최종 보고에 남긴다.

아래 재현 실패·fixture 보정·기존 Full 관찰 경계 실패와 실제 브라우저 결과는 해당 실행 기준의 historical 기록이다.

<a id="pr-41-exit-review-2026-10-09"></a>

## PR #41 — 출구 공개·권한·인자 경계 리뷰 수정 (2026-10-09)

기준 HEAD `c4ae058265137d164f5e88e1506df7b7fc4af4f8`, branch `codex/room-exits-interface`, base main `52d5abb9be43a49bb76bd233a1f0561821b346b3`에서 같은 PR을 수정했다. 아래 통합 개편 결과는 리뷰 수정 이전의 historical record다. 현재 공개/권한/인자 계약은 architecture와 headquarters-redesign을 따른다.

- P2-1: 방문한 이름과 현재 이동 권한을 분리했다. 목적지 view 권한이 허용하면 출입증 상실·임무/Exit 제한 뒤에도 알려진 이름을 유지한다. 미방문 목적지는 접근·cmd/traverse·can_observe_through를 통과해야 공개하며 Exit view 제한은 출구를 숨긴다. 실제 전초 출입 후 출입증 제거·지도/출구 조회와 임무 gate·명시적 view lock·관찰 hook 미호출·DB 전체 rows 불변을 검사했다.
- P2-2: 엔진과 같은 생성된 Exit Command의 access()로 cmd 권한을 읽고 traverse·시설/출입증/임무·전투 우선순위를 유지했다. cmd:false 및 traverse:false에서 실제 명령 거절·DB 불변·웹 exit_details can_move=False·수직 X warning을 검사했다. 읽기 전용 조회는 CmdSet을 저장하지 않는다.
- P3-1: Evennia 기본 DefaultExit는 기존 arg_regex로 이미 인자를 거절했다. 인자를 허용하도록 확장한 Exit는 거부 경계가 없었으므로 parser의 엔진 매칭 결과 is_exit 표식으로 hook/회복 정산 전에 거절했다. 프로젝트 전용 ExactExitCommand 검사는 제거했고, 모든 Exit prompt는 정산을 실제 이동 transaction에 맡긴다. 미관리 프로젝트 Exit·직접 DefaultExit·permissive custom Exit의 이름/영문 alias·개인/묶음·한글 단축어, 정상 인자 없는 이동과 후치형 보기/채팅을 검사한다. custom at_pre_cmd의 DB mutation도 잘못된 인자에서는 실행되지 않음을 확인했다. 객체/typeclass를 변환하거나 라이브러리를 수정하지 않았다.

재현4개/10.088초는 실패7건(subtest 포함)이었다. 방문한 전초 이름의 미탐사, cmd 제한의 이동 가능 표시, custom Exit의 잘못된 인자와 북 보기 실제 이동을 확인했다. 수정 후 첫 targeted9개/12.999초는 같은 fixture의 lock 조합 변경 뒤 이전 합성 CmdSet을 재사용해 정상 이동1건이 실패했다. fixture의 생성 CmdSet과 합성 cache 갱신을 명시한 뒤 관련96개/75.985초(runner85.631초)가 통과했다. 전체 profile/DB·권한 assertion은 유지했다. 최초 check의 새 테스트 import 정렬1건도 수정한 뒤 check PASS다.

- 최종 local 전체 회귀: 순수206개/2.899초·통합606개/546.110초(runner557.102초), failure0/error0 PASS.
- `scripts/dev.py check`: PASS. `node --check game/web/static/webclient/js/primal.js`: PASS. `node --test scripts/tests/test_web_prompt.cjs`: 10개 PASS(239.271ms). JS는 변경하지 않았으며 현재 can_move payload와 기존 disabled/semantic/실제 명령 전송 경로를 함께 검사했다.
- 이번 코드의 `scripts/dev.py smoke`: Quick92.423초 PASS. 실제 공동 전투·partial currency/protection·새 승강기 Exit·상점·재로그인/cleanup, corpse9.106초/respawn11.002초/protection19.150초를 확인했다. 기존 타이머를 변경하지 않았다.
- Full smoke·브라우저·OS IME·실제 모바일 기기·수동 Telnet은 이번 리뷰 수정에서 재실행하지 않았다. lifecycle/timer/harness·월드 구조·UI/JS·입력 composition은 변경하지 않았고 새 권한/공개/인자 경계는 직접 회귀·전체 테스트·Quick로 검증했다. 아래 기존 Full749.938초 및 desktop/390px iframe 결과는 원래 실행 기준의 historical 근거이며 새 권한 사례의 실제 브라우저 성공으로 대신하지 않는다.
- 개발 DB SHA256 `b1318296f505b9b7522fcbdedff7642a06cf055e9de72802198c70e6b8a7f700`·size733184·mtime_ns1790080153765082800 불변. 테스트는 in-memory/격리 DB, Quick는 독립 SQLite·owned process를 사용하고 종료했다. Room52·NPC21명·Entity/권리·방문 데이터·밸런스/schema/Bootstrap을 변경하지 않았다.
- 최종 Markdown23개/상대 링크·앵커254개/fence 오류0 및 git diff --check PASS다. 최신 PR HEAD CI는 PR Validation에 기록한다. GitHub review thread는 시작 시0건이었다. 자동 병합/branch 삭제는 하지 않는다.

## 계단·승강기와 출구 인터페이스 통합 (2026-10-09)

기준 main `52d5abb9be43a49bb76bd233a1f0561821b346b3`, branch `codex/room-exits-interface`에서 Phase A → B를 하나의 PR로 진행한다. Phase A commit은 `4462927a5aaad6aef2c5f35d6abafaf2420e2c75`다. 아래 PR #40/Item System 실행 기록과 과거 이동 명령은 당시의 historical record이며 현재 구조는 [본부 개편](headquarters-redesign.md)과 [architecture](architecture.md#수직-방향과-공통-출구-표시)를 따른다.

### Phase A와 중간 점검

계단 Room 6개를 추가해 본부 52 Room/전체 67 Room을 구성했다. 기존 46 Room ID·승강기 객체·NPC21명·서비스/가격/회복/임무·Entity/권리 계약은 유지한다. 층별 중앙의 계단/승강기와 계단실 위/아래/나가기, 승강기 내부 여섯 층을 실제 Exit로 연결했다. 공용 현재 층·전용 이동 서비스/동적 CmdSet은 제거하고 과거 current_stop Attribute를 읽거나 쓰지 않는다. 모든 Exit는 추가 인자를 거절하며 실제 이동은 같은 atomic 경로에서 방문/권한/전투/commit 알림을 처리한다.

직접 영향 검사: `world.test_elevator world.test_directions world.test_headquarters` 17개/0.499초 PASS. 초기 통합64개에서 옛 Exit/alias/중앙 이동 기대값의 2FAIL/3ERROR를 확인한 뒤 관련48개/116.016초(runner129.073초) PASS. 후속52개 실행에서 빈 Enter의 회복 정산 1FAIL은 NoInput의 기존 정산을 유지하도록 보정했다. 최종 `tests.test_stairs tests.test_prompt tests.test_command_shortcuts --parallel 2 --reverse` 43개/37.674초(runner48.949초) PASS. 잘못된 실제 Exit/줄임말/묶음을 정상 회복 경계100→160에서 실행해 전체 profile 불변을 확인한 추가1개/6.010초(runner16.690초)도 PASS다. Bootstrap/교관/의료/상점·observer/rollback·영속 데이터 테스트를 유지했고 수직 alias 충돌/잘못된 managed typeclass/반복 실행을 보강했다. 초기 순수 명령의 PYTHONPATH 누락은 `PYTHONPATH=game`으로 고쳤다. 실행별 수를 합산하지 않는다.

중간 리뷰에서 실제 Room/Exit 연결·객체 identity·추가 인자·권한·알림 경계를 확인하고 Phase A를 commit한 뒤 같은 branch에서 B를 진행했다. 기존 5줄 formatter는 A에서도 수직 Exit 때문에 좌표 오류가 발생하지 않도록 유지했고 B에서 교체했다.

### Phase B와 실패 보정

`world.exit_presentation`은 실제 Exit·정적 폐쇄·이동 제한·방문/관찰/lock에 따른 목적지 이름을 읽기 전용으로 계산한다. Room 나침반·통합 문구·출구/exits·지도·웹 상태가 이 정보를 사용한다. 미공개 목적지는 이름/ID를 숨기며 원거리 appearance/lifecycle hook을 실행하지 않는다. 회복 경계에서도 DB 전체 rows/profile과 위치·방문·재화·Entity/sequence/runtime 불변을 검사했다. ASCII 3×3 `o/^/v/X`, 수직 제한 전체 warning, 이름 사이 줄바꿈과 ANSI 정렬·출구 정렬·static/credential/quest/combat 우선순위를 검사한다.

순수 diagram3개/0.003초 PASS. 관련 통합 첫5개에서 assertion 이전 fixture 설정이 호출한 push_state Mock 1FAIL은 조회 직전에 reset해 실제 읽기 전용 검사를 분리했다. 후속58개 실행의 옛 제한 방향 semantic 기대 1FAIL과 잘못된 module 이름1ERROR는 실제 direction/warning 정책과 `tests.test_access`로 보정했다. text/access/shop 관련30개/42.986초(runner57.574초) PASS다. 전체 최초 실행은 순수206개에서 옛 고립 상층 graph/8방향 shortcut 기대1FAIL/1ERROR로 중단했고 해당 순수48개/0.609초를 보정 후 통과했다.

다음 전체는 순수206개/3.905초 PASS, 통합602개/738.173초에서 실패13건이었다. 이전 5줄 canvas, 제한을 무시한 콘텐츠 기반 나침반 기대, 전체 Room61개 기대와 JS fixture의 exit_details 누락이었다. 상태 불변/권한 assertion을 완화하지 않고 새 계약으로 보정했다. 실패 범위4개/21.341초(runner36.644초)와 `node --test scripts/tests/test_web_prompt.cjs` 10개 PASS다. JS 회귀는 수직 제한 X의 warning·disabled 버튼·실제 층 이름 전송을 검사하며 prompt/history 경계를 유지한다.

### 최종 자동 검사

명령은 저장소 루트의 `.venv\Scripts\python.exe`로 실행했다. 모든 실패 로그는 ignored `work/exit-interface/`에 보존한다. 아래 수치는 최종 변경 코드의 실제 local 결과다.

| 명령 | 결과 |
| --- | --- |
| `scripts/dev.py check` | PASS |
| `scripts/dev.py test --parallel 2` | 순수 206개/3.745초·통합 602개/751.631초, 통합 runner767.581초 PASS, failure0/error0 |
| `node --check game/web/static/webclient/js/primal.js` | PASS |
| `node --test scripts/tests/test_web_prompt.cjs` | 10개 PASS |
| `scripts/dev.py smoke` | Quick110.350초 PASS |
| `scripts/dev.py smoke-full` | 재검증 Full749.938초 PASS |

Quick는 실제 서버 fresh bootstrap·공동 전투/loot/partial currency·거래·새 승강기 Exit·재로그인/cleanup을 통과했다. 관찰 corpse8.851초/respawn12.908초/protection19.853초이며 기존 Quick 설정10/12/20초는 변경하지 않았다.

Full 첫 실행은 corpse→ground28.497초가 30초 assertion의 하한28.5초를 약2.6ms 벗어나 중단했다. death_seen은 서버 생성시각이 아닌 양쪽 보상 확인 후 client의 시체 관찰시각이므로 관찰 지연 경계 이력으로 기록한다. Production lifecycle defect는 확인되지 않았으며 설정/허용 오차/전투 수치/fixture를 바꾸지 않았다. 실패 DB/로그는 보존하고 owned process를 종료했다. 전체 검사 종료 후 동일 production/smoke 코드 재실행에서 corpse29.051초/respawn43.929초/protection119.044초(설정30/45/120초)로 통과했다. P3 환경/관찰 타이밍 이력을 성공으로 소급 변경하지 않는다.

Full 재검증은 본부 보관/정산/훈련/의료/상점·패배·두 임무와 보스·최종 보고, 실제 Portal/Server 정상 restart/relogin을 확인했다. Shutdown에서 ON 광원 power1800.000→1371.583 정산/OFF/active_light None, 일반 item/tree/주무기 불변을 확인했다. Startup 이후 UUID/quantity/sequence/tree/state 엄격 보존과 profile/party/world·corpse/respawn callback을 확인한다. 공용 elevator state 비교는 제거된 runtime 계약에 맞춰 없앴으며 다른 보관/전리품/시설/clock 검사는 유지한다.

### 실제 브라우저

격리 Full 설정/SQLite·fixture account·owned Portal/Server와 격리 collectstatic을 사용했다. IAB desktop 실제 viewport1280×720에서 다음을 수행했다. 도구의 viewport390×844 설정은 새 탭/reload 뒤에도 적용되지 않았다. 대신 같은 격리 서버의 ignored 검증 wrapper iframe 안에서 실제 게임 페이지 CSS viewport390×844/scrollWidth375를 확인했다. 실제 responsive 렌더와 WebSocket 명령이며 게임 DOM/state를 주입하지 않았다. 실제 모바일 기기 검증과 구분한다.

| 시작/실행 | 관찰 | 판정 |
| --- | --- | --- |
| 대기실 → 남 → 계단 → 위 → 나가기 | 1층 계단^·2층 계단X·2층 중앙 도착, 실제 버튼/연속 입력 정상 | PASS |
| 5층 계단 → 위 | 옥상 계단v, 아래/나가기만 표시 | PASS |
| 계단실에서 출구 / exits | 현재 Room 유지, 세 출구의 목적지/상태 표 출력 | PASS |
| A/B 승강기 동시 입장 → A5층 | A만 5층 중앙, B는 승강기와 여섯 목적지 유지 | PASS |
| B2층 선택 | B만 2층 중앙, A는 5층 유지 | PASS |
| 5층 서쪽 끝 복도 | 북 출입증 필요/남 시설 폐쇄 disabled, 목적지 미탐사, 동만 실행 가능 | PASS |
| reload 후 fixture 재로그인 | 기존 로그인 정책의 출정 대기실·native 장비 보존, 실제 출구 재이용 | PASS |
| 390px frame → 4층 계단 → 위/나가기/승강기 | 실제 5층 이동·여섯 층 버튼·긴 문구 접근, 페이지 가로 넘침 없음 | PASS |
| 다른 실제 관찰자와 같은 계단실 이동 | 실제 출발/도착 알림 표시, 중복 없이 관찰됨 | PASS |

화면 증거는 ignored `phase-a-browser.png`·`phase-b-desktop.png`·`phase-b-narrow.png`다. 콘솔 warn/error는 없었다. 검증 전용 탭/서버는 종료했다. 실제 OS IME·모바일 기기·수동 Telnet 터미널은 미실행이며 ANSI 자동 변환 검사를 실제 터미널 검증으로 표현하지 않는다. 입력/composition 처리 자체는 변경하지 않는다.

### 안전성 / 리뷰 / CI

개발 DB SHA256 `b1318296f505b9b7522fcbdedff7642a06cf055e9de72802198c70e6b8a7f700`·size733184·mtime_ns1790080153765082800은 Quick·실패 Full·성공 Full·browser 전후 동일하다. 실제 개발 DB에 bootstrap/migration을 실행하지 않았다. 현재 content52/전체67 Room·문서 Room ID42개·콘텐츠 오류0을 DB 없이 대조했다. 문서 helper 첫 실행은 보존용 retired ID를 active ID로만 검사해 실패했으므로 허용된 archive ID와 구분한 뒤 통과했다. 최종 Markdown23개 문서/상대 링크·anchor253개/fence 오류0, git diff --check PASS다.

자체 리뷰에서 실제 Exit 이동의 공통 transaction/권한/관찰 경계·일반/수직/특수 인자 거부·readonly 목적지 비노출·identity/미관리 충돌·웹 명령 이름 일치를 확인했다. 미해결 P0/P1/P2는 확인되지 않았다. 새 기능/밸런스/schema/의존성/임무 보상·PostgreSQL/multi-server 변경은 없다. 최신 PR 번호/HEAD와 exact-head CI는 이 작업의 단일 PR Validation에 기록한다. PR을 자동 병합하거나 branch를 삭제하지 않는다.

아래 문서는 이전 작업 시점의 historical validation record다. 당시의 명령·구조·실패/미실행 사실은 소급 수정하지 않는다.

<a id="pr-40-최종-문서-마감-2026-10-08"></a>

## PR #40 — 최종 문서 마감·병합 준비 (2026-10-08)

검증 재사용 기준은 `bee8438b304c8b0716acb62c2b944498b0ef3c1e`, base/main `763aac347fec8f8e921f0c7cfbd62391f383f978`이다. 구현·리뷰 수정 후 추가 코드/설정/의존성 변경 없이 문서만 정리한다. 현재 층별 배치·Room/NPC ID·출구/중앙 이동·서비스/가격/회복·데이터 보존과 네 리뷰 수정 계약을 코드와 대조했다. 아래 실패→수정→성공 이력은 당시 실행 기록으로 보존한다.

해당 HEAD의 [CI 37755907488](https://github.com/wonmin82/primal-zone/actions/runs/37755907488)는 check·test·smoke SUCCESS, 순수206개/1.254초·통합600개/351.399초(runner358.750초)·Quick50.360초다. 아래 관련69개·local 전체206/600개·Quick85.077초는 이전 실행의 근거이며 이번 문서 작업에서 새로 실행한 결과가 아니다. 최초 Full599.024초·desktop/narrow와 리뷰 후 observer/rollback 회귀의 범위도 구분한다.

이번 local 검사는 `.venv\Scripts\python.exe work/hq-redesign/docs_audit.py`의 Markdown23개/상대 링크·anchor247개/fence 오류0, `closeout_contract_audit.py`의 현재 Room/NPC ID·시설 방향/층별 수·명령/파일 경로와 main 대비 ID/서비스/회복/성장/출입 정책 읽기 전용 대조, `git diff --check`가 모두 PASS다. 두 helper는 ignored work에 두며 DB를 로드하거나 bootstrap하지 않는다. Baseline 대조 helper의 최초 실행은 원본 상대 import에 package namespace가 없어 실패했다. 원본 방향·승강기 데이터와 import를 제외한 순수 콘텐츠 AST로 대조하도록 helper만 보정한 뒤 성공했다. 코드/문서 계약 실패는 아니었다. 기존 개발 DB SHA256 `b1318296f505b9b7522fcbdedff7642a06cf055e9de72802198c70e6b8a7f700`·size733184·mtime_ns1790080153765082800 불변을 확인했다. 문서만 바뀌므로 Python test/check·Quick/Full·브라우저/IME·collectstatic은 반복하지 않는다.

새 문서 HEAD의 PR exact-head CI와 병합 후 main push CI는 각각 실제 SHA로 확인한다. Merge Commit 부모 관계와 소스 ancestry를 확인하고 main test/smoke 성공 뒤에만 원격/로컬 소스를 삭제한다. 실제 원격 결과는 [PR #40 Validation](https://github.com/wonmin82/primal-zone/pull/40)에 기록한다. 아직 실행하지 않은 병합/main CI/cleanup을 선행 성공으로 기록하지 않는다.

<a id="pr-40-본부-개편-리뷰-수정-2026-10-08"></a>

## PR #40 — 본부 개편 리뷰 수정 (2026-10-08)

기준 main `763aac347fec8f8e921f0c7cfbd62391f383f978`, 수정 시작 HEAD `7475eeeb356a17c5e97ff906d1793737e16459ff`. 기존 `codex/hq-building-redesign`과 [PR #40](https://github.com/wonmin82/primal-zone/pull/40)만 수정한다. 아래 최초 개편 및 과거 Phase 결과는 소급 수정하지 않는다.

### 직접 영향과 관련 회귀

관리 Exit는 정확한 identity와 원래 Room/key를 검사해 객체 ID를 유지한다. 이름만 같은 사용자 Exit는 편입하지 않으며 활성/blocked 방향의 key·영문 alias·방향 단축키 충돌을 변경 전에 거절한다. 새 `tests.test_bootstrap_exits`는 정상 재사용/신규 생성/반복 실행·충돌 원인 보고·미관리 속성 보존·DB 전체 snapshot 불변·관리 identity 중복/다중 태그/잘못된 Room을 검사한다. 기존 `tests.test_headquarters`의 폐지 9 Room·사용자 Exit·home/prelogout/방문·Entity UUID/sequence/quantity/tree/state 보존 회귀를 유지했다. Fresh DB의 실제 bootstrap은 최종 Quick에서도 확인한다.

`tests.test_stairs`의 실제 출발/도착 Explorer 관찰자를 통해 커밋 전 알림 0회 → 성공 후 각각 1회를 확인한다. `at_post_move` 실패와 이동 뒤 강제 outer rollback에서는 알림 0회·위치/profile 불변이다. View lock과 poor visibility는 존재를 노출하지 않으며 승강기 출발/도착 알림도 각각 1회다. 일반 Room의 `계단 도움말`과 이동 거절을 함께 검사하고 기존 중앙층/층 경계/잘못된 인자 회귀를 유지한다. 4층 설명은 고정 시설만 보완했으며 NPC 행동은 presence에 맡긴다.

| 실제 명령 / 실행 | 결과 |
| --- | --- |
| `scripts/dev.py test tests.test_bootstrap_exits tests.test_headquarters --parallel 2 --reverse` | 당시 직접 영향 18개/75.757초, runner89.355초 PASS |
| 같은 시간 별도 stairs/elevator/shortcuts runner | 39개 assertion은 통과했으나 clone `default_1.sqlite3` teardown FileNotFoundError로 exit1. 두 runner를 동시에 실행한 작업 절차 문제로, 이후 integration runner는 순차 실행했다. 성공으로 계산하지 않는다. |
| 관련 stairs/elevator/shortcuts/growth/hq_services reverse | 61개/58.530초 중 기존 교관 시야 profile 불변 검사 1FAIL. `recovery.updated_at`1791449989.8050654→1791449990.0221205 / boundary1791449980→1791449990으로 정상 10초 경계를 넘었다. 해당 test만 관찰 시각을 고정하고 전체 profile assertion과 production recovery를 유지했다. |
| `scripts/dev.py test tests.test_bootstrap_exits tests.test_stairs tests.test_elevator tests.test_command_shortcuts tests.test_growth tests.test_hq_services --parallel 2 --reverse` | 최종 관련 69개/66.428초, runner76.030초 PASS·failure0/error0. 방향 단축키 충돌 회귀도 포함한다. |
| `scripts/dev.py check` | 최종 코드 PASS |

명령은 저장소 루트의 `.venv\Scripts\python.exe`로 실행했다. 실행별 수는 합산하지 않는다. 첫 check의 새 함수 내부 import 간격 I001은 정리 후 통과했다. 로그는 ignored `work/hq-redesign/review-*.log`에 보존한다.

### 최종 검증과 범위

`scripts/dev.py test --parallel 2`: 순수206개/2.734초·통합600개/497.689초(runner508.209초), failure0/error0·exit0 PASS. `scripts/dev.py smoke`: Quick85.077초 PASS. 격리 실제 Portal/Server의 fresh bootstrap·party/combat·loot/partial currency·protection·승강기/5층 shop·relogin/prompt·process 종료/임시 DB cleanup이 성공했다. 관찰 corpse9.517초/respawn11.387초/protection22.681초, 기존 설정10/12/20초는 변경하지 않았다. 개발 DB SHA256 `b1318296f505b9b7522fcbdedff7642a06cf055e9de72802198c70e6b8a7f700`·size733184·mtime_ns1790080153765082800 전후 동일이다. Markdown23개 문서/상대 링크·anchor245개/fence 오류0, `git diff --check` PASS. 새 문서 anchor와 마지막 빈 줄을 정리한 뒤 통과했다. Bootstrap/공유 이동 코드가 바뀌어 전체 자동 회귀와 격리 실제 서버 Quick를 새로 실행한다. JS·Web input/layout·combat/loot timers·Quest/Boss progression·smoke 동선은 변경하지 않아 브라우저/OS IME/Full은 반복하지 않는다. 최초 개편 Full 599.024초와 실제 desktop/narrow 결과는 아래 historical record로 남기며 이번 변경 코드의 검증 결과로 대신하지 않는다. 새 observer/rollback 회귀와 최종 Quick가 변경 경계를 검사한다. 새 PR·병합·개발 DB 초기화는 하지 않는다.

# 원시구역 테스트 안내

이 문서는 각 작업 시점의 historical validation record를 포함한다. 과거 미실행·미구현 기록은 당시 사실이며 현재 구현은 [architecture](architecture.md), [final-content](final-content.md), [최신 작업 상태](CODEX_TASK_STATE.md)를 따른다.


## 본부 5층 개편 검증 (2026-10-08)

기준 main `763aac347fec8f8e921f0c7cfbd62391f383f978`에서 `codex/hq-building-redesign`로 작업했다. 시작 worktree clean·open PR 0개를 확인했다. 현재 본부 배치/운영 경계는 [본부 개편](headquarters-redesign.md)을 따른다. 아래 Item System V1 및 과거 본부 검증은 당시의 historical record다.

활성 Room 46개(4/6/6/9/11/9 + 공용 승강기 1), 기존 NPC 21명·교관 13명, 지상 5층·옥상 중앙의 인접 층 계단·여섯 승강기 정류장을 구현했다. 폐지 복도 9개의 Room 참조·방문 기록은 archive로 보존하고 플레이어·native 전리품 owner를 대체 공간으로 옮긴다. ItemEntity·권리·가격·회복·학습·출입증 정책은 유지한다.

### 실패와 보정 이력

- 첫 순수 본부 테스트 16개 중 1개가 새 5층 중앙을 없어야 할 옛 1층 중앙으로 잘못 지정해 실패했다. 기대 ID를 바로잡았다.
- 첫 관련 통합 57개/104.796초에서 실패 1·오류 2가 발생했다. 이전 옥상 표시명·폐쇄 방향 순서와 `계단` 명령의 전치형 선언 누락을 확인했다. 이어진 32개/78.372초의 실패 4건에서 전치형 선언과 방향 기대값을 마무리했고 계단/방향/서비스 21개/25.871초(reverse)가 성공했다.
- 전체 첫 실행은 순수 206개 중 기존 방향 그래프의 옛 상층 Room 31개 기대가 실패해 통합을 시작하지 않았다. 방향 Exit로 도달하지 않는 새 상층 42개를 검사하도록 갱신했다.
- 다음 전체 실행은 순수 206개/2.587초 PASS, 통합 587개/494.845초에서 실패 8·오류 3이었다. 폐지 복도 ID·옛 상점/의료/정산 동선·옛 교관 위치·새 계단의 semantic command를 검사하던 fixture를 새 계약으로 갱신했다. 권한·개인 기록·전체 state 보존 assertion은 유지했다.
- 해당 8개 module 109개/95.915초(reverse)에서 원거리 훈련실 관찰의 옛 복도 위치 1건이 남아 실패했다. 실제 4층 서쪽 복도에서 같은 NPC 존재/정보 비노출 검사를 하도록 고쳤다. 원거리 관찰/줄임말 36개/21.685초(reverse)는 PASS다. 줄임말 예약 이름은 새 `계단`·4층·5층도 검사한다.
- Full 첫 실행은 본부 서비스·패배·production lifecycle을 통과한 뒤 보스 준비가 의무실에서 체질 배분을 시도해 timeout됐다. 해당 스크립트 동선을 생존훈련실 배분 → 의무실 휴식으로 고쳤다. 실패 로그/격리 DB를 보존했고 owned process는 종료됐다. 수치·타이머·권한을 완화하지 않았다.
- Full 두 번째 실행은 연속 사냥의 마지막 고장난경비기에서 패배했다(XP236, 구조 후 HP1·정신력4). 이전 Phase 7의 Full reliability 이력과 같은 유형의 누적 자원 소모였다. 전투/가격/준비금/HP fixture를 바꾸지 않고 연속 출정 사이 실제 3층 침대 회복과 재출정 명령을 추가했다. 두 번째 실패 DB/로그도 보존했다. 세 번째 실행은 아래 최종 결과처럼 성공했다.

### 최종 자동 검증

- `.\.venv\Scripts\python.exe scripts/dev.py check`: PASS.
- `.\.venv\Scripts\python.exe scripts/dev.py test --parallel 2`: PASS. 순수 206개/2.928초·통합 587개/482.501초, 통합 runner493.300초. 실패 0·오류 0. 실행별 테스트 수는 합산하지 않는다.
- `node --check game/web/static/webclient/js/primal.js`: PASS.
- 마지막 Full 전용 회복 동선 보강 후 `world.test_smoke` 15개/1.594초 PASS. 전체 회귀 성공 뒤 production/Python 테스트 코드 변경이 없고 Full 전용 smoke와 문서만 바뀌어 전체 suite는 반복하지 않았다.
- `git diff --check`: PASS. Markdown 23개 문서의 상대 링크/anchor 241개·code fence 오류 0.
- Quick `.\.venv\Scripts\python.exe scripts/dev.py smoke`: PASS, 95.045초. 실제 공동 전투/claim·부분 화폐 회수·outsider·5층 상점 가치/구매/판매·옥상 귀환·종료/재로그인을 확인했다. 관찰 corpse 9.024초/respawn 10.985초/protection 19.663초이며 기존 Quick 설정 10/12/20초는 바꾸지 않았다.
- Full `.\.venv\Scripts\python.exe scripts/dev.py smoke-full`: PASS, 599.024초. 실제 corpse29.516초·respawn44.298초·protection122.911초(설정30/45/120초), 본부 서비스·두 임무/보스·최종 보고·기술 훈련·정상 Portal/Server restart/relogin을 통과했다. Shutdown의 ON 광원은 OFF/active_light None으로 정산됐고 power1800.000→1481.407은 project_power 허용 범위였다. 일반 ItemEntity·tree·주무기는 shutdown 중 불변, startup 후 UUID/quantity/sequence/tree/state는 엄격 보존됐다. Profile·파티·보관·시설·승강기·clock·전리품과 corpse/respawn callback도 보존했다.

### 실제 브라우저

격리 SQLite·owned Portal/Server·fixture 인증과 격리 `collectstatic`을 사용했다. IAB desktop 1280×900과 narrow 390×844에서 실제 WebSocket UI를 확인했다. 일반 개발 서버와 DB는 사용하지 않았다.

| 시작/행동 | 관찰 결과 | 판정 |
| --- | --- | --- |
| 로그인·재접속 → 대기실 → 남 | 본부 중앙 로비와 북/동/남/서·계단/승강기 버튼 표시 | PASS |
| 로비 → 동 → 서 → 남 → 북 | 새 관리실·휴게실 왕복, 기존 로비 복귀 | PASS |
| 1층에서 연속 `계단 올라` | 2·3·4·5층 중앙과 옥상 이동, 경계별 실제 버튼 표시 | PASS |
| 3층 중앙 → 북 | 의무관과 침대, 진료/휴식 조작 표시 | PASS |
| 4층 중앙 → 남/북 | 전술교관·분석교관과 훈련관리관, 실제 훈련/재분배 control 표시 | PASS |
| 5층 중앙 → 동·북 → 절단마체테 구매 | 기본 병기점·무기상, 3000→2945칩·아이템 1개 추가 | PASS |
| 옥상 → 승강기 → 1층 | 여섯 층 버튼과 내려, 선택자 로비 자동 하차 | PASS |
| narrow 로비에서 직접 `계단 올라` 입력·Enter | 버튼과 같은 2층 이동, 두 계단 control 접근 가능 | PASS |
| desktop 2층 → 승강기 → 4층·북 | 4층 자동 하차 후 훈련관리실/재분배 버튼 표시 | PASS |

범위: 변경된 이동 control·위치·시설 표현을 검사했다. 실제 OS 한글 IME는 이번 변경에서 재실행하지 않았다(입력/composition 코드 변경 없음). 기존 Phase 7B 사용자 수동 확인은 그 당시 기록으로 유지한다. 실제 mobile device 전체 matrix·PostgreSQL·multi-server·balance tuning은 이번 범위가 아니다.

### 개발 DB 안전성

일반 `game/server/evennia.db3`는 작업 전 SHA256 `b1318296f505b9b7522fcbdedff7642a06cf055e9de72802198c70e6b8a7f700`, size 733184, mtime_ns 1790080153765082800이다. Quick·실패 Full·브라우저와 최종 Full 종료 후 모두 동일했고 기존 DB에 bootstrap/migration을 실행하지 않았다. 성공 Full의 owned process 종료·임시 디렉터리 정리도 확인했다. 모든 fixture 인증정보·DB·로그는 소스에 포함하지 않는다.

## PR #37 병합 전 문서 점검 (2026-10-08)

시작 main `393a8589adc33b3098028f9a33aab793a5fec38d`, PR HEAD `4157cba28353dfbbc3e7744850b89e2d2d0fd5e2`의 [CI37635605763](https://github.com/wonmin82/primal-zone/actions/runs/37635605763)는 test·smoke SUCCESS다. 인계 이후 새 commit 없이 OPEN/non-draft·MERGEABLE/CLEAN·ahead5/behind0·review thread0개를 확인했다.

README/docs 전체 22개를 current contract·historical record·실제 후속 roadmap으로 구분해 읽었다. Loot의 7B/7C 미검증 표현과 migration/light의 완료 여부를 정리하고 Phase 7B snapshot·당시 출력 예·성장 v10 범위를 명시했다. 이전 3칩/60칩·44.6%·실패·당시 미실행 기록은 유지한다. 현재 5.56mm 2칩/20발40칩/resale1칩과 Phase 7C 결과는 실제 코드·기존 evidence와 대조했다. 22개 문서의 상대 링크/anchor228개·fence 오류0개, historical 기록 보존과 `git diff --check` 통과를 확인했다. 첫 audit helper는 표의 ID backtick을 빠뜨린 기대 문자열 때문에 실패했으며 helper만 실제 표 형식에 맞춰 보정한 뒤 통과했다. 문서 내용·가격 오류는 아니었다. 실행 코드 변경이 없어 local full/Quick/Full은 재실행하지 않는다. 새 문서 HEAD의 exact CI는 [PR #37 Validation](https://github.com/wonmin82/primal-zone/pull/37)에 별도로 기록한다.

현재 판정은 **ITEM SYSTEM V1 READY TO CLOSE WITH NOTES**다. PR 병합·소스 브랜치 삭제·최종 완료 선언은 수행하지 않는다. 아래 실제 실행 결과와 실패 이력은 당시 기록 그대로 보존한다.

## Phase 7C — 밸런스·fresh native 운영 마감 (2026-10-07)

Base `393a8589adc33b3098028f9a33aab793a5fec38d`, branch `codex/phase7c-balance-operational-closeout`. 아래는 이번 실제 local 실행이며 historical CI/7A/7B 결과로 대신하지 않는다. [분석](phase7c-balance-analysis.md), [fresh 재현](phase7c-fresh-operational-validation.md)을 연결한다. 최종 PR HEAD의 CI는 해당 PR Validation에 별도로 기록한다.

### 측정 → 후보 → 최소 조정 → 재측정

`python -X utf8 scripts/phase7c_balance.py --output work/phase7c/balance-final.json`은 실제 content/rules를 읽고 합법적 Lv1/Lv4/Lv7 build·64 seed·지원/2~4인 party를 계산한다. Baseline은 `--candidate pre-tuning-ammo`로 재현한다. 초기 분석 도구의 reward allocation list/dict 반환과 attack modifier 위치 기대는 실제 API에 맞춰 보정했다. Balance 값을 바꾸기 전에 baseline과 후보를 먼저 측정했다.

- 경비카빈/경비기:3.766발·9.414초·incoming26.125·gross26.905. Baseline ammo11.297/net15.608/42.0% → 5.56mm purchase3→2 뒤 ammo7.531/net19.374/28.0%. 옛 단순4발 sanity44.6→29.7%. Resale1·20발 단위·package200/245·다른 탄약·enemy/gear/Defense/recovery/drop/Boss scaling은 그대로다.
- Attack8→10 후보33.5%는 T1/T2 차이를 줄이며 목표 미달, currency20→32 후보29.0%는 모든 style EV를 부풀려 거절했다. Ammo drop 대폭 증가도 선택하지 않았다. 모든 package 분해 arbitrage invariant 유지.
- Minimal 청소룡7.5초/incoming9.953, T1 근접 경비기10초/incoming27.969. Lv4 shield 능선40.117초·붕대7.984, Lv7 shield 밀림35.977초·붕대4.906, 각각64/64 승리. Lv4 모든 role의 보스 승리를 보장하지 않으며 support는 solo boss에 offense/성장/재훈련 준비가 필요하다. 첫 보고 보상과 반복 farm 수익은 구분한다.
- 기본 HP3/min·SP6/min, 장비 회복과 실제 무료 본부 완전회복·T0/T1/T2 구매 비용·party 총량/지분을 분석했다. 이동·입력 latency와 실제 RNG drop은 simulation의 근사 한계다.

### 자동 회귀의 실패와 보정

| 실제 실행 | 결과와 처리 |
| --- | --- |
| 첫 `scripts/dev.py test --parallel 2` | pure207개/4.177초, 옛 정산 탄약 bundle60칩 기대1FAIL. 새40칩 계약으로 갱신; integration 미실행 |
| 두 번째 전체 실행 | pure207개/2.619초 PASS, integration582개/539.594초(runner551.909초) 옛 구매 후credits1940 기대1FAIL. 새1960으로 갱신 |
| `scripts/dev.py test tests.test_phase6_runtime --parallel 2 --reverse` | 15개/27.787초, runner38.348초 PASS |
| 관련 pure `world.test_settlement world.test_balance_analysis world.test_final_content` | 16개/0.209초 PASS |
| 세 번째 전체 실행 | pure207개/2.705초 PASS, integration582개/477.552초(runner488.378초/outer493.750초) 기존 환경 보기 불변 테스트1FAIL |
| 실패 원인 / 최소 보정 | 관찰 timestamp1791381249.961805→1791381250.1017427이 정상 자연회복10초 경계를 넘음. 인접 테스트와 동일하게 해당 테스트의 시각만 고정; production 회복·타이밍·환경 조회 불변 assertion 유지 |
| `scripts/dev.py test tests.test_environment --parallel 2 --reverse` | 21개/15.262초, runner26.958초 PASS |
| 최종 `scripts/dev.py check` | PASS |
| 최종 `scripts/dev.py test --parallel 2` | pure207개/2.760초·integration582개/447.581초(runner457.456초), 전체463.298초/exit0·failure0/error0 PASS |

재실행 개수를 합산하지 않는다. 실패 로그는 `work/phase7c/full-test*.log`, 최종 로그는 `full-test-final-pass.log`에 보존한다. Test-only 시각 고정은 P3 reliability이며 production defect나 balance tuning으로 처리하지 않았다.

### Quick / production Full

최종 production 수치에서 Quick **#1 106.426초**, **#2 102.496초**, **#3 98.289초** 각각 PASS. Optional Harness setup 경로를 추가했으므로 기존 기본 Quick/Full이 그대로 동작함을 연속3회로 확인했다. 이후 환경 테스트의 시각만 고정했으므로 smoke 재실행 조건은 없다.

`python scripts/dev.py smoke-full`: **695.863초 PASS**. Corpse29.305초/config30, respawn48.288초/config45, protection123.332초/config120을 관찰했다. Combat interval 설정2.5초(관찰 첫 round3.498초), enemy recovery delay15초 뒤 HP18→19 관찰25.897초였다. Polling/동시 격리 검증 부하가 관찰 지연에 포함되며 production timer를 바꾸지 않았다. 두 임무·보스·최종 보고·실제 restart/relogin이 성공했다. 광원1800→1415.687 정상 OFF 정산·active_light clear·일반 item/주무기 불변·startup strict preservation도 PASS.

### Fresh empty DB: 실패 → 보정 → 성공

각 `python -X utf8 scripts/phase7c_fresh.py`는 별도 empty SQLite/독립 run directory/owned Portal/Server를 사용한다. 실패 DB/로그는 보존하고 성공 DB는 제거했다. 실제 기존 DB나 legacy corpus를 복사하지 않았고 migration 네 mode는 한 번도 호출하지 않았다.

| Run | 실제 결과 / 좁은 보정 |
| --- | --- |
| full-2iyt0lty,31.839초 | Evennia launcher가 settings 환경을 덮어써 schema와 parent ORM이 불일치. 실제 dev.setup의 migrate/collectstatic에 explicit settings adapter 적용 |
| full-geb8f7q4,59.272초 | 실제 공개 가입의 세 번째 계정이 IP throttle에 거절됨. Throttle을 유지하고 필요한 일반 계정2개로 검증 |
| full-fntzkyb6,111.705초 | 존재하지 않는 보급상 상품 selector 기대. 현재 generic 상품 명령 사용 |
| full-i7w2463n,131.762초 | 체질 교관을 다른 방에서 호출. 실제 infirmary 교관 동선 사용 |
| full-y6uglvh3,148.569초 | Read-only evidence가 direct owner 필터로 inside magazine 후손을 누락. 기존 api.items_owned_by 사용 |
| full-bg2xaxmb,184.729초 | 실제 XP22는 Lv1인데 초기 준비가 Rank2를 요구. 초기 Rank1, 실제 사냥 XP 뒤 정상 훈련 |
| full-hvjdlzmj,511.030초 | PASS: actual schema/first boot/native runtime1/ledger0/ordinary register2/starter/gameplay/restart/relogin |

Fresh starter는 출정 대기실·XP0·20칩·HP60·벌목도/hands·작업복/body·붕대3개이고 legacy inventory/equipment/storage/light blob이 없다. Starter 증거 뒤 offline에서 검증가 준비금900칩만 지급해 grind를 단축했다. XP/quest/Credential/unique/아이템은 직접 fixture로 지급하지 않았으며 핵심 전이는 실제 명령을 사용했다. First initialization adapter는 foreground Harness에서 최초 자동 reset 요청만 생략하고 뒤의 실제 normal restart를 검증한다.

Actual item/상점/보관/light ON-OFF/탄창 분리/loose 회수/장전/두 발 소비20→18/재장전/실물 및 currency loot/발전기 submit/두 보스·보고·access를 확인했다. Fresh restart의 ON광원1799.660→stopped1426.242/OFF/started_at None/active_light None, 일반 native identity/tree/state와 active weapon 불변·after strict preservation·quest/credits/storage/접근 보존이 성공했다. 비밀 없는 evidence는 `work/phase7c/fresh-evidence/full-hvjdlzmj/`다.

### 안전성 / 남은 경계

개발 DB SHA256 `B1318296F505B9B7522FCBDEDFF7642A06CF055E9DE72802198C70E6B8A7F700`, size733184, mtime_ns1790080153765082800은 모든 run 전후 동일했다. 성공 fixture cleanup·실패 owned process 종료를 확인했다. Fresh validation DB를 실제 장기 플레이 DB로 자동 채택하지 않는다.

Definition ID·legacy mapping·state format·schema·migration entitlement가 그대로여서 Phase7B corpus 전체는 반복하지 않았다. OS IME는 Phase7B Windows/Chrome 사용자 확인을 유지하며 새 검증으로 표현하지 않는다. PostgreSQL/multi-server·실제 모바일 device matrix·의존성 보안 triage·legacy cleanup은 별도 작업이다. 기존 Full fixture reliability 이력과 support solo/party 역할·최소 레벨 보스 준비 한계는 남긴다. 미해결 production P0/P1/P2 없음; 최종 exact-head CI 뒤 **ITEM SYSTEM V1 READY TO CLOSE WITH NOTES**를 판단한다.

## PR #36 문서 마감·병합 준비 (2026-10-07)

최신 원격 확인에서 main은 `52fa4d5813dffcfd6fed08013c69001e62a9b0d0`, PR HEAD는 `9ad163dc4d0502337c160c3000ec6e6dfb88b74e`이며 main 포함·tree clean·MERGEABLE/CLEAN·review thread0개다. 사용자가 병합과 소스 브랜치 삭제를 요청했다.

직전 문서 HEAD의 [CI37612069275](https://github.com/wonmin82/primal-zone/actions/runs/37612069275)는 exact SHA 일치·check 성공·pure204개/1.085초·integration582개/291.589초(runner297.829초)·Quick47.980초 성공이다. 아래 local/actual 성공·실패 이력을 유지하며 이번 문서-only 마감에서는 실행 코드가 같아 local regression/Full을 반복하지 않는다. 문서 링크·fence·`git diff --check`를 확인하고, 마감 commit 및 병합 main의 새 CI와 병합 결과는 PR Validation에서 별도 확인한다.

개발 DB의 SHA256 `B1318296F505B9B7522FCBDEDFF7642A06CF055E9DE72802198C70E6B8A7F700`, size733184, mtime_ns1790080153765082800이 이전 기록과 같음을 재확인했다. 실제 플레이 DB migration·PostgreSQL·Phase 7C·balance tuning은 실행하지 않는다.

## PR #36 — Offline Guard / Corpus Evidence Review Fix (2026-10-07)

시작 HEAD `6fe5541201a4303b591f080c524a9bcaa028301e`, 기존 Phase 7B branch/PR만 수정한다. 아래 실행은 저장소 `.venv` Python 환경을 사용했다. 기존 PID + process-local SESSIONS 검사는 Windows의 다른 Evennia process 정지를 증명하지 못한 P1 검증 한계였다. 현재 구현은 같은 환경의 launcher AMP structured status와 orphan process 보조 검사로 fail closed한다. IME 사용자 수동 확인은 유지하며 자동 재검증하지 않았다.

| 새 실행 / 관찰 | 실제 결과 |
| --- | --- |
| `scripts/dev.py test tests.test_item_migration.MigrationOfflineGuardTests --parallel 2 --reverse` | 초기 guard7개/2.652초(runner15.535초) 성공. 이후 connection refusal/timeout 구분 회귀1개 추가 |
| `scripts/dev.py test tests.test_item_migration tests.test_legacy_corpus --parallel 2 --reverse` | 37개/45.479초(runner56.457초) 성공. source rollback/sequence/ledger/retry 기존 회귀 유지 |
| `scripts/phase7b.py offline-guard`, #1 `full-z61ijgzb` | 실제 running apply/cutover 거절·DB snapshot 불변 성공. 정상 stop 후 기본 AMP connect2초가 timeout되어 offline acceptance 실패. 실패 DB/로그 보존·owned process cleanup·개발 DB 불변 |
| 동일 actual guard #2 `full-c0t7e6c6` | AMP RUNNING과 apply/cutover 거절 성공. 정상 stop 뒤 `TimeoutError`를 명시적으로 확인. 이 오류를 offline으로 허용하지 않고 보존 |
| 동일 actual guard #3 `full-0awmg6e5` | probe connect만10초/child30초로 제한 후69.828초 성공. PID 파일 없음, AMP Portal/Server RUNNING, apply exit1(5.403초), cutover exit1(6.398초), 전체 source/legacy·ledger·sequence·runtime 불변. Normal stop의 owned exit0·명시적 connection refused·process 정지·같은 settings guard 통과·read-only 확인. 성공 fixture cleanup/evidence export 완료 |
| `scripts/dev.py test tests.test_item_migration.MigrationOfflineGuardTests tests.test_legacy_corpus --parallel 2 --reverse` | 최종 guard9개+corpus4개, 총13개/42.412초(runner56.984초) 성공. AMP 응답 없는 child 자체 종료 회귀 포함 |
| 최종 probe actual guard #4 `full-v88bfgea` | connect10초/AMP reply12초/outer30초의 최종 코드로71.831초 성공. PID 없음·AMP 두 process RUNNING·apply exit1(7.171초)/cutover exit1(6.846초)·DB snapshot 불변·정상 stop/guard 통과/read-only·owned cleanup·개발 DB 불변 |
| 첫 review `scripts/dev.py test --parallel 2` | Pure204개/2.821초·integration581개/509.610초 case 모두 OK. Concurrent targeted runner와 Windows clone 임시 파일 정리 충돌로 teardown `default_1.sqlite3` FileNotFoundError, 전체 exit1/outer527.108초. 성공 실행으로 처리하지 않고 로그 보존. Test runner를 순차 실행하여 재검증 |
| 최종 review `scripts/dev.py check` / `scripts/dev.py test --parallel 2` | Check 성공. 순차 runner의 pure204개/2.724초·integration582개/470.025초(runner481.454초, setup8.185초/teardown0.001초), outer486.823초/exit0·failure0/error0. 앞선 teardown 실패는 위에 보존 |
| `scripts/phase7b.py valid` | `full-9kankv09`: CLI 전체·apply2/read-only/corruption guard·cutover 성공. Post-cutover actual9개/73.100초 성공. Source11/ledger11/sequence55/runtime1 |
| `scripts/phase7b.py warning` | `full-1p_hwaom`: 예상 recovery warning·미승인 cutover 거절/state 불변·승인 cutover 성공. Source11/ledger11/sequence55/runtime1 |
| `scripts/phase7b.py invalid` | `full-sfk13ydz`: initial safe failure→unknown만 제거→failed source retry→verify/cutover 성공. Failure 파일 runtime0/ledger10/sequence46, final after 파일 runtime1/ledger11/sequence55. 파일 전체와 마지막 inspect 일치. 세 corpus coordinator 합580.991초이며 각 실행 결과를 합산 test count로 사용하지 않음 |

Invalid after 파일이 repair 전에 저장되던 P3는 초기 실패 evidence와 최종 after evidence를 분리해 수정한다. 파일 전체와 최종 inspect equality/runtime1을 coordinator가 실제 run에서 검사한다. 아래 기존 Phase 7B 성공·실패 기록은 소급 변경하지 않는다. 세 actual CLI는 성공 fixture를 정리하고 evidence만 export했다. 최종 full/check는 위에 새 실행으로 기록했으며 exact-head CI는 마감 결과에 구분한다. Local Full은 common Harness/gameplay/smoke 코드가 그대로여서 기존628.071초를 재사용하며 새 실행으로 표현하지 않는다. 실행 코드 HEAD `12fe5a63d6b04e0bae71004e84c7e01db7115f39`의 [CI37610891382](https://github.com/wonmin82/primal-zone/actions/runs/37610891382)는 check·pure204개/1.139초·integration582개/317.248초(runner323.997초)·Quick52.696초 성공이다. CI head SHA가 해당 코드 HEAD와 같음을 확인했다. 이후 문서만 마감하며 그 최종 HEAD의 정확한 CI는 PR Validation/최종 보고에 별도로 기록한다. 이전 코드 HEAD 성공을 최종 문서 HEAD로 대신하지 않는다.

## Phase 7B 통합·legacy 호환성 검증 (2026-10-07)

Base `52fa4d5813dffcfd6fed08013c69001e62a9b0d0`, branch `codex/phase7b-integration-legacy-validation`. [실제 Chrome/독립 session 관찰 표](phase7b-integration-validation.md)와 [Canonical corpus 구성·재현](phase7-legacy-migration-corpus.md)을 연결한다. 아래는 이번에 실행한 결과이며 이전 Phase 수치와 합산하지 않는다.

| 실제 실행 | 결과 |
| --- | --- |
| `scripts/dev.py test tests.test_item_migration.MigrationOfflineGuardTests --parallel 2 --reverse` | 수정 전1ERROR AttributeError(0.778초/runner11.408초), 실제 API 수정 후1PASS(0.474초/runner11.047초) |
| `scripts/dev.py test tests.test_legacy_corpus tests.test_item_migration --parallel 2 --reverse` | 31개 중 새 invalid corpus fixture의 runtime row 누락1ERROR(63.959초/runner78.429초). 기존 migration 회귀 성공 |
| `scripts/dev.py test tests.test_legacy_corpus --parallel 2 --reverse` | fixture update_or_create 보정 후4개/40.261초(runner54.572초) 성공 |
| `scripts/dev.py test --parallel 2` | Full harness 보정 전: pure203개/3.018초, integration574개/544.461초, integration runner557.961초(Setup9.067초/Teardown0.007초). 실패0/error0 |
| `scripts/dev.py check` | 성공. 신규 scripts 직접 ruff 검사도 성공 |
| `scripts/dev.py smoke` |84.846초 성공, corpse9.504초/config10·respawn11.349초/config12·protection20.335초/config20 |
| `scripts/phase7b.py valid` | 실제 SQLite management CLI dry/apply/verify/cutover·read-only·apply2·corruption guard 성공, source11/ledger11/sequence55/runtime1. Cutover 후 실제 네 session gameplay48.015초 성공 |
| `scripts/phase7b.py warning` | missing equipment recovery warning, 승인 없는 cutover 실패/state 불변, accept-warnings 후 성공 |
| `scripts/phase7b.py invalid` | unknown item source 실패·다른10source 완료·미완료 source item/ledger/sequence 오염 없음, 해당 source만 정상화해 retry 성공 |
| `scripts/phase7b.py multiplayer` | 최종275.979초 성공, 네 Boss scaling/XP·late join·leave·party lifecycle·respawn reset |
| `scripts/phase7b.py loot` |119.381초 성공, partial physical·zero-share/offline currency·corpse→ground·120초 expiry outsider |
| `scripts/phase7b.py items` |41.845초 성공, empty firearm 기회/정신력/cooldown·highest reload9·loaded burn 거절·잔탄9 파괴·portable light one-ON |

위 명령의 Python executable은 `.\.venv\Scripts\python.exe -X utf8`다. 첫 전체 성공 뒤 독립 E2E helper·성공 evidence cleanup·문서만 추가할 때는 suite를 반복하지 않았다. 이후 실제 Full harness 결함이 새로 발견돼 실패 회귀와 수정 후 최종 full suite를 다시 실행하며 결과를 아래에 구분한다. 첫 pure+integration reported duration은547.479초이고 별도 측정하지 않은 전체 launcher duration을 만들지 않는다.

실제 Chrome UI는 `full-go1nh_az`와 `full-5p_qmfn0`에서 수행했다. Desktop/narrow 화면·게임 로그는 비밀 없는 evidence로 보존한다. 사용자 수동 OS IME 결과는 정상 확인이며 자동 composition event 결과로 대체하지 않는다. Source 권리·DB 상태는 read-only fixture snapshot으로 UI 관찰과 대조했다.

### Full smoke에서 발견한 P3 harness defect

첫 `scripts/dev.py smoke-full`은 `prepare_boss`의 미끄럼방지탐사화 구매 predicate에서 timeout으로 실패했다(`work/phase7b-full.log`, 실패 DB `full-sh8zi8b_`). Read-only snapshot은 동일 player가 정상 inventory 탐사화2개·credits204를 가진 것을 확인했다. 앞선 사냥 drop으로 이미1개가 있었고 정상 구매1개가 추가됐으나 harness가 수량==1을 기다렸다. Production shop/drop 오류가 아니다. 실제 구매 증분을 기존 수량+1로 검사하는 Full 전용 한 줄 조건으로 고쳤다. Fixture 가격/자금/HP/타이머와 Quick 경로는 그대로다.

`world.test_smoke.SmokeRestartTests.test_full_boss_purchase_accepts_boots_previously_obtained_by_drop`는 수정 전1FAIL/0.010초를 재현했다. 수정 후 `world.test_smoke`15개/1.714초·pure discover204개/2.386초 성공, check/diff 성공이다. 새 Full/최종 full suite 결과는 완료 뒤 구분해 기록한다. 첫 Full의 corpse29.435초/respawn44.260초/protection121.036초·HQ/패배/회복 성공은 전체 Full 성공으로 표현하지 않는다.

수정 뒤 최종 `.\.venv\Scripts\python.exe -X utf8 scripts/dev.py test --parallel 2`는 **pure204개/2.497초·integration574개/489.103초 모두 성공**했다(`work/phase7b-final-tests.log`). Integration runner500.433초, setup7.719초/teardown0.001초다. Test reported subtotal491.600초이며 별도 outer wall-clock은 측정하지 않았다. 새 Full-only pure 회귀가 추가됐고 이전203개 성공 수치를 최종 결과로 대신하지 않는다.

두 번째 Full(`work/phase7b-full-2.log`, `full-8k10yk14`)은 수정한 탐사화 구매·Lv4 T1 준비·첫 Boss/보고·Lv6 T2 준비를 통과했으나 밀림의포식자 전투에서 패배했다. Read-only 실패 snapshot은 player XP521/credits19/붕대1·탐사인식표/접이식방패/탐사화/정글장도/전술방호복, Boss HP1/270·participant1·교전 cleanup을 확인했다. Phase 7A의 기존 progression 전투 변동과 함께 **P3 Full fixture reliability note**로 재평가하며 production defect나 최종 balance 결론으로 단정하지 않는다. Gameplay 수치·fixture·전투 선택을 바꾸지 않은 같은 코드의 세 번째 Full을 실행한다. 두 번째 corpse29.604초/respawn44.629초/protection121.591초 성공도 전체 성공과 구분한다.

세 번째 Full(`work/phase7b-full-3.log`, `full-8qbwevvu`)도 XP521의 Lv6 밀림 Boss 전투에서 패배했다. Corpse29.066초/respawn43.917초/protection121.308초가 성공했지만 전체 성공은 아니다. 반복되는 fixture 승패 의존성을 줄이기 위해 Full 전용 동선에 실제 날쌘발톱룡·그늘추적룡 사냥과 corpse 회수를 추가했다. 실제 XP139로 Lv7에 도달한 뒤 상점의 붕대 보충·교관의 남은 성장점 배분/강타 R3·침대 휴식으로 재준비한다. Production stats/가격/drop/skills·시작 준비금·fixture XP·Quick path는 변경하지 않는다.

네 번째 Full(`work/phase7b-full-4.log`, `full-if7hae52`)은 Lv7 HP184 준비·밀림 Boss·두 final report까지 성공했으나 restart 직전 청소룡 전투가 snapshot 전에 끝나 DB combat 전제가 실패했다. 검증나의 XP가22 증가한 로그로 처치를 확인했다. Corpse29.357초/respawn44.268초/protection122.235초는 성공했다. Full 전용으로 검증나가 실제 북쪽 trail로 이동해 갈퀴사냥룡과 교전하도록 변경하고 before의 active combat assertion과 모든 shutdown/startup 보존 검사를 유지한다. 해당 보완 뒤 `world.test_smoke`15개/5.942초·check가 성공했으며 다섯 번째 Full을 실행한다. 이전 Lv7 준비 수정 직후의 pure15개/1.678초 성공도 별도 실행이며 합산하지 않는다.

다섯 번째 Full(`work/phase7b-full-5.log`)은 **628.071초 성공**했다. Corpse29.130초/respawn44.030초/protection122.039초로 production30/45/120초를 확인했다. 실제 Lv7 HP184 준비 뒤 밀림 Boss·두 최종 보고·후속 훈련과 정상 Evennia shutdown/restart/relogin이 성공했다. Before 실제 ON/active UUID 광원의 raw power1800.000→stopped1468.599는 `project_power` 관찰 시각 범위 안이었다. 같은 UUID의 OFF/started_at=None/active_light=None, 일반 item 전체·tree·주무기 불변과 stopped→after strict preservation을 확인했다. 기존 storage/loot/party/facility/elevator·combat/claim cleanup·corpse/respawn callback 검사, owned process 종료·성공 fixture cleanup·개발 DB fingerprint 불변도 성공했다. Quick/production 타이머·balance는 그대로이며 앞선 실패 이력을 최종 성공으로 대체하지 않는다.

### 실패·보정 이력

초기 corpus 준비의 admin 포함 count/켜진 light started_at 누락은 fixture를 고쳤다. 실제 CLI의 offline guard AttributeError는 production P1로 분리해 fail-first 회귀와 최소 fix를 만들었다. Native 보존 검사는 기존 UUID subset이 보존되면 새 정당한 generator entitlement가 추가되는 것을 허용해야 하므로 전체 item list equality였던 harness expectation만 바로잡았다. 최종 valid/warning/invalid CLI 재실행은 모두 성공했다. 초기 성공 출력만 있고 ledger0인 invalid probe는 검증 완료로 사용하지 않고 source/ledger 및 실제 오류 확인을 추가했다.

Multiplayer 첫 실행은 login의 staging relocation 뒤 실제 route가 누락됐고, 높은 준비 build에서는 Boss가 관찰 전 죽었다. 실제 route와 일반 Lv7/T2 build를 준비하고 기존 eligible 첫 피해를 기다리게 보정했다. Boss4 late join 관찰은 concurrent C/D join으로 바꾸었으며 추가 피해가 가능한 live snapshot과 정확한 산술의 기존 deterministic 회귀를 구분했다. 일부10초 command 응답 timeout은 병행 setup/전체 test가 실행되던 환경에서 발생했고 정확한 개별 원인은 확정하지 않았다. Common Client/Quick나 production timer를 바꾸지 않고 7B late join/leave 관찰만30초 timeout을 사용한 최종 실행이 전체 성공했다. 오류를 gameplay 수치 변경으로 해결하지 않았다.

Loot 초기 실행은 generic `시체 <index>` selector 대신 fixture object key를 입력하거나 ground currency의 사용자 오류 문구를 잘못 기대해 실패했다. 현재 지원 문법 `시체 N에서 ...`, `2칩 가져`, `모두 가져`와 실제 보호 응답을 사용해 수정했다. 물리 stack 부분 회수는 기존1개 contract를 사용하며 새 N개 loot parser를 추가하지 않았다. Stored fixture decay90초는 session 준비용 기존 deadline이고 신규 production corpse30초의 성공 근거로 쓰지 않는다.

추가 item fixture의 첫 실행은 power_type을 definition 값 대신 잘못 입력해 validation에서 실패했다. Definition metadata를 사용하도록 보정했다. 다음 실행의 `도주` 대신 실제 등록 command `도망`을 사용하고, 소각 전에 equipped gun을 inventory로 해제해 loaded 구조 거절을 관찰하도록 순서를 바로잡았다. 이는 production bug나 policy 변경이 아니라 harness 준비/명령/기대 보정이다. 마지막41.845초 실행은 모든 item case가 성공했다.

Valid post-cutover의 추가 고유 보상 거절 검사 첫 실행(`work/phase7b-valid-final.log`, `full-ur2vcw8f`)은 실제 정상 거절 문구가 `일반 상인이 매매할 수 없는 물건입니다.`인데 `취급하지`를 기대해 실패했다. 실제 판매 mutation이나 policy defect가 아니며 기대 token만 정상 응답에 맞췄다. 추가 migrated loot·repair→cache 연결 검사와 함께 새 격리 valid corpus에서 재실행한다. 해당 실패 DB/로그도 보존한다.

새 valid 재실행(`work/phase7b-valid-final-2.log`, `full-bawmbrl8`)은 실제 CLI 전체 성공과 **post-cutover9개 시나리오58.696초 성공**이다. 고유 보상 개인 보관/공유·give·drop·sell·burn 거절 후 UUID/sequence/state, migrated firearm loot 동일 tree 회수·zero-share trigger2칩 지급, migration 정비부품3개 제출→최초 cache→정비부품0/붕대2·탐사인식표1/일반 scrap20 보존·archived item blob 불변을 확인했다. Owned process 종료·증거 export·성공 DB cleanup·개발 DB 불변도 성공했다. 이전48.015초 실행을 이 재실행의 수치로 바꾸거나 합산하지 않는다.

### 최종 실행 코드 회귀와 문서 마감

실행 코드 HEAD `eeffbeaf0d612b4df1a96a7969a3cb6b0b518bc6`의 `.\.venv\Scripts\python.exe -X utf8 scripts/dev.py test --parallel 2`는 **pure204개/2.399초·integration574개/449.634초 모두 성공**했다(`work/phase7b-closeout-tests.log`). Integration runner461.633초, setup7.663초/teardown0.001초다. Test reported subtotal452.033초이며 별도 outer launcher duration은 측정하지 않았다. 이후 실행 코드·dependency·설정 변경은 없고 check·문서6개 상대 링크/anchor/fence audit·diff check가 성공했다. Quick84.846초와 Full628.071초는 각각 위 실행 시점의 결과이며 문서 마감만으로 반복하지 않는다.

Historical 제목 변경으로 끊긴 작업 상태 링크7곳은 대상 anchor만 보정했다. 과거 validation 사실은 유지한다. [PR #36](https://github.com/wonmin82/primal-zone/pull/36)의 문서 마감 이후 최신 HEAD SHA/run과 test·smoke 결과는 PR Validation에 별도로 기록하며 코드 HEAD의 성공 CI를 새 문서 HEAD의 CI로 대신하지 않는다. 최종 문서만 변경하는 commit 후 개발 DB fingerprint도 다시 확인한다.

실패 DB/로그는 보존하며 각 실행의 owned Portal/Server는 종료됐다. 실제 개발 DB SHA256 `B1318296F505B9B7522FCBDEDFF7642A06CF055E9DE72802198C70E6B8A7F700`,size733184,mtime_ns1790080153765082800는 실행 전후 동일했다. 실제 production migration·PostgreSQL·balance tuning은 하지 않았다. 최신 Full/CI 결과는 완료 뒤 아래에 별도 기록한다.

## PR #35 문서 마감·병합 검증 인계 (2026-10-07)

사용자 요청으로 Phase 7A 문서를 마감하고 병합·소스 브랜치 정리를 진행한다. 실행 코드 HEAD `2c23c1f377e41fb2ed0332e14942da8f487124a3`의 [CI37546292732](https://github.com/wonmin82/primal-zone/actions/runs/37546292732)는 check·pure203개/0.915초·integration569개/239.580초(runner244.439초)·Quick47.921초 모두 성공했다. 아래 restart 리뷰 수정의 Full558.589초와 이전 baseline 결과는 실제 실행 시점별 근거로 유지하며 합산하지 않는다.

이후 변경은 문서뿐이므로 local Python/browser/smoke를 반복하지 않는다. 문서 경로·링크·diff를 검사하고 문서 마감 HEAD 및 병합 main의 CI를 각각 확인한다. 정확한 SHA/run/result와 merge commit·브랜치 삭제 결과는 PR Validation/최종 보고에 기록한다. 이전 실패 이력·개발 DB 불변·READY FOR PHASE 7B WITH NOTES 및 7B/7C deferred 범위는 유지한다.

## PR #35 restart preservation review fix (2026-10-07)

시작 HEAD `c8416685191a32ee892300e1abcdaff2d32bdb63`에서 기존 PR source만 수정한다. 이전 Full의 stopped→after 비교는 shutdown 중 mutation을 baseline으로 흡수할 수 있었다. 아래 새 검증은 이전 성공·실패 기록을 대체하지 않는다.

Before는 live server 종료 직전, stopped는 정상 shutdown callback 완료 뒤 DB, after는 restart/relogin 뒤 DB다. Before→stopped는 UUID/definition/quantity/sequence/location/parent/slot/socket/비광원 state를 보존하고 켜진 광원만 OFF·started_at=None·`project_power(before_at..stopped_at)` 잔량 범위를 허용한다. 꺼진 광원은 완전 불변이다. Stopped→after는 모든 item state까지 strict equality이며 shutdown 예외를 다시 적용하지 않는다. active_weapon은 세 시점에서 동일하고 실제 ON active_light는 UUID→None→None이다.

Windows의 기존 terminate는 shutdown callback을 건너뛸 수 있어 Full 전용으로 격리 Portal에 `evennia stop --settings settings_smoke`를 요청하고 owned Server/Portal exit를 확인한다. Quick의 Client/Harness/Scenario/타이머는 변경하지 않는다. 기존 storage/loot/party/facility/elevator 및 combat cleanup·corpse/respawn 재예약 검사도 유지한다.

- Game cwd `..\.venv\Scripts\python.exe -X utf8 -m unittest world.test_smoke`:14개/3.232초 성공. 일반 item mutation·광원 과다/과소 소비·OFF state·startup 추가 정산을 거절하는 회귀와 Full 종료 요청 검사를 포함한다.
- `.\.venv\Scripts\python.exe scripts/dev.py test tests.test_smoke_infrastructure --parallel 2 --reverse`:3개/10.207초(runner22.160초) 성공. Snapshot 구현은 변경하지 않았지만 native checkpoint 회귀를 다시 확인했다.
- 최초 `scripts/dev.py check`는 긴 import formatting1건 실패, 해당 import만 정리한 뒤 성공했다. 게임 수치나 동작으로 검사를 맞추지 않았다.
- 격리 Full Harness의 짧은 정상 종료 probe: Server/Portal 정상 exit, cleanup, 개발 DB fingerprint 불변 성공. 이 probe가 아래 실제 Full restart E2E를 대신하지 않는다.
- 첫 `.\.venv\Scripts\python.exe scripts/dev.py smoke-full`은 기존 progression의 두 번째 고장난경비기 전투에서 패배했다. XP236/Lv3·HP1/의무실, inventory 붕대0이며 새 restart 경로/검사는 아직 실행되지 않았다. Read-only 실패 DB 확인으로 힘0/체질4·기술R1·기존 장비/자금을 확인했다. 준비·전투 동선과 수치에 이번 수정이 없으며 동일 코드로 재실행한다. `work/phase7a-restart-full.log`와 `work/smoke/full-8ujrs6mx`에 실패 DB/로그를 보존하고 owned process 종료·개발 DB 불변을 확인했다. 이 실행에서 corpse29.400초/respawn44.311초/protection120.156초는 성공했다. 실패를 최종 Full 성공으로 표현하지 않는다.
- 동일 코드 Full 재실행은 **558.589초 성공**했다(`work/phase7a-restart-full-2.log`). Corpse29.361초/respawn44.179초/protection120.333초로 production30/45/120초를 관찰했다. 첫 실패 뒤 source/fixture/timing/balance를 바꾸지 않았다.
- 실제 `shutdown-items` assertion: before active_light UUID 존재·대응 ItemEntity ON·active weapon 존재를 확인했다. Raw remaining_power1800.000에서 stopped1517.858로 감소하며 관찰 시각 사이 `project_power` 범위에 들었다. 같은 light UUID의 enabled=False/started_at=None, active_light=None과 일반 item UUID/definition/quantity/sequence/location/parent/slot/socket/state 불변, active_weapon 불변을 검사했다. UUID 전체는 기록에 노출하지 않는다.
- 실제 `startup-items` assertion: stopped→after 모든 ItemEntity dict를 strict 비교해 광원 추가 정산·quantity/tree/state mutation을 허용하지 않았다. After active_light=None, stopped와 동일한 OFF state/잔량1517.858, 주무기 보존 및 relogin이 성공했다. Storage/loot/party/facility/elevator·combat/claim 정리·corpse/respawn callback 재예약 기존 검사도 유지하며 통과했다.
- 성공 run의 owned process 종료/cleanup과 개발 DB 전후 SHA256 `B1318296F505B9B7522FCBDEDFF7642A06CF055E9DE72802198C70E6B8A7F700`,size733184,mtime_ns1790080153765082800(UTC2026-09-22T12:29:13.7650828Z) 불변을 확인했다. 실제 플레이 DB에는 mutation/migration을 실행하지 않았다. 최신 수정 commit의 exact-head CI는 PR #35 Validation에 별도로 기록한다.
- Quick 경로는 변경하지 않아 기존 최종 연속3회 결과를 유지하고 새 실행으로 표현하지 않는다. Local full suite·browser/IME·corpus·PostgreSQL·balance simulation·fresh operational DB도 이번 좁은 리뷰 수정에서 실행하지 않는다.
- 수정 HEAD `4263d7daa75f2b717c5d5a0569ba39fc7371ab49`의 CI37545750843: check·pure203개/0.697초·Quick48.403초 성공, integration569개/227.188초(runner230.928초)에서 `test_inventory_aliases_and_removed_commands_are_not_active`1건 실패. 기존 명령 거절 불변 테스트가 실제 10초 회복 경계를 지나 recovery timestamp/boundary까지 비교한 문제다. 해당 테스트의 관찰 시각과 recovery 기준만 고정했다. Production·smoke 실행 코드는 바뀌지 않아 위 Full을 다시 실행하지 않는다. 후속 CI는 PR Validation에 별도로 기록하며 이전 실패를 삭제하지 않는다.
- `.\.venv\Scripts\python.exe scripts/dev.py test tests.test_vocabulary --parallel 2 --reverse`:8개/7.818초(runner17.389초) 성공. `scripts/dev.py check`도 성공했다. 이전 Full과 smoke 단위 검증을 커밋·문서 갱신만으로 반복하지 않는다.

## Phase 7A baseline validation (2026-10-06)

Base main `75f41316a5e174df2a02ade46a7ac03dc8924318`, branch `codex/phase7a-baseline-docs-closeout`에서 실행했다. 실제 플레이 DB migration 대상은 없으며 개발 DB와 모든 smoke DB를 분리했다. 아래 실행 개수는 합산하지 않는다.

- `.\.venv\Scripts\python.exe scripts/dev.py check`: 성공.
- `.\.venv\Scripts\python.exe scripts/dev.py test --parallel 2`: pure 200개/6.304초, integration 568개/396.771초 성공. Evennia runner 412.498초, pure+runner 418.802초이며 launcher 전체 wall time과 구분한다. 근거 `work/phase7a-full-tests.log`. 이 실행 이후 gameplay/schema/의존성은 변경하지 않고 smoke 인프라·그 테스트와 문서만 보완했다. 문서 마감만을 위해 동일 전체 검사를 반복하지 않으며 최신 HEAD CI가 전체 suite를 다시 수행한다.
- `cd game`에서 `..\.venv\Scripts\python.exe -X utf8 -m unittest world.test_smoke`: 최종 12개/2.740초 성공. 일반 설정·Full 타이머·격리 guard·프로세스 정리·재시작 계약을 검사했다.
- `.\.venv\Scripts\python.exe scripts/dev.py test tests.test_smoke_infrastructure --parallel 2 --reverse`: 최종 3개/12.251초(runner 24.900초) 성공. Archive가 비어 있어도 실제 native 소지/장비/개인·공용 보관/loot를 read-only checkpoint가 읽는 회귀를 추가했다.
- 최초 Quick `quick-5cb1s3a1`은 양쪽 XP 0으로 보상 predicate timeout. Quick 점유/참여 만료를 production 15초로 유지했다. 다음 `quick-oed_nho9`는 양쪽 XP 11 성공 후 1초 시체를 첫 화면에서 관찰하지 못했다. Quick 시체/respawn/protection을 10/2/20초로 바꿨다. 이후 122.015초·90.587초의 두 성공 뒤 `quick-1bgawesf`는 A XP 22/B XP 0으로 실패했다. 0.25초 공격 기회에서 join/state 왕복보다 처치가 앞서는 harness race를 분리해 공동 전투를 production 2.5초 간격으로 검증한다. 실패 로그·DB는 `work/smoke/`에 보존했고 owned 프로세스는 종료했다. 이 중간 성공을 최종 연속 3회 근거로 사용하지 않는다.
- 최초 Full `full-doijx9bq`는 corpse 29.143초·respawn 44.107초·protection 121.786초, 본부·패배·회복을 통과했으나 보스 준비의 9칩으로 10칩 붕대 구매를 기다리다 실패했다. 서비스 검증용 Full 준비금을 350칩으로 명시하고 부족 시 timeout 대신 명확한 assertion을 둔다. 이는 신규 플레이 자금·가격·보상·balance tuning이 아니다.
- 다음 Full `full-kseqq396`은 430.090초에 능선 보스 패배로 실패했다. 실패 DB의 실제 상태는 Lv4·힘0/체질10·전 기술R1·무기/몸통 두 부위, 붕대8개 소진·Boss HP34였다. Full의 예고→견제가 회복/강타보다 먼저 실행되던 전투 선택과 준비 부족을 보완했다. 정상 명령으로 방패·탐사인식표 장착, 획득 포인트의 힘/체질 배분·강타 훈련을 수행하고, 첫 보고 후 실제 출입증으로 전초 병기고의 T2 무기를 구매한다. 위급 회복→준비된 강타→견제 순서로 선택하며 XP/장비/rank/임무 결과를 fixture에 추가 생성하지 않는다. 이는 자동 smoke 한 동선의 준비이며 Phase 7C build simulation/tuning을 대신하지 않는다.
- 세 번째 Full `full-50bj5med`은 475.340초에 능선 보스 패배로 실패했다. 실제 힘4/체질4·강타R2·방패/목걸이 장착, Boss HP10이었다. 체질 배분 명령을 체력교관이 없는 훈련실에서 보내고 성공 predicate를 확인하지 않아 성장점2점이 남아 있었다. 배분을 실제 의무실로 옮겨 allocated 증가/잔여0을 확인하고, T1 신발과 첫 보고 후 T2 몸통을 정상 거래로 준비한다. 게임 수치·NPC 배치·보상은 변경하지 않는다.
- 네 번째 Full `full-fksskhiz`는 두 Boss/최종 보고·추가 훈련까지 통과하고 614.817초에 restart의 native state 완전 일치에서 실패했다. Windows owned-process 종료 직후 남은 ON 손전등은 startup에서 OFF·잔량 정산·참조 제거가 정상 계약이다. Snapshot 관찰 시각으로 실제 정산 가능한 잔량 범위를 검사하고 UUID/sequence/quantity/location/tree와 비광원 state는 그대로 엄격 비교한다. 충전·과소 잔량·ON 잔류·임의 state/row 변경을 거절하는 pure 회귀를 추가했다. 해당 helper 테스트 첫 실행은 scripts import path 누락 1건 오류였고 경로를 보완한 뒤 12개/2.740초 성공했다.
- Native snapshot 테스트 보완 중 lifecycle fixture를 준비하지 않은 실행은 3개 중 1개 오류였다(`phase7a-smoke-snapshot-final.log`). Explicit WorldLifecycle fixture 추가 후 위 최종 3개가 성공했다. Production lifecycle은 변경하지 않았다.
- 2.5/10/2/20초 Quick 중간 실행은 102.829초·102.429초 성공 후 `quick-z1fluc87`에서 outsider 보호 거절 문구 대기가 실패했다. 양쪽 XP 11·부분 지급 1칩과 맑은 낮 상태는 확인했으나 당시 로그가 실제 거절 응답을 수집하지 않아 이 실행의 정확한 원인은 확정하지 않았다. `expect_text` timeout에 마지막 서버 응답을 남기도록 보완했다. 이 실패를 성공으로 처리하거나 production timing을 바꾸지 않았다.
- Full 준비 보완 전 Quick 경로의 `.\.venv\Scripts\python.exe scripts/dev.py smoke` 연속 #1/#2/#3은 각각 **113.180초 / 93.723초 / 92.409초 성공**했다. 외부 launcher 시간은 115.234초 / 94.893초 / 93.157초다. 근거는 `phase7a-quick-diagnostic.log`, `phase7a-quick-diagnostic-2.log`, `phase7a-quick-diagnostic-3.log`. 세 실행 모두 독립 DB·계정·Portal/Server를 사용하고 종료·cleanup과 개발 DB fingerprint 불변을 확인했다. 앞선 중간 성공 횟수와 합산하지 않는다.

### 최종 Full smoke와 격리 안전성

`.\.venv\Scripts\python.exe scripts/dev.py smoke-full`은 최종 code에서 **621.653초 성공**했다(launcher 622.694초, `work/phase7a-full-smoke-native-restart.log`). Actual first round4.183초, corpse→ground29.191초, 동일 spawn respawn43.950초, protection expiry119.614초를 관찰했다. Production2.5/30/15/120초 설정을 사용했고 Quick 값이 유입되지 않았다. 적 회복은15초 유예 이후15→17의 점진 회복을28.193초에 관찰했다.

본부 보관·정산·의료/침대·승강기·상점, 실제 패배/복구, 수송차 정비부품 제출·두 gate·두 Boss·두 최종 보고·실제 XP 뒤 추가 훈련이 성공했다. 실제 구매/장착/교관 배분으로 T1 Lv4 HP126, 첫 보고 출입증의 T2 Lv6 HP166을 준비했으며 이는 단일 자동 연결 동선이지 7C balance simulation이 아니다.

같은 격리 DB의 owned Portal+Server를 종료/재시작하고 재로그인했다. Native UUID/sequence/quantity/location/tree·비광원 state·주무기 참조·개인/공용 보관·loot·party/world/elevator를 보존하며 광원은 정상 OFF/잔량 정산/참조 제거, combat/claim은 정리되고 corpse/respawn callback이 재예약됐다. 성공 후 owned process 종료와 임시 디렉터리 cleanup도 통과했다.

개발 DB의 작업 전후 SHA256은 `B1318296F505B9B7522FCBDEDFF7642A06CF055E9DE72802198C70E6B8A7F700`, size733184, mtime_ns1790080153765082800(UTC2026-09-22T12:29:13.7650828Z)으로 동일하다. 모든 실패/성공 smoke에서도 fingerprint 불변을 확인했다. 실제 DB apply/cutover는 하지 않았다.

### 최종 코드 Quick 연속3회

Full 성공 이후 실행 코드를 변경하지 않고 `.\.venv\Scripts\python.exe scripts/dev.py smoke`를 연속3회 실행했다.

| 실행 | smoke 결과/시간 | launcher 시간 | corpse/respawn/protection 관찰 |
| --- | --- | --- | --- |
| #1 | 성공91.901초 |92.686초|9.305/11.161/20.446초|
| #2 | 성공90.169초 |90.889초|9.104/11.382/20.829초|
| #3 | 성공88.972초 |89.579초|9.445/11.292/20.670초|

각 실행은 독립 fixture/SQLite/Portal+Server를 사용하며 shared 참여 보상·outsider 보호 거절·부분 지급·expiry·상점·relogin·process cleanup과 개발 DB 불변을 통과했다. 근거는 `work/phase7a-quick-final-1.log`/`-2.log`/`-3.log`다. 앞선 중간 성공·실패와 합산하지 않는다.

미해결 production P0/P1/P2는 발견하지 않았다. P3/harness의 잘못된 준비·관찰·restart 기대값을 보완했다. 이전 outsider 응답 timeout1건은 정확한 원인을 확정하지 못했지만 응답 진단 추가 후 Quick경로3회와 Full 보완 뒤 최종3회에서 재현되지 않았다. 이 이력은 reliability 참고 사항이며 원인을 해결했다고 단정하지 않는다. 최신 PR HEAD CI는 별도 마감 기록을 따른다. Browser/실제 OS IME/수동 1~4인 E2E/Canonical Legacy Migration Corpus는 7B, full balance·경비카빈 ammo/gross 약44.6%·fresh operational DB는 7C다. PostgreSQL/multi-server는 future infrastructure이며 설치/이관/접속/경쟁 검사를 하지 않았다.

### 기존 의존성 보안 알림 관찰

Push의 GitHub 기본 branch 경고를 read-only Dependabot API로 확인했다. 기존 open4건은 Twisted DNS compression-chain DoS(high)1건, Autobahn permessage-deflate payload 제한(medium)1건, Django REST framework(medium)2건이다. [기존 알림 목록](https://github.com/wonmin82/primal-zone/security/dependabot)을 별도 보안 triage 대상으로 기록한다. 이번 변경에서 도입한 의존성은 없고 설치·lock·운영 설정을 바꾸지 않았다. 해당 advisory의 현재 runtime 노출 조건/공격 재현은 수행하지 않았으므로 이 기능 기준선의 P0/P1/P2 재현 결과와 별도다.

### PR #35 CI 검증 snapshot

[Game checks37480587656](https://github.com/wonmin82/primal-zone/actions/runs/37480587656)는 HEAD `58a5cb8d5ef83de5bdb225cd8b9b0d7b7d4ddcf0`에서 `uv run python scripts/dev.py check`, `uv run python scripts/dev.py test --parallel 2`, `uv run python scripts/dev.py smoke`를 실행했다. Check 성공, pure201개/0.924초, integration569개/274.955초(runner280.853초), Quick50.076초 성공이다. 로컬 기준선200/568개와 추가 인프라 회귀를 합산하지 않는다.

이후 문서 마감만 추가하며 동일 로컬 게임 검사/smoke를 반복하지 않는다. 최종 PR HEAD의 새 CI 결과는 [PR #35 Validation](https://github.com/wonmin82/primal-zone/pull/35)에 정확한 SHA/run과 함께 별도로 기록한다. 위 snapshot 결과가 이후 HEAD의 CI 성공을 대신하지 않는다.

### 문서 마감 HEAD CI 실패 및 HQ 시각 fixture 보완 (2026-10-07)

HEAD `f3a418c55aba007351fdb3283ecb9b5ee30f431c`의 [run37481815990](https://github.com/wonmin82/primal-zone/actions/runs/37481815990)은 check·pure201개/1.231초·Quick49.144초 성공, integration569개/297.541초(runner304.242초)에서 `test_training_follows_actual_npc_safe_room_and_peace`1건 실패다. 훈련 거절 전후 전체 profile 비교가 실제 10초 자연회복 경계를 지나 recovery timestamp만 달라졌다. 실패를 성공 이력으로 덮어쓰지 않는다.

해당 fixture의 `typeclasses.explorers.time`을100으로 고정하고 초기 recovery를 정산했다. Production 회복·훈련 권한·수치는 변경하지 않았다. `.\.venv\Scripts\python.exe scripts/dev.py test tests.test_hq_services --parallel 2 --reverse`는6개/14.215초(runner28.428초) 성공했고 `scripts/dev.py check`와 `git diff --check`도 성공했다. 게임/smoke 코드가 동일하므로 기존 로컬 전체 기준선·Full·최종 Quick3회 결과를 유지한다. 보완 HEAD의 전체 suite는 최신 CI에서 다시 확인한다.

## Phase 6 targeted validation (2026-10-06)

시작 main `94bc1e788fec5547841fb5f87e105854a69cc92b`, branch `codex/content-balance-full-migration`에서 실행했다. 아래 개수는 각 실행의 결과이며 서로 합산하지 않는다. 실제 플레이 DB에는 migration apply/cutover를 실행하지 않았다.

```powershell
.\.venv\Scripts\python.exe scripts/dev.py test tests.test_item_migration tests.test_phase6_runtime tests.test_item_entities tests.test_equipment_entities tests.test_firearms tests.test_shop_entities tests.test_rewards tests.test_regions tests.test_loot_entities tests.test_currency_loot tests.test_credentials tests.test_lighting_entities tests.test_item_interactions tests.test_incinerator tests.test_recovery --parallel 2 --reverse
```

위 integration targeted227개/123.185초(runner132.233초)는 성공했다. 이후 raw flashlight preflight와 profile 누락 방어선을 포함한 dedicated `scripts/dev.py test tests.test_item_migration tests.test_phase6_runtime --parallel 2 --reverse`는23개/21.810초(runner31.514초) 성공했다. 최신 PR HEAD의 CI run/SHA는 PR Validation에 별도로 기록한다. CI의 전체 자동 suite/Quick smoke와 로컬 targeted 검사를 구분한다.

- 개발 중 초기 migration6개는 in-memory SQLite URI를 offline override가 거절해5건 오류가 있었다. test override를 SQLite memory URI로 제한해 보완한 뒤6개/8.002초 성공했다. 초기 content pure5개는0.024초 성공했다.
- 초기 영향 범위 통합175개는8실패/7오류였다. raw loot entry 정규화 순서, unknown definition 오류 형태와 ordinary enemy bootstrap의 잘못된 HP 복원을 고쳤다. 최종 stable ID/가격/drop/structured modifier로 기존 fixture를 갱신한 뒤 관련108개/64.061초(runner73.590초)가 성공했다.
- pure94개는 이전 definition/가격·numeric column fixture에서10실패/61오류가 있었고, 이후2실패/1오류→1실패를 보정해94개/0.915초 성공했다. unittest를 저장소 루트에서 실행한 import 오류는 game cwd로 수정했다. production fallback이나 확정 수치 변경으로 해결하지 않았다.
- 추가 integration113개는5실패/4오류였다. native Credential 파생 inventory 기대값·명칭 substring·recovery 시각·partial pickup 인자·Boss scaling 기대값과 기존 Lv4 준비 fixture를 수정했다. 관련87개에서 준비 fixture 한 건이 추가 실패했고, 최종 Lv4 평균 장비/기술/소비품 준비로 보정한 뒤 migration/runtime/combat/shops36개/36.468초(runner46.315초)가 성공했다. 이후 runtime version과 profile 누락 방어선은 위 최종 targeted에서 별도 검증한다.
- 최종 pure 확장 명령(game cwd): `..\.venv\Scripts\python.exe -X utf8 -m unittest world.test_final_content world.test_item_definitions world.test_shop_rules world.test_equipment_engine world.test_firearms world.test_economy world.test_recovery world.test_rules world.test_shops world.test_settlement world.test_progression`은113개/0.706초 성공했다. 첫113개는 이전 Boss DEF를 전제한 penetration 피해 기대값 한 건에서 실패했고, 최종 carbine 공격8/shooting+2%/Boss DEF6에 맞춰 기대값을105/150으로 보정했다.
- 격리 Quick smoke 첫 세 실행은 party claim outsider 거절 단계에서 실패했고 각각 play DB fingerprint 불변과 own process 종료를 확인했다. native profile binding의 동일 snapshot 중복 조회와 수량 delta가 없는 저장의 불필요한 item lock/query를 줄여 재검증한다. 실제 item delta는 기존 owner→UUID lock과 stale quantity 재검증을 유지한다. production combat/recovery/protection 타이머는 변경하지 않는다.
- `scripts/dev.py check`: 최종 코드 검사 성공. `git diff --check`: 공백/EOF 오류를 수정한 뒤 성공. settings_test의 `makemigrations item_entities --check --dry-run`: 미생성 schema 변경 없음.
- `world.balance_sanity.report()`: Lv4 능선 Boss basic12/heavy9, Lv7 밀림 Boss13/10 opportunities. DEF10에서 raw30의0/30% penetration은20/22 피해다. 대표2H/1H+shield/1H+offhand/dual 조합은21/4,19/6,19/4,19/4 ATK/DEF다. 경비카빈 vs 경비기4발 비용12칩은 loot EV26.905의44.6%로 목표보다 높아 Phase 7 검토로 남긴다. EV와 모든 acquisition/가격은 [final-content.md](final-content.md)를 따른다.
- local full suite·smoke-full·전체 browser/multiplayer·OS IME·PostgreSQL contention·multi-server stress·full balance simulation은 미실행이다. JS/CSS/template 변경이 없어 browser/node/정적 asset 수집을 추가하지 않았다. Web shop/action 및 native state는 서버 payload 테스트로 검사한다. Full smoke helper의 최종 장비명과 이미 해제된 fixture를 맞췄으나 full closeout은 실행하지 않았다.
- 운영 backup/offline/dry-run/apply/verify/cutover 절차는 [item-migration.md](item-migration.md)에 문서로만 작성했다. 테스트는 격리 DB를 사용한다. 작업 중 플레이 DB SHA256은 `B1318296F505B9B7522FCBDEDFF7642A06CF055E9DE72802198C70E6B8A7F700`, size733184, UTC mtime2026-09-22 12:29:13으로 유지됨을 대조한다.

Phase 6 후속 검증: 중복 snapshot/query와 수량 변화 없는 저장의 lock 비용을 줄인 뒤 관련 `tests.test_phase6_runtime tests.test_item_migration tests.test_shop_entities tests.test_credentials --parallel 2 --reverse`는43개/36.212초(runner45.304초) 성공했다. native 기존 Boss unique 보존·복수 ON fixture를 추가한 dedicated25개/23.130초(runner32.440초)도 성공했다. 네 번째 Windows Quick smoke는 파티 공동 전투·outsider 거절을 성공했으나1초 corpse/2초 protection 경계를 지나 보호된 시체 회수 검사에서 실패했다. 플레이 DB 불변과 own process 종료는 모두 확인했다. Ubuntu의 최신 HEAD CI Quick 결과는 별도로 기록한다.

Decision interpretation: 최종 T1 drop에 회수부품이 없어 발전기 수리가 불가능한 점을 사용자에게 확인했다. 승인에 따라 수송차 보급상자에서 회수부품3개를 기존 보상과 함께 한 번 지급한다. drop 확률·수리 비용·one-time flag는 유지한다.

승인된 수송차 보급상자 보완 이후 관련73개/57.427초 실행에서 기존 보급상자 출력 기대값 한 건이 실패했다. 새 보상 출력과 일치하도록 fixture를 보정했으며 실제 native 발전기 제출은 수송차 보급상자의3개를 사용하도록 연결했다. 후속 재검증 결과는 마감 기록에 남긴다.


최종 보완 검증: cache 보상 안내의 이전 기대값으로 관련73개 중1건 실패한 뒤 기대값을 새 보상으로 맞췄다. 이후46개 실행에서 tests.test_text의 이전 시작 장비/숫자 column/단일 scrap drop 기대값3건이 실패했다. 실제 최종 장비와 독립 resource/special roll 계약에 맞춘 후 `scripts/dev.py test tests.test_text tests.test_phase6_runtime tests.test_item_migration tests.test_integration.GameplayIntegrationTests.test_cache_reward_is_personal_and_once_only --parallel 2 --reverse`는38개/35.987초(runner50.940초) 성공했다. 승인된 cache를 실제 generator 재료로 제출하는 native 경로도 포함한다. 추가 maintenance 방어선 전용1개는0.651초(runner11.125초) 성공했고 apply/cutover 거절 시 profile/rows/ledger/sequence/marker 불변을 확인했다. game cwd의 `..\.venv\Scripts\python.exe -X utf8 -m unittest world.test_rules world.test_final_content`는43개/0.500초 성공했다. 최신 check/diff도 성공했다. 실행별 개수는 합산하지 않는다.

### PR #34 최초 CI와 package import 보정

문서 HEAD `0d80f64a23a1b7fb202fd044cb042b7dfa1e20b3`의 [Game checks37433325751](https://github.com/wonmin82/primal-zone/actions/runs/37433325751)는 check 성공, 순수198개 중 discovery import1건 오류로 test 실패이며 통합은 시작하지 않았다. 새 item_migration package가 workflow/ORM을 eager import하여 Django 설정 없는 pure discovery에 영향을 줬다. package entry point에서 실제 호출 시 workflow를 import하도록 제한하고 Django가 미설정인 독립 프로세스에서 package import 성공을 확인했다. 관련 world.test_final_content 5개/0.017초와 migration/runtime targeted26개/26.267초(runner36.351초)가 성공했다. check/diff도 성공했다.

같은 HEAD의 Linux Quick smoke는21.718초 성공했다. 실제 first round0.643초, corpse→ground0.786초, respawn/protection1.782초와 공동 전투·부분 currency·권리·shop·relogin을 확인했다. 이는 Windows의 실패4회를 성공으로 바꾸는 근거가 아니며 서로 별도 기록이다. 보정 후 최신 HEAD CI는 별도 run/SHA로 PR Validation에 기록한다.

### PR #34 최종 콘텐츠에 따른 기존 회귀 fixture 보정

HEAD `dde2a6068761f3f5b9de63a2fc19ca3defd03309`의 [CI37433581120](https://github.com/wonmin82/primal-zone/actions/runs/37433581120)는 check·순수197개/1.143초·Quick26.295초 성공이며 통합552개/270.759초(runner276.931초)는12실패/11오류다. 이전 가격·scrap/weapon drop·armor ID·단순 slot column 기대값과 공유 suppress fixture의 HP 전제를 보정한다. trophy 한 entry가 하나의 allocation unit이라는 확정 규칙은 유지하며 currency의 각 group 권리를 함께 검사한다. historical legacy fixture는 별도 shield/offhand hands 배치를 표현하지 못하므로 해당 5종은 실제 native 착용·해제 명령/active reference/archive 불변 전용 회귀로 검사했다(1개/4.601초, runner14.957초 성공). production gameplay·가격·drop·allocation·scaling은 이 보정에서 바꾸지 않는다.

`tests.test_economy tests.test_equipment tests.test_growth_review tests.test_lifecycle tests.test_loot tests.test_targets tests.test_settlement tests.test_command_shortcuts --parallel 2 --reverse`의 관련97개/68.413초(runner77.772초)는 장비 화면의 이전 공격력 기대값1건에서 실패했다. 최종 정글장도+기본 공격은14, 전술방호복 방어는4로 기대값을 보정한 뒤 실패 method 전용1개/4.157초(runner13.109초)가 성공했다. 나머지96개는 첫 실행에서 통과했고 이후 해당 기대값과 native 전용 추가 회귀 외의 production/test 변경이 없어 재실행하지 않는다. check/diff도 성공했다. 실행별 수와 subcase 실패 수는 합산하지 않는다.

## PR #33 문서 마감 및 병합 검증

2026-10-06 문서 마감·병합 요청의 시작 HEAD는 `0e5be5e4fe162f993adc92db459cbeeeabb41bf8`, main은 `248c849470bb709259902bd7f35780894a4c7b78`다. 리뷰 HEAD의 [Game checks37411748278](https://github.com/wonmin82/primal-zone/actions/runs/37411748278)는 check·순수192개/1.055초·통합526개/242.912초·Quick smoke30.882초 성공이며 로컬21개와 합산하지 않는다.

마감 변경은 Task State와 이 검증 기록뿐이다. 실행 코드·테스트·설정·UI asset이 리뷰 검증 당시와 같아 아래 targeted21개/check 성공을 재사용하고 로컬 게임 검사·smoke·browser·node를 반복하지 않는다. 문서 경로·링크·명령과 과거 결과를 대조하고 git diff --check를 실행한다. 문서 HEAD 및 병합 commit의 자동 test/Quick smoke는 각각 새 run/SHA로 [PR #33 Validation/병합 마감 기록](https://github.com/wonmin82/primal-zone/pull/33)에 남긴다. 아래 병합 금지 설명은 이전 요청 시점의 범위이며 이번 명시적 병합 요청이 우선한다. 기존 PostgreSQL/multi-server·OS IME·전체 browser·migration·balance 공백은 유지한다.

## PR #33 출입증 소각 확정 문법 리뷰 검증

시작 HEAD `f60c6c5c08d0486aa49961bc4458651254f6e6ab`의 incinerator_service·tests.test_incinerator만 수정하고 아래 명령을 격리 settings_test DB에서 실행한다. 기존 Phase 5 결과와 재실행 개수를 합산하지 않는다.

```powershell
.\.venv\Scripts\python.exe scripts/dev.py test tests.test_incinerator tests.test_credentials --parallel 2 --reverse
.\.venv\Scripts\python.exe scripts/dev.py check
git diff --check
```

- 수정 전 새 confirmation regression2개(legacy/native)는10.026초, runner24.577초에 실패했다. 두 출입증의 1개 confirmation이 삭제되어 후속 불변 비교까지 실패 subcase16개가 발생했다. 이는 각각 별도 test16개를 실행한 숫자가 아니다.
- 첫 수정 후 관련20개/24.264초, runner34.269초 성공했다. 이후 숫자 이름의 ammo9mm/556/762를 실제 command로 1/N개/모두 소각하는 회귀를 추가했다. 공통 parser와 ammo 정의는 변경하지 않았다.
- 추가 회귀를 포함한 첫21개/23.908초, runner33.831초는9mm fixture의 잘못된 stable ID ammo_9mm로 생성 단계1건이 실패했다. 실제 정의 ID ammo_9로 fixture만 바로잡았고 production 정의는 변경하지 않았다.
- 최종 같은 targeted 명령은21개/23.191초, runner34.609초 성공했다. check와 git diff --check도 성공했다. 이전20개나 실패 실행과 합산하지 않는다. 최종 코드 검사 이후 문서만 마감하므로 게임 검사를 반복하지 않는다.
- malformed confirmed command와 service 직접 호출에서 profile·ItemEntity rows·ItemSequence·active refs·access 불변을 확인한다. 두 출입증 정상 확인/삭제·stable ID/local index·기존 재발급, 일반 붕대 수량/모두 및 일반 물품의 소각 확정 거절도 포함한다.
- local full suite·smoke-full·전체 browser regression은 요청 범위에 따라 미실행이다. JS/CSS/template 변경이 없어 browser/node/정적 수집을 수행하지 않는다. 이전 CI37406457142 성공으로 대신하지 않고 최신 PR HEAD의 test/Quick smoke를 새 run/SHA로 PR Validation에 기록한다. 기존 PostgreSQL/multi-server·OS IME·full migration·balance 공백은 유지한다.

## Phase 5 출입증·접근·상점·소각 검증

시작 main은 `248c849470bb709259902bd7f35780894a4c7b78`, branch는 `codex/credential-access-shops-incinerator`다. 아래는 Phase 5 미커밋 diff의 격리 settings_test DB 검사이며 Phase 1~4 결과나 재실행 개수를 합산하지 않는다. 실제 구조/명령은 [출입증·접근·상점](credentials-access-shops.md)을 따른다.

```powershell
.\.venv\Scripts\python.exe scripts/dev.py check
.\.venv\Scripts\python.exe scripts/dev.py test tests.test_credentials tests.test_access tests.test_shop_entities tests.test_incinerator tests.test_item_entities tests.test_item_interactions tests.test_headquarters tests.test_parties tests.test_integration tests.test_shops tests.test_equipment tests.test_firearms tests.test_settlement tests.test_text tests.test_rewards tests.test_regions tests.test_lifecycle tests.test_economy tests.test_command_shortcuts --parallel 2 --reverse
git diff --check
```

관련 pure 검사는 game 디렉터리에서 `../.venv/Scripts/python.exe -X utf8 -m unittest world.test_shop_rules world.test_shops world.test_settlement world.test_headquarters world.test_rules world.test_economy`를 실행한다. 최종 순수71개/0.661초 성공이다. 위 통합 명령은223개/156.765초, runner166.067초 성공이며 실패/skip은 없다. check/diff도 성공했다. 로그는 Git 제외 work/phase5-closeout-targeted.log다. 마지막 코드 검증 이후 문서만 갱신하므로 게임 검사를 반복하지 않는다.

회귀는 실제 임무 보고/출입증 재발급/고유 DB constraint·모든 operation 거절·숨겨진 owner scope·보상/profile/sequence 전체 rollback, 개인 access/예약 시설/제한실 퇴장/기존 ridge/방향·직접 이동, 실제 bootstrap 재실행, legacy/native 거래와 source/sink, 1/N개/모두·duplicate selector·장착 복사본 보호·loaded firearm 거절, fixture 탄창 잔탄 매입, 소각 same-room/perception/정확한 확정·burn→access loss→reissue, active-light 삭제 및 실패 원복을 포함한다. Web 서버 payload와 공통 후치 parser/개인 줄임말 회귀도 검사한다.

### 개발 중 실패와 재검증

- 최초 pure 명령을 저장소 root에서 실행해 world import 오류5개가 났으며 실제 test body는 실행되지 않았다. game에서 다시 실행했다. 초기 순수69개는 기존 catalog/방 개수/NPC 전제에서15개 실패, 보정 후69개는 전초 방 hint 기대값1개 실패했다. 최종 관련 순수71개는 위 명령으로 성공했다.
- 초기 통합61개/75.686초는 기존 본부 traversal이 모든 새 방에 무조건 입장할 수 있다고 가정한 subcase8개가 실패했다. 권한 없는 새 목적지의 거절을 기대하도록 해당 fixture를 맞췄다. 새 Phase 5 module의 첫30개/29.875초(runner38.796초)는 성공했다. 이는 이후 보완된 최종 전체 관련 검사와 별도다.
- 확대161개/114.461초(runner123.776초)는 정산소의 첫 객체가 정산관이라는 기존 fixture2개가 실패했다. 소각기가 함께 배치되므로 정산관을 이름으로 선택하고 hidden NPC 검사는 해당 정산관만 검사하도록 보정했다.
- 확대201개/143.536초(runner152.658초)는 legacy 여분 무기의 모두 판매 Web action 누락1개와 기존 총 방 수52 기대값1개가 실패했다. snapshot의 legacy 장착 복사본만 제외하고 기존 모두 판매 동작을 유지하며 새 방4개를 포함해 기대값56으로 맞췄다.
- 수정 영향4개 module의51개/39.894초(runner49.008초)는 경제 실패 비교 중 actual wall-clock 회복 경계가 넘어1개 실패했다. 해당 원자성 method의 Explorer 시각만100으로 고정했다. 나머지 검사와 출입증의 잘못된 확정 순서 거절은 통과했다. 이후 `tests.test_economy tests.test_command_shortcuts --parallel 2 --reverse`는40개/17.459초(runner26.800초) 성공했다. gameplay recovery 주기/공식은 변경하지 않았다.

최신 PR HEAD의 자동 Game checks/test/Quick smoke는 push 후 별도 run/SHA로 기록하며 baseline main CI37390803018 성공으로 대신하지 않는다. PR을 병합하지 않는다. 로컬 full suite·smoke-full·전체 browser/multiplayer matrix·OS IME·PostgreSQL contention·multi-server race·full-world migration·balance simulation은 요청의 단계별 전략에 따라 미실행이다. JS/CSS/template를 수정하지 않아 browser/node/정적 수집은 미실행이고 Web action은 서버 payload test로 검사한다. production 가격/수치/profile schema와 플레이 DB·비밀 설정을 변경하지 않았다.

### PR #33 최초 CI와 정의 fixture 보정

구현 HEAD `ed79f48dfce2df74d8774e7babaa1f2c7f336bed`의 [Game checks37406287020](https://github.com/wonmin82/primal-zone/actions/runs/37406287020)는 check와 Quick smoke30.118초 성공, test 실패다. 순수192개 중 출입증2개에서 기존 모든 max_stack=None 기대값이 실패했고 통합 suite는 시작하지 않았다. 출입증의 max_stack1/non-stack/unique_per_owner/burn 허용을 명시적으로 검사하도록 해당 순수 fixture만 보정했다. 일반 아이템의 max_stack=None/legacy transfer 정책 검사는 유지하며 실행 코드와 가격·규칙은 바꾸지 않았다.

game에서 `../.venv/Scripts/python.exe -X utf8 -m unittest world.test_item_definitions world.test_shop_rules world.test_shops world.test_settlement world.test_headquarters world.test_rules world.test_economy`는73개/0.808초 성공했고 check/diff도 성공했다. 마지막 production 코드가 같아 targeted223개를 다시 실행하지 않는다. 로컬71개와73개를 합산하지 않으며 최초 CI 실패를 성공으로 덮어쓰지 않는다. 이후 최신 HEAD의 전체 자동 test/Quick smoke 결과는 [PR #33 Validation](https://github.com/wonmin82/primal-zone/pull/33)에 새 run/SHA로 기록한다.

## PR #32 Phase 4 리뷰 수정 검증

기준 HEAD `13cb330eb5a28784bab48688a8afa11291582d14` 위 리뷰2건만 수정한 diff를 격리 settings_test DB로 검사했다. 기존 Phase 4 검증과 아래 결과를 합산하지 않는다.

```powershell
.\.venv\Scripts\python.exe scripts/dev.py check
.\.venv\Scripts\python.exe scripts/dev.py test tests.test_loot_entities tests.test_currency_loot tests.test_item_entities tests.test_loot tests.test_item_interactions --parallel 2 --reverse
git diff --check
```

- 최종 targeted97개/34.030초, runner43.880초 성공. check/diff 성공.
- 수정 전 generation 실물/화폐·claimed split 재현3개는 실패 subcase5개로 두 이슈를 확인했다. corpse/world split, hidden asset generation이 기존 구현에서 거절되지 않았다.
- 첫97개는 삭제 보호 fixture2개에서 실패했다(35.058초, runner45.424초). Evennia 직접 delete가 PROTECT 전에 marker Attribute를 제거해 새 integrity 검사에서 불일치를 감지했다. 실제 domain의 world_change 경계로 fixture를 보정한 뒤 해당2개는5.445초(runner14.993초) 성공했고 전체 관련97개도 위와 같이 성공했다. production 삭제나 화폐 semantics를 변경하지 않았다.
- 새 회귀는 marker 없는 실제 실물/화폐·잘못된 source owner 위치 row·양방향 integrity·빈 generation·reject 후 rows/quantity/state/claim/sequence/marker 불변, stale 입력의 corpse/world claimed split 거절, claim 없는 inventory split, partial pickup/merge와 full pickup의 split 미사용을 확인한다. 기존 legacy partial/권리·CurrencyLoot·ItemEntity rollback 회귀도 포함했다.
- 최신 리뷰 HEAD CI run/SHA·test/Quick smoke 결과는 [PR #32 Review fixes/Validation](https://github.com/wonmin82/primal-zone/pull/32)에 별도로 기록한다. 시작 HEAD의 CI37385084401 성공은 과거 기준이며 이번 HEAD 성공으로 대신하지 않는다.

리뷰 HEAD `f33ad30464088cb6b9bbb74e699590de94c29a40`의 [Game checks37389067401](https://github.com/wonmin82/primal-zone/actions/runs/37389067401)는 자동 check·순수190개/0.679초·통합487개/155.726초·Quick29.217초 성공이다. 로컬97개와 합산하지 않는다. 2026-10-06 후속 문서 마감/병합 요청에서는 실행 코드가 같아 로컬 검사를 반복하지 않는다. 문서 HEAD와 merge commit의 CI는 각각 새 run/SHA를 PR Validation/마감 기록에서 확인한다. 이전 실패 이력과 PostgreSQL/multi-server·IME·migration·balance 공백은 유지한다.

ClaimContext/payout pure helper·UI asset은 그대로여서 pure test와 browser/node를 반복하지 않았다. 요청 범위에 따라 local full suite·smoke-full·전체 browser/multiplayer matrix·OS IME·실제 PostgreSQL/multi-server 경쟁·full-world migration·balance simulation은 미실행이다. 자동 복구·legacy conversion·Phase 5+ 구현도 없다.

## Phase 4 LootClaim + CurrencyLoot 검증

새 구조와 legacy 대응은 [전리품 권리](loot-claims.md)를 따른다. 현재 작업은 시작 main `4d6a3057dbae08003cae8b5a082882135b31837b` 위 미커밋 Phase 4 diff로 격리 테스트 DB를 사용했다. 플레이 DB/schema에는 migration을 실행하지 않는다.

| 실행 | 실제 결과 |
| --- | --- |
| `.venv/Scripts/python.exe scripts/dev.py check` | 최종 성공 |
| game에서 `../.venv/Scripts/python.exe -m unittest world.test_loot_claims world.test_currency_loot` | 순수5개/0.001초 성공 |
| `.venv/Scripts/python.exe scripts/dev.py test tests.test_loot_entities tests.test_currency_loot tests.test_loot tests.test_combat tests.test_parties tests.test_item_entities tests.test_item_interactions tests.test_economy tests.test_lifecycle tests.test_targets tests.test_web_state tests.test_integration --parallel 2 --reverse` | 관련168개/60.964초, runner69.961초 성공 |
| 이후 native 생성 guard/owner lock·추가 rollback 테스트 보완 후 `scripts/dev.py test tests.test_loot_entities tests.test_currency_loot --parallel 2 --reverse` | 최종40개/13.991초, runner22.960초 성공. 168개와 중복 합산하지 않는다. |
| 격리 settings_test의 `makemigrations loot_entities item_entities --check --dry-run` | 해당 두 app에 model/schema 차이 없음 |
| `git diff --check` | 성공 |

개발 중 실물18개는 성공했다. 이어34개는 기존 금액+번호 혼용 금지 문법을 잘못 쓴 새 fixture1개에서 실패했다. 예시 이름 tests.test_multiplayer/test_party를 넣은106개 실행은 로더 오류2개, 실제 shared combat module을 잘못 tests.test_shared_combat으로 지정한112개 실행도 로더 오류1개였다. 실제 module은 test_combat/test_parties/test_economy로 확인해 위168개를 성공했다. 마지막 native38개는13.252초(runner22.306초) 성공했고 추가 rollback case의 메서드 배치 오류로 첫40개는 NameError1개에서 실패했다. 이력과 성공 개수를 섞거나 누적하지 않는다. 개발 check의 import 정렬4개와 테스트 블록의 unused/undefined 변수2개도 수정했다.

최종40개는 해당 메서드 배치를 복구한 뒤 성공했다. 그 뒤에는 문서만 마감했으며 같은 실행 코드를 반복 검사하지 않는다. 도메인 두 app의 schema 검사 전 전체 앱 dry-run에서 Evennia 기존 Tag index rename 제안이 출력됐지만 파일을 생성하거나 외부 패키지를 변경하지 않았다. 이번 schema와 ItemEntity app을 지정한 위 검사는 차이 없음을 확인했다.

회귀는 claim cardinality/location·PROTECT·party 해산·보호/자유·partial/full pickup·inventory merge·root 배정 단위·firearm tree·sequence rollback·source/claim/quantity stale·double pickup·corpse delete 후 rollback·부분/전량 화폐·0 share eligibility·offline/missing recipient·다중 payout rollback·currency decay·legacy no-lazy-conversion·selector/Web payload를 포함한다. UUID·sequence·canonical location·unique scope·tree policy·unknown operation·merge_state와 기존 공유 전투/파티/경제/명령 회귀도168개에 포함했다.

### 최소 Web 확인

기존 Quick harness로 별도 SQLite·fixture 계정·owned Portal/Server와 정적 파일을 준비해 기존 UI를 확인했다. full/Quick smoke scenario는 실행하지 않았으며 smoke 성공으로 기록하지 않는다. JS/CSS/template은 바꾸지 않았다.

- 보호된 강철마체테의 배정 대상 검증나 표시와 회수 버튼 비활성화를 확인했다.
- 자유 ammo×10의 회수 버튼은 native inventory×1/ground×9로 반영됐다.
- share0인 검증가의 `시체에서 3칩 가져`는 offline 검증나에게3칩을 지급하고17칩을 남겼다. 자기 wallet은 그대로였다.
- `2칩 가져`와 `칩 모두 가져`는 free6칩을2/4로 회수해 wallet150→152→156으로 표시됐다. `시체에서 칩 모두 가져`는 남은17칩을 검증나에게 지급하고 화폐 버튼을 제거했으며 보호된 실물은 남았다.
- console warning/error 없음. 임시 탭·owned process·성공 DB/로그 정리 완료, play DB fingerprint 불변. 전체 viewport/IME/multiplayer matrix는 실행하지 않았다.

### CI와 미실행

[PR #32](https://github.com/wonmin82/primal-zone/pull/32)의 구현 HEAD `8e199b6df30a649fc567ef3baee75f3353286982`에서 [Game checks37384065998](https://github.com/wonmin82/primal-zone/actions/runs/37384065998)가 test/smoke success다. 자동 check·순수190개/1.038초·통합482개/197.032초·Quick27.517초를 확인했다. 문서 마감 commit은 실행 코드가 동일하여 로컬 테스트를 반복하지 않으며, 최종 문서 HEAD의 CI run/SHA는 PR Validation에 별도로 기록한다. 시작 main CI37378988784 attempt2 success는 과거 baseline이고 이번 결과가 아니다. 자동 전체 suite의 개수와 로컬168개·native 재검증·순수5개는 합산하지 않는다.

문서 마감 HEAD `bcaf0887bce0a3d9a3a7be2581448683d18d1700`의 [CI37384558940](https://github.com/wonmin82/primal-zone/actions/runs/37384558940)는 smoke success, test failure(통합482개 중 distant-view 1개)였다. `test_gate_preview_does_not_unlock_or_traverse`의 recovery boundary가 실제 시각 1791240390→1791240400으로 넘어 profile 비교가 실패했다. Phase 4 gameplay 회귀가 아닌 기존 wall-clock flaky로 확인했고, 실행 지침74에 따라 해당 테스트의 Explorer 시각만 기존 observation fixture100에 맞췄다. gameplay/recovery 공식은 변경하지 않았다. `scripts/dev.py test tests.test_distant_view --parallel 2 --reverse`는14개/10.895초(runner23.041초) 성공했고 check/diff도 통과했다. 최종 수정 HEAD CI는 PR Validation에서 별도로 확인하며 실패 이력을 성공으로 바꾸지 않는다.

요청한 단계별 전략에 따라 local full suite·smoke-full·전체 browser/multiplayer matrix·OS IME·실제 PostgreSQL contention·multi-server concurrency·full-world migration·balance simulation은 미실행이다. Credential/access/shop V2/incinerator·drop/content/balance tuning은 구현하지 않았다.

## Phase 3 Lighting + Firearm 검증

[Phase 3 실제 검증 기록](phase3-validation.md)에 명령·개수·실패/재검증·최소 Web 확인과 미실행 범위를 구분했다. 순수/domain103개와 격리 DB targeted167개 성공을 서로 합산하지 않는다. 새 Lighting/Firearm 계약은 [광원·총기](lighting-firearms.md)를 따른다. 사용자 요청대로 이번 단계의 local full suite·smoke-full은 생략하고 최신 PR HEAD의 자동 전체 suite/Quick smoke를 별도 확인한다.

native fixture에서 두 광원의 독립 잔량/only-one-ON·readonly projection·소진·배터리 원자성·logout/shutdown·외부 이동/삭제/실패 rollback을 확인한다. 세 firearm family·한 magazine socket·acquisition 형태·자동/명시 reload·동률 sequence·no-op·combat opportunity·loose ammo 전량 unload/merge·실제 발사/빈 총기 resource ordering을 확인한다. legacy 손전등/총기와 Phase 1/2 회귀도 포함한다. 기존 플레이어를 초기화하거나 자동 Entity 변환해 검증하지 않는다.

PR #31 리뷰 회귀는 실제 dispatcher에서 `RECOVERY_INTERVAL`을 넘긴 시각으로 legacy 개인 보관 넣기/꺼내기, legacy/native 광원 켜기/끄기와 비전투 재장전의 즉시 회복을 검사한다. 별도의 시계 고정 조회 fixture로 native/legacy `날씨`의 광원 이름·켜짐·전원·잔량·현재 시야, LightSnapshot 단일 조회와 저장 불변을 검사한다. malformed/missing/None active 참조의 owned orphan OFF·경과 정산, 유효 active 보존·추가 orphan OFF와 foreign/storage 보호도 확인한다.

```powershell
.\.venv\Scripts\python.exe scripts/dev.py test tests.test_environment tests.test_lighting_entities tests.test_firearms tests.test_item_interactions tests.test_recovery --parallel 2 --reverse
```

이번 리뷰의 실제 결과·이전 실패 이력·최신 HEAD CI는 [Phase 3 실제 검증 기록](phase3-validation.md)을 따른다. JS/CSS/template 변경이 없어 이번에는 node·브라우저·정적 파일 수집을 반복하지 않으며 local full suite·smoke-full도 실행하지 않는다.

리뷰 HEAD `72fb9549e7d7def69478013e5afb31c855a30400`의 [Game checks37376220133](https://github.com/wonmin82/primal-zone/actions/runs/37376220133)는 자동 순수185개·통합442개·Quick smoke 성공이다. 로컬 리뷰18/86/36개와 합산하지 않는다. 2026-10-06 후속 병합 문서 마감은 실행 코드가 같아 로컬 검사를 반복하지 않으며 문서 HEAD와 merge commit의 CI는 각각 PR Validation의 새 run/SHA로 확인한다. 실제 PostgreSQL 경쟁·multi-server·OS IME·Phase 6 migration·balance 검증 공백은 그대로다.

## ItemEntity 1단계 검증

1단계는 gameplay cutover 없이 독립 Django domain만 추가한다. `tests.test_item_entities`로 위치·스택·순번·트리·고유 범위·rollback을, 기존 `tests.test_item_interactions tests.test_loot`로 이전/전리품 호환을 검사한다. 정의·이동 순수 검사는 game에서 `python -m unittest world.test_item_definitions world.test_rules world.test_headquarters world.test_shops`로 실행한다. 일반 플레이 DB에 테스트 fixture나 migration을 적용하지 않는다.

이번 단계의 사용자 계획은 로컬 targeted tests만 요구하고 전체 suite·smoke-full·Web/browser 전체 회귀·다인 전체 시나리오·전체 migration·balance simulation은 7단계로 미룬다. 실제 실행 결과와 기준 차이는 [작업 상태](CODEX_TASK_STATE.md), 모델/API 계약은 [ItemEntity 기반](item-entities.md)을 따른다. 아래 기존 gameplay 검증 기록은 당시 결과다.

### PR #29 리뷰 수정의 검증 기준

`tests.test_item_entities`는 테스트 전용 비스택 root/child로 root의 `equip=true`·child의 `equip=false`를 재현한다. root를 `equipment/hands`로 옮긴 뒤 child의 `inside`·같은 parent·`socket="magazine"`·sequence가 유지되는지 확인한다. 실제 firearm/magazine 콘텐츠는 fixture로도 배포하지 않는다. `give/drop/store/sell/burn/loot/consume`의 descendant 제한은 거절 후 전체 row·unique scope·발급기 불변을 검사한다. 미정의 operation 거절과 `operation=None`의 신뢰된 내부 이전도 구분한다.

merge는 현재 기본 계약의 전체 state 동일/차이와 테스트 안에서만 선택한 merge 관련 state 동일/차이를 각각 검사한다. LootClaim은 후속 단계이며 다른 claim의 병합 금지 계약만 유지한다. UUID·전역 sequence·split/merge identity·canonical 위치·cycle·PROTECT·개인 보관 owner·nested uniqueness·lock 순서·outer rollback·stale 입력은 같은 핵심 suite의 회귀 대상이다.

```powershell
.\.venv\Scripts\python.exe scripts/dev.py check
.\.venv\Scripts\python.exe scripts/dev.py test tests.test_item_entities --parallel 2 --reverse
git diff --check
```

2026-10-05 리뷰 구현 `8cfd14caaed33e5dd2789fe75a2fd5cc31422f92` 기준 로컬 targeted25개와 check가 성공했다. [해당 HEAD의 CI](https://github.com/wonmin82/primal-zone/actions/runs/37289716444)는 자동 전체552개·Quick smoke도 성공했다. 이는 로컬 전체 검사를 실행한 결과가 아니며 개수를 중복 합산하지 않는다. 이후 문서만 바뀐 마감에서는 링크·내용·diff를 검사하고 동일 코드의 로컬 게임 검사를 반복하지 않는다. 최종 PR HEAD와 병합된 main의 CI는 각 SHA로 별도 확인해 PR Validation에 기록한다. 실제 PostgreSQL row-lock 경쟁·multi-server concurrency·OS IME와 후속 통합 범위는 미검증이다.

문서 마감 HEAD `e3e4dff29aa198194a00f90ed9993f196d3953e3`의 CI에서는 기존 경제 실패 입력의 전체 profile 비교가 실제 자연회복10초 경계를 지나 실패했다. 해당 테스트의 시각만 고정하고 전체 비교·전리품 불변 검사를 유지했다. 후속 `scripts/dev.py test tests.test_economy --parallel 2 --reverse`의18개와 check는 성공했으며 실제 기록은 Task State를 따른다. gameplay 원자성 검사를 약화하거나 회복 규칙을 변경하지 않았고 이전 CI 실패를 최종 HEAD의 성공 근거로 사용하지 않는다.

## PR #30 Phase 2 리뷰의 검증 기준

장비 상세 모델과 조회 API는 [장비 설계](equipment.md)를 따른다. 실제 명령으로 기본 낡은마체테 장착 상태에서 강철마체테의 즉시 무장이 거절되고, 낡은마체테를 해제한 후 무장이 성공하는지 검사한다. Full closeout도 같은 명시 해제 순서를 사용하고 해제 직후 hands=None·장착 후 새 주무기 표시를 기다린다. 자동 교체 금지나 실제 gameplay 계약을 smoke 예외로 완화하지 않는다.

공통 active_weapon()은 legacy/Entity 모두 EquipmentItem 정보를 반환하고 hand_usage()도 공통 snapshot을 사용한다. legacy 장착 무기는 identity=None의 주무기이며 임시 Entity/UUID/profile 참조를 생성하지 않는다. 영속 row가 필요한 검사는 active_weapon_item()을 사용한다. 동일1H 무기 두 개에서 두 번째를 선택하면 상태·장비·소지품·Web가 같은 instance selector에 주무기를 표시해야 한다. 조회만으로 profile·row를 변경하지 않고 Entity 자동 선택·승계·stale·nested 이동·실패 rollback을 유지한다.

```powershell
.\.venv\Scripts\python.exe scripts/dev.py check
.\.venv\Scripts\python.exe scripts/dev.py test tests.test_item_entities tests.test_equipment_entities tests.test_equipment tests.test_text tests.test_integration --parallel 2 --reverse
.\.venv\Scripts\python.exe scripts/dev.py test tests.test_combat tests.test_recovery tests.test_environment --parallel 2 --reverse
git diff --check
```

수정 closeout의 실제 서버 검증이 필요할 때 다음 격리 Full을 사용한다. production scheduler를 기다리므로 Quick CI보다 오래 걸린다.

```powershell
.\.venv\Scripts\python.exe scripts/dev.py smoke-full
```

2026-10-05 리뷰 코드 HEAD `96a8fd2b1c7d5915121f622cb2cd337fd1b1bdd4`에서 로컬 targeted82개/39개·check·diff가 성공했고 Full438.541초도 통과했다. production30/45/120초·본부의 수정 장비 교체·두 임무·실제 Portal/Server restart·진행 보존과 cleanup, 플레이 DB fingerprint 불변을 확인했다. [해당 HEAD CI](https://github.com/wonmin82/primal-zone/actions/runs/37312294397)는 순수179개·통합404개·Quick30.526초 성공이다. 로컬/CI/이전 실행 개수를 합산하지 않는다. 문서 마감에서는 같은 코드의 로컬 검사·Full을 반복하지 않고 새 문서 HEAD와 병합된 main CI를 각각 확인한다. 전체 브라우저·OS IME·PostgreSQL 경쟁·multi-server·Phase 7 전체 matrix·전체 변환·balance simulation의 성공을 의미하지 않는다.

## 기존 gameplay 절차: PR #28 견제와 교관

1. 격리 캐릭터 두 명으로 같은 적에게 견제를 적용한다. 문자열 source ID별 효과가 공존하고 각자 자신의 Rank만 교체/갱신/보존하는지 확인한다. R10 두 명34.39%, 네 명56.95%, 보스 네 명32.92%는 순수 helper로 검사한다. public 적에 두 파티8명이 참여해도 source를 모두 유지하며 최종 감소율만 네 명 기준으로 제한한다. cap 상태에서도 모든 효과를 소비한다. boss=True/quest 없음과 boss=False/quest 존재 fixture는 각각 보스/일반 수치를 사용해야 한다.
2. 적 attack event에서 모든 횟수가 각각1 줄고0은 제거되는지 확인한다. telegraph는 추가 소비하지 않는다. 도망·마지막 참가자 이탈·claim timeout·Enemy 이동·사망·respawn 후 효과가 없어야 하며 HP 유예 중에도 재교전에 남아서는 안 된다.
3. 간파/견제 실행 후10초 전 재예약을 거절한다. 실제 계정 재로그인·session 복원·서버 종료 경로·기술 재분배·전체 재훈련 이후에도 absolute deadline을 유지한다.
   정신력 부족 시 다섯 기술의 이름과 실제 레벨 비용을 안내하고 전체 profile과 대상 상태가 불변인지 확인한다. cooldown 중이면 기존처럼 cooldown 안내가 먼저다. 동료 치료는 전투 안팎 모두 실패 시 양쪽 자원·예약·cooldown·대상 HP가 불변이어야 한다.
4. 특성/기술/전체 초기화는 해당 scope만 바꾸고 결과 숫자는 실제 available 총량과 같아야 한다. HP/정신력 무료 회복과 cooldown 초기화는 없어야 한다.
5. SkillTrainer8명·AttributeTrainer4명의 보기에서 역할·담당 입력만 확인한다. 현재 Rank/특성/남은 예산/상세 효과는 없고 각 NPC의 대화가 서로 달라야 한다. 훈련관리관만 세 재분배를 안내한다. Web NPC context와 growth panel은 기존 provider 명령을 계속 제공해야 하며 Room-owned 성장 action은 없어야 한다.
6. bootstrap 반복으로 Enemy/교관 ID와 profile v10·공유 loot/파티를 보존한다. source 없는 옛 suppression은 제거하되 현재 교전의 새 suppressions는 유지한다. 최종 check/test·Quick/Full smoke와 Node client 검사 및 수집 후 대표 desktop/mobile 화면을 확인한다. 실행 결과는 Task State와 PR의 해당 HEAD Validation에 기록한다.

## 현재 절차: 정신력과 주기 회복

격리 DB의 테스트 캐릭터로 확인한다. 일반 플레이 DB를 초기화하거나 fixture 상태로 덮어쓰지 않는다.

1. 새 profile은 v11·정신력 40/40이며 Lv5/지혜 0은 60, Lv10/지혜 5는 105다. v8 이하 fixture는 기존 진행을 유지하고 현재 최대 정신력으로 migration한다. profile_snapshot만으로 저장·시계 초기화가 발생하지 않아야 한다.
2. 부족한 HP/정신력으로 9초를 보내고 이동·장비 변경·전투를 시작한다. 현재 수치는 그대로이고 다음 고정 10초 경계에서만 정수 기여가 지급돼야 한다. 짧게 여러 번 계산한 결과와 offline batch를 비교한다.
3. 비전투 HP는 2+max_hp/60, 정신력은 4+max_mental/20의 분당 기본률이다. 의무실 6/2·중앙홀 2/2·관리동 2/1·옥상 0/2를 더하고 staging에는 추가하지 않는다. 전투에서는 장소 보너스와 기본 HP만 제외한다.
4. 실제 계정 logout/login으로 의무실의 offline 회복 후 대기실 시작을 확인한다. 기간 중 만료하는 효과는 만료 전만 계산한다. live session at_sync와 서버 restart에서는 기존 위치·단일 timer를 확인하고 offline 캐릭터에 timer가 없어야 한다.
5. HP full/정신력 부족에서 진료는 거절하고 휴식은 두 자원을 채운다. 붕대·음식·진료와 패배는 정신력을 바꾸지 않으며 full 자원의 credit을 남기지 않는다. 패배의 HP 1·최대 10칩 손실과 의무실 이동은 유지한다.
6. 적에게 피해를 주고 도망한다. 15초 유예 동안 HP가 같고 이후 경계에서 일부만 회복한다. 재교전은 그 HP이며 빈 방은 tick 없이 다음 접근에서 경과를 계산한다. 죽은 적은 회복하지 않고 기존 45초에 재생성한다.
7. 최종 collectstatic 후 1440px desktop·1100px·390px에서 HP/정신력/XP meter와 메인 scrollback의 prompt, 현재 숫자의 색, 3×3 compass/SURROUNDINGS를 확인한다. 입력창 위 고정 prompt는 없어야 한다. 과거 prompt는 남고 위로 읽는 중 새 prompt가 강제로 아래로 이동시키면 안 된다. overflow/clipping·console 앱 error/warning을 확인한다.
8. 상태·잘못된 명령·이동·공격·치료·진료·휴식의 결과 뒤 prompt가 하나여야 한다. 빈 Enter와 공백 Enter는 서버 최신 값의 prompt만 추가하고 command echo/↑↓ history에는 넣지 않는다. 지난 10초 경계와 Enter 연타를 비교해 중복 회복이 없어야 한다.
9. 자동 전투 공격 메시지에는 prompt가 붙지 않으며 자연회복으로 실제 정수 자원이 바뀔 때만 추가된다. 같은 이벤트 구간의 전투 메시지가 먼저 나와야 한다. 패배는 구조/손실·의무실 화면 뒤 최종 HP 1 prompt를 하나 출력한다. 새 로그인은 방/환영 출력 뒤 하나, logout은 없음이다.
10. Telnet 실제 text-session 경로에서 결과→prompt channel 순서·blank·회복·패배·중복을 확인한다. progressive 입력 대기/완료와 blank의 비응답 경로를 확인한다. 실제 OS IME와 Telnet font 렌더링은 별도 수동 검사다.
11. 일반 명령·실패·채팅·접속자와 compass/quick/context 버튼을 실행해 `[ 자원 ] > 명령` 한 행인지 확인한다. 별도 `› 명령` 행이 없어야 한다. 자동 적 공격 뒤 상태를 입력하면 과거 prompt와 공격 메시지를 보존하고 최신 서버 값의 입력 행을 끝에 추가해야 한다. 자연회복 prompt 뒤에는 가장 최신 행에 붙는다.
12. 빈/공백 Enter는 command span/history 없이 새 서버 prompt만 추가한다. ↑/↓는 실제 명령과 버튼 명령을 되짚고 idle은 제외한다. 60초 keepalive 전후 echo/prompt/history가 없어야 한다(정상 회복 prompt는 별개). 위로 읽는 비동기 출력은 scroll-lock, 직접 제출은 bottom 이동이다. 390px에서 `어린청소룡의 시체 2에서 회수부품 모두 가져`가 같은 입력 행에서 시작해 자연스럽게 wrap되고 가로 overflow가 없어야 한다.

자동 검사는 world.test_recovery·tests.test_recovery·tests.test_prompt와 의료/전투/성장/이동 suite를 사용한다. 계정 명령(접속자/종료) 뒤에도 context가 정리되고 실제 unpuppet/puppet 재접속에서 prompt가 정상 복원되어야 한다. Quick은 실제 정신력 경계 회복과 재접속, Full은 production 시체/보호/respawn·적 점진 회복과 restart를 검증한다. 이후 실행 수치는 당시의 과거 기록으로 보존하며 새 결과는 최상단 Task State에 기록한다.

Web 입력 행 자동 회귀는 `node --test scripts/tests/test_web_prompt.cjs`로 실행한다. 별도 JS framework 없이 실제 client와 DOM/WS 경계를 검사하며 `tests.test_web_prompt`로 전체 suite에도 포함된다. Node.js가 없으면 그 검사는 skip이므로 실제 실행 여부를 결과에 기록한다.

## 네트워크 접속 기본값 검증

`tests.test_network_settings`는 다섯 서비스의 활성화·IPv4 bind·포트와 LAN IP/hostname의 HTTP Host 허용 및 자동 생성 키의 Git 제외를 검사한다. 실제 listener 검사는 설정 assertion과 별도로 수행한다.

1. 격리 DB/fixture와 새 `game/server/`에서 Portal과 Server를 cold start한다. 기존 플레이 DB를 초기화하지 않는다. 기본 TCP 8700~8704가 다른 서버에 점유돼 있으면 소유자를 확인하고 정상 종료 후 검사한다.
2. Windows `Get-NetTCPConnection -State Listen`으로 다섯 접속 포트의 `LocalAddress`가 `0.0.0.0`인지 확인한다. AMP/내부 HTTP 포트는 게임 접속 listener와 구분한다.
3. `http://127.0.0.1:8701/webclient/`와 loopback이 아닌 실제 LAN IPv4 주소의 같은 페이지를 각각 열어 HTTP 200·DisallowedHost 없음·로그인·게임 진입을 확인한다. WebSocket은 해당 접속 hostname의 8702 포트여야 하며 브라우저 console connection error가 없어야 한다.
4. Telnet greeting·SSL handshake·SSH banner를 확인하고 SSL self-signed key/cert와 SSH host key의 최초 생성을 파일 존재 여부로 검사한다. 키 내용은 출력하지 않는다. Git status/check-ignore/ls-files로 다섯 파일이 무추적·제외되는지 확인한다.
5. 테스트 프로세스를 종료하고 플레이 DB의 검증 전후 fingerprint를 비교한다. 다른 LAN 장치/외부 NAT 접속과 외부 클라이언트별 인증서 신뢰·SSH 인증은 실제 수행 여부를 따로 기록한다. 방화벽/공유기 설정을 검사 중 변경하지 않는다.

설정과 노출 정책은 [설치 안내](installation.md#네트워크와-자동-생성-키)가 기준이다. Quick/Full smoke는 loopback과 임의 포트의 격리 정책을 유지한다.

## PR #26 최종 검증 기준 (2026-10-04, 과거 기록)

실행 코드 기준은 `cf6dada2d35c79c01a5cc72e263b807e04639074`다. 문서 마감은 Markdown만 변경하므로 아래 결과를 재사용하며 새로 실행한 검사처럼 표현하지 않는다. 이후 코드가 바뀌면 실제 영향에 맞춰 재검증한다.

- 전체 pure 147 + integration 339 = 486개 성공, integration runner 132.635s. 관련 prompt/recovery/Web/text reverse·parallel 40개와 Telnet full-resource assertion 보강 뒤 recovery 14개가 성공했다. Node 표준 모듈의 실제 client 경계 9개도 실행됐다.
- Quick 51.212s와 Full 332.477s 성공. production corpse 29.903s/respawn 44.815s/protection 121.310s, 적 점진 회복·패배·두 임무/보스·Portal+Server restart와 재로그인을 확인했다.
- 1440/1100/390px browser에서 prompt 오른쪽 입력·자동 피해 뒤 과거 prompt 보존·최신 회복 행 결합·blank/history/button/Account/idle/scroll-lock·모바일 긴 명령 wrap을 확인했다. 앱 console 오류와 가로 overflow가 없었고 플레이 DB fingerprint는 불변이었다.
- [Game checks 37163420451](https://github.com/wonmin82/primal-zone/actions/runs/37163420451)의 test·smoke는 위 구현 HEAD에서 모두 success다. 문서 마감 최종 HEAD와 병합 main의 CI는 [PR #26 Validation](https://github.com/wonmin82/primal-zone/pull/26)에서 SHA와 run/job 링크를 확인한다.
- OS IME·외부 Telnet 클라이언트/font·browser의 실제 progressive 추가 응답은 수동 미검증이다. Telnet 정상 prompt 채널/ANSI·Web semantic 및 progressive/Account 완료의 자동 검증을 수동 검증으로 대신 표기하지 않는다.

## 정신력·회복 검증 기록 (2026-10-03, 프롬프트 변경 전 과거 기록)

최종 pure 145 + integration 325 = 470개, runner 152.662s 성공. 관련 recovery 14개와 전투·장비·정산·상점·지역·환경 73개를 `--parallel 2 --reverse`로 확인했다. check/node/diff 검사와 정적 파일 수집도 성공했다.

Quick 53.424s와 Full 361.952s가 성공했다. Full은 시체 29.542s·respawn 44.506s·보호 120.250s, 적 부분 회복 18→20/재교전, 실제 패배와 침대 양 자원 회복, 두 임무·보스·restart를 검증했다. 자연회복으로 달라진 패배 fixture 및 종료 전 전투 라운드 snapshot 경합의 초기 실패를 수정하고 재실행한 최종 결과다. 자세한 실패·재검증 근거는 [작업 상태](CODEX_TASK_STATE.md#완료-검증-2026-10-03)에 남겼다.

격리 browser의 desktop 1440px·중간 1100px·mobile 390px에서 정신력 meter, 별도 prompt, 자동 회복 중 로그 개수 불변, 지혜 투자 후 현재값 유지, 진료/휴식 차이를 실제 명령과 침대 버튼으로 확인했다. console 앱 error/warning과 가로 overflow는 없었다. 플레이 DB hash/mtime/size는 불변이고 성공 테스트 서버를 정리했다. OS IME와 별도 Telnet 클라이언트의 시각 검사는 수행하지 않았다.

## 현재 절차: 명령 체계·도움말·로그인

아래 절차는 최신 코드 기준이다. 이후 단계별 실행 결과는 당시 명령과 수치를 보존한 과거 기록이며 현재 어휘보다 우선하지 않는다.

1. 격리 DB의 일반 계정으로 로그인하고 출정 대기실을 확인한다. 소지품/가방/가진거/i/인벤토리/소가 같은 출력인지 확인한다. `단축어`의 이동 8개·정보 5개를 조회한다.
2. `귀환` 후 옥상의 북부터 시계방향 `ㅂ/ㅂㄷ/ㄷ/ㄴㄷ/ㄴ/ㄴㅅ/ㅅ/ㅂㅅ`와 반대 방향을 왕복한다. 영문 alias와 방향 보기, 고정 3×3 compass의 8↔1 전환도 비교한다.
3. 두 플레이어가 `승강기`에 들어간다. A의 `2층` 이후 A만 2층 중앙, B는 승강기 내부여야 한다. B는 `3층` 등 실제 Exit로 독립 이동한다. 공용 현재 층·운행·하차 명령은 없으며 `내려`·`내리기`는 unknown이다.
4. 의무실에서 치료/힐/heal은 정신력을 사용하는 플레이어 기술, 붕대 사용은 HP20 소모품인지 확인한다. 의무관 진료/treat와 침대 휴식/rest는 시설 서비스다. 회복/응급치료/firstaid·도주·액티브 방어는 명령으로 동작하지 않아야 한다.
5. 세 판매자에게 `상품`/`무기상 상품` 및 구매를 실행한다. 상점/메뉴/shop은 command가 아니다. 다른 본부 서비스와 가격·정산율을 확인한다.
6. 도움말 root의 여섯 분류, 이동/전투/아이템/성장/교류/편의 도움말, 소·ㅂㄷ 도움말, 파티 명령 detail, 입력 도움말을 확인한다. 8방향 이동은 command 색을 사용하지 않는다.
7. v7 fixture에서 heal Rank/예약 action과 old command 정의를 저장한 뒤 최신 v11을 로드한다. v8/v10의 정상 어휘·예약 이름 충돌 보존은 유지하고 v11은 안전한 리스트만 문자열로 이전한다. 소/ㅂㄷ/치료/힐/heal 신규 이름은 거절하며 가는 개인 이름으로 등록 가능하다. 채팅·대상 문자열과 비정상 원본 값은 보존하고 새로운 참조 복구는 하지 않는다. 상세 경계와 전체 삭제 직접 2단계는 [현재 줄임말 계약](command-shortcuts.md#프로필-v11과-구형-데이터)을 확인한다.
8. 밀림 또는 3층에서 로그아웃/로그인하면 대기실에서 시작하고 XP/보급칩/소지품/성장/임무/방문/줄임말이 유지되고 HP/정신력은 offline 회복만큼 증가할 수 있다. live-session reload 복원은 기존 위치를 보존한다.
9. 최종 collectstatic 이후 desktop·중간 breakpoint·390px browser에서 FIELD GUIDE 소지품, 치료/도망, inventory 붕대 사용, 상품/진료, 승강기의 실제 층 Exit 버튼을 실행한다. 전용 승강기 패널·내려 버튼은 없어야 한다. compass와 SURROUNDINGS 순서, console error/warning·가로 overflow·한글 clipping을 확인한다. OS IME는 별도 실제 입력 검증이다.

자동 검사는 `world.test_vocabulary`·`tests.test_vocabulary`와 기존 parser/줄임말/의료/상점/승강기/본부 suite, 전체 check/test, Quick live smoke를 사용한다. Full은 production timer와 restart/progression의 수동 검증이며 이번 변경의 실제 실행 여부는 PR 검증 기록을 따른다.

능력·경험치·Web 성장 화면에 숙련 XP/Rank가 없어야 한다. 현재 profile은 v13이며 여덟 기술은 모두 R1로 시작한다. 치료/힐/heal은 정신력 기술이고 붕대 사용은 독립 소모품이다. v7→v8의 과거 어휘 변환 이후에도 v10의 기술 환원·특성 예산 정규화가 적용되며 v11의 안전한 줄임말 이전과 기존 탐사·장비 데이터 보존을 함께 확인한다.

## 현재 절차: 보급칩 경제

1. 상태·소지품에서 칩 잔액을 확인한다. 빈 inventory도 잔액이 표시되고 칩 보기에는 보급국 설명이 나온다.
2. 같은 방의 일반 Player 두 명으로 1칩/20칩/전액 전달, 부분/전액 버리기, 칩 2 가져와 전액 회수를 실행한다. 0·음수·소수·초과 금액·전투·자기 자신·숨은/원격 대상은 실패하며 상태가 보존되어야 한다.
3. 일반 적을 처치한다. XP·kill은 즉시 증가하지만 잔액은 그대로이고 시체에는 정확한 칩이 남아야 한다. 시체에서 칩 모두 가져 후에만 잔액이 늘어난다.
4. 파티/공용 보스에서 각 그룹 몫과 참여자 snapshot을 확인한다. 한 명의 회수로 각 참여자가 분배받고 부분 회수 후 남은 몫의 합계가 quantity와 같아야 한다. 가입/탈퇴/리더 변경/해체로 옛 몫이 바뀌면 안 된다.
5. 시체 30초 → ground와 보호 120초를 실제 Full에서 확인한다. 남은 quantity/권리는 유지되고 outsider는 만료 전 차단, 만료 후 자유 획득한다. 기존 item 순번·광원·번호 선택도 함께 본다.
6. 무기상 상품·절단마체테 가치·무기상에게 절단마체테 판매를 실행한다. 현재 구매가 55칩/매입가 27칩이며 장착한 장비는 해제 전 판매를 거절한다. 붕대 모두 판매, 잘못된 상인·가격 없는 물품·임무 물품의 거절과 불변을 확인한다. 가격 기준은 [최종 콘텐츠](final-content.md)다.
7. desktop/390px에서 상태·소지품 잔액, 상품 가격, 가치/판매 action, 시체/ground 화폐·기존 item·take button을 실행한다. 파티 지급 후 양쪽 state, 재로그인 잔액, console error/warning·가로 overflow를 확인한다.

후속 리뷰 검증에서는 4명에게 8칩(각 2칩)을 배정한 뒤 7칩 회수로 남은 몫이 한 명의 1칩뿐이어도 원래 참여자가 마지막 분배를 trigger하는지 확인한다. outsider는 보호 중 거절되고 offline 수령자는 DB에 지급되며, 수령 객체 누락 시 entry/모든 잔액이 그대로여야 한다. decay 전후 자격·잔여 몫·기한을 비교하고 expiry 후 outsider 자유 획득도 확인한다. 초기 shares currency와 legacy item 조회가 저장을 바꾸지 않는지 확인한다.

Web에서는 붕대 3개로 기본 판매 5칩/1개와 모두 판매 총 15칩을 구분한다. 개별 장비 번호 선택과 장착품 판매 거절·해제 후 판매, 마지막 손전등 판매 뒤 active 참조 정리와 재구매한 새 Entity의 빈 전원, 남은 손전등의 독립 잔량 보존을 확인한다. 시체/바닥 버튼은 8칩으로 표시하고 칩 8칩처럼 선택자와 금액을 중복하지 않으며 칩/칩 2 명령은 유지해야 한다. 옛 4칩 붕대·강철마체테 60칩·profile light_sources 정책은 [Historical 경계](architecture.md#historical-profileblob초기-경제광원-경계)에 보존한다.

관련 자동 검사는 world.test_economy/tests.test_economy와 기존 reward/loot/targets/shop/regions/text suite다. Quick은 처치 즉시 미지급·2칩 부분 분배·보호/decay·만료 후 회수·가치/판매·재접속을 연결하며 Full은 같은 흐름과 production timing/restart/progression을 검사한다.

## 장기 성장 현재 검증 절차

- 훈련실에서 Lv.1의 힘 4 배분은 성공, 추가 배분·강타 배워는 예산 부족으로 실패한다. Lv.2 이후 강타 배워와 타격교관에게 강타 배워는 같은 NPC validation을 사용한다.
- 본부 4층 의료훈련실의 치료, 생존훈련실의 체질·호흡, 전술훈련실의 견제·지혜, 사격장의 사격·간파·민첩을 확인한다. 훈련관리실의 세 재훈련은 무료이고 현재 자원·cooldown은 초기화하지 않는다.
- 능력/기술/경험치에 숙련 UI가 없고 Lv.126 특성 80점, Lv.133 추가 훈련 132회·정신력 기본 331/지혜 MAX 411을 확인한다.
- 비총기 강타·총기 사격 제한, 간파 뒤 치료/호흡으로 유지 및 공격 적중으로 소모, 견제 공유 상태·보스 절반·attack event당 한 번 소비를 검증한다.
- 치료/힐/heal은 활성 명령이다. 붕대 사용은 HP 20·정신력 소비 없음이며 가득 차면 소비하지 않는다. 전투 지원 행동은 다음 공격 한 번을 대신한다.
- 기존 v9 캐릭터는 v11에서도 v10의 기술 R1·레벨만큼 재투자 가능한 훈련, cap/예산 내 특성 정규화와 기존 진행 보존을 확인한다. 재실행·read-only snapshot 및 안전한 줄임말 문자열 이전·충돌 원본 보존도 검사한다.
- Web desktop/mobile의 실제 NPC action과 성장 패널 버튼은 텍스트와 같은 명령을 사용한다. room-owned 성장 action·액티브 방어·숙련·응급처치 기술 버튼은 없어야 한다. 실제 OS 한글 IME는 별도 수동 확인한다.

## 과거 단계별 검증 기록과 당시 절차

## 당시 기준: 8방향과 고정 방향 인터페이스

1. 비전투 `귀환` 또는 승강기 `옥상` → `내리기`로 지원동 옥상 중앙에 간다. 지도와 Web에 북부터 시계방향의 여덟 실제 Exit가 보여야 한다.
2. `북동 보기`·`ne 보기`·`남서 봐`·`sw 봐`로 정찰한다. 현재 위치와 방문 기록은 바뀌지 않아야 한다.
3. 북/남, 북동/남서, 동/서, 남동/북서를 왕복하고 n/s·ne/sw·e/w·se/nw alias도 비교한다. 각 주변 구역에는 중앙으로 돌아가는 Exit 하나만 있다. `북동, 남서 해`도 중앙에 돌아온다.
4. desktop과 390px에서 옥상의 8개 버튼을 확인하고 북동 버튼으로 설비 구역에 들어간다. 남서 버튼 하나만 남아도 3×3 공간·중앙의 panel 내 좌표는 같아야 한다. 남서로 돌아온다. 글자 잘림·가로 overflow·앱 console 오류를 확인한다.
5. 오른쪽 DOM/화면은 SURROUNDINGS → PARTY → OBJECTIVE다. 1150px 이하 grid에서는 세 panel이 같은 첫 줄, 700px 이하에서는 같은 순서의 flex column이다. compass는 hint/context 위에 있다. 승강기·상점처럼 context action 수가 다른 방에서도 compass 위치와 footprint를 비교한다.
6. Telnet 방향도는 출구 0/1/4/8개 모두 30 cells × 5줄이며 `[현재]` 시작은 12열(0 기준)이다. 북/남 fullwidth 축과 방향 semantic 색이 유지되어야 한다. 실제 terminal/font의 glyph 폭도 별도로 확인한다.

### 8방향 브라우저 검증 (2026-09-29)

별도 guarded smoke SQLite/Portal/Server와 일반 Player fixture로 확인했다. setup의 `collectstatic --noinput`은 격리된 game 디렉터리에서 실행됐고 CSS/JS의 `?v=eight-directions`를 실제 로드했다. Chrome desktop 1424px에서 옥상 8개 → 북동 구역 1개 → 옥상, 승강기 0개 → 3층 중앙/복도 → 무기점을 이동했다. grid 높이 148px와 중앙 좌표는 출구·context 수에 따라 변하지 않았다. 승강기 층 선택/하차와 상점 상품 버튼도 실제 실행해 100C→40C·강철마체테 +1을 확인했다.

701px에서는 SURROUNDINGS/PARTY/OBJECTIVE가 같은 첫 줄이며 390px에서는 같은 순서의 flex column이고 3×3 compass를 유지했다. mobile 8↔1 전환에서도 중앙의 panel 내 좌표는 같았다(클릭 시 브라우저 자동 스크롤은 문서 내 배치를 바꾸지 않는다). 가로 overflow·대각선 text clipping·앱 console error/warning은 없었다. viewport를 복원하고 탭/owned server/temp DB를 정리했으며 일반 play SQLite SHA256·mtime_ns·size는 불변이었다. 검증 screenshot/log는 Git 제외 work에만 보관한다. 실제 OS IME·Telnet 클라이언트/font 렌더링은 미실행이며 텍스트 폭/semantic은 자동 검증한다. Full은 production gameplay timing 변경이 없어 반복하지 않는다.

최종 자동 검증은 check/node/diff 검사 통과, pure 115 / 1.975초·integration 282 / 139.278초·total 397·통합 runner 151.385초다. Quick smoke 68.232초는 기존 파티/점유/전리품·실제 timer·옥상/승강기/상점·재접속 흐름을 성공했다. 이 결과는 이번 branch의 새 실행이며 아래 과거 closeout 수치를 재사용하지 않는다.

<a id="현재-기준-본부-전체-연결-검증"></a>

## 본부 전체 연결 검증 (historical 절차)

아래는 2026-09-29 본부 1~7단계 완료 당시의 절차·검증 기록이다. 옛 본부 배치·정산 자원·승강기·재로그인 정책을 보존하며 현재 안내로 사용하지 않는다. 현재 본부 연결은 [본부 개편 검증](#본부-5층-개편-검증-2026-10-08)과 [계단·승강기 검증](#계단승강기와-출구-인터페이스-통합-2026-10-09), 플레이 경로는 [가이드](gameplay.md#본부와-탐사-지역)를 따른다. 각 과거 실행 수치·실패·PR OPEN 기록은 삭제하지 않는다.

1. 새 캐릭터는 출정 대기실에서 `남`으로 중앙홀에 들어간다. 재로그인은 저장 위치를 유지한다.
2. 중앙홀 `남` → 1층 중앙 `서` → `북`으로 보관실. 두 보기 버튼과 공용/개인 `붕대 넣어`·`꺼내`를 확인한다.
3. 보관실 `남` → `서` → `북`으로 정산소. 정산관 환율, 1개/N개/모두 정산과 Credits/resource 구분을 확인한다. 수리용 3개를 남기면 발전기에서도 사용할 수 있다.
4. 정산소 `남` → `동` → `동`으로 1층 중앙, `승강기` → `2층` → `내리기` → `동` → `북`으로 훈련실. TRAINING에서 기술 disclosure를 열어 학습·배분·재훈련 control을 확인한다.
5. 훈련실 `남` → `서` → `서` → `북`으로 의무실. HP 감소 상태에서 실제 의무관 치료와 침대 휴식 버튼을 확인한다. 둘 다 무료 full HP이며 패배 자동 회복 HP 1과 별개다.
6. `귀환` → 옥상, `승강기` → `1층` → `내리기` → `동` → `북`은 보급관. 3층 중앙 `동` → `북`은 무기상, `서` → `북`은 방어구상. 메뉴는 각 catalog만, 구매는 Credits만 사용한다.
7. 1층 중앙 `북` → `서`로 부두. 윤대장·탐사 동선만 남고 보관/훈련/의료/상점 서비스는 없다. `북`으로 초지에 들어가 실제 사냥·전리품 회수를 확인한다.
8. 낮은 HP에서 실제 적에게 패배하면 의무실·HP 1·최대 10C 감소·전투 종료다. 직접 치료/휴식 후 나갈 수 있다. 일반 귀환은 옥상이며 home은 부두다.
9. 데스크톱과 390px에서 SURROUNDINGS·hint·승강기·TRAINING·세 상점·resource/Credits·combat/loot control의 가로 넘침과 앱 console error/warning을 확인한다. 실제 OS IME는 별도 수동 검증이다.

자동 연결 검증은 `scripts/dev.py smoke-full`이다. 실제 restart와 두 임무/보스 최종 보고가 포함되며 production 30/45/120초도 매 실행에서 측정한다. Quick `smoke`는 빠른 CI 연결 검증으로 계속 분리한다.

### 본부 7단계 최종 로컬 검증 (2026-09-29)

시작 main `63dca1bf9366d60af06a1728f0aaefb2bfdb6526`, branch `codex/hq-final-closeout`. PR #13~#20 MERGED, 시작 시 열린 PR 없음과 main Game checks #106/run 36528666351의 test/smoke success를 확인했다. 아래 결과는 이번 최종 코드의 새 실행이며 과거 수치를 재사용하지 않는다.

| 검사 | 실제 결과 |
| --- | --- |
| `scripts/dev.py check` | 통과 |
| `scripts/dev.py test` | pure 101 / 1.875초, integration 252 / 84.920초, total 353, 통합 runner 94.315초 |
| `scripts/dev.py test world.test_smoke tests.test_hq_closeout tests.test_hq_services --parallel 2 --reverse` | 18 통과 / 14.875초, runner 23.496초 |
| `node --check game/web/static/webclient/js/primal.js` | 통과, JS 변경 없음 |
| `scripts/dev.py smoke` 즉시 연속 #1 / #2 | 45.956초 / 44.344초, 둘 다 성공·owned process 종료·temp 삭제 |
| `scripts/dev.py smoke-full` | 293.796초, 실제 restart와 두 임무/보스 최종 보고 포함, 성공·정리 완료 |
| Full 실제 첫 combat / corpse / respawn / protection | 2.835초 / 29.886초 / 44.501초 / 121.950초 |
| play SQLite 안전성 | 모든 실행에서 size 733184, mtime_ns 1790080153765082800, SHA256 `b1318296f505b9b7522fcbdedff7642a06cf055e9de72802198c70e6b8a7f700` 동일 |

전체 managed Object의 DB IDs/key/location/destination/aliases/stable tags/shop_id를 두 번 bootstrap 전후 비교했다. player profile 전체와 저장 위치, 공용 contents, 승강기 3층, facility/environment state가 같았고 integrity/stale는 비었다. malformed normalization·selector/poor/locked/distant privacy·멀티플레이 leader/leave/removal/XP/loot/한 명 패배 후 잔여 전투/rollback·동승 독립 하차는 기존 전체 integration 회귀가 유지한다.

Live Full에서는 보관상자/개인 보관함에 넣기·꺼내기와 일부 보관, 부품 7개 정산/3개 수리용 보존, 강타 Rank 2 학습, Doctor 치료, outsider 실제 패배·의무실 HP 1·최대 10C·Bed 회복, 옥상 귀환·3종 상점 구매·장착을 연결했다. 정비기록→발전기 부품 3개 소비→능선 보스→윤대장 보고, 길잡이→두 표식→신호전지 소비→두 번째 gate→밀림 보스→최종 보고가 actual 서버/명령/DB/WS로 완료됐다. 두 gate의 미충족 거절도 확인했다. RNG drop을 반복 기다리거나 결과를 fixture로 완료하지 않았다.

실제 restart 전 A는 승강기 3층에 있었고 B는 초지의 live claimed combat 중이었다. 공용 발전기와 상자·개인 보관·완료 임무·전리품이 있었다. harness가 같은 SQLite/설정/포트의 Portal+Server 두 프로세스를 실제 종료/시작한 뒤 세 계정 모두 재인증했다. DB identity/location/home=dock·XP/Credits/inventory/equipment/storage/growth/quests/discoveries/visited·파티·승강기·공용 contents·시설·환경 clock이 보존됐다. live combat/claim은 정리되고 남은 시체와 respawn은 실제 callback/sweep을 기다려 완료됐으며 모든 기존 loot entry가 ground에 유지됐다. forced OS crash 검증과 다르며 광원은 기존 off 정책을 따른다.

브라우저는 별도의 guarded 격리 SQLite/서버에서 일반 Player 권한 계정으로 진행했다. 대기실/중앙홀·보관 보기/넣기·정산 환율/모두 교환(부품 10→0, 1000C→1100C)·승강기 1/2/3층/옥상·TRAINING disclosure와 Rank 2 학습·Doctor/Bed full HP·세 판매자 메뉴/붕대·마체테·강화조끼 구매·부두 윤대장/서비스 버튼 없음·초지 실제 사냥/바닥 회수 버튼을 확인했다. DOM clientWidth/scrollWidth는 데스크톱 1234/1234, 390px override 375/375로 같았고 구매 control 시각 줄바꿈도 확인했다. 앱 console error/warning은 발견하지 않았고 Chrome extension의 async listener channel 종료 오류 3건은 구분했다. viewport override를 복원하고 탭·서버·temp DB/runtime credential 파일을 정리했다. JS/CSS asset 변경이 없어 cache version을 올리지 않았으며 fixture setup에서 격리 서버의 static을 수집했다.

근거는 Git 제외 `work/hq-closeout-tests.log`, `work/hq-closeout-quick1.log`, `work/hq-closeout-quick2.log`, `work/hq-closeout-full.log`, `work/hq-closeout-desktop.png`, `work/hq-closeout-mobile.png`다. 초기 관련 검사의 없는 모듈명/Evennia FK 필드명 기대를 바로잡고 실패한 새 검사부터 재검증했다. 개발 중 확장 Full 270.196초도 성공했지만 위 최종 Full은 restart callback 완료 polling까지 포함한다. assertion을 느슨하게 하거나 기존 테스트를 삭제하지 않았다.

실제 OS IME·강제 OS crash·Windows CI·PostgreSQL/운영 DB·모든 날씨/달 조합·모든 quest branching은 미실행이며 이 closeout의 의도된 non-scope다. live 주요 progression의 최종 보고와 production timing은 이번 Full로 새로 검증했다. test/smoke CI job은 그대로 분리하고 Full은 일반 CI에 추가하지 않았다. branch protection 설정은 수정하지 않았다. 최신 PR HEAD/CI는 PR Validation 및 완료 보고에서 직접 대조한다.

## 보기 별칭과 방향 정찰

- 현재 방의 `대상 보기`와 `대상 봐`, `대상 2 보기`와 `대상 2 봐`, `대상 모두 보기`와 `대상 모두 봐`를 비교한다. 적·시체·NPC·상자·가방 아이템과 단독 보기/봐에서 같은 정밀 정보를 제공해야 한다.
- 실제 출구가 있는 곳에서 `북 봐`/`n 봐`와 `북 보기`/`n 보기`를 비교한다. 남/s·동/e·서/w도 실제 Exit alias를 사용한다. 존재하지 않는 방향은 목적지를 임의 생성하지 않는다.
- 방향 정찰 전후 현재 위치와 `지도`를 비교한다. 관찰만으로 목적지가 방문 처리되거나 임무/발견·가방·상자·교전 상태가 바뀌어서는 안 된다. 미복구 상태의 습지→능선, 첫 보고 전 능선→밀림 입구, 신호 장치 가동 전 거목→연구구역은 차단 문장만 보이고 목적지 이름·설명·객체를 숨겨야 한다. 조건 충족 후 같은 방향 명령은 정상 정찰을 허용하고, 실제 이동도 정상이어야 한다.
- 세 경계의 `북 봐` 안내를 비교한다. 습지→능선은 잠긴 진입문, 거목→연구구역은 닫힌 출입문을 표현한다. 능선→밀림은 `북쪽으로 이어지는 길 너머는 아직 자세히 살펴볼 수 없다.`라고 안내하며 존재하지 않는 문을 묘사하지 않는다. 실제 `북` 이동은 기존 정비·윤대장 보고·신호 장치 안내를 그대로 사용한다. observe_message가 없는 검증 fixture는 `그 방향은 아직 자세히 살펴볼 수 없다.`를 사용하고, 관찰 허용 override는 이동과 view lock을 해제하지 않는다.
- 적이 있는 방은 이름·수량만 보이고 HP·정확한 번호·공격 안내는 없어야 한다. 시체는 종류·수량만 보이며 만료된 시체와 바닥 전리품은 숨긴다. 관찰 자체가 decay/respawn을 실행해서는 안 된다.
- NPC·발전기·신호 장치·공용/개인 보관함은 존재만 보인다. 새 generic ActionObject, 정비기록·탐사 표식·보급상자·늪지 보급품은 기본 원거리 숨김이다. 상자 contents·개인 storage·전리품 권한·행동은 표시하지 않는다. 플레이어는 이름 대신 탐사자 수로 표시하며 view lock이나 콘텐츠의 distant_visible=False를 존중한다.
- 살아 있는 적의 현재 방 보기는 콘텐츠의 local 문장을, 방향 보기는 distant 문장을 사용한다. 적이 respawning이 되면 양쪽에서 해당 존재 문장이 없어지고 환경 설명은 그대로여야 한다. 시체가 있으면 적 대신 시체 존재를 표시한다. 정적 환경에 적 움직임이나 hidden 객체가 중복으로 남아 있어서는 안 된다.
- 표시할 객체가 없는 방에는 `그 밖에 눈에 띄는 것은 없다.`라는 문장이 있어야 한다. 실제 방향으로 이동한 뒤 일반 보기를 실행하면 번호·시체 상세·바닥 물건 등 로컬 정밀 정보가 다시 보여야 한다. 이전 방에서 정찰한 적에게 원격 공격/회수/조사를 할 수 없어야 한다.
- 데스크톱과 약 390px에서 긴 관찰 문장의 줄바꿈과 의미별 색을 확인한다. SURROUNDINGS는 현재 방의 기존 버튼·방향도만 유지하며 원격 조작 버튼을 추가하지 않는다.

2026-09-27 후속 검증에서는 별도 DB의 웹 클라이언트에서 `북 봐`/`n 보기`의 동일 응답과 위치 유지, 중복 적·익명 탐사자 수, NPC·공용/개인 보관함·시체의 존재 요약, 작은 기록물만 있는 방의 빈 정찰 문장을 확인했다. 실제 이동 후에는 바닥 정제수·시체 전리품·상자 내용이 다시 보였으며 `시체 봐`, `원정 보관상자 봐`, `갈퀴사냥룡 2 봐`의 정밀 조회도 확인했다. 1366px와 390px에서 가로 overflow가 없었고 390px 화면 캡처로 줄바꿈·의미별 색을 확인했다. 실제 OS 한글 IME 조합은 미검증이며 한글 명령은 자동 문자열 입력으로 실행했다. 이번 후속 변경은 정적 파일이나 입력 JS를 수정하지 않았다.

2026-09-27 presentation/진행문 정책 후속 검증은 위의 초기 정찰 검증(`f3ccffa`)과 별도로 수행했다. 별도 DB에서 수몰된 도로의 환경 + 살아 있는 철갑등짐승 local 문장과 거목에서 `남 봐`의 distant 문장을 비교했다. 재생성 대기 상태를 준비한 뒤에는 같은 환경 설명에서 살아 있는 적 문장이 사라지고 시체만 표시됐다. 관측소는 원거리에서 관측 표식을 숨기고 `그 밖에 눈에 띄는 것은 없다.`로 끝나며 실제 입장 후에는 표식이 보였다. 신호 장치·NPC·공용/개인 보관함은 원거리 존재만 표시하고 내부 내용은 숨겼다.

닫힌 연구구역의 `북 봐`는 차단 문장만 표시했다. 실제 `신호 장치 조사`로 전지를 사용해 문을 연 뒤 같은 명령은 목적지 설명과 적 요약을 표시하며 현재 위치는 거목에 유지됐다. 1366px 문서 폭은 1351/1351px, 390px는 375/375px로 가로 overflow가 없었다. 390px 화면 캡처로 긴 한국어의 줄바꿈과 방향/적 시맨틱 색상을 확인했다. 콘솔 오류/경고는 없었다. 기존 플레이 DB와 정적 파일은 변경하지 않았고 검증 서버는 종료했다. 한글 명령은 자동 문자열 입력이며 실제 OS IME는 미검증이다.

2026-09-27 관찰 차단 문구 후속 검증에서는 별도 DB에서 윤대장 보고 전 능선의 `북 봐`가 `북쪽으로 이어지는 길 너머는 아직 자세히 살펴볼 수 없다.`를 표시하는지 확인했다. 물리적 문이나 목적지 내부 정보는 표시하지 않았고 현재 위치는 능선에 유지됐다. 390×844px 화면에서 문서 폭은 375/375px, 해당 메시지 폭은 303/303px로 가로 넘침 없이 줄바꿈됐으며 방향 semantic color가 유지됐다. 나머지 두 물리적 경계, 조건 충족 후 정찰, 이동 메시지와 관찰 override는 자동 테스트로 확인했다. 기존 플레이 DB는 변경하지 않았고 격리 서버는 종료했다. 실제 OS 한글 IME는 미검증이며 JS/CSS 변경이 없어 정적 파일 수집은 반복하지 않았다.

## 대상 선택과 전리품 문법

동일 이름의 Enemy 3개와 시체 3구를 **격리된 검증 DB**에 준비한다. 실제 플레이 DB를 초기화하지 않는다. 시간 경계 자동 테스트에서는 실제 sleep 대신 주입한 timestamp를 사용한다.

| 입력/상황 | 기대 결과 |
| --- | --- |
| `갈퀴사냥룡 보기`, `갈퀴사냥룡 2 보기`, `갈퀴사냥룡 모두 보기` | 기본 하나, 두 번째 하나, 같은 이름 전부를 표시한다. |
| `갈퀴사냥룡 공격` 반복 | 같은 기본 적을 선택하고 타이머를 중복 생성하지 않는다. |
| `갈퀴사냥룡 2 공격` | SURROUNDINGS의 같은 번호 버튼과 동일한 적을 선택한다. |
| `갈퀴사냥룡 모두 공격`, `갈퀴사냥룡 2 모두 보기` | 다중 공격과 배타적 선택자를 거절하고 상태를 바꾸지 않는다. |
| `시체 보기`, `시체 2 보기`, `시체 모두 보기` | 방 전체의 시체 순서에 따라 선택하며 전체 조회는 자연스러운 문장으로 설명한다. |
| 단일 시체에서 `시체 보기` | 상세에 `지정: 시체`, `회수: 시체에서 모두 가져`를 안내한다. 회수 후 빈 시체에는 회수 명령이 없다. |
| 시체 3구에서 `시체 2 보기` | 상세의 지정명·회수 명령이 SURROUNDINGS의 같은 시체와 일치한다. 안내한 명령 또는 2번 회수 버튼은 그 시체만 처리한다. |
| 바닥의 같은 아이템 2개에서 `회수부품 2 보기` | `회수: 회수부품 2 가져`를 안내하고, 실행하면 2번 entry에서 한 개만 회수한다. |
| 시체 A 만료 후 시체 B/C | B가 시체 1, C가 시체 2로 표시된다. 번호를 저장하지 않는다. |
| `시체에서 회수 부품 가져` | 기본 시체의 회수부품 한 개만 가져간다. ×3 entry는 ×2가 남는다. |
| `시체에서 회수부품 모두 가져`, `시체에서 모두 가져` | 기본 시체만 처리하며 다른 시체의 물건은 유지한다. |
| `시체 2에서 회수부품 가져`, `시체 2에서 회수부품 모두 가져`, `시체 2에서 모두 가져` | 두 번째 시체에서 각각 한 개, 같은 종류 전부, 모든 종류를 회수한다. |
| `모든 시체에서 회수부품 모두 가져`, `모든 시체에서 모두 가져` | 모든 시체의 회수 가능한 일치 물건을 배정자에게 지급한다. |
| `모든 시체에서 회수부품 가져` | 가져올 대상에도 모두를 붙이라는 안내와 함께 실패한다. |
| `회수부품 가져`, `회수부품 2 가져`, `회수부품 모두 가져`, `모두 가져` | 바닥의 첫 entry 한 개, 두 번째 entry 한 개, 같은 종류 전량, 모든 종류를 처리한다. |
| 내 파티/외부 파티의 시체가 섞인 전체 회수 | 내 파티 물건은 기존 assigned_player에게 가고 외부 보호 물건은 남는다. 일부만 회수해도 성공이다. |
| 보호 만료와 시체 TTL 경계 | 보호 만료 뒤 FFA, 시체 만료 뒤 DroppedLoot 보존, 중복 회수 없음. |
| `전체 회수부품 가져`, `시체에서 전체 붕대 가져`, `시체 모두에서 모두 가져` | 지원하지 않는 문법으로 거절한다. |

Room 본문은 `갈퀴사냥룡 두 마리가…`, `갈퀴사냥룡의 시체 두 구가…`와 지정 방법의 문장으로 표시해야 한다. SURROUNDINGS·버튼·상태/조작 control은 `시체 1 · 갈퀴사냥룡의 시체` 같은 compact 대상·번호·상태 표현을 유지한다. 시체 한 구일 때 Room 본문에 불필요한 번호가 없어야 한다. 상세 보기의 회수 안내는 단독 `가져`가 아니라 실제 출처/대상이 포함된 명령이어야 한다.

브라우저에서는 데스크톱/390px에서 위 기본·번호·전체 조회 및 회수, 번호 버튼의 실제 명령, 자연어 묘사, 긴 문장의 줄바꿈과 가로 넘침을 확인한다. 버튼과 직접 명령은 같은 서버 규칙을 적용한다. 자동 한글 문자열 입력은 실제 OS IME 조합 검증과 구분해 기록한다.

### 대상 선택 브라우저 검증 기록 (2026-09-27)

`origin/main`의 `d709890`에서 시작한 대상 선택 변경을 별도 검증 DB와 서버에서 확인했다. 기존 플레이 DB는 초기화하지 않았다. 중복 적 3개, 시체 3구, 파티원 배정 물건과 외부 탐사자 보호 물건을 준비했다. 긴 명령 비교를 위해 준비한 시체의 만료 시각만 검증 fixture에서 연장했으며 실제 사냥으로 생성한 시체는 기본 30초 만료를 사용했다.

- 직접 입력한 기본 공격과 번호 버튼의 2번 공격이 서로 다른 정확한 적의 HP를 감소시켰다. `갈퀴사냥룡 모두 보기`, 기본/2번/전체 시체 조회가 정상 출력되었으며 다중 공격은 거절되었다.
- 기본 시체의 한 개/같은 종류 전량/모든 전리품, 2번 시체의 모든 전리품, 모든 시체의 회수부품 전량과 전체 회수를 확인했다. 파티원에게 배정된 물건은 그 파티원의 가방에 지급되고 외부 보호 물건은 남았다.
- 바닥의 기본/2번 entry 한 개와 회수부품 전량 회수를 확인했다. 실제 사냥으로 생성한 시체가 만료된 뒤 `모두 가져`로 남은 회수부품과 강화조끼를 회수했다.
- 부두 귀환 후 실제 객체에서 생성된 윤대장 대화 버튼을 클릭하여 같은 텍스트 명령과 임무 수령이 동작함을 확인했다.
- 1366×900과 390×844에서 자연어 번호 안내, 시맨틱 색, 번호 버튼과 입력창을 확인했다. 문서 가로 폭/scrollWidth는 각각 1351/1351, 375/375이며 로그는 745/745, 339/339로 가로 넘침이 없었다. 브라우저 console의 warning/error도 없었다.
- 한글 명령은 자동 문자열 입력으로 검증했다. 실제 OS 한글 IME 조합, 별도 Telnet 클라이언트의 번호 서술 렌더링은 미검증이다. 보호 만료·재번호·원자적 실패와 공유 보스/전리품 회귀는 자동 테스트로 확인한다.

### 전리품 상세 안내 확인 기록 (2026-09-27)

`origin/main`의 `3c0b36c`에서 시작한 `codex/loot-detail-actions`의 상세 표시 변경을 독립 검증 DB에서 확인했다. 초지에 시체 3구와 같은 이름의 바닥 entry 2개, 수송차에 단일 시체를 준비했다. 기존 플레이 DB는 변경하지 않았으며 준비한 시체의 만료 시각만 fixture에서 연장했다.

- Room의 다중 시체 자연어와 SURROUNDINGS의 `시체 2 · 갈퀴사냥룡의 시체` compact 표기가 유지됐다. `시체 2 보기`의 지정명·회수 명령이 같은 번호 버튼과 일치하고, 회수 버튼은 파티원 배정 물건을 그 파티원에게 지급했다.
- `회수부품 2 보기`는 `회수부품 2 가져`를 안내했다. 직접 실행하면 두 번째 바닥 entry만 ×3에서 ×2로 줄고 첫 entry의 ×3은 유지됐다. 모든 시체 회수 버튼은 회수 가능한 물건만 처리하고 외부 탐사자의 보호 물건은 남겼다.
- 단일 시체에서는 번호 없이 `지정: 시체`, `회수: 시체에서 모두 가져`를 안내했다. 안내한 명령으로 회수한 뒤 상세에는 남은 전리품이 없다고 표시하고 회수 안내를 생략했다.
- 1366×900과 390×844에서 상세 명령·시맨틱 색·줄바꿈을 확인했다. 문서 폭/scrollWidth는 1351/1351px와 375/375px, 로그는 745/745px와 339/339px로 가로 넘침이 없었고 console warning/error는 0개였다. 실제 OS 한글 IME 조합과 별도 Telnet 클라이언트는 미검증이다. TTL 재번호·권한·수량 경계는 자동 테스트로 확인한다.

공유 월드 버전의 가입, 파티, 사냥, 전리품, 성장, 임무와 재시작 복구를 확인하는 문서입니다.
게임 화면에서 입력할 명령은 `이렇게` 표시합니다. 명령은 한 줄씩 실행하고 결과를 확인한 뒤 다음 단계로 진행하세요.

## 1. 테스트 준비

### 서버 실행과 접속

현재 개발 PC에는 `E:\Work\primal-zone`에 실행 환경이 구성되어 있습니다.
서버가 실행 중이면 바로 [게임 화면](http://127.0.0.1:8701/webclient/)을 엽니다.
서버가 꺼져 있다면 PowerShell에서 실행합니다.

```powershell
Set-Location -LiteralPath 'E:\Work\primal-zone'
.\.venv\Scripts\python.exe scripts/dev.py start
```

첫 시작은 초기 준비 때문에 시간이 걸릴 수 있습니다. 서버 시작이 완료된 뒤 접속합니다.
새 PC나 새로 받은 저장소에서는 [설치 안내](installation.md)에 따라 필요한 도구, 의존성과 초기 설정부터 준비합니다.

기본 주소는 서버를 실행하는 PC에서만 사용할 수 있습니다. 휴대폰의 `127.0.0.1`은 휴대폰 자신을 가리키므로 이 주소로 개발 PC에 접속할 수 없습니다.
작은 화면 배치는 개발 PC의 브라우저 창을 줄이거나 개발자 도구의 기기 화면 모드로 확인합니다.

### 테스트 계정

- 관리자 대신 새 일반 탐사자 계정을 사용합니다. 처음부터 임무를 검증하려면 아직 진행 기록이 없는 계정이 필요합니다.
- 이름은 한글·영문·숫자·밑줄 2~24자, 비밀번호는 8~128자입니다. 추가 비밀번호 검증에 걸리면 화면의 안내에 따릅니다.
- 이름과 비밀번호를 입력하고 **새 탐사자 만들기**를 누릅니다. 이후에는 같은 정보로 **접속하기**를 누릅니다.
- 같은 계정은 한 세션만 허용됩니다. 두 사람 테스트는 서로 다른 계정과 브라우저 창을 사용합니다.
- 수동 플레이는 접속한 서버 DB에 계정·진행을 남깁니다. Quick/Full 자동 smoke는 매 실행 격리 SQLite를 사용하며 기존 개발 DB를 fixture로 사용하지 않습니다.

새 계정은 **출정 대기실, Lv.1, 체력 60/60, 경험치 0, 보급칩 20개**로 시작한다. 탐사용 벌목도·탐사대 작업복 Entity가 장착되어 있고 붕대 3개를 보유한다. 기본 공격력은 9, 방어력은 1이다. 실제 browser/IME·수동 multiplayer 검증은 Phase 7B에서 수행하며 아래 절차는 완료 기록이 아니다.

## 2. 첫 사냥 빠르게 확인하기

새 계정으로 아래 순서대로 진행합니다. 전투 중에는 자동으로 차례가 진행되므로 명령을 한꺼번에 붙여넣지 마세요.

| 순서 | 입력 또는 조작 | 정상 결과 |
| --- | --- | --- |
| 1 | 가입 후 `상태`, `가방` | 위의 초기 상태와 장비·붕대가 표시됩니다. |
| 2 | `남` → `서` → `윤대장에게 임무 말` → `윤대장에게 수락 말` | 출정 대기실에서 중앙홀·부두로 이동합니다. 통신탑 복구 임무를 받고 정비기록 조사 안내가 표시됩니다. |
| 3 | `북` | 바람 부는 초지로 이동하고 어린청소룡 사냥 버튼이 표시됩니다. |
| 4 | `어린청소룡 공격` | 교전이 시작되며 약 2.5초 간격으로 기본 공격과 적의 공격이 진행됩니다. |
| 5 | `강타` 후 승리할 때까지 기다리기 | 다음 차례에 강타가 적용됩니다. 추가 공격 명령 없이 전투가 이어집니다. |
| 6 | `상태` → `시체에서 모두 가져` → `가방` | 솔로 첫 승리 경험치는 22이며, 시체의 8칩 회수 후 시작 20칩을 포함해 28칩입니다. 일반 회수부품·무기 확정 지급은 없고 추가 drop은 final-content를 따릅니다. |
| 7 | `귀환` → `승강기` → `3층` → `북` → `휴식` | 옥상을 거쳐 의무실의 실제 침대에서 HP·정신력을 모두 회복합니다. 둘 다 최대치이면 휴식을 거절합니다. |
| 8 | `종료` 후 재연결·로그인 | 같은 캐릭터의 경험치·크레딧·소지품·임무가 유지됩니다. |

**통과 기준:** 가입부터 사냥 보상, 휴식, 재접속까지 오류 없이 진행하고 저장된 값이 유지됩니다.
한 번 사냥했는데 장비가 나오지 않는 것은 정상입니다.

<a id="본부-room-구조-1단계-확인"></a>

### 본부 Room 구조 1단계 확인 (historical 절차)

아래는 시설 도입 당시의 단계별 절차와 날짜별 기록이다. 현재 Room·서비스·native 저장 계약은 architecture와 위 현재 플레이 절차를 따른다.

- 신규 접속 위치는 출정 대기실이며 실제 출구는 `남` 하나뿐이다. `남`으로 중앙홀에 들어가 `북`으로 돌아온다. 기존 캐릭터 재접속은 마지막 유효한 위치를 유지한다.
- 중앙홀에서 `서`로 부두, 부두에서 `동`으로 중앙홀을 오간다. 부두의 `북`은 기존 초지로 이어지며 윤대장·상점은 기존 위치에서 작동한다. 의료·휴식은 아래 4단계 의무실에서 확인한다. 보관·훈련은 아래 3단계 절차로 지원동에서 확인한다.
- 중앙홀 `남`으로 지원동 1층 중앙에 들어간다. `북`으로 중앙홀에 돌아오고 복도의 동서 5칸, 북쪽 자원 정산소·보관실·보급품 상점의 남쪽 복귀를 확인한다. 보관실·훈련실·의무실 이외 시설은 Room만 있고 서비스나 action hint는 없다.
- 1층 중앙에서 `남`, `s`, `ㄴ`, `남 보기`는 폐쇄 안내만 표시하고 위치·방문 기록을 바꾸지 않는다. Room 본문은 북쪽 중앙홀 통로와 남쪽 폐쇄 문을 표현한다. 방문 지도에는 `북: 본부 중앙홀`, `남: 폐쇄`, 웹 이동 버튼에는 실제 `서/동/북`만 나타난다. 미래 시설 이름이나 dummy 목적지가 없어야 한다.
- 승강기로 2·3층 중앙과 옥상에 도달하고 복도를 통해 각 시설 Room을 확인한다. 보관·훈련·의료는 지원동의 실제 객체를 사용하며 `귀환`은 옥상, 패배는 의무실을 사용한다. 아래 1단계 검증 기록의 상층 접근 제한·부두 서비스 배치는 당시 상태다.
- 자동 검증은 `world.test_headquarters`의 데이터/무결성/기존 profile 보존과 `tests.test_headquarters`의 실제 명령·재접속·표시/state·bootstrap 반복·기존 서비스 회귀를 사용한다. 전체 명령은 `scripts/dev.py check`, `scripts/dev.py test`다.

**본부 브라우저 기록 (2026-09-28, 방향 수정 전):** 아래 결과는 `bef94dd`에 포함된 옛 중앙홀 동/1층 중앙 남 연결의 확인 기록이며 현재 방향 변경의 브라우저 검증으로 간주하지 않는다. `fd3e884`에서 시작한 본부 변경을 별도 SQLite DB·일반 검증 계정으로 확인했다. 최초 접속은 출정 대기실이었으며 `남` 버튼으로 중앙홀, `동` 버튼으로 지원동 1층 중앙에 진입했다. `북`과 `북 보기`는 같은 폐쇄 안내를 출력하고 현재 위치를 유지했다. 지도는 방문한 실제 Room과 `북: 폐쇄`를 표시했으며 SURROUNDINGS에는 실제 `서/동/남`만 있었다. `남` 명령으로 중앙홀에 돌아가 `서` 버튼으로 부두, `북` 명령으로 초지에 진입했고 `귀환`은 부두였다. 종료·재연결·로그인 후에도 부두 위치가 유지됐다.

1366px에서 문서/로그 clientWidth·scrollWidth는 각각 1351/1351px, 745/745px였고 390px에서는 375/375px, 339/339px로 가로 넘침이 없었다. 검증 탭의 console 오류/경고는 0개였다. 화면 캡처는 Git 제외 `work/hq-1366.png`, `work/hq-390.png`에 남겼다. 새 검증 서버의 정적 파일만 수집했고 확인 후 종료했다. 플레이 DB는 수정하지 않았다. 실제 OS IME와 기존 전체 smoke는 미실행이며 명령 parser·서비스 회귀는 자동 테스트로 확인한다.

**본부 자동 검증 (2026-09-28):** 기준 HEAD `fd3e884`와 `codex/hq-room-skeleton`의 본부 실행 코드·테스트 미커밋 변경에서 `.\.venv\Scripts\python.exe scripts/dev.py check`가 통과했다. `.\.venv\Scripts\python.exe scripts/dev.py test`는 순수 72개·Evennia 통합 198개, 총 270개를 실패 없이 통과했다. 통합 실행 시간은 1010.005초이며 근거는 `work/hq-final-full.log`다. 앞선 관련 검사 `python -m evennia test tests.test_headquarters tests.test_regions --settings settings --noinput`는 game 디렉터리에서 19개를 통과했다. 초기 개별 순수 검사에서는 존재하지 않는 두 모듈명을 지정한 실행 오류가 있었고 실제 `world/test_*.py` discovery로 정정했다. 코드 회귀 실패는 없었다. 전체 성공 이후 변경은 검증·인계 문서뿐이며 `git diff --check`를 확인한다. 이 로컬 검증 기록 작성 시점에는 미커밋 상태여서 본부 변경의 원격 CI 결과가 없었다. 이후 PR 생성 시 최신 HEAD의 CI를 별도로 확인한다.

**본부 방향 정정 브라우저 기록 (2026-09-28):** `bef94dd` 위의 방향 수정 코드로 기존 독립 검증 DB를 갱신했으며 중앙홀 동/1층 중앙 남 Exit 2개의 ID를 보존해 새 남/북 출구로 재사용했다. 새 일반 계정의 최초 위치는 대기실이었다. `남` 버튼으로 중앙홀, 다시 `남` 버튼으로 1층 중앙에 진입했다. Room 설명은 북쪽 중앙홀 통로와 남쪽 폐쇄 문을 표현했고 SURROUNDINGS 이동 버튼은 `서/동/북`뿐이었다. `남`·`남 보기`는 같은 폐쇄 안내를 출력하며 위치를 유지했고 방문 지도에는 `북: 본부 중앙홀`, `남: 폐쇄`가 표시됐다. `북` 직접 명령으로 중앙홀에 복귀하고 서쪽 부두·동쪽 중앙홀을 오갔다. 지원동에서 `귀환` 버튼의 목적지는 부두였다. 지원동에 다시 진입해 종료·재연결·로그인했을 때 지원동 위치가 유지됐다.

검증 탭의 console 오류/경고는 0개였고 화면 캡처는 Git 제외 `work/hq-direction.png`다. 검증 서버·탭을 종료했고 플레이 DB는 보존했다. JavaScript/CSS/글꼴 변경이 없어 정적 파일 수집을 반복하지 않았다. 실제 OS IME·전체 smoke는 이번에도 미실행이다.

**본부 방향 정정 자동 검증 (2026-09-28):** 기준 HEAD `bef94dd`와 위 방향 수정·bootstrap·테스트의 최종 미커밋 변경에서 `.\.venv\Scripts\python.exe scripts/dev.py check` 통과, `.\.venv\Scripts\python.exe scripts/dev.py test` 순수 72개·통합 199개, 총 271개 통과다. 통합 1153.144초, 근거 `work/hq-direction-full.log`. 본부 순수 개별 7개도 통과했다. 관련 통합 20개에서는 옛 출구 갱신 후 미사용 tag가 남는 회귀 1개를 발견했다(`work/hq-direction-related.log`). 해당 본부 tag 정리 후 실패한 bootstrap 테스트를 먼저 재실행해 1개 통과(10.257초, `work/hq-direction-migration.log`)했고, 최종 전체 검사에서 회귀가 없음을 확인했다. 테스트 실패는 이번 변경의 tag 정리 누락이었으며 환경 실패는 없었다. 전체 성공 후 실행 코드·테스트·의존성은 변경하지 않고 문서만 마무리한다. 최신 수정 커밋의 원격 CI는 푸시 후 별도로 확인하고 PR 설명에 기록한다.

<a id="본부-2단계-공용-승강기-확인"></a>

### 본부 2단계 공용 승강기 확인 (historical 절차)

1. 신규 탐사자의 대기실에서 `남`으로 중앙홀, 다시 `남`으로 1층 중앙에 이동한다. 사방 이동 버튼은 서/동/북, 남쪽은 계속 폐쇄이며 주변 행동에 `승강기`가 있어야 한다.
2. 버튼 또는 `승강기`로 탑승한다. 실제 Room은 지원동 승강기, 현재 위치는 1층이다. 내부 버튼은 층 SSOT의 1층/2층/3층/옥상과 내리기이며 사방 출구는 없다.
3. `2층`과 `내리기`로 2층 중앙에 도착한다. 호출 버튼을 확인하고 같은 순서로 3층·옥상에 이동한다. 옥상에서도 호출할 수 있어야 한다. 각 층의 기존 북/남 폐쇄 문은 바뀌지 않는다.
4. 같은 층 버튼을 누르면 이미 그 층이라는 안내만 나온다. 동/서 복도·중앙홀·부두에는 호출 버튼이 없으며 승강기 밖의 `1층`/`2층`/`3층`/`옥상`/`내리기`는 일반 알 수 없는 명령으로 처리한다.
5. A를 승강기 내부에 두고 B가 다른 층에서 호출한다. A는 내부에 남고 현재 층과 웹 표시가 B의 층으로 함께 바뀌어야 한다. B도 같은 Room에 탑승한다. A의 층 선택이 양쪽 현재 위치에 반영되는지, A만 내릴 때 B가 내부에 남는지 확인한다.
6. 내부에서 접속을 끊고 다른 사용자가 층을 바꾼 후 재접속한다. 저장된 Room이 승강기이며 현재 공용 층으로 내리는지 확인한다. 서버 정상 재시작과 bootstrap 이후 현재 층을 보존해야 한다.
7. 승강기·상층·옥상 방문 후 `지도`가 오류 없이 표시되고 가짜 방향 출구가 없는지 확인한다. `귀환`은 옥상, 패배·의료·휴식은 의무실, 상점은 1층 보급품 상점·3층 무기점/방어구점이어야 한다. 보관·훈련은 3단계의 지원동 시설에 있다.
8. 데스크톱·좁은 화면에서 승강기 현재 위치와 버튼을 확인한다. 버튼과 직접 명령의 목적지·공용 층이 같고 두 사용자 상태가 갱신되는지, console 오류와 가로 넘침이 없는지 확인한다.

관련 자동 검사는 `world.test_elevator`와 `tests.test_elevator`다. `scripts/dev.py test tests.test_elevator --parallel 2 --reverse`로 실행 순서에 따른 shared attribute 누수가 없는지 확인한다. 최종 검증은 저장소 표준 `scripts/dev.py check`와 `scripts/dev.py test`를 사용한다. 아래 2단계 smoke 미실행은 당시의 판단이며, 현재 smoke의 의료·귀환 경로 변경과 검증은 4단계 기록을 따른다.

**승강기 자동 검증 (2026-09-28):** 최신 `origin/main=ada6487f254beb3a662340ce81fa75771092cce1`에서 시작한 `codex/hq-elevator`의 최종 실행 코드·테스트에서 다음을 확인했다. PR #14의 settings_test·메모리 SQLite·빠른 해시·병렬 fixture를 사용했고 인프라는 변경하지 않았다.

| 실행 명령 (저장소 루트, 별도 표시 제외) | 실제 결과 |
| --- | --- |
| `.\.venv\Scripts\python.exe scripts/dev.py check` | 통과 |
| `.\.venv\Scripts\python.exe scripts/dev.py test` | 순수 77개 0.071초·통합 213개 78.955초, 총 290개 통과. 통합 runner 88.978초, 실패/skip 없음 |
| `game`에서 `..\.venv\Scripts\python.exe -m unittest world.test_elevator world.test_headquarters world.test_rules` | 50개 통과, 0.094초 |
| `.\.venv\Scripts\python.exe scripts/dev.py test tests.test_elevator tests.test_headquarters tests.test_regions tests.test_web_state --parallel 2` | 관련 통합 31개 통과, 51.656초 (runner 65.791초) |
| `.\.venv\Scripts\python.exe scripts/dev.py test tests.test_elevator --parallel 2 --reverse` | 역순 8개 통과, 17.995초 (runner 27.391초). 한 TestCase 클래스여서 실제 worker는 하나이며 관련/전체 검사는 여러 worker 사용 |
| `scripts/dev.py test tests.test_text.SemanticTextTests.test_room_roles_come_from_objects_and_real_exits tests.test_environment.EnvironmentWebTemplateTests --parallel 2` (같은 Python) | 최초 전체에서 실패한 기존 기대값 2건을 수정한 뒤 2개 통과, 8.308초. 이후 위 최종 전체 통과 |
| `node --check game/web/static/webclient/js/primal.js`, `git diff --check` | 통과 |

최초 전체의 두 실패는 모든 Room에 명령 token이 없다는 가정과 이전 JS query 주소였다. 서버 승강기 actions와 새 `?v=elevator`를 정확히 확인하도록 갱신했으며 기존 assertion을 무관하게 느슨하게 만들거나 삭제하지 않았다. 근거는 `work/elevator-final-full.log`, `work/elevator-related.log`, `work/elevator-reverse.log`, `work/elevator-failed-recheck.log`다. 전체 성공 후 실행 코드·테스트·의존성은 고정하고 문서만 마무리했다. 최신 PR HEAD CI는 PR Validation과 인계 원격 기록에서 별도로 확인한다.

**승강기 브라우저 검증 (2026-09-28):** 플레이 DB와 분리한 SQLite·일반 계정 두 개로 대기실→중앙홀→1층, 네 정류 층 호출 버튼과 내부 층 선택/내리기를 확인했다. 직접 `3층` 입력과 버튼이 같은 공용 상태를 바꿨고 외부 1층 호출에도 기존 승객은 내부에 남았다. 두 계정의 현재 위치가 함께 갱신되며 한 명만 3층/옥상으로 하차할 수 있었다. A 로그아웃 후 B가 옥상으로 이동하고 A가 재접속했을 때 내부의 현재 위치는 옥상이었으며 옥상으로 내렸다. 방문 지도에는 승강기·2/3층·옥상이 표시되고 가짜 방향 출구는 없었다. 1층 남쪽 폐쇄, 서쪽 복도의 호출 버튼 없음/`2층` unknown 처리, `귀환`의 부두 목적지와 기존 부두 서비스 표시를 확인했다.

game과 별도 검증 서버에서 정적 파일을 수집했고 JS는 `?v=elevator`, CSS는 기존 `?v=lighting`을 사용한다. 데스크톱과 실제 390px 화면에서 현재 층·다섯 내부 버튼을 확인했다. 390px 문서 clientWidth/scrollWidth는 375/375px, 로그는 339/339px로 가로 넘침이 없었다. 근거 `work/elevator-390.png`, `work/elevator-390-actions.png`. 최초 화면 크기 설정이 반영되지 않았던 캡처는 390px 근거로 사용하지 않았다. 확인한 console에는 앱 코드 오류가 없었으나 로그인 시 암호 자동완성 확장 프로그램의 `insertBefore` 오류가 있었고 확장 UI가 조작을 일시 차단했다. 앱 오류 0과 브라우저 전체 오류 0을 구분한다.

별도 서버를 정상 종료·재시작한 뒤 B가 재접속했을 때 실제 Room은 승강기, 공용 현재 층은 종료 전과 같은 옥상이었고 `내리기`로 옥상에 도착했다. 이후 검증 서버와 임시 탭을 종료하고 DB/로그는 보존했다. 전체 smoke 미실행 — 기존 smoke의 사냥/귀환 Flow를 변경하지 않았고 승강기는 관련 자동/브라우저 검증으로 확인했다. 실제 OS 한글 IME·강제 프로세스 종료·운영 배포 검증은 미실행이다. 통합 테스트로 bootstrap 반복/invalid state 정규화·DB cache reload·재접속·실패 rollback을 확인했다. 검증 계정·DB·로그·수집 파일은 Git에 포함하지 않는다.

<a id="본부-3단계-보관훈련-이전-확인"></a>

### 본부 3단계 보관·훈련 이전 확인 (historical 절차)

아래 절차·검증 결과는 해당 단계 당시의 기록이다. 현재 명령·가격·native 저장 및 smoke 정책은 위 Phase 7A 기준선과 현재 플레이 절차를 따른다.

1. 부두에서 `보기`와 SURROUNDINGS를 확인한다. 윤대장·상점은 남고 보관상자·개인 보관함·훈련관·의료 객체는 없어야 한다. 기존 보관·훈련 명령은 현재 대상이 없다는 기존 오류로 실패하고 소지품·성장·크레딧이 변하지 않아야 한다.
2. 부두에서 `동` → `남` → `서` → `북`으로 1층 보관실에 도착한다. 두 보관 객체의 본문·SURROUNDINGS·보기 버튼을 확인한다. `보관상자에 붕대 넣어`, `보관상자에서 붕대 꺼내`, `개인 보관함에 붕대 넣어`, `개인 보관함에서 붕대 꺼내`는 기존 수량·권한 규칙을 따라야 한다.
3. A/B가 같은 개인 보관함을 보아도 자신의 물품만 확인한다. 공용 물품은 서로 꺼낼 수 있다. 빈 상자·장착 예약·임무 물품·실패 rollback은 관련 자동 검사에서 확인한다.
4. 보관실에서 `남` → `동` → `승강기` → `2층` → `내리기` → `동` → `북`으로 훈련실에 도착한다. 탐사대 훈련관이 실제로 보이고 웹의 특성과 기술 패널이 활성화되어야 한다.
5. `탐사대 훈련관 대화`, `힘 1 배분`, `강타 배워`, `특성 재분배`, `기술 재분배`, `전체 재훈련`을 기존 비용·포인트 규칙으로 확인한다. 버튼과 직접 명령의 결과가 같아야 한다. 전투 중·unsafe Room·NPC 없음/가시성 차단에서는 훈련 불가임을 자동 검사로 확인한다.
6. 이전 전후 bootstrap을 두 번 실행해 세 stable ID와 DB object ID·alias, 공용 contents와 A/B 개인 storage, 기존 위치·장비·성장·방문 기록이 보존되는지 확인한다. `stale_definitions()`는 빈 목록이어야 한다. 이 절차는 별도 검증 DB 또는 자동 테스트에서 수행하며 플레이 DB를 초기화하지 않는다.
7. 보관·훈련 이전은 유지하며 현재 귀환·패배·휴식은 4단계, NPC 상점은 6단계 절차를 따른다. 윤대장은 부두에 유지한다. 웹은 서버의 interactables/training_available을 사용하며 storage_room/training_room client 분기를 추가하지 않는다. console의 앱 오류도 확인한다.

자동 검사는 `tests.test_hq_services`의 실제 동선·객체 기반 권한·visibility/Web 일치·bootstrap 데이터 보존과 기존 item/growth/web/distant suite를 사용한다. 역순·병렬 검사는 `scripts/dev.py test tests.test_hq_services --parallel 2 --reverse`다. 아래 과거 1·2단계 기록은 해당 시점의 결과로 보존한다.

**서비스 이전 자동 검증 (2026-09-29):** fetch 후 `origin/main=7cf42145551ea364b5f1a1b69fa68c3e5567bee8`에서 시작한 `codex/hq-service-relocation`의 실행 코드·테스트 미커밋 변경을 검증했다. 기존 settings_test·메모리 SQLite·빠른 해시·병렬 runner와 WorldCommandTest를 유지했다. 직접 bootstrap 이전을 검증하는 한 클래스만 GameCommandTest를 사용한다.

| 실행 명령 (저장소 루트, 별도 표시 제외) | 실제 결과 |
| --- | --- |
| `.\.venv\Scripts\python.exe scripts/dev.py check` | 통과 |
| `.\.venv\Scripts\python.exe scripts/dev.py test` | 순수 78개 0.080초·통합 219개 78.633초, 총 297개 통과. 통합 runner 88.088초, 실패/skip 없음 |
| `game`에서 `..\.venv\Scripts\python.exe -m unittest world.test_headquarters world.test_elevator world.test_rules` | 관련 순수 51개 통과, 0.091초 |
| `.\.venv\Scripts\python.exe scripts/dev.py test tests.test_hq_services --parallel 2 --reverse` | 역순 통합 6개 통과, 10.204초 (runner 19.491초). 두 클래스가 별도 worker에서 실행됨 |
| `.\.venv\Scripts\python.exe scripts/dev.py test tests.test_lighting.LightingTests.test_dock_safe_lighting_and_normal_containers_visible_in_dark --parallel 2` | 이전 배치 기대값 수정 후 1개 통과, 2.557초. 이후 위 전체 검사 통과 |
| `.\.venv\Scripts\python.exe scripts/dev.py test tests.test_item_interactions.ItemInteractionTests.test_give_single_all_and_invalid_recipients_do_not_change_owners --parallel 2` | 최종 전체 이후 실제 NPC를 대상으로 계속 거절을 검증하도록 fixture 명시, 해당 1개 통과, 2.506초 (runner 11.083초) |
| `node --check game/web/static/webclient/js/primal.js`, `git diff --check` | 통과 |

첫 관련 통합 57개에서는 새 테스트의 오류 문구 기대값과 bootstrap의 다중 alias 갱신 문제가 실패했다. alias를 목록으로 전달하도록 수정해 `훈련관`/`교관`을 모두 보존하고 기존 대상 탐색 오류 semantics를 정확히 기대하도록 갱신했다. 최초 전체 검사의 조명 테스트는 옛 부두 상자 배치를 전제로 실패했다. 부두 조명·윤대장 검증을 유지하며 보관실 조명·실제 상자 가시성까지 검사하도록 바꾸고 해당 실패부터 재검증했다. 최종 전체 성공 이후 production 코드·설정·의존성은 바뀌지 않았다. 기존 전달 테스트가 실제 NPC 거절을 계속 검증하도록 부두 fixture를 명시한 뒤 해당 테스트만 추가 검증했으며 결과는 위 표와 같다. 무관한 assertion을 느슨하게 만들거나 테스트를 삭제하지 않았다. 근거는 Git 제외 `work/hq-services-related.log`, `work/hq-services-reverse.log`, `work/hq-services-lighting-recheck.log`, `work/hq-services-final-full-success.log`, `work/hq-services-give-recheck.log`다. 최신 PR HEAD CI는 PR Validation과 인계 원격 기록에서 별도로 확인한다.

**서비스 이전 브라우저 검증 (2026-09-29):** 기존 승강기 검증용 SQLite DB를 재사용했으며 플레이 DB는 읽거나 변경하지 않았다. 이전 전 부두의 세 실제 객체에 공용 붕대 4개/야전식량 2개, 두 일반 계정에 서로 다른 개인 storage를 준비했다. bootstrap을 두 번 실행한 뒤 세 DB object ID(134/135/137)·alias·전체 객체 수·공용 contents·두 profile과 기존 위치를 보존하고 새 배치와 빈 stale 감사를 확인했다. 정상 startup의 bootstrap에서도 상세 보기에 공용 물품과 A의 붕대 2개, B의 정제수 3개가 유지됐다.

Chrome에서 부두→중앙홀→1층 보관실의 실제 버튼과 명령 이동, 두 보관 객체의 본문/SURROUNDINGS/보기 버튼과 네 넣기·꺼내기 명령을 확인했다. 같은 개인 보관함에서 A/B가 자신의 물품만 보았으며 공용 상세도 정상 표시됐다. 보관실에서 승강기로 2층 훈련실에 도착해 훈련관 대화·활성 배분/학습/재훈련 버튼을 확인했다. +1 버튼과 직접 `힘 1 배분`이 각각 1점을 투자했고, `강타 배워` 버튼과 직접 명령은 각각 Rank 2/4크레딧 학습으로 같은 결과였다. 특성·기술 재분배와 전체 재훈련도 확인했다. 귀환은 부두였고 보관/훈련 대상 실패·웹 훈련 비활성, 기존 윤대장·상점·휴식은 유지됐다. 게임 명령어 기록에는 로그인 정보를 넣지 않았다.

game과 격리 서버의 정적 파일을 수집하고 실제 DOM의 JS `?v=hq-services`를 확인했다. 앱 코드 console 오류는 발견하지 않았으나 로그인 시 Chrome 확장 메시지 채널 종료 오류가 계정별 2건씩 관찰됐다. 브라우저 전체 오류 0으로 기록하지 않는다. 기존 포트 4301은 Windows 바인딩 10013 오류로 실행되지 않아 격리 서버만 5401/5402/5405/5406으로 바꿨다. 근거 화면은 `work/hq-services-storage.png`, `work/hq-services-training.png`이며 확인 후 임시 탭과 검증 서버를 종료했다. UI 레이아웃을 변경하지 않아 별도 좁은 화면 검증을 반복하지 않았다.

전체 smoke 미실행 — 현재 `scripts/smoke.py`에 보관/훈련 Flow가 없고 관련 자동/브라우저 검증으로 확인했다. 실제 OS 한글 IME·이번 변경의 서버 재시작 후 재접속·운영 플레이 DB 적용은 미실행이다. 저장 보존과 재접속 회귀는 자동 검증에 포함하며 2단계의 과거 재시작 브라우저 기록과 구분한다. 의료/귀환/사망·상점/경제와 승강기 production 코드는 이번에 개편하지 않았다.

<a id="본부-4단계-의료복귀패배-확인"></a>

### 본부 4단계 의료·복귀·패배 확인 (historical 절차)

아래 절차·검증 결과는 해당 단계 당시의 기록이다. 현재 명령·가격·native 저장 및 smoke 정책은 위 Phase 7A 기준선과 현재 플레이 절차를 따른다.

1. 탐사 지역에서 비전투 `귀환` → 지원동 옥상을 확인한다. `승강기` → `2층` → `내리기` → `서` → `북`으로 의무실에 도착한다. 일반 귀환은 패배 목적지와 다르며 home은 계속 dock다.
2. HP가 부족할 때 의무관·침대가 본문/보기/SURROUNDINGS에 실제로 표시되고 `의무관 치료`/`침대 휴식` 버튼을 제공하는지 확인한다. 각 버튼과 직접 `치료`/`의무관에게 치료`/`휴식`/`침대에서 휴식`을 비교한다. 무료·즉시 full HP이며 크레딧·붕대·medicine 숙련은 그대로다. full HP에서 거절하고 상태를 저장하지 않는다.
3. 별도 DB의 낮은 HP fixture로 실제 Enemy 공격에 패배한다. 의무실로 이동, HP 1, 실제 최대 10크레딧 손실, combat 종료와 새 Web state를 확인한다. 자동 복구가 의무관/침대를 사용해 full HP를 주면 안 된다. 이후 직접 의료 서비스를 사용한다.
4. 실제 두 참가자 중 한 명만 패배할 때 다른 참가자는 사냥터에서 전투를 계속한다. move_to 실패 시 profile·location·combat membership·queued action·타이머와 DB/캐시가 이전 상태이며 구조 완료 알림이 없어야 한다. 이 경계는 자동 integration으로도 검증한다.
5. 의무실에서 `남` → `동` → `승강기` → `1층` → `내리기` → `북` → `서`로 부두에 도착한다. 윤대장은 유지하며 의료·상점 버튼은 없다. `치료`/`휴식`은 실제 대상 없음으로 실패한다. 다른 안전 Room으로 Doctor/Bed를 옮기면 서비스가 객체를 따라가며, unsafe/전투/hidden/view lock이면 Web/hint에서 사용 가능으로 표시하지 않는다.
6. 임시로 보이는 Doctor 두 명/Bed 두 개를 두고 bare 입력의 ambiguity를 확인한다. 이름·번호로 명시하면 한 대상만 쓰며 숨은 객체는 개수나 selector에 포함하지 않는다. 원거리 관찰은 의료 행동을 노출하지 않는다.

전체 smoke는 가입 rate limit의 610초 대기와 반복 실제 전투를 포함한다. production 가입 제한을 낮추지 않는다. smoke의 변경된 두 helper 경로는 위 실제 이동 integration과 별도 DB 브라우저에서 확인하고 전체 실행 여부는 시점별 결과에 따로 기록한다.

**자동 검증 (2026-09-29, 4단계 최종 코드):** 시작 기준은 `a10623ba92df9bcd412994fd3eb0a69a2f44e18b`, 브랜치는 `codex/hq-medical-lifecycle`이다. `scripts/dev.py check` 통과, `scripts/dev.py test` 순수 82개(0.069초)·통합 231개(79.003초), 총 313개 통과이며 실패/skip은 없다. 통합 runner는 88.001초다. 근거 `work/medical-final-full.log`. `scripts/dev.py test tests.test_medical --parallel 2 --reverse`도 11개 통과했다(12.440초, runner 21.135초, `work/medical-reverse.log`). 역순 검사는 마지막 presence/부두 안내 문구 조정 전이며 의료 실행 규칙은 같고 최종 전체에서 해당 조정도 확인했다. JS `node --check game/web/static/webclient/js/primal.js`, smoke AST syntax와 `git diff --check`도 통과했다. 최종 코드 이후의 문서 정리만으로 동일 게임 검사를 반복하지 않는다.

**브라우저 검증 (같은 날짜, 별도 SQLite DB):** 최종 정적 파일을 game과 별도 서버에서 수집했다. 일반 검증 계정이 HP 1/50크레딧으로 실제 어린청소룡을 공격해 패배했을 때 의무실 HP 1/40크레딧·전투 종료·구조 안내·의무관/침대 contextual 버튼을 확인했다. 의무관 버튼은 full HP 60을 주고 크레딧·붕대는 그대로였다. 직접 귀환과 웹 승강기 버튼으로 옥상→1층→부두에 도착했고 윤대장·상점이 남아 있었다. 부두에는 의료 버튼이 없고 직접 `휴식`은 대상 없음으로 실패했다. 실제 상점과 윤대장 대화도 정상 동작했다.

초지에서 실제 전투 승리 후 HP 47/60·48크레딧 상태로 직접 `귀환`하여 옥상에 도착했다. `승강기`·`2층`·`내리기`·`서`·`북`으로 의무실에 들어가 침대 버튼으로 HP 60/60 회복을 확인했고 크레딧·붕대·XP는 그대로였다. 다시 남→동→승강기 1층→북→서로 부두에 돌아갔다. 최종 객체 presence와 버튼 화면 근거는 `work/medical-final-browser.png`다. 앱 코드 console 오류는 발견하지 않았으나 Chrome의 비동기 listener 채널 종료 메시지가 2건 있었다. 서버·임시 탭은 종료하고 검증 DB/로그는 보존했으며 플레이 DB는 읽거나 수정하지 않았다.

전체 smoke 미실행 — 일반 계정 가입 rate limit의 610초 대기와 반복 실제 전투 때문에, 수정된 의료/귀환/구매 경로는 관련 자동 및 별도 DB 브라우저로 검증했다. 실제 OS 한글 IME·전체 서버 재시작 재접속·운영 DB 적용은 이번 수동 검증에서 수행하지 않았다. UI layout을 변경하지 않아 좁은 화면을 반복하지 않았다. 멀티플레이 패배·move False 및 부분 이동 rollback은 자동 integration에서 확인했으며 수동으로 확인한 결과와 구분한다.

**원격 검증 (같은 날짜, 구현 HEAD):** [PR #17](https://github.com/wonmin82/primal-zone/pull/17)의 `61c0effd4f0295394fd25daba22c3949f64f8967`과 [Game checks](https://github.com/wonmin82/primal-zone/actions/runs/36498164252)의 headSha가 같고 success임을 확인했다. 원격 `uv run python scripts/dev.py check` 통과, `uv run python scripts/dev.py test --parallel 2` 순수 82개(0.046초)·통합 231개(86.100초), 총 313개 통과·runner 92.199초다. 이 결과를 문서 전용 후속 커밋에 기록하며 최종 문서 HEAD의 CI는 별도 확인하여 PR Validation에 반영한다. 로컬 결과와 CI 시간을 구분하며 같은 코드의 로컬 전체 검사를 반복하지 않는다.

## 3. 첫 임무 끝까지 진행하기

### 3-1. 장비와 재료 준비

첫 사냥 계정으로 이어서 진행한다. XP는 처치 시 지급되며 보급칩·실물은 `시체에서 모두 가져`로 회수한다. 같은 spawn은 기본 corpse 30초 + respawn 15초 후 재생성된다. 초지·수송차 등의 서로 다른 spawn을 오갈 수 있다. 모든 적이 일반 회수부품을 주는 것은 아니며 확정 drop·가격·catalog는 [final-content](final-content.md)를 따른다.

`귀환` → `승강기` → `3층` → `동`으로 회복실의 `침대 휴식`을 이용한다. 기본 병기점에서 절단마체테 등 T1 무기, 기본 장비점에서 강화방호조끼 등 T1 착용 장비를 준비한다. T2 전초 상점은 통신탑 완료 출입증이 필요하므로 첫 보스 준비 조건으로 요구하지 않는다. 장비는 기존 물품을 해제한 뒤 `무장`/`착용`하고 실제 상태 수치를 비교한다. 총기는 full 표준 탄창 package로 구매하며 탄약 재충전 비용을 별도로 고려한다.

수송차 보급상자에서 발전기용 **정비용 회수부품 총 3개**를 확보한다. 미수리 상태에서 부족분만 보충하고 이미 수리했다면 지급하지 않는다. 일반 회수부품은 별도의 경제 자원이다. 가격표와 장비 modifier를 이 절차에 중복 복사하지 않는다.

### 3-2. 탐험과 발전기 복구

아래 경로는 부두에서 시작합니다. 아직 임무를 받지 않았다면 먼저 `윤대장에게 수락 말`을 입력합니다.

| 순서 | 입력 또는 조작 | 정상 결과 |
| --- | --- | --- |
| 1 | `북` → `동` | 초지를 거쳐 부서진 수송차에 도착합니다. |
| 2 | `보급상자 조사` | 최초에는 붕대 2개·탐사인식표 1개를 받습니다. 발전기 미수리일 때만 정비부품 부족분을 총 3개까지 보충합니다. 재조사는 추가 지급하지 않습니다. |
| 3 | `서` → `북` → `동` | 초지, 발톱 자국 오솔길을 거쳐 폐쇄된 관리동에 도착합니다. |
| 4 | `정비기록 조사` | 발전기 수리 방법을 읽고 임무 안내가 바뀝니다. |
| 5 | `동` | 멈춰 선 발전실에 도착합니다. |
| 6 | 정비용 회수부품 3개를 가진 상태에서 `발전기 수리` | 부품 3개가 소모되고 경험치 50을 받습니다. 통신탑 능선 진입이 열립니다. |
| 7 | `임무`, `지도` | 다음 목표가 우두머리 처치로 바뀌고, 방문한 장소와 연결 방향이 표시됩니다. |

방에 적이 있어도 직접 공격하기 전에는 전투가 시작되지 않습니다.
발전실의 경비기 처치는 수리의 필수 조건이 아닙니다.

### 3-3. 솔로 보스와 임무 보상

첫 보스는 **Lv.4 이상, 획득 가능한 T1 무기·방호복, 체력·정신력 회복, 충분한 붕대**를 준비한다. 이는 수동 확인 준비 조건이며 실제 build별 소요·회복·탄약 경제의 평가와 최소 조정 결과는 [Phase 7C 분석](phase7c-balance-analysis.md)을 따른다.
Lv.4에 필요한 누적 경험치는 240입니다. 부족하면 사냥과 휴식을 반복합니다.
비전투 상태로 귀환하면 옥상입니다. 의무실의 유료 회복 또는 회복실 침대의 무료 휴식으로 회복하고 본부 5층 기본점에서 장비를 준비한 뒤 승강기 1층→중앙 로비→부두로 돌아갑니다.

1. 부두에서 `북` → `북` → `북` → `북`으로 이동합니다. 초지 → 오솔길 → 물안개 습지 → 통신탑 능선 경로입니다.
2. `능선의우두머리 공격`로 보스전을 시작합니다.
3. 기본 공격은 자동으로 진행됩니다. 강타가 준비되어 있으면 `강타`를 입력합니다.
4. **“우두머리가 몸을 낮춘다”**는 예고가 나오면 다음 차례 전에 `견제`를 입력합니다. 그 차례에는 다른 행동을 덮어쓰지 않습니다.
5. 돌진 대응 외의 차례에 체력이 부족하면 `붕대 사용` 또는 `치료`를 예약합니다. 회복 행동은 다음 차례의 기본 공격을 대신하며, 이후 적의 공격은 받습니다.
6. 솔로 승리 시 경험치 130을 받고, `시체에서 모두 가져`로 보급칩 50개·우두머리송곳니를 회수합니다. 랜덤 장비·일반 회수부품 지급은 없습니다.
7. `귀환` → `승강기` → `1층` → `서` → `윤대장에게 보고 말`로 보고합니다. 추가로 경험치 100, 보급칩 100개, 붕대 3개·전초 보급구역 출입증·능선포식자표식을 받습니다.
8. `임무`에 **통신탑 복구 완료**가 표시되는지 확인합니다. 다시 `윤대장에게 보고 말`을 입력하면 조건 오류이며 보상이 늘어나지 않아야 합니다.

**통과 기준:** 다른 이용자의 도움 없이 장비를 확보하고, 발전기를 복구하고, 보스를 처치하여 임무 보상을 한 번 받습니다.
완료 후에도 자유 사냥과 장비 수집을 계속할 수 있습니다.

## 4. 기능별 추가 테스트

각 행의 준비 조건을 먼저 맞춥니다. 표는 결과를 기록하기 위한 체크리스트이며, 모든 항목을 이미 통과했다는 뜻은 아닙니다.

### 전투·성장·장비

| ID | 준비와 확인 방법 | 정상 결과 |
| --- | --- | --- |
| C-01 | 초지에서 어린청소룡과 교전 중 `어린청소룡 공격`을 짧게 몇 번 반복합니다. | 적 체력·전투 차례가 초기화되지 않고, 입력 횟수만큼 공격이 추가되지 않습니다. |
| C-02 | 강타가 실제 실행된 직후, 다음 차례 전에 다시 `강타`합니다. | 준비되지 않았다는 안내가 나옵니다. 실제 강타 실행 후 7.5초가 지나면 다시 예약할 수 있습니다. |
| C-03 | 교전 중 `강타`를 예약한 뒤 같은 차례 안에 `견제`로 바꿉니다. | 마지막으로 정상 접수된 행동 하나만 다음 차례에 적용됩니다. 견제 중에도 기본 공격은 합니다. 방어 기술은 passive입니다. |
| C-04 | 체력이 줄고 붕대가 있는 상태에서 전투 중 `붕대 사용`합니다. | 다음 차례에 붕대 1개를 소모하고 최대 20을 회복하며, 그 차례의 기본 공격은 쉽니다. 적의 공격 피해는 별도로 적용됩니다. |
| C-05 | 비전투 상태로 의무실에서 체력을 채운 후 `붕대 사용`합니다. | 체력이 가득하다는 안내가 나오고 붕대가 소모되지 않습니다. |
| C-06 | 적 체력이 남은 전투 중 출구 방향, `귀환`, 보유한 다른 무기의 `무장`과 방어구의 `착용`을 각각 시도합니다. | 전투 중이라는 안내와 함께 이동·귀환·장비 변경이 거절됩니다. |
| C-07 | 전투 중 `도주` 후 같은 적을 다시 공격합니다. | 도주 시 보상이 없고 참여·점유가 정리됩니다. 즉시 재공격하면 남은 HP로 이어지고, 참가자가 없는 상태로 마지막 활동 후 15초 유예 후 점진적으로 회복합니다. 한 번에 최대 HP로 초기화하지 않습니다. |
| C-08 | 별도 테스트 계정으로 강한 적과 싸워 패배합니다. | 의무실로 구조되고 체력 1로 최소 회복됩니다. 전투 소속·예약 행동·타이머는 정리하며 다른 참가자는 유지합니다. 장비·경험치·소지품·진행은 보존하며 최대 10크레딧이 차감되고 잔액은 음수가 되지 않습니다. |
| C-09 | 레벨 상승 직전과 직후 `상태`를 비교합니다. | 레벨·최대 체력·공격력이 증가하고 화면에 반영됩니다. 방어력은 레벨에 따라 단계적으로 증가합니다. |
| C-10 | 사냥을 멈춘 상태에서 무기·방어구를 교체합니다. | 착용 표시와 공격·방어 수치가 함께 갱신됩니다. 소유하지 않은 장비는 착용할 수 없습니다. |
| C-11 | 해당 상품의 실제 상인에게 보유 크레딧보다 비싼 장비를 구매합니다. | 구매가 거절되고 크레딧·가방이 변하지 않습니다. |
| C-12 | 자원 정산소에서 보유량을 넘겨 교환한 뒤 1개·N개·모두 정산합니다. 정산한 크레딧으로 지원동 상인에게 구매합니다. | 부족/잘못된 수량은 전체 상태 불변. 정산은 부품 1개당 10C, 모두는 가방 scrap 0. 장비는 크레딧 구매로만 지급됩니다. |
| C-13 | 장비와 체력을 준비한 뒤 오솔길에서 `갈퀴사냥룡 공격`, 발전실에서 `고장난경비기 공격`로 각각 승리합니다. | 갈퀴사냥룡은 경험치 38·크레딧 14, 경비기는 경험치 55·크레딧 20을 줍니다. 보급칩은 시체에서 회수합니다. 자원·장비 drop은 final-content의 독립 resource/special roll을 따르며 항상 부품을 주지는 않습니다. |

### 탐험·임무

| ID | 준비와 확인 방법 | 정상 결과 |
| --- | --- | --- |
| Q-01 | 발전기를 복구하지 않은 계정으로 습지에서 `북`을 입력합니다. | 능선 진입이 거절됩니다. 발전기 복구 후에는 같은 경로로 진입할 수 있습니다. |
| Q-02 | 임무를 받되 정비기록은 읽지 않고, 부품 3개를 가진 상태로 발전실에서 수리합니다. | 정비기록을 먼저 조사하라는 안내가 나오며 부품이 소모되지 않습니다. |
| Q-03 | 발전기를 복구한 뒤 같은 장소에서 다시 수리합니다. | 추가 부품 소모와 경험치 지급이 없습니다. |
| Q-04 | 수송차에서 보급상자를 두 번 조사하고, 재접속한 뒤 한 번 더 조사합니다. | 해당 캐릭터는 최초의 붕대 2개·탐사인식표 1개와 미수리 정비부품 부족분만 받습니다. |
| Q-05 | 보스 처치 전에 부두에서 윤대장에게 보고를 시도합니다. | 남은 목표를 안내하고 완료 보상을 주지 않습니다. |
| Q-06 | 임무 보상을 받은 뒤 재접속하고 `윤대장에게 진행 말`을 입력합니다. | 완료 상태가 유지되며 경험치·크레딧·붕대를 중복 지급하지 않습니다. |
| Q-07 | 새 장소 방문 전후 `지도`를 확인합니다. | 방문한 장소만 이름이 표시되고, 연결된 미방문 장소는 미탐사로 표시됩니다. |

### 저장·재접속

| ID | 준비와 확인 방법 | 정상 결과 |
| --- | --- | --- |
| S-01 | 비전투 상태에서 위치·체력·경험치·크레딧·가방·착용 장비·임무를 기록합니다. `종료` 후 같은 계정으로 로그인합니다. | 성장·소지품·장비·진행을 유지하고 재로그인 위치는 출정 대기실입니다. 회복 경과분은 별도로 반영합니다. |
| S-02 | 적이 살아 있는 교전에서 한 차례 진행 직후 `종료`합니다. 잠시 뒤 같은 계정으로 로그인합니다. | 개인 전투 입력과 공유 적의 참여에서 빠집니다. 파티와 성장·장비는 유지됩니다. 재접속 후 살아 있는 상대를 다시 지정합니다. 적 HP는 다른 참여자 또는 유휴 회복에 따라 달라질 수 있습니다. |
| S-03 | 전투 도중 브라우저 탭을 닫고 잠시 후 다시 접속합니다. | 서버가 연결 종료를 인지한 뒤 전투가 멈춥니다. 종료 인지 전 차례가 진행될 수 있으므로 탭을 닫기 직전 값과 차이를 구분합니다. 이후 `공격` 없이 추가 보상이 쌓이지 않아야 합니다. |
| S-04 | S-02처럼 교전을 저장하고 로그아웃한 뒤 서버를 정상 종료·시작합니다. 같은 계정으로 접속합니다. | 진행·파티는 복원되고 재로그인 위치는 출정 대기실이며 전투 참여는 해제됩니다. 시체·재생성·보호 기한은 저장된 시각으로 정리됩니다. 공격 대상을 다시 지정하기 전에는 자동 사냥하지 않습니다. |

S-04는 다른 테스트 참여자도 로그아웃한 뒤 개발 PC의 PowerShell에서 진행합니다.
아래 명령을 각각 실행하고 종료 완료, 시작 완료를 확인합니다.

```powershell
Set-Location -LiteralPath 'E:\Work\primal-zone'
.\.venv\Scripts\python.exe scripts/dev.py stop
.\.venv\Scripts\python.exe scripts/dev.py start
```

### 두 사람 접속과 웹 화면

두 사람 테스트는 개발 PC에서 일반 창과 시크릿 창 또는 서로 다른 브라우저를 사용하면 됩니다.
서로 다른 일반 계정 A와 B로 접속합니다.

| ID | 준비와 확인 방법 | 정상 결과 |
| --- | --- | --- |
| U-01 | 두 계정이 같은 장소에서 `테스트 메시지 말`과 `'테스트 메시지`를 각각 입력합니다. | 두 방식 모두 같은 장소의 두 계정에 발신자 이름과 메시지가 표시됩니다. 닫는 따옴표는 필요하지 않습니다. |
| U-02 | B가 다른 장소로 이동한 뒤 A가 다시 말합니다. | 다른 장소의 B에게 방 채팅이 전달되지 않습니다. |
| U-03 | 두 계정이 초지에서 각각 어린청소룡을 사냥합니다. | 같은 파티라면 하나의 HP를 공유하며 합동 사냥합니다. 다른 그룹이라면 먼저 점유한 그룹만 일반 적을 공격할 수 있습니다. 보스는 여러 그룹에 공개됩니다. |
| U-04 | 두 계정이 수송차에서 각각 처음 보급상자를 조사합니다. | 두 계정 모두 붕대 2개씩 받을 수 있습니다. |
| U-05 | `접속자`를 입력합니다. | 접속자 목록을 조회할 수 있습니다. |
| U-06 | 한글을 조합 중인 상태에서 Enter를 누른 뒤, 조합이 끝난 명령을 실행합니다. | 조합 중인 글자가 명령으로 조기 전송되지 않고 완성한 명령이 정상 실행됩니다. |
| U-07 | 명령을 몇 개 입력하고 입력창에서 ↑·↓를 누릅니다. | 입력했던 명령을 앞뒤로 불러올 수 있습니다. |
| U-08 | 주변 행동 버튼과 동일한 텍스트 명령을 각각 사용합니다. | 이동·사냥·조사·착용 등 같은 행동으로 처리됩니다. |
| U-09 | 브라우저 화면 폭을 약 390px로 줄입니다. | 상태, 기록, 명령 입력과 전투 버튼을 사용할 수 있고, 아래로 스크롤해 임무·장비를 볼 수 있습니다. |
| U-10 | 로그인을 잘못된 비밀번호로 시도한 뒤 올바른 정보로 접속합니다. | 실패 이유가 표시되고 재시도할 수 있습니다. 비밀번호가 게임 기록에 출력되지 않습니다. |
| U-11 | `'어린청소룡 공격`, `'안녕하세요 말`, `할 말이 있어요 말`을 입력합니다. | 각각 `어린청소룡 공격`, `안녕하세요 말`, `할 말이 있어요`가 채팅으로 전달되고 게임 행동은 실행되지 않습니다. |
| U-12 | `말`, `'`만 입력하거나 301자 채팅을 입력한 뒤 300자 채팅을 입력합니다. | 빈 내용과 301자는 안내와 함께 거부하고, 300자는 전달합니다. |
| U-13 | `공격 어린청소룡`, `구매 붕대`, `말 안녕하세요`를 입력합니다. | 새 문법 안내가 나오며 전투·구매·채팅은 실행되지 않습니다. |
| U-14 | 소유한 장비를 `절단 마체테 무장`과 `절단마체테 wield`로 무장합니다. | 공백이 있는 이름과 별칭도 대상 뒤에 행동을 쓰면 정상 처리됩니다. |
| U-15 | `connect 서버 안내 말`을 입력한 뒤 `connect 계정 시험비밀번호`를 입력합니다. 실제 비밀번호는 사용하지 않습니다. | 첫 입력은 채팅으로 전달되고, 두 번째 입력은 전용 접속창 안내만 나오며 게임 기록과 ↑·↓ 입력 기록에 남지 않습니다. |

양방향 안전 거래, 장비 강화, Need/Greed 분배와 외부 공개 배포는 현재 구현 범위에 포함되지 않습니다.
해당 메뉴가 없는 것은 이 버전의 테스트 실패로 기록하지 않습니다.

## 깊은 밀림 수동 플레이

첫 임무를 완료해 윤대장에게 보고한 일반 탐사자로 통신탑 능선의 북쪽을 이동한다. 보고 전에는 밀림 입구 진입이 거절되어야 한다. 기존 캐릭터의 첫 임무·장비·방문 기록은 그대로 남아야 한다.

| 순서 | 행동 | 기대 결과 |
| --- | --- | --- |
| 1 | 능선에서 `북`, 밀림 입구에서 `선발대 길잡이에게 수락 말` | 새 지역 진입과 두 번째 임무 시작. `지도`에서 두 지역이 구분된다. |
| 2 | `북` → `관측 표식 조사` | 관측소 단서가 기록된다. 관측소에서 `동`으로 거목 군락에 이를 수 있다. |
| 3 | 거목 군락에서 `북` | 수위 표식을 아직 확인하지 않았다면 연구구역 진입이 거절된다. |
| 4 | 거목 군락에서 `남` → `수위 표식 조사` → 다시 `수위 표식 조사` → `북` → `신호 장치 조사` → `가방` | 표식을 반복 조사해도 신호전지는 한 개만 지급된다. 신호 장치가 전지 한 개를 소비하고 문을 열며, 가방에는 전지가 남지 않는다. 문이 열린 뒤 수위 표식을 다시 조사해도 전지를 지급하지 않는다. 문이 닫힌 상태에서 전지를 잃었다면 표식을 다시 조사해 한 개를 확보할 수 있다. |
| 5 | 밀림 입구에서 `서` → `늪지 보급품 조사` | 선택 분기에서 붕대 2개·정신안정모듈 1개를 한 번만 받는다. 그늘추적룡을 사냥할 수 있다. |
| 6 | 거목 군락에서 `북` → `북` | 연구구역 외곽을 지나 포식자 둥지에 도착한다. |
| 7 | `정글장도 무장`, `중장방호복 착용`, 붕대 준비 후 `밀림의포식자 공격` | 공용 보스의 공유 HP·4차례 도약·시체·보호 전리품이 기존 규칙대로 동작한다. 준비한 한 명만으로도 완료할 수 있다. |
| 8 | 밀림 입구로 돌아가 `선발대 길잡이에게 보고 말`, `임무` | XP 120·보급칩 120개·붕대 3개·특수 보급구역 출입증·포식자비늘장식을 한 번만 받고 두 임무의 완료 상태가 보인다. |
| 9 | 종료 후 재접속, 가능하면 서버 재시작 후 재접속 | 임무·발견·가방·방문 기록과 기존 파티·월드 객체가 유지된다. |

데스크톱과 약 390px에서 신규 Room 문장, 순수 텍스트 방향도, SURROUNDINGS 이동 버튼, 적/NPC/객체 의미별 색, `지도`·`임무`, 시체·전리품을 확인한다. 클릭한 방향과 직접 입력한 같은 텍스트 방향 명령은 동일한 서버 제한을 적용해야 한다. 현재 플레이 DB를 지우지 말고 별도 일반 계정과 테스트 DB를 사용한다.

2026-09-24 격리 DB의 브라우저 검증에서는 위 경로를 따라 두 표식 조사, 신호전지 1개만 지급·문 개방 시 소비, 보스 예고·특수 공격·처치, 시체 회수, 길잡이 보고·보상 1회 지급을 확인했다. 늪지 보급품의 중복 지급 거부와 방향 버튼 이동도 확인했다. 데스크톱(1366px)에서는 수몰 도로 화면과 방향도를, 모바일(390px)에서는 탐사 동선과 지도·임무·가방·주변 행동을 확인했으며 가로 넘침은 없었다. 실제 OS 한글 IME 조합, 데스크톱의 보스 화면, 보스 예고 직후 방어 피해 감소는 이번 브라우저 실행에서 확인하지 못했다.

## 5. 멀티플레이어·생명주기 시나리오

서로 다른 일반 계정 A/B를 두 창에 만들고, 점유·전리품 거부에는 파티 밖 C도 준비합니다. 공용 보스의 두 파티 분배는 D를 추가하여 A/B와 C/D 두 파티로 진행합니다. 같은 계정의 두 창은 서로 다른 참가자를 대신하지 못합니다. 표의 시각은 처치 시각 기준이며 서버 주기 검사 때문에 화면 변경에 수 초 차이가 날 수 있습니다. 이 표는 실행 절차이며 통과 기록이 아닙니다.

| 순서 | 조작 | 기대 결과 |
| --- | --- | --- |
| M-01 | 두 캐릭터 A/B 생성·접속 | 한글 이름과 개인 초기 장비가 각각 표시됩니다. |
| M-02 | A가 `B 파티초대`, B가 `파티수락` | 두 창에 같은 파티와 두 멤버가 표시됩니다. 버튼도 같은 명령을 보냅니다. |
| M-03 | `파티` 확인, B가 C 초대·A 제외 시도 | A가 리더이며 일반 멤버의 관리 명령은 거절됩니다. |
| M-04 | 둘 다 초지에서 `어린청소룡 사냥` | 같은 적 HP가 줄고 적 공격 타이머는 하나입니다. 두 번째 탐사자는 첫 처치 전에 공격에 참여해야 합니다. |
| M-05 | 교전 중 파티 밖 C가 같은 적 공격 | 다른 파티와 교전 중이라는 안내로 거절됩니다. 공격 버튼도 비활성화됩니다. |
| M-06 | 두 명 모두 피해를 준 뒤 처치 | 각각 경험치 11·크레딧 4를 받습니다. 참여하지 않은 파티원은 받지 않습니다. |
| M-07 | 처치 직후 보기·가방 확인 | 시체가 하나 보이고 적 사냥 버튼이 사라집니다. 아이템은 아직 가방에 없습니다. |
| M-08 | B가 `시체에서 모두 가져` | 각 아이템이 배정된 탐사자에게 갑니다. 다음 아이템/처치에서도 순번이 이어집니다. 드롭 하나만 나오면 여러 처치에 걸쳐 순번을 확인합니다. |
| M-09 | 다른 처치의 시체에서 C가 가져 시도 | 처치 후 120초 보호 중에는 거부됩니다. |
| M-10 | 시체를 회수하지 않고 30초 기다리기 | 시체가 없어지고 남은 아이템만 바닥에 나타납니다. |
| M-11 | 보호 중 A/B의 `회수 부품 가져` / `모두 가져` | 지정 배정자에게 지급됩니다. C는 여전히 거부됩니다. 공백 없는 이름도 동작합니다. |
| M-12 | 다른 바닥 아이템을 처치 후 120초까지 보존하고 C가 회수 | 보호가 종료되어 C에게 지급됩니다. 시체 소멸 시각부터 120초를 다시 세지 않습니다. |
| M-13 | 처치 후 45초 보기 | 같은 spawn의 적이 최대 HP로 하나만 재생성되고 바닥 전리품은 유지됩니다. |
| M-14 | A가 `B 파티제외`, 재초대·수락 | B가 제외되며 교전 중이었다면 참여도 정리됩니다. 다시 가입할 수 있습니다. |
| M-15 | A가 `B 파티장위임`, B가 탈퇴 | B에게 리더가 넘어갔다가 가장 먼저 남아 있던 A에게 승계됩니다. 마지막 멤버 탈퇴 시 파티가 없어집니다. |
| M-16 | A/B와 C/D가 각각 파티 구성, 각자 발전기 복구 후 능선 보스 합동 공격 | 두 그룹 모두 참여하고 동일 HP·차례·돌진 예고를 봅니다. |
| M-17 | 각 그룹이 실제 피해를 준 뒤 보스 처치 | 전체 경험치 130·크레딧 50이 그룹 기여 비중으로, 그룹 내부에서는 균등 분배됩니다. 정수 나머지는 결정적 순서로 지급됩니다. |
| M-18 | M-16에서 수리를 마친 수락자들이 능선 보스를 처치하고 임무·시체 회수·부두 보고를 확인합니다. 별도 격리 시험에서만 미수락자도 능선에 강제 배치해 함께 처치한 뒤 수락·재처치합니다. | 전투 적격자 모두 기존 배분을 받습니다. 사망 시 수락한 적격자만 `boss_defeated`가 기록되며 XP가 0이어도 같습니다. 미참여·이탈·시간 초과는 제외됩니다. 뒤늦게 수락하면 새 처치가 필요합니다. 개인 수리까지 마친 뒤 첫 보고만 보상을 줍니다. |
| M-19 | 리더 접속 종료 후 재접속 | 리더 변경 없이 파티·개인 기록이 유지됩니다. 교전 참여는 종료되며 재접속 후 새로 상대를 지정합니다. |
| M-20 | 남은 시체·초대가 있는 상태로 서버 종료, 만료 후 시작 | 초대 만료, 시체→바닥, 적 재생성, 보호 종료가 저장된 시각대로 처리됩니다. 다시 시작해도 아이템이 복제되지 않습니다. |

초대 경계도 확인합니다: 자기 자신·없는 이름·이미 소속된 탐사자·정원 4명 초과는 거절, 중복 초대는 안전, `파티거절`과 60초 만료 뒤 `파티수락`은 가입을 만들지 않아야 합니다. 재생성/시체 테스트를 위해 플레이 DB를 삭제하거나 초기화하지 않습니다.

390px에서는 파티 패널·전리품 버튼·명령 입력을 스크롤로 이용할 수 있고 가로 넘침이 없어야 합니다. 보조 안내·상태·버튼을 포함한 글씨는 최소 14px이며, 본문과 명령 입력은 16px를 유지합니다. 글꼴은 Neo둥근모 Code로 표시되고 외부 CDN 요청이 없어야 합니다. 장소 설명의 시체·바닥 아이템 행에는 이름만 표시하고 회수 명령은 주변 행동 버튼으로 제공합니다. 실제 OS 한글 IME 조합은 텍스트 붙여넣기나 가상 composition 이벤트와 별도로 검증합니다.

## 6. 자동 테스트 실행

개발 PC의 PowerShell에서 실행합니다. 명령이 끝난 직후 `$LASTEXITCODE`가 `0`이면 정상 종료입니다.

### 코드 검사와 규칙·통합 테스트

게임 서버를 켜지 않아도 실행할 수 있습니다.

```powershell
Set-Location -LiteralPath 'E:\Work\primal-zone'
.\.venv\Scripts\python.exe scripts/dev.py check
.\.venv\Scripts\python.exe scripts/dev.py test
```

| 검사 | 확인하는 내용 | 현재 정상 출력 |
| --- | --- | --- |
| `check` | Ruff 코드 검사 | `All checks passed!` |
| `test` 첫 단계 | 전투·장비·성장·보상·지도 연결·솔로 보스 등 규칙 검사 | 실제 출력의 `Ran N tests` 다음 `OK` |
| `test` 두 번째 단계 | 월드 생성, DB 저장, 실제 입력 문법·채팅·임무, 인증 입력과 명령 권한 등 통합 검사 | 실제 출력의 `Ran N tests` 다음 `OK` |

규칙 테스트와 통합 테스트를 모두 확인합니다. 첫 단계가 실패하면 다음 단계가 실행되지 않습니다.
통합 테스트는 `server.conf.settings_test`의 메모리 SQLite DB와 테스트 전용 빠른 해시를 사용합니다. 플레이 DB와 운영 인증 설정은 변경하지 않습니다. Windows 병렬 실행에서 Django가 만드는 임시 DB 복제본은 종료 시 제거됩니다.
기본 통합 실행은 CPU 수에 따라 최대 4개 프로세스를 사용합니다. 각 프로세스는 Evennia를 초기화하고 독립 DB를 사용합니다. GitHub Actions의 `Game checks`는 PR과 main push에서 동일한 검사와 2개 프로세스의 통합 테스트를 실행합니다.

```powershell
# 전체 검사를 직렬로 실행해 비교하거나 실패를 조사합니다.
.\.venv\Scripts\python.exe scripts/dev.py test --parallel 1
# 관련 통합 검사만 실행합니다. 경로를 지정하면 순수 검사 단계는 생략합니다.
.\.venv\Scripts\python.exe scripts/dev.py test tests.test_headquarters --parallel 2
# 준비 데이터와 임시 상태가 다음 테스트에 남지 않는지 역순으로도 확인합니다.
.\.venv\Scripts\python.exe scripts/dev.py test tests.test_fixtures --parallel 2 --reverse
```

적합한 통합 테스트는 `tests.base.WorldCommandTest`로 클래스마다 전체 월드를 한 번 준비합니다. Room ID만 공유하고 각 테스트는 객체를 일괄 조회합니다. DB rollback 후 Evennia 객체·명령 캐시를 정리하고 GC를 수행하므로 저장 값과 NDb 임시 상태가 다음 검사에 남지 않아야 합니다. 최초 로그인 순서가 중요한 본부 검사는 `GameCommandTest`로 기존 테스트별 월드 생성 순서를 유지합니다. 테스트 본문의 실제 bootstrap·migration·재접속 검사는 그대로 실행합니다.
인증 알고리즘 호환 검사에는 해당 해시를 명시적으로 지정합니다. `tblib` 개발 의존성은 병렬 worker의 실패 traceback을 부모 프로세스에 전달하기 위한 것입니다. 실패한 `subTest`는 이름·조건과 예외를 전달하고 Evennia 캐시·Mock를 가진 테스트 객체 전체는 전달하지 않습니다. 병렬 실패가 나오면 해당 테스트 경로와 `--parallel 1`로 재현할 수 있습니다.

**성능 개선 검증 (2026-09-28):** main `f9fcd52`에서 시작한 `codex/test-performance`의 미커밋 변경으로 `scripts/dev.py check`와 최종 기본 `scripts/dev.py test`를 통과했습니다. 순수 72개(0.075초)·통합 205개(60.975초), 총 277개이며 DB 준비 등을 포함한 통합 runner 시간은 70.112초입니다. 기존 199개 통합 테스트 본문·assertion은 그대로이며 격리·해시 호환·병렬 오류 전달 검사 6개를 추가했습니다. 실제 2개 worker의 일반 실패와 Evennia subTest 실패는 별도 의도적 실패 진단에서 원래 조건·traceback 및 종료 코드 1을 확인했습니다. 근거는 `work/test-optimization-final-full.log`와 `work/test-optimization-worker-failure-final.log`입니다.

최종 subTest 전달 검사 추가 전 직렬 전체는 통합 204개·251.349초, 4개 프로세스 전체는 204개·99.704초로 통과했습니다. 관련 역순 병렬 49개도 통과했고 최종 오류 전달 보완은 관련 직렬 검사 2개와 최종 전체 병렬로 확인했습니다. 실행 편차와 기준 차이를 고려하며 최신 직렬 전체를 205개 성공으로 표현하지 않습니다. 이전 표준 실행의 통합 199개·1153.144초는 과거 비교 기록입니다. 이 로컬 검증 시점에는 푸시 전이므로 새 구성의 CI 시간·성공은 미검증이었습니다. 최신 PR HEAD의 원격 CI는 PR Validation에서 별도로 확인합니다. 게임/UI 변경이 없어 브라우저와 smoke는 실행하지 않았습니다.

### 격리형 실제 서버 검사

개발 서버를 실행할 필요가 없다. 저장소 루트에서 실행한다.

```powershell
.\.venv\Scripts\python.exe scripts/dev.py smoke
.\.venv\Scripts\python.exe scripts/dev.py smoke-full
```

`smoke`는 Quick Live Smoke이고 `smoke-full`은 Full Gameplay E2E다. 둘 다 매 실행마다 `work/smoke/<mode>-<run-id>`에 코드 복사본·새 SQLite DB·일반 fixture 계정 3개를 준비하고 migrate→bootstrap→fixture→실제 Portal/Server 시작→HTTP/WebSocket readiness→시나리오→종료를 자동 처리한다. 외부 서버의 stop/reload/kill을 호출하지 않는다. OS가 선택한 서로 다른 loopback 포트 4개를 setup 동안 예약하고 시작 때 해제한다. 경합으로 bind가 실패하면 해당 실행만 실패한다.

`settings_smoke`의 marker, 작업 디렉터리, SQLite engine, 정확한 DB 경로를 설정 로드와 fixture 초기화 전에 확인한다. 사용자 `PRIMAL_DB_*`는 자식 환경에서 제외되며 PostgreSQL에 접속하지 않는다. 일반 `game/server/evennia.db3`는 읽기 전용 SHA256·mtime_ns·size 비교만 한다. fixture는 정상 Account/Character API로 생성하며 공개 가입을 호출하지 않는다. 무작위 비밀번호는 메모리/자식 stdin에서만 전달하고 로그에 출력하지 않는다. production 새 캐릭터 기본값·가입 throttle은 변경하지 않는다.

실제 서버/WebSocket으로 다음 단계를 확인한다.

1. fixture 로그인과 출정 대기실, 기본 파티/전투 없음
2. 중앙홀→부두, 윤대장 임무 수락, A/B 파티 초대·수락
3. 같은 적에 공동 참여, outsider C의 점유 공격 거절, 양쪽 경험치 보상·회수 전 보급칩 불변
4. 실제 시체 생성, 실물 drop의 순번 배정과 파티 공동 회수 권한, 보급칩 부분 분배·outsider 회수 거절
5. 그 시체를 회수하지 않고 actual delay callback으로 바닥 전리품 전환, 원래 보호 유지
6. 같은 spawn의 최대 HP 재생성, 보호 만료 뒤 outsider 실제 회수
7. 귀환→옥상→공용 승강기 5층→동·북 기본 병기점, 무기상 상품과 보급칩 구매
8. disconnect/logout→fixture 재인증, name/zone/hp/xp/credits/inventory/quest 비교

Quick 사냥은 1회이며 거래 검증용 준비금 150칩·체질 배분 4를 시작 fixture에 지급하고 기본 손 무기를 해제한다. Full 검증가의 준비금은 350칩으로 본부 전체 거래와 두 보스 붕대 재충전을 RNG 수입과 분리한다. 정산용 일반 회수부품 10개·패배 검증자의 HP 1도 준비한다. 신규 계정의 20칩 시작값·Phase 7C balance 검증과 구분하며 구매 장비·정비부품·시체·전리품 결과는 미리 만들지 않는다. mock delay나 미래 시각의 직접 reconcile을 사용하지 않는다. 접속 인증은 WebSocket handshake 다음 실제 서버 연결 안내를 기다려 Portal→Server 등록 race를 피한다. timeout은 인증/상태/전투/lifecycle/readiness/setup/종료별로 구분한다. Full은 monotonic 관찰 시각으로 조기 만료와 Quick 타이머 누출도 검사한다(시간 허용 오차: lifecycle 하한 1.5초·상한 10초, 첫 combat round 하한 0.5초).

| 항목 | Production / Full | Quick |
| --- | ---: | ---: |
| combat interval | 2.5초 | 2.5초 |
| corpse TTL | 30초 | 10초 |
| respawn delay | 15초 | 2초 |
| enemy total respawn | 약 45초 | 약 12초 |
| loot protection | 120초 | 20초 |
| claim timeout | 15초 | 15초 |
| participation timeout | 15초 | 15초 |
| enemy reset | 15초 | 2초 |

Quick는 실제 SQLite/state 전송이 단축 만료보다 늦어지는 환경에서도 첫 시체와 부분 지급을 관찰할 수 있도록 10초 시체 창을 사용한다. 공동 전투는 실제 join/state 왕복 전에 한 명만 처치하지 않도록 production 2.5초 공격 간격을 사용하며 점유·참여 자격은 production 15초를 유지한다. 이 설정은 marker로 격리된 Quick에만 적용하며 Full/일반 gameplay는 변경하지 않는다. Quick는 3분 이내의 연결 검증이 목적이며 PR/main CI의 별도 `smoke` job에서 실행한다. 기존 required `test` job은 유지한다. Full은 30/45/120초 production wall-clock 의미를 검증하는 수동/closeout 경로이며 일반 CI에서는 실행하지 않는다. 기존 장시간 lifecycle 검증을 Full로 이동한 것이며 deterministic integration의 시간/rollback 검사를 없애지 않는다.

성공하면 `PASS [quick/full]`과 전체 실행 시간을 출력하고 자체 프로세스·임시 디렉터리를 정리한다. 실패/KeyboardInterrupt에서도 own process를 종료하고 실패 DB·setup/server/portal/client 로그 경로를 출력한다. 실패 요약에 mode·scenario·player·revision·zone·HP/XP/Credits/combat 상태를 남긴다. CI 실패 단계는 `.log`의 마지막 80줄만 출력하며 credential/state가 담길 수 있는 DB는 출력/업로드하지 않는다. 저장소 Actions 허용 목록 때문에 별도 artifact 업로드 action은 추가하지 않는다.

공개 가입과 production signup throttle은 gameplay와 분리된 auth/registration 정책 검사다. Quick에서 fixture login/logout/relogin을 실제 검증하고, 가입·입력 검증은 기존 auth 통합/수동 절차를 따른다. 610초 정책 대기를 수행하는 공개 가입 system 검사는 필요 시 별도로 실행하며 Quick/Full의 선행 조건이 아니다. production signup 제한을 낮추거나 gameplay 실패를 가입 재시도로 숨기지 않는다.

Full은 이어 본부 전체 서비스·실제 패배/회복·통신탑/밀림 임무와 두 보스 최종 보고·같은 DB의 Portal+Server 실제 restart를 검증한다. 재로그인 후 persistent profile·native 소지품/장비/개인·공용 보관 Entity의 UUID·sequence·수량·tree·state·party·승강기·시설·환경 clock을 비교하고 live combat/claim 정리·실제 시체/respawn callback 완료·ground entry 보존을 확인한다. 브라우저 표시·OS IME와 모든 임무 branching은 smoke에 포함하지 않는다. 아래 단계별 과거 기록의 로컬 DB/610초/5회 사냥 설명은 당시 스크립트에 대한 기록이며 현재 실행 방법은 이 절을 따른다.

## 7. 막혔을 때 확인할 사항

| 증상 | 확인할 사항 |
| --- | --- |
| 게임 페이지가 열리지 않음 | 개발 PC에서 접속했는지, 서버 시작이 완료됐는지, 주소의 포트가 `8701`인지 확인합니다. |
| 페이지는 열리지만 연결되지 않음 | 화면의 재연결 버튼을 누릅니다. 계속 실패하면 WebSocket 포트 `4002`와 서버 로그를 확인합니다. |
| 가입 실패 | 이름 형식·중복, 비밀번호 안내, 최근 반복 가입 여부를 확인합니다. 이미 가입한 계정은 접속하기를 사용합니다. |
| 공격이 멈춰 있음 | `종료`·재접속 후에는 `대상이름 사냥`으로 살아 있는 상대를 다시 지정해야 합니다. 다른 그룹의 점유 또는 재생성 대기 중인지도 확인합니다. |
| 장비가 나오지 않음 | 확률 드롭은 여러 번 실패할 수 있습니다. 자원 정산소의 부품 정산과 지원동 NPC의 크레딧 구매 경로를 사용합니다. |
| 수리 또는 능선 진입 실패 | 임무 수락, 정비기록 조사, 정비용 회수부품 3개 확보, 발전기 복구 순서를 확인합니다. |
| 회복 후 체력이 기대만큼 늘지 않음 | 최대 체력 제한, 붕대 수량과 이어진 적의 공격 피해를 로그에서 확인합니다. |
| 화면 변경 사항이 반영되지 않음 | CSS·JavaScript를 수정했다면 아래 정적 파일 수집 명령을 실행한 뒤 브라우저를 새로고침합니다. |

정적 파일 수집은 다음과 같이 실행할 수 있습니다.

```powershell
Set-Location -LiteralPath 'E:\Work\primal-zone\game'
..\.venv\Scripts\python.exe -m evennia collectstatic --noinput
Set-Location -LiteralPath 'E:\Work\primal-zone'
```

서버 로그는 `game/server/logs/`에 있습니다. 오류 보고에는 발생 시각과 관련 오류 부분만 첨부하고 비밀번호나 비밀 설정 파일은 넣지 않습니다.
오류 재현을 위해 DB를 삭제할 필요는 없습니다. 새 임무 진행이 필요하면 별도 일반 테스트 계정을 사용합니다.

## 8. 결과 기록

아래 양식을 복사해 기록합니다. 수행하지 않은 항목은 **미실행**, 준비 조건을 맞추지 못한 항목은 **보류**로 적습니다.

```text
테스트 일시:
기준 커밋: (git rev-parse --short HEAD)
실행 환경: Windows / 브라우저와 버전 / 화면 폭
계정 구분: 신규 또는 기존 (비밀번호 기재 금지)
테스트 ID 또는 구간: 예) C-06, 첫 임무 전체
준비 상태: 장소 / 레벨 / 장비 / 임무 단계
입력·조작 순서:
기대 결과:
실제 결과:
판정: 통과 / 실패 / 보류 / 미실행
재현 횟수: 예) 3회 시도 중 3회
관련 게임 기록·오류·화면:
```

**기존 확인 기록:** 2026-09-14, 코드 기준 커밋 `66276bb`에서 규칙 테스트 18개, 통합 테스트 12개와 Ruff 검사를 통과했고 게임 페이지의 HTTP 200 응답을 확인했습니다.
커밋 메시지 재작성 후 동일한 코드의 커밋은 `8b50d6e`입니다. 위 결과는 재작성 전 실행 기록입니다.
해당 확인에서는 전체 브라우저 플레이와 실서버 자동 검사(`smoke.py`)를 다시 수행하지 않았습니다.
이 기록과 이후에 작성할 수동 테스트 결과를 구분해서 관리합니다.

## 9. 특성·숙련·기술과 재훈련

이 절은 2026-09-20 성장 시스템의 historical 절차·실행 기록이다. 옛 숙련·유료 학습·본부 경로·단축어를 현재 플레이에 적용하지 않는다. 현재 절차는 [장기 성장 검증](#장기-성장-현재-검증-절차), 실제 사용법은 [플레이 가이드](gameplay.md#성장과-재훈련)를 따른다.

별도 일반 탐사자로 부두에서 G-01~03을 확인한 뒤 `동` → `남` → `승강기` → `2층` → `내리기` → `동` → `북`으로 훈련실에 이동해 G-04~11을 확인합니다. 기존 v2 캐릭터를 사용한다면 DB를 지우지 말고 서버 재시작·재접속 후 기본 특성 10, 기술 Rank 1, 현재 레벨에 따른 미사용 포인트를 확인합니다. 레벨·XP·소지품·장비·임무·파티와 월드 객체가 유지되어야 합니다.

| ID | 입력·조작 | 정상 결과 |
| --- | --- | --- |
| G-01 | `상태`, `능력`, `기술`, `경험치`, `장비`, `가방` | 서로 다른 정보를 표시. 장비에는 착용품만, 가방에는 붕대 등 전체 소지품 표시 |
| G-02 | `상`, `능`, `기`, `장`, `가`, `ㅂ`, `ㄴ` | 각각 전체 명령과 같은 동작. 북으로 이동 후 남으로 부두 복귀 |
| G-03 | `'ㅂ`, `ㅂ 말`, `강철 마체테 무장`, `공격 어린청소룡` | 채팅의 ㅂ 보존, 공백 이름 허용, prefix 공격 거부 |
| G-04 | `탐사대 훈련관 대화` | 배분·학습·무료 재훈련 안내 |
| G-05 | 신규 Lv.1에서 `체질 2 배분` | 최대 HP 60→68, 현재 HP 60 유지, 미사용 특성 4→2 |
| G-06 | `힘 3 배분`, `힘 -1 배분` | 포인트 초과/음수 거부, 이전 특성·HP·포인트 그대로 |
| G-07 | `강타 배워` | Rank 1→2, 기술점수 2→1, 크레딧 20→16 |
| G-08 | `방어 배워`, `응급치료 배워` | 방어 Rank 2 학습 후 포인트 0. 응급치료 학습 실패 시 크레딧/Rank 불변 |
| G-09 | `특성 재분배` 반복 | 투자값 0, 포인트 4 반환. 기술·숙련·크레딧 불변, HP 무료 회복 없음 |
| G-10 | `기술 재분배` 반복 | 무료 Rank 1, 포인트 2 반환. 특성과 숙련 불변, 학습 크레딧 반환 없음 |
| G-11 | 특성·기술에 다시 투자 후 `전체 재훈련` | 두 풀 한 번에 반환, 레벨·XP·숙련·가방·장비·임무·파티 보존 |
| G-12 | 전투 중/훈련관 없음·보이지 않음/unsafe Room에서 배분·학습·재분배 | 서버가 거부. 화면 버튼도 비활성, 포인트/크레딧 부분 차감 없음 |
| G-13 | 실제 적에게 공격, 같은 차례에 공격/강타 반복 입력 | HP가 깎인 개인 차례마다 무기 숙련 XP 1. 입력 횟수만큼 증가하지 않음 |
| G-14 | 방어 예약 후 적에게 맞기 / 예약만 하고 도주 | 실제 피해가 감소한 경우에만 방어 숙련 XP 1 |
| G-15 | 체력이 부족할 때 붕대 / 최대 HP에서 붕대 | 실제 HP 증가 시 응급처치 XP 1. 최대 HP에서는 붕대·XP 불변 |
| G-16 | 파티원 A만 행동 | A의 숙련만 증가. 기존 파티 처치 XP 분배와 구별 |
| G-17 | 같은 약한 적 반복 / 더 높은 적 사냥 | 어린청소룡 Rank 2 상한 이후 증가 없음. 상위 적에서 해당 상한까지 계속 성장 |
| G-18 | 체질 투자 후 옥상 귀환→의무실 휴식, 훈련실로 돌아와 특성 재분배, 다시 체질 투자 | 감소한 최대 HP에 현재 HP clamp. 다시 투자해도 현재 HP 증가 없음 |
| G-19 | 기술 Rank 3 학습 | Lv.3 이상, Rank 2에서 추가 2점/8크레딧 차감. 최고 Rank 초과·조건 부족은 전체 불변 |
| G-20 | 재접속·서버 재시작 | 투자·Rank·숙련·포인트 계산 결과 유지. 기존 파티·전리품 생명주기 검증도 반복 |
| G-21 | 390px에서 성장 패널 펼치기, +1·배워·재분배 버튼 클릭 | 직접 텍스트 입력과 같은 결과. 가로 넘침 없이 전투·파티·회수 조작 유지 |

특성 총량은 `레벨×2+2`, 기술 총량은 `레벨+1`입니다. `투자 + 미사용 = 총량`을 재훈련 전후 확인합니다. 숙련은 20 XP당 1 Rank, 최대 10이며 어린청소룡/갈퀴사냥룡/고장난경비기/우두머리의 상한은 2/4/7/10, 비전투 회복은 2입니다. 재훈련으로 숙련을 초기화하지 않습니다.

자동 검사는 실제 수면 없이 차례 시각을 주입하여 중복 callback, 개인 숙련, 공유 HP, 원자적 저장 실패, v1/v2 migration을 검증합니다. 이 결과는 실제 OS 한글 IME 조합이나 브라우저 레이아웃 검증을 대신하지 않습니다. 브라우저 붙여넣기와 실제 IME 입력은 구분해 기록합니다.

**성장 시스템 확인 기록:** 2026-09-20, 실행 코드 기준 `45f55b2`와 같은 작업 트리에서 `uv run python scripts/dev.py check`와 `uv run python scripts/dev.py test`(규칙 24개·통합 61개)가 통과했습니다. `game`에서 `python -m evennia collectstatic --noinput`으로 변경 정적 파일 2개를 수집했습니다. 기존 플레이 DB와 분리한 검증용 DB/4101번 HTTP·4102번 WebSocket에서 Chrome으로 한글 일반 계정 생성, 버튼/명령 특성 배분, 현재 HP 보존, 기술 학습, 세 가지 재훈련, 정보·이동 단축어, 공백 포함 대상 대화·공격, 사냥·시체 표시·바닥 회수, 파티 초대·재접속·수락을 확인했습니다. 재훈련 후 실제 공격으로 얻은 무기 숙련 XP 3과 탐사 기록이 유지됐습니다.

이 확인 기록은 실제 OS 한글 IME, 브라우저 전체 보스 임무, 두 동시 브라우저의 공유 HP 검증을 포함하지 않습니다. 초기 Chrome 확장 프로그램 UI 차단을 해소한 뒤 390px 실제 게임 화면에서 특성 배분·기술 학습·전체 재훈련 버튼과 기존 전투·파티·전리품 영역 배치를 확인했습니다. viewport 390px에서 document clientWidth와 scrollWidth가 모두 375px로 가로 넘침이 없었습니다. 주기적인 월드 상태 전송 중에도 성장 버튼을 유지하도록 보완하고 학습·재훈련을 재검증했습니다. 별도로 수행하는 최종 HEAD 검증과 CI 결과는 PR 본문에서 구분해 기록합니다.

## 현재 위치 방향도

- 부두(북), 초지(북/동/남), 수송차(서), 관리동(서/동), 습지(북/남), 능선(남)에서 Room 텍스트와 SURROUNDINGS 방향도를 확인합니다. 없는 방향에는 버튼과 연결선이 없어야 합니다.
- 방향 버튼 클릭과 같은 방향 직접 입력이 동일하게 이동하고, 이동 직후 새 방의 방향도가 표시되어야 합니다. 전투 중 이동과 발전기 미복구 상태의 능선 진입은 기존처럼 거절되어야 합니다.
- Tab으로 방향 버튼에 접근하고 Enter로 이동합니다. `[현재]`는 버튼이나 Tab 정지점이 아닙니다. 같은 방의 반복 상태 갱신 중 포커스가 유지되어야 합니다.
- 데스크톱·중간 폭·390px에서 버튼 겹침, 가로 넘침, 연결선 어긋남이 없는지 확인합니다. 텍스트 로그의 공백 정렬과 Neo둥근모 Code 표시도 확인합니다.
- 향후 위/아래 등 특수 출구는 `기타 출구`에 나타납니다. 로그는 클릭 없는 일반 텍스트이며 SURROUNDINGS 버튼만 기존 방향 명령을 전송합니다.

**방향도 브라우저 확인 기록:** 2026-09-21, `9438f6a`에서 시작한 `codex/room-directions` 작업 트리의 최종 방향도 구현을 검증했습니다. Chrome 확장 프로그램 연결 차단 후 자동 조작 세션을 복구하여 Codex 내장 브라우저에서 검증용 DB의 일반 탐사자로 진행했습니다. 부두·초지·수송차·관리동·습지·능선의 실제 출구와 텍스트 방향도, 버튼 이동과 즉시 갱신을 확인했습니다. 기존 명령으로 사냥·시체/바닥 전리품 회수·발전기 수리를 진행했으며 전투 중 이동과 미복구 능선 진입은 거절됐습니다. 키보드 Tab/Enter, 반복 전투 상태 전송 중 방향 버튼 포커스 유지, 1280px·768px·390px 레이아웃을 확인했습니다. 390px에서 문서 clientWidth/scrollWidth는 모두 375px, 방향 버튼은 44×44px였고 콘솔 오류/경고는 없었습니다. 실제 OS 한글 IME, 모든 파티 조합과 전체 보스 임무는 이번 방향도 검증에서 재실행하지 않았습니다.

같은 최종 구현에서 `uv run python scripts/dev.py check`, `uv run python scripts/dev.py test`(규칙 24개·통합 64개, 총 88개), `node --check game/web/static/webclient/js/primal.js`, `git diff --check`가 통과했습니다. `game`에서 `uv run python -m evennia collectstatic --noinput`도 수행했습니다. 검증용 서버는 종료했으며 플레이 DB와 이동 규칙은 변경하지 않았습니다.

## 텍스트 인터페이스 확인

1. 부두·초지·수송차·관리동·발전실에서 `보기`를 실행합니다. Room은 장소 묘사와 실제 대상의 문장으로 나타나며, 대상별 명령 목록은 나오지 않아야 합니다. NPC는 청록, 적은 따뜻한 적색, 객체는 금색, 실제 출구 방향은 연두색입니다.
2. `윤대장 보기`, `어린 청소룡 보기`, `보급상자 보기`, `발전기 보기`, `<시체 이름> 보기`, `낡은 마체테 보기`를 실행합니다. 실제 타입의 설명과 지원 행동만 표시되어야 합니다. 소지품 이름에는 공백을 넣어도 조회할 수 있습니다.
3. 일반 공격·강타·방어·회복을 사용합니다. 무기/붕대는 아이템색, 적은 적색이며 실제 피해·회복량은 기본색입니다. 마지막 일격의 표시 피해는 남은 HP를 넘지 않아야 합니다. 처치는 문장으로, 확정 XP·크레딧만 보상색으로 표시합니다.
4. 두 계정으로 파티를 만들고 같은 적을 공격합니다. 시체를 살펴 배정자와 보호 상태를 확인하고, 다른 파티원이 `시체에서 모두 가져`를 입력해도 실제 배정자에게 아이템이 들어가야 합니다. 배정 문장의 아이템/플레이어 색과 가방을 대조합니다. 바닥 전리품에도 같은 규칙이 적용되어야 합니다.
5. `상태`, `능력`, `경험치`, `기술`, `장비`, `가방`, `상점`, `임무`, `파티`, `도움말`을 조회합니다. 실제 수치·레벨 기준·Rank·포인트·가격·착용 상태와 일치하고, 제목/섹션/행을 구별할 수 있어야 합니다. 아이템 이름은 어디서나 같은 색이어야 합니다.
6. 검증용 계정 채팅에 `<img src=x onerror=alert(1)>`, `|r문자|n`, `$You()`, `어린청소룡 북 공격`을 넣습니다. HTML 실행이나 명령 실행이 없어야 하며 채팅 본문의 이름/방향을 자동 색칠하지 않아야 합니다. 웹 로그 안에 이미지·링크·script가 생성되면 실패입니다.
7. 데스크톱과 390px에서 위 화면을 확인합니다. 긴 정보는 줄바꿈하되 가로 스크롤이 없어야 하고 색 단어는 링크처럼 동작하지 않아야 합니다. 기존 방향/전투/파티 버튼, 키보드 포커스와 명령 입력을 유지해야 합니다.

자동 검사는 `tests/test_text.py`의 의미 역할·실제 결과값·정보 조회·프로토콜 리터럴 처리와 기존 전체 회귀 테스트를 함께 실행합니다. 실제 OS 한글 IME와 실제 터미널 표시 검사는 별도로 수행하고, 프로토콜 단위 테스트로 대체했다고 표현하지 않습니다.

**시맨틱 텍스트 브라우저 기록 (2026-09-22):** `c088cae`에서 시작한 이번 작업의 검증용 별도 SQLite DB에서 일반 계정 두 개를 사용했습니다. Codex 내장 브라우저의 1366px/390px 화면에서 부두·초지·수송차·관리동·발전실 Room, NPC/적/상자/발전기/시체 보기, NPC 대화, 일반 공동 전투·처치·개인 보상·파티 순번 전리품, 모든 정보 조회 화면과 도움말을 확인했습니다. 추가 솔로 사냥에서 시체 소멸 후 바닥 전리품·적 재생성·회수·붕대 회복을 확인했습니다. 상점의 교환 비용을 별도 행으로 바꾼 뒤 390px에서 다시 확인했습니다. 강타 문장의 중복 조사와 도움말 사용 예의 행동 강조를 보완한 뒤 실제 전투와 390px 도움말을 다시 확인했습니다.

390px에서 문서 clientWidth/scrollWidth는 375/375px, 로그는 339/339px였고 정보창 내부에도 가로 넘침이 없었습니다. HTML 공격 문자열은 채팅의 일반 텍스트로 표시됐으며 로그의 img/script/a 노드는 0개, 두 세션의 콘솔 오류·경고는 0개였습니다. 채팅 본문의 적 이름·방향·명령은 의미 색을 얻지 않았습니다. 현재 로그에서 가장 밝은 배경색 `#1c2d21`을 기준으로 팔레트의 계산 대비는 6.06:1 이상입니다.

실제 OS 한글 IME, 실제 Telnet 터미널, 색각 시뮬레이션/스크린리더, 전체 보스 임무, `scripts/smoke.py` 전체 실행은 이번 수동 검증에 포함하지 않았습니다. 파티·전투·성장·생명주기·솔로 임무 회귀는 별도의 최종 자동 테스트 결과로 확인하며 브라우저 확인과 구분합니다. 출력 예는 [텍스트 출력 예](text-examples.md)에 정리했습니다.

**최종 자동 검증:** 기능 커밋 `e424802`과 동일한 코드에서 `uv run python scripts/dev.py check`, `uv run python scripts/dev.py test`(규칙 24개·통합 73개, 총 97개), `node --check game/web/static/webclient/js/primal.js`가 통과했습니다. `game`에서 `uv run python -m evennia collectstatic --noinput`을 완료했고 최종 스테이징 내용의 `git diff --cached --check`도 통과했습니다. 이후 문서 커밋에는 실행 코드 변경이 없습니다. PR의 최종 HEAD CI는 PR 본문에 별도로 기록합니다.


### Compact 정보창 확인

- `상태`, `능력`, `경험치`, `기술`, `장비`, `가방`, `상점`, `임무`, `파티`, `도움말`을 1366px와 390px에서 조회한다. `[제목]` 다음에 바로 내용이 시작하고, 반복 항목 사이에 빈 줄을 넣지 않는다.
- 상태 요약과 능력의 기본값/투자값, 장비 보정의 역할이 구분되어야 한다. 최고 등급 경험치에는 다음 등급이 없고, 최고 Rank 기술에는 다음 비용 대신 최고 Rank를 표시한다.
- 가방 분류는 비어 있을 때 생략하고 착용 표시를 유지한다. 상점 크레딧 가격과 정산 수량·환율, 기술의 다음 조건은 실제 콘텐츠와 일치해야 한다. R은 Rank, C는 크레딧이다.
- 임무의 `+ / > / -`와 완료 단계 수, 파티장·멤버·전리품 순번·초대자·수락/거절 명령을 확인한다.
- `공격 도움말`, `사냥 도움말`, `능력 도움말`에서 같은 command metadata의 설명/사용법/별칭과 특성 효과를 확인한다. `도움말 공격`은 prefix 명령으로 실행되지 않아야 한다.
- 긴 이름이나 분류 행은 공백 우선으로 자연스럽게 줄바꿈하고 가로 스크롤이 생기지 않아야 한다. 글자 크기·색·입력창·SURROUNDINGS 버튼은 유지한다. 대상 보기의 설명/상태/행동과 Room·세계 사건 출력도 유지한다.

**Compact 브라우저 기록 (2026-09-22):** PR #3 `064e616`에서 이어진 compact 변경으로 별도 검증 DB의 일반 계정 두 개를 사용했다. 최종 CSS의 `word-break: keep-all` 적용을 확인한 뒤 1366px/390px에서 10개 정보 명령과 윤대장 보기를 확인했다. 상세 도움말과 특성 효과, 입력창/조회 버튼, 파티 초대·수락 후 파티장과 멤버 표시를 확인했다. 두 세션 콘솔 오류/경고는 0개였다. 390px 문서 clientWidth/scrollWidth는 375/375px, 로그는 339/339px이며 확인한 모든 정보창에서 가로 넘침이 없었다. 실제 OS IME, Telnet 클라이언트, 전체 사냥/보스 임무는 이번 compact 수동 검증에 포함하지 않았다. terminal 출력은 자동 테스트에서 ANSI 변환 후 원문 보존을 확인했다.

동일한 신규 캐릭터 기본값을 이전 formatter와 최종 formatter에 전달한 논리적 행 수(브라우저 자동 줄바꿈 전)는 다음과 같다. 과거 화면의 픽셀 높이를 재측정한 값은 아니다.

| 명령 | 이전 | compact |
| --- | ---: | ---: |
| 상태 | 19 | 5 |
| 능력 | 22 | 6 |
| 경험치 | 12 | 2 |
| 기술 | 18 | 5 |
| 장비 | 13 | 4 |
| 가방 | 10 | 3 |
| 상점 | 13 | 6 |
| 임무 | 13 | 6 |
| 파티 없음 | 5 | 1 |
| 도움말 | 147 | 12 |

최종 신규 캐릭터의 실제 정보창 높이는 상태 153px(1366/390 공통), 기술 153/281px, 가방 102/127px, 도움말 383/562px였다. 상세 수치는 위 일반 계정의 기본값에 해당하며 장비·멤버 수·이름 길이에 따라 달라진다. 실제 개행과 값은 [출력 예](text-examples.md)를 따른다.

Compact 최종 자동 검증은 PR #3의 `064e616` 이후 추가 커밋과 동일한 코드에서 수행했다. `uv run python scripts/dev.py check`, `uv run python scripts/dev.py test`(규칙 24개·통합 76개, 총 100개), `git diff --check`가 통과했고 정적 파일 수집을 완료했다. JavaScript는 변경하지 않았다. 정확한 최종 HEAD와 CI 결과는 PR 본문에 기록한다.

## 아이템 상호작용과 보관 확인

일반 계정 A/B를 같은 부두에 접속시킨다. 기존 플레이 DB를 삭제하지 않으며 별도 검증 환경을 권장한다.

1. 가방에 붕대 3개가 있을 때 `붕대 버려` 후 가방 2개/바닥 1개를 확인한다. B도 즉시 `붕대 가져`로 회수할 수 있어야 한다. `붕대 모두 버려`와 기존 `붕대 모두 가져`, `모두 가져`도 확인한다.
2. `B이름에게 붕대 줘`와 `B이름에게 붕대 모두 줘`로 A/B 수량과 두 웹 가방이 즉시 바뀌는지 확인한다. 자기 자신·NPC·다른 Room·없는 플레이어 및 전투 중 받는 대상은 거절하고 상태를 유지해야 한다.
3. `상점`, `야전식량 구매`, `정제수 구매` 후 HP가 부족할 때 `야전식량 먹어`/`정제수 마셔`로 각각 12/6만큼 회복하고 수량 하나만 줄어야 한다. 치료 숙련은 유지한다. 잘못된 행동, 최대 HP, ALL 소비, 전투 중 사용, 크레딧 부족은 상태 불변이어야 한다. 기존 `회복`은 붕대와 치료 숙련을 사용한다.
4. `강화 조끼 벗어`, `강철 마체테 해제`로 빈 슬롯을 만든다. 장비/상태/웹의 없음 표시와 가방 수량 보존을 확인한다. 초지에서 `어린청소룡 때려`로 맨손 전투, 중복 적 환경에서 `갈퀴사냥룡 2 때려`의 번호 선택과 ALL 거절을 확인한다.
5. 부두에서 `동` → `남` → `서` → `북`으로 보관실에 이동해 `보관상자에 붕대 넣어`, `보관상자에 붕대 모두 넣어`, `보관상자 보기`, `보관상자에서 붕대 꺼내`, `보관상자에서 붕대 모두 꺼내`를 확인한다. 다른 탐사자도 공용 물건을 꺼낼 수 있다. 중복 상자는 `보관상자 2`를 사용하며 마지막 물건은 한 번만 지급되어야 한다.
6. 방어구를 벗은 뒤 `개인 보관함에 강화 조끼 넣어`, `개인 보관함 보기`, `개인 보관함에서 강화 조끼 꺼내`를 확인한다. A/B는 같은 객체를 사용해도 자신의 contents만 보여야 한다. 재접속 후 해제한 슬롯과 개인 보관을 유지하고 검증 서버 재시작 후 공용 contents도 유지해야 한다.
7. 무기 하나가 장착되고 같은 identity 두 개를 소유했다면 한 개만 이동해야 한다. `모두`도 장착분을 남긴다. 유일한 장착 장비와 밀림 신호전지의 버려·줘·공용/개인 보관은 모두 거절한다. 신호전지를 이동시키고 재조사하는 복제가 없어야 한다.
8. 1366px/390px에서 해제·벗어·음식/음료 버튼, 빈 슬롯, 상자 SURROUNDINGS 보기, 긴 설명 줄바꿈과 가로 넘침을 확인한다. 버튼은 같은 서버 텍스트 명령을 보내야 한다. 자동 문자열 입력은 실제 OS 한글 IME 검증으로 기록하지 않는다.

**아이템 상호작용 브라우저 기록 (2026-09-27):** `origin/main`의 `45dbf80`에서 시작한 `codex/item-interactions` 변경을 별도 DB와 일반 계정 두 개로 확인했다. 벗어/해제 버튼, 빈 장비 표시, 음식/음료 구매와 소비(HP +12/+6), 버려 후 바닥 회수 버튼, 공용 상자 넣어/꺼내, 개인 보관함 분리, 줘 이후 양쪽 가방 갱신을 실제 웹 조작으로 확인했다. 검증 서버를 종료·재시작한 뒤에도 빈 장비 슬롯과 개인/공용 보관 내용이 유지됐다. `어린청소룡 때려`로 맨손 전투·처치 후 기존 시체 회수 버튼도 확인했다. 기존 플레이 DB는 초기화하거나 변경하지 않았다.

1366px에서 문서 clientWidth/scrollWidth는 1351/1351px, 로그는 745/745px, 가방은 228/228px였다. 별도 두 번째 탭의 실제 390px viewport에서는 문서 375/375px, 로그 339/339px, 가방 317/317px로 확인한 행의 가로 넘침은 없었다. 두 탭의 콘솔 오류/경고는 0개였고 아이템 semantic 색도 유지됐다. 화면 캡처 API가 실패하여 픽셀 단위 시각 검토는 완료하지 못했다. 한글 명령은 자동 문자열 입력으로 확인했으며 실제 OS 한글 IME 조합 검증은 미실행이다. 중복 적의 `2 때려`, 실패 시 원자성, 임무 아이템 제한과 기존 파티/전리품 회귀는 자동 테스트 근거와 구분한다.

## 슬롯별 장비 확장 확인

이 절은 ItemEntity와 최종 콘텐츠 이전의 historical 절차·실행 기록이다. 아래 지원동 3층·상점·옛 장비 6종·가격은 당시 상태이며 현재 목록은 [최종 콘텐츠](final-content.md), 조작은 [플레이 가이드](gameplay.md#장비아이템보관)를 따른다.

- 지원동 3층 무기상/방어구상의 `상점`에서 당시 README 장비 표의 신규 6종과 크레딧 가격을 확인한다. 충분한 크레딧으로 각각 구매하고 정확한 비용과 수량 +1을 확인한다. 부품을 가진 것만으로 구매할 수 없고 먼저 정산소에서 크레딧으로 정산해야 한다. 자원 부족이면 전체 상태가 유지되어야 한다. 당시 정의와 가격의 보존 위치는 [Historical 슬롯별 장비](architecture.md#historical-슬롯별-무장과-착용)를 따른다.
- `강철 마체테 무장`, `강화 조끼 착용` 및 `wield` / `wear` 별칭을 확인한다. `무장 강철마체테`, `착용 강화조끼`, `강철마체테 equip`은 지원하지 않는다.
- 사냥창·정글도·중량카빈은 `무장`, 가죽보호복·경량전술조끼·중장방호복은 `착용`한다. 수량과 다른 슬롯은 유지되어야 한다. 정글도+경량전술조끼의 장비 보정은 공격 +9 / 방어 +3이다.
- 무기에 `착용`, 방어구에 `무장`, 붕대·회수부품에 두 행동을 각각 시도한다. 모두 실패하고 장비·수량·HP·크레딧을 바꾸지 않아야 한다. 반대 슬롯이면 올바른 행동을 안내해야 한다. 전투 중에는 두 행동 모두 거절한다.
- `아이템이름 보기`의 아이템 색과 올바른 행동, `무장 도움말` / `착용 도움말`의 사용법·별칭, 가방의 `[착용]`, 장비의 양쪽 슬롯 합계를 확인한다.
- 웹 가방에서 미장착 무기는 `무장`, 방어구는 `착용` 버튼이어야 한다. 버튼과 직접 입력의 결과가 같고 장착 표시·공격·방어가 갱신되어야 한다. 데스크톱과 약 390px에서 긴 신규 장비 이름·버튼·상점 텍스트가 가로 넘침 없이 보여야 한다.

이번 장비 변경의 자동 검증은 순수 규칙 28개와 Evennia 통합 80개가 통과했다. 브라우저 검증은 Chrome 확장 프로그램 UI가 조작을 차단하여 미완료다. 실제 버튼 클릭·390px 표시·OS 한글 IME는 통과로 간주하지 않는다. 격리 검증 DB를 사용했고 기존 플레이 DB는 변경하지 않았다.


## 동적 환경 확인

후속 정합성 확인에는 다음을 포함한다.

- 부두 clear/fog, 관리동 clear/rain/storm, 습지 clear/fog에서 static 설명은 같고 환경 문장만 달라지는지 확인한다. 부두의 고정 안개, 관리동의 현재 강우, 습지의 안개 중복이 없어야 한다.
- 실제 CSS `?v=lighting`·JS `?v=elevator` URL과 환경 헤더를 확인한다. 데스크톱 `환경 확인` 버튼과 직접 `날씨` 입력의 정보가 같아야 한다. 모바일에서는 기존 FIELD GUIDE 숨김 정책을 유지하며 가로 넘침이 없어야 한다.
- 같은 period 경계에서 야외는 메시지 한 번, 발전실 indoor/dim은 동일 문장 메시지 없이 헤더만 갱신되어야 한다. rain→storm은 발전실에서도 바깥 빗소리 변화 메시지 한 번이어야 한다.
- 별도 DB의 version 없는 state를 읽을 때 DB를 쓰지 않고, reconcile 후 version 1만 추가되는지 확인한다. clock/현재 weather/seed/step/기한을 비교하고 다시 실행하면 migration 쓰기가 없어야 한다. 미래 version은 데이터를 보존하며 오류를 반환해야 한다.

별도 검증 DB에서 같은 Weather Zone의 일반 계정 두 개를 사용한다. 운영 DB를 초기화하거나 환경을 시험하기 위해 실제 플레이 profile을 변경하지 않는다.

1. `날씨`/`환경`의 출력이 같고 `날씨 도움말`에 alias가 표시되는지 확인한다. 4배속 시각과 웹 상단 서버 상태가 맞아야 한다.
2. 부두/초지/수몰된 도로(outdoor), 관측소(sheltered), 관리동/발전실(indoor)에서 static 설명 다음 환경 문장과 기존 방향도·객체가 유지되는지 확인한다. 비가 실내를 직접 적신다고 묘사하면 안 된다.
3. `북 봐`의 목적지 환경과 실제 이동 후 local 환경을 비교한다. selector/HP/loot는 원거리에서 숨기고 실제 이동 후에는 그대로 보인다. 잠긴 능선/밀림/연구구역은 환경도 노출하지 않는다.
4. 테스트 fixture에서 새벽/낮/해질녘/밤 경계를 확인한다. 맑은 밤 보름/삭의 밝기 차이, 낮에 달빛이 더해지지 않음, 폭우/안개의 낮은 시야를 확인한다. 시야가 나쁘면 새 일반 상대 획득과 작은 전리품 회수는 제한하며 광원 사용 후 허용되는지 확인한다. 기존 교전은 계속된다.
5. 시간대/날씨가 바뀌어 현재 장소의 환경 문장이 달라지면 같은 zone의 접속 계정에게 한 번만 안내되고 웹 상태가 갱신되어야 한다. 동일 날씨 기간 갱신과 5초 sweep는 로그를 반복하지 않는다. 로그아웃한 계정에게 과거 알림을 누적하지 않는다.
6. 검증 서버 종료/재시작 후 clock epoch와 기상 구간을 유지하며 지난 시각을 복구하는지 확인한다. 과거 변화 문장이 연속 출력되지 않아야 한다. 캐릭터 inventory/quest/visited는 환경 조회만으로 변하지 않는다.
7. 1366px/390px에서 환경 헤더·Room·방향 정찰·날씨 정보창의 줄바꿈, 가로 넘침, semantic 색과 기존 SURROUNDINGS 버튼을 확인한다. 입력 JS를 바꾸지 않았더라도 실제 OS IME와 자동 문자열 입력은 구분해 기록한다.

자동 검증은 `scripts/dev.py test`가 순수 `world/test_*.py`와 Evennia `tests`를 모두 실행한다. epoch/경계/달/빛/시야, seed 전이/기한/재시작/장기 복구, DB 실패/알림 중복 방지, local/distant/web 시각 일치, 차단된 목적지 미조회, profile 불변과 기존 selector/권한 회귀를 함께 확인한다.

**환경 브라우저 기록 (2026-09-27):** `origin/main`의 `0567810`에서 시작한 변경을 별도 SQLite DB와 일반 계정 두 개로 확인했다. 1366px/390px에서 초지의 static 설명·환경·방향도·객체 순서, `북 봐`의 제한된 정찰, `날씨` 정보창과 서버 환경 헤더를 확인했다. 낮→해질녘 전환은 당시 접속 계정에 한 번, 비→폭우 전환은 같은 zone의 두 계정에 각각 한 번 출력되었다. 반복 sweep 중 추가 알림은 없었다. 물안개 습지의 잠긴 출구는 기존 차단 문구만 표시했고 목적지 환경을 노출하지 않았다. 관리동과 발전실에서 밖의 폭우와 실내의 밝기·빗소리 묘사를 구분했다.

검증 서버를 종료·재시작한 뒤 DB의 clock epoch와 zone 날씨·시작/종료 시각·seed·step이 재시작 전 값과 같았다. 재접속 시 진행한 게임 시각과 현재 폭우가 표시되고 지나간 알림을 재생하지 않았다. 1366px의 문서 clientWidth/scrollWidth는 1351/1351px, 로그는 745/745px였다. 실제 390px viewport의 문서는 375/375px, 로그는 339/339px로 가로 넘침이 없었고 화면 캡처로 줄바꿈·색상·기존 SURROUNDINGS를 확인했다. 재접속 후 해당 탭의 콘솔 오류/경고는 0개였다. 검증 서버는 확인 후 종료했으며 기존 플레이 DB는 초기화하거나 변경하지 않았다.

**초기 구현 자동 검증 (47ffa0b):** 당시 구현 코드에서 `.\.venv\Scripts\python.exe scripts/dev.py check`, `.\.venv\Scripts\python.exe scripts/dev.py test`가 통과했다. 순수 규칙 49개와 Evennia 통합 156개, 총 205개이며 실패는 0개다. JavaScript 문법 검사와 `git diff --check`가 통과했고 `game` 및 별도 검증 환경에서 정적 파일 수집을 완료했다. 이후 변경은 이 검증 기록 문서뿐이다. 최신 PR HEAD의 CI는 PR 본문에서 별도로 확인한다.

실제 OS 한글 IME는 미검증이며 자동 한글 문자열 입력을 IME 확인으로 간주하지 않는다. 5종 전체 날씨·밤/달·sheltered 및 artificial의 모든 조합을 실제 브라우저에서 전수 확인하지는 않았고 이 경계는 자동 테스트로 검증했다. 이번 수동 확인은 환경 변경 범위에 집중했으며 전체 보스 진행이나 `scripts/smoke.py`를 반복하지 않았다.


**환경 후속 자동 검증 (2026-09-28):** 환경 표현·전환 알림·schema version·template 변경이 포함된 최종 코드에서 `scripts/dev.py check`와 `scripts/dev.py test`가 통과했다. 순수 규칙 53개와 Evennia 통합 162개, 총 215개이며 실패는 0개다. 추가된 10개 테스트는 알려진 static 기상 충돌, 날씨 변경 전후 static/객체 불변, 동일 observed_at의 before/after 비교, fixed-light period no-spam과 웹 push, 실내 weather 알림, v0→v1 보존·반복 안전·미래 version 거절, 새 asset 주소와 환경 버튼을 검증한다. JavaScript 문법 검사와 diff 검사가 통과했고 정적 파일 수집은 기존 환경 자산과 같아 213개가 unmodified였다. 실제 OS 한글 IME는 이번에도 미검증이다.


**환경 후속 브라우저 기록 (2026-09-28):** 별도 DB에서 부두 clear/fog, 관리동 clear/rain, 습지 clear/fog의 local 출력을 확인했다. static 설명은 같고 현재 안개·빗소리만 Environment에서 표시되며 안개 문장은 각 Room 출력에 한 번이었다. `북 봐`의 환경 요약·잠긴 출구 차단과 `날씨`, FIELD GUIDE의 환경 확인 버튼을 확인했다. 실제 CSS/JS 주소는 모두 `?v=environment`였으며 과거 query의 캐시가 존재하는 상황 자체는 별도로 재현하지 않았다. 1366px 문서 1351/1351px·로그 745/745px, 390px 문서 375/375px·로그 339/339px(clientWidth/scrollWidth)로 가로 넘침이 없었고 모바일 FIELD GUIDE는 기존 숨김 정책을 유지했다.

같은 경계에서 야외 부두 계정은 낮→해질녘 ambient 1회, 발전실 indoor/dim 계정은 0회였고 두 헤더 모두 해질녘으로 갱신되었다. 이후 비→폭우는 관리동과 발전실에서 각각 빗소리 변화 알림 1회였다. 확인한 두 탭의 콘솔 오류/경고는 0개다. version 없는 fixture를 실제 별도 DB에 저장한 뒤 readonly 조회는 쓰지 않고 reconcile이 version 1만 추가하며 clock epoch·weather·seed·step·기한을 보존한 것을 확인했다. 기존 플레이 DB는 수정하지 않았다. 전체 날씨/달/노출 조합·실제 OS IME는 전수 수동 검증하지 않았으며 계산·저장 경계는 자동 테스트로 검증했다.


## 환경 시야와 광원 검증

후속 정합성 확인은 별도 DB에서 다음을 추가한다.

- 맑은 낮 부두는 낮빛 문장을 유지하고, 밤 부두는 실제 밝기를 개선하는 시설 조명을 묘사한다. 관리동/발전실은 power off/on의 base/facility 표현을 비교한다.
- legacy bare facility state의 True가 version 1의 states에 유지되는지 서버 재시작과 attribute cache reload로 확인한다. 단순 light 조회는 저장하지 않으며 미래 version은 개인 진행과 공용 데이터를 변경하지 않고 오류로 중단해야 한다.
- wreck clear는 `비상장비함 조사 · 보급상자 조사`, poor는 `비상장비함 조사`, poor + 손전등으로 clear 회복 후는 두 안내가 보인다. 같은 시각의 SURROUNDINGS와 selector에서도 숨은 보급상자 이름이 새지 않아야 한다.
- 손전등 보기를 전원 없음/ON 10분 경과/OFF 잔량 있음에서 확인한다. 설명·삽입 문법과 현재 상태가 나오고 같은 시각의 확인/웹 잔량과 일치해야 한다. 일반 건전지·무기·방어구·붕대 보기도 확인한다.
- 공용 전력 False→True의 영향권 접속자는 시설 가동 사건과 state push를 받고 True→True는 사건을 반복하지 않는다. 개인 발전기 단계는 각각 부품 3개·XP 50·개인 진입 조건을 유지한다.
- 1366px/390px에서 환경 헤더·Room hint·SURROUNDINGS·가방 광원 버튼·보기/확인 출력을 확인하고 가로 넘침과 콘솔 오류/경고를 기록한다. 이 후속 수정은 JS/CSS를 변경하지 않으므로 기존 `?v=lighting` 자산을 사용한다.

**광원 후속 브라우저 기록 (2026-09-28):** 별도 SQLite 검증 DB에서 밤/폭우 wreck의 안내와 SURROUNDINGS에는 비상장비함만 나타났고, 전원 삽입·켜기 후 두 상자 안내와 버튼이 함께 나타났다. 손전등 보기의 전원 없음/ON/OFF 잔량과 확인의 상태가 맞았으며 가방 끄기 버튼도 기존 명령을 전송했다. 전력 OFF 관리동은 밤의 환경, 발전실은 고정 어스름을 표시했다. 발전기 수리 버튼으로 첫 시설 가동 사건과 밝음 state를 확인했고 ON 관리동/발전실은 시설 문장으로 바뀌었다. 밤 부두의 시설 문장과 재시작 후 맑은 낮 부두의 낮빛 문장을 구분했다. 저장 감사에서 시설 schema version 1/outpost_power=True와 A generator_fixed=True, B=False가 유지됐다. 개인 부품·보상·진입 조건과 후속 플레이어의 발전기 서사는 이번 수정에서 바꾸지 않았다.

맑은 수송차는 광원 OFF에서도 두 대상 안내가 나왔다. 1366px의 최종 문서 clientWidth/scrollWidth는 1351/1351px이며 390px은 390/390px·로그 364/364px로 가로 넘침이 없었다. 화면 캡처로 좁은 화면의 상태·삽입 문법 줄바꿈과 주변 버튼을 확인했고 최종 탭의 콘솔 오류/경고는 0개였다. CSS/JS 주소는 기존 `?v=lighting`을 유지한다. 이번 후속 변경은 정적 파일을 바꾸지 않았으므로 node 검사·collectstatic은 반복하지 않았다. 실제 OS 한글 IME와 모든 날씨/달 조합의 브라우저 전수 검사는 미실행이다. 검증 후 서버와 임시 탭을 종료하고 DB는 보존했다.

후속 순수 테스트는 65개, 통합 테스트는 187개로 총 252개다. 최종 실행 코드의 전체 로컬 검증에서 순수는 모두 통과하고 통합은 새 시설 알림보다 수리 결과가 먼저 올 것으로 가정한 기존 임무 테스트 한 건만 실패했다. 해당 테스트를 두 메시지와 부품 3개/XP 50를 확인하도록 고친 뒤 재검증이 통과했다. 이후 수정은 테스트 기대값과 문서뿐이므로 동일 실행 코드의 전체 로컬 검사는 반복하지 않았다. 최신 HEAD의 전체 CI 결과는 PR Validation에서 구분해 확인한다.

별도 DB에서 시각/날씨를 고정한다. 기존 플레이 DB를 초기화하지 않는다.

1. 신규 캐릭터로 poor 환경에서 부두의 필수 NPC와 이동 출구가 보이는지 확인한다. wreck으로 이동해 conspicuous 비상장비함을 조사하여 손전등 ×1, 건전지 ×2를 받고 재조사는 추가 지급하지 않는지 확인한다.
2. 전원 없는 `손전등 켜`는 오류다. `탐사용손전등에 건전지 넣어`와 alias `손전등에 건전지 넣어`는 건전지 하나를 소비하고 30분 charge를 만든다. `손전등 확인`, `손전등 켜`, `손전등 꺼`와 가방 버튼을 비교한다. 잔량 중 재삽입 실패 시 새 전원은 남아야 한다.
3. poor에서 normal Enemy를 local/SURROUNDINGS/정확한 이름의 보기·공격으로 식별할 수 없어야 한다. 켠 뒤 local clear, distance=1 reduced가 되어 normal 적을 식별한다. distant_visible=False나 view:false 대상은 켜도 숨긴다. poor 방향 정찰은 방 이름·환경만 제공하고 일반 적 이름/수량은 숨긴다.
4. reduced에서 normal 시체는 보이지만 내부 작은 아이템/회수 안내는 숨기고 정확한 이름의 회수도 거절한다. 광원으로 clear가 되면 기존 단일/ALL·파티 배정·보호 규칙에 따라 회수한다. 이미 전투 중이면 손전등을 꺼도 상대와 타이머는 유지된다.
5. 별도 테스트 timestamp로 10분 사용/10분 꺼짐/20분 사용 후 소진을 확인한다. 마지막 광원 이전은 off와 내부 전원 폐기 안내, 여분만 이전하면 상태 유지다. 로그아웃·재접속에서 off/잔량 보존, 정상 서버 종료 후 공용 시설/개인 광원 저장을 확인한다.
6. A만 발전기를 수리한 뒤 A의 quest flag와 공용 outpost_power가 켜지고 B의 개인 quest는 그대로인지 확인한다. A/B가 보는 관리동/발전실 밝기는 같아야 한다. 기존 개인 복구 완료 캐릭터는 새 공용 전력을 추가 보상·부품 소비 없이 가동할 수 있어야 한다. bootstrap 반복과 재시작도 shared state를 보존한다.
7. 지원동 1층 보급관에게 손전등 30/건전지 6크레딧 구매와 JungleCache의 기존 붕대 ×2 + 건전지 ×2 보급을 확인한다. compatible 60분 전원 fixture를 추가하여 같은 명령 parser가 capacity를 읽는지 자동 테스트로 검증한다.
8. collectstatic 후 1366px/390px에서 `?v=lighting` 자산, 환경과 현재 시야 헤더, 가방의 켜기/끄기/확인 및 전원별 삽입 버튼, SURROUNDINGS의 숨김/복원을 확인한다. 콘솔 오류/경고와 문서/패널의 가로 넘침을 기록한다. 실제 OS IME는 자동 문자열 입력과 구분한다.

**광원 브라우저 기록 (2026-09-28):** 별도 SQLite 검증 DB의 신규 캐릭터로 밤·폭우의 poor 시야에서 부두 필수 시설과 이동 출구, 수송차 비상장비함을 확인했다. 첫 조사로 손전등 ×1/건전지 ×2를 받았고 전원 없는 켜기는 실패했다. 가방 삽입 버튼은 `탐사용손전등에 건전지 넣어`를 전송해 하나를 소비했으며, 켜면 공용 환경은 어두움/나쁨을 유지하고 현재 시야만 좋음으로 바뀌었다. local 일반 적·바닥 전리품이 다시 표시되고, 방향 정찰에서 normal 적이 보이되 selector/HP는 노출되지 않았다.

검증 DB의 잔량 2초 fixture로 실제 sweep 소진과 자동 off/전원 없음/대상 재숨김을 확인했다. 부두에서 6크레딧에 건전지를 재구매해 같은 명령으로 삽입할 수 있었고, 접속 종료·재접속 및 정상 서버 종료 후 off/남은 잔량이 유지됐다. 두 접속자가 있는 발전실에서 A만 수리하자 두 헤더 모두 어스름/보통에서 밝음/좋음으로 갱신됐다. 종료 후 저장 상태도 A generator_fixed=True, B=False, shared outpost_power=True였다. 발전기 검증은 별도 DB에서 개인 선행 조건·부품을 준비한 fixture를 사용했다.

1366px 문서 clientWidth/scrollWidth는 1351/1351px, 390px 문서는 375/375px·로그 339/339px·가방 317/317px로 가로 넘침이 없었다. 환경/현재 시야 헤더, 광원 버튼과 줄바꿈을 화면 캡처로 확인했다. CSS/JS 주소는 모두 `?v=lighting`이었고 확인한 두 탭의 콘솔 오류/경고는 0개였다. 검증 서버와 임시 브라우저 탭은 종료했다. 이전 자산을 미리 캐시한 조건, 실제 OS 한글 IME와 모든 기상/달 조합의 수동 전수 검사는 미실행이며 계산·권한·영속 경계는 자동 테스트로 검증한다.

**광원 자동 검증 (2026-09-28):** 최종 실행 코드에서 `scripts/dev.py check`와 `scripts/dev.py test`가 통과했다. 순수 테스트 61개·Evennia 통합 177개, 총 238개이며 실패는 0개다. metadata 호환 전원 30/60분의 동일 parser, 실패 시 inventory/charge rollback, 시간 투영·소진·로그아웃, v5→v6 보존, 개인/공용 전력 분리와 기존 복구 완료 캐릭터, 읽기 전용 관찰·잠긴 목적지 미조회·공통 지각·기존 전투 추적과 loot 권한 회귀를 포함한다. JavaScript 문법 검사와 `git diff --check`가 통과했고 game 및 별도 검증 서버에서 최신 정적 파일을 수집했다. 이후 수정은 검증 기록·예시 문서뿐이다.

<a id="본부-5단계-단일-화폐회수-자원-정산-확인"></a>

## 본부 5단계: 단일 화폐·회수 자원 정산 확인 (historical 절차)

아래 절차·검증 결과는 해당 단계 당시의 기록이다. 현재 명령·가격·native 저장 및 smoke 정책은 위 Phase 7A 기준선과 현재 플레이 절차를 따른다.

별도 검증 DB의 일반 탐사자에게 가방 scrap과 크레딧을 준비한다. 플레이 DB를 초기화하지 않는다.

1. 1층 중앙에서 `서` → `서` → `북`으로 자원 정산소에 들어간다. 실제 자원 정산관·환율 버튼·크레딧과 구분된 회수부품 resource 표시를 확인한다.
2. `환율`/`정산관 환율`로 1개 = 10크레딧을 확인한다. `회수부품 교환`은 1개, `회수부품 3개 교환`은 정확히 3개, `정산관에게 회수부품 모두 교환`은 가방 전량을 정산한다. 버튼도 같은 대상 명령을 전송해야 한다.
3. 0개/-1개/abc개/보유량 초과와 부품 없이 모두를 입력한다. Credits·inventory·storage가 바뀌지 않아야 한다. `강철마체테 교환`/`강화 조끼 교환`으로 장비가 지급되어서는 안 된다.
4. 보이는 정산관을 숨기거나 다른 Room으로 옮기면 기존 위치의 명령·Web·hint가 서비스를 제공하지 않아야 한다. 실제 다른 안전 Room에서는 객체를 따라 이용하고 unsafe/전투는 거절한다. 여러 정산관이면 bare 입력은 대상 지정을 요구하며 번호로 하나를 고른다. hidden NPC는 개수에 포함하지 않는다.
5. 가방 scrap 6개/0C에서 6개 정산해 60C를 받은 뒤 `남` → `동` → `동` → `승강기` → `3층` → `내리기` → `동` → `북`으로 무기점에 들어간다. 상점 버튼·Credit 가격만 표시되는 목록·`강철마체테 구매`(60C)를 확인한다.
6. 수송차의 정비용 회수부품 3개로 윤대장 임무 수락·정비 기록 조사·발전기 수리를 진행한다. 정비부품3개만 submit되고 일반 scrap은 보존되어야 한다. 일반 scrap의 전달·공용/개인 보관·loot는 유지하며 정비부품의 이전·정산·소각은 거절되어야 한다.
7. 데스크톱과 390px에서 자원 표시·정산 control의 줄바꿈과 가로 overflow, application console 오류를 확인한다. 자동 한글 문자열 입력과 실제 OS IME 검증을 구분한다.

전체 smoke에는 장비 직접 교환 전제가 없고 크레딧 구매와 4단계 의료 동선을 유지한다. 이번 정산 검증에 가입 rate limit의 610초 대기가 있는 전체 smoke를 추가하지 않는다. 실제 검증 결과는 아래에 시점별로 기록한다.

### 5단계 실제 검증 기록 (2026-09-29)

- 기준 origin/main `d1f3e54bcd7172bd11aec1a10624d4084b03e8c5`, branch `codex/hq-resource-settlement`의 최종 실행 코드·테스트에서 `scripts/dev.py check` 통과. 전체 `scripts/dev.py test`: pure 88개/0.068초, integration 239개/86.866초, total 327개 통과·실패/skip 없음, 통합 runner 95.978초(`work/settlement-final-full.log`).
- 관련 `scripts/dev.py test tests.test_text tests.test_settlement --parallel 2`: 20개/15.119초, runner 23.778초 통과. 정산 전용 `tests.test_settlement --parallel 2 --reverse`: 8개/10.815초, runner 19.337초 통과. 역순 검사는 최종 NPC 상세 보기 semantic 조정 전이며 정산 규칙은 같고 후속 관련·전체 검사가 상세 보기를 포함한다.
- 자동 테스트는 지원 문법·잘못된 resource/수량·직접 장비 교환 거절·실패 시 전체 profile 보존·hidden NPC/다중 대상·actual safe/unsafe/combat·server actions/resource push·bootstrap DB ID/alias/전체 상태 보존·6 scrap→60C→강철마체테 구매를 검증했다. 정산하지 않은 부품 3개로 실제 발전기 수리 명령이 성공하고 기존 quest가 진행된다. 부품 전달·공용/개인 보관·바닥 loot 회수와 전체 combat/loot/의료/훈련/승강기 회귀도 통과했다.
- `node --check game/web/static/webclient/js/primal.js` 및 diff 검사 통과. 최종 정적 파일을 game과 별도 검증 서버에 수집했다. 별도 SQLite 일반 계정의 웹에서 1층 중앙 서·서·북→정산소, NPC·환율 버튼·화폐/자원 표시를 확인했다. 직접 1개 정산으로 7→6/+10C, 모두 버튼이 보내는 `자원 정산관에게 회수부품 모두 교환`으로 6→0/+60C를 확인했다. 부품이 없으면 모두 버튼이 사라지고 환율은 남는다.
- 정산소 남·동·동·북·서→부두에서 보급소 버튼이 남고 Credit-only SHOP 14개 기존 가격·교환 가격/usage 제거를 확인했다. `강철마체테 구매`로 60C 차감·잔액 10C·장비 +1이 표시됐다. 데스크톱 문서 폭 1234/1234px와 390px 화면의 375/375px로 overflow가 없으며 긴 정산 버튼과 자원 행의 줄바꿈을 확인했다. 캡처는 `work/settlement-desktop.png`, `work/settlement-390.png`, `work/settlement-390-resource.png`, `work/settlement-result.png`, `work/settlement-purchase.png`다.
- 앱 코드 console 오류는 발견하지 않았고 Chrome 비동기 listener의 채널 종료 메시지 2건은 관찰했다. viewport를 원복하고 검증 서버·임시 탭을 종료했다. 플레이 DB는 읽거나 변경하지 않았다. 실제 OS IME, 서버 restart/reconnect와 운영 DB 적용은 미실행이다.
- 전체 smoke 미실행 — 현재 스크립트에 direct gear exchange/정산 전제가 없어 변경하지 않았다. 일반 가입 rate limit의 610초 대기와 반복 실제 전투 대신 이번 정산 Flow는 관련 자동 및 별도 DB 웹 검증으로 확인했다. production rate limit은 유지했다.

- 구현 HEAD `7196e58470717417319523fd9b56387731ebb83b`의 [PR #18 Game checks](https://github.com/wonmin82/primal-zone/actions/runs/36505944424)는 success다. 원격 check 통과, pure 88개(0.023초)·integration 239개(58.178초), total 327개·runner 61.265초를 실제 로그로 확인했다. PR은 OPEN이며 병합하지 않는다. 이 PR/CI 기록은 문서 전용 후속 커밋이며 이후 최종 HEAD의 CI는 따로 확인해 PR Validation에 기록한다.

<a id="본부-6단계-npc-기반-상점-확인"></a>

## 본부 6단계: NPC 기반 상점 확인 (historical 절차)

아래 절차·검증 결과는 해당 단계 당시의 기록이다. 현재 명령·가격·native 저장 및 smoke 정책은 위 Phase 7A 기준선과 현재 플레이 절차를 따른다.

1. 1층 중앙에서 `동` → `북`으로 보급품 상점에 들어간다. `보급관 봐`·`보급관에게 보급 말`·`보급관 목록`과 `붕대 사`/`보급관에게 붕대 사`를 비교한다. 보급품 5종만 표시되어야 한다.
2. `남` → `서` → `승강기` → `3층` → `내리기` → `동` → `북`으로 무기점에 들어간다. 무기상 메뉴에 무기 5종만 보이며 `강철마체테 구매`는 60C를 소비하고 1개를 지급해야 한다.
3. 무기점에서 `남` → `서` → `서` → `북`으로 방어구점에 들어간다. 방어구상 상점에는 방어구 4종만 표시하며 `방어구상에게 강화조끼 구매`는 65C를 소비해야 한다.
4. 실제 NPC를 다른 safe Room으로 옮기면 서비스가 따라가고 원래 시설에서는 사라지는지 확인한다. unsafe·전투·크레딧 부족·다른 catalog·구매 수량 모두 실패 시 profile 불변이어야 한다.
5. 같은 물품을 파는 두 상인을 두면 bare 구매/메뉴는 지정 요구, 이름·번호는 하나만 선택해야 한다. 다른 catalog 상인이 함께 있어도 상품 판매자가 하나면 자동 선택한다. hidden NPC는 후보·명령·hint·Web에 포함하지 않는다.
6. 부두에서는 상점/구매와 보급소 버튼이 없어야 한다. 윤대장·출구는 유지한다. 정산소 환율/모두 정산, 의무실 치료/휴식, 보관함 보기, 훈련실 기존 TRAINING panel도 확인한다.
7. scrap 6개/0C를 정산해 60C를 만든 뒤 승강기 3층 무기점에서 강철마체테를 산다. scrap 0·Credits 0·blade +1이어야 한다. 정산하지 않은 부품 3개로 발전기 수리도 여전히 가능해야 한다.
8. 데스크톱·390px에서 판매자 구매 버튼과 가격 목록에 가로 넘침이 없는지, 버튼/직접 명령 결과가 같은지, application console error가 없는지 확인한다.

`scripts/smoke.py`의 구매 경로는 옥상 귀환→승강기 3층→동·북 무기점이다. 구매·무장 후 남·서→승강기 1층→북·서 부두→북 초지→북 오솔길→동 관리동으로 복귀한다. 가입 rate limit·610초 대기·전투 흐름은 그대로다.

### 6단계 실제 검증 기록 (2026-09-29)

- 기준 main은 `d7141fbfd12572a19e744b36fd978fd8150c135e`이고 branch는 `codex/hq-npc-shops`다. PR #18 MERGED와 main Game checks success를 직접 확인했다. 최종 재fetch에서도 기준 main이 같아 rebase로 기존 이력을 재작성하지 않았다.
- `scripts/dev.py check`: 통과. 최종 `scripts/dev.py test`: pure 91개(0.127초)·integration 248개(82.570초), total 339개 통과, 실패/skip 없음. 통합 runner는 91.606초이며 실제 로그는 `work/shops-final-full-success.log`다. 메모리 SQLite·빠른 hash·기존 병렬 WorldCommandTest 인프라를 유지한다.
- 개발 중 관련 94개 검사는 옛 부두 구매 fixture와 누락된 rooms fixture 2곳에서 실패했다. 수정 후 실패 2개와 새 상점 suite를 역순·병렬로 재검증해 11개(15.312초, runner 26.203초) 통과했다. 첫 전체에서 옛 JS query 기대값 1개가 실패해 해당 1개부터 통과시킨 뒤 위 최종 전체를 실행했다. assertion 삭제/완화와 가격 변경은 없었다.
- `node --check game/web/static/webclient/js/primal.js`, `python -m py_compile scripts/smoke.py`, `git diff --check`: 통과. 최종 정적 파일을 game과 별도 검증 서버에서 수집했다. 이후 실행 코드·테스트 변경은 없다.
- 별도 SQLite DB의 일반 계정으로 실제 동선과 세 NPC·자기 catalog 메뉴를 확인했다. 보급관 붕대 버튼과 직접 명령은 각각 8C 차감/1개 지급, 무기상 강철마체테 버튼은 60C, 방어구상 강화조끼 버튼은 65C였다. 정산소의 환율/모두 버튼으로 scrap 6→0/+60C 후 다시 승강기 3층 무기점에서 구매해 60C 차감/장비 추가를 확인했다.
- 부두에는 윤대장만 남으며 상점 버튼이 없고 `상점`/`붕대 구매`는 상인 없음으로 실패했다. 정산 버튼·의무관 치료/침대 휴식 버튼·보관상자/개인 보관함 보기 버튼을 확인했다. 훈련실에서는 기존 TRAINING 학습/배분/재훈련이 활성화되고 SURROUNDINGS에는 대화만 표시했다. 의료/훈련 서비스를 이번 브라우저 검증에서 다시 실행하지는 않았으며 동작 회귀는 자동 테스트로 확인했다.
- 데스크톱의 document client/scroll 폭은 1234/1234px, 390px viewport에서는 375/375px였다. catalog와 구매 버튼에 가로 넘침 없이 줄바꿈이 적용됐다. 앱 JavaScript stack 오류는 관찰하지 않았고 Chrome의 비동기 listener 채널 종료 메시지 2건은 별도로 기록했다. 검증 탭·서버는 종료하고 viewport를 원복했으며 플레이 DB는 읽거나 변경하지 않았다.
- 전체 smoke 미실행 — 일반 가입 rate limit의 610초 대기와 실제 반복 전투 때문에 변경된 무기점 구매/탐사 복귀 경로를 integration·별도 DB 브라우저·syntax 검사로 검증했다. production rate limit은 변경하지 않았다. 실제 OS IME, 이번 변경의 전체 서버 restart/reconnect, 운영 DB 적용과 전체 멀티플레이 수동 검증도 미실행이다. 기존 자동 회귀는 위 전체 suite에 포함되며 7단계 closeout은 별도 요청이다.
- 구현 HEAD `117bc17beaf1c73417ecd150b2145997f2a551ef`의 [PR #19 Game checks](https://github.com/wonmin82/primal-zone/actions/runs/36518994902)는 success다. 원격 check와 pure 91개(0.045초)·integration 248개(99.501초), total 339개·runner 105.321초를 실제 로그로 확인했다. 이 PR/CI 기록은 문서 전용 후속 커밋에 포함하며 이후 최종 HEAD CI는 별도로 확인해 PR Validation에 반영한다. PR은 OPEN이며 병합하지 않는다.

## P0 live smoke 실제 검증 기록 (2026-09-29)

기준 main `e4977132206e9edc285a35773758ef989d4fb6dd`(PR #19 MERGED·main CI success), 브랜치 `codex/smoke-p0-isolation`에서 확인했다. 본부 7단계 closeout은 수행하지 않았다.

| 실제 명령 | 결과 |
| --- | --- |
| `scripts/dev.py check` | 통과 |
| `scripts/dev.py test` | pure 99개/2.030초, integration 250개/81.877초, total 349개, runner 91.526초, 실패/skip 없음 |
| `scripts/dev.py smoke` 연속 #1 | 43.486초, auth/party/combat/corpse/lifecycle/protection/respawn/shop/persistence/cleanup 통과 |
| `scripts/dev.py smoke` 즉시 연속 #2 | 43.960초, 새 DB/계정/포트로 같은 단계 통과 |
| `scripts/dev.py smoke-full` | 168.024초, production 타이머 실제 실행 통과 |
| `git diff --check` | 통과 |

Full의 actual first combat round는 2.804초, 시체→ground 29.924초, 같은 적 재생성 44.879초, 전리품 보호 만료 121.373초다. 전리품 보호는 시체 decay 시각부터 다시 세지 않는다. Quick는 같은 actual scheduler를 짧은 settings로 실행했으며 Full에 그 값이 유입되지 않았다. 전체 시간은 새 DB migration/world/fixture/static/server 준비와 인증·시나리오·프로세스 종료·디렉터리 정리를 포함한다. 근거: Git 제외 `work/smoke-final-tests.log`, `work/smoke-final-quick-1.log`, `work/smoke-final-quick-2.log`, `work/smoke-final-full.log`.

세 최종 live 실행 전후 일반 플레이 SQLite `game/server/evennia.db3`의 SHA256·mtime_ns·size가 모두 동일했다(733184 bytes). 각 실행의 성공 디렉터리와 own Portal/Server는 제거됐다. 개발 중 실패 실행은 별도 DB/로그를 보존하고 process를 종료한 뒤 새 환경에서 재실행했다. 자동 harness 검사도 주입된 실패 뒤 owned process 종료·다음 실행의 별도 디렉터리·잘못된 cleanup 경로 거절을 확인했다. 사용자 PostgreSQL에는 접속하지 않았다.

기존 339개 자동 검사를 삭제/완화하지 않았고 timing/settings/guard/CLI/failure cleanup을 위한 pure 8개와 integration 2개를 추가했다. 소스의 공개 register·610초 sleep·5회 사냥을 제거하고 production 30/45/120초 검증은 Full로 이동했다. README/architecture/AGENTS/인계에 현재 구조를 반영했으며 이전 4~6단계의 긴 smoke 미실행 기록은 해당 시점의 사실로 보존한다.

브라우저 DOM 자동화·실제 server restart E2E·OS IME·Windows CI·PostgreSQL CI·coverage·전체 boss/progression 검증과 공개 가입 610초 정책 검사는 이번 P0에서 미실행이다. JS/UI 변경이 없어 node 검사와 브라우저/정적 파일 수집을 추가하지 않았다(격리 서버 setup의 collectstatic은 수행). 일반 PR/main CI는 `test`와 Quick `smoke`만 실행하며 Full은 일반 CI에 포함하지 않는다. 최신 PR HEAD의 원격 결과는 PR Validation과 인계 원격 기록에 별도로 남긴다.

[PR #20](https://github.com/wonmin82/primal-zone/pull/20)의 CI 설정 수정 HEAD `d85d83ece5d300342c7b1a30d1fe98c5dab01220`에서 [test](https://github.com/wonmin82/primal-zone/actions/runs/36526697395/job/109271210799)와 [smoke](https://github.com/wonmin82/primal-zone/actions/runs/36526697395/job/109271210590)가 모두 success다. 실제 Ubuntu 결과는 check 통과, pure 99개/0.728초, integration 250개/95.112초, total 349개, runner 101.100초, Quick 전체 19.001초다. 최초 CI의 job 시작 전 startup_failure는 선택적 upload-artifact가 저장소 허용 목록에 없어서 발생했으며, 보안 설정을 유지하고 shell/Python 로그 tail 출력으로 해결했다. DB는 출력/업로드하지 않는다. 이 문서 기록 이후 최종 HEAD의 두 CI도 별도로 확인해 PR Validation에 남긴다. 실행 코드가 동일하므로 기록 갱신만을 위해 로컬 전체 검사를 반복하지 않았다.


## PR #34 review fixes — targeted validation (2026-10-06)

시작 HEAD `fbb44170828c56ec9fb2af595643d9eed5f31680`에서 귀속 이전·진행 자원·fixed reward 소급·bootstrap HP·Boss 메시지만 수정한다. 아래 실행끼리 겹치는 module 수는 합산하지 않는다. 가격/drop/공식 tuning과 실제 플레이 DB migration은 하지 않는다.

- 초기 `scripts/dev.py test tests.test_item_migration tests.test_phase6_runtime tests.test_credentials --parallel 2 --reverse`:39개/43.882초 중 inside fixture의 필수 socket 누락1건 오류. Canonical inside fixture에 socket을 지정해 보정했다.
- `game` cwd에서 `..\.venv\Scripts\python.exe -X utf8 -m unittest world.test_final_content world.test_rules`:43개/0.510초 성공.
- `game` cwd에서 `..\.venv\Scripts\python.exe -X utf8 -m unittest world.test_final_content world.test_rules world.test_item_definitions world.test_settlement`:53개 중 새 quest resource의 max_stack3을 반영하지 않은 이전 기본값 기대1건 실패. 해당 fixture 보정 후53개/0.658초 성공.
- `scripts/dev.py test tests.test_item_migration tests.test_phase6_runtime tests.test_credentials tests.test_regions tests.test_integration tests.test_settlement tests.test_text tests.test_item_interactions tests.test_incinerator --parallel 2 --reverse`:125개/112.836초 중2실패/1오류. 이전 scrap 기반 generator fixture·기존100칩 표시 기대·ItemEntity ValidationError 처리 누락을 보정했다. 나머지122개는 성공했다.
- 실패3건 및 확장한 owner-scope/fixed-reward/canonical-cache 회귀만 재실행: `scripts/dev.py test tests.test_phase6_runtime.Phase6RuntimeTests.test_final_report_messages_only_announce_actual_unique_grants tests.test_phase6_runtime.Phase6RuntimeTests.test_fresh_cache_repair_parts_cannot_be_lost_and_submit_leaves_scrap tests.test_integration.GameplayIntegrationTests.test_raw_commands_purchase_equip_and_quest tests.test_item_migration.ItemMigrationTests.test_repair_entitlement_fills_owner_tree_preserves_scrap_and_is_idempotent tests.test_item_migration.ItemMigrationTests.test_fixed_rewards_missing_and_inventory_existing_are_not_duplicated tests.test_integration.GameplayIntegrationTests.test_cache_reward_is_personal_and_once_only --parallel 2 --reverse`:6개/17.323초 성공. Production의 가격/HP/타이머 변경으로 fixture를 통과시키지 않았다.
- `scripts/dev.py check`:새 import 정렬3건 실패 후 정렬만 보정하여 성공. Final diff check와 이후 신규 소지품/메시지 회귀 결과는 아래에 별도로 기록한다.

직접 검증하는 경계는 unique personal/shared/give, 일반 shared transfer, repair part 모든 처분·상점·정산 거절 및 generator submit, owner inventory/personal/inside 수량 보충과 shared 제외, discoveries digest, 소급 중복 방지·source rollback/retry·sequence 불변, full/damaged/combat HP와 scaling, 실제 NPC first/repeat/reissue 메시지다. 변경된 UI asset은 없어 browser/node/정적 수집을 하지 않는다. Local full suite·smoke-full·전체 browser/multiplayer·OS IME·PostgreSQL contention·multi-server·full balance simulation은 미실행이다. 최신 HEAD 자동 CI의 pure/integration/Quick 결과는 PR Validation에 run/SHA로 기록한다.


- 최종 `scripts/dev.py test tests.test_phase6_runtime.Phase6RuntimeTests.test_existing_entitlements_do_not_repeat_cache_parts_or_report_credential tests.test_integration.GameplayIntegrationTests.test_cache_reward_is_personal_and_once_only tests.test_item_entities --parallel 2 --reverse`:28개/13.662초 성공. 이미 지급한 정비부품은 cache에서 추가하지 않고 기존 출입증도 final report에서 신규 지급으로 안내하지 않는다.
- 최종 `scripts/dev.py check` / `git diff --check`:성공. Full smoke helper는 보급상자에서 정비부품을 확보하도록 실제 진행 경로만 갱신했으며 smoke-full은 실행하지 않았다.
- 실제 플레이 DB SHA256 `B1318296F505B9B7522FCBDEDFF7642A06CF055E9DE72802198C70E6B8A7F700`,733184bytes, UTCmtime2026-09-22 12:29:13은 불변이다.


- Review-fix HEAD `1eddc1abf73de8e6109fb5784d8c97ae8701e760`의 Game checks37441493018:check/pure199개/0.783초/Quick27.102초 성공. 통합563개/196.702초에서 이전 발전기 scrap fixture4건 오류와 shortcut의 실제 recovery 경계 이동1건 실패가 있었다. 실패 이력을 보존한다.
- CI 보정은 `tests.test_combat`/`tests.test_lighting`의 generator 준비 자원·소모 기대를 정비부품으로 바꾸고, 실패한 shortcut confirmation fixture의 Explorer 시각만100으로 고정했다. Production HP/가격/drop/recovery/타이머 변경은 없다.
- `scripts/dev.py test tests.test_combat tests.test_lighting tests.test_command_shortcuts --parallel 2 --reverse`:56개/27.327초 성공(runner36.628초). 후속 check/diff 성공. 기존125/6/28/53개 결과와 합산하거나 반복 실행하지 않는다. 최신 보정 HEAD의 CI는 PR Validation에 별도 기록한다.


## PR #34 최종 cache 리뷰 validation (2026-10-06)

시작 HEAD `980d506064b1b58b98ccf6ccd11a3cd8b356a5fc`의 후속 좁은 수정이다. 기존 성공·실패 이력을 삭제하거나 이번 실행과 합산하지 않는다.

- `game` cwd에서 `..\.venv\Scripts\python.exe -X utf8 -m unittest world.test_rules world.test_final_content`:46개/0.515초 성공.
- 저장소 루트에서 `.\.venv\Scripts\python.exe scripts/dev.py test tests.test_item_migration tests.test_phase6_runtime tests.test_regions --parallel 2 --reverse`:53개/66.853초 성공(runner76.343초).
- `.\.venv\Scripts\python.exe scripts/dev.py check`:성공. `git diff --check`:성공.

Pure/native 경계에서 미수리 정비부품0/1/3개는 총3개로만 보충하고 수리 완료0/1개는 그대로 유지함을 검증했다. 실제 apply/verify/cutover fixture → Generator 수리 → SupplyCache 최초 조사를 연결해 부품 재생성 없음, 붕대2개·탐사인식표 지급, discovery 완료와 실제 메시지를 확인했다.

Version3 cache_claimed=true fixture의 dry-run은 tag1개 entitlement를 계획하고 profile/Entity/sequence/ledger를 변경하지 않았다. Apply/verify 성공과 재실행 tag/sequence/ledger 불변, 기존 tag UUID/sequence 보존, jungle_cache key 보존, cache_claimed=false 무지급, 완료 뒤 원본 cache_claimed 변경 시 digest 오류를 검증했다. 기존 source failure/sequence rollback/retry와 unique 이전·submit-only 정책·HP 보정·Boss 메시지 회귀도 위 module에 포함한다.

실제 플레이 DB SHA256 `B1318296F505B9B7522FCBDEDFF7642A06CF055E9DE72802198C70E6B8A7F700`,733184bytes, UTCmtime2026-09-22 12:29:13은 불변이다. 운영 migration·local full suite·smoke-full·browser matrix는 미실행이며 UI asset 변경은 없다. 경비카빈 ammo/gross44.6%와 Phase 7 공백은 유지하고 balance 수치를 변경하지 않았다. 최종 push의 정확한 HEAD/run/check/pure/integration/Quick 결과는 PR Validation에 기록한다.


- 최종 cache 수정 HEAD `7dbe10797b993926e6f37b60ae33e14304ec93fb`의 Game checks37445691423은 check/pure200개/1.167초/Quick30.060초 성공, 통합568개/301.186초에서 기존 `test_indirect_request_cannot_create_or_replace_pending`1건이 실패했다. 실제 recovery boundary를 약10ms 차이로 지나 profile 전체 무변경 비교가 달라졌다. Cache/migration 관련 회귀는 성공했으며 이 실패 이력을 보존한다.
- 해당 shortcut fixture에만 기존과 동일한 Explorer 관찰 시각100을 적용했다. Production recovery/타이머/가격/HP/drop은 변경하지 않았다. `.\.venv\Scripts\python.exe scripts/dev.py test tests.test_command_shortcuts --parallel 2 --reverse`:22개/14.637초 성공(runner23.629초). 후속 check/diff 성공. 동일한 production 코드의 위 pure46개·통합53개는 반복 실행하지 않았다.


## Phase 6 PR #34 문서 마감 검증 (2026-10-06)

- 구현 기준 HEAD `07eeec845128f450e4606c28f1c1239650d86c5b`의 [Game checks37446497165](https://github.com/wonmin82/primal-zone/actions/runs/37446497165):check 성공, pure200개/0.864초·integration568개/250.502초 성공. Quick smoke attempt1/2는 공동 전투 이후1초 corpse 전환 경계의 시체2칩 회수 timeout이었다. 실패 smoke만 재실행한 attempt3은28.145초 성공했고 test는 성공한 동일 HEAD 결과를 유지했다. 단축 timing 안정성은 Phase 7 공백으로 남긴다.
- 이번 문서 마감은 실행 코드·schema·의존성을 변경하지 않는다. 기존 로컬 pure46개/0.515초·migration/runtime/regions53개/66.853초·shortcut22개/14.637초 결과를 유지하고 게임 테스트·browser·local smoke를 재실행하지 않는다. 문서의 명령·링크·cache 정책·운영 절차를 대조하고 `git diff --check`를 확인한다.
- 실제 production/play DB migration은 미실행이다. 백업→서버 정지→dry-run→apply→verify→cutover→서버 시작 절차는 별도 maintenance 작업이며 PR 병합만으로 데이터 변환을 실행하지 않는다.
- 사용자 병합 승인에 따른 문서 마감 최신 HEAD와 병합 main의 CI는 각각 PR Validation과 최종 보고에 별도 run/SHA로 기록한다. 과거 성공 결과를 새 HEAD 검사로 대신하지 않는다. 이전 실패·재실행 이력과 Phase 7 미검증 항목은 유지한다.

## Issue #46 명령·정보·유료 회복 최소 검증 (2026-10-10)

이 절과 아래 두 CI 보완 절은 최초 구현 당시의 실행 이력이다. 로컬 전체 CI를 수행하지 않았던 사실을 보존하며, 현재 Push/PR 업데이트 조건은 [리뷰 후 검증 정책](#issue-46-pr-51-리뷰-후-검증-정책-2026-10-10)을 따른다.

- 기준: 최신 main `f7a9a30b3d25cd3928f8e9e3b213e7f7da670b49`에서 시작한 `feat/46-command-overhaul`. 46-A `cefb03c`, 46-B `fc5ba00` 이후 46-C 미커밋 변경을 포함한 격리 fixture 검사다. 기존 플레이 DB를 초기화하거나 변경하지 않았다.
- 실행: `.venv/Scripts/python.exe scripts/dev.py test tests.test_command_overhaul.CommandOverhaulSmoke.test_phase_a --parallel 1`, 같은 경로의 `test_phase_b`, `test_phase_c`: 각 1개 성공. 최종 `.venv/Scripts/python.exe scripts/dev.py test tests.test_command_overhaul --parallel 1`: 대표 3개 성공. 이후 원본 보존 보완에 직접 영향을 받는 C 1개 재검사도 성공했다.
- A: 실제 CmdSet을 통해 새 명령·대표 별칭·상점 거래·수직 방향·시체 번호/보호 권한·개인 정의·도움말을 확인했다. `쏴`의 shooting 예약에서 HP·탄약·다음 공격 시각이 즉시 바뀌지 않음을 확인했다. 전역 고정/인자형 도움말은 정식 페이지로 연결된다.
- B: 소지/장착 무기·동명 번호·실제 탄창 잔탄·손전등·붕대 조회와 `정보 도움`을 확인했다. 조회 전후 저장 프로필과 ItemEntity 상태가 동일했다.
- C: 전량·부분 HP, 공식의 레벨 10/50/99/100 사례, 부족 잔액·잘못된 수량·저장 예외의 rollback, SP 불변, 동일 Stable ID 침대의 회복실 이전과 반복 bootstrap, 무료 HP/SP 휴식을 확인했다. v7/v11→v12의 응급처치/의료/사격 구분, 불명확한 정의의 원본 보존과 버전별 멱등성을 확인했다.
- 문서: GitHub GFM Markdown API로 변경 문서의 제목·표·코드 블록을 렌더링하고 저장소 Markdown 상대경로·앵커 및 기존 README 참조를 검사했다. 상세 결과는 작업 scratch의 보고서와 PR Validation에 기록하며, 명령·가격·배치 설명은 구현과 대조했다. 과거 버전의 진료/침대/어휘 기록은 과거 정책으로 표시하고 보존했다.
- 미실행: 로컬 전체 회귀, 실 서버 Quick/Full smoke, 다중 세션 경합, 재시작 장기 검증, 실제 브라우저·한글 IME·시각/출력 전수 검사. 사용자 지정 범위에 따라 #50에서 검증한다. 자동 GitHub CI는 로컬 최소 Smoke와 구분해 최신 PR HEAD 결과를 PR에 기록한다.

### Issue #46 첫 자동 CI의 기존 입력 보정

- `3c28205`의 [Game checks 38041514739](https://github.com/wonmin82/primal-zone/actions/runs/38041514739): 코드 검사는 성공했으나 pure 215개 중 구 소지품 제목·8방향 개수·v7→현재 어휘 기대 3건과 smoke 구매 mock 1건이 실패했다. 자동 Quick smoke는 제거된 `사냥` 입력으로 전투 시작을 기다리다 timeout이었다. 이 결과를 성공으로 덮어쓰지 않는다.
- 해당 fixture의 현재 기대값과 구매 mock·Quick 입력을 새 명령으로 맞췄다. 같은 입력 대조에서 남은 현재 거래/회복 fixture도 새 별칭·회복실 배치로 정리했다. 구 역사적 변환 함수만 확인하는 테스트의 당시 입력은 유지했다.
- 실패한 `world.test_economy.EconomyRulesTests.test_wallet_display_with_and_without_inventory`, `world.test_vocabulary.VocabularyTests.test_global_shortcuts_follow_direction_ssot_and_canonical_inventory`, `world.test_vocabulary.VocabularyTests.test_v7_hil_name_collision_preserves_data_and_exact_references`, `world.test_smoke.SmokeRestartTests.test_full_boss_purchase_accepts_boots_previously_obtained_by_drop`만 `scripts/dev.py test ... --parallel 1`로 실행해 4개 성공했다. 전체 로컬 회귀는 실행하지 않았다.
- 새 방어구 도움말을 무기 해제가 잘못 상속하지 않도록 분리하고, 삭제된 보기 입력을 안내하던 정산 오류를 수정했다. 이후 자동 CI는 새 PR HEAD에서 별도 확인한다.
- 무기 해제 도움말 분리를 포함한 `tests.test_command_overhaul.CommandOverhaulSmoke.test_phase_a --parallel 1`: 대표 Smoke 1개 성공. `ruff check game scripts`, `git diff --check` 성공.

### Issue #46 의료 대상·엔진 도움 호환 보완

- `850de16`의 [Game checks 38041875963](https://github.com/wonmin82/primal-zone/actions/runs/38041875963): 자동 Quick smoke 성공, pure 215개 성공, integration 668개에서 17개 기대 비교 실패. 현재 제목·profile v12·별칭 정렬/실제 명령 우선순위의 구 기대값 외에 수량 없는 `의무관에게 회복`과 엔진 페이지 도움 경로가 포함됐다.
- 수량 없는 의료 대상/조사는 전량 HP 회복으로 처리하고 의무관 상세의 행동 토큰을 유지했다. `도움`·영문 help와 분리한 `@help`만 엔진 완료 계약의 호환 예외로 등록했다. 추가 페이지 입력을 받는 간접 실행 거절은 기존 guard를 유지한다. 본부 관찰 예시와 현재/과거 의료 안내를 구분하고 일반 시설 상태 오류 문구를 복원했다.
- 해당 변경의 A/C 대표 Smoke만 `.venv/Scripts/python.exe scripts/dev.py test tests.test_command_overhaul.CommandOverhaulSmoke.test_phase_a tests.test_command_overhaul.CommandOverhaulSmoke.test_phase_c --parallel 1`로 실행해 2개 성공했다. `사` 직접 실행, 엔진 페이지 간접 실행 거절, `의사에게 회복` 전량/비용도 포함한다. B 조회·거래 가격·전투 주기·schema·CI 설정은 이 보완에서 바꾸지 않았다.
- 로컬 전체 회귀는 여전히 미실행이며 이후 자동 CI는 새 HEAD에 대해 PR Validation에 기록한다. 앞선 CI 실패·수정 근거와 #50의 경합·장기·브라우저 검증 공백은 유지한다.

## Issue #46 PR #51 리뷰 후 검증 정책 (2026-10-10)

최신 Issue #46과 PR #51 리뷰 요청에 따라 사전 검증 정책을 갱신했다. 개발 중에는 변경 범위의 경량 검사를 수행하고 로컬 단계별 커밋을 허용한다. 원격 Push 또는 PR 업데이트 전에는 **실제 Push할 커밋 HEAD에서 GitHub CI와 동등한 전체 로컬 검사 성공**이 필수다. 기존 구현 당시의 미실행 기록과 자동 CI 실패 이력은 위 절에 그대로 보존한다.

현행 `.github/workflows/tests.yml`에는 추가 테스트 환경 변수가 없으며 `test`·`smoke` 두 작업의 로컬 필수 명령은 다음과 같다. 저장소 루트에서 실행하며, 테스트와 Quick smoke는 기존 격리 SQLite/fixture를 사용하고 플레이 DB를 초기화하지 않는다.

```powershell
uv sync --locked --python 3.13
uv run python scripts/dev.py check
uv run python scripts/dev.py test --parallel 2
uv run python scripts/dev.py smoke
```

- 실패·미실행 상태에서는 Push하지 않는다. 실패 수정이나 검사 이후 코드 변경이 있으면 새 커밋 HEAD에서 전체 검사를 다시 수행한다. 커밋마다 개발 중 전체 회귀를 반복하라는 정책은 아니다.
- 환경(OS·Python·uv), 실제 명령·종료 코드·성공/실패·테스트 수와 검증한 전체 SHA를 [PR #51 Validation](https://github.com/wonmin82/primal-zone/pull/51)에 기록한다. 로컬 커밋 이후에 전체 CI를 실행하므로 이 문서에서 실행 전 결과나 자기 커밋 SHA를 미리 확정하지 않는다.
- Push 후 동일 HEAD의 GitHub Actions `test`·`smoke` Run URL과 최종 결과를 별도로 확인한다. 원격 CI 실패를 수정한 경우도 로컬 전체 CI를 먼저 통과해야 다음 Push를 할 수 있다. PR 설명만 갱신하고 코드가 같으면 동일 검증 SHA를 사용한다.
- 이번 리뷰의 경량 검사는 `tests.test_command_overhaul`을 사용한다. 46-B에 탄약 세 종류의 개당/묶음 단위, 일반 상품·가격 미정·별도 매입가·비탄약 묶음·읽기 전후 불변, 실제 구매/판매·가치/얼마·잔탄 탄창 평가를 추가했다. 경량 결과와 커밋 후 전체 CI 결과는 구분해 PR에 기록한다.
- #50의 별도 범위는 여러 Issue 통합 시나리오, 실제 브라우저·한글 IME, 복수 플레이어/세션 경합, 도움말/UI 종단 간 검사와 최종 통합 회귀다. 이 범위로 #46 자체의 Push 전 로컬 CI를 연기하지 않는다. Full production timing·장기 재시작 검증 역시 이번 Quick 성공으로 대체하지 않는다.

### 리뷰 수정의 커밋 전 경량 결과

- 기준은 `c0789ac4acb1b119eabb2373f0cbf92420c3030a` 이후 가격 출력·도움말·테스트·검증 정책의 미커밋 수정이다. Windows 10 build 19045, Python 3.13.15, uv 0.12.13에서 `uv run python scripts/dev.py test tests.test_command_overhaul --parallel 1`: 5개/42.051초 성공, runner 58.544초, 종료 코드 0. 기존 A/B/C와 새 가격/거래 검사를 포함하며 이후 문서만 보완했다.
- `uv run python scripts/dev.py check`: 성공, 종료 코드 0. GitHub GFM 렌더링과 저장소 Markdown 상대경로/앵커 검사를 성공시켰다. 새 안내의 잘못된 프로필 문서 앵커 1건은 수정 후 재검사해 오류 0을 확인했다. `git diff --check`: 성공.
- 이 경량 결과는 Push 허용 근거가 아니다. 다음 로컬 커밋의 정확한 SHA에서 위 전체 CI 네 명령을 수행하고, 확인된 결과만 PR Validation에 추가한다. 전체 로컬 검사·원격 CI·미검증 #50 범위를 구분한다.


### PR #57 P2-04 소유 자식 수명 보완

- 이전 리뷰 HEAD `9651918018517527cdfa96fb694ab09bc66f298e`에서 Windows 격리 Python 부모가 먼저 종료 코드 2로 끝나고 자식이 STILL_ACTIVE인 실제 OS 조건을 만들었다. 기존 stop_browser는 종료된 부모를 보고 반환해 자식이 남았다. 재현 Fixture는 자신의 보유 process HANDLE로 직접 정리했다. 실제 정상 CI에서 잔류했다거나 운영 빈도를 확인한 것으로 표현하지 않는다.
- 개발 중 Windows 회귀 최초 실행은 21개 중 부모 종료/자식 관측 1 FAIL·강제 자식 관측 1 ERROR(15.185초), 직접 부모 Fixture 변경 후에도 1 FAIL·1 ERROR(14.806초)였다. 가상환경 Python 런처가 종료하는 PID와 실제 Python 수명을 혼동했으며 보호 프로세스도 런처를 통과했다. 표준 라이브러리 보호 프로세스를 sys._base_executable로 직접 실행해 이 관측·수명 경계를 해결했다. 핵심 자식 생존/종료 assertion을 삭제하거나 약화하지 않았다.
- 소유권 등록 완료를 자식 생성 전에 확인하고, Windows Job의 마지막 핸들을 실행기만 보유하도록 보강했다. Job 등록 실패 시 자식 생성 없음, 최후 핸들 닫힘의 실제 자식 종료, PID 재사용을 피하는 POSIX 보호 그룹의 정체성 오류를 검사한다. 단순 부모 poll()·이름·전역 taskkill/pkill에 의존하지 않는다.
- Python Runner는 총 23개 중 Windows 해당 22개 PASS·POSIX 전용 1개 N/A, 최종 검사 5.870초. 신규 메서드는 11개이며 Windows 해당 10개를 실제 실행했다. Linux의 Windows 전용 1개 N/A 및 POSIX 실제 실행 결과는 원격 CI에서 별도 확인한다. macOS는 NOT RUN이다. 기존 Node 계약 26개 PASS/0.242초·코드 검사/diff 검사 PASS, JavaScript 실행 코드 변경이 없어 새 node --check는 반복하지 않았다.
- 개발 중 실제 Chromium 최초 9개 PASS/전체119.953초, 추가 안정화 3회 각 9개 PASS(전체104.454/104.646/108.420초, E2E63.224/63.723/64.133초)를 확인했다. 이 실행 중 보호 경계를 최종 보강한 이력이 있어 최종 안정성 증거와 구분한다. P2-01~03의 비수집·Puppet/인증 정리와 새 browser_processes_stopped 및 기존 processes_stopped, 플레이 DB 불변은 모두 true였다.
- 최종 코드의 연속 3회·실제 Push HEAD Quick·PR 및 Merge Commit CI는 아래 최종 실행 결과와 PR/Issue 기록에서 확정한다. 병합 후 코드/문서만을 위해 main 직접 커밋하지 않는다. 50-B~F/전체 RELEASE 및 장기 타이밍 검증은 이번 완료에 포함하지 않는다.

- 추가 POSIX 소스 감사에서 Playwright 1.64.0의 `detached: process.platform !== "win32"`를 확인했다. 따라서 초기 Node 그룹 종료 설계를 Linux subreaper/pidfd 기반으로 보강하고 실제 자식 Fixture도 별도 새 세션으로 만들어 잔류를 검사한다. 기존 정상 Windows 수명 경계는 유지하며 Ubuntu CI가 Linux 분기와 detached 잔류의 필수 검증을 수행한다. 초기 그룹 설계만으로 Linux Chromium 정리가 보장됐다고 기록하지 않는다. 등록 오류 분기 변경 중 Job 핸들 close 회귀 1 FAIL을 확인해 실제 오류 경로의 close를 복원했고 23개 Runner 재검사에 성공했다.

#### P2-04 최종 로컬 브라우저 결과

| 최종 Windows 반복 | 실제 E2E | 서버·브라우저 정리 포함 | 결과 |
| --- | --- | --- | --- |
| 1 / run-cgrozeie | 9개 / 63.419초 | 106.729초 | PASS |
| 2 / run-h_8pirtg | 9개 / 64.531초 | 108.734초 | PASS |
| 3 / run-m3fyai8u | 9개 / 61.993초 | 106.195초 | PASS |

세 실행의 모든 정리/격리 메타데이터와 Puppet 해제는 true였다. 이후 Linux 전용 detached 입양 분기를 추가했고 Windows 정상 경로는 동일하다. 최종 Runner 23개 중 Windows 22개 PASS·POSIX 1개 N/A(5.462초), 기존 Harness 통합 18개 PASS(10.166초)다. 정확한 커밋 후 Quick/원격 및 병합 검증은 PR/Issue에서 확정한다.


#### P2-04 최초 Ubuntu CI 실패 및 수정

[Run 38187028065](https://github.com/wonmin82/primal-zone/actions/runs/38187028065), Source `7fe7df23e8e67b02701562a2177b5a5ab66e029e`: browser-e2e의 Runner는 23개 중 실행 시작 실패/정리 재호출의 BrokenPipeError 2건으로 FAIL(1.552초, Windows 전용 1개 N/A)이었다. 따라서 실제 Chromium 단계는 실행되지 않았고 병합하지 않았다. 다른 실제 detached 자식·강제 종료·비소유 보호 회귀에서 오류는 보고되지 않았지만 전체 Runner PASS로 표기하지 않는다.

Node 실행 파일이 없으면 Linux 보호 프로세스는 자식이 생성되지 않았다는 `.clean` 증거를 남기고 종료한다. 기존 stop은 이 경우에도 종료된 보호 프로세스의 stdin에 요청을 써 BrokenPipeError를 냈다. 이미 검증된 정리 증거가 있으면 요청을 보내지 않고, 요청/close 중 BrokenPipe가 발생해도 보호 프로세스의 종료와 실제 정리 증거를 재확인해야만 성공한다. 증거가 없거나 stopped가 true가 아니면 계속 실패한다. 기존 실제 OS 시작 실패 assertion을 유지하고 증거 유무의 음성 회귀를 추가했다.

보완된 로컬 Runner 정의 24개 중 Windows 해당 23개 PASS·POSIX 전용 1개 N/A(5.280초), dev.py check·diff 검사 PASS. Linux 새 HEAD의 실제 전체 Runner/Chromium 및 정확한 Push HEAD Quick/CI는 새로 확인한다. 기존 실패 Run/HEAD와 이전 검증 기록을 보존하고 재시도로 FAIL을 덮지 않는다.
## Issue #50 50-B~F 준비 실행 이력 — 2026-10-12

기존50-A/P2 이력은 아래/기존 구역에 보존한다. 새 브랜치 `codex/issue-50-integrated-qa`, Base `82641de0ea66898676b0b29194d7918489443def`에서 시작했다. 게임 코드/규칙/타이머/운영 데이터는 변경하지 않는다.

1. 신규 Help 전수 검사 초기2회: 무관한 기존 Help와 `휴식`까지 새6절 형식으로 잘못 분류해 FAIL. #46~49의 명시적 신규/변경 범위로 고정했으며 전체 Alias/실제 dispatcher 검사는 유지했다. 신규2 PASS28.887초, T50 경로70 PASS186.579초.
2. Chromium 초기 선택: Playwright grep의 전체 제목에 `^TEST`를 사용해 No tests found/FAIL. 실제 전체 제목에 맞춰 수정하고 지정한 시나리오1개의 실제 PASS가 있어야 실행기가 성공하도록 검사했다. 예약 이름 `확인`을 개인 정의명으로 사용한 실패도 원인 확인 후 유효 이름 `정찰`로 바꿨다.
3. 신규 인증은 원래 정책상 출정 대기실이다. Fixture의 저장 방을 그대로 현재 접속 위치로 가정한 상점 테스트는 FAIL이었다. 실제 Exit 경로로 이동하며 게임의 인증 위치 정책을 수정하지 않았다. 미소유 절단마체테를 무장하려 했던 초기 실패는 실제 상점 구매→정보→무장→해제→판매 흐름으로 보강했다.
4. 긴 Quest E2E의 실제60초 keepalive가 사용자 제출 관측을 덮는 Fixture 결함 재현. `isCommandFrame`으로 idle을 제외하는 신규 Node 회귀를 추가했다. 실제 Quest 성공과 P2 보안·세션·프로세스 정리를 확인했다. 게임 메시지/keepalive/타이머 변경 없음.
5. Legacy 실물을 Native 캐릭터로 직접 회수하려 했던 초기 E2E-07은 정확한 기존 보호 규칙 때문에 FAIL이었다. 별도 historical audit DB에서 Native A와 Legacy B를 초기 준비하고 각각 자기 실제 수령 API로 검증한다. cutover 방어선·저장소 간 금지 규칙을 완화하지 않는다.
6. E2E-10의 초기 서비스 부재/짧은 교전을 일반 정책 실패로 오인하지 않는다. 현재는 실제 문이 있는 같은 방에 합성 NPC/Doctor 및 기존 hunter 수치의 적, 정상 장비를 Fixture로 준비하고 교전 지속/거부/칩·Quest·Door 불변을 검사한다. 운영 콘텐츠나 적 정의/주기를 바꾸지 않는다.
7. 전체 Python 최초 실행: 순수229 PASS4.509초, 통합814 중1 신규 fixed metadata Alias 순서 FAIL/673.675초(전체692.155초). Evennia6.1 Command metaclass는 Alias를 set으로 정규화한다. Alias 집합을 정확히 유지하며 순서만 정규화하고 Account의 누구/종료도 고정 metadata에 추가했다. 전체 Help/문서 비교·의료와 신규3 PASS23.133초/전체34.899초. 새 전체 실행 결과는 아직 미확정이다.
8. 최초 정상 restart E2E-12는 이미 만료한 초기 회복실 문이 정상 sweep으로 CLOSED가 되는 것을 raw state 불변으로 잘못 요구하여 FAIL이었다. 허용되는 만료 확정만 계산하고 PK/권한/설치 이력/유효 예약은 그대로 비교한다. 실제로 관리실 문을 새로 열어 비초기 상태/예약도 검증하도록 보강했다. 새 결과는 미확정이다.

`npm run test:browser:integration` 전체14, `--scenario E2E-NN` 직접 영향, `npm run test:browser:timing` 실제 RELEASE60/600, `npm run test:browser:persistence` 정상 재시작/롤백을 사용한다. 모두 기존 Harness를 재사용하며 운영 DB/외부 서버·브라우저를 종료하지 않는다. 실패 시 소유 프로세스/인증 파일은 정리하고 원본 DB/로그는 소유 로컬 경로에만 보존한다. 업로드는 기존 엄격한 안전 스키마·마스킹 PNG 허용목록뿐이다.

최종 Quick은 실제 Commit HEAD에서 실행한 뒤 Push한다. 최종 main RELEASE/Full은 이번 PR 단계에서 실행하지 않는다. 모든 미실행/실패 상태를 PASS로 바꾸지 않으며 Issue #50/#45 OPEN을 유지한다.


### 50-B~F 준비 최종 로컬 재검증

초기 실패 이력은 위에 보존했다. 최종 순수229/통합814 PASS, 신규3 계약 PASS, Runner24 정의 중Windows23/POSIX1 N/A·신규6/Harness18/Node28 PASS. 기존50-A9 및 실제E2E14 모두 직접 영향 성공을 확인했다. role 보강3개와 정상 restart의 지연 sweep을 허용하면서 원본/개수/예약 리셋을 차단하는 보강도 실제 재검증했다. 상세시간·run ID는 통합 매트릭스에 연결한다. 게임 구현/프로토콜/타이머 변경 없음.

최종 Push HEAD Quick/네 원격 Job은 제출 직후 새로 확인한다. 실제60/600·Full·최종main RELEASE NOT RUN, IME PRIOR VERIFIED, 초기이미지 PENDING REVIEW. favicon 경고만 후속P2 #59에 이관하고 다른 Console 오류는 실패한다.


## PR #60 통합 검증 독립 리뷰 보완

P1-01/02·P2-01/02의 원래 false-positive 공백과 보강 코드를 [매트릭스](issue50-integration-matrix.md#pr-60-독립-리뷰-보완--p1-0102-p2-0102)에 연결한다. Node43/Runner8/문서5/직접 영향70 및 실제 E2E08/11/12 PASS. RELEASE 시간은 아직 NOT RUN이며 운영60/600초 상수는 그대로다.

개발 실패도 보존한다. 최초 문서 검사에서 존재하지 않는 validate_body import를 실제 validate_message로 고쳤고, Markdown 셀의 backtick을 너무 일찍 제거하거나 구조 ASCII 도표를 사용자 입력으로 해석한 검사 오류를 지정된 현행 표/절로 바로잡았다. 제거된 `20 진료` 음성 주입이 회복 수단 표의 누락으로 검출되지 않았으므로 표 범위를 확대해 같은 오류를 명확히 거절하는 새 검사를 통과시켰다. Assertion을 완화하거나 잘못된 문서를 제외하지 않았다. item/equipment 현행 Profile v13 오류는 v14로 정정했다.

실제 E2E12 첫 실행은 Windows UTF-8 checkpoint/CP949 디코딩 오류로97.320초 FAIL. 소유 프로세스 종료/인증제거/플레이DB불변은 모두 확인했다. 명시 UTF-8과 실제 Unicode 자식 회귀를 추가한 뒤 새 E2E12 143.987초 PASS다. 실패의 안전한 로컬 DB/로그를 보존하며 원본을 Artifact에 포함하지 않는다. 사용자 게임 데이터/프로토콜/정책을 수정하지 않았다.


## PR #60 P2-03 — 최종 시간 경계 관측 보완

리뷰 기준 `5193aa2fd3232976eecf2a0f362cd4ec3e013fb5`, 수정 코드 `653340465930e9782a80aa6dde9154fddd71455a`, Base `82641de0ea66898676b0b29194d7918489443def`. 기존 4건 리뷰/실패/성공 이력은 당시 기록으로 보존한다. 이 보완은 게임·운영 타이머·프로토콜·영속 형식을 변경하지 않는다. 최종 문서 포함 Source HEAD의 Quick/새 네 CI는 실제 완료 후 [PR #60](https://github.com/wonmin82/primal-zone/pull/60)과 [Issue #50](https://github.com/wonmin82/primal-zone/issues/50)에 기록한다. 이 문서 커밋 시점에는 해당 게이트 PENDING이다.

- 수정 전58초 CLOSED/598초 승계 음성2개는 `Missing expected rejection`으로 FAIL(0.149초)하여 기존 관측 공백을 재현했다. 수정 후 같은 Helper의 P203-01~12와 추가 중간/직전 누락을 모두 거절/수용한다. 기존30초/300초·2초 조회 지연 회귀를 유지한다.
- 최종 Node 계약 **52 PASS/0.399초**, 기존43+신규9, fail/skip0. 시간 회귀16개와 Exit 회귀8개, 기존 웹/보호28개를 포함한다. Python 통합 Runner **9 PASS/2.393초**, 기존8+실제 SQLite projection/해시·mtime 비변경·손상 거절1개. 기존 Browser Runner Windows23 PASS·POSIX1 N/A/5.724초(정의24).
- 실제 Chromium E2E-11 **PASS/80.126초**, 서버 준비~정리119.703초(명령 진입점 전체120.619초). 실제599.999/600 서비스 주입·재접속·projection과 정상 실제 DB·소유 Puppet3관측 해제 확인. Node/Chromium/Evennia 종료·인증 삭제·성공DB 삭제·실제 플레이DB hash/mtime/size 불변 true.
- `npm run test:browser:timing`→TIMING-DOOR/PARTY→동일 관측 Helper 연결 및 RELEASE Workflow 호출을 Runner가 확인했다. 정상/조기 회귀는 주입 Clock 검증이며 **실제60초/600초 Wall Clock PASS로 합산하지 않는다**.
- check·변경JS 구문·diff PASS. 게임/Python 전체 구현 및 의존성은 변경하지 않았다. 기존 로컬 전체229/816 성공(이전 리뷰 SHA의 기록)을 새 실행으로 표현하지 않고, 이번 직접 영향 QA 회귀와 새 HEAD의 원격 전체 Suite로 확인한다.

추가 실측에서 기존 전체 Snapshot13회는4,065~5,822ms(중앙4,464ms), 최초 Django projection1회도3,826ms로2초 예산을 초과했다. 실제 E2E-11의 두 조회 사이 정상 회복실60초 Sweep으로 새 Door 전수 동일 비교가93.260초 실행에서 FAIL했다. 과거 실패를 보존하고, 만료 예약 없는 관리실은 정확히 비교하며 회복실의 정상 만료를 다른 조회 시점의 상태 손상으로 오인하지 않는다. 실제 회복실/Exit 보존은 기존 E2E-08/12 및 RELEASE에서 계속 검증한다.

최종 SQLite 전용 조회는 같은 실제 E2E-11에서 **145.697ms(1회)**로 측정했다. 이는 Windows 한 실행의 실측이며 모든 CI 지연을 보증하지 않는다. 200ms·800ms 정상 지연/지연 초과·스케줄링 누락 음성 회귀가 별도로 있고 실제 최종 창을 놓치면 정상 PASS로 처리하지 않는다. 단위 Fixture의 Windows 연결 핸들 닫힘 누락도 실패 후 명시 close로 보완했다. 실패 DB/로그는 소유 로컬 경로에만 보존하고 자격 증명·프로세스는 제거했다.

RF-33~46은 관측 구현/검출 회귀/실제 서비스 주입/RELEASE 연결/안전성으로 확인한다. RF-47~50 최종 Quick·새 네 CI·기록·차단 결함 감사는 실제 완료 후 PR/Issue에서 확정한다. RF-51~52: **실제 Door60초·리더600초 RELEASE NOT RUN**, PR60 OPEN/Ready·Source 유지·Issue50/45 OPEN. G-12 Full·G-14 최종main CI/RELEASE·G-15 FinalCloseout NOT RUN, IME PRIOR VERIFIED, Visual Baseline PENDING REVIEW, Issue58 비범위, 기존 favicon P2 #59 추적 유지. Merge/브랜치 삭제/Issue Close는 수행하지 않는다.


## Issue #50 최초 RELEASE — Full Smoke 경로 보완

PR #60은 `855ada380e5276334f0744797a86a5aef300297c`로 Merge Commit 병합됐고 [main CI38239786496](https://github.com/wonmin82/primal-zone/actions/runs/38239786496)의 네 Job이 성공했다. [최초 RELEASE38241057595](https://github.com/wonmin82/primal-zone/actions/runs/38241057595/job/114783513394)의 Full Smoke는 실제30/45/120초·재접속·적 회복을 통과한 뒤 defeat 단계에서 실패했다. outsider는 HP1·비전투 상태로 `support_3f_e1`까지 이동했지만 정상60초 만료로 닫힌 회복실 문 앞에서 이동만 요청해10초 상태 대기가 만료됐다. 게임 규칙 결함이 아닌 기존 Full 이동 Helper의 문 조작 누락이다.

- 수정 전 신규 닫힌 문/열기 실패 회귀2개가 FAIL(0.052초). 이후 양방향 회복실 경계에서 기존 실제 `회복실 문 열어`→방향 이동을 실행한다. 일반 Exit/관리실 문을 자동 개방하거나 권한·타이머를 변경하지 않는다. 열기/이동 실패를 숨기지 않는다.
- 기존 `world.test_smoke`와 신규3개 총18 PASS(1.657초). 정상 일반 이동·관리실 거절 보존, 닫힌 회복실 양방향 열기 순서·열기 실패시 이동 없음 확인. check/diff PASS.
- 실제 production 타이머의 격리 Evennia/WS에서 회복실을 닫고 양쪽 정상 사용자 경로로 재개방·통과:50.580초 PASS. 소유 서버 종료·성공DB 정리·실제 플레이DB hash/mtime/size 불변 확인. Door는 실제 명령으로 닫았다.
- 기존 최초 RELEASE 실패 로그와 URL을 보존한다. 다른 Job의 성공을 전체 RELEASE PASS로 합산하지 않으며, 수정 PR의 정확한 HEAD Quick·네 CI·병합된 main CI 후 새 SHA에서 전체 RELEASE를 실행한다. Issue50/45는 아직 OPEN, Source 유지, Final Closeout 미완료다.


## 2026-10-12 최초 성공 RELEASE 및 최종 Closeout 준비

[PR #60](https://github.com/wonmin82/primal-zone/pull/60)은 Merge Commit `855ada380e5276334f0744797a86a5aef300297c`으로 병합됐다. 첫 부모는 `82641de0ea66898676b0b29194d7918489443def`, 둘째 부모는 검토 Source `26da18221f890f3405aca84b746741e3da7f747b`이며 임시 병합 결과와 Tree가 같고 원본 이력이 보존됐다. [당시 main CI](https://github.com/wonmin82/primal-zone/actions/runs/38239786496)의 네 Job은 모두 SUCCESS다.

[최초 RELEASE 실패](https://github.com/wonmin82/primal-zone/actions/runs/38241057595)는 삭제하지 않는다. 8개 중 7개 Job은 SUCCESS였지만 Full Smoke가 60초 후 정상 닫힌 회복실 문을 열지 않고 이동해 실패했다. 이는 QA 이동 경로의 누락이며 게임의 차단은 정상이다. [최소 수정 PR #61](https://github.com/wonmin82/primal-zone/pull/61)의 `0a03b44612822796f703e4d077916330e909a4fb`는 실제 `회복실 문 열어`를 양쪽 이동 전에 실행한다. 정상·실패·비관련 출구 회귀3개를 추가했으며 게임 정책·타이머·프로토콜·저장 형식은 바꾸지 않았다. 수정 Merge는 `11a1c6bce91a5499292f8fbabff3e308663814fe`이고 부모는 `855ada380e5276334f0744797a86a5aef300297c`와 `0a03b44612822796f703e4d077916330e909a4fb`다.

**최초 성공 RELEASE SHA: `11a1c6bce91a5499292f8fbabff3e308663814fe`.** [main CI](https://github.com/wonmin82/primal-zone/actions/runs/38244636657) 네 Job SUCCESS, [RELEASE](https://github.com/wonmin82/primal-zone/actions/runs/38251167392) 8개 Job SUCCESS, main/workflow_dispatch/attempt1 및 입력·GITHUB_SHA·실제 Checkout SHA 일치를 모든 Job의 Guard8개로 확인했다. RELEASE 전체 병렬 경과는 819초다. Job 로그·Assertion 및 안전한 Artifact를 직접 검토했다. 아래 최초 실패/성공과 과거 로컬 검증을 서로 다른 실행으로 보존한다.

**최종 SHA Closeout은 아직 대기 중이다.** 이 문서 PR을 Merge Commit으로 병합한 뒤 새 `FINAL_MAIN_SHA`의 push CI 네 Job과 RELEASE8개 Job을 다시 실행한다. 같은 SHA의 성공으로 대체하지 않는다. 최종 실행 증거는 [Issue #50 공식 Final Closeout 기록](https://github.com/wonmin82/primal-zone/issues/50#issuecomment-6124806608)에 추가하고, 결과 때문에 새 Git Commit을 만들어 SHA를 다시 바꾸지 않는다. 최종 Gate를 확인한 뒤에만 #50·#45를 종료하고 병합된 작업 브랜치를 안전하게 정리한다.

| Job | 실제 결과 | 경과 시간 | 실행 증거 |
| --- | --- | --- | --- |
| baseline | SUCCESS | 5초 | [Job](https://github.com/wonmin82/primal-zone/actions/runs/38251167392/job/114817552240) |
| test | SUCCESS | 426초 | [Job](https://github.com/wonmin82/primal-zone/actions/runs/38251167392/job/114817597631) |
| timing-e2e | SUCCESS | 808초 | [Job](https://github.com/wonmin82/primal-zone/actions/runs/38251167392/job/114817597684) |
| contracts | SUCCESS | 13초 | [Job](https://github.com/wonmin82/primal-zone/actions/runs/38251167392/job/114817597752) |
| smoke | SUCCESS | 74초 | [Job](https://github.com/wonmin82/primal-zone/actions/runs/38251167392/job/114817597770) |
| persistence-e2e | SUCCESS | 132초 | [Job](https://github.com/wonmin82/primal-zone/actions/runs/38251167392/job/114817597853) |
| browser-e2e-full | SUCCESS | 718초 | [Job](https://github.com/wonmin82/primal-zone/actions/runs/38251167392/job/114817597895) |
| smoke-full | SUCCESS | 514초 | [Job](https://github.com/wonmin82/primal-zone/actions/runs/38251167392/job/114817597957) |

### 실제 시간과 정상 재시작

- TEST-TIMING-DOOR **PASS/100.737초**: 실제 열기/양방향OPEN·통과 완료 기준+60초·중복 열기/실패 통과 예약 불변·중간 관측·만료4초 전 이후 최대500ms 목표 반복·최종 `deadline-1.0 <= end <= deadline-0.5` 완료·만료후 실제 이동 거절·정상 Tick CLOSED·웹 양쪽 동기화. 단위 Clock 주입으로 대체하지 않았다.
- TEST-TIMING-PARTY **PASS/640.504초**: A 마지막 소유 Puppet 종료·실제 offline_since·B온라인·300초 부근/직전/최종 완료 창까지 A 유지·실제600초 이후 정상 Tick 승계·A재접속 권한 자동복원 없음·구성/전술/아이템/Claim 보존.
- 같은 RELEASE Helper의 Node 시간16개는30/58초 CLOSED·58초LOCKED·예약변경·300/598초승계·필수관측 누락/지연/조회오류를 실제로 거절한다. 조회 상한2초/최종 유효 창은 완화하지 않았고 누락 시FAIL이다. E2E11의599.999/600 서비스 주입과 실제 시간 검사를 별도로 기록한다.
- 독립 persistence 재검증 E2E12 **45.936초**, E2E13 **16.846초**: 실제 Exit 및 DoorInstallation·Profile/줄임말·Item UUID/장착/수량·Party·Quest/Credential·Native/Legacy/Claim·정상 만료와 데이터 손실 구분·상위 Rollback/알림 차단. 일반 Exit의 독립성도 비교한다.


### 안전성과 별도 검증 상태

시나리오/Job마다 새 marker·SQLite·동적 포트·합성 일반 계정·독립 Browser Context/실제 WS를 사용한다. 공개 증거의 run.json은 SHA·자격 증명 제거·Node/Chromium 및 Evennia 소유 프로세스 종료·플레이 DB 불변을 모두 true로 확인한다. observations의 모든 Context가 종료되고 소유 Puppet ID가 해제됐다. Artifact는 허용된 JSON/HTML·원문 비수집 로그 요약과 명시 마스킹 PNG2개만 포함하며 인증·개인 메시지·임의 입력·DB·원본 Snapshot·Trace/Video는 없다. 성공14일/실패30일 정책을 유지하고 실제 성공 Artifact의 만료 시각도 대조했다. 실패 원본 DB/로그는 운영 DB와 구분된 소유 로컬 경로에만 보존한다.

실제 플레이 DB의 SHA256은 `a33b102000a62dfe761fc8db5a90f1c4c4ffa012d9aec14a716c1d3784a592c3`이며 size/mtime/hash 불변이다. 운영 서버·운영 데이터 적용/마이그레이션은 수행하지 않았다. 신규 미해결 P0/P1은 없고 비차단 favicon P2는 [#59](https://github.com/wonmin82/primal-zone/issues/59)에서 OPEN 추적한다. #58은 변경하지 않았다. OS 한글 IME는 **PRIOR VERIFIED**, 최초 Visual Baseline은 **PENDING REVIEW**이며 객관적 DOM·접근성 PASS와 주관적 이미지 승인은 구분한다. Ubuntu는 실제 RELEASE, Windows는 보존된 실제 로컬 증거이며 macOS는 미지원/NOT RUN이다.
