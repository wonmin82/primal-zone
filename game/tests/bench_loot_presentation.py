"""Native 전리품 표시 계측. scripts/dev.py test tests.bench_loot_presentation."""

import tracemalloc
from collections import Counter
from cProfile import Profile
from hashlib import sha256
from json import dumps
from pstats import Stats
from statistics import median
from time import perf_counter, process_time
from unittest.mock import patch
from uuid import UUID

from django.db import connection
from django.test import override_settings
from evennia import create_object
from typeclasses.loot import Corpse, DroppedLoot
from world import loot_service
from world.actions.loot_presentation import loot_display, source_controls
from world.item_entities.api import create_item
from world.item_entities.models import ItemEntity
from world.state import multiplayer_state

from tests.item_entity_fixture import NativeItemTest

NOW = 100
SAMPLES = 9


class LootPresentationBenchmark(NativeItemTest):
    def test_corpse_presentation(self):
        self.measure_layout("corpse", (Corpse,))

    def test_mixed_presentation(self):
        self.measure_layout("mixed", (Corpse, Corpse, DroppedLoot, DroppedLoot))

    def measure_layout(self, layout, classes):
        self.enterContext(override_settings(SECRET_KEY="loot-presentation-benchmark-fixture"))
        self.enterContext(patch("typeclasses.loot.delay"))
        self.enterContext(patch("django.core.signing.TimestampSigner.timestamp", return_value="1xViBB"))
        self.enterContext(patch("world.actions.loot_resolution.token_hex", return_value="a" * 32))
        self.enterContext(patch("world.actions.loot_presentation.time", return_value=NOW))
        sources = []
        identities = iter(UUID(int=n) for n in range(1, 1000))
        with patch.object(ItemEntity._meta.pk, "_get_default", new=lambda: next(identities)):
            for cls in classes:
                source = create_object(cls, key="계측 전리품", location=self.char1.location)
                source.db.decay_at = NOW + 100
                loot_service.populate_source(source, [])
                sources.append(source)
            if layout == "mixed":
                hidden = create_item("ammo_9", owner_object=sources[0], location_kind="corpse_loot")
                loot_service.create_claim(hidden, reserved_player=self.char2, assigned_player=self.char2,
                                          protection_until=NOW + 1)
                loot_service.create_currency(sources[1], 13, shares={self.char1: 3, self.char2: 10},
                                             reserved_player=self.char1, protection_until=NOW + 1)
            previous = 0
            for size in (1, 10, 100):
                for index in range(previous, size):
                    source = sources[index % len(sources)]
                    item = create_item("ammo_9", quantity=2, owner_object=source,
                                       location_kind="corpse_loot" if isinstance(source, Corpse) else "world_loot")
                    loot_service.create_claim(item, assigned_player=self.char1, protection_until=NOW + 1)
                previous = size
                display = loot_display(self.char1, NOW)
                first = sources[0]
                entry = display.allowed[first.pk][0]
                self.measure(layout, size, "command", lambda: display.command(first, (entry,)))
                self.measure(layout, size, "commands", lambda: [
                    display.command(source, (entry,)) for source in sources
                    for entry in display.allowed[source.pk]
                ])
                self.measure(layout, size, "controls", lambda: source_controls(self.char1, NOW))
                self.measure(layout, size, "web", lambda: multiplayer_state(self.char1, NOW))

    def measure(self, layout, size, surface, read):
        read()
        elapsed, cpu = [], []
        for _ in range(SAMPLES):
            start, cpu_start = perf_counter(), process_time()
            value = read()
            cpu.append(1000 * (process_time() - cpu_start))
            elapsed.append(1000 * (perf_counter() - start))
        queries = Counter()

        def capture(execute, sql, params, many, context):
            queries[sql, repr(params)] += 1
            return execute(sql, params, many, context)

        with connection.execute_wrapper(capture):
            read()
        writes = sum(n for (sql, _), n in queries.items()
                     if sql.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE", "REPLACE")))
        self.assertEqual(writes, 0)
        tracemalloc.start()
        try:
            read()
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        profile = Profile()
        profile.runcall(read)
        stats = Stats(profile).stats
        names = {"command", "valid_command", "select_loot", "_source_ids", "_item_index_candidates",
                 "_catalog_identity_groups", "_read_scope", "matching_records", "normalized"}
        calls = {f"{file.rsplit('/', 1)[-1]}:{name}": (row[1], round(row[3] * 1000, 3))
                 for (file, _, name), row in stats.items() if name in names}
        print("LOOT_PRESENTATION " + dumps({
            "layout": layout, "size": size, "surface": surface,
            "elapsed_ms": [round(x, 3) for x in (min(elapsed), median(elapsed), max(elapsed))],
            "cpu_ms": [round(x, 3) for x in (min(cpu), median(cpu), max(cpu))],
            "reads": sum(n for (sql, _), n in queries.items() if sql.lstrip().upper().startswith("SELECT")),
            "duplicates": sum(n - 1 for (sql, _), n in queries.items() if sql.lstrip().upper().startswith("SELECT")),
            "writes": writes, "peak_traced_bytes": peak, "calls_and_profile_ms": calls,
            "digest": sha256(dumps(value, sort_keys=True, default=str).encode()).hexdigest(),
        }, sort_keys=True), flush=True)
