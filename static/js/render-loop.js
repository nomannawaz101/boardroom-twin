// Stages 4 and 5: the revision loop and the final report. Built from server responses; all AI
// text goes in as text nodes (guard G12). Totals and verdicts are computed by code; the ratings
// and reasons behind them are written by AI.

import {
  SECTION_TITLES, button, scrollRegion, decisionPill, decisionText, h, handLine, modelChip, proposal, scoreText, seconds,
} from "./render.js";
import {
  KIND_SHORT, raisedBy, voteCounts, SCORES_MOVE, keyLabel, keyNote, notAnsweredText, needsText, outOf10, WEEKDAYS, OUTCOMES, ROLES, WORDS as W, STATUS, WORDS, codeText, objectionId, reviewerCount, statementId,
  BRIEF_CHECK, FIRM_NAME, REPORT_ACTIONS, REQUIREMENTS_TILE, REQ_TABLE, notClearedNote,
} from "./labels.js";

const GATE_CLASSES = { pass: "pill-good", pass_with_conditions: "pill-cond", blocked: "pill-bad" };
const VERDICT_CLASSES = {
  approved: "verdict-good", approved_with_conditions: "verdict-good",
  review_incomplete: "verdict-warn", not_ready: "verdict-bad",
};
const ACTION_WORDS = { replace: "Changed", remove: "Removed", add: "Added", assume: "Assumption" };
const REFUSAL_WORDS = {
  locked: "this figure is fixed by code and cannot be changed",
  unknown_claim: "no such statement",
  unknown_objection: "no open objection with that id",
  empty: "no text",
  client_only: "only the client can settle this, so it can only be an assumption",
  protected: "commercial facts, dates and brief statements can only change through an assumption",
  duplicate: "the proposal already says the same",
  decision: `this is ${FIRM_NAME}' decision`,
  status: "it states something as already done or in place",
  unsupported: "the brief does not say this",
  no_change: "the new text is the same as the old",
  no_deliverable: "it does not name the deliverable the objection asks for",
  invented: "it names a rule, standard or figure the objection and brief do not",
  ours_to_answer: "this objection is ours to answer, not a question for the client",
};

function notAnsweredRow(id) {
  return h("div", { class: "change refused" },
    h("span", { class: "num change-id" }, objectionId(id)),
    h("span", { class: "muted" }, `Not answered by the ${ROLES.bid_manager}.`));
}

function plural(count, one, many) {
  return `${count} ${count === 1 ? one : many}`;
}

// --- Loop chips: "Board round 1: 2 of 5 can proceed" → … → "Stopped by code" ---

// Each step carries the arrow that leads to it, as one unit that never breaks, so an arrow is
// never left alone at the end of a line.
export function loopChips(rounds, stop, running) {
  const chips = rounds.map((round, i) => h("span", { class: "loop-chip" }, i === 0
    ? `Board round 1: ${round.progress.able} of ${reviewerCount(round.progress.total)} can approve`
    : `Revision round ${i} → Board round ${round.no}: ${round.progress.able} of ${round.progress.total}`));
  chips.push(stop && stop.stopped
    ? h("span", { class: "loop-chip loop-stop" }, W.stoppedByRules)
    : h("span", { class: "loop-chip" }, running ? `${ROLES.bid_manager} working…` : "Next round"));
  return chips.map((chip, i) => h("span", { class: "loop-step" },
    i ? h("span", { class: "loop-arrow", "aria-hidden": "true" }, "→") : null, chip));
}

// --- One Bid Manager round and the re-vote that followed it ---

function changeRow(change) {
  if (change.outcome !== "applied") {
    return h("div", { class: "change refused" },
      h("span", { class: "num change-id" }, objectionId(change.objection_id)),
      h("span", { class: "muted" }, `${W.notApplied}: ${REFUSAL_WORDS[change.outcome]}${change.claim_id ? ` (${statementId(change.claim_id)})` : ""}.`));
  }
  const old = change.old_text ? h("del", { class: "old-text" }, change.old_text) : null;
  const next = change.new_text ? h("span", {}, change.new_text) : h("span", { class: "muted" }, "Removed.");
  return h("div", { class: "change" },
    h("span", { class: "num change-id" }, objectionId(change.objection_id)),
    h("div", { class: "change-body" },
      h("span", { class: "change-action" }, ACTION_WORDS[change.action]),
      old, next));
}

