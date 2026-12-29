# 지역 등록과 기준 측정 · CEF-01

## 호출 경계

프로세스의 첫 `world.content` 하위 모듈 import도 전체 선택을 고정한다. 일반 목록은 `world/content_selection.py`의 세 지역이다. `world.test_registry_process`와 격리 설치 검사만 새 프로세스에서 먼저 `select_probe()`를 호출한다. 단일 방은 캐시 격리용이며 6단계 통합 지역은 별도로 검증한다. 외부 경로나 디렉터리를 읽어 등록하지 않는다.

- 기존 어댑터는 `content.declarations`, 입력은 `Region`과 `Link`다. 양 끝의 기존 방향을 모두 확인한 다음 복사한 출구에만 왕복을 추가한다. 거절한 연결은 어느 쪽에도 추가하지 않는다.
- `register(declarations, interactables, items, shops, doors)`에 전체 구성을 전달한다. `Registry.sources[(종류, ID)]`에서 출처를 조회하고 `issues`로 오류를 모은다. 게시 전 `require_valid()`로 실패를 차단한다. 같은 리터럴에서 덮어쓴 키는 `world.test_registry`의 AST 검사로 찾는다.
- 지도는 조립된 방·지역·소속에서 파생하고 실물 생성 전에 기하 검사를 수행한다. 적 정의 소유는 `region_enemies`, 최종 배치는 `REGISTRY.spawns`에서 확인한다.
- 임무·드롭은 지역별 선언에서 파생한다. `world.quests.QUESTS`와 `world.content.loot_v1.LOOT`는 기존 조회 경로다. 시설·상인·교관은 순수 선언으로 읽고 실제 CmdSet과 Action Index 검증은 격리 런타임에서 수행한다.

## 재현 조건

기준은 `af8f59e9f143f89f77c2a8fa2b9eb58cac20f494`이며 기준 트리에는 아래 진단 파일만 같은 경로에 복사한다. Linux Cloud, Python 3.13.5, sqlparse 0.6.1, Evennia 6.1, SQLite 메모리 DB를 사용했다. 저장 ID·순서·참조·공개 이름은 `world.registry_snapshot.snapshot()`의 정렬하지 않은 JSON 지문을 `world.test_registry.BASELINE`과 대조한다.

```sh
uv run python scripts/dev.py test tests.registry_probe.RegistryProbe.test_cost --parallel 1
```

단일 방 추가 측정은 일반 검사 종료 뒤 다음 별도 프로세스에서 수행한다. 동일한 settings_test와 같은 명령을 사용한다.

```sh
cd game
../.venv/bin/python -c 'from world.content_selection import select_probe; select_probe(); from world.content import REGIONS; print("PROBE",tuple(REGIONS)); from evennia.server.evennia_launcher import main; main()' test tests.registry_probe.RegistryProbe.test_cost --settings settings_test --noinput --parallel 1 --timing
```

게임 명령은 `RecoveryTests`의 실제 월드, 연결 세션과 고정 시계에서 실행했다. 타이머와 화면 push는 fixture에서 격리한다. 매번 의무실에서 HP·정신력 10, 회복 시각 100으로 초기화한다. 각 조건의 첫 1회는 캐시 준비로 빼고 5회의 중앙값과 범위를 기록한다. 시간에는 프로파일러와 SQL 수집 비용이 포함된다. 쿼리는 트랜잭션 제어문을 포함하고 쓰기는 DML 문 수다. 이동은 남쪽 3층 중앙 복도까지다.

| 명령 | 기준 ms 중앙값 (범위) | 수정 일반 ms | 단일 방 추가 ms | 공통 SQL / 훅 쓰기 / 이후 쓰기 | 종료 HP·정신력 |
|---|---|---|---|---|---|
| 점수 100 | 19.174 (18.077~20.783) | 23.818 (20.783~25.294) | 16.941 (16.537~26.409) | 14 / 0 / 0 | 10·10, 전체 프로필 동일 |
| 점수 100→111 | 27.044 (26.046~29.347) | 30.773 (28.291~47.289) | 28.273 (24.669~34.242) | 28 / 2 / 0 | 11·11 |
| 남 100 | 102.490 (93.609~119.357) | 112.794 (102.253~131.513) | 86.106 (84.162~146.343) | 107 / 0 / 5 | 10·10 |

