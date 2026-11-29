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
  assert.equal(doc.date, "Sun 29 Nov 2026");
  assert.deepEqual(doc.sections.map((s) => s.heading), HEADINGS);
  for (const s of doc.sections) assert.ok(s.bullets.length || s.table || s.notes.length || (s.items || []).length || s.noItems, `${name}: ${s.id} is empty`);

  // Items to confirm: listed once, no internal prefix, never a commitment or a brief fact.
  const items = doc.itemsToConfirm;
  const assumptions = doc.sections.find((s) => s.id === "assumptions");
  assert.equal(assumptions.noItems, items.length ? "" : "No open items at this time.");
  assert.ok(items.length <= 8, `${name}: at most 8 items`);
  for (const item of items) {
    assert.doesNotMatch(item, /confirm with the client:/i, name);
    assert.doesNotMatch(item, /^(?:State|Set|Acknowledge|Reschedule|The proposal|There are)\b/, `${name}: ${item}`);
    assert.doesNotMatch(item, /Lumen Works|Can you confirm that|secure link|\.\.\.|…/, `${name}: ${item}`);
    if (name.startsWith("brightwater")) assert.doesNotMatch(item, /\bclaims?\b/i, `${name}: ${item}`);
    assert.ok(item.length <= 220, `${name}: too long: ${item}`);
    assert.match(item, /^(?:Please confirm\b.*[.?]|(?:Which|What|When|Who|How many|Can you)\b.*\?)$/, `${name}: one plain sentence: ${item}`);
  }
  // Facts the client already told us are not asked again.
  for (const fact of ["A decision on a second phase will be taken in March", "Budget is tight this year"]) {
    assert.ok(!items.some((i) => i.includes(fact)), `${name}: restates the brief: ${fact}`);
  }
  // Our own practices are statements in their sections, never items.
  const OURS = /encrypt|change request|role-based|acceptance criteria|payment (?:terms|milestones)/i;
  for (const c of run.claims.filter((x) => x.origin === "assumption" && OURS.test(x.text))) {
    const t = cp.bulletText(c, run);
    assert.ok(!items.some((i) => i.toLowerCase().includes(t.toLowerCase().replace(/\.$/, ""))), `${name}: our practice listed: ${t}`);
    // Shown in its section (once: a near-repeat of a line already there is not shown again).
    const sectionBullets = doc.sections.find((s) => s.id === c.section).bullets;
    assert.ok(sectionBullets.includes(t) || sectionBullets.some((b) => cp.nearSame(b, t)), `${name}: our practice missing from ${c.section}: ${t}`);
  }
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
    const order = run.claims.filter((c) => c.section === s.id).map((c) => cp.bulletText(c, run));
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
  assert.deepEqual(doc.sections.find((s) => s.id === "timeline").notes, ["Dates skip weekends and national public holidays in Germany: Fri 25 Dec 2026."]);
  assert.deepEqual(doc.sections.find((s) => s.id === "team_cost").notes, [reference.text]);
  assert.equal(doc.date, "Tue 5 Jan 2027");
  const rendered = holderOf([clientDocument(doc)]).textContent;
  assert.ok(rendered.includes("Germany: Fri 25 Dec 2026.") && rendered.includes(reference.text));
}

