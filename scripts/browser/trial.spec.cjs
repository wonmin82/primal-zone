const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { test, expect, sessions } = require('./fixtures.cjs');
const scenario = process.env.PRIMAL_BROWSER_SCENARIO;
const lost = scenario === 'TRIAL-LOSS';

function checkpoint(actors) {
  const raw = execFileSync(process.env.PRIMAL_BROWSER_PYTHON,
    [path.resolve(__dirname, '../trial_snapshot.py'), 'snapshot'], {
      cwd: path.join(process.env.PRIMAL_SMOKE_RUN_DIR, 'game'),
      encoding: 'utf8', timeout: 120000,
    });
  const { players, objects } = JSON.parse(raw.trim().split('\n').at(-1));
  const [hero, witness] = actors.credentials.map(name => players[name]);
  function installed(key) {
    const matches = objects.filter(([, tag]) => tag === key);
    expect(matches).toHaveLength(1);
    return matches[0][0];
  }
  const items = {};
  for (const [definition, quantity] of Object.values(hero.items)) {
    items[definition] = (items[definition] || 0) + quantity;
  }
  const { quests, xp, credits } = hero;
  return {
    account: hero.account, hero: hero.id, witness: witness.id,
    guide: installed('trial_entry:guide'), marker: installed('trial_marker'), guard: installed('trial_chamber:guard'),
    trial: quests.trial, jungle: quests.deep_jungle, tower: quests.radio_tower, other: witness,
    xp, credits, items,
  };
}

const action = (p, name) => p.page.locator('#context-actions').getByRole('button', { name });
const dialogue = (p, word) => p.page.locator('#log button[data-dialogue-selection]').filter({ hasText: '〈' + word + '〉' });
const hint = (p, word) => expect(p.page.locator('#quest')).toContainText(word);

async function move(p, direction, zone) {
  await p.page.locator('#exits [data-command="' + direction + '"]').click();
  await expect.poll(() => p.state.zone).toBe(zone);
}

async function reachGrass(p, lights) {
  const count = id => p.state.inventory.filter(item => item.id === id).reduce((n, item) => n + item.count, 0);
  const batteries = count('battery');
  const acquire = lights.length === 0 && !count('flashlight');
  const walk = async () => {
    await move(p, '남', 'hq_concourse');
    await move(p, '서', 'dock');
    await move(p, '북', 'grass');
  };
  if (acquire) {
    await walk();
    await move(p, '동', 'wreck');
    await action(p, /비상장비함.*조사/).click();
    await expect.poll(() => [count('flashlight'), count('battery')]).toEqual([1, batteries + 2]);
  }
  expect(count('flashlight')).toBe(1);
  const flashlight = p.state.inventory.find(item => item.id === 'flashlight');
  const initial = p.state.observation.light_source;
  expect(initial).toMatchObject({ id: 'flashlight', active: false });
  const insert = initial.remaining_minutes === 0;
  if (insert) {
    const charge = p.page.locator('#inventory [data-action-invocation*="item_ops.power_insert"]').first();
    await clickTarget(charge, 'item_ops.power_insert', flashlight.identity, 'provider');
    await expect.poll(() => p.state.observation.light_source.remaining_minutes).toBeGreaterThan(0);
  }
  const button = p.page.locator('#inventory [data-action-invocation*="item_ops.light_on"]');
  await clickTarget(button, 'item_ops.light_on', flashlight.identity, 'provider');
  await expect.poll(() => p.state.observation.light_source?.active).toBe(true);
  await expect(p.page.locator('#environment-status')).toContainText('손전등 켜짐');
  const { light_source: source, effective_visibility: visibility } = p.state.observation;
  expect(source).toMatchObject({ id: 'flashlight', power_source: { id: 'battery' } });
  expect(source.remaining_minutes).toBeGreaterThan(0);
  expect(visibility.id).toBe('clear');
  expect(count('battery')).toBe(batteries + 2 * Number(acquire) - Number(insert));
  lights.push({ acquire, insert, active: source.active, minutes: source.remaining_minutes, visibility: visibility.id });
  if (acquire) await move(p, '서', 'grass');
  else await walk();
}

