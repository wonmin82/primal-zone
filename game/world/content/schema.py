"""지역 원본과 조립 결과. 선언 단계에는 전역 조회나 실물 객체가 없다."""

from dataclasses import dataclass, field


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


@dataclass
class Registry:
    regions: dict = field(default_factory=dict)
    rooms: dict = field(default_factory=dict)
    room_region: dict = field(default_factory=dict)
    region_enemies: dict = field(default_factory=dict)
    enemies: dict = field(default_factory=dict)
    quests: dict = field(default_factory=dict)
    loot: dict = field(default_factory=dict)
    sources: dict[tuple[str, str], str] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)

    def require_valid(self):
        if self.issues:
            raise ValueError("\n".join(self.issues))
        return self
