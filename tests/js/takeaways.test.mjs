// Takeaway lines: built by code from run data; a clause with no data is left out.

import assert from "node:assert/strict";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";
import "./fake-dom.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const take = await import(pathToFileURL(path.join(here, "..", "..", "static", "js", "takeaways.js")).href);

// Proposal team: statements, cost for the team, go-live; missing parts are left out.
{
  const data = {
    claims: new Array(15).fill({}),
    estimate: { total: 24000, currency: "USD" },
    efforts: [{ no: 1, engineers: 2, weeks: 4 }],
    schedule: { go_live: "2027-01-04" },
  };
  assert.equal(take.teamTakeaway(data), "Draft 1 is ready: 15 statements in 9 sections, $24,000 for 2 engineers, 4 weeks, go-live Mon Jan 4, 2027.");
  assert.equal(take.teamTakeaway({ claims: [{}], estimate: null, efforts: [], schedule: null }), "Draft 1 is ready: 1 statement in 9 sections.");
  assert.equal(take.teamTakeaway({ claims: [], efforts: [{ no: 1, engineers: 3, weeks: 2 }] }), "Draft 1 is ready: 0 statements in 9 sections, a team of 3 engineers, 2 weeks.");
}

// Client board: cleared, partly or not, with the biggest gap.
{
  const seat = (id, kind, fields) => ({ seat_id: id, kind, title: id.toUpperCase(), ...fields });
  const round = {
    progress: { able: 0, total: 3 },
    seats: [
      seat("cfo", "scoring", { score: 6.1, needed: 7.0, vote: "rejected" }),
      seat("ea", "scoring", { score: 5.05, needed: 8.0, vote: "rejected" }),
      seat("so", "gate", { outcome: "blocked" }),
    ],
  };
  assert.equal(take.boardTakeaway(round), "The board did not clear this draft. Of 3 reviewers: 3 rejected or blocked. Biggest gap: the EA at 5.05 of 10, needs 8.0.");
  const gateOnly = { progress: { able: 1, total: 2 }, seats: [seat("cfo", "scoring", { score: 8, needed: 7, vote: "approved" }), seat("so", "gate", { outcome: "blocked" })] };
  assert.equal(take.boardTakeaway(gateOnly), "The board partly cleared this draft. Of 2 reviewers: 1 can approve, 1 rejected or blocked. Biggest gap: the SO blocks it.");
  assert.equal(take.boardTakeaway({ progress: { able: 2, total: 2 }, seats: [] }), "The board cleared this draft. Of 2 reviewers: 2 can approve.");
}

// Revisions: rounds, resolved count, and the decision clause only when one is open.
{
  const tracker = [
    { id: "O1", kind: "O", seat: "cfo", status: "fixed" },
    { id: "O2", kind: "O", seat: "cfo", status: "open", decision: true, text: "A firm fixed price is needed before we sign." },
    { id: "C1", kind: "C", seat: "cfo", status: "open" },
  ];
  const seats = [{ seat_id: "cfo", title: "CFO" }];
  // Phase 4f: with a client item open too, the decisions are counted and named.
  assert.equal(take.loopTakeaway([{}, {}], tracker, seats), "After 2 rounds, 1 of 2 objections is resolved. 1 decision is yours: the commercial model.");
  // One decision and nothing else open: the reviewer and the code-written title (Phase 4e).
  const alone = tracker.filter((t) => t.id !== "C1");
  assert.equal(take.loopTakeaway([{}, {}], alone, seats), "After 2 rounds, 1 of 2 objections is resolved. The CFO still raises a point that is your decision: Choose the commercial model.");
  const dated = alone.map((t) => (t.decision ? { ...t, decision_kind: "schedule", resolve_hint: "Move the go-live." } : t));
  assert.equal(take.loopTakeaway([{}, {}], dated, seats), "After 2 rounds, 1 of 2 objections is resolved. The CFO still raises a point that is your decision: Choose how to handle the dates.");
  // Brightwater preview run 5: pricing and dates decisions, an open objection, a client item.
  const several = [
    ...tracker,
    { id: "O3", kind: "O", seat: "vp_director", status: "open", decision: true, decision_kind: "schedule" },
    { id: "O4", kind: "O", seat: "cfo", status: "open", decision: true, decision_kind: "locked", decision_title: "Decide about the total cost" },
  ];
  assert.equal(take.loopTakeaway([{}, {}], several, seats), "After 2 rounds, 1 of 4 objections is resolved. 3 decisions are yours: the commercial model, the dates and the total cost.");
  assert.equal(take.loopTakeaway([{}], tracker.slice(0, 1), seats), "After 1 round, 1 of 1 objection is resolved.");
}

