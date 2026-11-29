// The Brief check on the page: one line in the agent rail after the draft and each revision,
// and "Checks against your brief" on the report, with passed and failed lines in plain words.
import assert from "node:assert/strict";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";
import { holderOf } from "./fake-dom.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const js = (name) => pathToFileURL(path.join(here, "..", "..", "static", "js", name)).href;
const labels = await import(js("labels.js"));
const shell = await import(js("render-shell.js"));
const loop = await import(js("render-loop.js"));

const checks = [
  { name: "client", passed: true, text: "The draft names Meridian Distribution Group." },
  { name: "foreign_client", passed: false, text: "Another client's name was in the draft; code replaced it." },
  { name: "duration", passed: false, text: "The brief states \"Target Duration 8 to 10 months\"; this plan covers 20 working days." },
];

assert.equal(labels.briefCheckSummary(checks), "1 passed, 2 to check");
assert.equal(labels.briefCheckSummary([checks[0]]), "All 1 checks passed");

// The rail: the stage's agents, then the Brief check (no time or cost of its own).
{
  const rail = holderOf(shell.stageRail([], { checks })).textContent;
  assert.match(rail, /Brief check \(fixed rules\)1 passed, 2 to check/);
  assert.doesNotMatch(holderOf(shell.stageRail([], {})).textContent, /Brief check/);
}

// The report section.
{
  const section = holderOf(loop.briefChecks(checks)).textContent;
  assert.match(section, /^Checks against your brief/);
  assert.match(section, /Passed The draft names Meridian Distribution Group\./);
  assert.match(section, /Check Another client's name was in the draft/);
  assert.match(section, /this plan covers 20 working days/);
  assert.deepEqual(loop.briefChecks([]), []);
}

process.stdout.write("brief check: all checks passed\n");