// One row per objection per round: its final result. Refused tries before it fold into one
// short note, and the objection is not repeated.
export function roundRows(changes) {
  const groups = new Map();
  for (const change of changes) {
    if (!groups.has(change.objection_id)) groups.set(change.objection_id, []);
    groups.get(change.objection_id).push(change);
  }
  return [...groups.values()].map((group) => {
    const applied = group.filter((c) => c.outcome === "applied");
    const refused = group.filter((c) => c.outcome !== "applied");
    const final = applied.length ? applied[applied.length - 1] : refused[refused.length - 1];
    const folded = applied.length ? refused.length : refused.length - 1;
    const row = changeRow(final);
    if (folded > 0) {
      row.append(h("span", { class: "muted small tries" }, `${folded} ${folded === 1 ? "try" : "tries"} refused`));
    }
    return row;
  });
}

function seatNote(seat, tracker) {
  if (seat.status === "not_reviewed") return WORDS.didNotAnswer;
  const open = tracker.filter((t) => t.seat === seat.seat_id && t.status === "open").map((t) => objectionId(t.id));
  if (seat.condition) return `${seat.condition}${open.length ? ` (${open.join(", ")})` : ""}`;
  return open.length ? `Still open: ${open.join(", ")}` : "Nothing open.";
}

// Before → after with an arrow and colour: up, down or the same. A missing score shows "—".
export function scoreMove(before, after) {
  const known = (v) => v !== null && v !== undefined;
  const text = `${known(before) ? scoreText(before) : "—"} → ${known(after) ? scoreText(after) : "—"}`;
  if (!known(before) || !known(after)) return h("span", { class: "move" }, text);
  const diff = Math.round((after - before) * 100) / 100;
  const [arrow, cls, word] = diff > 0 ? ["▲", "move-up", "up"] : diff < 0 ? ["▼", "move-down", "down"] : ["=", "move-same", "the same"];
  return h("span", { class: `move ${cls}`, title: `Score ${word}` }, text, " ", h("span", { "aria-hidden": "true" }, arrow));
}

function voteRow(seat, before, tracker) {
  const score = seat.kind === "gate"
    ? h("span", { class: "gate-tag" }, WORDS.signOffShort)
    : scoreMove(before ? before.score : null, seat.score);
  return h("div", { class: "vote-row" },
    h("strong", {}, seat.title),
    h("span", { class: "num muted" }, score),
    decisionPill(seat),
    h("span", { class: "vote-note" }, seatNote(seat, tracker)));
}

// One line for a collapsed round: changes applied, and how many scoring reviewers moved.
export function roundSummary(bidRound, before, after) {
  const applied = bidRound.changes.filter((c) => c.outcome === "applied").length;
  let up = 0;
  let down = 0;
  for (const seat of after.seats.filter((s) => s.kind === "scoring")) {
    const prior = before.seats.find((s) => s.seat_id === seat.seat_id);
    if (!prior || prior.score === null || prior.score === undefined || seat.score === null || seat.score === undefined) continue;
    if (seat.score > prior.score) up += 1;
    if (seat.score < prior.score) down += 1;
  }
  return `Round ${bidRound.no}: ${plural(applied, "change", "changes")}, ${reviewerCount(up)} up, ${down} down`;
}

export function bidRoundCard(bidRound, step, before, after, tracker, stopped, expanded = true) {
  const answered = bidRound.answered.length ? `answered ${bidRound.answered.map(objectionId).join(", ")}` : "answered nothing";
  const previous = Object.fromEntries(before.seats.map((s) => [s.seat_id, s]));
  const open = tracker.filter((t) => t.status === "open");
  const objections = open.filter((t) => t.kind === "O").map((t) => objectionId(t.id));
  const conditions = open.filter((t) => t.kind === "C").length;
  const handBack = stopped || !open.length
    ? null
    : handLine(`${W.passesTo} ${ROLES.bid_manager}: ${objections.length ? `the open objections (${objections.join(", ")})` : "no open objections"}${conditions ? ` and ${plural(conditions, "condition", "conditions")}` : ""}.`);
  // Two cards per round (design v12): what the Revision Editor changed, then the board's vote on
  // it, in one block that collapses to a one-line summary.
  return h("details", { class: "round-pair", open: expanded },
    h("summary", { class: "round-summary" }, roundSummary(bidRound, before, after)),
    h("article", { class: "card round-card" },
      h("div", { class: "agent-head" },
        h("strong", {}, `${ROLES.bid_manager} · round ${bidRound.no}`),
        step ? modelChip(step) : null,
        h("span", { class: "num agent-time" }, `${step ? seconds(step.duration_ms) : ""} · ${answered}`)),
      h("div", { class: "change-list" }, ...roundRows(bidRound.changes),
        ...(bidRound.not_answered || []).map(notAnsweredRow))),
    h("article", { class: "card round-card" },
      h("div", { class: "agent-head" },
        h("strong", {}, `Board vote · round ${after.no}`),
        h("span", { class: "muted small" }, `The whole board read draft ${bidRound.draft_no}.`)),
      h("div", { class: "vote-list" }, ...after.seats.map((s) => voteRow(s, previous[s.seat_id], tracker))),
      handBack));
}

