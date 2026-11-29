// The proposal the user sends to the client, built as plain data from the run object. No DOM
// access, so it is tested in Node on recorded runs. The Report page stays the internal record;
// this document leaves out everything internal (ids, tags, reviewers, scores, verdicts,
// objections, decisions, gaps, agents, models, run cost and timing, pre-send checks).

export const FIRM = "Lumen Works";
export const STATUS = "Draft for discussion";
export const EMPTY_SECTION = "We will agree this with you.";

// The nine sections, in order, with headings written for the client.
export const CLIENT_SECTIONS = [
  ["executive_summary", "Executive summary"],
  ["client_situation", "Our understanding of your situation"],
  ["proposed_solution", "Proposed solution"],
  ["scope", "Scope: in and out"],
  ["timeline", "Timeline and milestones"],
  ["team_cost", "Team and cost"],
  ["risks", "Risks and how we handle them"],
  ["assumptions", "Assumptions and items to confirm"],
  ["next_steps", "Next steps"],
];

const CONFIRM_PREFIX = /^\s*confirm with the client\s*:\s*/i;
const TAG_WORDS = /\b(?:TO CONFIRM|FROM BRIEF|CALCULATED|OUR COMMITMENT)\b\s*:?\s*/g;
const ID_GROUP = /\s*\((?:\s*[SCROQ]\d+\s*,?)+\)/g;
// "Model" means a pricing basis in these statements; the client reads "basis".
const MODEL_WORDS = /\b(commercial|pricing|billing|engagement|delivery|time and materials|fixed-price) model\b/gi;
const HOLIDAYS_NOT_CHECKED = /^the dates count weekdays only; public holidays are not checked yet\.?$/i;
const HOLIDAYS_NOTE = "Dates count weekdays only; public holidays are not checked yet.";
const HOLIDAY_LINE = /^Dates skip weekends\b/;
const REFERENCE_LINE = /^For reference:/;
const OVERLAP = 0.6;
const STOP_WORDS = new Set([
  "a", "an", "and", "are", "as", "at", "be", "by", "can", "client", "confirm", "do", "does", "for",
  "from", "has", "have", "how", "if", "in", "is", "it", "its", "of", "on", "or", "our", "please",
  "that", "the", "their", "them", "there", "these", "they", "this", "those", "to", "we", "what", "when",
  "which", "who", "will", "with", "you", "your", "any", "all",
]);

// Statement text as the client reads it. Delivery stages are "Stage", never "Phase", except in
// text taken from the brief, which stays as written: a whole statement from the brief, or a
// phrase such as "a second phase" that the brief itself uses.
export function clientText(text, fromBrief = false, brief = "") {
  let out = String(text || "").replace(CONFIRM_PREFIX, "").replace(TAG_WORDS, "").replace(ID_GROUP, "");
  out = out.replace(MODEL_WORDS, (_, kind) => `${kind} basis`);
  if (!fromBrief) {
    const said = String(brief || "").toLowerCase();
    out = out.replace(/\b(?:(first|second|third|fourth|next|later|future|final|initial|pilot) )?(P|p)hase(s?)\b/gi, (whole, before, p, s) => {
      if (before && said.includes(whole.toLowerCase())) return whole;
      return `${before ? `${before} ` : ""}${p === "P" ? "Stage" : "stage"}${s}`;
    });
  }
  return out.replace(/\s{2,}/g, " ").trim();
}

const fromBrief = (claim) => claim.origin === "brief" || Boolean(claim.quote);
const isToConfirm = (claim) => claim.origin === "assumption";
const isHolidaysNotChecked = (claim) => HOLIDAYS_NOT_CHECKED.test(clientText(claim.text));
const isNote = (claim) => claim.origin === "calculated" && (HOLIDAY_LINE.test(claim.text) || REFERENCE_LINE.test(claim.text));

function words(text) {
  return new Set((text.toLowerCase().match(/[a-z0-9]+/g) || []).filter((w) => !STOP_WORDS.has(w)));
}

// Near-identical items: 0.6 or more of the smaller item's words are in the other one.
export function nearSame(a, b) {
  const x = words(a);
  const y = words(b);
  const smaller = Math.min(x.size, y.size);
  if (!smaller) return a.trim().toLowerCase() === b.trim().toLowerCase();
  let shared = 0;
  for (const w of x) if (y.has(w)) shared += 1;
  return shared / smaller >= OVERLAP;
}

export function dedupe(items) {
  const kept = [];
  for (const item of items) if (!kept.some((k) => nearSame(k, item))) kept.push(item);
  return kept;
}