// Report: an open decision leads, then the client items; actions only, never cut.
{
  const confirm = ["Confirm the IT team's availability.", "Confirm the data rules."];
  const decided = { verdict: "Not ready yet", confirm_with_client: confirm, decisions: ["Decide the model."],
    decision_details: [{ id: "O1", text: "T&M is risky for our budget.", hint: "Decide the commercial model.", options: [] }] };
  assert.equal(take.reportTakeaway(decided), "Not ready yet. First, choose the commercial model. Then confirm 2 items with the client.");
  assert.equal(take.reportTakeaway({ ...decided, confirm_with_client: [] }), "Not ready yet. First, choose the commercial model.");
  assert.equal(take.reportTakeaway({ verdict: "Not ready yet", confirm_with_client: confirm }), "Not ready yet. First, confirm with the client: Confirm the IT team's availability.");
  assert.equal(take.reportTakeaway({ verdict: "Not ready yet", confirm_with_client: ["Can you confirm which data rules apply?"] }), "Not ready yet. First, ask the client: Can you confirm which data rules apply?");
  // A code-written title leads, not the seat's hint.
  const titled = { ...decided, decision_details: [{ ...decided.decision_details[0], title: "Choose how to handle the dates" }] };
  assert.equal(take.reportTakeaway(titled), "Not ready yet. First, choose how to handle the dates. Then confirm 2 items with the client.");
  assert.equal(take.reportTakeaway({ verdict: "Approved" }), "Approved. Nothing is waiting for the client.");
  const long = "x".repeat(200);
  assert.ok(!take.reportTakeaway({ verdict: "V", confirm_with_client: [long] }).includes("…"));
}

// Vote counts: 1 can approve, 2 rejected or blocked, 2 did not answer; zero clauses left out.
{
  const { voteCounts } = await import(pathToFileURL(path.join(here, "..", "..", "static", "js", "labels.js")).href);
  const round = {
    progress: { able: 1, total: 5 },
    seats: [
      { status: "answered", vote: "approved" },
      { status: "answered", vote: "rejected" },
      { status: "answered", outcome: "blocked" },
      { status: "not_reviewed", vote: null },
      { status: "not_reviewed", outcome: null },
    ],
  };
  assert.equal(voteCounts(round), "Of 5 reviewers: 1 can approve, 2 rejected or blocked, 2 did not answer.");
  assert.equal(voteCounts({ progress: { able: 2, total: 2 }, seats: [{ status: "answered" }, { status: "answered" }] }), "Of 2 reviewers: 2 can approve.");
}

// Requirements from the brief: covered by the statements' covers lists; no line without any.
{
  const caseFile = { requirements: [{ id: "R1" }, { id: "R2" }, { id: "R3" }] };
  const claims = [{ covers: ["R1"] }, { covers: ["R3", "R9"] }, {}];
  assert.equal(take.requirementsLine(caseFile, claims), "Requirements from the brief: 2 of 3 covered");
  assert.equal(take.requirementsLine({ requirements: [] }, claims), null);
  assert.equal(take.requirementsLine(null, claims), null);
}

process.stdout.write("takeaways: all checks passed\n");
