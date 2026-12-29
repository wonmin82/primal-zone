"""소유한 빈 스키마와 커밋된 월드를 각기 새 프로세스에서 관측한다."""

import json
import sys
from unittest.mock import patch


def initialize(schema):
    from django.conf import settings
    from server.conf.smoke_support import require_smoke

    require_smoke(settings)
    import django

    django.setup()
    from django.core.management import call_command

    if schema:
        call_command("migrate", interactive=False, verbosity=0)
    import evennia

    evennia._init()
    if schema:
        from evennia.accounts.models import AccountDB

        admin = AccountDB.objects.create_superuser("admin", "", None)
        admin.set_unusable_password()
        admin.save()
        assert admin.pk == 1


def install(fault):
    from django.db import connection
    from server.conf.at_initial_setup import prepare_world
    from world import bootstrap
    from world.multiplayer import after_change, world_change
    from world.selection_numbers.models import SelectionNumber

    class Injected(Exception):
        pass

    def fail(*args, **kwargs):
        raise Injected(fault)

    def interrupt(create):
        def partial(*args, **kwargs):
            value = create(*args, **kwargs)
            if value.key == bootstrap.ROOMS["dock"]["name"]:
                fail()
            return value
        return partial

    if fault == "create":
        target = patch.object(bootstrap, "create_object", interrupt(bootstrap.create_object))
    elif fault == "number":
        table = connection.ops.quote_name(SelectionNumber._meta.db_table)

        def recorded(execute, sql, params, many, context):
            result = execute(sql, params, many, context)
            if sql.startswith(f"INSERT INTO {table} "):
                assert connection.in_atomic_block and SelectionNumber.objects.exists()
                fail()
            return result

        with connection.execute_wrapper(recorded):
            prepare_world()
        raise AssertionError("번호 실패 주입 미실행")
    else:
        with world_change():
            marker = prepare_world()
            print("설치", marker.pk, marker.db.world_id)
            if fault == "delivery":
                after_change(fail)
        return
    with target:
        prepare_world()
    raise AssertionError("실패 주입 미실행")


def empty():
    from evennia.accounts.models import AccountDB
    from world.world_format import assert_fresh

    assert_fresh()
    assert list(AccountDB.objects.values_list("pk", "is_superuser")) == [(1, True)]
    print("T05 관리자 1, READY·실물·번호 0")


def characters(credentials, create):
    from django.conf import settings
    from evennia.utils.create import create_account
    from evennia.utils.dbserialize import deserialize
    from server.conf.smoke_startstop import owned_items
    from typeclasses.explorers import Explorer
    from world.bootstrap import get_room
    from world.content.item_mapping import STARTER_EQUIPMENT
    from world.quests import current_hint

    flags = {"radio_tower": "started record_read generator_fixed boss_defeated claimed",
             "deep_jungle": "started watch_marked road_marked gate_open boss_defeated claimed"}
    if settings.PRIMAL_SMOKE_CONTENT == "probe":
        flags["probe"] = "started claimed"
    expected = {key: dict.fromkeys(keys.split(), False) for key, keys in flags.items()}
    records = []
    for index, (name, password) in enumerate(credentials[:2]):
        if create:
            account = create_account(name, email="", password=password, typeclass=settings.BASE_ACCOUNT_TYPECLASS,
                                     permissions=settings.PERMISSION_ACCOUNT_DEFAULT)
            character, errors = account.create_character(location=get_room("staging_room"), home=get_room("dock"))
            assert character and not errors
        else:
            character = Explorer.objects.get(db_key=name)
            expected["radio_tower"]["started"] = index == 0
        raw = deserialize(character.db.profile)
        assert raw["version"] == 14 and raw["quests"] == expected
        assert character.db.equipment_backend == "item_entities" and "inventory" not in raw
        items = owned_items(character)
        assert sorted(row["definition"] for row in items.values()) == sorted([*STARTER_EQUIPMENT, "bandage"])
        assert character.profile()["inventory"]["bandage"] == 3
        assert current_hint(character.profile_snapshot())
        assert raw == deserialize(character.db.profile)
        records.append([character.pk, items])
    assert records[0][0] != records[1][0] and records[0][1].keys().isdisjoint(records[1][1])
    print("T07 T08 T09", len(flags), "v14", [r[0] for r in records])
    return records


