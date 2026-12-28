"use strict";

const view = document.querySelector("#view");
const context = view.getContext("2d");
const auto = document.querySelector("#auto");
const refresh = document.querySelector("#refresh");
const statusText = document.querySelector("#status");
const empty = document.querySelector("#empty");
const hint = document.querySelector("#hint");
const zoom = document.querySelector("#zoom");
const pen = document.querySelector("#pen");
const back = document.querySelector("#back");
const notebooksButton = document.querySelector("#notebooks");
const ripple = document.querySelector("#tap-feedback");
const trail = document.querySelector("#pen-feedback");
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const feedback = document.querySelector("#launch-feedback");
const inputQueue = [];
let timer, feedbackTimer, pointer, frameTag;
let sending = false, capturing = false, connected = false;
let pendingFrame = false, forceFrame = false;
let fastUntil = 0, activeUntil = 0, frameStarted = 0;
const started = performance.now();

function notice(message, duration = 3000) {
  clearTimeout(feedbackTimer);
  feedback.textContent = message;
  if (message) feedbackTimer = setTimeout(() => { feedback.textContent = ""; }, duration);
}

pen.onclick = () => {
  cancelPointer();
  const drawing = pen.getAttribute("aria-pressed") !== "true";
  pen.setAttribute("aria-pressed", String(drawing));
  view.classList.toggle("drawing", drawing);
  hint.textContent = drawing ? "Pen on · Turn off to navigate" : "Touch, mouse or pen · Pointer input";
};
pen.disabled = notebooksButton.disabled = true;
back.onclick = () => {
  if (pen.getAttribute("aria-pressed") === "true") pen.click();
  cancelPointer();
  notice("");
  send({}, "back", []);
};

zoom.onclick = () => {
  const active = view.parentElement.classList.toggle("zoomed");
  zoom.setAttribute("aria-pressed", String(active));
  zoom.textContent = active ? "Fit screen" : "Zoom in";
};

function show(message) {
  const missing = Boolean(message);
  view.hidden = hint.hidden = missing;
  empty.hidden = !missing;
  if (missing) {
    frameTag = null;
    cancelPointer();
    if (connected || performance.now() - started > 200000) {
      empty.querySelector("p").textContent = "Waiting for the guest display. Check the emulator terminal if this persists.";
    }
    context.clearRect(0, 0, view.width, view.height);
    empty.querySelector("h2").textContent = message;
  }
  if (!missing) connected = true;
  back.disabled = pen.disabled = notebooksButton.disabled = zoom.disabled = missing;
  statusText.dataset.state = missing ? "" : "running";
  statusText.textContent = missing ? "Connecting" : "Live display";
}

// A release acknowledges delivery, not painting. Check for the first repaint
// quickly and keep checking while the stock app changes screens.
function afterAction(duration = 4000) {
  const now = performance.now();
  fastUntil = now + 1000;
  activeUntil = Math.max(activeUntil, now + duration);
  schedule(true);
}

function schedule(immediate = false) {
  clearTimeout(timer);
  pendingFrame ||= immediate;
  if (capturing || document.hidden || (!auto.checked && !pendingFrame)) return;
  const now = performance.now();
  // During interaction, include the guest capture, transfer and PNG decode
  // in our interval. Keep the full idle delay between completed requests.
  const interval = pointer || now < fastUntil ? 40 : now < activeUntil ? 160 : 0;
  const delay = pendingFrame ? 0 : view.hidden ? 2500 :
    interval ? Math.max(4, frameStarted + interval - now) : 400;
  timer = setTimeout(request, delay);
}

async function request() {
  const now = performance.now();
  if (sending) {
    // Input and frames share one serial port. drainInput wakes us as soon as
    // the queue empties. Also give continuous pen strokes a WetInk deadline.
    pendingFrame = true;
    if (!pointer?.drawing) return;
    const wait = Math.max(pointer.started, frameStarted) + 80 - now;
    if (wait > 0) {
      timer = setTimeout(request, wait);
      return;
    }
  }
  frameStarted = now;
  capturing = true;
  const base = !forceFrame && frameTag;
  const headers = base ? {"If-None-Match": base, "X-Frame-Rows": "1"} : {};
  pendingFrame = forceFrame = false;
  try {
    const response = await fetch("/frame", {headers});
    if (response.status === 204) return;
    if (!response.ok) {
      if (!connected) {
        const progress = await fetch("/stage");
        if (progress.ok) return show(await progress.text());
      }
      return show(await response.text() || "Display unavailable");
    }
    const frame = await createImageBitmap(await response.blob());
    try {
      const row = response.headers.get("X-Frame-Row");
      const top = row === null ? 0 : Number(row);
      const fits = row === null ? frame.height === view.height :
        base && /^\d+$/.test(row) && top + frame.height <= view.height;
      if (!fits || frame.width !== view.width) throw new Error("Invalid display dimensions");
      context.drawImage(frame, 0, top);
    } finally {
      frame.close();
    }
    frameTag = response.headers.get("ETag");
    if (view.hidden) show("");
  } catch {
    // Recover a failed conditional update once, from a complete image.
    if (base) pendingFrame = forceFrame = true;
    else show("Display unavailable");
  } finally {
    capturing = false;
    schedule();
  }
}

