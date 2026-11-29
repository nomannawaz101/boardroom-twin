// The proposal for the client (static/js/clientProposal.js), on every recorded run: nothing
// internal in it, items to confirm listed once and without the internal prefix, commitments
// and brief facts kept in their sections, stages never called phases.
import assert from "node:assert/strict";
import fs from "node:fs";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";
import { holderOf } from "./fake-dom.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.join(here, "..", "..");
const js = (name) => pathToFileURL(path.join(repo, "static", "js", name)).href;
const cp = await import(js("clientProposal.js"));
const { clientDocument } = await import(js("render-client.js"));

const FIXTURES = path.join(repo, "tests", "fixtures");
const names = fs.readdirSync(FIXTURES)
  .filter((n) => /^(brightwater-run|northwind-run|northwind-claude-run)[\w-]*\.json$/.test(n))
  .sort();
assert.ok(names.length >= 10, "every recorded run is checked");
const runs = names.map((n) => [n, JSON.parse(fs.readFileSync(path.join(FIXTURES, n), "utf8"))]);
runs.push(["data/sample-run.json", JSON.parse(fs.readFileSync(path.join(repo, "data", "sample-run.json"), "utf8"))]);

// Forbidden in the client document. Ids and tag words are matched as written (capitals);
// names and words in any case, singular or plural.
const FORBIDDEN = [
  [/\b[SCROQ]\d+\b/, "statement, requirement, objection or client item id"],
  [/\b(?:TO CONFIRM|FROM BRIEF|CALCULATED|OUR COMMITMENT)\b/, "tag word"],
  [/\b(?:CFO|Enterprise Architect|Procurement|Security Officer|VP|Director|Head of|Board member)\b/i, "reviewer title"],
  [/\b(?:Revision Editor|Proposal Writer|Business Analyst|Delivery Manager|Risk & Compliance Analyst|Solution Architect|Bid Manager|Proposal Manager|Fact Checker|QA Reviewer)\b/i, "agent name"],
  [/\b(?:boards?|objections?|verdicts?|scores?|scored|tiers?|models?)\b/i, "internal word"],
  [/\b(?:Not ready yet|Approved with conditions|Review incomplete|Blocked)\b/, "verdict"],
  [/\b(?:Check before sending|Decisions for you|requirement gap)/i, "internal list"],
  [/\b(?:tokens?|engineer cost of this run|run cost|seconds)\b/i, "run data"],
];
const HEADINGS = [
  "Executive summary", "Our understanding of your situation", "Proposed solution", "Scope: in and out",
  "Timeline and milestones", "Team and cost", "Risks and how we handle them", "Assumptions and items to confirm", "Next steps",
];
const strip = (item) => item.replace(/^Please confirm: /, "").replace(/[.?!]$/, "").toLowerCase();

for (const [name, run] of runs) {
  const doc = cp.buildClientProposal(run, "2026-11-29");
  const text = cp.documentText(doc);
  const rendered = holderOf([clientDocument(doc)]).textContent;

  for (const [pattern, what] of FORBIDDEN) {
    assert.doesNotMatch(text, pattern, `${name}: ${what}: ${(text.match(pattern) || [])[0]}`);
    assert.doesNotMatch(rendered, pattern, `${name}: ${what} on the page`);
  }
  // Nothing from the steps, the board plan or the report's internal parts.
  for (const step of run.steps || []) {
    if (step.model) assert.ok(!text.includes(step.model), `${name}: a model name`);
  }
  for (const seat of (run.board_plan && run.board_plan.seats) || []) {
    assert.ok(!text.includes(seat.title), `${name}: reviewer ${seat.title}`);
  }
  // "Check before sending" lists our own commitments for the user to check; the commitments
  // stay in their sections, so only a line that is not one of the statements must be absent.
  const statements = new Set(run.claims.map((c) => c.text));
  for (const line of run.report.check_before_sending || []) {
    const words = typeof line === "string" ? line : JSON.stringify(line);
    if (!statements.has(words)) assert.ok(!text.includes(words), `${name}: check before sending`);
  }

  // Header, title, date from the argument, the nine sections in order.
  assert.equal(doc.firm, "Lumen Works");
  assert.equal(doc.status, "Draft for discussion");
  assert.equal(doc.title, `Proposal for ${run.case_file.client}`);
  assert.equal(doc.date, "November 29, 2026");
  assert.deepEqual(doc.sections.map((s) => s.heading), HEADINGS);
  for (const s of doc.sections) assert.ok(s.bullets.length || s.table || s.notes.length || (s.items || []).length, `${name}: ${s.id} is empty`);

  // Items to confirm: listed once, no internal prefix, never a commitment or a brief fact.
  const items = doc.itemsToConfirm;
  assert.ok(items.length > 0, `${name}: items to confirm`);
  for (const item of items) assert.doesNotMatch(item, /confirm with the client:/i, name);
  for (let i = 0; i < items.length; i += 1) {
    for (let j = i + 1; j < items.length; j += 1) assert.ok(!cp.nearSame(items[i], items[j]), `${name}: near-identical items: ${items[i]} | ${items[j]}`);
  }
  const kept = new Set(items.map(strip));
  for (const c of run.claims.filter((x) => x.origin === "commitment" || x.origin === "brief")) {
    assert.ok(!kept.has(strip(cp.clientText(c.text, true))), `${name}: ${c.origin} statement listed to confirm`);
  }
  assert.deepEqual(doc.sections.find((s) => s.id === "assumptions").items, items);

  // Commitments stay in their sections as normal statements.
  const bullets = doc.sections.flatMap((s) => s.bullets);
  for (const c of run.claims.filter((x) => x.origin === "commitment")) {
    assert.ok(bullets.includes(cp.clientText(c.text, Boolean(c.quote))), `${name}: commitment missing: ${c.text}`);
  }

  // Statements keep their order within each section.
  for (const s of doc.sections) {
    const order = run.claims.filter((c) => c.section === s.id).map((c) => cp.clientText(c.text, c.origin === "brief" || Boolean(c.quote)));
    const positions = s.bullets.map((b) => order.indexOf(b)).filter((i) => i >= 0);
    assert.deepEqual(positions, [...positions].sort((a, b) => a - b), `${name}: ${s.id} order`);
  }

  // Stages, never phases, outside text taken from the brief.
  // A phrase such as "a second phase" is kept only where the brief itself says it.
  const ownText = run.claims.filter((c) => c.origin !== "brief" && !c.quote).map((c) => cp.clientText(c.text, false, run.brief));
  for (const t of ownText) {
    for (const m of t.matchAll(/\b(?:\w+ )?phases?\b/gi)) {
      assert.ok(/^\w+ /.test(m[0]) && run.brief.toLowerCase().includes(m[0].toLowerCase()), `${name}: ${t}`);
    }
  }
  assert.doesNotMatch([...doc.costTable.rows.flat(), ...doc.timelineTable.rows.flat()].join(" "), /phase/i);

  // The tables come from the estimate and the schedule; the calculated lines they replace go.
  assert.equal(doc.costTable.rows.length, run.estimate.phases.length);
  assert.equal(doc.costTable.total[3], cp.money(run.estimate.total, run.estimate.currency));
  assert.equal(doc.timelineTable.rows.length, run.schedule.phases.length);
  assert.match(doc.timelineTable.total[1], /\d{4}$/);
  for (const c of run.claims.filter((x) => x.origin === "calculated" && x.locked && /^(Phase|Stage|Total|Go-live)/.test(x.text))) {
    assert.ok(!bullets.includes(cp.clientText(c.text)), `${name}: calculated line left as a bullet`);
  }
}