// Install the loss observer before the game registers its first message listener.
// Never inspect login data. Only observe the authenticated report window.
function observeLoss() {
  window.WebSocket = class extends WebSocket {
    constructor(...args) {
      super(...args);
      this.addEventListener('message', event => {
        const counts = window.reportCounts;
        if (!counts) return;
        const report = window.reportProbe;
        if (report?.dropping) event.stopImmediatePropagation();
        const [kind, args] = JSON.parse(event.data);
        if (kind !== 'pz_log') return;
        const line = args[0].segments.map(part => part.text).join('');
        if (line.includes('탐사를 마쳤습니다.')) {
          counts.completion++;
          if (report?.dropping) report.completion++;
        }
        if (line.includes('받은 보상:')) {
          counts.reward++;
          if (report?.dropping) report.discarded++;
        }
      });
    }
  };
}

async function arrive(actors, objective, lights) {
  const p = await actors.create(0, undefined, lost ? observeLoss : undefined);
  await p.page.evaluate(loss => {
    if (loss) {
      window.reportCounts = { completion: 0, reward: 0 };
      return;
    }
    const send = WebSocket.prototype.send;
    const counts = window.reportCounts = { completion: 0, reward: 0 };
    WebSocket.prototype.send = function(data) {
      WebSocket.prototype.send = send;
      this.addEventListener('message', event => {
        const [kind, args] = JSON.parse(event.data);
        if (kind !== 'pz_log') return;
        const line = args[0].segments.map(part => part.text).join('');
        if (line.includes('탐사를 마쳤습니다.')) counts.completion++;
        if (line.includes('받은 보상:')) counts.reward++;
      }, true);
      return send.call(this, data);
    };
  }, lost);
  expect(sessions()[p.name]).toHaveLength(1);
  expect(p.state.zone).toBe('staging_room');
  await hint(p, objective);
  await reachGrass(p, lights);
  for (const zone of ['trail', 'marsh', 'ridge', 'jungle_edge']) await move(p, '북', zone);
  await move(p, '북동', 'trial_entry');
  return p;
}

async function clickTarget(button, actionId, pk, role = 'subject') {
  const invocation = JSON.parse(await button.getAttribute('data-action-invocation'));
  expect(invocation.action_id).toBe(actionId);
  expect(invocation.roles[role].map(ref => ref.identity)).toEqual([String(pk)]);
  await button.click();
}

async function talk(p, topic, guide) {
  const count = await dialogue(p, topic).count();
  await clickTarget(action(p, /시험 안내원.*말 걸기/), 'global.greet_target', guide);
  await expect(dialogue(p, topic)).toHaveCount(count + 1);
  await expect(p.page.locator('#log')).toContainText('시험 통로 조사');
  await dialogue(p, topic).last().click();
}

async function deliveries(p, expected) {
  const visible = lost ? 0 : expected;
  const log = p.page.locator('#log article');
  const completion = log.filter({ hasText: '탐사를 마쳤습니다.' });
  const reward = log.filter({ hasText: '받은 보상:' });
  await expect(completion).toHaveCount(visible);
  await expect(reward).toHaveCount(visible);
  const enabled = p.page.locator('#log button[data-dialogue-selection]:enabled').filter({ hasText: '〈보고〉' });
  await expect(enabled).toHaveCount(0);
  const received = await p.page.evaluate(() => window.reportCounts);
  expect(received).toEqual({ completion: expected, reward: expected });
  return {
    received, rendered: { completion: await completion.count(), reward: await reward.count() },
    enabledReports: await enabled.count(),
  };
}

// Capture only the report invocation, after authentication. Suppress its
// delivery to the UI while retaining independent network and DB observations.
async function submitReport(p, stage) {
  await p.page.evaluate(drop => {
    const send = WebSocket.prototype.send;
    const report = window.reportProbe = { sent: 0, discarded: 0, completion: 0 };
    WebSocket.prototype.send = function(data) {
      if (JSON.parse(data)[0] === 'pz_dialogue') {
        report.sent++;
        report.dropping = drop;
        report.retry = () => {
          report.dropping = false;
          WebSocket.prototype.send = send;
          send.call(this, data);
        };
      }
      return send.call(this, data);
    };
  }, lost);
  const report = dialogue(p, '보고').last();
  const token = await report.getAttribute('data-dialogue-selection');
  const prompts = p.prompts;
  if (lost) stage('보고 연속 클릭');
  await report.dblclick();
  await expect(report).toBeDisabled();
  await expect.poll(() => p.prompts).toBeGreaterThan(prompts);
  expect(await p.page.evaluate(() => window.reportProbe.sent)).toBe(1);
  const log = p.page.locator('#log');
  if (lost) {
    const observed = () => p.page.evaluate(() => {
      const { discarded, completion, sent } = window.reportProbe;
      return { discarded, sent, ...window.reportCounts, droppedCompletion: completion };
    });
    stage('보고 응답 차단', { response: await observed() });
    await expect.poll(observed).toEqual({
      sent: 1, discarded: 1, droppedCompletion: 1, completion: 1, reward: 1,
    });
    stage('보고 화면 확인', {
      response: await observed(),
      visibleReward: await p.page.locator('#log article').filter({ hasText: '받은 보상:' }).count(),
    });
    await expect(log).not.toContainText('받은 보상');
  } else {
    await expect(log).toContainText('받은 보상: 붕대 1개');
    await hint(p, '시험 통로 조사를 마쳤습니다.');
  }
  return token;
}

