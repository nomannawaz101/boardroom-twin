// The proposal the user sends to the client, built as plain data from the run object. No DOM
// access, so it is tested in Node on recorded runs. The Report page stays the internal record;
// this document leaves out everything internal (ids, tags, reviewers, scores, verdicts,
// objections, decisions, gaps, agents, models, run cost and timing, pre-send checks).

import { FIRM_NAME } from "./labels.js";

export const FIRM = FIRM_NAME;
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
// Our simulated board is internal: "... with the client board" is left out of the client view.
const OUR_BOARD = /\s+(?:with|for|to|by|from) the client board\b/gi;
// "Model" means a pricing basis in these statements; the client reads "basis".
const MODEL_WORDS = /\b(commercial|pricing|billing|engagement|delivery|time and materials|fixed-price) model\b/gi;
const HOLIDAYS_NOT_CHECKED = /^the dates count weekdays only; public holidays are not checked yet\.?$/i;
const HOLIDAYS_NOTE = "Dates count weekdays only; public holidays are not included.";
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
  let out = String(text || "").replace(CONFIRM_PREFIX, "").replace(TAG_WORDS, "").replace(ID_GROUP, "").replace(OUR_BOARD, "");
  out = out.replace(MODEL_WORDS, (_, kind) => `${kind} basis`);
  if (!fromBrief) {
    const said = String(brief || "").toLowerCase();
    out = out.replace(/\b(?:(first|second|third|fourth|next|later|future|final|initial|pilot) )?(P|p)hase(s?)\b/gi, (whole, before, p, s) => {
      if (before && said.includes(whole.toLowerCase())) return whole;
      return `${before ? `${before} ` : ""}${p === "P" ? "Stage" : "stage"}${s}`;
    });
    // A numbered stage is a name: "stage 3" is always "Stage 3", "stages 1 to 3" "Stages 1 to 3".
    out = out.replace(/\bstage(s?)(\s+\d)/g, "Stage$1$2");
  }
  return sameDateStyle(out.replace(/\s{2,}/g, " ").trim());
}

// One date style in the client view: "Mon 7 Dec 2026". Dates written "Mon Dec 7, 2026" or
// "December 7, 2026" in a statement take that style too.
const MONTH_NAMES = "Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?";
const US_DATE = new RegExp(`\\b(?:(Mon|Tue|Wed|Thu|Fri|Sat|Sun),?\\s+)?(${MONTH_NAMES})\\s+(\\d{1,2}),?\\s+(\\d{4})\\b`, "g");

export function sameDateStyle(text) {
  return text.replace(US_DATE, (whole, day, month, date, year) => {
    const parsed = new Date(`${month} ${date}, ${year} UTC`);
    if (Number.isNaN(parsed.getTime())) return whole;
    return shortDate(parsed);
  });
}

const fromBrief = (claim) => claim.origin === "brief" || Boolean(claim.quote);
const isToConfirm = (claim) => claim.origin === "assumption";
const isHolidaysNotChecked = (claim) => HOLIDAYS_NOT_CHECKED.test(clientText(claim.text));
const isNote = (claim) => claim.origin === "calculated" && (HOLIDAY_LINE.test(claim.text) || REFERENCE_LINE.test(claim.text));

function words(text) {
  return new Set((text.toLowerCase().match(/[a-z0-9]+/g) || []).filter((w) => !STOP_WORDS.has(w)));
}

// Content words compared on their first 5 letters, so "cache" and "cached" are one word.
const PREFIX = 5;
export function wordKeys(text) {
  return new Set([...words(text)].map((w) => w.slice(0, PREFIX)));
}

