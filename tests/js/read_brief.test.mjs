// "Read from your brief" (static/js/read-brief.js): the line under the brief box, the conflict
// with a country the user chose, and which controls the brief may fill.
import assert from "node:assert/strict";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const rb = await import(pathToFileURL(path.join(here, "..", "..", "static", "js", "read-brief.js")).href);

const us = { client: "Meridian Distribution Group", country: "United States", listed: true };

assert.equal(rb.readLine(us).text,
  "Read from your brief: Client Meridian Distribution Group · Country United States (change it above if this is wrong)");
assert.equal(rb.readLine({ client: "", country: "United Kingdom", listed: true }).text,
  "Read from your brief: Client not found in the brief · Country United Kingdom (change it above if this is wrong)");
assert.equal(rb.readLine({ client: "", country: "", listed: false }).text,
  "Read from your brief: Client not found in the brief · Country not found in the brief; it will be read at the next step");
assert.deepEqual(rb.readLine(null), { text: "", conflict: false });

// A country the user chose that differs: the amber conflict line.
assert.deepEqual(rb.readLine(us, { country: "Pakistan", auto: false }),
  { text: "You chose Pakistan. The brief names the United States.", conflict: true });
// Filled by a sample or by this line: no conflict, the brief's reading shows.
assert.equal(rb.readLine(us, { country: "Germany", auto: true }).conflict, false);
assert.equal(rb.readLine(us, { country: "other", auto: false }).conflict, false);
assert.equal(rb.readLine({ ...us, country: "Brazil", listed: false }, { country: "France", auto: false }).text,
  "You chose France. The brief names Brazil.");

// Only empty or automatically filled controls take the brief's values.
assert.deepEqual(rb.fillsFrom(us, { value: "", auto: false }, { value: "", auto: false }),
  { client: "Meridian Distribution Group", country: "United States" });
assert.deepEqual(rb.fillsFrom(us, { value: "Acme", auto: false }, { value: "France", auto: false }), {});
assert.deepEqual(rb.fillsFrom(us, { value: "Northwind Insurance", auto: true }, { value: "Germany", auto: true }),
  { client: "Meridian Distribution Group", country: "United States" });
assert.deepEqual(rb.fillsFrom({ client: "", country: "Brazil", listed: false }, { value: "", auto: false }, { value: "", auto: false }),
  { country: "other" });

// The call: one POST to the code-only endpoint, nothing else.
{
  const calls = [];
  globalThis.fetch = async (url, options) => { calls.push([url, JSON.parse(options.body)]); return { ok: true, json: async () => us }; };
  assert.deepEqual(await rb.readBriefFacts("Client: Meridian Distribution Group"), us);
  assert.deepEqual(calls, [["/api/read-brief", { brief: "Client: Meridian Distribution Group" }]]);
  globalThis.fetch = async () => { throw new TypeError("offline"); };
  assert.equal(await rb.readBriefFacts("x"), null);
}

process.stdout.write("read brief: all checks passed\n");