각 명령에서 execute_cmd·begin_command_output·invoke 각 1회, 경계에서만 reconcile_recovery 1회, 이동에서만 move_to 2회(동명 함수 포함)였다. assemble·build_catalog·validate_geometry·layout은 모두 0회였다. 기준 코드는 assemble이 없고 최초 import에서만 결합한다. 전역 진행 탐색은 아직 구현 전이라 탐색 상태 수와 종료 사유는 해당 없음이다. 최초 변경본 b618d06의 일반 중앙값은 순서대로 28.290·30.879·109.928 ms였다. 검토 보완 전후 경과 시간은 변동했으나 SQL과 호출 수 변화는 없었다. 공유 CPU 부하를 통제하지 않아 원인은 미확인이다.

아래 코드를 game 디렉터리에서 새 Python 프로세스로 5회 실행했다. 시험 구성은 첫 줄 전에 `from world.content_selection import select_probe`와 `select_probe()`를 실행한다. 캐시가 없는 최초 import와 준비된 자료의 명시적 무결성 검사를 구분했다. 양쪽 모두 DB 연결·쿼리·쓰기 0회, 검사에서 build_catalog·validate_geometry 각각 1회다. 변경 후 import에서 assemble 1회와 등록 정책 검사가 추가됐다.

| 구성 | 최초 등록 ms 중앙값 (범위) | 검사 ms 중앙값 (범위) |
|---|---|---|
| 기준 일반 | 53.423 (51.065~79.785) | 22.595 (14.545~23.832) |
| 변경 일반 | 94.942 (84.592~108.844) | 15.489 (13.328~17.416) |
| 변경 단일 방 추가 | 97.990 (88.644~99.071) | 19.184 (18.213~20.677) |

```python
import sys
from time import perf_counter as clock

calls = []

def track(frame, event, arg):
    if event == "call" and frame.f_code.co_name in (
        "assemble", "execute", "executemany", "build_catalog", "validate_geometry", "layout", "connect"
    ):
        calls.append(frame.f_code.co_name)

sys.setprofile(track)
start = clock()
from world import content
print(round((clock() - start) * 1000, 3), calls)

from world.content.integrity import errors
from world.test_headquarters import content_targets
targets = content_targets()
calls.clear()
start = clock()
assert errors(targets) == []
print(round((clock() - start) * 1000, 3), calls)
```

## 인수 증거

| 대상 | 자동 검사와 판정 |
|---|---|
| T06·11·30 | world.test_registry_process에서 일반 → 단일 방 추가 → 일반, settings_test 메모리 DB, 초기 등록·지도·배치·행동 패키지와 실제 Index 확인 |
| T10·42 | world.test_registry에서 3개 지역, 방 67, 출구 144, 지도 8, 적 8종·15배치, 임무 2, 품목 72, 상점 5, 문 2의 지문과 폐지 키 9개·현역 5개 대조 |
| T12·14 | world.test_registry_policies에서 여섯째 상점·셋째 문 허용, 고정 정책·보스 배치·역참조·거절 문구 위반 거부 |
| T13·31·35·36 | world.test_registry에서 두 출처 충돌, 타 지역 종 재사용, 리터럴·어댑터 중복, 연결 소유, 방향·단축어와 복합 입력 오류 확인 |
| T43·46 | world.test_registry_drops에서 세 경로와 탄창 회수, 한 행 상한·동시 고유품, 자원 반올림·특수 미지급, 전용품의 지급·제출 경계 확인 |
| T41·52 | 위 비용 진단. 이후 실제 시험 지역과 동선 탐색 도입 시 같은 조건으로 다시 측정 |