// Notes under the tables: the public-holiday line and the currency reference line.
{
  const [, base] = runs.find(([n]) => n === "northwind-claude-run-2.json");
  const holiday = { id: "C90", section: "timeline", origin: "calculated", locked: true, quote: null, covers: [], answers: null,
    text: "Dates skip weekends and national public holidays in Germany: Fri Dec 25, 2026." };
  const reference = { id: "C91", section: "team_cost", origin: "calculated", locked: true, quote: null, covers: [], answers: null,
    text: "For reference: $24,000 is about 22,100 EUR at the 2026-11-27 rate of 0.92 (European Central Bank)." };
  const claims = base.claims.filter((c) => !/weekdays only/.test(c.text));
  const doc = cp.buildClientProposal({ ...base, claims: [...claims, holiday, reference] }, new Date(Date.UTC(2027, 0, 5)));
  assert.deepEqual(doc.sections.find((s) => s.id === "timeline").notes, [holiday.text]);
  assert.deepEqual(doc.sections.find((s) => s.id === "team_cost").notes, [reference.text]);
  assert.equal(doc.date, "January 5, 2027");
  const rendered = holderOf([clientDocument(doc)]).textContent;
  assert.ok(rendered.includes(holiday.text) && rendered.includes(reference.text));
}

// The text rules on their own.
{
  assert.equal(cp.clientText("Confirm with the client: TO CONFIRM extra support in Phase 2."), "extra support in Stage 2.");
  assert.equal(cp.clientText("The commercial model is time and materials."), "The commercial basis is time and materials.");
  assert.equal(cp.clientText("A decision on a second phase will be taken in March.", true), "A decision on a second phase will be taken in March.");
  assert.equal(cp.clientText("Covers the claims page (R1, R2)."), "Covers the claims page.");
  assert.equal(cp.clientText("We decide on a second phase in March.", false, "A second phase follows."), "We decide on a second phase in March.");
  assert.equal(cp.clientText("Notes are handed over in phase 3.", false, "A second phase follows."), "Notes are handed over in stage 3.");
  assert.equal(cp.clientText("Phase 1 covers setup.", false, "Phase 1 covers setup."), "Stage 1 covers setup."); // our own numbered stage
  assert.equal(cp.clientText("Handover in phase 3.", false, "Handover in phase 3."), "Handover in stage 3.");
  assert.ok(cp.nearSame("Please confirm: which data rules apply and how the work meets them.", "Confirm which data rules apply and how the work meets them."));
  assert.ok(!cp.nearSame("Please confirm: the approved budget amount.", "Please confirm: which data rules apply to the cache."));
  assert.deepEqual(cp.dedupe(["Confirm the budget cap.", "Please confirm: the budget cap.", "Name a technical contact."]), ["Confirm the budget cap.", "Name a technical contact."]);
}

process.stdout.write("client proposal: all checks passed\n");
