"use strict";

const $ = id => document.getElementById(id);
const display = $("screen");
const panel = display.getContext("2d", {willReadFrequently: true});
const ink = $("ink").getContext("2d");
const w = display.width, h = display.height;
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
let scene, original, frame, noticeTimer, offline = false, erasing = false;
let zoom = 1, focused = false, drawing = null, queue = Promise.resolve();
let pendingStrokes = [];

function status(state, label) {
  $("status").dataset.state = state;
  $("status").textContent = label;
}
function notify(text) {
  clearTimeout(noticeTimer);
  $("notice").textContent = text;
  $("notice").hidden = false;
  noticeTimer = setTimeout(() => { $("notice").hidden = true; }, 2000);
}
function report(event, elapsed) {
  $("scene").textContent = scene;
  $("surface").textContent = scene === "KPM Store" ? "Mac preview" : "ARM framebuffer";
  const line = document.createElement("li");
  const point = event.points[0];
  const detail = event.kind === "ink" ? event.points.length + " pts" :
                 point ? point[0] + ", " + point[1] : "";
  line.textContent = [event.kind, detail, "→", scene, elapsed + "ms"].filter(Boolean).join(" ");
  $("events").prepend(line);
  if ($("events").childElementCount > 60) $("events").lastChild.remove();
}

// Only this presentation layer approximates e-ink. The PNG remains unchanged.
function paint(reset, flash) {
  if (!frame) return;
  const levels = Number($("levels").value);
  const old = !reset && $("ghost").checked ? panel.getImageData(0, 0, w, h).data : null;
  panel.drawImage(frame, 0, 0);
  if (levels < 255 || old) {
    const image = panel.getImageData(0, 0, w, h);
    const data = image.data, step = 255 / levels;
    for (let i = 0; i < data.length; i += 4) {
      let shade = Math.round(data[i] / step) * step;
      if (old) shade = shade * .91 + old[i] * .09;
      data[i] = data[i + 1] = data[i + 2] = shade;
    }
    panel.putImageData(image, 0, 0);
  }
  if (flash && !reduced.matches)
    display.animate([{filter:"invert(1)"}, {filter:"invert(1)", offset:.6}, {filter:"invert(0)"}], 165);
}
async function request(event) {
  const {kind} = event;
  if (kind === "restart") status("", "Restarting");
  try {
    const response = await fetch("/event", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(event), signal: AbortSignal.timeout(10000)
    });
    if (!response.ok) throw new Error(await response.text());
    const file = await response.blob();
    const bitmap = await createImageBitmap(file);
    const previous = scene;
    scene = response.headers.get("X-Scene");
    erasing = response.headers.get("X-Eraser") === "1";
    original = file;
    frame?.close();
    frame = bitmap;
    const reset = ["frame", "restart", "refresh"].includes(kind);
    const pageTurn = scene === "Reader" && !["tick", "frame"].includes(kind);
    paint(reset, kind === "refresh" || ($("flash").checked && pageTurn && previous === "Reader"));
    status(scene === "Sleep" ? "" : "running", scene === "Sleep" ? "Sleeping" : "Demo running");
    display.setAttribute("aria-label", "Kindle Scribe display, " + scene);
    display.classList.toggle("note", scene === "Notebook");
    offline = false;
    $("error").hidden = true;
    if (kind !== "tick") report(event, response.headers.get("X-Render-ms"));
    if (kind === "restart") notify("Emulator restarted");
    if (kind === "refresh" && reduced.matches) notify("Display refreshed");
    if (scene === "KPM Store" && previous !== scene && previous !== "Sleep")
      notify("Store preview · Simulated packages");
  } catch (error) {
    offline = true;
    status("error", "Offline");
    $("error").hidden = false;
    $("error").querySelector("p").textContent =
      error instanceof TypeError ? "Check that the Mac emulator is running." : error.message;
  } finally {
    if (kind === "ink") {
      pendingStrokes.shift();
      redrawInk();
    }
  }
}
function send(kind, points = []) {
  queue = queue.then(() => request({kind, points}));
}
$("retry").onclick = () => send("frame");
$("reboot").onclick = () => send("restart");
document.querySelectorAll("[data-event]").forEach(b => b.onclick = () => send(b.dataset.event));
$("levels").onchange = () => {
  const bits = Math.log2(Number($("levels").value) + 1);
  $("depth").textContent = bits + "-bit grayscale";
  paint(true, false);
};
$("ghost").onchange = () => paint(true, false);
$("capture").onclick = () => {
  if (!original) return;
  const link = document.createElement("a");
  link.href = URL.createObjectURL(original);
  link.download = "scribe-" + scene.toLowerCase().replace(" ", "-") + "-" + Date.now() + ".png";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 5000);
};
$("help").onclick = () => $("shortcuts").showModal();
$("display").onclick = () => $("panel").showModal();
for (const modal of document.querySelectorAll("dialog")) {
  modal.querySelector("button").onclick = () => modal.close();
  modal.onclick = e => {
    const b = modal.getBoundingClientRect();
    if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom)
      modal.close();
  };
}
function inspect() {
  const inspector = $("inspector");
  inspector.hidden = !inspector.hidden;
  $("inspect").setAttribute("aria-expanded", String(!inspector.hidden));
}
$("inspect").onclick = inspect;
$("inspector").querySelector("button").onclick = inspect;
$("clear").onclick = () => $("events").replaceChildren();