// --- Side column: scores by round, gates by round, why the loop stopped, the tracker ---

export function scoresByRound(rounds) {
  const scoring = rounds[0].seats.filter((s) => s.kind === "scoring");
  const blocks = scoring.map((seat) => {
    const rows = rounds.map((round) => {
      const result = round.seats.find((s) => s.seat_id === seat.seat_id);
      const score = result && result.score !== null && result.score !== undefined ? result.score : null;
      const label = score === null ? "not reviewed" : scoreText(score);
      return h("div", { class: "round-bar" },
        h("span", { class: "num" }, `R${round.no}`),
        h("div", { class: "bar small-bar", role: "img", "aria-label": `Round ${round.no}: ${label}, needs ${seat.needed.toFixed(1)}` },
          h("span", { class: "bar-fill fill-round", style: `width: ${(score || 0) * 10}%` }),
          h("span", { class: "bar-tick", style: `left: ${seat.needed * 10}%` })),
        h("span", { class: "num" }, label));
    });
    return h("div", { class: "round-seat" },
      h("div", {}, h("strong", {}, seat.title), h("span", { class: "muted" }, ` ${needsText(seat.needed)}`)),
      ...rows);
  });
  return [h("h2", {}, "Scores by round"), ...blocks,
    h("p", { class: "muted small" }, "The black tick is the score each executive needs."),
    h("p", { class: "muted small" }, SCORES_MOVE)];
}

export function gatesByRound(rounds) {
  const gates = rounds[0].seats.filter((s) => s.kind === "gate");
  if (!gates.length) return [];
  const rows = gates.map((gate) => {
    // Each chip after the first carries its leading arrow in one unbreakable unit, so a wrap
    // never leaves an arrow at the end of a line.
    const chips = rounds.map((round, i) => {
      const result = round.seats.find((s) => s.seat_id === gate.seat_id);
      const cls = result && result.outcome ? GATE_CLASSES[result.outcome] : "pill-none";
      const chip = h("span", { class: `pill ${cls}`, title: result ? decisionText(result) : "" }, `R${round.no}: ${result ? decisionText(result) : "—"}`);
      return h("span", { class: "loop-step" }, i ? h("span", { class: "loop-arrow", "aria-hidden": "true" }, "→") : null, chip);
    });
    return h("div", { class: "gate-round" }, h("span", {}, gate.title), h("div", { class: "chips" }, ...chips));
  });
  return [h("h2", { class: "sub-h" }, `${WORDS.signOffTitle} by round`), ...rows];
}

export function whyStopped(stop) {
  if (!stop || !stop.stopped) return [h("h2", {}, "The loop is still running")];
  if (stop.reasons.includes("failed")) {
    // A round that did not complete: a warning, not a normal stop.
    return [h("h2", {}, "Why the loop stopped"), ...stop.lines.map((line) => h("p", { class: "msg m-warn" }, line))];
  }
  return [
    h("h2", {}, "Why the loop stopped"),
    h("div", { class: "msg m-info" }, h("ul", { class: "why-list" }, ...stop.lines.map((line) => h("li", {}, codeText(line))))),
    h("p", { class: "muted small" }, "Fixed rules decide when the loop stops, never an agent: every reviewer can approve, the scores stop improving, the round limit is reached, or the run reaches its per-run cost limit."),
  ];
}

