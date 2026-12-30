// Standard-library DOM adapter tests, not a claim of a real-browser run.
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

class Element {
  constructor(data = {}) {
    this.dataset = data;
    this.hidden = false;
    this.attributes = {};
    this.listeners = {};
    this.classes = new Set();
    this.classList = {
      add: value => this.classes.add(value),
      remove: value => this.classes.delete(value),
      toggle: (value, force) => force ? this.classes.add(value) : this.classes.delete(value)
    };
  }
  addEventListener(name, fn) { this.listeners[name] = fn; }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  getAttribute(name) { return this.attributes[name]; }
  focus() { this.focused = true; }
  emit(name, attrs = {}) {
    const event = { button: 0, preventDefault() { this.defaultPrevented = true; }, ...attrs };
    this.listeners[name]?.(event);
    return event;
  }
}
function load(withStores = true) {
  const ids = Object.fromEntries(['menuToggle', 'navbarNav', 'storeSearch', 'storeSearchControl', 'storeNoResults', 'main_map', 'mapSearchLink'].map(id => [id, new Element()]));
  const cards = withStores ? [
    new Element({name: '청년마켓 스카이가든점', address: 'Sky Garden Phu My Hung', embed: 'https://www.google.com/maps?q=Sky+Garden&output=embed'}),
    new Element({name: 'DOM fixture only', address: 'Địa chỉ thử nghiệm', embed: 'https://www.google.com/maps?q=DOM+fixture&output=embed'})
  ] : [];
  cards.forEach((card, index) => card.href = 'https://www.google.com/maps/search/?query=fixture-' + index);
  if (!withStores) ['storeSearch', 'storeSearchControl', 'storeNoResults', 'main_map', 'mapSearchLink'].forEach(id => delete ids[id]);
  const navLinks = [new Element(), new Element()];
  const doc = {
    documentElement: new Element(),
    getElementById: id => ids[id] || null,
    querySelectorAll: selector => selector === '.store-card' ? cards : selector === '#navbarNav a' ? navLinks : [],
    addEventListener(name, fn) { this[name] = fn; }
  };
  const script = fs.readFileSync(path.join(__dirname, '../source/assets/site.js'), 'utf8');
  vm.runInNewContext(script, {document: doc});
  return {ids, cards, doc, navLinks};
}

test('mobile menu expands, closes on navigation and Escape', () => {
  const {ids, doc, navLinks} = load();
  assert.equal(ids.menuToggle.hidden, false);
  ids.menuToggle.emit('click');
  assert.equal(ids.menuToggle.getAttribute('aria-expanded'), 'true');
  assert.ok(ids.navbarNav.classes.has('menu-open'));
  navLinks[0].emit('click');
  assert.equal(ids.menuToggle.getAttribute('aria-expanded'), 'false');
  ids.menuToggle.emit('click');
  doc.keydown({key: 'Escape'});
  assert.equal(ids.menuToggle.getAttribute('aria-expanded'), 'false');
  assert.equal(ids.menuToggle.focused, true);
});
test('store search matches Korean, case and Vietnamese accents and restores all', () => {
  const {ids, cards} = load();
  assert.equal(ids.storeSearchControl.hidden, false);
  for (const [query, expected] of [['스카이가든', [false, true]], [' PHU MY ', [false, true]], ['dia chi', [true, false]], ['no match', [true, true]], ['', [false, false]]]) {
    ids.storeSearch.value = query;
    ids.storeSearch.emit('input');
    assert.deepEqual(cards.map(card => card.hidden), expected);
    assert.equal(ids.storeNoResults.hidden, !expected.every(Boolean));
  }
});
test('selecting a store updates map, address link and active state', () => {
  const {ids, cards} = load();
  const event = cards[1].emit('click');
  assert.equal(event.defaultPrevented, true);
  assert.equal(ids.main_map.src, cards[1].dataset.embed);
  assert.equal(ids.mapSearchLink.href, cards[1].href);
  assert.equal(cards[1].getAttribute('aria-current'), 'true');
  assert.equal(cards[0].getAttribute('aria-current'), 'false');
  assert.ok(cards[1].classes.has('active'));
  const modified = cards[0].emit('click', {ctrlKey: true});
  assert.notEqual(modified.defaultPrevented, true);
});
test('empty store lists do not throw', () => { load(false); });
