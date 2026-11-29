// Busy and failure states in the page (Phase 6, item 4): one failure screen per case, each
// saying what happened and what is kept, with one button; and the busy retry with its notice.
import assert from "node:assert/strict";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";
import { byClass, holderOf } from "./fake-dom.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const js = (name) => pathToFileURL(path.join(here, "..", "..", "static", "js", name)).href;
const labels = await import(js("labels.js"));
const render = await import(js("render.js"));
const api = await import(js("api.js"));

const RETRY = "Try this step again";
const SAMPLE = "Watch the recorded sample instead";

// Each case: the failed request, the screen it gets, and its one button.
const CASES = [
  [{ error: "not_a_brief", message: "This does not look like a client brief." }, "brief_checks", SAMPLE],
  [{ error: "input_blocked", message: "Check the brief." }, "brief_checks", SAMPLE],
  [{ error: "bad_passcode", message: "That passcode is not right." }, "passcode", SAMPLE],
  [{ error: "step_failed", cause: "service_busy", message: "busy" }, "busy", RETRY],
  [{ error: "rate_limited", message: "busy" }, "busy", RETRY],
  [{ error: "step_failed", cause: "quota_exhausted", message: "limit" }, "quota", SAMPLE],
  [{ error: "step_failed", cause: "timed_out", message: "time" }, "timed_out", RETRY],
  [{ error: "state_refused", message: "refused" }, "state_refused", SAMPLE],
  [{ error: "network_lost", message: "lost" }, "network_lost", RETRY],
  [{ error: "step_failed", cause: "call_cap", message: "cap" }, "call_cap", SAMPLE],
  [{ error: "budget_used_up", message: "The live budget is used up." }, "stopped", SAMPLE],
  [{ error: "step_failed", cause: "invalid_answer", message: "The model returned an answer the checks could not use. Please retry." }, "step_failed", RETRY],
];

for (const [result, key, label] of CASES) {
  const failure = labels.failureFor(result);
  assert.equal(failure.key, key, JSON.stringify(result));
  assert.ok(failure.title && failure.what && failure.kept, key); // what happened, what is kept
  let clicked = "";
  const panel = render.failurePanel(result, () => { clicked = "retry"; }, () => { clicked = "sample"; });
  const buttons = byClass(holderOf([panel]), "btn");
  assert.equal(buttons.length, 1, key);
  assert.equal(buttons[0].textContent, label, key);
  buttons[0].listeners.click();
  assert.equal(clicked, label === RETRY ? "retry" : "sample", key);
  assert.equal(panel.attrs.role, "alert");
}

// Without a recorded sample to show, the one button tries the step again.
{
  const panel = render.failurePanel({ error: "state_refused" }, () => {}, null);
  assert.equal(byClass(holderOf([panel]), "btn")[0].textContent, RETRY);
}

// The screens say plainly what is kept; the wording lives in labels.js.
assert.equal(labels.BUSY_RETRYING, "The service is busy. Retrying in a few seconds…");
assert.equal(labels.FAILURES.network_lost.kept, "Everything on screen is kept in this page.");
assert.match(labels.failureFor({ error: "not_a_brief", message: "This does not look like a client brief." }).what, /client brief/);

// The API helper: a lost connection, and a host's own busy or timeout page.
{
  globalThis.fetch = async () => { throw new TypeError("Failed to fetch"); };
  assert.equal((await api.callApi("/api/draft", {})).error, "network_lost");
  const page = (status) => async () => ({ ok: false, status, json: async () => { throw new Error("html"); } });
  globalThis.fetch = page(503);
  assert.equal((await api.callApi("/api/draft", {})).cause, "service_busy");
  globalThis.fetch = page(504);
  assert.equal((await api.callApi("/api/draft", {})).cause, "timed_out");
  globalThis.fetch = page(500);
  assert.equal((await api.callApi("/api/draft", {})).error, "step_failed");
}

// Busy: the page says it is retrying, tries again BUSY_RETRIES times, then gives up.
{
  const answer = (body) => async () => ({ ok: true, status: 200, json: async () => body });
  const busy = { error: "step_failed", cause: "service_busy", retry: true, message: "busy" };
  let calls = 0;
  globalThis.fetch = async () => { calls += 1; return answer(busy)(); };
  const notices = [];
  api.setBusyPause(() => 0);
  const result = await api.callStage("/api/draft", {}, (on) => notices.push(on));
  assert.equal(calls, 1 + api.BUSY_RETRIES);
  assert.deepEqual(notices, [true, true, false]);
  assert.equal(labels.failureFor(result).key, "busy");

  // Busy once, then an answer: the run goes on and the notice goes away.
  let n = 0;
  globalThis.fetch = async () => { n += 1; return answer(n === 1 ? busy : { claims: [] })(); };
  const seen = [];
  const ok = await api.callStage("/api/draft", {}, (on) => seen.push(on));
  assert.deepEqual(ok, { claims: [] });
  assert.deepEqual(seen, [true, false]);

  // Not busy: no retry at all (a refused state or a quota is never repeated).
  calls = 0;
  globalThis.fetch = async () => { calls += 1; return answer({ error: "step_failed", cause: "quota_exhausted" })(); };
  await api.callStage("/api/draft", {});
  assert.equal(calls, 1);
}

process.stdout.write("failures: all checks passed\n");
