// Every name the user sees for an internal code, id or role, in one place. Internal codes, ids
// and the run JSON never change; only what is shown does. docs/wording.md lists each display
// name and what it replaces, so a rename is one edit here plus one line there.

// The fictional firm the proposal team works for, written once (and once in config.py).
export const FIRM_NAME = "Lumen Works";

export const ROLES = {
  bid_manager: "Revision Editor",
  proposal_manager: "Proposal Writer",
  risk_analyst: "Risk & Compliance Analyst",
  qa_reviewer: "Fact Checker",
};

// Role names as the server writes them in code-built text (step labels, handoff lines,
// summaries), and what the user sees instead.
const ROLE_WORDS = [
  ["Bid Manager", ROLES.bid_manager],
  ["Proposal Manager", ROLES.proposal_manager],
  ["QA Reviewer", ROLES.qa_reviewer],
];

// Brief upload on the first page. The refusals for a file's content come from the server
// (docs/wording.md lists them); these are the page's own lines.
export const UPLOAD = {
  label: "Upload a brief (PDF, Word or text)",
  hint: "Up to 3 MB. The text goes into the box above for you to check before you start. The file is not kept.",
  reading: "Reading the file…",
  remove: "Remove",
  noFile: "Please choose a file to upload.",
  tooBig: "This file is larger than 3 MB. Please use a smaller file or paste the brief instead.",
  sendFailed: "The file could not be sent. Please try again or paste the brief instead.",
  failed: "This file could not be read. Please paste the brief instead.",
};

// The start page's required fields and what it says while they are not valid.
export const START_FORM = {
  briefLabel: "Client brief *",
  confirmLabel: "I confirm this brief uses made-up or public data *",
  requiredNote: "* required",
  tooShort: (n) => `The brief is too short: add at least ${n} more ${n === 1 ? "character" : "characters"}.`,
  tooLong: (n, limit) => `The brief has ${n} characters. The limit is ${limit}.`,
  tickBox: "Tick this box to continue",
  missingBrief: "a client brief",
  missingLonger: "a longer brief",
  missingShorter: "a shorter brief",
  missingConfirm: "the made-up data confirmation",
  missing: (items) => `To start, add ${items.join(" and ")}.`,
  ready: "Ready to start",
  sources: { form: "as you entered it", brief: "read from your brief", assumed: "assumed" },
  noCountry: "not named",
  chosen: "chosen",
};

// "Read from your brief", under the brief box while the user types or uploads.
export const READ_LINE = {
  prefix: "Read from your brief:",
  client: (name) => `Client ${name}`,
  country: (name) => `Country ${name}`,
  noClient: "Client not found in the brief",
  noCountry: "Country not found in the brief; it will be read at the next step",
  change: " (change it above if this is wrong)",
  conflict: (chosen, named) => `You chose ${chosen}. The brief names ${named}.`,
  needsThe: ["United States", "United Kingdom", "United Arab Emirates", "Netherlands"],
};

// "Requirements and where they are covered" on the internal report (screen only).
export const REQ_TABLE = {
  title: "Requirements and where they are covered",
  show: "Show the table",
  hide: "Hide the table",
  link: "Where each is covered",
  columns: ["Requirement", "What it asks", "Covered by"],
  notCovered: "Not covered yet",
  intro: "Each requirement code extracted from the brief, and the statements in the final draft that cover it.",
};
export const REQUIREMENTS_TILE = "Requirements from the brief";

// The Brief check: fixed rules, no model, after draft 1 and each revision.
export const BRIEF_CHECK = {
  label: "Brief check (fixed rules)",
  title: "Checks against your brief",
  intro: "Fixed rules compared the final draft with the facts in your brief.",
  passed: "Passed",
  failed: "Check",
};
export function briefCheckSummary(checks) {
  const failed = checks.filter((c) => !c.passed).length;
  const passed = checks.length - failed;
  return failed ? `${passed} passed, ${failed} to check` : `All ${passed} checks passed`;
}

// The Report page's actions: the client proposal first, then the internal record.
export const REPORT_ACTIONS = {
  clientPdf: "Proposal for the client (PDF)",
  clientPreview: "Preview it first",
  printInternal: "Print internal report",
  runData: "Run data (JSON)",
  printTip: "In the print dialog, turn off Headers and footers.",
};
export function notClearedNote(count) {
  return `${count} ${count === 1 ? "item" : "items"} to confirm. The client board did not clear this draft.`;
}

