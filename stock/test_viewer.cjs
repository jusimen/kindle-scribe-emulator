// Run with node --test stock/test_viewer.cjs. Use a virtual clock to avoid
// relying on host load, a running guest, or real timers.
const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = ["viewer.js", "notebooks.js"]
  .map(file => fs.readFileSync(__dirname + "/viewer/" + file, "utf8")).join("\n");
const settle = () => new Promise(resolve => setImmediate(resolve));

function viewer(onInput = () => ({ok: true, status: 204})) {
  const controls = new Map(), frames = [], inputs = [], timers = new Map();
  const draws = [], replies = [];
  let time = 0, serial = 0, lists = 0, hold, decoding;
  const control = key => {
    if (!controls.has(key)) controls.set(key, {
      style: {}, dataset: {}, classList: {toggle() {}},
      getAttribute(name) { return this[name]; },
      setAttribute(name, value) { this[name] = value; },
      click() { if (!this.disabled) this.onclick(); },
      showModal() { this.open = true; },
      close() { this.open = false; this.onclose(); },
      replaceChildren() {},
      querySelector: control,
      getContext() { return {drawImage(frame, x, y) { draws.push([x, y, frame.height]); }, clearRect() {}}; },
      setPointerCapture() {}, animate() {},
      getBoundingClientRect() { return {width: 930, height: 1240, left: 50, top: -220}; }
    });
    return controls.get(key);
  };
  const view = control("#view");
  Object.assign(view, {width: 1860, height: 2480, hidden: true});
  const auto = control("#auto");
  auto.checked = true;
  const trail = control("#pen-feedback"), lines = new Set(), motion = {matches: false};
  trail.append = line => lines.add(line);
  trail.replaceChildren = () => lines.clear();
  function setTimer(callback, ms) {
    timers.set(++serial, {callback, at: time + ms});
    return serial;
  }
  const document = {
    querySelector: control,
    createElementNS(namespace, tag) {
      assert.equal(namespace, "http://www.w3.org/2000/svg");
      assert.equal(tag, "polyline");
      return {
        setAttribute(name, value) { this[name] = value; },
        animate(frames, options) {
          const animation = {};
          setTimer(() => animation.onfinish(), options.duration);
          return animation;
        },
        remove() { lines.delete(this); }
      };
    }
  };
  vm.runInNewContext(source, {
    document, window: {addEventListener() {}}, AbortController,
    matchMedia: () => motion, performance: {now: () => time},
    createImageBitmap: async ({width, height}) => {
      if (decoding) await decoding;
      return {width, height, close() {}};
    },
    setTimeout: setTimer,
    clearTimeout(id) { timers.delete(id); },
    async fetch(path, options) {
      if (path === "/input") {
        const event = JSON.parse(options.body);
        inputs.push(event);
        if (hold) await hold;
        return onInput(event);
      }
      if (path === "/notebooks") {
        lists++;
        return {ok: true, json: async () => []};
      }
      const tag = options.headers["If-None-Match"];
      frames.push({time, tag, rows: options.headers["X-Frame-Rows"]});
      const reply = replies.shift();
      const headers = {ETag: reply?.tag ?? '"guest"', "X-Frame-Row": reply?.row};
      return {ok: true, status: tag && !decoding && !reply ? 204 : 200,
              headers: {get: key => headers[key] ?? null},
              blob: async () => ({width: reply?.width ?? view.width, height: reply?.height ?? view.height})};
    }
  });
  async function advance(ms = 0) {
    const target = time + ms;
    await settle();
    while (timers.size) {
      const [id, job] = [...timers].sort((a, b) => a[1].at - b[1].at)[0];
      if (job.at > target) break;
      time = job.at;
      timers.delete(id);
      job.callback();
      await settle();
    }
    time = target;
  }
  function pauseInput() {
    let resume;
    hold = new Promise(resolve => { resume = resolve; });
    return resume;
  }
  function pauseDecode() {
    let resume;
    decoding = new Promise(resolve => { resume = resolve; });
    return () => { decoding = null; resume(); };
  }
  return {advance, control, view, inputs, frames, pauseInput, pauseDecode, replies, draws,
          document, motion, trail: () => [...lines].map(line => line.points),
          paints: () => draws.length, lists: () => lists};
}

const point = x => ({button: 0, pointerId: 7, clientX: 100 + x, clientY: 100});

test("canvas restoration rebuilds all pixels before another incremental update", async () => {
  const m = viewer();
  await m.advance(400);
  assert.equal(m.frames.at(-1).rows, "1");
  m.view.oncontextrestored();
  await m.advance();
  assert.equal(m.frames.at(-1).tag, undefined);
  assert.equal(m.frames.at(-1).rows, undefined);
  assert.deepEqual(m.draws.at(-1), [0, 0, m.view.height]);
  assert.equal(m.paints(), 2);
});