검토 보완 회귀는 `world.test_registry_review`에 있다. 두 기존 임무의 저장 키와 실제 담당 역할, 본부 서비스 배치, 인자로 받은 전용 서비스 목록, 중첩 자료형 오류·옥상 정책의 독립 진단, 0% 자원만 있는 획득 경로 및 파생 출구의 양쪽 원본을 확인한다.

## 개별 Actor 배치와 선택 번호 · #138

- 기존 방의 `enemies`와 선택적인 `spawn_ids`는 같은 종 한 마리만 나타낸다. 두 마리부터는 해당 방·종의 기존 참조를 제거하고 지역의 `spawns`에 각 `ActorSpawn(id, actor_id, room_id)`을 선언한다. 기존 종은 ID만 참조한다. 새 종은 지역의 `actors`에 전투 ActorDefinition을, `loot`에 드롭을 선언한다. 선택한 정의의 전투 보기와 실물 정의가 함께 등록된다.
- 생성과 감사는 `ACTOR_SPAWNS`와 `NPC_LINKS`를 공유한다. 시설과 겹치는 NPC는 같은 정의·역할·이름·별칭·행동·방과 단일 배치가 필요하다. `by_room`과 `by_actor`는 보스 추가와 단일 위치 이전을 구별한다. 관리 태그와 실물 PK, 정의, 현재 방을 검사하는 `managed_spawn`은 복제나 고정 대상 이탈 시 실패한다. 일반 적의 이동과 같은 실물의 재생성은 허용한다.
- 방의 기본 이름은 공백·마침표·하이픈·밑줄과 대소문자를 무시한다. 동종은 그룹을 공유한다. 시체, 문 양 끝, 직접 버리거나 시체에서 바닥으로 옮겨지는 품목과 보급칩을 대조한다. 별칭과 내부 품목은 방 기본 이름에 포함하지 않는다. 동종이 여러 마리면 정의 ID만으로 교전을 시작할 수 없다. 명령은 고정 번호를 쓰고 웹은 실물과 전투 세대를 재검사한다.
- `world.test_actor_placements`와 `world.test_spawn_names`는 T13·14·26·28·31·37·44의 등록 경계를, `world.test_registry_process`는 일반 8종 15배치 → 단일 방 검사 9종 18배치 → 일반 복원을 확인한다. `tests.test_actor_spawn_lifecycle`은 T18·19·37·44·47, `tests.test_npc_dialogue`는 T45의 번호 인사와 관리 실물 구분을 확인한다.
- 최초 설치·재기동 감사는 3단계, 담당자 권한과 처치 인정의 실제 적용은 4B, 선행 조건을 우회한 위치 이전 검출은 5단계, 실제 격리 지역 완주는 6단계에서 다시 검증한다. 기존 DB와 프로필은 변경하지 않는다.

## 신규 설치 검증 · CEF-03

저장소 루트에서 `uv run python scripts/installation_check.py`를 실행한다. 일반 → 단일 방 시험 → 일반 순서로 독립 프로세스를 사용한다. 일반 복사본에는 시험 모듈이 없다. 시험 복사본에만 `game/tests/installation_probe.py`를 준비한다. 이 구성은 임무 초기화용이며 실제 시험 지역 완주는 #144에서 검증한다.

