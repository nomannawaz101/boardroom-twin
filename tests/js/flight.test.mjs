// The duplicate-submit guard (Phase 6, item 5): while a request is in flight, Start, Watch
// and every request button are disabled, and a second click does nothing.
import assert from "node:assert/strict";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";
import "./fake-dom.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const js = (name) => pathToFileURL(path.join(here, "..", "..", "static", "js", name)).href;
const { inFlight, setFlightButtons } = await import(js("flight.js"));
const render = await import(js("render.js"));

const later = () => {
  let finish;
  const promise = new Promise((resolve) => { finish = resolve; });
  return { promise, finish };
};

// A second click while the first is still running does nothing.
{
  let calls = 0;
  const pending = later();
  const click = inFlight(() => false, async () => { calls += 1; await pending.promise; });
  const first = click();
  await click();
  await click();
  assert.equal(calls, 1);
  pending.finish();
  await first;
  await click(); // done: the next click is a new request
  assert.equal(calls, 2);
}

// While the run is busy, no click starts anything.
{
  let busy = true;
  let calls = 0;
  const click = inFlight(() => busy, async () => { calls += 1; });
  await click();
  assert.equal(calls, 0);
  busy = false;
  await click();
  assert.equal(calls, 1);
}

// Every request button can be switched off and on at once.
{
  const buttons = [{ disabled: false }, { disabled: false }];
  const root = { querySelectorAll: (selector) => (selector === "[data-flight]" ? buttons : []) };
  setFlightButtons(root, true);
  assert.deepEqual(buttons.map((b) => b.disabled), [true, true]);
  setFlightButtons(root, false);
  assert.deepEqual(buttons.map((b) => b.disabled), [false, false]);
}

// Next and Try again buttons are request buttons: made disabled while in flight, and their
// handler runs once however often they are clicked.
{
  let busy = true;
  render.setFlightCheck(() => busy);
  const off = render.flightButton("Next: the final report →", "btn btn-primary", () => {});
  assert.equal(off.attrs["data-flight"], "");
  assert.ok("disabled" in off.attrs); // made while busy: disabled
  busy = false;
  let calls = 0;
  const pending = later();
  const next = render.flightButton("Next →", "btn btn-primary", async () => { calls += 1; await pending.promise; });
  assert.ok(!("disabled" in next.attrs));
  const first = next.listeners.click();
  next.listeners.click();
  next.listeners.click();
  assert.equal(calls, 1);
  pending.finish();
  await first;
  // A failure screen's one button is a request button too.
  const panel = render.failurePanel({ error: "network_lost" }, () => {}, () => {});
  const isFlight = (n) => n.attrs && "data-flight" in n.attrs;
  const found = [];
  const walk = (n) => { if (isFlight(n)) found.push(n); for (const c of n.children || []) walk(c); };
  walk(panel);
  assert.equal(found.length, 1);
  render.setFlightCheck(() => false);
}

process.stdout.write("flight: all checks passed\n");