def history(name):
    from copy import deepcopy

    from django.db import transaction
    from evennia.utils.dbserialize import deserialize
    from typeclasses.explorers import Explorer
    from world.quests import current_hint

    character = Explorer.objects.get(db_key=name)
    with transaction.atomic():
        profile = character.profile()
        tower, jungle = (profile["quests"][key] for key in ("radio_tower", "deep_jungle"))
        tower["claimed"] = True
        for started, claimed in ((False, False), (True, False), (True, True)):
            jungle.update(started=started, boss_defeated=True, claimed=claimed)
            expected = deepcopy(profile["quests"])
            assert not any(jungle[k] for k in ("watch_marked", "road_marked", "gate_open"))
            character.save_profile(profile)
            saved = deserialize(character.db.profile)
            assert saved["quests"] == profile["quests"] == expected
            for read in (character.profile, character.profile_snapshot):
                snapshot = read()
                assert snapshot["quests"] == expected
                hint = current_hint(snapshot)
                if claimed and "probe" in snapshot["quests"]:
                    assert "검사 안내원" in hint
                assert deserialize(character.db.profile) == saved
        transaction.set_rollback(True)
    print("T32 미수락 처치·보고 가능·완료 보존")


def move(actors):
    from world.bootstrap import get_room
    from world.multiplayer import world_change
    from world.selection_numbers.api import descriptor, number_for
    from world.selection_numbers.models import NumberScope

    def counter(room):
        return NumberScope.objects.get(scope_id=f"room:{room.pk}", group_id="actor:scavenger").next_number

    def relocate(actor, room):
        with world_change():
            actor.location = room
            actor.hp = 7

    probe = get_room("probe")
    pair = [actors[key] for key in ("probe:scavenger", "probe:second")]
    numbered = {number_for(descriptor(a).reference): a for a in pair}
    assert set(numbered) == {1, 2} and counter(probe) == 3
    other = next(a for a in actors.values() if a.actor_id == "scavenger" and a.location != probe)
    origin = other.location
    relocate(other, probe)
    assert counter(origin) == 1 and number_for(descriptor(other).reference) == 3
    relocate(other, get_room("dock"))
    assert counter(probe) == 4
    print("T47 T50 {1,2} next 3 → 4, 빈 그룹 1", other.pk, other.location.pk, other.hp)


def audit(initial):
    from django.conf import settings
    from evennia.objects.models import ObjectDB
    from server.conf.at_initial_setup import prepare_world
    from world.actions.manifest import get_index
    from world.bootstrap import runtime_world_issues
    from world.content import QUESTS, REGIONS, REGISTRY, ROOMS
    from world.content_selection import selected_regions
    from world.map_metadata import catalog
    from world.selection_numbers import api
    from world.selection_numbers.models import NumberScope, SelectionNumber
    from world.world_format import require_ready

    probe = settings.PRIMAL_SMOKE_CONTENT == "probe"
    assert tuple(REGIONS) == selected_regions()
    sizes = (len(REGIONS), len(ROOMS), len(catalog().sheets), len(REGISTRY.spawns), len(QUESTS))
    assert sizes == ((4, 68, 9, 41, 3) if probe else (3, 67, 8, 37, 2)), sizes
    marker = require_ready(runtime_world_issues)
    assert marker.db.version == 1
    if initial:
        assert not runtime_world_issues(installing=True)
        api.verify_initial()
    else:
        assert prepare_world().pk == marker.pk
    assert not api.verify()
    actors = {a.spawn_id: a for a in ObjectDB.objects.filter(db_tags__db_category="primal_actor_spawn")}
    assert actors.keys() == REGISTRY.spawns.keys()
    print("T01 T02 T03 T06 T38", sizes, marker.db.world_id, settings.DATABASES["default"]["NAME"])
    managed = ObjectDB.objects.filter(db_tags__db_category__in=(
        "primal_zone_room", "primal_zone_exit", "primal_actor_spawn", "primal_interactable"))
    index = get_index()
    assert index.actions and index.bindings
    return actors, {
        "world": marker.db.world_id,
        "objects": sorted(managed.values_list("pk", "db_tags__db_key", "db_typeclass_path",
                                              "db_location_id", "db_home_id", "db_destination_id")),
        "hp": sorted((a.pk, a.hp) for a in actors.values() if a.supports_shared_combat),
        "numbers": sorted(SelectionNumber.objects.values_list("kind", "identity", "scope_id", "number")),
        "next": sorted(NumberScope.objects.values_list("pk", "scope_id", "group_id", "next_number")),
        "actions": sorted(index.actions), "bindings": sorted(index.bindings),
    }


