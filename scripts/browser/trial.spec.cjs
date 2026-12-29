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
  const { players } = JSON.parse(raw.trim().split('\n').at(-1));
  const [hero, witness] = actors.credentials.map(name => players[name]);
  const items = {};
  for (const [definition, quantity] of Object.values(hero.items)) {
    items[definition] = (items[definition] || 0) + quantity;
  }
  const { quests, xp, credits } = hero;
  return {
    account: hero.account, hero: hero.id, witness: witness.id,
    trial: quests.trial, jungle: quests.deep_jungle, other: witness.quests,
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

async function arrive(actors, objective) {
  const p = await actors.create(0);
  expect(sessions()[p.name]).toHaveLength(1);
  expect(p.state.zone).toBe('staging_room');
  await hint(p, objective);
  await move(p, '남', 'hq_concourse');
  await move(p, '서', 'dock');
  for (const zone of ['grass', 'trail', 'marsh', 'ridge', 'jungle_edge']) await move(p, '북', zone);
  await move(p, '북동', 'trial_entry');
  return p;
}

async function talk(p, topic) {
  await action(p, /시험 안내원.*말 걸기/).click();
  await expect(p.page.locator('#log')).toContainText('시험 통로 조사');
  await dialogue(p, topic).last().click();
}

// Capture only the report invocation, after authentication. Suppress its
// delivery to the UI while retaining independent network and DB observations.
async function submitReport(p) {
  await p.page.evaluate(drop => {
    const send = WebSocket.prototype.send;
    const report = window.reportProbe = { sent: 0, discarded: 0 };
    WebSocket.prototype.send = function(data) {
      if (JSON.parse(data)[0] === 'pz_dialogue') {
        report.sent++;
        const discard = event => {
          const [kind, args] = JSON.parse(event.data);
          if (kind === 'pz_log' && args[0].segments.some(s => s.text.includes('받은 보상'))) report.discarded++;
          event.stopImmediatePropagation();
        };
        if (drop) this.addEventListener('message', discard, true);
        report.retry = () => {
          this.removeEventListener('message', discard, true);
          WebSocket.prototype.send = send;
          send.call(this, data);
        };
      }
      return send.call(this, data);
    };
  }, lost);
  const report = dialogue(p, '보고').last();
  const prompts = p.prompts;
  await report.dblclick();
  await expect(report).toBeDisabled();
  await expect.poll(() => p.prompts).toBeGreaterThan(prompts);
  expect(await p.page.evaluate(() => window.reportProbe.sent)).toBe(1);
  const log = p.page.locator('#log');
  if (lost) {
    await expect.poll(() => p.page.evaluate(() => window.reportProbe.discarded)).toBe(1);
    await expect(log).not.toContainText('받은 보상');
  } else {
    await expect(log).toContainText('받은 보상: 붕대 1개');
    await expect(log.locator('article').filter({ hasText: '탐사를 마쳤습니다.' })).toHaveCount(1);
    await hint(p, '시험 통로 조사를 마쳤습니다.');
  }
}

test('TEST-' + scenario + ' 시험 임무 실제 버튼과 보고 재요청', async ({ actors }) => {
  const evidence = { scenario };
  function stage(step, fields = {}) {
    Object.assign(evidence, { step }, fields);
    fs.writeFileSync(path.join(process.env.PRIMAL_BROWSER_RESULTS, 'trial.json'), JSON.stringify(evidence));
  }
  stage('입장');
  let p = await arrive(actors, '시험 안내원');
  const initial = checkpoint(actors);
  expect(initial.jungle.claimed).toBe(true);
  expect(Object.values(initial.trial).every(value => value === false)).toBe(true);
  expect(initial.account).toBeGreaterThan(1);
  stage('수락', { account: initial.account, hero: initial.hero, witness: initial.witness });
  await talk(p, '임무');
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
    const selected = JSON.parse(await look.getAttribute('data-action-invocation'));
    expect(selected.roles.subject[0].identity).toBe(String(enemy.id));
    const results = p.page.locator('#log article').filter({ hasText: '체력 24 / 24' });
    const count = await results.count();
    await look.click();
    await expect(results).toHaveCount(count + 1);
  }
  stage('조사', { enemies: enemies.map(e => [e.label, e.id]) });
  const inspect = action(p, /시험 표식.*조사/);
  await inspect.click();
  await hint(p, '경비룡');
  await expect(inspect).toHaveCount(0);
  await expect(east).toBeEnabled();
  const inspected = checkpoint(actors);
  expect(inspected.trial).toMatchObject({ started: true, inspected: true, boss_defeated: false, claimed: false });
  for (const field of ['jungle', 'other', 'items', 'credits', 'xp']) expect(inspected[field]).toEqual(initial[field]);
  stage('재접속', { inspected: inspected.trial });
  await actors.close(p);
  p = await arrive(actors, '경비룡');
  await move(p, '동', 'trial_gallery');
  await move(p, '동', 'trial_chamber');
  stage('경비룡');
  expect(p.state.enemies.map(e => e.enemy_id)).toEqual(['trial_guard']);
  await action(p, /경비룡.*사냥/).click();
  await hint(p, '보고');
  stage('전리품');
  const loot = action(p, /전리품 회수/);
  await loot.click();
  await expect(loot).toHaveCount(0);
  await move(p, '서', 'trial_gallery');
  await move(p, '서', 'trial_entry');
  const before = checkpoint(actors);
  expect(before.trial).toMatchObject({ boss_defeated: true, claimed: false });
  expect(before.credits - inspected.credits).toBe(8);
  stage('보고', { xp: before.xp - inspected.xp, loot: before.credits - inspected.credits });
  await talk(p, '진행');
  await submitReport(p);
  const after = checkpoint(actors);
  expect(after.trial).toEqual({ ...before.trial, claimed: true });
  expect(after.items).toEqual({ ...before.items, bandage: (before.items.bandage || 0) + 1 });
  for (const field of ['xp', 'credits']) expect(after[field]).toBe(before[field]);
  const balance = row => [row.items.bandage || 0, row.xp, row.credits];
  stage('재전송', { before: balance(before), after: balance(after), discarded: lost });
  await p.page.evaluate(() => window.reportProbe.retry());
  await expect(p.page.locator('#log')).toContainText('대화 선택이 만료되었거나 유효하지 않습니다.');
  expect(checkpoint(actors)).toEqual(after);
  await actors.close(p);
  stage('완료 후 재접속');
  p = await arrive(actors, '시험 통로 조사를 마쳤습니다.');
  await talk(p, '진행');
  await expect(p.page.locator('#log')).toContainText('시험 통로 조사를 마쳤습니다.');
  for (const word of ['보고', '출입증', '재발급']) await expect(dialogue(p, word)).toHaveCount(0);
  const final = checkpoint(actors);
  expect(final).toEqual(after);
  expect(final.other).toEqual(initial.other);
  expect(final.jungle).toEqual(initial.jungle);
  stage('완료', { final: balance(final), claimed: final.trial.claimed });
});
