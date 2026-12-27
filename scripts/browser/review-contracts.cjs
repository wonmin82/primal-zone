// 순수 관측 계약. 원본 Snapshot/입력은 공개 진단에 포함하지 않는다.
const assert = require('node:assert/strict');
function requireCondition(condition, stage) { if (!condition) throw new Error(stage); }
function extensionWindow(deadline, started, completed, seconds = 60) {
  requireCondition([deadline, started, completed].every(Number.isFinite) && completed >= started,
    'timing-extension-invalid');
  // 서버와 브라우저는 같은 격리 호스트의 wall clock이다. 완료 시각은 요청~응답 사이.
  requireCondition(deadline >= started + seconds - 0.1 && deadline <= completed + seconds + 0.1,
    'timing-extension-not-sixty-seconds');
}
function preDeadline(value, window, deadline, kind, expected) {
  requireCondition(window.end >= window.start && window.end < deadline, 'timing-pre-observation-missed');
  if (kind === 'door') requireCondition(value.state === 'OPEN' && value.auto_close_at === deadline,
    'timing-door-early-expiry');
  else requireCondition(value.leader === expected.leader && value.leader_offline_since === expected.leader_offline_since,
    'timing-party-early-succession');
}
// 게임 상수가 아닌 QA 관측 예산. 조회 완료 시각이 최종 창 안에 있어야 한다.
const TIMING_OBSERVATION = Object.freeze({
  nearSeconds: 4, nearUntilSeconds: 2, finalFromSeconds: 1, finalUntilSeconds: 0.5,
  finalTargetSeconds: 0.75, intervalMs: 5000, nearIntervalMs: 500, maxProbeMs: 2000,
});
async function monitorBeforeDeadline(read, { since, deadline, kind, expected, wall = () => Date.now() / 1000,
  mono = () => performance.now(), pause = ms => new Promise(resolve => setTimeout(resolve, ms)) }) {
  requireCondition(Number.isFinite(since) && deadline > since && Number.isFinite(deadline), 'timing-deadline-invalid');
  const budget = TIMING_OBSERVATION;
  const middle = since + (deadline - since) / 2, near = deadline - budget.nearSeconds;
  const finalFrom = deadline - budget.finalFromSeconds, finalUntil = deadline - budget.finalUntilSeconds;
  let middleSeen = false, nearSeen = false;
  while (true) {
    const start = wall(), tick = mono();
    requireCondition(Number.isFinite(start) && start <= finalUntil, 'timing-final-checkpoint-missed');
    let value;
    try { value = await read(); }
    catch { throw new Error('timing-observation-unavailable'); }
    const end = wall(), elapsedMs = mono() - tick;
    requireCondition(Number.isFinite(elapsedMs) && elapsedMs >= 0 && elapsedMs <= budget.maxProbeMs,
      'timing-probe-too-slow');
    requireCondition(Number.isFinite(end), 'timing-final-checkpoint-missed');
    preDeadline(value, { start, end }, deadline, kind, expected);
    if (end >= middle && end <= middle + (budget.intervalMs + budget.maxProbeMs) / 1000 && end < near) middleSeen = true;
    if (start >= near && end <= deadline - budget.nearUntilSeconds) nearSeen = true;
    requireCondition(end <= finalUntil, 'timing-final-checkpoint-missed');
    if (end >= finalFrom) {
      requireCondition(middleSeen && nearSeen, 'timing-required-checkpoint-missed');
      return { middleSeen: true, nearSeen: true, finalSeen: true }; // 상태 원문은 반환/첨부하지 않는다.
    }
    // 직전 조회 비용을 빼서 최종 창 중앙을 목표로 한다. 지연을 허용 창 확대로 숨기지 않는다.
    const next = end < near ? near : deadline - budget.finalTargetSeconds - elapsedMs / 1000;
    const interval = end < near ? budget.intervalMs : budget.nearIntervalMs;
    await pause(Math.min(Math.max(0, interval - elapsedMs), Math.max(0, next - end) * 1000));
  }
}
function exitIntegrity(db) {
  const expected = Object.entries(db.routes).flatMap(([zone, paths]) => Object.keys(paths).map(d => zone + ':' + d)).sort();
  const managed = db.exits.flatMap(e => e.managed_ids);
  requireCondition(new Set(db.exits.map(e => e.pk)).size === db.exits.length, 'exit-pk-duplicate');
  requireCondition(new Set(managed).size === managed.length, 'exit-identity-duplicate');
  requireCondition(JSON.stringify(managed.sort()) === JSON.stringify(expected), 'exit-managed-count-or-identity');
  const endpoints = new Set();
  requireCondition(db.doors.length === db.installations.length, 'exit-installation-count');
  for (const door of db.doors) {
    const journals = db.installations.filter(j => j.door_id === door.door_id && j.door_pk === door.id);
    requireCondition(journals.length === 1 && journals[0].endpoints.length === 2, 'exit-installation-door-mismatch');
    for (const [index, side] of ['a', 'b'].entries()) {
      const proof = journals[0].endpoints[index], exit = db.exits.find(e => e.pk === door['exit_' + side + '_id']);
      requireCondition(exit && !endpoints.has(exit.pk), 'exit-endpoint-missing-or-duplicate');
      endpoints.add(exit.pk);
      requireCondition(exit.pk === proof.exit_pk && exit.location_pk === proof.room_pk && exit.destination_pk === proof.target_pk,
        'exit-installation-endpoint-mismatch');
      requireCondition(exit.typeclass === 'typeclasses.exits.Exit' && exit.key === door['direction_' + side], 'exit-endpoint-type-or-direction');
      requireCondition(exit.location_pk === db.rooms[door['room_' + side]] && exit.destination_pk === db.rooms[door['room_' + (side === 'a' ? 'b' : 'a')]], 'exit-endpoint-room-mismatch');
      requireCondition(exit.door_id === door.door_id && exit.installation_ids.length === 1 && exit.installation_ids[0] === door.door_id,
        'exit-door-reference-mismatch');
      requireCondition(exit.managed_ids.length === 1 && exit.managed_ids[0] === door['room_' + side] + ':' + exit.key, 'exit-endpoint-managed-identity');
    }
  }
  for (const exit of db.exits) {
    if (!endpoints.has(exit.pk)) requireCondition(exit.door_id == null && exit.installation_ids.length === 0, 'exit-general-adopted-by-door');
  }
}
function preservedExits(before, after) {
  exitIntegrity(before); exitIntegrity(after);
  try { assert.deepEqual(after.exits, before.exits); assert.deepEqual(after.rooms, before.rooms); }
  catch { throw new Error('exit-pk-location-destination-type-or-reference-changed'); }
}