function resize() {
  const viewport = $("viewport");
  const compact = matchMedia("(max-width: 700px), (max-height: 495px)").matches;
  const gap = focused ? 0 : compact ? 40 : 48;
  const pen = !focused && innerWidth > 850 ? .086 : 0;
  const sides = focused ? 0 : compact ? 24 : 168;
  const ratio = focused ? 4/3 : 1.186667;
  const base = Math.min((viewport.clientWidth - sides) / (1 + pen),
                        (viewport.clientHeight - gap) / ratio);
  const size = Math.max(100, Math.floor(base * zoom));
  viewport.classList.toggle("zoomed", zoom > 1);
  $("stage").style.setProperty("--size", size + "px");
  $("stage").style.setProperty("--pen", size * pen + "px");
  $("fit").textContent = zoom === 1 ? "Fit" : Math.round(100 * zoom) + "%";
  $("out").disabled = zoom <= .5;
  $("in").disabled = zoom >= 3;
}
function setZoom(z) {
  zoom = Math.min(3, Math.max(.5, z));
  resize();
  $("viewport").scrollLeft = ($("viewport").scrollWidth - $("viewport").clientWidth) / 2;
  $("viewport").scrollTop = 0;
}
$("out").onclick = () => setZoom(zoom - .25);
$("in").onclick = () => setZoom(zoom + .25);
$("fit").onclick = () => setZoom(1);
$("focus").onclick = () => {
  focused = document.body.classList.toggle("focus");
  $("focus").setAttribute("aria-label", focused ? "Exit focus mode" : "Focus mode");
  $("focus").querySelector("use").setAttribute("href", focused ? "#shrink" : "#expand");
  $("inspector").hidden = true;
  $("inspect").setAttribute("aria-expanded", "false");
  setZoom(1);
};
new ResizeObserver(resize).observe($("viewport"));
resize();

function coordinates(e) {
  const r = display.getBoundingClientRect();
  return [Math.floor((e.clientX - r.left) * w / r.width),
          Math.floor((e.clientY - r.top) * h / r.height),
          Math.round((e.pressure || .5) * 1024)];
}
function inside([x, y]) { return x >= 0 && y >= 0 && x < w && y < h; }
function segment(a, b, erasing) {
  ink.lineWidth = erasing ? 76 : 8 + b[2] / 50;
  ink.strokeStyle = erasing ? "#f9f9f9" : "#191919";
  ink.lineCap = "round";
  ink.beginPath();
  ink.moveTo(a[0], a[1]);
  ink.lineTo(b[0], b[1]);
  ink.stroke();
}
function redrawInk() {
  ink.clearRect(0, 0, w, h);
  for (const stroke of [...pendingStrokes, drawing]) {
    if (!stroke?.write) continue;
    stroke.points.forEach((p, i, points) => segment(points[Math.max(0, i - 1)], p, stroke.erase));
  }
}
display.onpointerdown = e => {
  if (drawing || e.button !== 0 || !scene) return;
  const point = coordinates(e);
  if (!inside(point)) return;
  display.setPointerCapture(e.pointerId);
  const write = scene === "Notebook" && point[1] >= 370 && point[1] < 2190;
  drawing = {id:e.pointerId, write, erase:erasing, points:[point]};
};
display.onpointermove = e => {
  const [x,y] = coordinates(e);
  $("position").textContent = x + ", " + y;
  if (drawing?.id !== e.pointerId || !drawing.write) return;
  const events = e.getCoalescedEvents?.();
  for (const sample of events?.length ? events : [e]) {
    const p = coordinates(sample);
    if (!inside(p) || p[1] < 370 || p[1] >= 2190) continue;
    segment(drawing.points.at(-1), p, drawing.erase);
    drawing.points.push(p);
  }
};
display.onpointerleave = () => { $("position").textContent = "—"; };
display.onpointercancel = () => { drawing = null; redrawInk(); };
display.onpointerup = e => {
  if (drawing?.id !== e.pointerId) return;
  const end = coordinates(e);
  const {points, write} = drawing;
  if (write) {
    if (inside(end) && end[1] >= 370 && end[1] < 2190) points.push(end);
    pendingStrokes.push(drawing);
    // Keep the entire path, including endpoints, within one guest input packet.
    const sampled = points.length <= 1024 ? points :
      Array.from({length:1024}, (_, i) => points[Math.round(i * (points.length - 1) / 1023)]);
    send("ink", sampled);
  } else if (inside(end)) {
    const dx = end[0] - points[0][0], dy = end[1] - points[0][1];
    if (scene === "Reader" && Math.abs(dx) > 250 && Math.abs(dx) > Math.abs(dy))
      send(dx < 0 ? "next" : "prev");
    else if (Math.hypot(dx, dy) < 140) send("tap", [end]);
  }
  drawing = null;
};
document.addEventListener("keydown", e => {
  if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || document.querySelector("dialog[open]")) return;
  const key = e.key.toLowerCase();
  const inputs = {h:"home", p:"power", r:"refresh", arrowleft:"prev", arrowright:"next"};
  const buttons = {s:"capture", f:"focus", i:"inspect", "?":"help", "+":"in", "=":"in", "-":"out", "0":"fit"};
  if (key === "escape") {
    if (!$("inspector").hidden) inspect();
    else if (focused) $("focus").click();
    else send("back");
  } else if (Object.hasOwn(inputs, key)) send(inputs[key]);
  else if (Object.hasOwn(buttons, key)) $(buttons[key]).click();
  else return;
  e.preventDefault();
});
function minuteTick() {
  setTimeout(() => {
    if (!document.hidden && !offline && scene !== "Sleep" && scene !== "KPM Store") send("tick");
    minuteTick();
  }, 60100 - Date.now() % 60000);
}
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && scene) send("tick");
});
send("frame");
minuteTick();