// The recorded sample runs on the start page (static/js/sample-runs.js).
export const SAMPLE_RUNS = {
  heading: "Watch a recorded run",
  intro: "Choose one to watch the whole run, stage by stage. No AI call, no cost.",
  note: "Recorded sample run. Not generated from your brief.",
  where: (client, country) => `${client} · ${country}`,
  verdict: (label) => `Verdict: ${label}`,
};

export const WORDS = {
  recordedBanner: "Recorded sample run. Not generated from your brief.",
  livePaused: "Live runs are paused. Showing the recorded sample run.",
  sampleMissing: "The recorded sample run is not available right now.",
  reviewer: "reviewer",
  reviewers: "reviewers",
  statement: "statement",
  statements: "statements",
  signOff: "sign-off check",
  signOffs: "sign-off checks",
  signOffTitle: "Sign-off checks",
  signOffShort: "sign-off",
  signOffReviewers: "sign-off reviewers",
  signOffReviewer: "sign-off reviewer",
  scoringReviewers: "scoring reviewers",
  required: "Required",
  keyFacts: "Key facts from the brief",
  fixedRules: "Fixed rules",
  ai: "AI",
  publicApi: "PUBLIC API",
  retryReviewer: "Retry this reviewer",
  retryingReviewer: "Retrying this reviewer…",
  notAnswered: "This reviewer did not answer.",
  didNotAnswer: "Did not answer in this round.",
  decisionsForYou: "Decisions for you",
  confirmWithClient: "Confirm with the client",
  whatToDoNext: "What to do next",
  finalDraft: "Final draft",
  passesTo: "Passes to",
  stoppedByRules: "Stopped by fixed rules",
  estimate: "estimate",
  notApplied: "Not applied",
  partial: "Answered only some questions",
  tokensHelp: "Text the AI read and wrote, counted in tokens. The cost estimate comes from these counts at list prices.",
  lockedCost: "Cost fixed by code",
  aiSteps: "AI steps",
  tokens: "Tokens (AI text units)",
};

// Busy and failure states (Phase 6). Each failure screen says what happened and what is kept,
// and offers one button: try the step again where that can help, else the recorded sample.
export const BUSY_RETRYING = "The service is busy. Retrying in a few seconds…";
export const FAILURE_ACTIONS = {
  retry: "Try this step again",
  sample: "Watch the recorded sample instead",
};
const EARLIER_KEPT = "Everything from the earlier stages is kept.";
export const FAILURES = {
  brief_checks: {
    title: "The brief did not pass the checks",
    kept: "Your brief is still in the box, so you can change it and start again.",
    action: "sample",
  },
  passcode: {
    title: "The passcode was not accepted",
    kept: "Your brief is still in the box.",
    action: "sample",
  },
  busy: {
    title: "The service stayed busy",
    what: "The model service was still busy after several tries.",
    kept: EARLIER_KEPT,
    action: "retry",
  },
  quota: {
    title: "The daily limit is reached",
    what: "The model service has reached its daily limit, so live runs stop until tomorrow.",
    kept: EARLIER_KEPT,
    action: "sample",
  },
  timed_out: {
    title: "This step ran out of time",
    what: "The step came close to its time limit before every agent answered.",
    kept: EARLIER_KEPT,
    action: "retry",
  },
  state_refused: {
    title: "This run cannot continue",
    what: "Its saved data was changed or comes from another session, so the server refused it.",
    kept: "Your brief is still on the first page, so you can start a new run.",
    action: "sample",
  },
  network_lost: {
    title: "The connection was lost",
    what: "The page could not reach the server.",
    kept: "Everything on screen is kept in this page.",
    action: "retry",
  },
  call_cap: {
    title: "This run reached its limit of model calls",
    what: "No more model calls can be made for this run.",
    kept: EARLIER_KEPT,
    action: "sample",
  },
  stopped: {
    title: "Live runs are not available",
    kept: EARLIER_KEPT,
    action: "sample",
  },
  step_failed: {
    title: "This step did not finish",
    kept: EARLIER_KEPT,
    action: "retry",
  },
};

