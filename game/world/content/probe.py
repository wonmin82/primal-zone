"""별도 프로세스의 등록·캐시 격리 검사에만 쓰는 단일 방."""

from .schema import Region

PROBE = Region(
    "probe", "probe",
    {"name": "등록 검사", "weather_zone": "island", "recommended_level": (1, 1), "entry": "probe"},
    {"probe": {"name": "검사실", "desc": "등록을 확인하는 방이다.", "enemies": ["scavenger"],
               "exits": {}, "exposure": "outdoor", "light_profile": "natural"}},
)
