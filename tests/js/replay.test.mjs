// The recorded sample run replays through the same API helper: every stage request is answered
// from the recording, with no network call (Phase 6, item 2).
import assert from "node:assert/strict";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const js = (name) => pathToFileURL(path.join(here, "..", "..", "static", "js", name)).href;

let fetched = 0;
globalThis.fetch = async () => {
  fetched += 1;
  throw new Error("no network while replaying");
};

const api = await import(js("api.js"));
const shell = await import(js("render-shell.js"));
const labels = await import(js("labels.js"));

const recording = {
  recorded: true,
  discover: { run_id: "r", steps: [] },
  draft: { claims: [1], steps: [] },
  board: { round: { no: 1 }, steps: [] },
  revise: [{ round: { no: 2 } }, { round: { no: 3 } }],
  report: { report: { verdict: "Not ready yet" } },
};

{
  api.startReplay(recording, () => 0);
  assert.equal(api.replaying(), true);
  assert.equal((await api.callApi("/api/discover", {})).run_id, "r");
  assert.deepEqual((await api.callApi("/api/draft", {})).claims, [1]);
  assert.equal((await api.callApi("/api/board", {})).round.no, 1);
  assert.equal((await api.callApi("/api/revise", { round_no: 2 })).round.no, 3);
  assert.equal((await api.callApi("/api/report", {})).report.verdict, "Not ready yet");
  assert.equal((await api.callApi("/api/revise", { round_no: 9 })).error, "step_failed");
  assert.equal(fetched, 0); // never the network
  api.stopReplay();
  assert.equal(api.replaying(), false);
}

// Every screen says it is recorded; durations in the rail too.
{
  assert.equal(labels.WORDS.recordedBanner, "Recorded sample run. Not generated from your brief.");
  assert.equal(labels.WORDS.livePaused, "Live runs are paused. Showing the recorded sample run.");
  const { holderOf } = await import(pathToFileURL(path.join(here, "fake-dom.mjs")).href);
  const step = { agent: "a", label: "Business Analyst", tier: "haiku", model: "fast tier", badge: "fast tier",
    start_ms: 0, duration_ms: 3100, tokens_in: 1, tokens_out: 1, cost_usd: 0, tool_calls: [], status: "ok", flags: [] };
  shell.setRecorded(true);
  assert.match(holderOf(shell.stageRail([step])).textContent, /Done, 3\.1 s recorded/);
  shell.setRecorded(false);
  assert.doesNotMatch(holderOf(shell.stageRail([step])).textContent, /recorded/);
}

process.stdout.write("replay: all checks passed\n");