const BRIEF_CHECKS = new Set(["input_blocked", "too_long", "not_a_brief"]);
const STOPPED_CODES = new Set(["budget_used_up", "live_runs_paused"]);

// Which failure screen a failed request gets. `what` falls back to the server's plain message.
export function failureFor(result) {
  const code = result.error;
  let key = "step_failed";
  if (BRIEF_CHECKS.has(code)) key = "brief_checks";
  else if (code === "bad_passcode") key = "passcode";
  else if (code === "state_refused") key = "state_refused";
  else if (code === "network_lost") key = "network_lost";
  else if (STOPPED_CODES.has(code)) key = "stopped";
  else if (code === "rate_limited" || result.cause === "service_busy") key = "busy";
  else if (result.cause === "quota_exhausted") key = "quota";
  else if (result.cause === "timed_out") key = "timed_out";
  else if (result.cause === "call_cap") key = "call_cap";
  const screen = FAILURES[key];
  return { key, ...screen, what: screen.what || result.message || "" };
}

// What each seat kind does.
export const KINDS = { scoring: "Scores the proposal", gate: "Signs off or blocks it" };
export const KIND_SHORT = { scoring: "Scores", gate: "Signs off" };

// Gate outcomes; votes keep their wording.
export const OUTCOMES = {
  pass: "Signed off",
  pass_with_conditions: "Signed off, with conditions",
  blocked: "Blocked",
};

// Checklist item results from a gate answer.
export const ITEM_WORDS = { met: "Met", partly: "Partly", not_met: "Not met", missing: "Not answered" };

// Tracker statuses.
export const STATUS = {
  resolved: "Resolved",
  resolvedIn: (round) => `Resolved in round ${round}`,
  askClient: "Ask the client",
  waitingClient: "Waiting for the client",
  decision: "Needs your decision",
  awaiting: "Changed, awaiting re-read",
  open: "Open",
  blocker: "Blocker",
  condition: "Condition",
};

export const STAGE_NAMES = { 1: "Brief", 2: "Proposal team", 3: "Client board", 4: "Revisions", 5: "Report" };

export function tabTitle(stage) {
  return `Boardroom Twin: ${STAGE_NAMES[stage] || STAGE_NAMES[1]}`;
}

export const MODES = { Full: "Live run", Lite: "Lite run", Sample: "Sample run" };

export const LEGEND_AI = "AI = written by a model. Fixed rules = decided by code, the same every time.";
export const LEGEND_COLOURS = "Red = rejected or blocked. Amber = conditions or to confirm. Green = met or resolved. Purple = AI. Grey = fixed rules.";
export const BOARD_SUBTITLE = "Reviewers picked by fixed rules from the key facts in the brief.";
export const NO_OPEN = "No open objections";

// Scores always carry their scale; weights read as percentages.
export function outOf10(score) {
  return `${score} of 10`;
}

export function needsText(needed) {
  return `needs ${needed.toFixed(1)} of 10`;
}

export function weightText(weight) {
  return `weight ${Math.round(weight * 100)}%`;
}

// Key-number labels as the server writes them, and what the user sees.
export const KEY_LABELS = {
  "Average score, scoring reviewers": "Average score of the scoring reviewers (out of 10)",
  "Average score, scoring seats": "Average score of the scoring reviewers (out of 10)", // runs saved before Phase 10c
  "Objections fixed": "Objections resolved",
};

export function keyLabel(label) {
  return KEY_LABELS[label] || codeText(label);
}

// A key number's note in words: "+4 conditions to confirm" reads "4 items for the client to confirm".
export function keyNote(note) {
  return codeText(note).replace(/^\+(?=\d)/, "");
}
export const SCORES_MOVE = "Scores can move either way: each reviewer re-reads the whole draft from scratch, and AI ratings vary between reads.";
export const WEEKDAYS = { Mon: "Monday", Tue: "Tuesday", Wed: "Wednesday", Thu: "Thursday", Fri: "Friday", Sat: "Saturday", Sun: "Sunday" };

// Text is never cut, in JavaScript or CSS: long text wraps in full (class "wrap-text"), so no
// tooltip is the only place to read it.


