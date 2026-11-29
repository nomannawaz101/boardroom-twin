// One takeaway sentence per stage, built by code from data already in the run (never by an AI
// call) and shown as plain text. A clause whose data is missing is left out, never left blank.

import { STATUS, plural, statementCount, voteCounts } from "./labels.js";
import { longDate, money, scoreText, teamText } from "./render.js";


// A hint as the end of a sentence: no trailing full stop of its own, never cut.
function clause(text) {
  return String(text || "").trim().replace(/[.\s]+$/, "");
}

function sentence(parts) {
  return parts.filter(Boolean).join("");
}

// "Extracted requirements: 7 of 8 covered": built from the case file and the statements. It
// speaks of the requirements code extracted, never of the whole brief.
export function requirementsLine(caseFile, claims) {
  const requirements = (caseFile && caseFile.requirements) || [];
  if (!requirements.length) return null;
  const covered = new Set((claims || []).flatMap((c) => c.covers || []));
  const done = requirements.filter((r) => covered.has(r.id)).length;
  return `Extracted requirements: ${done} of ${requirements.length} covered`;
}

export function teamTakeaway(data) {
  const claims = data.claims || [];
  const cost = data.estimate ? money(data.estimate.total, data.estimate.currency) : null;
  const team = data.efforts && data.efforts.length ? teamText(data.efforts) : null;
  const golive = data.schedule ? longDate(data.schedule.go_live) : null;
  const money_part = cost && team ? `${cost} for ${team}` : cost || (team ? `a team of ${team}` : null);
  const extras = [money_part, golive ? `go-live ${golive}` : null].filter(Boolean);
  return sentence([`Draft 1 is ready: ${statementCount(claims.length)} in 9 sections`, extras.length ? `, ${extras.join(", ")}` : "", "."]);
}

// The board's biggest gap: the scoring reviewer furthest below its needed score, else the first
// blocked sign-off check.
export function biggestGap(round) {
  const below = round.seats
    .filter((s) => s.kind === "scoring" && s.score !== null && s.score !== undefined && s.score < s.needed)
    .sort((a, b) => (b.needed - b.score) - (a.needed - a.score));
  if (below.length) {
    const s = below[0];
    return `the ${s.title} at ${scoreText(s.score)} of 10, needs ${s.needed.toFixed(1)}`;
  }
  const blocked = round.seats.find((s) => s.kind === "gate" && s.outcome === "blocked");
  return blocked ? `the ${blocked.title} blocks it` : null;
}

export function boardTakeaway(round) {
  const { able, total } = round.progress;
  const cleared = able === 0 ? "did not clear" : able === total ? "cleared" : "partly cleared";
  const gap = able === total ? null : biggestGap(round);
  return sentence([`The board ${cleared} this draft. ${voteCounts(round)}`, gap ? ` Biggest gap: ${gap}.` : ""]);
}

// Mirrors config.DECISION_TITLES on the server.
const DECISION_TITLES = {
  pricing: "Choose the commercial model",
  schedule: "Choose how to handle the dates",
  locked: "Decide about the plan",
};

// What a decision is about, for a list: "the commercial model", "the dates", "the total cost".
const DECISION_SUBJECTS = { pricing: "the commercial model", schedule: "the dates" };
function decisionSubject(item) {
  if (DECISION_SUBJECTS[item.decision_kind || "pricing"]) return DECISION_SUBJECTS[item.decision_kind || "pricing"];
  return (item.decision_title || "Decide about the plan").replace(/^Decide about /, "");
}

function listText(items) {
  return items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items.at(-1)}`;
}

export function loopTakeaway(revisions, tracker, seats) {
  const objections = tracker.filter((t) => t.kind === "O");
  const resolved = objections.filter((t) => t.status === "fixed").length;
  const rounds = revisions.length;
  const lead = rounds
    ? `After ${plural(rounds, "round", "rounds")}, ${resolved} of ${plural(objections.length, "objection", "objections")} ${resolved === 1 ? "is" : "are"} resolved.`
    : `No revision round ran: ${resolved} of ${plural(objections.length, "objection", "objections")} resolved.`;
  const open = tracker.filter((t) => t.status === "open");
  const decisions = open.filter((t) => t.decision);
  const decision = decisions[0];
  if (!decision) return lead;
  // Several kinds of items open: count the decisions that are yours and name them all, rather
  // than one reviewer's point.
  if (decisions.length > 1 || open.length > decisions.length) {
    const subjects = [...new Set(decisions.map(decisionSubject))];
    const yours = decisions.length === 1 ? "1 decision is yours" : `${decisions.length} decisions are yours`;
    return `${lead} ${yours}: ${listText(subjects)}.`;
  }
  const seat = seats.find((s) => s.seat_id === decision.seat);
  const who = seat ? `The ${seat.title}` : "A reviewer";
  // The code-written title of the decision, never the reviewer's hint.
  return `${lead} ${who} still raises a point that is ${STATUS.decision.replace(/^Needs /, "").toLowerCase()}: ${decision.decision_title || DECISION_TITLES[decision.decision_kind || "pricing"]}.`;
}

// The Report's top sentence: an open decision leads, then the client items; otherwise the first
// client item. Built from the lists' actions (hints), never raw objection text, never cut.
export function reportTakeaway(report) {
  const confirm = report.confirm_with_client || [];
  const details = report.decision_details || [];
  const decision = details.length ? details[0].hint || details[0].text : (report.decisions || [])[0];
  const items = plural(confirm.length, "item", "items");
  const then = confirm.length ? ` Then confirm ${items} with the client.` : "";
  const title = details.length ? details[0].title : "";
  if (title) {
    // The code-written title ("Choose the commercial model"), never the seat's hint.
    return `${report.verdict}. First, ${title.charAt(0).toLowerCase()}${clause(title).slice(1)}.${then}`;
  }
  // A decision stored before titles existed was always about pricing; never the hint.
  if (decision) return `${report.verdict}. First, choose the commercial model.${then}`;
  if (confirm.length) {
    // Client items are written as questions to the client (Phase 10b).
    const first = String(confirm[0]).trim();
    if (first.endsWith("?")) return `${report.verdict}. First, ask the client: ${first}`;
    return `${report.verdict}. First, confirm with the client: ${clause(first)}.`;
  }
  return `${report.verdict}. Nothing is waiting for the client.`;
}