test("unchanged polls skip repaint, explicit refresh gets a full image", async () => {
  const m = viewer();
  await m.advance(800);
  assert.deepEqual(m.frames.map(x => x.time), [0, 400, 800]);
  assert.equal(m.frames[1].tag, '"guest"');
  assert.equal(m.frames[0].rows, undefined);
  assert.equal(m.frames[1].rows, "1");
  assert.equal(m.paints(), 1);
  m.control("#refresh").onclick();
  await m.advance();
  assert.equal(m.frames.at(-1).tag, undefined);
  assert.equal(m.frames.at(-1).rows, undefined);
  assert.equal(m.paints(), 2);
});

test("conditional PNG strips paint at native row offsets, including row zero", async () => {
  const m = viewer();
  await m.advance();
  m.replies.push({tag: '"a"', row: "2400", height: 80}, {tag: '"b"', row: "0", height: 16},
                 {tag: '"c"'});
  await m.advance(1600);
  assert.deepEqual(m.draws, [[0, 0, 2480], [0, 2400, 80], [0, 0, 16], [0, 0, 2480]]);
  assert.deepEqual(m.frames.map(x => x.tag), [undefined, '"guest"', '"a"', '"b"', '"c"']);
});

test("a bad strip is discarded and the canvas recovers with a fresh full frame", async () => {
  for (const bad of [{row: "2479", height: 2}, {row: "-1", height: 1}, {row: "NaN", height: 1},
                     {row: "20", width: 900, height: 5}, {height: 5}]) {
    const m = viewer();
    await m.advance();
    m.replies.push(bad);
    await m.advance(400);
    assert.deepEqual(m.draws, [[0, 0, 2480], [0, 0, 2480]]);
    assert.equal(m.frames.at(-1).tag, undefined);
    assert.equal(m.frames.at(-1).rows, undefined);
  }
});

test("input takes priority, batches preserve order, release speeds up refresh", async () => {
  const m = viewer();
  await m.advance();
  const resume = m.pauseInput();
  m.view.onpointerdown(point(0));
  assert.equal(m.inputs[0].kind, "press");
  for (let i = 1; i <= 70; i++) m.view.onpointermove(point(i));
  m.view.onpointerup(point(71));
  await m.advance(300);
  assert.equal(m.frames.length, 1);
  resume();
  await m.advance(150);
  assert.deepEqual(m.inputs.map(x => x.kind), ["press", "move", "move", "move", "release"]);
  assert.deepEqual(m.inputs.map(x => x.points.length / 2), [1, 32, 32, 6, 1]);
  const expected = Array.from({length: 72}, (_, i) => [100 + 2 * i, 640]).flat();
  assert.deepEqual(m.inputs.flatMap(x => x.points), expected);
  assert.deepEqual(m.frames.slice(1).map(x => x.time), [300, 340, 380, 420]);
});

test("a held press shows feedback immediately and polls on input completion", async () => {
  const m = viewer();
  await m.advance(250);
  const resume = m.pauseInput();
  m.view.onpointerdown(point(10));
  assert.deepEqual(m.control("#tap-feedback").style, {left: "110px", top: "100px"});
  assert.deepEqual(m.trail(), []);
  await m.advance(73);
  assert.equal(m.frames.length, 1);
  resume();
  await m.advance();
  assert.deepEqual(m.frames.map(x => x.time), [0, 323]);
  m.view.onpointerup(point(10));
  await m.advance();
  assert.equal(m.inputs.at(-1).kind, "release");
});

test("active refresh includes decoding time, idle refresh waits the full 400 ms", async () => {
  const m = viewer();
  const finishBoot = m.pauseDecode();
  await m.advance(100);
  finishBoot();
  await m.advance(400);
  assert.deepEqual(m.frames.map(x => x.time), [0, 500]);
  const resume = m.pauseDecode();
  m.control("#back").click();
  await m.advance(33);
  assert.equal(m.paints(), 1);
  resume();
  await m.advance(7);
  assert.equal(m.paints(), 2);
  assert.deepEqual(m.frames.map(x => x.time), [0, 500, 500, 540]);
});

test("release during a slow frame schedules one follow-up and never overlaps", async () => {
  const m = viewer();
  await m.advance(50);
  const resume = m.pauseDecode();
  m.view.onpointerdown(point(10));
  await m.advance(110);
  m.view.onpointerup(point(10));
  await m.advance(120);
  assert.deepEqual(m.frames.map(x => x.time), [0, 50]);
  resume();
  await m.advance();
  assert.deepEqual(m.frames.map(x => x.time), [0, 50, 280]);
});

test("manual mode keeps the one refresh on release with no polling while held", async () => {
  const m = viewer();
  await m.advance();
  const auto = m.control("#auto");
  auto.checked = false;
  auto.onchange();
  m.view.onpointerdown(point(10));
  await m.advance(600);
  assert.equal(m.frames.length, 1);
  m.view.onpointerup(point(10));
  await m.advance(600);
  assert.deepEqual(m.frames.map(x => x.time), [0, 600]);
});