// Items to confirm, rule by rule, on small made-up runs.
const made = (claims, questions = [], brief = "Acme Ltd wants a new portal.") => ({
  brief,
  case_file: { client: "Acme Ltd", requirements: [{ id: "R1", text: "A new portal", quote: "a new portal" }] },
  claims: claims.map((text, i) => ({ id: `C${i + 1}`, section: "assumptions", origin: "assumption", locked: false, quote: null, text })),
  report: { confirm_with_client: questions },
});
{
  // The report's own wording of a request ("Can you confirm that <Request>?") is read for
  // what it asks, as a live run writes it.
  assert.equal(cp.unwrapAsk("Can you confirm that Agree to a binding cap on the time and materials basis?"), "Agree to a binding cap on the time and materials basis.");
  assert.equal(cp.unwrapAsk("Can you state how personal data is protected?"), "State how personal data is protected.");
  assert.equal(cp.unwrapAsk("Can you confirm the interface?"), "Please confirm the interface.");
  assert.equal(cp.unwrapAsk("Can you confirm that northwind confirms the interface?"), "Can you confirm that northwind confirms the interface?");
  assert.equal(cp.unwrapAsk("Which dates does the approved budget period cover?"), "Which dates does the approved budget period cover?");
  const live = made([], [
    "Can you confirm that Have internal HR formally confirm the working days and public holidays?",
    "Can you define formal acceptance milestones and payment terms tied to the budget constraints?",
    "Can you confirm that Clarify compliance with local data regulations?",
    "Can you confirm a binding cost ceiling or fixed-price cap to respect our budget?",
    "Can you set a date for the interface agreement?",
    "Can you confirm the claims system interface and identity approach?",
  ]);
  assert.deepEqual(cp.itemsToConfirm(live), ["Please confirm the claims system interface and identity approach."]);

  // Statements kept by rule e are shown once: a near-repeat is left out.
  const repeats = cp.buildClientProposal(made([
    "Confirm with the client: Lumen Works could offer a not-to-exceed cap on time and materials.",
    "Confirm with the client: Lumen Works could agree to a strict not-to-exceed cap for the time and materials billing.",
  ]), "2026-11-29");
  assert.deepEqual(repeats.sections.find((s) => s.id === "assumptions").bullets, ["Lumen Works could offer a not-to-exceed cap on time and materials."]);

  // a. Only real questions to the client from the report.
  assert.ok(cp.isClientQuestion("Which dates does the budget cover?"));
  assert.ok(cp.isClientQuestion("Confirm which data rules apply."));
  assert.ok(cp.isClientQuestion("How many users log in each day"));
  for (const line of ["State how personal data is protected.", "Set a date for the interface.", "Acknowledge the budget limit.",
    "Reschedule the window.", "The proposal fails to say who owns support.", "There are no payment terms.",
    "No owner is named.", "The time and materials basis is risky.", "Acceptance terms are absent from it?"]) {
    assert.ok(!cp.isClientQuestion(line), line);
  }
  assert.deepEqual(cp.itemsToConfirm(made([], ["State who can access which systems.", "Which dates does the budget cover?"])),
    ["Which dates does the budget cover?"]);

  // b. Our own action is never the client's to confirm.
  assert.ok(cp.weAct("Lumen Works could offer a cap on the budget."));
  assert.ok(cp.weAct("We will name a contact by Monday."));
  assert.ok(cp.weAct("Our team provides the interface."));
  assert.ok(!cp.weAct("The budget period covers our fiscal year."));
  assert.deepEqual(cp.itemsToConfirm(made(["Confirm with the client: Lumen Works could agree a budget ceiling."])), []);

  // c. The awkward "Can you confirm that <client> confirms X" form, and our part after it.
  assert.equal(cp.tidyAsk("Can you confirm that acme confirms the interface, and Lumen Works restates the estimate against it?"),
    "Please confirm the interface.");
  assert.equal(cp.tidyAsk("can you confirm that ACME LTD states the budget period, or the plan states a dated checkpoint?"),
    "Please confirm the budget period.");
  assert.equal(cp.tidyAsk("Can you confirm that the API is ready?"), "Please confirm that the API is ready?");
  assert.deepEqual(cp.itemsToConfirm(made([], ["Can you confirm that acme confirms the interface date, and Lumen Works lists the fields?"])),
    ["Please confirm the interface date."]);

  // d. Facts the brief already gives are not asked again; questions always ask something new.
  const brief = "Budget is tight this year. Acme Ltd wants a new portal before the March deadline.";
  assert.ok(cp.restatesBrief("Please confirm: Budget is tight this year.", made([], [], brief)));
  assert.ok(!cp.restatesBrief("Please confirm: the budget amount and the dates it covers.", made([], [], brief)));
  assert.ok(!cp.restatesBrief("Which budget period applies?", made([], [], brief)));
  assert.ok(cp.restatesBrief("The new portals are wanted.", made([], [], "Nothing here.")), "requirement texts count too");
  assert.equal(cp.stem("messages"), cp.stem("message"));
  assert.equal(cp.stem("detected"), "detect");
  assert.deepEqual(cp.itemsToConfirm(made(["Confirm with the client: Budget is tight this year."], [], brief)), []);

  // e. Only what the client supplies or decides; our practices stay as statements.
  assert.ok(cp.clientOwned("the approved budget amount and the dates it covers"));
  assert.ok(cp.clientOwned("which data rules apply to the cache"));
  assert.ok(cp.clientOwned("a named technical contact for the interface"));
  for (const ours of ["Personal data is encrypted at rest.", "Scope changes are handled by a written change request.",
    "Access uses role-based permissions.", "acceptance criteria and payment milestones", "public holidays are checked",
    "a fixed-price arrangement capped at the approved budget", "support hours cover weekends"]) {
    assert.ok(!cp.clientOwned(ours), ours);
  }
  const run = made(["Confirm with the client: Personal data is encrypted at rest.", "Confirm with the client: which data rules apply to the cache."]);
  const doc = cp.buildClientProposal(run, "2026-11-29");
  assert.deepEqual(doc.itemsToConfirm, ["Please confirm: which data rules apply to the cache."]);
  assert.deepEqual(doc.sections.find((s) => s.id === "assumptions").bullets, ["Personal data is encrypted at rest."]);

  // f. Near-identical items once, after the rules.
  assert.deepEqual(cp.itemsToConfirm(made(["Confirm with the client: which data rules apply to the work."], ["Confirm which data rules apply and how the work meets them."])),
    ["Please confirm: which data rules apply to the work."]);

  // g. At most 8: budget, dates, interfaces and data rules first, then the rest in order.
  const many = ["Who signs off the design?", "Who owns the help desk?", "Which budget code is used?", "How many users are there?",
    "Who is the named contact?", "Which interface carries orders?", "Who approves releases?", "Which volumes are expected?",
    "Which data rules apply?", "Which go-live window suits?"];
  const capped = cp.capItems(many);
  assert.equal(capped.length, 8);
  assert.ok(capped.includes("Which budget code is used?") && capped.includes("Which interface carries orders?") && capped.includes("Which data rules apply?"));
  assert.deepEqual(capped, many.filter((q) => capped.includes(q)), "kept items stay in their order");
  assert.ok(!capped.includes("Which go-live window suits?") && !capped.includes("Which volumes are expected?"));

  // Nothing left: the section says so instead of an empty list.
  const none = cp.buildClientProposal(made(["Confirm with the client: Personal data is encrypted at rest."]), "2026-11-29");
  assert.deepEqual(none.itemsToConfirm, []);
  const section = none.sections.find((s) => s.id === "assumptions");
  assert.equal(section.noItems, "No open items at this time.");
  assert.match(holderOf([clientDocument(none)]).textContent, /Items to confirmNo open items at this time\./);
}

