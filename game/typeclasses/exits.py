"""
Exits

Exits are connectors between Rooms. An exit always has a destination property
set and has a single command defined on itself with the same name as its key,
for allowing Characters to traverse the exit to its destination.

"""

from evennia.objects.objects import DefaultExit, ExitCommand
from world import text as ft
from world.access import Block, Restriction, entry_restriction, movement_block, visible_exit
from world.distant_presentation import DistantViewContext, direction_phrase
from world.navigation import blocked_exit_message
from world.selection_numbers.mixins import NumberedObjectMixin

from .objects import ObjectParent


class TraverseCommand(ExitCommand):
    def get_extra_info(self, caller, **kwargs):
        # Ambiguous commands must not disclose an unobserved destination.
        return " (출구)"

    def func(self):
        from world.actions.global_actions import invoke

        return invoke(self.caller, self.session, "traverse", exit_id=self.obj.pk)


class Exit(NumberedObjectMixin, ObjectParent, DefaultExit):
    """
    Exits are connectors between rooms. Exits are normal Objects except
    they defines the `destination` property and overrides some hooks
    and methods to represent the exits.

    See mygame/typeclasses/objects.py for a list of
    properties and methods available on all Objects child classes like this.

    """

    exit_command = TraverseCommand
    action_provider_definition = "world.door"

    blocks_distant_view = True

    def at_traverse(self, traversing_object, target_location, **kwargs):
        from world import doors, rules

        if doors.identity_for_exit(self):
            try:
                return doors.traverse(self, traversing_object, target_location)
            except rules.RuleError as error:
                traversing_object.msg(ft.text(ft.token("error", str(error)), kind="error"))
                return False
        block = movement_block(traversing_object, target_location, self)
        if block:
            traversing_object.msg(block.reason)
            return False
        return super().at_traverse(traversing_object, target_location, **kwargs)

    def observation_block(self, context):
        """진행 조건과 시야는 별개다. 투명한 경계는 attribute/override로 관찰을 허용한다."""
        if (not visible_exit(context.viewer, self) or context.source_room != self.location
                or context.target_room != self.destination or not self.destination.access(context.viewer, "view")
                or blocked_exit_message(self.location.db.zone_id, self.key)):
            return Block(Restriction.CLOSED, "그 너머는 살펴볼 수 없다.")
        blocks = (
            self.db.blocks_distant_view
            if self.attributes.has("blocks_distant_view")
            else self.blocks_distant_view
        )
        block = entry_restriction(context.viewer, context.target_room.db.zone_id,
                                  exit_obj=self, now=context.observed_at, profile=context.listing_profile)
        if block and block.kind is Restriction.QUEST and blocks is False:
            return None
        return block

    def can_observe_through(self, context):
        return self.observation_block(context) is None

    def return_appearance(self, looker, **kwargs):
        if not visible_exit(looker, self):
            return ft.text("그 너머는 살펴볼 수 없다.")
        message = blocked_exit_message(self.location.db.zone_id, self.key)
        if message:
            return ft.text(message)
        destination = self.destination
        appearance = getattr(destination, "return_distant_appearance", None)
        if not appearance:
            return ft.text("그 너머는 살펴볼 수 없다.")
        context = DistantViewContext(
            viewer=looker,
            source_room=looker.location,
            target_room=destination,
            via=self,
            direction=self.key,
            **({"observed_at": kwargs["observed_at"]} if "observed_at" in kwargs else {}),
        )
        if not self.can_observe_through(context):
            block = self.observation_block(context)
            if not block or block.kind is not Restriction.QUEST:
                return ft.text(block.reason if block else "그 너머는 살펴볼 수 없다.")
            message = block.observe_message
            if not message:
                return ft.text("그 방향은 아직 자세히 살펴볼 수 없다.")
            return ft.text(
                ft.token("direction", direction_phrase(self.key)),
                " ",
                message,
            )
        return appearance(context)
