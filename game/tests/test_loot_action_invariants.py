"""실제 Loot Action의 권리·안정 참조·원자적 지급 회귀. 격리 SQLite만 사용한다."""

from copy import deepcopy
from dataclasses import replace
from unittest.mock import patch

from server.conf.primal_inputfuncs import pz_action
from typeclasses.parties import create_party, invite, respond
from world import loot_service
from world.actions.gateway import ResultStatus, execute
from world.actions.loot_presentation import source_controls
from world.actions.manifest import compiled, get_index
from world.actions.presentation import reference_json
from world.actions.resolver import dispatch_text
from world.item_entities import api
from world.item_entities.models import ItemEntity, ItemSequence
from world.loot_entities.models import CurrencyLoot, CurrencyLootShare, LootClaim
from world.multiplayer import world_change
from world.selection_numbers.api import descriptor, number_for, records_for
from world.selection_numbers.models import NumberScope, SelectionNumber

from tests.loot_entity_fixture import NativeLootTest


class LootActionInvariantTests(NativeLootTest):
    def setUp(self):
        super().setUp()
        compiled.cache_clear()
        self.index = get_index()
        self.sessions = {player.pk: self.connect_character(player) for player in (self.char1, self.char2)}
        self.output = {player.pk: self.enterContext(patch.object(player, "msg"))
                       for player in (self.char1, self.char2)}
        # 고정 기한의 권리를 실제 Gateway/도메인에서 같은 시각에 판정한다.
        for module in ("typeclasses.loot", "world.actions.gateway", "world.lifecycle",
                       "world.actions.loot_resolution", "world.actions.loot_services"):
            self.enterContext(patch(f"{module}.time", return_value=100))
        self.verb = next(verb.id for verb in self.index.verbs.values() if verb.key == "가져")

    def tearDown(self):
        compiled.cache_clear()
        super().tearDown()

    def invocation(self, argument="시체에서 모두", player=None):
        return dispatch_text(player or self.char1, self.index, self.verb, argument, "가져")

    def run_action(self, invocation, player=None):
        player = player or self.char1
        return execute(player, self.sessions[player.pk], invocation, self.index)

    def payload(self, invocation, request_id="loot-invariant"):
        return {"action_id": invocation.action_id, "variant": invocation.variant_id,
                "roles": {name: [reference_json(ref) for ref in refs] for name, refs in invocation.roles},
                "arguments": dict(invocation.arguments), "request_id": request_id}

    def state(self):
        from typeclasses.loot import DroppedLoot

        return ([list(model.objects.order_by("pk").values())
                 for model in (ItemEntity, LootClaim, CurrencyLoot, CurrencyLootShare)],
                [(player.pk, deepcopy(dict(player.profile()))) for player in (self.char1, self.char2)],
                ItemSequence.objects.filter(pk=1).values_list("last_value", flat=True).first(),
                list(DroppedLoot.objects.values_list("pk", flat=True)),
                deepcopy(list(self.source.db.entries or [])),
                list(SelectionNumber.objects.order_by("pk").values()),
                list(NumberScope.objects.order_by("pk").values()))

    def currency(self, *, shares=None, quantity=20, deadline=300):
        return loot_service.create_currency(self.source, quantity,
                                            shares={self.char1: 10, self.char2: 10} if shares is None else shares,
                                            reserved_player=self.char1, protection_until=deadline)

    def balances(self):
        return tuple(player.profile()["credits"] for player in (self.char1, self.char2))

    def public_errors(self, command=None, payload=None):
        """실제 공개 어댑터가 출력한 오류만 비교하고 Prompt는 별도로 보존한다."""
        output = self.output[self.char2.pk]
        output.reset_mock()
        if command is not None:
            completed = []
            self.char2.execute_cmd(command, session=self.sessions[self.char2.pk]).addCallback(
                lambda _: completed.append(True))
            self.assertEqual(completed, [True])
        else:
            pz_action(self.sessions[self.char2.pk], payload)
        self.assertFalse([call for call in output.call_args_list if call.kwargs.get("kind") == "event"])
        return [str(call.args[0]) for call in output.call_args_list if call.kwargs.get("kind") == "error"]

    def test_private_item_public_name_and_number_match_absent_without_side_effects(self):
        from time import time

        item = self.loot_item(quantity=7, deadline=time() + 300)
        reference = descriptor(item).reference
        before = self.state()
        responses = [self.public_errors(command=f"시체에서 {query} 가져")
                     for query in ("권총탄", "없는부품", "권총탄 1", "권총탄 999",
                                   "권총탄 모두", "없는부품 모두")]
        self.assertEqual(self.state(), before)
        self.output[self.char1.pk].assert_not_called()
        self.char1.push_state.assert_not_called()
        self.char2.push_state.assert_not_called()
        self.assertEqual(number_for(reference), 1)
        self.assertTrue(all(responses))
        self.assertEqual(responses, [responses[0]] * 6)

    def test_private_currency_public_number_matches_absent_without_side_effects(self):
        from time import time

        self.currency(shares={self.char1: 20}, deadline=time() + 300)
        before = self.state()
        responses = [self.public_errors(command=f"시체에서 {query} 집")
                     for query in ("칩 1", "칩 999", "20칩", "999칩")]
        self.assertEqual(self.state(), before)
        self.output[self.char1.pk].assert_not_called()
        self.assertTrue(all(responses))
        self.assertEqual(responses, [responses[0]] * 4)

    def test_private_web_references_match_absent_for_items_and_currency(self):
        from time import time
        from uuid import uuid4

        from world.actions.gateway import from_web

        item = self.loot_item(quantity=7, deadline=time() + 300)
        currency = self.currency(shares={self.char1: 20}, deadline=time() + 300)
        before = self.state()
        for query, row in (("권총탄 1", item), ("칩 1", currency)):
            selected = self.invocation(f"시체에서 {query}")
            roles = dict(selected.roles)
            reference = roles["subject"][0]
            missing = replace(reference, identity=str(uuid4()) if row is item else "999999999")
            absent = replace(selected, roles=tuple((name, (missing,) if name == "subject" else refs)
                                                  for name, refs in selected.roles))
            results, public = [], []
            for counter, invocation in enumerate((selected, absent)):
                payload = self.payload(invocation, f"private-{query}-{counter}")
                results.append(self.run_action(from_web(payload, self.index), self.char2))
                public.append(self.public_errors(payload=payload))
            self.assertEqual([result.status for result in results], [ResultStatus.REFUSED] * 2)
            self.assertEqual(self.state(), before)
            self.output[self.char1.pk].assert_not_called()
            self.assertEqual(results[0].messages, results[1].messages)
            self.assertTrue(all(public))
            self.assertEqual(public[0], public[1])
            self.assertNotIn(str(row.pk), str(public))

    def test_mixed_private_number_never_falls_back_to_accessible_entry(self):
        from time import time

        private = self.loot_item(quantity=7, deadline=time() + 300)
        accessible = self.loot_item(quantity=3, deadline=99)
        loot_service.reconcile_claims(self.source, now=100)
        refs = [descriptor(item).reference for item in (private, accessible)]
        before = self.state()
        denied = self.public_errors(command="시체에서 권총탄 1 가져")
        absent = self.public_errors(command="시체에서 권총탄 999 가져")
        exact = self.public_errors(command='시체에서 "9mm 권총탄" 1 가져')
        self.assertEqual(self.state(), before)
        self.assertEqual([number_for(ref) for ref in refs], [1, 2])
        self.assertTrue(denied)
        self.assertEqual(denied, absent)
        self.assertEqual(exact, denied)
        result = self.run_action(self.invocation("시체에서 권총탄 2", self.char2), self.char2)
        self.assertEqual(result.status, ResultStatus.SUCCESS)
        accessible.refresh_from_db()
        private.refresh_from_db()
        self.assertEqual((private.quantity, accessible.quantity), (7, 2))
        self.assertEqual(ItemEntity.objects.get(owner_object=self.char2).quantity, 1)

    def test_default_uses_same_public_entry_when_private_first_entry_exists_or_is_absent(self):
        from time import time

        private = self.loot_item(quantity=7, deadline=time() + 300)
        public = self.loot_item(quantity=3, deadline=99)
        later = self.loot_item(quantity=5, deadline=99)
        reference = descriptor(public).reference
        output = self.output[self.char2.pk]

        def take_default():
            invocation = self.invocation("시체에서 권총탄", self.char2)
            self.assertEqual(dict(invocation.roles)["subject"], (reference,))
            output.reset_mock()
            completed = []
            self.char2.execute_cmd("시체에서 권총탄 가져", session=self.sessions[self.char2.pk]).addCallback(
                lambda _: completed.append(True))
            self.assertEqual(completed, [True])
            self.assertFalse([call for call in output.call_args_list if call.kwargs.get("kind") == "error"])
            public_output = [str(call.args[0]) for call in output.call_args_list
                             if call.args and "챙겼다" in str(call.args[0])]
            self.assertTrue(public_output)
            return public_output

        with_private = take_default()
        private.refresh_from_db()
        public.refresh_from_db()
        self.assertEqual((private.quantity, public.quantity), (7, 2))
        LootClaim.objects.filter(item_entity=private).delete()
        api.delete_item(private)
        self.assertEqual(take_default(), with_private)
        public.refresh_from_db()
        later.refresh_from_db()
        self.assertEqual((public.quantity, later.quantity), (1, 5))
        self.assertEqual(ItemEntity.objects.get(owner_object=self.char2).quantity, 2)

    def test_private_alias_collision_and_numeric_name_do_not_change_public_errors(self):
        from time import time

        from world.content import ITEMS

        definitions = {name: {**deepcopy(ITEMS["ammo_9"]), "name": label, "aliases": ["비공개별칭"]}
                       for name, label in (("hidden_a", "숨김부품 2"), ("hidden_b", "다른숨김부품"))}
        with patch.dict(ITEMS, definitions):
            for identity in definitions:
                self.loot_item(identity, quantity=7, deadline=time() + 300)
            before = self.state()
            absent = self.public_errors(command="시체에서 없는부품 가져")
            alias = self.public_errors(command="시체에서 비공개별칭 가져")
            self.assertEqual(alias, absent)
            malformed = [self.public_errors(command=f"시체에서 {query} 가져")
                         for query in ("숨김부품 2 3", "없는부품 2 3")]
            self.assertTrue(all(malformed))
            self.assertEqual(malformed[0], malformed[1])
            self.assertNotEqual(malformed[0], absent)
            self.assertEqual(self.state(), before)

    def test_all_private_alias_collision_has_same_public_payout_as_absence(self):
        from world.actions.gateway import emit
        from world.content import ITEMS

        definitions = {
            "public_part": {**deepcopy(ITEMS["ammo_9"]), "name": "공개부품A", "aliases": ["회수시험부품"]},
            "private_part": {**deepcopy(ITEMS["ammo_9"]), "name": "비공개부품B", "aliases": ["회수시험부품"]},
        }
        query = "시체에서 회수시험부품 모두"
        output = self.output[self.char2.pk]

        def take():
            output.reset_mock()
            completed = []
            with patch("commands.action_command.emit", wraps=emit) as delivery:
                self.char2.execute_cmd(f"{query} 가져", session=self.sessions[self.char2.pk]).addCallback(
                    lambda _: completed.append(True))
            self.assertEqual(completed, [True])
            errors = [str(call.args[0]) for call in output.call_args_list if call.kwargs.get("kind") == "error"]
            payout = [str(call.args[0]) for call in output.call_args_list
                      if call.args and "챙겼다" in str(call.args[0])]
            return errors, payout, delivery.call_args

        with patch.dict(ITEMS, definitions):
            public = self.loot_item("public_part", quantity=3, deadline=99)
            private = self.loot_item("private_part", quantity=7)
            private_ref = descriptor(private).reference
            first_ref = descriptor(public).reference
            self.assertEqual(number_for(private_ref), number_for(first_ref))
            protected = take()
            private.refresh_from_db()
            self.assertEqual((private.quantity, private.owner_object_id), (7, self.source.pk))
            self.assertEqual(number_for(private_ref), 1)
            LootClaim.objects.filter(item_entity=private).delete()
            api.delete_item(private)

            if not ItemEntity.objects.filter(pk=public.pk, owner_object=self.source).exists():
                public = self.loot_item("public_part", quantity=3, deadline=99)
            second_ref = descriptor(public).reference
            absent = take()
            self.assertEqual(protected[:2], absent[:2])
            self.assertEqual(absent[0], [])
            self.assertEqual(len(absent[1]), 1)
            for result, reference in ((protected, first_ref), (absent, second_ref)):
                invocation, action_result = result[2].args[-2:]
                self.assertEqual(dict(invocation.roles)["subject"], (reference,))
                self.assertEqual(action_result.status, ResultStatus.SUCCESS)
            self.assertEqual(ItemEntity.objects.get(owner_object=self.char2, definition_id="public_part").quantity, 6)

    def test_all_preserves_public_ambiguity_and_excludes_private_only_matches(self):
        from world.content import ITEMS

        definitions = {
            "all_a": {**deepcopy(ITEMS["ammo_9"]), "name": "공개부품A", "aliases": ["회수시험부품"]},
            "all_b": {**deepcopy(ITEMS["ammo_9"]), "name": "공개부품B", "aliases": ["회수시험부품"]},
            "all_hidden": {**deepcopy(ITEMS["ammo_9"]), "name": "회수시험부품",
                           "aliases": ["비공개전용별칭"]},
        }
        command = "시체에서 회수시험부품 모두 가져"
        with patch.dict(ITEMS, definitions):
            first = self.loot_item("all_a", quantity=3, deadline=99)
            second = self.loot_item("all_b", quantity=4, deadline=99)
            ambiguous = self.public_errors(command=command)
            self.assertEqual(ambiguous, ["서로 다른 선택 그룹의 별칭이 겹칩니다. 실제 이름을 지정하세요."])
            private = self.loot_item("all_hidden", quantity=9)
            loot_service.reconcile_claims(self.source, now=100)
            before = self.state()
            self.assertEqual(self.public_errors(command=command), ambiguous)
            self.assertEqual(self.public_errors(command="시체에서 비공개전용별칭 모두 가져"),
                             self.public_errors(command="시체에서 없는부품 모두 가져"))
            self.assertEqual(self.state(), before)

            LootClaim.objects.filter(item_entity=second).delete()
            api.delete_item(second)
            same_group = self.loot_item("all_a", quantity=2, deadline=99)
            invocation = self.invocation("시체에서 회수시험부품 모두", self.char2)
            self.assertEqual(dict(invocation.roles)["subject"],
                             (descriptor(first).reference, descriptor(same_group).reference))
            self.assertEqual(self.run_action(invocation, self.char2).status, ResultStatus.SUCCESS)
            private.refresh_from_db()
            self.assertEqual((private.quantity, private.owner_object_id), (9, self.source.pk))
            self.assertEqual(ItemEntity.objects.get(owner_object=self.char2, definition_id="all_a").quantity, 5)

    def test_authorized_quantity_error_and_success_keep_domain_behavior(self):
        row = self.currency(shares={self.char1: 20})
        before = self.state()
        refused = self.run_action(self.invocation("시체에서 21칩"))
        self.assertEqual(refused.status, ResultStatus.REFUSED)
        self.assertEqual(refused.messages, ("원래 대상의 수량이 부족합니다.",))
        self.assertEqual(self.state(), before)
        self.assertEqual(self.run_action(self.invocation("시체에서 5칩")).status, ResultStatus.SUCCESS)
        row.refresh_from_db()
        self.assertEqual(row.quantity, 15)

    def test_index_uses_static_name_and_group_when_protected_entries_appear(self):
        from world.content import ITEMS
        from world.targets import exact_selector

        base = deepcopy(ITEMS["ammo_9"])
        definitions = {
            "index_public": {**base, "name": "공개부품", "aliases": ["공개별칭", "공유별칭", "우선부품"]},
            "index_alias": {**base, "name": "별도부품", "aliases": ["공유별칭"]},
            "index_canonical": {**base, "name": "우선부품", "aliases": []},
            "index_shared_a": {**base, "name": "공유그룹 A", "aliases": [], "selection_group_id": "test:shared"},
            "index_shared_b": {**base, "name": "공유그룹 B", "aliases": [], "selection_group_id": "test:shared"},
        }
        with patch.dict(ITEMS, definitions):
            public = self.loot_item("index_public", quantity=3, deadline=99)
            sibling = self.loot_item("index_shared_b", quantity=4, deadline=99)
            loot_service.reconcile_claims(self.source, now=100)
            public_ref = descriptor(public).reference
            public_number = number_for(public_ref)
            sibling_number = number_for(descriptor(sibling).reference)
            denied = [f"공유별칭 {public_number}", f"우선부품 {public_number}", f"공유그룹 A {sibling_number}"]
            allowed = [f"{name} {public_number}" for name in ("공개부품", "공개별칭", "index_public")]
            allowed.append(exact_selector("공개부품", public_number))

            def observe():
                before = self.state()
                errors = [self.public_errors(command=f"시체에서 {query} 가져") for query in denied]
                self.assertEqual(errors, [["지금 선택할 수 없는 전리품입니다."]] * len(denied))
                self.assertEqual(self.state(), before)
                refs = [dict(self.invocation(f"시체에서 {query}", self.char2).roles)["subject"] for query in allowed]
                self.assertEqual(refs, [(public_ref,)] * len(allowed))
                return errors, refs, number_for(public_ref)

            absent = observe()
            protected = [self.loot_item(identity, quantity=7) for identity in ("index_alias", "index_canonical")]
            self.assertEqual(observe(), absent)

            def reversed_item_aliases(entity):
                record = descriptor(entity)
                if record and isinstance(entity, ItemEntity):
                    return replace(record, aliases=tuple(reversed(record.aliases)))
                return record

            with patch("world.actions.loot_resolution.descriptor", side_effect=reversed_item_aliases):
                self.assertEqual(observe(), absent)

            selected = self.invocation(f"시체에서 공개별칭 {public_number}", self.char2)
            self.assertEqual(self.run_action(selected, self.char2).status, ResultStatus.SUCCESS)
            for item, expected in [(public, 2), (sibling, 4), *((item, 7) for item in protected)]:
                item.refresh_from_db()
                self.assertEqual((item.quantity, item.owner_object_id), (expected, self.source.pk))

    def test_presented_command_tracks_catalog_changes_and_dispatches_exact_reference(self):
        from world.content import ITEMS

        item = self.loot_item(quantity=3)
        conflict = deepcopy(ITEMS[item.definition_id])
        conflict["name"] = "계측용 별도 품목"
        conflict["selection_group_id"] = "test:loot-conflict"

        def observe(*, exact):
            row, = source_controls(self.char1, 100)[self.source.pk]["loot"]
            command = row["take_command"]
            self.assertTrue(command.endswith(" 가져"))
            query = command.removesuffix(" 가져")
            self.assertEqual(query.split("에서 ", 1)[1].startswith('"'), exact)
            invocation = self.invocation(query)
            actual = self.payload(invocation)
            expected = row["action"]
            self.assertEqual(actual["action_id"], expected["action_id"])
            self.assertEqual(actual["variant"], expected["variant"])
            self.assertEqual(actual["roles"], expected["roles"])
            self.assertEqual(actual["roles"]["subject"], [reference_json(descriptor(item).reference)])
            self.assertEqual(actual["arguments"]["quantity"], expected["arguments"]["quantity"])
            return command, invocation

        original, _ = observe(exact=False)
        with patch.dict(ITEMS, {"loot_conflicting_definition": conflict}):
            self.assertEqual(observe(exact=False)[0], original)
            conflict["name"] = ITEMS[item.definition_id]["name"]
            _, exact_invocation = observe(exact=True)
            identity = item.definition_id
            conflict["selection_group_id"] = ITEMS[identity].get("selection_group_id") or f"item:{identity}"
            self.assertEqual(observe(exact=False)[0], original)
            conflict["selection_group_id"] = "test:loot-conflict"
            observe(exact=True)
        self.assertEqual(observe(exact=False)[0], original)
        self.assertEqual(self.run_action(exact_invocation).status, ResultStatus.SUCCESS)
        item.refresh_from_db()
        self.assertEqual(item.quantity, 2)

    def test_public_loot_payload_excludes_internal_rights_and_keeps_zero_share_trigger(self):
        from base64 import b85decode

        from world.actions.gateway import from_web
        from world.state import multiplayer_state

        currency = self.currency(shares={self.char1: 0, self.char2: 20})
        required_private_fields = {"reserved_party", "reserved_player", "assigned_player",
                                   "protection_until", "eligible_players", "remaining_shares"}

        def public_state():
            with (patch("world.actions.loot_resolution.token_hex", return_value="a" * 32),
                  patch("django.core.signing.TimestampSigner.timestamp", return_value="1xViBB")):
                corpse = next(row for row in multiplayer_state(self.char1, 100)["corpses"]
                              if row["id"] == self.source.pk)
            for row in corpse["loot"]:
                self.assertFalse(required_private_fields.intersection(row))
            actions = [corpse["take_action"], *(row["action"] for row in corpse["loot"])]
            for action in actions:
                token = action["arguments"]["snapshot"]
                self.assertEqual(len(token), 67)
                self.assertNotIn("$", token)
                self.assertEqual(len(b85decode(token.replace(".", "$"))), 53)
            return corpse

        original = public_state()
        hidden = api.create_item("ammo_9", quantity=7, location_kind="corpse_loot", owner_object=self.source)
        loot_service.create_claim(hidden, reserved_player=self.char2, assigned_player=self.char2, protection_until=300)
        self.assertEqual(public_state(), original)
        # 공개 합계와 배정 표시가 같아도 내부 지분의 상세 값은 공개되지 않는다.
        shares = currency.shares.order_by("remaining_amount")
        self.assertEqual(list(shares.values_list("remaining_amount", flat=True)), [0, 20])
        action = source_controls(self.char1, 100)[self.source.pk]["loot"][0]["action"]
        self.assertEqual(action["roles"]["subject"][0]["identity"], str(currency.pk))
        invocation = from_web({**action, "request_id": "opaque-loot-rights"}, self.index)
        balances = self.balances()
        self.assertEqual(self.run_action(invocation).status, ResultStatus.SUCCESS)
        self.assertEqual(self.balances(), (balances[0], balances[1] + 1))
        hidden.refresh_from_db()
        self.assertEqual((hidden.quantity, hidden.owner_object_id), (7, self.source.pk))

    def test_loot_token_does_not_reveal_another_players_party_dissolution(self):
        from base64 import b85decode, b85encode
        from types import SimpleNamespace

        from django.core import signing
        from world.actions.gateway import from_web
        from world.actions.loot_resolution import SALT
        from world.state import multiplayer_state

        party = create_party(self.char2, now=100)
        invite(self.char2, self.char1, now=100)
        respond(self.char1, True, now=100)
        item = self.loot_item(party=party, assigned=self.char1)
        party.remove_member(self.char1, now=100)

        def observe():
            state = multiplayer_state(self.char1, 100)
            corpse, = state["corpses"]
            token = corpse["loot"][0]["action"]["arguments"]["snapshot"]

            def without_tokens(value):
                if isinstance(value, dict):
                    return {key: without_tokens(child) for key, child in value.items() if key != "snapshot"}
                if isinstance(value, list):
                    return [without_tokens(child) for child in value]
                return value

            return without_tokens(state), token

        issued_at = 1_795_620_430
        with patch.object(signing, "time", SimpleNamespace(time=lambda: issued_at)):
            before, previous = observe()
            same_public_state, repeated = observe()
            self.assertEqual(before, same_public_state)
            party.remove_member(self.char2, now=100)
            self.assertIsNone(LootClaim.objects.get(item_entity=item).reserved_party_id)
            after, current = observe()
        self.assertEqual(before, after)
        raw_tokens = tuple(b85decode(token.replace(".", "$")) for token in (previous, repeated, current))
        self.assertEqual(len({raw[:16] for raw in raw_tokens}), 3)
        self.assertEqual(len({raw[21:] for raw in raw_tokens}), 3)

        before_payout = self.state()
        action = after["corpses"][0]["loot"][0]["action"]
        previous_format = signing.dumps(f"{'a' * 32}.{'b' * 64}", salt=SALT, compress=True)
        raw = raw_tokens[-1]
        tampered = b85encode(raw[:-1] + bytes((raw[-1] ^ 1,))).decode("ascii").replace("$", ".")
        invalid = "전리품 선택이 만료되었거나 수량·권리가 바뀌었습니다. 다시 확인하세요."
        expired = "전리품 선택이 만료되었습니다. 다시 확인하세요."
        for request, token, message in (
            ("stale", previous, invalid),
            ("tampered-signature", tampered, invalid),
            ("malformed", current + "x", expired),
            ("previous-format", previous_format, expired),
        ):
            payload = {**action, "arguments": {**action["arguments"], "snapshot": token}, "request_id": request}
            with patch.object(signing, "time", SimpleNamespace(time=lambda: issued_at + 1)):
                result = self.run_action(from_web(payload, self.index))
            self.assertEqual(result.status, ResultStatus.REFUSED)
            self.assertEqual(result.messages, (message,))
            self.assertEqual(self.state(), before_payout)
        payload = {**action, "arguments": {**action["arguments"], "snapshot": current}, "request_id": "fresh"}
        with patch.object(signing, "time", SimpleNamespace(time=lambda: issued_at + 301)):
            for request, token in (("expired-unchanged", current), ("expired-changed", previous)):
                expired_payload = {**action, "arguments": {**action["arguments"], "snapshot": token},
                                   "request_id": request}
                result = self.run_action(from_web(expired_payload, self.index))
                self.assertEqual((result.status, result.messages), (ResultStatus.REFUSED, (invalid,)))
                self.assertEqual(self.state(), before_payout)
        with patch.object(signing, "time", SimpleNamespace(time=lambda: issued_at + 300)):
            self.assertEqual(self.run_action(from_web(payload, self.index)).status, ResultStatus.SUCCESS)

    def test_large_ground_loot_payload_fits_existing_gateway_limit(self):
        from json import dumps
        from types import SimpleNamespace
        from uuid import UUID

        from world.actions.gateway import from_web
        from world.actions.loot_presentation import payload
        from world.actions.schema import ReferenceKind, TargetReference
        from world.rules import RuleError

        # The references match the layout of the reproduced 1,393-source fixture.
        caller, now = self.char1, 100
        sources, entries, valid, selections = {}, {}, set(), []
        for pk in range(9, 1402):
            source_ref = TargetReference(ReferenceKind.OBJECT, str(pk), "room:1")
            if pk < 1387:
                identity = pk - 7
                entry = loot_service.LootEntrySnapshot("currency", "credits", 1, currency_id=identity)
                entry_ref = TargetReference(ReferenceKind.CURRENCY, str(identity), "ground:1")
            else:
                identity = UUID(int=pk)
                entry = loot_service.LootEntrySnapshot("item", "bandage", 1, item_id=identity)
                entry_ref = TargetReference(ReferenceKind.LOOT, str(identity), "ground:1")
            sources[pk] = SimpleNamespace(reference=source_ref)
            entries[pk, entry] = SimpleNamespace(reference=entry_ref)
            valid.update((source_ref, entry_ref))
            selections.append((SimpleNamespace(pk=pk), entry))
        display = SimpleNamespace(caller=caller, now=now, sources=sources, entry_records=entries, valid=valid,
                                  party=None, recipients={})

        action = {**payload(caller, selections, now=now, display=display), "request_id": "1795620430123-2000"}
        invocation = from_web(action, self.index)
        self.assertEqual(tuple(len(refs) for _, refs in invocation.roles), (1393, 1393, 1393))
        self.assertEqual(len(dumps(action, ensure_ascii=False).encode()), 262064)

        # Multibyte request IDs exercise the Gateway's exact byte boundary.
        action["request_id"] += "가" * 26 + "12"
        self.assertEqual(len(dumps(action, ensure_ascii=False).encode()), 262144)
        from_web(action, self.index)
        action["request_id"] += "x"
        self.assertEqual(len(dumps(action, ensure_ascii=False).encode()), 262145)
        with self.assertRaisesRegex(RuleError, "행동 요청의 형식이나 크기"):
            from_web(action, self.index)

    def test_unrelated_private_entry_preserves_accessible_alias_ambiguity(self):
        from time import time

        from world.content import ITEMS
        from world.rules import RuleError

        definitions = {name: {**deepcopy(ITEMS["ammo_9"]), "name": label, "aliases": ["공개별칭"]}
                       for name, label in (("public_a", "공개부품A"), ("public_b", "공개부품B"))}
        with patch.dict(ITEMS, definitions):
            for identity in definitions:
                api.create_item(identity, quantity=2, location_kind="corpse_loot", owner_object=self.source)
            self.loot_item(quantity=7, deadline=time() + 300)
            before = self.state()
            with self.assertRaisesMessage(RuleError, "서로 다른 선택 그룹의 별칭이 겹칩니다."):
                self.invocation("시체에서 공개별칭", self.char2)
            self.assertEqual(self.state(), before)

    def test_public_command_accepts_item_names_with_spaces_after_native_cutover(self):
        row = self.loot_item("water", quantity=2)
        completed = []
        self.char1.execute_cmd("시체에서 정제 수 집").addCallback(lambda _: completed.append(True))
        self.assertEqual(completed, [True])
        row.refresh_from_db()
        self.assertEqual(row.quantity, 1)
        self.assertEqual(ItemEntity.objects.get(location_kind="inventory").definition_id, "water")

    def test_player_rights_do_not_renumber_or_change_stable_references(self):
        first = self.loot_item(quantity=2)
        second = self.loot_item(quantity=3, assigned=self.char2)
        claim = LootClaim.objects.get(item_entity=second)
        claim.reserved_player = self.char2
        claim.save()
        refs = tuple(descriptor(item).reference for item in (first, second))
        before = self.state()
        for player in (self.char1, self.char2):
            visible = {record.reference: record.number for record in records_for(player)}
            self.assertEqual([visible[ref] for ref in refs], [1, 2])
        one = self.invocation("시체에서 권총탄 1", self.char1)
        two = self.invocation("시체에서 권총탄 2", self.char2)
        self.assertEqual(dict(one.roles)["subject"], (refs[0],))
        self.assertEqual(dict(two.roles)["subject"], (refs[1],))
        self.assertEqual(self.state(), before)
        # 선택권이 없는 1번을 2번으로 대체하거나 권한별로 번호를 앞당기지 않는다.
        self.assertEqual(self.public_errors(command="시체에서 권총탄 1 가져"),
                         ["지금 선택할 수 없는 전리품입니다."])
        self.assertEqual(self.run_action(one, self.char2).status, ResultStatus.REFUSED)
        self.assertEqual(self.state(), before)
        self.assertEqual(self.run_action(two, self.char2).status, ResultStatus.SUCCESS)
        self.assertEqual(number_for(refs[0]), 1)

    def test_zero_currency_share_retains_action_trigger_right_and_partial_split(self):
        row = self.currency(shares={self.char1: 0, self.char2: 20})
        reference = descriptor(row).reference
        before = self.balances()
        result = self.run_action(self.invocation("시체에서 5칩"))
        self.assertEqual(result.status, ResultStatus.SUCCESS)
        row.refresh_from_db()
        self.assertEqual(row.quantity, 15)
        self.assertEqual(self.balances(), (before[0], before[1] + 5))
        self.assertEqual(row.shares.get(player=self.char1).remaining_amount, 0)
        self.assertEqual(number_for(reference), 1)
        self.assertEqual(self.run_action(self.invocation("시체에서 칩 모두")).status, ResultStatus.SUCCESS)
        self.assertFalse(CurrencyLoot.objects.exists())
        self.assertFalse(CurrencyLootShare.objects.exists())
        self.assertEqual(self.balances(), (before[0], before[1] + 20))

    def test_partial_currency_invalidates_other_preselected_request(self):
        row = self.currency()
        first = self.invocation("시체에서 5칩", self.char1)
        second = self.invocation("시체에서 5칩", self.char2)
        self.assertEqual(self.run_action(first).status, ResultStatus.SUCCESS)
        before = self.state()
        self.assertEqual(self.run_action(second, self.char2).status, ResultStatus.REFUSED)
        self.assertEqual(self.state(), before)
        row.refresh_from_db()
        self.assertEqual(row.quantity, 15)

    def test_partial_item_invalidates_stale_quantity_and_keeps_source_number(self):
        row = self.loot_item(quantity=10)
        reference = descriptor(row).reference
        selected = self.invocation("시체에서 권총탄 1")
        partial = replace(selected, arguments=tuple((key, 3 if key == "quantity" else value)
                                                    for key, value in selected.arguments))
        self.assertEqual(self.run_action(partial).status, ResultStatus.SUCCESS)
        row.refresh_from_db()
        self.assertEqual((row.quantity, number_for(reference)), (7, 1))
        self.assertEqual(ItemEntity.objects.get(location_kind="inventory").quantity, 3)
        before = self.state()
        self.assertEqual(self.run_action(selected).status, ResultStatus.REFUSED)
        self.assertEqual(self.state(), before)

    def test_rights_and_share_changes_reject_preselected_request_without_payout(self):
        item = self.loot_item()
        row = self.currency()
        selected = self.invocation()
        claim = LootClaim.objects.get(item_entity=item)
        claim.assigned_player = self.char2
        claim.save()
        before = self.state()
        self.assertEqual(self.run_action(selected).status, ResultStatus.REFUSED)
        self.assertEqual(self.state(), before)
        selected = self.invocation("시체에서 칩 모두")
        first = row.shares.get(player=self.char1)
        second = row.shares.get(player=self.char2)
        first.remaining_amount = 9
        first.save()
        second.remaining_amount = 11
        second.save()
        before = self.state()
        self.assertEqual(self.run_action(selected).status, ResultStatus.REFUSED)
        self.assertEqual(self.state(), before)

    def test_party_join_leave_and_assignment_do_not_reissue_number(self):
        party = create_party(self.char1, now=100)
        row = self.loot_item(party=party, assigned=self.char1)
        reference = descriptor(row).reference
        number = number_for(reference)
        invite(self.char1, self.char2, now=100)
        respond(self.char2, True, now=100)
        selected = self.invocation("시체에서 모두", self.char2)
        party.remove_member(self.char2, now=100)
        before = self.state()
        self.assertEqual(self.run_action(selected, self.char2).status, ResultStatus.REFUSED)
        self.assertEqual(self.state(), before)
        self.assertEqual(number_for(reference), number)
        invite(self.char1, self.char2, now=100)
        respond(self.char2, True, now=100)
        self.assertEqual(self.run_action(self.invocation(player=self.char2), self.char2).status, ResultStatus.SUCCESS)
        row.refresh_from_db()
        self.assertEqual(row.owner_object_id, self.char1.pk)

    def test_expired_protection_preserves_number_and_pays_current_caller(self):
        item = self.loot_item(deadline=99)
        reference = descriptor(item).reference
        number = number_for(reference)
        result = self.run_action(self.invocation(player=self.char2), self.char2)
        self.assertEqual(result.status, ResultStatus.SUCCESS)
        item.refresh_from_db()
        self.assertEqual(item.owner_object_id, self.char2.pk)
        self.assertEqual(number, 1)

    def test_source_decay_and_deleted_entry_never_redirect_old_reference(self):
        item = self.loot_item()
        selected = self.invocation()
        old = descriptor(item).reference
        self.source.reconcile(now=200)
        item.refresh_from_db()
        self.assertNotEqual(descriptor(item).reference, old)
        before = self.state()
        self.assertEqual(self.run_action(selected).status, ResultStatus.REFUSED)
        self.assertEqual(self.state(), before)

    def test_owner_reassignment_with_same_ground_scope_rejects_source_snapshot(self):
        item = self.loot_item()
        self.source.reconcile(now=200)
        item.refresh_from_db()
        old_reference = descriptor(item).reference
        selected = self.invocation("권총탄")
        from evennia import create_object
        from typeclasses.loot import DroppedLoot

        other = create_object(DroppedLoot, key="다른 바닥 전리품", location=self.char1.location)
        loot_service.populate_source(other, [])
        with world_change():
            api.move_item_tree(item, location_kind="world_loot", owner_object=other)
        item.refresh_from_db()
        # Room ground Scope와 UUID가 동일해도 원래 Source 소유자는 다르다.
        self.assertEqual(descriptor(item).reference, old_reference)
        before = self.state()
        self.assertEqual(self.run_action(selected).status, ResultStatus.REFUSED)
        self.assertEqual(self.state(), before)

    def test_deleted_uuid_cannot_select_replacement_with_same_definition(self):
        item = self.loot_item()
        selected = self.invocation()
        original = item.pk
        loot_service.pickup(self.source, self.entry(item), self.char1, 10, now=100)
        replacement = self.loot_item()
        self.assertNotEqual(replacement.pk, original)
        before = self.state()
        self.assertEqual(self.run_action(selected).status, ResultStatus.REFUSED)
        self.assertEqual(self.state(), before)

    def test_merged_entry_uuid_rejects_stale_action_without_taking_merge_target(self):
        first = self.loot_item(deadline=99)
        second = self.loot_item(deadline=99)
        loot_service.reconcile_claims(self.source, now=100)
        selected = self.invocation("시체에서 권총탄 1")
        reference = descriptor(second).reference
        api.merge_stack(first, second)
        before = self.state()
        self.assertEqual(self.run_action(selected).status, ResultStatus.REFUSED)
        self.assertEqual(self.state(), before)
        second.refresh_from_db()
        self.assertEqual((second.quantity, number_for(reference)), (20, 2))

    def test_unique_recipient_conflict_rolls_back_other_selected_awards(self):
        from world.content import ITEMS

        definition = deepcopy(ITEMS["bandage"])
        definition.update(stackable=False, max_stack=1, unique_per_owner=True)
        with patch.dict(ITEMS, {"invariant_unique": definition}):
            self.create("invariant_unique")
            self.loot_item("water", quantity=1)
            self.loot_item("invariant_unique", quantity=1)
            selected = self.invocation()
            before = self.state()
            self.assertNotEqual(self.run_action(selected).status, ResultStatus.SUCCESS)
            self.assertEqual(self.state(), before)

    def test_missing_assigned_recipient_rejects_whole_selection(self):
        self.loot_item()
        assigned = self.loot_item("water", quantity=1, assigned=self.char2)
        selected = self.invocation()
        before = self.state()
        from world.multiplayer import object_by_id

        with patch("typeclasses.loot.object_by_id",
                   side_effect=lambda identity: None if identity == self.char2.pk else object_by_id(identity)):
            self.assertEqual(self.run_action(selected).status, ResultStatus.REFUSED)
        self.assertEqual(self.state(), before)
        assigned.refresh_from_db()
        self.assertEqual(assigned.owner_object_id, self.source.pk)

    def test_second_currency_recipient_failure_restores_item_currency_claims_and_numbers(self):
        self.loot_item()
        self.currency()
        selected = self.invocation()
        before = self.state()
        with patch.object(self.char2, "save_profile", side_effect=RuntimeError("recipient failure")):
            self.assertEqual(self.run_action(selected).status, ResultStatus.ERROR)
        self.assertEqual(self.state(), before)
        self.output[self.char1.pk].assert_not_called()
        self.output[self.char2.pk].assert_not_called()
        self.char1.push_state.assert_not_called()
        self.char2.push_state.assert_not_called()

    def test_web_request_retransmission_has_one_payout_and_one_notification(self):
        self.currency()
        payload = self.payload(self.invocation("시체에서 5칩"))
        pz_action(self.sessions[self.char1.pk], payload)
        before = self.state()
        messages = self.output[self.char1.pk].call_count
        pz_action(self.sessions[self.char1.pk], payload)
        self.assertEqual(self.state(), before)
        self.assertEqual(self.output[self.char1.pk].call_count, messages)
        self.assertEqual(self.balances(), (23, 22))

    def test_stale_web_quantity_snapshot_never_repeats_partial_payout(self):
        row = self.currency()
        payload = self.payload(self.invocation("시체에서 5칩"), "partial-first")
        pz_action(self.sessions[self.char1.pk], payload)
        before = self.state()
        pz_action(self.sessions[self.char1.pk], {**payload, "request_id": "partial-stale"})
        self.assertEqual(self.state(), before)
        row.refresh_from_db()
        self.assertEqual(row.quantity, 15)
        self.assertEqual(self.balances(), (23, 22))

    def test_simultaneous_players_share_single_server_lock_and_award_once(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        from django.db import connections

        item = self.loot_item(deadline=99)
        self.currency()
        selected = [self.invocation(player=player) for player in (self.char1, self.char2)]
        source_ref, item_ref = descriptor(self.source).reference, descriptor(item).reference
        before = sum(self.balances())
        barrier = Barrier(2)
        shared_connection = connections["default"]
        shared_connection.inc_thread_sharing()

        def attempt(player, invocation):
            # 공식 대상인 SQLite+단일 서버의 같은 연결을 실제 world_change RLock으로
            # 직렬화한다. 별도 서버/연결의 DB row-lock 동시성 검증을 주장하지 않는다.
            connections["default"] = shared_connection
            barrier.wait(timeout=10)
            return self.run_action(invocation, player).status

        try:
            with patch("world.loot_service.notify_pickup", wraps=loot_service.notify_pickup) as notify:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    pending = [pool.submit(attempt, player, invocation)
                               for player, invocation in zip((self.char1, self.char2), selected, strict=True)]
                    statuses = [future.result(timeout=20) for future in pending]
                notify.assert_called_once()
        finally:
            shared_connection.dec_thread_sharing()
        self.assertCountEqual(statuses, [ResultStatus.SUCCESS, ResultStatus.REFUSED])
        self.assertEqual(sum(self.balances()), before + 20)
        self.assertEqual(ItemEntity.objects.filter(location_kind="inventory", quantity=10).count(), 1)
        self.assertFalse(LootClaim.objects.exists())
        self.assertFalse(CurrencyLoot.objects.exists())
        self.assertFalse(CurrencyLootShare.objects.exists())
        self.assertEqual(number_for(source_ref), 1)
        self.assertIsNone(number_for(item_ref))

    def test_outer_rollback_discards_payout_notifications_and_refresh(self):
        self.loot_item()
        self.currency()
        selected = self.invocation()
        before = self.state()
        with self.assertRaises(RuntimeError), world_change():
            self.assertEqual(self.run_action(selected).status, ResultStatus.SUCCESS)
            self.output[self.char1.pk].assert_not_called()
            self.output[self.char2.pk].assert_not_called()
            self.char1.push_state.assert_not_called()
            self.char2.push_state.assert_not_called()
            raise RuntimeError("outer rollback")
        self.assertEqual(self.state(), before)
        self.output[self.char1.pk].assert_not_called()
        self.output[self.char2.pk].assert_not_called()
        self.char1.push_state.assert_not_called()
        self.char2.push_state.assert_not_called()

    def test_notifications_and_state_refresh_wait_for_outer_commit(self):
        self.loot_item()
        with world_change():
            self.assertEqual(self.run_action(self.invocation()).status, ResultStatus.SUCCESS)
            self.output[self.char1.pk].assert_not_called()
            self.char1.push_state.assert_not_called()
        self.char1.push_state.assert_called_once()
        self.output[self.char1.pk].assert_called_once()

    def test_protected_web_actions_do_not_expose_subject_or_quantity(self):
        item = self.loot_item(quantity=7)
        row = self.currency(shares={self.char1: 20})
        controls = source_controls(self.char2, now=100)[self.source.pk]
        serialized = str(controls["loot"])
        self.assertNotIn(str(item.pk), serialized)
        self.assertNotIn(str(row.pk), serialized)
        self.assertEqual(controls["loot"], [])
        self.assertIsNone(controls["take_action"])