function trackerStatus(item) {
  if (item.status === "fixed") {
    const fixedIn = item.history.find((entry) => entry.state === "resolved");
    const bid = fixedIn ? fixedIn.round - 1 : null;
    return h("span", { class: "pill pill-good" }, bid ? STATUS.resolvedIn(bid) : STATUS.resolved);
  }
  if (item.decision) return h("span", { class: "pill pill-bad" }, STATUS.decision);
  // A client item already written as an assumption waits for the client's answer.
  if (item.kind === "C") return h("span", { class: "pill pill-cond" }, item.answered_in.length ? STATUS.waitingClient : STATUS.askClient);
  if (item.answered_in.length) return h("span", { class: "pill pill-cond" }, STATUS.awaiting);
  return h("span", { class: "pill pill-bad" }, STATUS.open);
}

// The latest change code applied for an objection, across every Bid Manager round.
function lastChange(revisions, id) {
  const applied = revisions.flatMap((r) => r.changes)
    .filter((c) => c.objection_id === id && c.outcome === "applied");
  return applied.length ? applied[applied.length - 1] : null;
}

const CHANGE_CHIPS = { add: "chip-good", replace: "chip-good", assume: "chip-cond", remove: "chip-none" };

export function objectionsTable(tracker, seats, revisions) {
  const titles = Object.fromEntries(seats.map((s) => [s.seat_id, s.title]));
  const ordered = [...tracker].sort((a, b) => (a.kind !== b.kind ? (a.kind === "O" ? -1 : 1) : Number(a.id.slice(1)) - Number(b.id.slice(1))));
  const rows = ordered.map((t) => {
    const change = lastChange(revisions, t.id);
    const text = change ? change.new_text || "Removed." : "";
    const what = change
      ? h("div", { class: "what-changed" },
          h("span", { class: `chk-chip ${CHANGE_CHIPS[change.action]}` }, ACTION_WORDS[change.action]),
          h("span", { class: "one-line wrap-text" }, text))
      : h("span", { class: "muted" }, `Not changed by the ${ROLES.bid_manager}`);
    return h("tr", {},
      h("td", { class: "num" }, h("strong", {}, objectionId(t.id))),
      h("td", {}, raisedBy(t, titles)),
      h("td", {}, h("span", { class: "wrap-text" }, t.text,
        t.claim_ids.length ? h("span", { class: "num claim-id" }, ` ${t.claim_ids.map(statementId).join(", ")}`) : null),
        t.quote ? h("span", { class: "quote-line wrap-text" }, `"${t.quote}"`) : null,
        t.decision && t.options && t.options.length
          ? h("ul", { class: "option-list" }, ...t.options.map((o) => h("li", {}, o)))
          : null),
      h("td", {}, what),
      h("td", { class: "status-cell" }, trackerStatus(t)));
  });
  return [
    h("div", { class: "log-head" },
      h("h2", {}, "Objection tracker"),
      h("span", { class: "muted small" }, "The latest change code applied for each objection; full text in the tooltip.")),
    scrollRegion("Objections and what changed table", h("table", {},
      h("thead", {}, h("tr", {}, ...["ID", "Raised by", "Challenge", "What changed", "Status"].map((c) => h("th", { scope: "col" }, c)))),
      h("tbody", {}, ...rows))),
    h("p", { class: "log-foot muted small" }, `An objection counts as resolved only after the reviewer who raised it has read the new text and agreed. "${STATUS.awaiting}" means the ${ROLES.bid_manager} changed the proposal; the reviewer has not agreed yet.`),
  ];
}

export function loopStats(steps) {
  const ms = steps.reduce((n, s) => n + s.duration_ms, 0);
  const cost = steps.reduce((n, s) => n + s.cost_usd, 0);
  return [
    h("span", {}, plural(steps.length, "AI step", "AI steps")),
    h("span", { class: "num", title: "Agent time added up. Cost is estimated from token counts at list prices; it is not a bill." },
      `${Math.round(ms / 1000)} s · $${cost.toFixed(2)} ${W.estimate}`),
  ];
}

// --- The final report ---

// The ring shows the final average of the scoring seats, read from the report's own key number
// ("6.2 → 7.2"), never computed here. Without that number there is no ring.
// The label changed in Phase 10c; runs saved before it keep the old one.
const AVERAGE_LABELS = ["Average score, scoring reviewers", "Average score, scoring seats"];
export function finalAverage(numbers) {
  const average = (numbers || []).find((n) => AVERAGE_LABELS.includes(n.label));
  if (!average) return null;
  const last = average.value.split("→").pop().trim();
  return /^\d+(\.\d+)?$/.test(last) ? last : null;
}

