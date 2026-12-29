"""Actor 및 시설의 정적 등록."""

from types import MappingProxyType

from world.content import REGISTRY
from world.content.interactables import INTERACTABLES

from .catalog import CAPABILITIES as CAPABILITIES

SHOPS = {identity: row for identity, row in INTERACTABLES.items() if row["typeclass"] == "Shopkeeper"}

TRAINERS = {identity: row for identity, row in INTERACTABLES.items()
            if row["typeclass"] in {"TrainingManager", "SkillTrainer", "AttributeTrainer"}}


ACTORS = MappingProxyType(REGISTRY.actors)
ACTOR_SPAWNS = MappingProxyType(REGISTRY.spawns)
NPC_LINKS = MappingProxyType(REGISTRY.npc_links)
WORLD_OBJECTS = MappingProxyType({})
