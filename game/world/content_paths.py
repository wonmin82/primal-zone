"""Finite quest graph over the process's validated registry. No runtime objects."""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace

from world import quests, rules
from world.content import DECLARATIONS, INTERACTABLES, QUESTS, REGISTRY, ROOMS
from world.content.doors import DOORS
from world.content.facilities import FACILITIES
from world.content.validation.headquarters import SUPPLY_ACCESS
from world.content_check import DEFAULT_LIMIT
from world.navigation import entry_block

TOWER = "radio_tower"
JUNGLE = "deep_jungle"
CELL = "jungle_cell"
LANDINGS = ("staging_room", "dock", "infirmary", "support_roof")
CLOSED = tuple(zone for zone, (_, opened) in SUPPLY_ACCESS.items() if not opened)


@dataclass(frozen=True)
class State:
    room: str
    flags: frozenset
    discoveries: frozenset
    bag: tuple
    power: bool

    def profile(self):
        progress = quests.progress_defaults()
        for quest, flag in self.flags:
            progress[quest][flag] = True
        return dict(quests=progress, discoveries=dict.fromkeys(self.discoveries, True),
                    inventory=dict(self.bag))

    def apply(self, quest, change, caps):
        inventory = Counter(dict(self.bag))
        inventory.subtract(dict(change.submit))
        inventory.update(dict(change.give))
        for item in (change.credential, change.equipment):
            if item:
                inventory[item] = 1
        flags = self.flags | {(quest, change.flag)} if change.flag else self.flags
        found = self.discoveries | {change.discovery} if change.discovery else self.discoveries
        return State(self.room, flags, found, bounded(inventory, caps), self.power or change.restore_power)


def capacities():
    # Sum all possible future submissions plus the largest non-consuming check.
    cost = Counter(generator_repair_part=3, jungle_cell=1)
    hold = Counter(hq_admin_key=1)
    for room in ROOMS.values():
        if key := room.get("access", {}).get("credential"):
            hold[key] = 1
    for data in QUESTS.values():
        for effect in data.get("investigations", {}).values():
            cost.update(effect.get("submit", {}))
            hold |= Counter(effect.get("hold", {}))
    return cost + hold


def bounded(bag, caps):
    return tuple(sorted((key, min(bag[key], cap)) for key, cap in caps.items() if bag.get(key)))


def fresh(caps):
    profile = rules.new_profile()
    return State("staging_room", frozenset((q, k) for q, flags in profile["quests"].items()
                                           for k, on in flags.items() if on),
                 frozenset(k for k, on in profile["discoveries"].items() if on),
                 bounded(profile["inventory"], caps), FACILITIES["outpost_power"]["default"])


def facility(key):
    return rules.QuestTarget(key, INTERACTABLES[key]["room"])


def actions():
    yield TOWER, "inspect", facility("supply_cache")
    for quest, data in QUESTS.items():
        for flag, key, role, _ in data["steps"]:
            if role == "object":
                yield quest, "inspect", facility(key)
            else:
                spawn, = REGISTRY.by_actor[key]
                verb = "kill" if role == "hostile" else "accept" if flag == "started" else "report"
                yield quest, verb, rules.QuestTarget(key, spawn.room_id, spawn.id)


def region_guards():
    # The original jungle policy must survive simultaneous edits to both declarations.
    for region in DECLARATIONS:
        expected = (TOWER, "claimed") if region.id == JUNGLE else region.protected_by
        if expected:
            yield region, expected


def protections():
    required = defaultdict(list)
    for region, expected in region_guards():
        for zone in region.rooms:
            required[zone].append((*expected, f"{region.id} 지역"))
    for zone in ("jungle_gate", "jungle_nest"):
        required[zone].append((JUNGLE, "gate_open", "보호 장소"))
    required["ridge"].append((TOWER, "generator_fixed", "보호 장소"))
    for quest, verb, target in actions():
        if verb == "kill":
            flags = {TOWER: ("generator_fixed",), JUNGLE: ("gate_open",)}.get(
                quest, ("started", *quests.objectives(quest, QUESTS[quest], report=False)))
            for flag in flags:
                required[target.room].append((quest, flag, target.spawn))
    return required


def restriction(profile, zone):
    access = ROOMS[zone].get("access", {})
    if access.get("available") is False:
        return "시설 폐쇄"
    if access.get("credential") and not profile["inventory"].get(access["credential"]):
        return access["credential"]
    if gate := entry_block(profile, zone):
        return f"{gate['quest']}.{gate['flag']} {gate.get('also', ())}"
    return ""


