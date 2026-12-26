const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const source = fs.readFileSync(path.join(__dirname, '../custom_components/portfolio_dividend_tracker/pdt-dashboard-card.js'), 'utf8');
const registry = new Map();
const context = {
  HTMLElement: class { attachShadow() {} },
  customElements: {
    define: (name, cls) => registry.set(name, cls),
    get: name => registry.get(name)
  },
  window: {}
};
vm.runInNewContext(source, context);
const Card = registry.get('pdt-dashboard-card');

function setup(respond) {
  const card = new Card();
  card.render = () => {};
  card.setConfig({});
  let calls = 0;
  const hass = {
    connection: {
      sendMessagePromise: msg => {
        calls++;
        return respond(msg);
      }
    }
  };
  return { card, hass, calls: () => calls };
}

const tick = { date: '2026-01-01', values: { currentWorth: 100 } };
const success = { response: { data: { ticks: [tick] } } };
const settle = () => new Promise(resolve => setImmediate(resolve));

test('failed initial load does not retry on state changes; manual refresh recovers', async () => {
  let failing = true;
  const { card, hass, calls } = setup(async () => {
    if (failing) throw new Error('API unavailable');
    return success;
  });
  card.hass = hass;
  await settle();
  assert.equal(card.failed, true);
  assert.match(card.error, /API unavailable/);
  for (let i = 0; i < 100; i++) card.hass = hass;
  assert.equal(calls(), 1);
  failing = false;
  await card.load();
  assert.equal(calls(), 2);
  assert.equal(card.failed, false);
  assert.equal(card.lastKey, 'ytd');
  assert.equal(card.points.length, 1);
  card.hass = hass;
  assert.equal(calls(), 2);
});

test('same-period refresh failure retains data; different period clears old data', async () => {
  let failing = false;
  const { card, hass, calls } = setup(async () => {
    if (failing) throw new Error('API unavailable');
    return success;
  });
  card.hass = hass;
  await settle();
  failing = true;
  await card.load();
  assert.equal(card.points.length, 1);
  assert.equal(card.lastKey, 'ytd');
  card.period = '1m';
  await card.load();
  assert.equal(card.points.length, 0);
  assert.equal(card.lastKey, '');
  assert.equal(card.lastUpdate, null);
  card.hass = hass;
  assert.equal(calls(), 3);
});

test('concurrent state updates and manual refresh share one in-flight request', async () => {
  let resolve;
  const pending = new Promise(r => { resolve = r; });
  const { card, hass, calls } = setup(() => pending);
  card.hass = hass;
  card.hass = hass;
  await card.load();
  assert.equal(calls(), 1);
  resolve(success);
  await settle();
  assert.equal(card.loading, false);
  assert.equal(card.points.length, 1);
});