- 실행기가 빈 SQLite 파일을 독점 생성하고 소유 표식에 실행 경로·구성·난수·파일 식별자를 묶는다. 설정을 읽기 전에 작업 위치와 복사본, DB를 대조하고 첫 콘텐츠 import 전에 등록 목록을 고정한다. 일반 설정은 소유 표식이 있는 SQLite와 시험 목록 선선택을 거부한다. E2E-12의 정상 정지·백업 무결성·복원 해시 검사 후에만 기존 소유자와 구성을 유지한 채 복원 파일 식별자를 표식에 반영한다.
- 빈 스키마와 관리자 1번을 한 번만 준비한다. 생성 중 또는 번호 기록 중 예외 뒤에는 새 연결에서 `assert_fresh()`를 확인하고 같은 DB로 `prepare_world()`를 재호출한다. 일반과 시험 모두 커밋 뒤 전달 실패 후 독립 조회로 READY와 초기 실물·번호를 확인한다.
- 첫 설치에서만 번호를 1부터 연속으로 요구한다. 기동은 기존 무결성 검사를 적용하고 이동한 일반 적과 번호 이력을 보존한다. 손상 사례는 별도 사본에서 검사한다. 양쪽 구성의 DB 사본을 바꾸어 기동과 초기화 재호출이 모두 거부되고 파일이 유지되는지도 확인한다. 일반 설정은 모듈 경로·현재 작업 위치·GAME_DIR과 SQLite 경로를 확인하며, 소유 표식 밖에 생긴 별칭을 구분할 수 없는 하드 링크 DB도 거부한다.
- 두 계정의 v14 원본과 시작 물품을 비교하고 실제 서버에서 한 명만 첫 임무를 수락한다. 서버 종료와 재접속 뒤 실물 PK·번호·다음 번호·진행·물품을 대조한다. 과거 진행 사례는 별도 트랜잭션에서 조회한 뒤 롤백한다. 기존 DB와 프로필 변환은 수행하지 않는다.

### Phase 4A 임무 판정

- 등록을 마친 뒤 생성한 프로필을 사용한다. `world.quests.progress`는 상태, 다음 단계, 개인 안내와 목록 공개 여부를 반환한다. `guidance`는 등록 순서에서 다음 안내를 고른다. 완료와 보고 자격이 누락된 과거 조사보다 우선한다. 미수락 후속 임무의 안내가 열려도 목록에는 수락 뒤 표시한다.
- `world.rules.quest_change`는 `accept`, `inspect`, `kill`, `report` 중 한 요청에 대한 변경분 또는 거절 사유를 반환한다. 담당·처치 대상은 단계의 정의 ID로 등록된 유일한 Spawn과 방을 찾는다. 호출자가 실물 관리 여부와 접근 권한을 확인한 뒤 현재 방을 포함한 `QuestTarget`을 전달한다. 사망 정산의 개인별 적격 여부는 `eligible`, 공용 전력은 `powered`, 고유품의 소유 범위는 `owned`로 전달한다.
- 신규 임무는 각 object 단계의 플래그를 `investigations`에 등록한다. `repeat`에 재조사 안내를 쓰고 필요하면 `requires`에 먼저 필요한 조사 키를 나열한다. 독립된 조사는 순서를 강제하지 않는다. 선행 조사와 물품 조건을 만족하는 첫 미완료 조사를 안내하고, 모두 막히면 첫 미완료 조사의 획득 안내를 유지한다. `hold`, `give`, `submit`은 품목 ID와 양의 수량을 연결한다. 제출에는 품목의 submit 허용과 `submit_to=(임무 ID, 시설 ID)`가 모두 필요하다. 기존 부품과 전지는 전용 경로만 사용한다. 신규 처치는 모든 조사, 보고는 모든 조사와 선언한 처치가 필요하다.
- `rewards`의 xp, credits, items, equipment, credential은 각각 생략할 수 있다. 일반 물품은 수량 차이로만, 고유 장비와 출입증은 미보유 시에만 지급 대상으로 반환한다. 과거 변환용 BOSS_REWARDS에 신규 지급을 추가하지 않는다.
- `world.test_quest_changes`에서 T07의 세 임무 초기화와 후속 안내, T32의 과거 상태·표식 순서·전지 복구, T36의 선언 거절과 드롭 범위를 검증한다. 이 단계는 저장·실물 생성 없이 계산한다. 실행 경로 전환은 #141에서 함께 진행한다. 기존 지급과 새 계산을 중복 적용하지 않는다.