class Graph:
    def __init__(self, limit=DEFAULT_LIMIT):
        self.limit = limit
        self.caps = capacities()
        self.parents = {}
        self.reverse = defaultdict(list)
        self.blocked = defaultdict(list)
        self.issues = {}
        self.targets = defaultdict(list)
        for action in actions():
            self.targets[action[2].room].append(action)
        self.locks = {tuple(end): door["key_id"] for door in DOORS.values()
                      if door["initial_state"] == "LOCKED" for end in door["endpoints"]}

    def path(self, state):
        steps = []
        while self.parents[state]:
            state, label = self.parents[state]
            steps.append(label)
        return " → ".join([state.room, *reversed(steps)])

    def fail(self, reason, state):
        if reason not in self.issues:
            self.issues[reason] = (f"{reason} | {state.room} {sorted(state.flags)} {state.bag} "
                                   f"경로 {self.path(state)}")

    def transitions(self, state):
        profile = state.profile()
        bag = profile["inventory"]
        for direction, dest in ROOMS[state.room]["exits"].items():
            label = f"{direction}→{dest}"
            key = self.locks.get((state.room, direction, dest))
            reason = key if key and key not in bag else restriction(profile, dest)
            if reason:
                self.blocked[state].append(f"{label} 필요 {reason}")
            else:
                yield label, replace(state, room=dest)
        if state.room == facility("hq_admin_key_cabinet").room and "hq_admin_key" not in bag:
            yield "hq_admin_key", replace(state, bag=bounded(dict(bag, hq_admin_key=1), self.caps))
        for quest, verb, target in self.targets[state.room]:
            label = f"{quest}.{verb}/{target.definition}"
            change = rules.quest_change(profile, quest, verb, target, eligible=True,
                                        powered=state.power, owned=bag)
            if change.allowed:
                if quest == JUNGLE and verb == "inspect":
                    if target.definition == "water_marker" and change.give != ((CELL, 1),):
                        self.fail(f"{label} 전지 지급량 오류 {change.give}", state)
                    if target.definition == "signal_device" and change.submit != ((CELL, 1),):
                        self.fail(f"{label} 전지 소비량 오류 {change.submit}", state)
                yield label, state.apply(quest, change, self.caps)
            elif (quest, "claimed") not in state.flags:
                self.blocked[state].append(f"{label} {change.reason}")

    def explore(self, start):
        guards = protections()
        queue = [start]
        self.parents[start] = None
        for state in queue:
            if state.room in SUPPLY_ACCESS:
                key, opened = SUPPLY_ACCESS[state.room]
                if not opened or not dict(state.bag).get(key):
                    self.fail(f"{state.room} 출입 제한 우회 {key}", state)
            for quest, flag, source in guards[state.room]:
                if (quest, flag) not in state.flags:
                    self.fail(f"{REGISTRY.sources['room', state.room]} {source} 조기 접근 {quest}.{flag}", state)
            for label, dest in self.transitions(state):
                if dest not in self.parents:
                    if len(queue) >= self.limit:
                        self.fail(f"검증 미완료 {len(queue)}/{self.limit} 상한 {label}", state)
                        return False
                    self.parents[dest] = state, label
                    queue.append(dest)
                self.reverse[dest].append((state, label))
        return True

    def ancestors(self, seeds, *, movement=False):
        marked = set(seeds)
        queue = list(marked)
        for state in queue:
            for prev, _ in self.reverse[state]:
                if prev not in marked and (not movement or prev.room != state.room):
                    marked.add(prev)
                    queue.append(prev)
        return marked

    def verify(self, *, normal=True):
        states = self.parents.keys()
        home = self.ancestors((s for s in states if s.room == "dock"), movement=True)
        for quest in QUESTS:
            reports = (s for s in home if (quest, "claimed") in s.flags)
            good = self.ancestors(reports)
            bad = [s for s in states if s not in good]
            if bad:
                # Diagnose the furthest stalled branch, including its incoming consumption.
                stalled = max(bad, key=lambda s: (len(s.flags), len(s.discoveries)))
                self.fail(f"{quest} 보고·귀로 불가", stalled)
                for s in bad:
                    if s.flags == stalled.flags and s.bag == stalled.bag:
                        for reason in self.blocked[s]:
                            self.fail(f"차단 {reason}", s)
        if missing := states - home:
            self.fail("일반 이동 귀로 단절", next(s for s in states if s in missing))
        if normal:
            self.verify_world()

    def verify_world(self):
        reached = {s.room for s in self.parents}
        for region, (quest, flag) in region_guards():
            gate = REGISTRY.regions[region.id].get("requires", {})
            if gate.get("quest") != quest or flag not in (gate.get("flag"), *gate.get("also", ())):
                self.issues[region.id] = f"{region.source}[{region.id}].requires: 보호 조건 {quest}.{flag} 누락"
            if region.protected_by != (quest, flag):
                self.issues[f"{region.id}.protected_by"] = (
                    f"{region.source}[{region.id}].protected_by: 기존 보호 기준 {quest}.{flag} 필요")
        for room in sorted(set(ROOMS) - reached - set(CLOSED)):
            self.issues[room] = f"{REGISTRY.sources['room', room]} 미도달"
            for state, reasons in self.blocked.items():
                for reason in reasons:
                    if f"→{room} " in reason:
                        self.fail(f"차단 {reason}", state)
        # Milestones are independent of eventual completion and hint order.
        initial = next(iter(self.parents))
        for target in ("maintenance_log", "supply_cache"):
            if not any((TOWER, "started") not in prev.flags and label == f"{TOWER}.inspect/{target}"
                       for edges in self.reverse.values() for prev, label in edges):
                self.fail(f"수락 전 조사 불가 {target}/{facility(target).room}", initial)
        generator = facility("generator").room
        if not any(s.room == generator and (TOWER, "generator_fixed") in s.flags
                   and any(prev.room != generator for prev, _ in edges)
                   for s, edges in self.reverse.items()):
            self.fail(f"수리 후 재진입 불가 {generator}", initial)
        for reported, incoming in self.reverse.items():
            if not any(label == f"{TOWER}.report/commander" for _, label in incoming):
                continue
            for zone, (credential, opened) in SUPPLY_ACCESS.items():
                if opened and replace(reported, room=zone) not in self.parents:
                    self.fail(f"보고 후 {credential} 출입 불가 {zone}", reported)
            for zone in ("jungle_edge", "jungle_road", "jungle_watch"):
                if replace(reported, room=zone) not in self.parents:
                    self.fail(f"첫 보고 직후 진입 불가 {zone}", reported)
        for first, second in (("road_marked", "watch_marker"), ("watch_marked", "water_marker")):
            if not any((JUNGLE, first) in prev.flags and label == f"{JUNGLE}.inspect/{second}"
                       for edges in self.reverse.values() for prev, label in edges):
                self.fail(f"표식 순서 불가 {first} → {second}", next(iter(self.parents)))
        for room in CLOSED:
            if room in reached or ROOMS[room].get("access", {}).get("available") is not False:
                self.issues[room] = f"{room} 시설 폐쇄 조건 누락"
        # Forced destinations must already be accessible with identical progress.
        for state in self.parents:
            if state.room == "dock":
                for room in LANDINGS:
                    if replace(state, room=room) not in self.parents or restriction(state.profile(), room):
                        self.fail(f"복귀 제한 또는 우회 {room}", state)


