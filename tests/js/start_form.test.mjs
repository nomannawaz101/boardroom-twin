// The start page's required fields (static/js/start-form.js): a live message under the brief and
// the box, one line beside Start naming exactly what is missing, and "Ready to start".
import assert from "node:assert/strict";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const js = (name) => pathToFileURL(path.join(here, "..", "..", "static", "js", name)).href;
const form = await import(js("start-form.js"));
const { START_FORM } = await import(js("labels.js"));

const brief = "Meridian wants one platform for orders, inventory and carriers across 12 centers.";

// Nothing yet: Start is disabled and the line says what is missing.
{
  const s = form.startState({});
  assert.equal(s.ready, false);
  assert.equal(s.briefMessage, "");
  assert.equal(s.line, "To start, add a client brief and the made-up data confirmation.");
  assert.equal(s.confirmMessage, "Tick this box to continue");
}

// Too short: how many more characters are needed.
{
  const s = form.startState({ brief: "A short note.", confirmed: true });
  assert.equal(s.briefMessage, "The brief is too short: add at least 27 more characters.");
  assert.equal(s.line, "To start, add a longer brief.");
  assert.equal(form.startState({ brief: "x".repeat(39), confirmed: true }).briefMessage,
    "The brief is too short: add at least 1 more character.");
}

// Too long: the same words as the server.
{
  const s = form.startState({ brief: "x".repeat(15_001), confirmed: true });
  assert.equal(s.briefMessage, "The brief has 15,001 characters. The limit is 15,000.");
  assert.equal(s.line, "To start, add a shorter brief.");
}

// The box unticked, then everything in order.
{
  const s = form.startState({ brief, confirmed: false });
  assert.equal(s.ready, false);
  assert.equal(s.line, "To start, add the made-up data confirmation.");
  const ok = form.startState({ brief, confirmed: true });
  assert.deepEqual([ok.ready, ok.line, ok.briefMessage, ok.confirmMessage], [true, "Ready to start", "", ""]);
}

// An upload error shows under the brief.
assert.equal(form.startState({ brief, confirmed: true, uploadError: "This file type is not supported." }).briefMessage,
  "This file type is not supported.");

// After the Brief stage: where the client and the country came from.
assert.equal(
  form.factsLine({ client: "Meridian Distribution Group", client_source: "brief", country: "United States", country_source: "brief" }),
  "Client: Meridian Distribution Group (read from your brief) · Country: United States (read from your brief)",
);
assert.equal(
  form.factsLine({ client: "the client", client_source: "assumed", country: "", country_source: "assumed" }),
  "Client: the client (assumed) · Country: not named (assumed)",
);
assert.equal(form.factsLine({ client: "Acme", client_source: "form", country: "France", country_source: "form" }),
  "Client: Acme (as you entered it) · Country: France (as you entered it)");

// A chosen country the brief contradicts (amber on the page).
{
  const conflict = { client: "Meridian Distribution Group", client_source: "brief", country: "Pakistan", country_source: "form", brief_country: "United States" };
  assert.equal(form.factsLine(conflict),
    "Client: Meridian Distribution Group (read from your brief) · Country: Pakistan (chosen), the brief names United States");
  assert.equal(form.countryConflict(conflict), true);
  assert.equal(form.countryConflict({ ...conflict, country_source: "brief", country: "United States" }), false);
  assert.equal(form.countryConflict({ ...conflict, brief_country: "" }), false);
}

// The labels.
assert.equal(START_FORM.briefLabel, "Client brief *");
assert.equal(START_FORM.confirmLabel, "I confirm this brief uses made-up or public data *");

process.stdout.write("start form: all checks passed\n");
