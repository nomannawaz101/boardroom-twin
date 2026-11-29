// "Requirements and where they are covered" (internal report, screen only), from run 2's data:
// one row per extracted requirement, the statements and sections that cover it, "Not covered
// yet" otherwise; collapsed behind a button with aria-expanded; header cells; the tile's link.
import assert from "node:assert/strict";
import fs from "node:fs";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";
import { byClass, byTag, holderOf } from "./fake-dom.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const js = (name) => pathToFileURL(path.join(here, "..", "..", "static", "js", name)).href;
const loop = await import(js("render-loop.js"));
const run = JSON.parse(fs.readFileSync(path.join(here, "..", "fixtures", "meridian-gemini-run-2.json"), "utf8"));
const requirements = run.case_file.requirements;

// The rows: every requirement, in order, with its covering statements.
const rows = loop.requirementRows(requirements, run.claims);
assert.equal(rows.length, requirements.length);
assert.deepEqual(rows.map((r) => r.id), requirements.map((r) => r.id));
for (const row of rows) {
  const expected = run.claims.filter((c) => (c.covers || []).includes(row.id)).length;
  assert.equal(row.covered.length, expected, row.id);
  for (const c of row.covered) assert.match(c.id, /^S\d+$/);
}
const covered = rows.filter((r) => r.covered.length).length;
assert.ok(covered > 0);

// The table: collapsed, a real button with aria-expanded, header cells for columns and rows.
{
  const parts = loop.requirementsTable(requirements, run.claims);
  const holder = holderOf(parts);
  const [toggle] = byTag(holder, "button");
  assert.equal(toggle.attrs["aria-expanded"], "false");
  assert.equal(toggle.attrs["aria-controls"], "req-table");
  const wrap = byClass(holder, "table-wrap")[0];
  assert.ok("hidden" in wrap.attrs);
  const heads = byTag(holder, "th");
  assert.deepEqual(heads.slice(0, 3).map((t) => t.textContent), ["Requirement", "What it asks", "Covered by"]);
  assert.ok(heads.slice(0, 3).every((t) => t.attrs.scope === "col"));
  assert.ok(heads.slice(3).every((t) => t.attrs.scope === "row"));
  assert.equal(heads.length, 3 + requirements.length);
  // Opening and closing.
  const fakeTable = { hidden: true };
  loop.setTableOpen(toggle, fakeTable, true);
  assert.equal(toggle.attrs["aria-expanded"], "true");
  assert.equal(fakeTable.hidden, false);
  assert.equal(toggle.textContent, "Hide the table");
  loop.setTableOpen(toggle, fakeTable, false);
  assert.equal(toggle.attrs["aria-expanded"], "false");
}

// Not covered yet, in amber.
{
  const holder = holderOf(loop.requirementsTable([{ id: "R1", text: "Track every shipment" }], []));
  const pill = byClass(holder, "pill-cond")[0];
  assert.equal(pill.textContent, "Not covered yet");
}
assert.deepEqual(loop.requirementsTable([], []), []);

// The coverage tile links to the table.
{
  let opened = false;
  const tiles = loop.keyNumbers([{ label: "Requirements from the brief", value: "7 of 10 extracted requirements covered", note: "" }],
    () => { opened = true; });
  const [link] = byTag(holderOf(tiles), "a");
  assert.equal(link.attrs.href, "#report-reqs");
  link.listeners.click({ preventDefault() {} });
  assert.ok(opened);
  assert.equal(byTag(holderOf(loop.keyNumbers([{ label: "Cost", value: "$1", note: "" }], () => {})), "a").length, 0);
}

process.stdout.write("requirements table: all checks passed\n");