def crossed():
    from django.conf import settings
    from server.conf.at_initial_setup import prepare_world
    from world.bootstrap import runtime_world_issues
    from world.rules import RuleError
    from world.world_format import require_ready

    issues = runtime_world_issues()
    missing = settings.PRIMAL_SMOKE_CONTENT == "probe"
    reason = "Room 누락: probe" if missing else "Room 정체성 불일치"
    assert any(reason in issue for issue in issues), issues
    for check in (lambda: require_ready(runtime_world_issues), prepare_world):
        try:
            check()
        except RuleError as error:
            assert "무결성" in str(error)
        else:
            raise AssertionError("교차 구성 사본 기동 허용")
    print("T04 교차 사본 거부", reason)


def damaged():
    from django.core.exceptions import ValidationError
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    from evennia import search_tag
    from server.conf.at_initial_setup import prepare_world
    from world.bootstrap import get_room, runtime_world_issues
    from world.multiplayer import world_change
    from world.rules import RuleError
    from world.selection_numbers.api import verify, verify_initial
    from world.selection_numbers.models import NumberScope
    from world.world_format import require_ready

    scope = NumberScope.objects.get(scope_id=f"room:{get_room('probe').pk}", group_id="actor:scavenger")
    assert scope.next_number == 3
    scope.next_number = 99
    scope.save()
    assert not verify()
    try:
        verify_initial()
    except ValidationError as error:
        assert "최초 번호 이력" in str(error)
    else:
        raise AssertionError("99 허용")
    print("T50 최초 99 거부")

    boss = search_tag("jungle_nest:jungle_apex", category="primal_actor_spawn")[0]
    guide = search_tag("probe:guide", category="primal_actor_spawn")[0]
    with world_change():
        boss.location = get_room("jungle_edge")
        guide.location = get_room("dock")
        guide.tags.add("extra", category="primal_interactable")
        get_room("probe").tags.remove("probe", category="primal_zone_room")
    with CaptureQueriesContext(connection) as captured:
        issues = runtime_world_issues()
        for text in ("위치 이탈: jungle_nest:jungle_apex", "위치 이탈: probe:guide",
                     "시설 초과: extra", "Room 누락: probe"):
            assert any(text in issue for issue in issues), issues
        for check in (lambda: require_ready(runtime_world_issues), prepare_world):
            try:
                check()
            except RuleError as error:
                assert "무결성" in str(error)
            else:
                raise AssertionError("손상 월드 허용")
    assert not [q for q in captured if q["sql"].startswith(("INSERT", "DELETE", "UPDATE", "REPLACE"))]
    print("T04 T47 고정 위치 이탈·초과·누락 거부, 쓰기 0")


def main(mode):
    initialize(mode == "schema")
    if mode == "schema":
        empty()
    elif mode in ("create", "number", "delivery"):
        empty()
        install(mode)
    elif mode == "crossed":
        crossed()
    elif mode == "damage":
        damaged()
    elif mode == "history":
        history(json.load(sys.stdin)[0][0])
    elif mode == "initial":
        from django.core.management import call_command
        from evennia.server.models import ServerConfig

        audit(True)
        players = characters(json.load(sys.stdin), True)
        _, record = audit(False)
        record["players"] = players
        call_command("collectstatic", interactive=False, verbosity=0)
        ServerConfig.objects.conf("last_initial_setup_step", "done")
        print(json.dumps(record))
    else:
        actors, record = audit(False)
        if mode == "move":
            move(actors)
            _, record = audit(False)
        record["players"] = characters(json.load(sys.stdin), False)
        print(json.dumps(record))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "schema")