// f2. An item the other kept items already cover is dropped; words compare on 5 letters.
{
  assert.ok(cp.wordKeys("cached").has("cache") && cp.wordKeys("cache").has("cache"));
  assert.ok(cp.nearSame("Please confirm the cached status age.", "Please confirm the cache status age."), "f uses 5 letters too");
  const items = [
    "Please confirm: which data rules apply to customer data.",
    "Please confirm: the maximum age of cached status.",
    "Please confirm the maximum cache age and the data rules.",
    "Please confirm: the named technical contact.",
  ];
  assert.deepEqual(cp.dropCovered(items), [items[0], items[1], items[3]]);
  // Never the first item, even when the others cover it.
  const first = ["Please confirm the cache age and data rules.", "Please confirm: the cache age.", "Please confirm: the data rules."];
  assert.equal(cp.dropCovered(first)[0], first[0]);
  // Never every item: two items that cover each other keep the first.
  assert.deepEqual(cp.dropCovered(["Please confirm the budget period.", "Please confirm the budget period."]), ["Please confirm the budget period."]);
  assert.deepEqual(cp.dropCovered(["Please confirm the budget."]), ["Please confirm the budget."]);
  assert.deepEqual(cp.dropCovered([]), []);
}

// Internal wording (a flag, or how the app set a field) never reaches the client document.
{
  assert.ok(cp.internalWording("The personal data flag applies."));
  assert.ok(cp.internalWording("The peak field is set from the brief."));
  assert.ok(cp.internalWording("Existing systems is set to yes."));
  assert.ok(!cp.internalWording("We list the exact fields held in the cache."));
  const run = made(["Confirm with the client: the personal data flag applies.", "Confirm with the client: which data rules apply to the cache."]);
  run.claims.push({ id: "C9", section: "risks", origin: "proposal", locked: false, quote: null, text: "The personal data flag is set." });
  const doc = cp.buildClientProposal(run, "2026-11-29");
  assert.doesNotMatch(cp.documentText(doc), /\bflag/i);
  assert.deepEqual(doc.itemsToConfirm, ["Please confirm: which data rules apply to the cache."]);
}

