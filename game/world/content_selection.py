"""첫 콘텐츠 import 이전에 프로세스당 하나의 등록 목록을 선택한다."""

import sys

_DEFAULT = ("headquarters", "outpost", "deep_jungle")
_selected = None


def select_probe():
    """격리 시험 실행기만 호출한다. 경로나 외부 입력은 받지 않는다."""
    select_isolated("probe")


def select_isolated(name):
    global _selected
    if name not in ("probe", "trial"):
        raise ValueError("등록되지 않은 격리 구성입니다.")
    if _selected is not None or "world.content" in sys.modules:
        raise RuntimeError("콘텐츠 등록 목록은 최초 선택 후 바꿀 수 없습니다.")
    _selected = (*_DEFAULT, name)


def selected_regions():
    global _selected
    if _selected is None:
        _selected = _DEFAULT
    return _selected


def require_normal():
    """일반 기동은 최초 등록 전에 기본 목록을 확정한다."""
    if selected_regions() != _DEFAULT:
        raise RuntimeError("일반 설정에서 시험 등록 목록을 사용할 수 없습니다.")
