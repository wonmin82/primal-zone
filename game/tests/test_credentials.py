"""실제 출입증 SSOT, owner scope, 임무/보상/sequence의 원자성."""

from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from evennia.utils.dbserialize import deserialize
from world import credential_service as credentials
from world import presentation, rules
from world.content import ITEMS, QUESTS
from world.item_entities import api
from world.item_entities.models import ItemEntity, ItemSequence
from world.item_entities.policy import TREE_OPERATION_SCOPES, definition_errors

from tests.phase5_fixture import Phase5Test


def issuer(character, quest, action="report"):
    from world.test_quest_changes import COMMANDER, GUIDE

    target = COMMANDER if quest == "radio_tower" else GUIDE
    return credentials.issuer_talk(character, quest, action, lambda: target)


class CredentialTests(Phase5Test):
    def test_existing_quest_bindings_match_report_declarations(self):
        self.assertEqual(credentials.CREDENTIAL_QUESTS, {
            data["rewards"]["credential"]: identity
            for identity, data in QUESTS.items() if data.get("rewards", {}).get("credential")
        })

    def prepare(self, quest):
        def ready(profile):
            profile["quests"]["radio_tower"].update(started=True, generator_fixed=True, boss_defeated=True)
            if quest == "deep_jungle":
                profile["quests"]["radio_tower"]["claimed"] = True
                profile["quests"][quest].update(started=True, boss_defeated=True)
        self.char1.change(ready)

    def test_definition_policy_and_database_uniqueness(self):
        for identity in credentials.CREDENTIAL_QUESTS:
            self.assertEqual(definition_errors(identity, ITEMS[identity]), [])
            row = credentials.grant_credential(self.char1, identity)
            before = self.state()
            for operation in (*TREE_OPERATION_SCOPES, "unknown"):
                if operation == "burn":
                    continue
                with self.subTest(operation=operation), self.assertRaises(ValidationError):
                    api.delete_item(row, operation=operation)
                self.assertEqual(self.state(), before)
            with self.assertRaises(IntegrityError), transaction.atomic():
                # DB 방어선을 직접 검증한다. 정상 API의 full_clean 우회는 이 fixture에만 한정한다.
                ItemEntity.objects.bulk_create([ItemEntity(definition_id=identity, sequence=row.sequence + 100000,
                    quantity=1, location_kind="inventory", owner_object=self.char1,
                    unique_scope_key=row.unique_scope_key)])

    def test_both_issuers_grant_and_reissue_without_repeating_rewards(self):
        for identity, quest in credentials.CREDENTIAL_QUESTS.items():
            with self.subTest(quest=quest):
                self.prepare(quest)
                reward = issuer(self.char1, quest)
                self.assertEqual(reward.flag, "claimed")
                self.assertEqual(reward.credential, identity)
                self.assertEqual(reward.equipment, QUESTS[quest]["rewards"]["equipment"])
                self.assertTrue(credentials.has_credential(self.char1, identity))
                self.assertNotIn(identity, self.char1.profile()["inventory"])
                self.assertIn(ITEMS[identity]["name"], presentation.inventory(self.char1.profile()))
                before = self.state()
                with self.assertRaises(rules.RuleError):
                    issuer(self.char1, quest)
                self.assertEqual(self.state(), before)
                row = next(row for row in credentials.credential_items(self.char1) if row.definition_id == identity)
                api.delete_item(row, operation="burn")
                rewards = dict(self.char1.profile())
                self.assertEqual(issuer(self.char1, quest, "reissue"), rules.QuestChange(credential=identity))
                self.assertEqual(dict(self.char1.profile()), rewards)

    def test_reward_and_credential_failures_restore_all_state(self):
        for identity, quest in credentials.CREDENTIAL_QUESTS.items():
            self.prepare(quest)
            for method in ("grant_credential", "save_profile"):
                before = self.state()
                target = patch("world.credential_service.grant_credential", side_effect=RuntimeError("grant")) if method == "grant_credential" else patch.object(self.char1, "save_profile", side_effect=RuntimeError("save"))
                with target, self.assertRaises(RuntimeError):
                    issuer(self.char1, quest)
                self.assertEqual(self.state(), before)

    def test_hidden_owner_scope_prevents_duplicate_and_read_is_read_only(self):
        row = credentials.grant_credential(self.char1, "outpost_supply_pass")
        api.move_item_tree(row, location_kind="personal_storage", owner_object=self.char1)
        before = self.state()
        self.assertEqual(credentials.grant_credential(self.char1, row.definition_id).pk, row.pk)
        self.assertTrue(credentials.has_credential(self.char1, row.definition_id))
        self.assertEqual(self.state(), before)
        self.assertEqual(ItemSequence.objects.get(pk=1).last_value, row.sequence)

    def test_original_issuer_command_grants_and_reissues(self):
        self.prepare("radio_tower")
        self.char1.location = self.rooms["dock"]
        self.assertIn("출입증", self.command("윤대장에게 보고 말"))
        api.delete_item(credentials.credential_items(self.char1)[0], operation="burn")
        self.assertIn("재발급", self.command("윤대장에게 재발급 말"))