// Static page texts, filled into every [data-text] element when the page starts.
export const PAGE_TEXT = {
  "legend-ai": LEGEND_AI,
  "footer-rule": "Every total and verdict is decided by fixed rules. AI writes the ratings and reasons.",
  "legend-colours": LEGEND_COLOURS,
  "hero-title": "Know what the client's board will challenge, before the meeting.",
  "hero-text": `A proposal team of AI agents writes the proposal. An AI copy of the client's evaluation board reviews it: executives who score it, and ${WORDS.signOffReviewers} who can block it. A ${ROLES.bid_manager} fixes what they object to, up to two rounds.`,
  // What a run does today, and nothing more: each phase that adds an agent or feature updates
  // these lines and the stats box (docs/wording.md).
  "step-1": `Business Analyst, Solution Architect, Delivery Manager, ${ROLES.risk_analyst} and ${ROLES.proposal_manager} draft the proposal, with dates that skip national public holidays and the cost also in the client's currency`,
  "step-2": "A board of 3 to 5 reviewers chosen by fixed rules: executives who score it and sign-off reviewers who check it",
  "intro": `You are the bid team at ${FIRM_NAME}, a fictional services firm. Paste a client brief or try a sample.`,
  "how-1": "Brief",
  "how-1-sub": "Paste a client brief or pick a sample. Code checks it before any AI call.",
  "how-2": "The team drafts the proposal",
  "how-3": "The client's board challenges it",
  "how-4": `The ${ROLES.bid_manager} answers each objection`,
  "how-5": "You get a report you can act on",
  "how-5-sub": "The verdict, the decisions for you, the items for the client and the changed proposal",
  "step-3": "Up to two rounds. The whole board votes again after each round",
  "full-draft": "Read the full draft 1, statement by statement, with tags",
  "board-intro": "Fixed rules picked the board from the brief. Every reviewer reads the draft at the same time, and fixed rules turn their answers into votes.",
  "gates-title": `Round 1 · ${WORDS.signOffTitle.toLowerCase()}`,
  "gates-intro": "Sign-off reviewers answer three checklist questions. They do not give a score.",
  "gates-rule": `"Not met" on a required item → Blocked. Any "Partly", or "Not met" on another item → ${OUTCOMES.pass_with_conditions}. All "Met" → ${OUTCOMES.pass}.`,
  "loop-eyebrow": "STAGE 4 OF 5 · UP TO 2 REVISION ROUNDS",
  "loop-title": `The ${ROLES.bid_manager} is answering the objections`,
  "loop-intro": `Each round: the ${ROLES.bid_manager} changes only what was objected to, then the whole board votes again. Fixed rules decide when the loop stops.`,
};

export function plural(count, one, many) {
  return `${count} ${count === 1 ? one : many}`;
}

export function reviewerCount(count) {
  return plural(count, WORDS.reviewer, WORDS.reviewers);
}

export function calculationCount(count) {
  return plural(count, "code calculation", "code calculations");
}

// How a vote split, from the round's seats: "Of 5 reviewers: 1 can approve, 2 rejected or
// blocked, 2 did not answer." A clause whose count is 0 is left out.
export function voteCounts(round) {
  const seats = round.seats || [];
  const missing = seats.filter((s) => s.status === "not_reviewed").length;
  const against = seats.filter((s) => s.status !== "not_reviewed" && (s.vote === "rejected" || s.outcome === "blocked")).length;
  const able = round.progress ? round.progress.able : seats.filter((s) => s.able).length;
  const total = round.progress ? round.progress.total : seats.length;
  const clauses = [
    able ? `${able} can approve` : null,
    against ? `${against} rejected or blocked` : null,
    missing ? `${missing} did not answer` : null,
  ].filter(Boolean);
  return clauses.length ? `Of ${reviewerCount(total)}: ${clauses.join(", ")}.` : `Of ${reviewerCount(total)}: none can approve yet.`;
}

export function statementCount(count) {
  return plural(count, WORDS.statement, WORDS.statements);
}

// Ids as shown: objections the proposal can fix "#1", client-only items "Q1", proposal
// statements "S1". The data ids (O1, C1 and C1) never change.
export function objectionId(id) {
  const match = /^([OC])(\d+)$/.exec(String(id));
  if (!match) return String(id);
  return match[1] === "O" ? `#${match[2]}` : `Q${match[2]}`;
}

export function statementId(id) {
  const match = /^C(\d+)$/.exec(String(id));
  return match ? `S${match[1]}` : String(id);
}

