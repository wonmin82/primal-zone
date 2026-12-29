"""DB-free authoring and fresh-install checks. Keep imports after selection."""

from time import perf_counter

DEFAULT_LIMIT = 50000


def map_errors(rooms, catalog):
    from world.map_layout import LayoutUnrepresentable, MapDeclarationInvalid, layout
    from world.map_projection import PLANAR, public_hints

    for sheet in catalog.sheets.values():
        edges = [(src, d, dst) for src in sheet.rooms for d, dst in rooms[src]["exits"].items()
                 if d in PLANAR and catalog.room_sheet[dst] == sheet.id]
        samples = [("전체", sheet.rooms, edges)]
        for src in sheet.rooms:
            outgoing = [edge for edge in edges if edge[0] == src]
            samples.append((f"{src} 근처", {src, *(edge[2] for edge in outgoing)}, outgoing))
            samples.append((f"{src} 단독 방문", {src}, []))
        for label, nodes, visible in samples:
            positions, routes = public_hints(catalog, {k: k for k in nodes}, visible)
            try:
                layout(nodes, visible, positions, routes, sheet.anchors)
            except (LayoutUnrepresentable, MapDeclarationInvalid) as exc:
                hints = {key: via for key, via in catalog.routes.items()
                         if key[0] in nodes and rooms[key[0]]["exits"][key[1]] in nodes}
                yield f"지도 {sheet.id} {label} 출발 {visible} 위치 {positions} 경유점 {hints}: {exc}"


def check(*, limit=None):
    start = perf_counter()
    from world.content import INTERACTABLES, REGIONS, ROOM_REGION, ROOMS

    registered = perf_counter()
    from world.content.integrity import errors
    from world.content_paths import CLOSED, LANDINGS, Graph, fresh, recovery
    from world.map_metadata import build_catalog

    issues = errors(INTERACTABLES)
    for room in (*LANDINGS, *CLOSED, "ridge", "jungle_gate", "jungle_nest"):
        if room not in ROOMS:
            issues.append(f"필수 장소 누락 {room}")
    if issues:
        raise ValueError("\n".join(issues))
    issues.extend(map_errors(ROOMS, build_catalog(ROOMS, REGIONS, ROOM_REGION)))
    checked = perf_counter()
    graph = Graph(DEFAULT_LIMIT if limit is None else limit)
    trial = None
    if graph.explore(fresh(graph.caps)):
        graph.verify()
        trial = recovery(graph)
    issues.extend(graph.issues.values())
    if trial:
        issues.extend(trial.issues.values())
    count = int(bool(trial and not trial.issues))
    if not count:
        issues.append("전지 복구 성공 0건")
    elapsed = perf_counter() - checked
    stats = (f"지역 {len(REGIONS)} 방 {len(ROOMS)} 등록 {(registered-start)*1000:.2f}ms "
             f"검사 {(checked-registered)*1000:.2f}ms 탐색 {elapsed*1000:.2f}ms "
             f"상태 {len(graph.parents)} 전이 {sum(map(len, graph.reverse.values()))} "
             f"복구 {count}건 상태 {len(trial.parents) if trial else 0} 상한 {graph.limit}")
    if issues:
        raise ValueError("\n".join([stats, *issues]))
    return stats + " 전체 탐색 완료 (전투 승리·시야·실물 연결 가정)"


def main():
    try:
        print(check())
    except ValueError as error:
        if "지원하지 않는" in str(error):
            print(f"미지원 선언 경로 등록 단계, 탐색 전 상태 0/{DEFAULT_LIMIT}")
        print(f"콘텐츠 검증 실패·미완료\n{error}\n선행 오류로 남은 종속 검사·설치 생략")
        return 1
    return 0
