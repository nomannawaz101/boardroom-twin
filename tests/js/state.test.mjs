// What the page sends back between stages (static/js/state.js): only the signed signedText, never
// the parsed state, so the browser's JSON cannot change what the server signed.
import assert from "node:assert/strict";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const st = await import(pathToFileURL(path.join(here, "..", "..", "static", "js", "state.js")).href);

const signedText = "v2.eyJydW5faWQiOiJyMSJ9.c2lnbmF0dXJl";
const signed = { run_id: "r1", mode: "full", brief: "b", stage: "discover", state_version: 2, seal: signedText,
  steps: [{ tool_calls: [{ result: { total: 12000.0 } }] }] };

// Signed: the signedText alone, exactly as received.
st.startRun({ run_id: "r1", mode: "full", brief: "b", case_file: {}, board_plan: {}, steps: [], state: signed });
assert.deepEqual(st.stateForServer(), { seal: signedText });
assert.equal(JSON.parse(JSON.stringify(st.stateForServer())).seal, signedText); // a string survives JSON
// The run data download keeps the whole state.
assert.equal(st.runRecord().brief, "b");
assert.equal(st.runRecord().seal, signedText);

// Each later stage's signedText replaces the last one.
st.addDraft({ claims: [], design: null, estimate: null, schedule: null, draft_no: 1, steps: [], state: { ...signed, stage: "draft", seal: "v2.e30.bmV3" } });
assert.deepEqual(st.stateForServer(), { seal: "v2.e30.bmV3" });

// Unsigned (local runs with signing off, recorded replays): the state itself, as before.
st.startRun({ run_id: "r2", mode: "sample", brief: "c", case_file: {}, board_plan: {}, steps: [], state: { ...signed, run_id: "r2", seal: "" } });
assert.equal(st.stateForServer().run_id, "r2");
assert.equal(st.stateForServer().seal, "");

process.stdout.write("state: all checks passed\n");