// "CFO and Enterprise Architect": the seat that raised an objection and any seat that raised it again.
export function raisedBy(item, titles) {
  const names = [item.seat, ...(item.also_raised_by || [])].map((id) => titles[id] || id);
  return names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names[0];
}

export function roleName(agentId, fallback) {
  return ROLES[agentId] || fallback;
}

// One name per reviewer on every screen: once the board plan is known, a seat's step shows the
// seat title the board shows; before that, and for every other agent, the role label.
export function stepName(step, plan) {
  const seat = plan && plan.seats ? plan.seats.find((s) => s.id === step.agent) : null;
  return seat ? seat.title : roleName(step.agent, codeText(step.label));
}

// Code-written server text (step labels, summaries, handoff lines, stop lines, report notes)
// in the words the user sees. Model-written text never passes through here.
const CODE_TEXT = [
  ...ROLE_WORDS.map(([from, to]) => [new RegExp(`\\b${from}\\b`, "g"), to]),
  [/\bHands to\b/g, WORDS.passesTo],
  [/\bBoard composer\b/g, "board picker"],
  [/\ba case file\b/g, "a summary of the brief"],
  [/\bthe case file\b/g, "the summary of the brief"],
  [/\bPass, with conditions\b/g, OUTCOMES.pass_with_conditions],
  [/\bPass\b/g, OUTCOMES.pass],
  [/\bcontext flags\b/g, "key facts"],
  [/\bflags\b/g, "key facts"],
  [/\bconditions to confirm\b/g, "items for the client to confirm"],
  [/\bcondition to confirm\b/g, "item for the client to confirm"],
  [/\bscoring seats\b/g, WORDS.scoringReviewers],
  [/\bboard seats\b/g, WORDS.reviewers],
  [/\bEvery seat on the board\b/g, "Every reviewer"],
  [/\bcan proceed\b/g, "can approve"],
  [/\bseats\b/g, WORDS.reviewers],
  [/\bseat\b/g, WORDS.reviewer],
  [/\bclaims\b/g, WORDS.statements],
  [/\bclaim\b/g, WORDS.statement],
  [/\bgatekeepers\b/g, WORDS.signOffReviewers],
  [/\bgates\b/g, WORDS.signOffs],
  [/\bgate\b/g, WORDS.signOff],
  [/\b(\d+ of \d+ reviewers can approve)\./g, "$1 this draft."],
  [/\bO(\d+)\b/g, "#$1"],
];

// Client-only item ids of the current run. "C1" in code-written text becomes "Q1" only when C1
// is one of them; a statement id that looks the same (also "C1") is left as it is.
let clientIds = new Set();

// Server sentences about a seat that did not answer, shown in one plain line. There is no
// retry button where these appear, so the text never asks the reader to retry.
const NOT_ANSWERED_SENTENCES = [
  /^Did not answer, so this (?:seat|reviewer) is not reviewed\. Retry the (?:seat|reviewer)\.$/,
  /^Did not answer after .+, so this (?:seat|reviewer) is Not reviewed\..*$/,
];

export function notAnsweredText(text) {
  return NOT_ANSWERED_SENTENCES.some((pattern) => pattern.test(String(text || ""))) ? WORDS.didNotAnswer : text;
}

export function setClientIds(tracker) {
  clientIds = new Set((tracker || []).filter((t) => t.kind === "C").map((t) => t.id));
}

// Why a step failed, in plain words, from its error class (mirrors the server's plain reasons).
const BUSY_KINDS = ["rate_limit", "timeout", "server"];
const KIND_REASONS = {
  quota_exhausted: "The model service has reached its daily limit.",
  call_cap: "This run reached its limit of model calls.",
};
export function failureReason(error) {
  if (!error) return "";
  const kind = error.split(":")[0];
  if (KIND_REASONS[kind]) return KIND_REASONS[kind];
  return BUSY_KINDS.includes(kind)
    ? "The model service was busy."
    : "The model returned an answer the checks could not use.";
}

export function codeText(text) {
  const words = CODE_TEXT.reduce((out, [pattern, to]) => out.replace(pattern, to), String(text || ""));
  return words.replace(/\bC(\d+)\b/g, (id, n) => (clientIds.has(id) ? `Q${n}` : id));
}
