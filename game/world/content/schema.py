"""지역 원본과 조립 결과. 선언 단계에는 전역 조회나 실물 객체가 없다."""

from dataclasses import dataclass, field

from world.actors.schema import ActorDefinition, ActorSpawn


@dataclass(frozen=True)
class Link:
    origin: str
    direction: str
    destination: str


@dataclass(frozen=True)
class Region:
    id: str
    source: str
    metadata: dict
    rooms: dict
    enemies: dict = field(default_factory=dict)
    quests: dict = field(default_factory=dict)
    loot: dict = field(default_factory=dict)
    links: tuple[Link, ...] = ()
    actors: tuple[ActorDefinition, ...] = ()
    spawns: tuple[ActorSpawn, ...] = ()
    # Independent authoring invariant, never an implicit movement or acceptance rule.
    protected_by: tuple[str, str] | None = None


@dataclass
class Registry:
    regions: dict = field(default_factory=dict)
    rooms: dict = field(default_factory=dict)
    room_region: dict = field(default_factory=dict)
    region_enemies: dict = field(default_factory=dict)
    enemies: dict = field(default_factory=dict)
    quests: dict = field(default_factory=dict)
    loot: dict = field(default_factory=dict)
    actors: dict[str, ActorDefinition] = field(default_factory=dict)
    spawns: dict[str, ActorSpawn] = field(default_factory=dict)
    by_room: dict = field(default_factory=dict)
    by_actor: dict = field(default_factory=dict)
    npc_links: dict[str, str] = field(default_factory=dict)
    fixed: set[str] = field(default_factory=set)
    sources: dict[tuple[str, str], str] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)

    def require_valid(self):
        if self.issues:
            raise ValueError("\n".join(self.issues))
        return self
