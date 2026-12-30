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
function load(withStores = true, bannerCount = 0, reducedMotion = false) {
  const ids = Object.fromEntries(['menuToggle', 'navbarNav', 'storeSearch', 'storeSearchControl', 'storeNoResults', 'main_map', 'mapSearchLink'].map(id => [id, new Element()]));
  const cards = withStores ? [
    new Element({name: '청년마켓 스카이가든점', address: 'Sky Garden Phu My Hung', embed: 'https://www.google.com/maps?q=Sky+Garden&output=embed'}),
    new Element({name: 'DOM fixture only', address: 'Địa chỉ thử nghiệm', embed: 'https://www.google.com/maps?q=DOM+fixture&output=embed'})
  ] : [];
  cards.forEach((card, index) => card.href = 'https://www.google.com/maps/search/?query=fixture-' + index);
  if (!withStores) ['storeSearch', 'storeSearchControl', 'storeNoResults', 'main_map', 'mapSearchLink'].forEach(id => delete ids[id]);
  const navLinks = [new Element(), new Element()];

  const intervals = new Map();
  let intervalId = 0;
  const motionQuery = new Element();
  motionQuery.matches = reducedMotion;
  const window = {
    matchMedia: () => motionQuery,
    setInterval(fn, duration) {
      intervals.set(++intervalId, {fn, duration});
      return intervalId;
    },
    clearInterval(id) { intervals.delete(id); },
    addEventListener(name, fn) { this[name] = fn; }
  };
  if (bannerCount) {
    ['mainBanner', 'bannerSlides', 'bannerControls', 'bannerPrevious', 'bannerNext', 'bannerPosition'].forEach(id => {
      ids[id] = new Element();
    });
    ids.bannerControls.hidden = true;
    ids.bannerPlayback = new Element({playLabel: 'Play', pauseLabel: 'Pause'});
    ids.bannerPlayback.firstElementChild = new Element();
    const gallery = ids.bannerSlides;
    gallery.children = Array.from({length: bannerCount}, () => new Element());
    gallery.clientWidth = 160;
    gallery.scrollLeft = 0;
    gallery.scrollTo = function ({left, behavior}) {
      this.scrollLeft = left;
      this.lastScrollBehavior = behavior;
      this.emit('scroll');
    };
  }
  const doc = {
    hidden: false,
    documentElement: new Element(),
    getElementById: id => ids[id] || null,
    querySelectorAll: selector => selector === '.store-card' ? cards : selector === '#navbarNav a' ? navLinks : [],
    addEventListener(name, fn) { this[name] = fn; }
  };
  const script = fs.readFileSync(path.join(__dirname, '../source/assets/site.js'), 'utf8');
  vm.runInNewContext(script, {document: doc, window});
  return {ids, cards, doc, navLinks, intervals};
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

test('banners autoplay, wrap around and allow manual navigation', () => {
  const {ids, intervals} = load(true, 3);
  assert.equal(ids.bannerControls.hidden, false);
  assert.equal(ids.bannerPosition.textContent, '1 / 3');
  assert.equal(ids.bannerPosition.getAttribute('aria-live'), 'off');
  assert.deepEqual(ids.bannerSlides.children.map(slide => slide.inert), [false, true, true]);

  assert.equal(intervals.size, 1);
  const timer = [...intervals.values()][0];
  assert.equal(timer.duration, 5000);
  timer.fn();
  assert.equal(ids.bannerPosition.textContent, '2 / 3');
  assert.equal(ids.bannerSlides.lastScrollBehavior, 'smooth');

  ids.bannerNext.emit('click');
  assert.equal(ids.bannerPosition.textContent, '3 / 3');
  assert.equal(intervals.size, 0);
  assert.equal(ids.bannerPlayback.getAttribute('aria-label'), 'Play');
  const event = ids.mainBanner.emit('keydown', {key: 'ArrowRight'});
  assert.equal(event.defaultPrevented, true);
  assert.equal(ids.bannerPosition.textContent, '1 / 3');
  assert.equal(ids.bannerSlides.lastScrollBehavior, 'auto');

  ids.bannerPrevious.emit('click');
  assert.equal(ids.bannerPosition.textContent, '3 / 3');
  assert.equal(ids.bannerPosition.getAttribute('aria-live'), 'polite');
});

test('banner controls pause for swiping, hover and reduced motion', () => {
  const {ids, intervals, doc} = load(false, 2, true);
  assert.equal(intervals.size, 0);
  assert.equal(ids.bannerPlayback.getAttribute('aria-label'), 'Play');
  ids.bannerNext.emit('click');
  assert.equal(ids.bannerSlides.lastScrollBehavior, 'auto');

  ids.bannerPlayback.emit('click');
  assert.equal(intervals.size, 1);
  ids.mainBanner.emit('pointerenter', {pointerType: 'mouse'});
  assert.equal(intervals.size, 0);
  ids.mainBanner.emit('pointerleave', {pointerType: 'mouse'});
  assert.equal(intervals.size, 1);
  doc.hidden = true;
  doc.visibilitychange();
  assert.equal(intervals.size, 0);
  doc.hidden = false;
  doc.visibilitychange();
  assert.equal(intervals.size, 1);

  ids.bannerSlides.emit('pointerdown', {pointerType: 'touch'});
  ids.bannerSlides.scrollLeft = 0;
  ids.bannerSlides.emit('scroll');
  assert.equal(ids.bannerPosition.textContent, '1 / 2');
  assert.equal(intervals.size, 0);
});

test('a single banner does not start a slideshow', () => {
  const {ids, intervals} = load(true, 1);
  assert.equal(ids.bannerControls.hidden, true);
  assert.equal(intervals.size, 0);
});