function scoreRing(numbers) {
  const value = finalAverage(numbers);
  if (value === null) return null;
  const percent = Math.max(0, Math.min(100, Math.round(Number(value) * 10)));
  return h("div", { class: "score-ring", style: `--p: ${percent}`, role: "img", "aria-label": `Final average score ${value} of 10` },
    h("span", { class: "ring-in" }, h("span", { class: "num" }, value), h("small", {}, "of 10")));
}

// The banner's first sentence counts the last vote; the rest of the server's summary follows.
function bannerSummary(report, latest) {
  const text = codeText(report.summary);
  if (!latest) return text;
  const rest = text.replace(/^[^.]*\.\s*/, "");
  return `${voteCounts(latest)}${rest ? ` ${rest}` : ""}`;
}

// The Report's actions: the client proposal is the main one; the internal print and the run
// data are secondary. `confirmCount` is the client document's number of items to confirm.
function reportActions(report, actions) {
  const note = report.verdict_code === "not_ready" && actions.confirmCount !== undefined
    ? h("p", { class: "client-note" }, notClearedNote(actions.confirmCount))
    : null;
  return h("div", { class: "verdict-actions no-print" },
    h("div", { class: "client-action" },
      button(REPORT_ACTIONS.clientPdf, "btn btn-light client-btn", actions.onClient),
      h("p", { class: "client-tip" }, REPORT_ACTIONS.printTip),
      note),
    h("div", { class: "secondary-actions" },
      button(REPORT_ACTIONS.printInternal, "btn btn-ghost small-btn", actions.onPrint),
      button(REPORT_ACTIONS.clientPreview, "link-light small", actions.onPreview),
      button(REPORT_ACTIONS.runData, "link-light small", actions.onDownload)));
}

// "Checks against your brief": each fixed-rule check on the final draft, passed or to check.
export function briefChecks(checks) {
  if (!checks || !checks.length) return [];
  const rows = checks.map((c) => h("li", { class: c.passed ? "check-ok" : "check-bad" },
    h("span", { class: c.passed ? "pill-good" : "pill-cond" }, c.passed ? BRIEF_CHECK.passed : BRIEF_CHECK.failed),
    " ", c.text));
  return [
    h("h2", {}, BRIEF_CHECK.title),
    h("p", { class: "muted small" }, BRIEF_CHECK.intro),
    h("ul", { class: "brief-checks" }, ...rows),
  ];
}

export function verdictBanner(report, actions, latest = null) {
  return h("section", { class: `verdict ${VERDICT_CLASSES[report.verdict_code] || "verdict-warn"}`, "aria-labelledby": "verdict-h" },
    scoreRing(report.numbers),
    h("div", { class: "verdict-text" },
      h("span", { class: "num eyebrow-light" }, "VERDICT"),
      h("h1", { id: "verdict-h" }, report.verdict),
      h("strong", { class: "tnum verdict-headline" }, report.headline),
      h("p", {}, bannerSummary(report, latest))),
    reportActions(report, actions));
}

// The rows of "Requirements and where they are covered": each extracted requirement with the
// statements (id and section) that cover it, from data the run already has.
export function requirementRows(requirements, claims) {
  return (requirements || []).map((r) => {
    const covering = (claims || []).filter((c) => (c.covers || []).includes(r.id));
    return {
      id: r.id,
      text: r.text,
      covered: covering.map((c) => ({ id: statementId(c.id), section: SECTION_TITLES[c.section] || c.section })),
    };
  });
}