def recovery(graph):
    signal, water = facility("signal_device"), facility("water_marker")
    ready = {(JUNGLE, "started"), (JUNGLE, "watch_marked"), (JUNGLE, "road_marked")}
    seed = next((s for s in graph.parents if s.room == signal.room and ready <= s.flags
                 and (JUNGLE, "gate_open") not in s.flags and dict(s.bag).get(CELL) == 1), None)
    if not seed:
        return None
    lost = replace(seed, bag=tuple(pair for pair in seed.bag if pair[0] != CELL))
    profile = lost.profile()
    denial = rules.quest_change(profile, JUNGLE, "inspect", signal)
    if denial.allowed or profile != lost.profile():
        graph.fail("전지 소실 시 개문 거부 실패", seed)
        return None
    trial = Graph(graph.limit)
    if not trial.explore(lost):
        return trial
    trial.verify(normal=False)
    acquired = False
    for state, edges in trial.reverse.items():
        if state.room == water.room and any(label == "deep_jungle.inspect/water_marker" for _, label in edges):
            acquired = True
            repeat = rules.quest_change(state.profile(), JUNGLE, "inspect", water)
            if dict(state.bag).get(CELL) != 1 or repeat.allowed:
                trial.fail("전지 재획득·중복 지급 오류", state)
    done = next((s for s in trial.parents if s.room == "dock" and (JUNGLE, "claimed") in s.flags
                 and (JUNGLE, "gate_open") in s.flags and CELL not in dict(s.bag)), None)
    if not acquired or not done:
        trial.fail("전지 복구 후 보고·귀로 실패", lost)
    return trial