function sentence(text) {
  const t = text.trim();
  return /[.?!]$/.test(t) ? t : `${t}.`;
}

// (a) every TO CONFIRM statement as "Please confirm: ...", then (b) the report's questions
// for the client; near-identical items are listed once.
export function itemsToConfirm(run) {
  const fromStatements = (run.claims || [])
    .filter((c) => isToConfirm(c) && !isHolidaysNotChecked(c))
    .map((c) => clientText(c.text, fromBrief(c), run.brief))
    .filter(Boolean)
    .map((t) => `Please confirm: ${sentence(t)}`);
  const questions = ((run.report && run.report.confirm_with_client) || [])
    .map((q) => clientText(q))
    .filter(Boolean)
    .map(sentence);
  return dedupe([...fromStatements, ...questions]);
}

export function money(amount, currency = "USD") {
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency", currency, minimumFractionDigits: 0, maximumFractionDigits: 2,
    }).format(amount);
  } catch {
    return `${amount} ${currency}`;
  }
}

function asDate(value) {
  if (value instanceof Date) return value;
  const [y, m, d] = String(value).slice(0, 10).split("-").map(Number);
  return new Date(Date.UTC(y, (m || 1) - 1, d || 1));
}

export function longDate(value) {
  return new Intl.DateTimeFormat("en-US", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).format(asDate(value));
}

function shortDate(value) {
  return new Intl.DateTimeFormat("en-US", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })
    .format(asDate(value)).replace(",", "");
}

const number = (n) => (Number.isInteger(n) ? String(n) : String(Number(n.toFixed(2))));

export function costTable(estimate) {
  if (!estimate || !(estimate.phases || []).length) return null;
  const currency = estimate.currency || "USD";
  return {
    columns: ["Stage", "Engineers", "Days", "Cost"],
    numeric: [false, true, true, true],
    rows: estimate.phases.map((p) => [`Stage ${p.no}`, String(p.engineers), number(p.days), money(p.cost, currency)]),
    total: ["Total", "", `${number(estimate.engineer_days)} engineer-days`, money(estimate.total, currency)],
  };
}

export function timelineTable(schedule) {
  if (!schedule || !(schedule.phases || []).length) return null;
  return {
    columns: ["Stage", "Dates", "Working days"],
    numeric: [false, false, true],
    rows: schedule.phases.map((p) => [`Stage ${p.no}`, `${shortDate(p.start)} to ${shortDate(p.end)}`, String(p.working_days)]),
    total: ["Go-live", shortDate(schedule.go_live), ""],
  };
}

export function buildClientProposal(run, today) {
  const claims = run.claims || [];
  const client = (run.case_file && run.case_file.client) || "the client";
  const tables = { team_cost: costTable(run.estimate), timeline: timelineTable(run.schedule) };
  const notes = { team_cost: [], timeline: [] };
  for (const c of claims) {
    if (isNote(c)) notes[REFERENCE_LINE.test(c.text) ? "team_cost" : "timeline"].push(clientText(c.text));
    else if (isToConfirm(c) && isHolidaysNotChecked(c)) notes.timeline.push(HOLIDAYS_NOTE);
  }
  // The table stands in for the locked calculated lines of its own section.
  const inTable = (c) => c.origin === "calculated" && c.locked && Boolean(tables[c.section]);
  const items = itemsToConfirm(run);
  const sections = CLIENT_SECTIONS.map(([id, heading]) => {
    const bullets = claims
      .filter((c) => c.section === id && !isToConfirm(c) && !isNote(c) && !inTable(c))
      .map((c) => clientText(c.text, fromBrief(c), run.brief))
      .filter(Boolean);
    const section = { id, heading, bullets, table: tables[id] || null, notes: notes[id] ? dedupe(notes[id]) : [] };
    if (id === "assumptions") section.items = items;
    const empty = !bullets.length && !section.table && !section.notes.length && !(section.items || []).length;
    if (empty) section.bullets = [EMPTY_SECTION];
    return section;
  });
  return {
    firm: FIRM,
    status: STATUS,
    title: `Proposal for ${client}`,
    client,
    date: longDate(today),
    sections,
    costTable: tables.team_cost,
    timelineTable: tables.timeline,
    itemsToConfirm: items,
  };
}

// Every text of the document, for checks: what the client would read.
export function documentText(doc) {
  const parts = [doc.firm, doc.status, doc.title, doc.date];
  for (const s of doc.sections) {
    parts.push(s.heading, ...s.bullets, ...s.notes, ...(s.items || []));
    if (s.table) parts.push(...s.table.columns, ...s.table.rows.flat(), ...s.table.total);
  }
  return parts.join("\n");
}