// Collapsed by default behind a button with aria-expanded; left out of print.
export function requirementsTable(requirements, claims) {
  const rows = requirementRows(requirements, claims);
  if (!rows.length) return [];
  const tableId = "req-table";
  const toggle = h("button", { type: "button", class: "btn btn-plain small-btn", "aria-expanded": "false", "aria-controls": tableId }, REQ_TABLE.show);
  const body = rows.map((row) => h("tr", {},
    h("th", { scope: "row", class: "num" }, row.id),
    h("td", {}, row.text),
    h("td", {}, row.covered.length
      ? row.covered.map((c) => `${c.id} (${c.section})`).join(", ")
      : h("span", { class: "pill-cond" }, REQ_TABLE.notCovered))));
  const table = scrollRegion(REQ_TABLE.title,
    h("table", { class: "req-table" },
      h("caption", { class: "sr-only" }, REQ_TABLE.title),
      h("thead", {}, h("tr", {}, ...REQ_TABLE.columns.map((c) => h("th", { scope: "col" }, c)))),
      h("tbody", {}, ...body)),
    { id: tableId, hidden: true });
  toggle.addEventListener("click", () => setTableOpen(toggle, table, toggle.getAttribute("aria-expanded") !== "true"));
  return [
    h("div", { class: "card-title-row" }, h("h2", { id: "req-h" }, REQ_TABLE.title), toggle),
    h("p", { class: "muted small" }, REQ_TABLE.intro),
    table,
  ];
}

export function setTableOpen(toggle, table, open) {
  toggle.setAttribute("aria-expanded", String(open));
  toggle.textContent = open ? REQ_TABLE.hide : REQ_TABLE.show;
  table.hidden = !open;
}

export function keyNumbers(numbers, onRequirements = null) {
  return numbers.map((n) => {
    const day = /^(Mon|Tue|Wed|Thu|Fri|Sat|Sun) (.+)$/.exec(n.value);
    const value = day
      ? [h("strong", { class: "tnum key-value nowrap" }, day[2]), h("span", { class: "small key-day" }, WEEKDAYS[day[1]])]
      : [h("strong", { class: "tnum key-value" }, n.value)];
    // The coverage tile links to the requirements table.
    const link = onRequirements && n.label === REQUIREMENTS_TILE
      ? h("a", { href: "#report-reqs", class: "small key-link no-print" }, REQ_TABLE.link)
      : null;
    if (link) link.addEventListener("click", onRequirements);
    return h("div", { class: "card key-number" },
      h("span", { class: "muted small" }, keyLabel(n.label)),
      ...value,
      n.note ? h("span", { class: "muted small" }, keyNote(n.note)) : null,
      link);
  });
}

// Each scoring reviewer's draft 1 score and final score, with the move.
export function scoreMoves(rounds) {
  const first = rounds[0];
  const last = rounds[rounds.length - 1];
  const scoring = first.seats.filter((s) => s.kind === "scoring");
  if (!scoring.length) return [];
  const rows = scoring.map((seat) => {
    const final = last.seats.find((s) => s.seat_id === seat.seat_id);
    return h("li", {}, h("span", {}, seat.title), scoreMove(seat.score, final ? final.score : null));
  });
  return [
    h("h2", {}, "Scores by reviewer, draft 1 → final (out of 10)"),
    h("ul", { class: "move-list" }, ...rows),
    h("p", { class: "muted small" }, SCORES_MOVE),
  ];
}

// The objection in words, cut to fit with the full text in the title, then its shown id.
function objectionWords(id, tracker) {
  const item = tracker.find((t) => t.id === id);
  if (!item) return h("span", { class: "change-obj" }, h("span", { class: "num change-id" }, objectionId(id)));
  return h("span", { class: "change-obj" },
    h("span", { class: "wrap-text" }, item.text), h("span", { class: "num change-id" }, objectionId(id)));
}

// One row per objection: its latest change (type and text), and every round that answered it.
export function groupedChanges(changes) {
  const byId = new Map();
  for (const c of changes) {
    const seen = byId.get(c.objection_id);
    const rounds = seen ? [...new Set([...seen.rounds, c.round])].sort((a, b) => a - b) : [c.round];
    const latest = !seen || c.round >= seen.latest.round ? c : seen.latest;
    byId.set(c.objection_id, { latest, rounds });
  }
  return [...byId.values()];
}

function roundsText(rounds) {
  return rounds.length > 1 ? `rounds ${rounds.join(", ")}` : `round ${rounds[0]}`;
}