class NativeCredentialTests(Phase5Test):
    native = True

    def test_native_quest_reward_does_not_write_legacy_inventory(self):
        self.char1.change(lambda p: p["quests"]["radio_tower"].update(started=True, generator_fixed=True, boss_defeated=True))
        issuer(self.char1, "radio_tower")
        self.assertEqual(deserialize(self.char1.db.profile)["inventory"], {})
        self.assertEqual(ItemEntity.objects.get(owner_object=self.char1, definition_id="bandage").quantity, 3)

    def test_native_quest_save_failure_restores_reward_tree_and_sequence(self):
        self.char1.change(lambda p: p["quests"]["radio_tower"].update(started=True, generator_fixed=True, boss_defeated=True))
        before = self.state()
        with patch.object(self.char1, "save_profile", side_effect=RuntimeError("save")), self.assertRaises(RuntimeError):
            issuer(self.char1, "radio_tower")
        self.assertEqual(self.state(), before)

    def test_optional_report_rewards_and_existing_equipment(self):
        from evennia import create_object
        from typeclasses.explorers import Explorer
        from world.equipment_service import use_item_entities

        quest = "radio_tower"
        rewards = QUESTS[quest]["rewards"]
        for index, keys in enumerate([(), *[(key,) for key in rewards], ("xp", "items"),
                                      ("equipment", "credential"), tuple(rewards)]):
            with self.subTest(keys=keys):
                player = create_object(Explorer, key=f"보고자{index}", location=self.rooms["dock"])
                player.db.profile = dict(rules.new_profile(), inventory={}, equipment={})
                use_item_entities(player)
                player.change(lambda p: p["quests"][quest].update(
                    started=True, generator_fixed=True, boss_defeated=True))
                if keys == tuple(rewards):
                    api.create_item(rewards["equipment"], owner_object=player, location_kind="personal_storage")
                before = player.profile_snapshot()
                selected = {k: rewards[k] for k in keys}
                with patch.dict(QUESTS[quest], rewards=selected):
                    change = issuer(player, quest)
                    with self.assertRaises(rules.RuleError):
                        issuer(player, quest)
                after = player.profile_snapshot()
                self.assertTrue(after["quests"][quest]["claimed"])
                self.assertEqual(after["xp"] - before["xp"], selected.get("xp", 0))
                self.assertEqual(after["credits"] - before["credits"], selected.get("credits", 0))
                self.assertEqual(after["inventory"].get("bandage", 0), 3 if "items" in keys else 0)
                for key in ("equipment", "credential"):
                    rows = api.items_owned_by(player).filter(definition_id=rewards[key])
                    self.assertEqual(rows.count(), int(key in keys))
                self.assertEqual(change.credential, selected.get("credential"))
                self.assertEqual(change.equipment, None if keys == tuple(rewards) else selected.get("equipment"))

    def test_failure_after_real_save_restores_profile_items_and_sequence(self):
        from world import item_inventory

        self.char1.change(lambda p: p["quests"]["radio_tower"].update(
            started=True, generator_fixed=True, boss_defeated=True))
        for obj, method in ((item_inventory, "grant"), (self.char1, "save_profile")):
            original = getattr(obj, method)

            def fail(*args, original=original, **kwargs):
                original(*args, **kwargs)
                raise RuntimeError("after write")

            before = self.state()
            with patch.object(obj, method, side_effect=fail), self.assertRaisesRegex(RuntimeError, "after write"):
                issuer(self.char1, "radio_tower")
            self.assertEqual(self.state(), before)
            self.char1.attributes.reset_cache()
            self.assertEqual(self.state(), before)

    def test_v14_completion_only_replaces_missing_pass(self):
        self.char1.change(lambda p: p["quests"]["deep_jungle"].update(claimed=True))
        before = deserialize(self.char1.db.profile)
        self.assertEqual(before["version"], 14)
        with self.assertRaises(rules.RuleError):
            issuer(self.char1, "deep_jungle")
        self.assertEqual(issuer(self.char1, "deep_jungle", "reissue"),
                         rules.QuestChange(credential="special_supply_pass"))
        with self.assertRaises(rules.RuleError):
            issuer(self.char1, "deep_jungle", "reissue")
        self.assertEqual(deserialize(self.char1.db.profile), before)
        self.assertEqual(list(api.items_owned_by(self.char1).values_list("definition_id", flat=True)),
                         ["special_supply_pass"])

    def test_repair_and_historical_gate_submission_rollback_after_persistence(self):
        from world import interactable_services as facilities

        def use(identity, operation):
            provider = self.obj(identity)
            self.char1.location = provider.location
            operation(provider, self.char1, "수리" if identity == "generator" else "조사", None)

        def interrupted(identity, operation):
            self.char1.location = self.obj(identity).location
            before = self.state()
            original = self.char1.save_profile

            def fail(profile):
                original(profile)
                raise RuntimeError("after submission")

            with patch.object(self.char1, "save_profile", side_effect=fail), self.assertRaisesRegex(
                    RuntimeError, "after submission"):
                use(identity, operation)
            self.assertEqual(self.state(), before)
            self.char1.attributes.reset_cache()
            self.assertEqual(self.state(), before)

        self.create("generator_repair_part")
        use("maintenance_log", facilities.maintenancelog)
        use("supply_cache", facilities.supplycache)
        self.assertEqual(self.char1.profile()["inventory"]["generator_repair_part"], 3)
        issuer(self.char1, "radio_tower", "accept")
        interrupted("generator", facilities.generator)
        use("generator", facilities.generator)
        self.assertEqual(self.char1.profile()["xp"], 50)
        self.assertNotIn("generator_repair_part", self.char1.profile()["inventory"])

        self.char1.change(lambda p: p["quests"]["radio_tower"].update(claimed=True))
        self.char1.change(lambda p: p["quests"]["deep_jungle"].update(boss_defeated=True))
        issuer(self.char1, "deep_jungle", "accept")
        issuer(self.char1, "deep_jungle")
        use("water_marker", facilities.watermarker)
        use("watch_marker", facilities.junglemarker)
        self.char1.change(lambda p: rules.consume(p, "jungle_cell", operation="submit"))
        use("water_marker", facilities.watermarker)
        interrupted("signal_device", facilities.signaldevice)
        use("signal_device", facilities.signaldevice)
        profile = self.char1.profile_snapshot()
        self.assertTrue(profile["quests"]["deep_jungle"]["gate_open"])
        self.assertNotIn("jungle_cell", profile["inventory"])
        self.assertEqual(profile["xp"], 170)
        with self.assertRaises(rules.RuleError):
            issuer(self.char1, "deep_jungle")

    def test_lost_personal_reply_cannot_repeat_committed_report(self):
        from world.dialogue_actions import invoke

        self.char1.location = self.rooms["dock"]
        session = self.connect_character(self.char1)
        self.char1.change(lambda p: p["quests"]["radio_tower"].update(
            started=True, generator_fixed=True, boss_defeated=True))
        delivered = []

        def lose_reply(message=None, **kwargs):
            if "받은 보상" in str(message):
                delivered.append(self.char1.profile_snapshot()["quests"]["radio_tower"]["claimed"])
                raise ConnectionError("lost reply")

        with patch.object(self.char1, "msg", side_effect=lose_reply), patch("evennia.utils.logger.log_trace"):
            invoke(self.char1, session, message="윤대장에게 보고")
        self.assertEqual(delivered, [True])
        self.char1.attributes.reset_cache()
        settled = self.state()
        self.assertEqual(settled[0][0]["inventory"]["bandage"], 3)
        with self.assertRaises(rules.RuleError):
            invoke(self.char1, session, message="윤대장에게 보고")
        self.assertEqual(self.state(), settled)
