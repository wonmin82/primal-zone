"""시험 전용 신규 설치와 동일 DB 재기동의 읽기 전용 비교 자료."""

import json
import os
import sys

from installation_fixture import initialize

if not __debug__:
    raise SystemExit("최적화 모드에서는 인수 검사를 실행할 수 없습니다.")


def setup():
    from django.conf import settings
    from django.core.management import call_command
    from evennia.server.models import ServerConfig
    from server.conf.at_initial_setup import prepare_world
    from world.selection_numbers.api import verify_initial

    assert settings.PRIMAL_SMOKE_CONTENT == "trial"
    marker = prepare_world()
    verify_initial()
    call_command("collectstatic", interactive=False, verbosity=0)
    ServerConfig.objects.conf("last_initial_setup_step", "done")
    print("READY", marker.pk, marker.db.world_id)


def snapshot():
    from django.conf import settings
    from django.db import connection
    from evennia.accounts.models import AccountDB
    from evennia.objects.models import ObjectDB
    from evennia.utils.dbserialize import deserialize
    from server.conf.smoke_startstop import owned_items
    from smoke_snapshot import read_snapshot_transaction
    from typeclasses.explorers import Explorer
    from world.bootstrap import get_room
    from world.content import QUESTS, REGIONS, ROOMS
    from world.content_selection import selected_regions
    from world.selection_numbers import keys
    from world.selection_numbers.models import NumberScope
    from world.world_format import WorldFormat

    assert settings.PRIMAL_SMOKE_CONTENT == "trial"
    assert tuple(REGIONS) == selected_regions() and len(REGIONS) == 4 and len(ROOMS) == 70
    assert tuple(QUESTS) == ("radio_tower", "deep_jungle", "trial")
    with read_snapshot_transaction(connection):
        marker = WorldFormat.objects.get()
        assert marker.db.status == "ready"
        players = {}
        for player in Explorer.objects.all():
            if player.pk == 1:
                continue
            raw = deserialize(player.db.profile)
            assert raw["version"] == 14 and raw["quests"].keys() == QUESTS.keys()
            players[player.key] = {
                "id": player.pk, "account": AccountDB.objects.get(username=player.key).pk,
                "quests": raw["quests"], "visited": raw["visited"],
                "xp": raw["xp"], "credits": raw["credits"],
                "items": {uid: [item["definition"], item["quantity"]]
                          for uid, item in owned_items(player).items()},
            }
        managed = ObjectDB.objects.filter(db_tags__db_category__in=(
            "primal_zone_room", "primal_zone_exit", "primal_actor_spawn", "primal_interactable"))
        # Corpses and dropped loot age normally across shutdown.
        scopes = (NumberScope.objects.exclude(group_id__in=(keys.CORPSE[0], keys.ground_source("")[0]))
                  .exclude(scope_id__startswith="corpse_loot:").exclude(scope_id__startswith="ground:"))
        group = scopes.get(scope_id=f"room:{get_room('trial_gallery').pk}", group_id="actor:scavenger")
        assert sorted(group.members.values_list("number", flat=True)) == [1, 2] and group.next_number == 3
        return {
            "world": marker.db.world_id, "players": players,
            "objects": sorted(managed.values_list("pk", "db_tags__db_key", "db_typeclass_path")),
            "numbers": sorted(scopes.values_list("scope_id", "group_id", "next_number",
                                                "members__kind", "members__identity", "members__number")),
        }


def validate_request(setup_requested):
    from server.conf.smoke_support import owned_run

    run, content = owned_run()
    if content != "trial" or os.environ.get("PRIMAL_SMOKE_MODE") != "full":
        raise RuntimeError("시험 전용 full 구성만 허용합니다.")
    if setup_requested and ((run / "evennia-smoke.sqlite3").stat().st_size or
                            any((run / name).exists() for name in ("portal.pid", "server.pid"))):
        raise RuntimeError("정지한 빈 시험 DB만 설치할 수 있습니다.")


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["snapshot"]):
        raise SystemExit("사용법: trial_snapshot.py [snapshot]")
    validate_request(len(sys.argv) == 1)
    if len(sys.argv) == 1:
        initialize(True)
        setup()
    else:
        initialize(False)
        print(json.dumps(snapshot(), ensure_ascii=False))