// Near-identical items: 0.6 or more of the smaller item's words are in the other one.
export function nearSame(a, b) {
  const x = wordKeys(a);
  const y = wordKeys(b);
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

// --- Items to confirm: only what the client can answer or provide (rules a to g) ---

export const MAX_ITEMS = 8;
export const NO_ITEMS = "No open items at this time.";

// The report words a reviewer's request as a question: "Can you confirm that <Request>?",
// "Can you state ...?". Read the request inside, so rule a judges what is really asked.
// "Can you confirm that <client> confirms X" is left whole for rule c.
const IMPERATIVE = /^(?:have|clarify|agree|require|switch|acknowledge|reschedule|state|set|add|provide|explain|define|include|restate|specify|describe|document|show|confirm|make|offer|commit|deliver|replace|limit|reduce|change|use|list)\b/i;
// Actions only the client can take: "Can you confirm that Secure board approval?" is asked as
// "Can you secure board approval?" (the report's own rule). Other instructions are ours.
const CLIENT_ACTIONS = /^(?:secure|obtain|approve|share|name|give|send|decide|choose|sign|allocate|nominate|appoint|assign|schedule|book|review|check|prepare|supply|arrange|identify|confirm)\b/i;
export function unwrapAsk(text) {
  const t = text.trim();
  const that = /^can you confirm that\s+(.+?)\??$/i.exec(t);
  if (that && /^[A-Z]/.test(that[1]) && CLIENT_ACTIONS.test(that[1])) {
    const [verb, ...rest] = that[1].split(" ");
    return `Can you ${verb.toLowerCase()} ${rest.join(" ")}?`;
  }
  if (that) return IMPERATIVE.test(that[1]) && /^[A-Z]/.test(that[1]) ? sentence(that[1]) : t;
  const plain = /^can you confirm\s+(.+?)\??$/i.exec(t);
  if (plain) return sentence(`Please confirm ${plain[1]}`);
  const other = /^can you\s+(\w+)\s+(.+?)\??$/i.exec(t);
  if (other && IMPERATIVE.test(other[1])) return sentence(`${other[1][0].toUpperCase()}${other[1].slice(1)} ${other[2]}`);
  return t;
}

// a. A report line is kept only when it is a real question to the client.
const QUESTION_START = /^(?:confirm|which|what|when|who|how many|please confirm|can you confirm)\b/i;
const INSTRUCTION_START = /^(?:state|set|acknowledge|reschedule|add|provide|explain|define|have|clarify|agree|require|switch|include|restate|specify|describe|document|show|make|offer|commit|deliver|replace|limit|reduce|change|use|list)\b/i;
const COMPLAINT_START = /^(?:the proposal|there is|there are|no |the time and materials)/i;
const COMPLAINT_WORDS = /\b(?:fails to|is absent|are absent|is missing)\b/i;
export function isClientQuestion(text) {
  const t = text.trim();
  if (INSTRUCTION_START.test(t) || COMPLAINT_START.test(t) || COMPLAINT_WORDS.test(t)) return false;
  return t.endsWith("?") || QUESTION_START.test(t);
}

// b. Our own action ("the firm could offer", "we will") is not something the client confirms.
const WE_ACT = new RegExp(
  `^(?:${FIRM}|we|our)\\b|\\b(?:${FIRM}|we)\\s+(?:could|can|will|would|shall|should|may|restates?|lists?|offers?|provides?|agrees?|commits?|delivers?|states?)\\b|\\bour (?:team|engineers|staff|people)\\b`,
  "i");
export function weAct(text) {
  return WE_ACT.test(text.trim());
}

// c. "Can you confirm that <client> confirms X, and <the firm> ..." becomes "Please confirm X."
const ASK_ABOUT_CLIENT = /^can you confirm that\s+[\w&.' -]+?\s+(?:confirms?|states?|provides?|agrees?|decides?)\s+(.+)$/i;
const OUR_TAIL = new RegExp(`,?\\s+(?:and ${FIRM}\\b|or the plan states\\b).*$`, "i");
export function tidyAsk(text) {
  let t = text.trim();
  const asked = ASK_ABOUT_CLIENT.exec(t);
  if (asked) t = `Please confirm ${asked[1]}`;
  else t = t.replace(/^can you confirm that\s+/i, "Please confirm that ");
  t = t.replace(OUR_TAIL, "").replace(/[\s,;:]+$/, "");
  if (asked) t = t.replace(/\?$/, "");
  return sentence(t);
}

// d. Word stems, the same light rule as the server's statement checks (domain/claims.py
// `stem`): one ending off (ion, ing, ed, es, ly, s), then a final "e".
const STEM_ENDINGS = ["ion", "ing", "ed", "es", "ly", "s"];
export function stem(word) {
  let w = word;
  for (const ending of STEM_ENDINGS) {
    if (w.length > ending.length + 2 && w.endsWith(ending)) {
      w = w.slice(0, -ending.length);
      break;
    }
  }
  return w.length > 3 && w.endsWith("e") ? w.slice(0, -1) : w;
}
const contentStems = (text) => new Set([...words(text)].filter((w) => w.length >= 3).map(stem));
const ASKS = /^(?:please confirm\s*:?\s*)?(?:which|what|when|who|how)\b|\?$/i;
// A statement whose content words are mostly the brief's own is a fact the client already
// told us. A question ("which data rules apply") asks for something new, so it is never one.
export function restatesBrief(text, run) {
  if (ASKS.test(text.trim())) return false;
  const own = contentStems(text.replace(/^please confirm\s*:?\s*/i, ""));
  if (!own.size) return false;
  const requirements = ((run.case_file && run.case_file.requirements) || []).flatMap((r) => [r.text, r.quote]);
  const told = contentStems([run.brief || "", ...requirements].join(" "));
  let shared = 0;
  for (const w of own) if (told.has(w)) shared += 1;
  return shared / own.size >= OVERLAP;
}

// e. A TO CONFIRM statement is the client's to answer only when it is about something they
// supply or decide. Our own promises and practices stay in their sections as statements.
const CLIENT_TOPICS = /\b(?:budgets?|dates?|deadlines?|period|timeline|peak|contacts?|named|owners?|interfaces?|api|access to|provide|provision|data rules?|regulations?|retention|polic(?:y|ies)|approv\w*|sign[- ]?off|volumes?|limits?|maximum)\b/i;
const OUR_PRACTICES = /\b(?:encrypt\w*|change requests?|change control|scope changes?|role-based|least-privilege|acceptance (?:criteria|milestones?|terms)|payment (?:terms|milestones?)|support hours|on-call|holidays?|cap|capped|ceiling|not-to-exceed|fixed[- ]price|commercial basis|pricing basis|time and materials)\b/i;
export function clientOwned(text) {
  return CLIENT_TOPICS.test(text) && !OUR_PRACTICES.test(text);
}

// g. At most MAX_ITEMS: budget, dates, interfaces and data rules first, then the rest, each
// group in its original order.
const FIRST_TOPICS = /\b(?:budgets?|dates?|deadlines?|period|interfaces?|api|data rules?)\b/i;
export function capItems(items, max = MAX_ITEMS) {
  const first = items.filter((i) => FIRST_TOPICS.test(i));
  const rest = items.filter((i) => !FIRST_TOPICS.test(i));
  const kept = new Set([...first, ...rest].slice(0, max));
  return items.filter((i) => kept.has(i));
}

// One sentence a client can answer: "Please confirm ..." or the question as asked.
function asItem(text) {
  const t = text.trim();
  if (/^please confirm\b/i.test(t)) return sentence(t);
  if (/^confirm\b/i.test(t)) return sentence(`Please confirm${t.slice("confirm".length)}`);
  if (/^(?:which|what|when|who|how many)\b/i.test(t)) return /[.?!]$/.test(t) ? t.replace(/\.$/, "?") : `${t}?`;
  return sentence(t);
}

// f2. An item whose content words are 80 percent or more in the other kept items together
// adds nothing: it is dropped. In order; the first item is never dropped, nor every item.
export const COVERED = 0.8;
export function dropCovered(items) {
  const kept = [...items];
  for (let i = 1; i < kept.length && kept.length > 1; ) {
    const own = wordKeys(kept[i]);
    const others = new Set(kept.filter((_, j) => j !== i).flatMap((k) => [...wordKeys(k)]));
    let covered = 0;
    for (const w of own) if (others.has(w)) covered += 1;
    if (own.size && covered / own.size >= COVERED) kept.splice(i, 1);
    else i += 1;
  }
  return kept;
}

// Internal wording: how the app set a field or a flag is never a statement for the client.
const INTERNAL = /\bflags?\b|\b(?:field|value|setting)s? (?:is|are|was|were) set\b|\bset to (?:true|false|yes|no|null)\b/i;
export function internalWording(text) {
  return INTERNAL.test(text);
}

// The list, with which TO CONFIRM statements it took (the others stay in their sections).
function confirmList(run) {
  const candidates = [];
  for (const c of run.claims || []) {
    if (!isToConfirm(c) || isHolidaysNotChecked(c)) continue;
    const text = clientText(c.text, fromBrief(c), run.brief);
    if (!text || internalWording(text)) continue;
    // b, d and e decide whether this statement is the client's to answer.
    if (weAct(text) || restatesBrief(text, run) || !clientOwned(text)) continue;
    candidates.push({ text: `Please confirm: ${sentence(text)}`, claim: c });
  }
  for (const line of (run.report && run.report.confirm_with_client) || []) {
    const raw = unwrapAsk(clientText(line));
    if (!raw || internalWording(raw) || !isClientQuestion(raw)) continue; // a
    const text = asItem(tidyAsk(raw)); // c (before b, so only our part of the line goes)
    // b, d, and our own practices (rule e's list): never the client's to answer.
    if (weAct(text) || restatesBrief(text, run) || OUR_PRACTICES.test(text)) continue;
    candidates.push({ text, claim: null });
  }
  const kept = [];
  for (const cand of candidates) if (!kept.some((k) => nearSame(k.text, cand.text))) kept.push(cand); // f
  const items = capItems(dropCovered(kept.map((k) => k.text))); // f2, then g
  return { items, taken: new Set(candidates.filter((c) => c.claim).map((c) => c.claim)) };
}

export function itemsToConfirm(run) {
  return confirmList(run).items;
}

// A statement as a bullet. A TO CONFIRM line kept as a statement ("Confirm with the client: x")
// reads "X".
export function bulletText(claim, run) {
  const text = clientText(claim.text, fromBrief(claim), run.brief);
  return isToConfirm(claim) && text ? text[0].toUpperCase() + text.slice(1) : text;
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

// Every date in the client view: "Mon 7 Dec 2026" (the document's own date included).
export function longDate(value) {
  return shortDate(value);
}

export function shortDate(value) {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })
      .formatToParts(asDate(value))
      .map((p) => [p.type, p.value]),
  );
  return `${parts.weekday.slice(0, 3)} ${parts.day} ${parts.month.slice(0, 3)} ${parts.year}`;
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
  const { items, taken } = confirmList(run);
  // A TO CONFIRM statement the list did not take is shown as a normal statement, untagged.
  const shown = (c) => !isNote(c) && !inTable(c) && !taken.has(c) && !(isToConfirm(c) && isHolidaysNotChecked(c));
  const sections = CLIENT_SECTIONS.map(([id, heading]) => {
    // A TO CONFIRM line kept as a statement is left out when it repeats one already shown.
    const bullets = [];
    for (const c of claims.filter((x) => x.section === id && shown(x))) {
      const text = bulletText(c, run);
      if (!text || internalWording(text)) continue; // internal wording is never shown
      if (!(isToConfirm(c) && bullets.some((b) => nearSame(b, text)))) bullets.push(text);
    }
    const section = { id, heading, bullets, table: tables[id] || null, notes: notes[id] ? dedupe(notes[id]) : [] };
    if (id === "assumptions") {
      section.items = items;
      section.noItems = items.length ? "" : NO_ITEMS;
    }
    const empty = !bullets.length && !section.table && !section.notes.length && !(section.items || []).length && !section.noItems;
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
    if (s.noItems) parts.push(s.noItems);
    if (s.table) parts.push(...s.table.columns, ...s.table.rows.flat(), ...s.table.total);
  }
  return parts.join("\n");
}