export function changesSince(changes, notAnswered = [], tracker = []) {
  const rows = changes.length
    ? groupedChanges(changes).map(({ latest, rounds }) => h("li", { class: "change-line" },
        objectionWords(latest.objection_id, tracker),
        h("span", { class: "change-action" }, `${latest.action}, ${roundsText(rounds)}`),
        h("span", {}, latest.text)))
    : [h("li", { class: "muted" }, `No change was made: the loop stopped before a ${ROLES.bid_manager} round.`)];
  return [
    h("div", { class: "card-title-row" }, h("h2", {}, "What changed since draft 1"),
      h("span", { class: "muted small" }, "Each change answers one objection")),
    h("ol", { class: "changes-list" }, ...rows),
    notAnswered.length ? h("strong", { class: "small" }, `Not answered by the ${ROLES.bid_manager}`) : null,
    notAnswered.length
      ? h("ol", { class: "changes-list" }, ...notAnswered.map((c) => h("li", { class: "change-line" },
          objectionWords(c.objection_id, tracker),
          h("span", { class: "change-action" }, `round ${c.round}`),
          h("span", {}, c.text))))
      : null,
  ].filter(Boolean);
}

export function finalProposal(claims, draftNo, client) {
  return proposal(claims, `Proposal for ${client} · ${W.finalDraft} (draft ${draftNo})`, "final-h");
}

// A scoring seat has a needed score: it shows its score, or "—" when it did not answer. Only a
// sign-off check shows "Signs off".
function memoScore(m) {
  const scoring = m.needed !== null && m.needed !== undefined;
  if (!scoring) return KIND_SHORT.gate;
  if (m.score === null || m.score === undefined) return "—";
  return `${outOf10(scoreText(m.score))}, ${needsText(m.needed).replace(" of 10", "")}`;
}

export function decisionMemo(memo) {
  const rows = memo.map((m) => h("tr", {},
    h("td", {}, h("strong", {}, m.title)),
    h("td", {}, decisionPill(m)),
    h("td", { class: "nowrap" }, memoScore(m)),
    h("td", {}, notAnsweredText(m.reason))));
  return [
    h("div", { class: "log-head" }, h("h2", { id: "memo-h" }, "Board decision memo")),
    scrollRegion("Board decision memo table", h("table", {},
      h("thead", {}, h("tr", {}, ...["Reviewer", "Result", "Score", "What they need"].map((c) => h("th", { scope: "col" }, c)))),
      h("tbody", {}, ...rows))),
  ];
}

// "What to do next", right under the verdict: the two lists the run already has, shown only
// here. An empty list is hidden; the whole box is hidden when both are empty.
// A decision with the options code wrote for it, as a short list under it.
function decisionItem(text, options = []) {
  return h("li", {}, text, options.length
    ? h("ul", { class: "option-list" }, ...options.map((o) => h("li", {}, o)))
    : null);
}

export function whatNext(confirm, decisions = [], details = [], gaps = [], check = []) {
  const decided = details.length
    // The code-written title and options only: never the reviewer's hint.
    ? details.map((d) => decisionItem(d.title || "Choose the commercial model", d.options))
    : decisions.map((d) => decisionItem(d));
  const lists = [
    confirm.length ? h("div", {}, h("h3", {}, W.confirmWithClient), h("ol", { class: "confirm-list" }, ...confirm.map((c) => h("li", {}, c)))) : null,
    decided.length ? h("div", {}, h("h3", {}, W.decisionsForYou), h("ol", { class: "confirm-list" }, ...decided)) : null,
    gaps.length ? h("div", {}, h("h3", {}, "Not addressed in the proposal yet"), h("ol", { class: "confirm-list" }, ...gaps.map((g) => h("li", {}, g)))) : null,
    check.length ? h("div", {}, h("h3", {}, "Check before sending"), h("ol", { class: "confirm-list" }, ...check.map((c) => h("li", {}, c)))) : null,
  ].filter(Boolean);
  if (!lists.length) return [];
  return [h("h2", { class: "close-title" }, W.whatToDoNext), h("div", { class: "next-cols" }, ...lists)];
}

export function meetingPrep(confirm) {
  return [
    h("h2", {}, "Meeting prep"),
    h("p", { class: "muted small" }, "The Presales Lead's questions and next steps arrive in a later build."),
    confirm.length ? null : h("p", { class: "muted small" }, "Nothing is waiting for the client."),
  ].filter(Boolean);
}

export function prototypeCard() {
  return [
    h("div", {}, h("h2", {}, "See what Stage 1 could look like"),
      h("p", { class: "muted small" }, "The UX Designer's concept screen arrives in a later build.")),
    button("Show prototype preview", "btn btn-primary small-btn no-print", null, true),
  ];
}