const balance = row => [row.items.bandage || 0, row.xp, row.credits];
const stale = '대화 선택이 만료되었거나 유효하지 않습니다.';

test('TEST-' + scenario + ' 시험 임무 실제 버튼과 보고 재요청', async ({ actors }) => {
  const evidence = { scenario, lights: [] };
  function stage(step, fields = {}) {
    Object.assign(evidence, { step }, fields);
    fs.writeFileSync(path.join(process.env.PRIMAL_BROWSER_RESULTS, 'trial.json'), JSON.stringify(evidence));
  }
  stage('입장');
  let p = await arrive(actors, '시험 안내원', evidence.lights);
  const initial = checkpoint(actors);
  expect(initial.jungle.claimed).toBe(true);
  expect(Object.values(initial.trial).every(value => value === false)).toBe(true);
  expect(initial.account).toBeGreaterThan(1);
  const { account, hero, witness, guide, marker, guard } = initial;
  expect(hero).not.toBe(witness);
  expect(account).not.toBe(initial.other.account);
  stage('수락', { account, hero, witness, witnessAccount: initial.other.account, guide, marker, guard });
  await talk(p, '임무', guide);
  await dialogue(p, '수락').last().click();
  await hint(p, '시험 표식');
  await move(p, '동', 'trial_gallery');
  stage('동종 적 구분');
  const east = p.page.locator('#exits [data-command="동"]');
  await expect(east).toBeDisabled();
  const enemies = p.state.enemies.filter(enemy => enemy.enemy_id === 'scavenger');
  expect(enemies.map(e => e.label).sort()).toEqual(['어린청소룡 1', '어린청소룡 2']);
  expect(enemies[0].id).not.toBe(enemies[1].id);
  for (const enemy of enemies) {
    const look = action(p, enemy.label + ' 봐');
    const results = p.page.locator('#log article').filter({ hasText: '체력 24 / 24' });
    const count = await results.count();
    await clickTarget(look, 'global.look_target', enemy.id);
    await expect(results).toHaveCount(count + 1);
  }
  stage('조사', { enemies: enemies.map(e => [e.label, e.id]) });
  const inspect = action(p, /시험 표식.*조사/);
  await clickTarget(inspect, 'world.quest_inspect', marker, 'provider');
  await hint(p, '경비룡');
  await expect(inspect).toHaveCount(0);
  await expect(east).toBeEnabled();
  const inspected = checkpoint(actors);
  expect(inspected.trial).toMatchObject({ started: true, inspected: true, boss_defeated: false, claimed: false });
  for (const field of ['tower', 'jungle', 'other', 'items', 'credits', 'xp']) expect(inspected[field]).toEqual(initial[field]);
  stage('재접속', { inspected: inspected.trial });
  await actors.close(p);
  p = await arrive(actors, '경비룡', evidence.lights);
  await move(p, '동', 'trial_gallery');
  await move(p, '동', 'trial_chamber');
  expect(p.state.hp).toBeGreaterThan(0);
  expect(p.state.hp).toBe(p.state.max_hp);
  expect(p.state.combat_target).toBeNull();
  stage('경비룡', { attackHP: p.state.hp });
  expect(p.state.enemies.map(e => e.enemy_id)).toEqual(['trial_guard']);
  await p.page.evaluate(() => {
    const send = WebSocket.prototype.send;
    const actions = [];
    window.endCombatProbe = () => {
      WebSocket.prototype.send = send;
      return actions;
    };
    WebSocket.prototype.send = function(data) {
      const [kind, args] = JSON.parse(data);
      if (kind === 'pz_action') actions.push(args[0].action_id);
      else if (kind === 'text' && args[0] !== 'idle') actions.push('text');
      return send.call(this, data);
    };
  });
  await clickTarget(action(p, /경비룡.*사냥/), 'global.attack', guard);
  await hint(p, '보고');
  const attacks = await p.page.evaluate(() => window.endCombatProbe());
  expect(attacks).toEqual(['global.attack']);
  expect(p.state.zone).toBe('trial_chamber');
  expect(p.state.hp).toBeGreaterThan(0);
  expect(p.state.combat_target).toBeNull();
  const defeated = checkpoint(actors);
  expect(defeated.items).toEqual(inspected.items);
  expect(defeated.trial).toEqual({ ...inspected.trial, boss_defeated: true });
  expect(defeated.xp - inspected.xp).toBe(22);
  expect(defeated.credits).toBe(inspected.credits);
  expect(defeated.other).toEqual(initial.other);
  stage('전리품', { attacks, start: balance(inspected), combat: balance(defeated) });
  const loot = action(p, /전리품 회수/);
  await loot.click();
  await expect(loot).toHaveCount(0);
  await move(p, '서', 'trial_gallery');
  await move(p, '서', 'trial_entry');
  const before = checkpoint(actors);
  expect(before.trial).toMatchObject({ boss_defeated: true, claimed: false });
  expect(before.credits - defeated.credits).toBe(8);
  expect(before.xp).toBe(defeated.xp);
  expect(before.items).toEqual(defeated.items);
  expect(before.other).toEqual(initial.other);
  stage('보고', { loot: balance(before) });
  await talk(p, '진행', guide);
  const token = await submitReport(p, stage);
  if (lost) stage('보고 수신 대조', {
    active: await dialogue(p, '보고').and(p.page.locator(':enabled')).count(),
    visibleCompletion: await p.page.locator('#log article').filter({ hasText: '탐사를 마쳤습니다.' }).count(),
    visibleReward: await p.page.locator('#log article').filter({ hasText: '받은 보상:' }).count(),
  });
  stage('보고 확정', { submitted: await deliveries(p, 1) });
  const after = checkpoint(actors);
  expect(after.trial).toEqual({ ...before.trial, claimed: true });
  expect(after.items).toEqual({ ...before.items, bandage: (before.items.bandage || 0) + 1 });
  for (const field of ['xp', 'credits']) expect(after[field]).toBe(before[field]);
  expect(after.other).toEqual(initial.other);
  stage('재전송', { before: balance(before), after: balance(after), discarded: lost });
  await p.page.evaluate(() => window.reportProbe.retry());
  await expect(p.page.locator('#log')).toContainText(stale);
  await talk(p, '진행', guide);
  await expect(p.page.locator('#log')).toContainText('시험 통로 조사를 마쳤습니다.');
  expect(checkpoint(actors)).toEqual(after);
  stage('완료 후 재접속', { retried: await deliveries(p, 1) });
  await actors.close(p);
  p = await arrive(actors, '시험 통로 조사를 마쳤습니다.', evidence.lights);
  await talk(p, '진행', guide);
  await expect(p.page.locator('#log')).toContainText('시험 통로 조사를 마쳤습니다.');
  for (const word of ['보고', '출입증', '재발급']) await expect(dialogue(p, word)).toHaveCount(0);
  // Resubmit the previous session's literal selection through the real client.
  await p.page.evaluate(old => {
    const copy = document.createElement('button');
    copy.dataset.dialogueSelection = old;
    document.body.append(copy);
    copy.click();
    copy.remove();
  }, token);
  await expect(p.page.locator('#log')).toContainText(stale);
  const final = checkpoint(actors);
  expect(final).toEqual(after);
  expect(final.other).toEqual(initial.other);
  expect(final.jungle).toEqual(initial.jungle);
  expect(final.tower).toEqual(initial.tower);
  stage('완료', {
    reconnected: await deliveries(p, 0),
    final: balance(final), claimed: final.trial.claimed, witnessUnchanged: true,
    sameSessionRetryRejected: true, oldSessionRetryRejected: true, unavailableButtons: ['보고', '출입증', '재발급'],
  });
});