test("a busy pen stream can still display the guest's ink", async () => {
  const m = viewer();
  await m.advance();
  const resume = m.pauseInput();
  m.control("#pen").onclick();
  m.view.onpointerdown(point(1));
  assert.equal(m.inputs[0].kind, "pen");
  assert.deepEqual(m.control("#tap-feedback").style, {});
  await m.advance(300);
  assert.deepEqual(m.frames.map(x => x.time), [0, 80, 160, 240]);
  resume();
  m.view.onpointercancel(point(2));
  await m.advance();
  assert.equal(m.inputs.at(-1).kind, "cancel");
});

test("manual pen feedback follows sampled pixels and expires independently of the guest", async () => {
  const m = viewer();
  await m.advance();
  const auto = m.control("#auto");
  auto.checked = false;
  auto.onchange();
  const resume = m.pauseInput();
  m.control("#pen").click();
  m.view.onpointerdown(point(0));
  assert.deepEqual(m.trail(), ["100,640 100,640"]);
  await m.advance(100);
  m.view.getBoundingClientRect = () => ({width: 465, height: 620, left: 80, top: -60});
  m.view.onpointermove({...point(10), getCoalescedEvents: () => [point(5), point(7), point(10)]});
  m.view.onpointerup({...point(500), clientY: 800});
  const segments = ["100,640 108,640 120,640", "120,640 1859,2479"];
  assert.deepEqual(m.trail(), ["100,640 100,640", ...segments]);
  await m.advance(100);
  assert.deepEqual(m.trail(), segments);
  await m.advance(100);
  assert.deepEqual(m.trail(), []);
  assert.equal(m.frames.length, 1);
  assert.deepEqual(m.draws, [[0, 0, 2480]]);
  resume();
  await m.advance();
  assert.deepEqual(m.inputs.flatMap(event => event.points), [100, 640, 108, 640, 120, 640, 1859, 2479]);
});

test("pen feedback clears on cancellation and hiding and respects reduced motion", async () => {
  const m = viewer();
  await m.advance();
  m.control("#pen").click();
  m.view.onpointerdown(point(1));
  m.view.onpointercancel(point(1));
  assert.deepEqual(m.trail(), []);
  m.view.onpointerdown(point(2));
  m.view.onpointerup(point(3));
  assert.equal(m.trail().length, 2);
  m.document.hidden = true;
  m.document.onvisibilitychange();
  assert.deepEqual(m.trail(), []);
  m.document.hidden = false;
  m.document.onvisibilitychange();
  m.motion.matches = true;
  m.view.onpointerdown(point(4));
  m.view.onpointermove(point(5));
  m.view.onpointerup(point(6));
  assert.deepEqual(m.trail(), []);
  await m.advance(300);
  assert.deepEqual(m.inputs.slice(-3).map(event => event.kind), ["pen", "move", "release"]);
});

test("coalesced pen events share batches without losing points or duplicating pixels", async () => {
  const m = viewer();
  await m.advance();
  m.control("#pen").click();
  m.view.onpointerdown(point(0));
  const samples = Array.from({length: 66}, (_, i) => point(i));
  m.view.onpointermove({...point(20), getCoalescedEvents: () => samples.slice(0, 21)});
  m.view.onpointermove({...point(65), getCoalescedEvents: () => samples.slice(20)});
  m.view.onpointerup(point(66));
  await m.advance();
  assert.deepEqual(m.inputs.map(x => x.kind), ["pen", "move", "move", "move", "release"]);
  assert.deepEqual(m.inputs.map(x => x.points.length / 2), [1, 32, 32, 1, 1]);
  assert.deepEqual(m.inputs.flatMap(x => x.points),
                   Array.from({length: 67}, (_, i) => [100 + 2 * i, 640]).flat());
});

test("the guest's Notebooks action opens the existing launcher once", async () => {
  let activeTab = false;
  const m = viewer(event => activeTab && event.kind === "release"
    ? {ok: true, status: 200, json: async () => ({action: "notebooks"})}
    : {ok: true, status: 204});
  const dialog = m.control("#notebook-dialog");
  const tap = () => {
    const p = {...point(530), clientY: 980};
    m.view.onpointerdown(p);
    m.view.onpointerup(p);
  };
  await m.advance();
  tap();
  await m.advance();
  assert.equal(m.lists(), 0); // Same coordinates in another Kindle view.
  activeTab = true;
  const resume = m.pauseInput();
  tap();
  tap();
  assert.equal(m.lists(), 0);
  resume();
  await m.advance(800);
  assert.equal(dialog.open, true);
  assert.equal(m.lists(), 1);
  m.control("#close-notebooks").click();
  m.control("#notebooks").click();
  await m.advance();
  assert.equal(dialog.open, true);
  assert.equal(m.lists(), 2);
});