refresh.onclick = view.oncontextrestored = () => {
  // A restored canvas needs a full repaint, even when the guest is idle.
  frameTag = null;
  forceFrame = true;
  schedule(true);
};
auto.onchange = () => schedule(auto.checked);
document.onvisibilitychange = () => {
  if (document.hidden) cancelPointer();
  schedule(!document.hidden && auto.checked);
};

function point(e, r = view.getBoundingClientRect()) {
  const pixel = (offset, size, extent) => Math.max(0, Math.min(size - 1, Math.floor(offset * size / extent)));
  return [pixel(e.clientX - r.left, view.width, r.width),
          pixel(e.clientY - r.top, view.height, r.height)];
}
// One fading line per pointer event, in the same coordinates as the guest.
// Its lifetime is independent of frame updates, even with auto-refresh off.
function tracePen(points) {
  if (reducedMotion.matches) return;
  const line = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
  line.setAttribute("points", points.join(" "));
  trail.append(line);
  const fade = line.animate([{opacity: 1}, {opacity: 0}],
                            {duration: 200, easing: "ease-in", fill: "forwards"});
  fade.onfinish = () => line.remove();
}

function send(stroke, kind, points) {
  inputQueue.push({stroke, kind, points});
  if (!sending) drainInput();
}

async function drainInput() {
  sending = true;
  while (inputQueue.length) {
    const {stroke, kind, points} = inputQueue.shift();
    if (stroke.cancelled && kind !== "cancel") continue;
    try {
      const input = await fetch("/input", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({kind, id:stroke.id, points}),
        keepalive: kind === "cancel"
      });
      if (!input.ok) throw new Error();
      if (input.status === 200 && (await input.json()).action === "notebooks") {
        notebooksButton.click();
        continue;
      }
      if (kind === "release") afterAction();
      if (kind === "back") afterAction(12000);
    } catch {
      if (stroke.cancelled) continue;
      if (stroke.id) {
        stroke.cancelled = true;
        if (stroke.drawing) trail.replaceChildren();
        if (pointer === stroke) pointer = null;
        inputQueue.unshift({stroke, kind:"cancel", points:[]});
      }
      notice("Input unavailable. Please try again.");
      schedule();
    }
  }
  sending = false;
  if (pendingFrame) schedule();
}
function cancelPointer() {
  trail.replaceChildren();
  if (!pointer) return;
  pointer.cancelled = true;
  send(pointer, "cancel", []);
  pointer = null;
}
view.onpointerdown = e => {
  if (pointer || e.button !== 0 || view.hidden) return;
  view.setPointerCapture(e.pointerId);
  const drawing = pen.getAttribute("aria-pressed") === "true";
  pointer = {device:e.pointerId, id:1 + Math.floor(Math.random() * 0x7fffffff),
             drawing, last:point(e), started:performance.now()};
  send(pointer, drawing ? "pen" : "press", pointer.last);
  if (drawing) {
    tracePen([pointer.last, pointer.last]);
  } else {
    // Both client coordinates and this indicator are viewport-relative,
    // including when the canvas is zoomed or scrolled. Never paint the canvas.
    ripple.style.left = e.clientX + "px";
    ripple.style.top = e.clientY + "px";
    const reduced = reducedMotion.matches;
    ripple.animate([{opacity: 0.85, transform: reduced ? "none" : "scale(.55)"},
                    {opacity: 0, transform: reduced ? "none" : "scale(1.25)"}],
                   {duration: 230, easing: "ease-out"});
  }
  schedule(auto.checked);
};
view.onpointermove = e => {
  const stroke = pointer;
  if (stroke?.device !== e.pointerId) return;
  const samples = e.getCoalescedEvents?.();
  const bounds = view.getBoundingClientRect();
  const segment = stroke.drawing ? [stroke.last] : null;
  // Fill unsent batches in place, up to 32 x/y pairs per bridge request.
  let batch = inputQueue.at(-1);
  for (const sample of samples?.length ? samples : [e]) {
    const p = point(sample, bounds);
    if (p[0] === stroke.last[0] && p[1] === stroke.last[1]) continue;
    if (batch?.kind !== "move" || batch.stroke !== stroke || batch.points.length === 64) {
      batch = {stroke, kind:"move", points:[]};
      inputQueue.push(batch);
    }
    batch.points.push(...p);
    segment?.push(p);
    stroke.last = p;
  }
  if (!sending && inputQueue.length) drainInput();
  if (segment?.length > 1) tracePen(segment);
};
view.onpointerup = e => {
  const stroke = pointer;
  if (stroke?.device !== e.pointerId) return;
  const end = point(e);
  send(stroke, "release", end);
  pointer = null;
  if (stroke.drawing && (stroke.last[0] !== end[0] || stroke.last[1] !== end[1])) {
    tracePen([stroke.last, end]);
  }
};
view.onpointercancel = view.onlostpointercapture = e => {
  if (pointer?.device === e.pointerId) cancelPointer();
};
window.addEventListener("blur", cancelPointer);
window.addEventListener("pagehide", cancelPointer);
schedule(true);
