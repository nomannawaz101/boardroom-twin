// The recorded sample runs on the start page (static/js/sample-runs.js): one card per index
// entry, every word from the entry or the labels, the "recorded" line on each card, and the
// chosen id handed back as it is. Nothing fills the Client or Country fields.
import assert from "node:assert/strict";
import fs from "node:fs";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";
import { byClass, byTag, holderOf } from "./fake-dom.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const js = (name) => pathToFileURL(path.join(here, "..", "..", "static", "js", name)).href;
const runs = await import(js("sample-runs.js"));
const { SAMPLE_RUNS } = await import(js("labels.js"));
const index = JSON.parse(fs.readFileSync(path.join(here, "..", "..", "data", "samples", "index.json"), "utf8"));
const cards = index.samples.map(({ file, ...card }) => card); // what /api/samples sends

// Every card shows its entry's title, story, client, country, verdict and the recorded line.
{
  const chosen = [];
  const items = runs.sampleRunCards(runs.usableSamples({ samples: cards }), (id) => chosen.push(id));
  assert.equal(items.length, cards.length);
  const holder = holderOf(items);
  const buttons = byTag(holder, "button");
  assert.equal(buttons.length, cards.length);
  cards.forEach((card, i) => {
    const b = buttons[i];
    assert.equal(b.attrs.type, "button");
    assert.equal(byClass(b, "run-card-title")[0].textContent, card.title);
    assert.equal(byClass(b, "run-card-story")[0].textContent, card.story);
    assert.equal(byClass(b, "run-card-where")[0].textContent, `${card.client} · ${card.country}`);
    assert.equal(byClass(b, "run-card-verdict")[0].textContent, `Verdict: ${card.verdict}`);
    assert.equal(byClass(b, "run-card-note")[0].textContent, "Recorded sample run. Not generated from your brief.");
    b.listeners.click();
  });
  assert.deepEqual(chosen, cards.map((c) => c.id));
}

// A sample with no country shows the client alone; any id works, none is special.
{
  const [item] = runs.sampleRunCards([{ id: "any-run", title: "T", story: "S", client: "C", country: "", verdict: "V" }], () => {});
  assert.equal(byClass(holderOf([item]), "run-card-where")[0].textContent, "C");
}

// Malformed entries are left out; nothing listed means no cards.
assert.deepEqual(runs.usableSamples(null), []);
assert.deepEqual(runs.usableSamples({ samples: "x" }), []);
assert.equal(runs.usableSamples({ samples: [{ id: "", title: "T" }, { id: "a", title: "" }, null, { id: "a", title: "T" }] }).length, 1);
assert.deepEqual(runs.sampleRunCards([], () => {}), []);

// The id is a query value, encoded; with no id, the default sample.
assert.equal(runs.sampleUrl("billing-support"), "/api/sample?id=billing-support");
assert.equal(runs.sampleUrl("a/../b?c"), "/api/sample?id=a%2F..%2Fb%3Fc");
assert.equal(runs.sampleUrl(null), "/api/sample");
assert.equal(SAMPLE_RUNS.note, "Recorded sample run. Not generated from your brief.");

// The module never touches the form: no Client, Country or brief field is named in it.
const source = fs.readFileSync(path.join(here, "..", "..", "static", "js", "sample-runs.js"), "utf8");
for (const word of ["getElementById", "client\")", "country\")", "brief\")", ".value"]) assert.ok(!source.includes(word), word);

process.stdout.write("sample runs: all checks passed\n");