// The two runs this follow-up was about.
{
  const [, claude2] = runs.find(([n]) => n === "northwind-claude-run-2.json");
  const items = cp.itemsToConfirm(claude2);
  assert.equal(items.length, 3);
  assert.ok(!items.includes("Please confirm the maximum cache age and the data rules."));
  const [, northwind] = runs.find(([n]) => n === "northwind-run.json");
  const doc = cp.buildClientProposal(northwind, "2026-11-29");
  assert.doesNotMatch(cp.documentText(doc), /\bflags?\b/i);
  assert.doesNotMatch(holderOf([clientDocument(doc)]).textContent, /\bflags?\b/i);
}

// Run 2's questions (item 4 of Phase 9): an instruction the client can act on is asked as
// "Can you secure ...?", never "Can you confirm that Secure ...", and our board is not named.
{
  const run2 = JSON.parse(fs.readFileSync(path.join(FIXTURES, "meridian-gemini-run-2.json"), "utf8"));
  const items = cp.itemsToConfirm(run2);
  assert.ok(items.includes("Can you secure internal board approval for the budget once clear costs are provided?"), items.join(" | "));
  assert.ok(items.includes("Please confirm the applicable local data protection and compliance rules."), items.join(" | "));
  for (const item of items) assert.doesNotMatch(item, /Can you confirm that [A-Z]|client board/, item);
  assert.equal(cp.unwrapAsk("Can you confirm that Obtain sign-off from finance?"), "Can you obtain sign-off from finance?");
  assert.equal(cp.unwrapAsk("Can you confirm that State the cache age?"), "State the cache age."); // ours: dropped by rule a
}

// Client view polish (Phase 9, item 10): numbered stages capitalised, one date style, the
// holiday note when holidays were not checked.
{
  assert.equal(cp.clientText("We will hand over notes in stage 3 and phase 2."), "We will hand over notes in Stage 3 and Stage 2.");
  assert.equal(cp.clientText("Stages 1 to 3 run in order.", true), "Stages 1 to 3 run in order."); // brief text as written
  assert.equal(cp.shortDate("2026-12-07"), "Mon 7 Dec 2026");
  assert.equal(cp.shortDate("2027-09-06"), "Mon 6 Sep 2027");
  assert.equal(cp.sameDateStyle("Go-live: Mon Jan 4, 2027 or January 11, 2027."), "Go-live: Mon 4 Jan 2027 or Mon 11 Jan 2027.");
  const [, nw] = runs.find(([n]) => n === "northwind-run.json");
  const doc = cp.buildClientProposal(nw, "2026-11-29");
  assert.deepEqual(doc.sections.find((s) => s.id === "timeline").notes, ["Dates count weekdays only; public holidays are not included."]);
  assert.match(doc.timelineTable.rows[0][1], /^[A-Z][a-z]{2} \d{1,2} [A-Z][a-z]{2} \d{4} to [A-Z][a-z]{2} \d{1,2} [A-Z][a-z]{2} \d{4}$/);
  assert.doesNotMatch(cp.documentText(doc), /\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d/);
  assert.doesNotMatch(cp.documentText(doc), /\bstage \d/);
}

// The text rules on their own.
{
  assert.equal(cp.clientText("Confirm with the client: TO CONFIRM extra support in Phase 2."), "extra support in Stage 2.");
  assert.equal(cp.clientText("The commercial model is time and materials."), "The commercial basis is time and materials.");
  assert.equal(cp.clientText("A decision on a second phase will be taken in March.", true), "A decision on a second phase will be taken in March.");
  assert.equal(cp.clientText("Covers the claims page (R1, R2)."), "Covers the claims page.");
  assert.equal(cp.clientText("We decide on a second phase in March.", false, "A second phase follows."), "We decide on a second phase in March.");
  assert.equal(cp.clientText("Notes are handed over in phase 3.", false, "A second phase follows."), "Notes are handed over in Stage 3.");
  assert.equal(cp.clientText("Phase 1 covers setup.", false, "Phase 1 covers setup."), "Stage 1 covers setup."); // our own numbered stage
  assert.equal(cp.clientText("Handover in phase 3.", false, "Handover in phase 3."), "Handover in Stage 3.");
  assert.ok(cp.nearSame("Please confirm: which data rules apply and how the work meets them.", "Confirm which data rules apply and how the work meets them."));
  assert.ok(!cp.nearSame("Please confirm: the approved budget amount.", "Please confirm: which data rules apply to the cache."));
  assert.deepEqual(cp.dedupe(["Confirm the budget cap.", "Please confirm: the budget cap.", "Name a technical contact."]), ["Confirm the budget cap.", "Name a technical contact."]);
}

process.stdout.write("client proposal: all checks passed\n");