// 브라우저에서 실행하므로 외부 바인딩 없이 새 완료 행만 숫자와 스타일로 투영한다.
function treatmentReceipts(entries, previous) {
  return entries.filter(row => !previous.has(row) && row.textContent.includes('칩을 지불했습니다')).map(row => {
    const tokens = row.querySelectorAll('.semantic-hp_recovered');
    const match = /^체력이 ([1-9]\d*) 회복됐다\. 비용 ([1-9]\d*)칩을 지불했습니다\. 정신력은 회복하지 않습니다\.$/.exec(row.textContent.trim());
    if (!match || tokens.length !== 1 || tokens[0].textContent !== match[1]) throw new Error('medical-receipt-format');
    const style = row.ownerDocument.defaultView.getComputedStyle(tokens[0]);
    return { hp: Number(match[1]), cost: Number(match[2]), color: style.color, weight: style.fontSynthesisWeight };
  });
}

function checkTreatment(before, after, maxHp, receipts, available = maxHp - before.hp) {
  requireCondition(receipts.length === 1, 'medical-receipt-count');
  const { hp, cost, color, weight } = receipts[0];
  requireCondition([hp, cost, before.hp, after.hp, maxHp, available, before.credits, after.credits].every(Number.isSafeInteger),
    'medical-numbers');
  // 두 조회 사이 자연 회복은 허용하되 유료량에 합산하지 않는다.
  requireCondition(hp >= 1 && hp <= Math.min(20, available) && after.hp - before.hp >= hp && after.hp === maxHp, 'medical-recovery');
  for (const state of [before.recovery, after.recovery]) {
    const ready = state?.ready?.hp;
    requireCondition(Number.isSafeInteger(state?.boundary) && state.boundary >= 0 && state.boundary % 10 === 0 &&
      Number.isFinite(ready) && ready >= 0 && ready <= Number.MAX_SAFE_INTEGER, 'medical-recovery-state');
  }
  requireCondition(after.recovery.boundary >= before.recovery.boundary, 'medical-boundary-regression');
  if (after.recovery.boundary === before.recovery.boundary) {
    // 같은 경계에서는 새 기여가 credit에만 쌓인다. commit은 기존 ready의 정수분만 지급한다.
    const payable = Math.floor(before.recovery.ready.hp + 1e-9);
    requireCondition(after.hp - before.hp - hp <= payable, 'medical-unexplained-hp');
  }
  const expected = Math.max(1, Math.ceil((2 * hp + 1) / 10));
  requireCondition(cost === expected && before.credits - after.credits === expected, 'medical-charge');
  requireCondition(color === 'rgb(145, 219, 165)' && weight === 'auto', 'medical-receipt-style');
}

function checkDoorOpen(door, started, completed, observed) {
  requireCondition(door.state === 'OPEN' && completed <= observed && door.auto_close_at > observed, 'door-not-open');
  extensionWindow(door.auto_close_at, started, completed);
}

function checkDoorClose(before, after, response, started, completed, preparing = false) {
  const deadline = before.auto_close_at;
  const open = before.state === 'OPEN' && Number.isFinite(deadline) && deadline > 0;
  const closed = before.state === 'CLOSED' && deadline === null;
  requireCondition([started, completed].every(Number.isFinite) && completed >= started && (open || closed),
    'door-close-precondition');
  const cleared = after.state === 'CLOSED' && after.auto_close_at === null;
  if (preparing && response === 'already') {
    // 조회와 응답 사이에 마감을 넘길 수 있다. 만료된 OPEN은 sweep 전에도 실효 CLOSED다.
    requireCondition(closed || deadline <= completed, 'door-premature-expiry');
    requireCondition(cleared || (open && after.state === 'OPEN' && after.auto_close_at === deadline),
      'door-expiry-state');
    return;
  }
  requireCondition(response === 'closed' && open && started < deadline && cleared, 'door-close-transition');
}

module.exports = { extensionWindow, preDeadline, monitorBeforeDeadline, TIMING_OBSERVATION, exitIntegrity, preservedExits,
  treatmentReceipts, checkTreatment, checkDoorOpen, checkDoorClose };
