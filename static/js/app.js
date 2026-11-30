import { callApi, callStage, getJson, setPasscode, startReplay, stopReplay } from "./api.js";
import {
  analystCard, architectCard, boardPlan, scoreboard, ranTogether, togetherMarker, verdictSoFar, boardStats, deliveryCard, draftSummary, gateCard, h,
  failurePanel, flightButton, managerCard, message, objectionsLog, riskCard, proposal, retryCard, scoreCard, setFlightCheck, stats, workingCard,
} from "./render.js";
import {
  bidRoundCard, changesSince, decisionMemo, finalProposal, gatesByRound, keyNumbers, loopChips,
  briefChecks, loopStats, meetingPrep, requirementsTable, setTableOpen, objectionsTable, scoreMoves, whatNext, prototypeCard, scoresByRound, verdictBanner, whyStopped,
} from "./render-loop.js";
import { BUSY_RETRYING, MODES, PAGE_TEXT, ROLES, SAMPLE_RUNS, UPLOAD, WORDS, reviewerCount, setClientIds, stepName, tabTitle } from "./labels.js";
import { boardTakeaway, loopTakeaway, reportTakeaway, requirementsLine, teamTakeaway } from "./takeaways.js";
import {
  idleRail, railChip, readActivity, runSummary, setRecorded, stageRail, stageState, writeActivity,
} from "./render-shell.js";
import {
  BRIEF_MAX_CHARS, addBoard, addDraft, addRetriedSeat, addRevision, hasBoard, hasDraft, hasReport,
  keepSealed, loopStopped, run, runRecord, setReport, startRun, stateForServer,
} from "./state.js";
import { inFlight, setFlightButtons } from "./flight.js";
import { buildClientProposal } from "./clientProposal.js";
import { afterUpload, readBrief } from "./upload.js";
import { countryConflict, factsLine, startState } from "./start-form.js";
import { READ_DELAY_MS, fillsFrom, readBriefFacts, readLine } from "./read-brief.js";
import { clientDocument } from "./render-client.js";
import { sampleRunCards, sampleUrl, usableSamples } from "./sample-runs.js";

// Errors the user fixes on the brief screen (the brief or the passcode), so they show there.
const INPUT_ERRORS = new Set(["input_blocked", "too_long", "not_a_brief", "bad_passcode"]);
const MODE_LABELS = { auto: "Full", full: "Full", lite: "Lite", sample: "Sample" };
// Filled from /api/health: the badges of the configured models, never assumed.
const configured = { main: "", fast: "" };

function modeNote(label) {
  if (label === "Sample") return "Recorded run";
  if (!configured.main) return "";
  if (label === "Lite" || configured.main === configured.fast) return `${configured.fast} only`;
  return `${configured.main} and ${configured.fast}`;
}

const $ = (id) => document.getElementById(id);
const els = {
  nav: $("stage-nav"),
  client: $("client"), country: $("country"), brief: $("brief"), counter: $("brief-counter"),
  confirmed: $("confirmed"), start: $("start-live"), startMessage: $("start-message"),
  watch: $("watch-sample"), watch2: $("watch-sample-2"), recordedBanner: $("recorded-banner"),
  busyNote: $("busy-note"), sampleRuns: $("sample-runs"), sampleRunsList: $("sample-runs-list"),
  file: $("file"), uploadBox: $("upload-box"), uploadFile: $("upload-file"), uploadName: $("upload-name"),
  uploadRemove: $("upload-remove"), uploadMessage: $("upload-message"),
  passcode: $("passcode"), passField: document.querySelector(".pass-field"),
  samples: $("sample-row"), modeChip: $("mode-chip"), clientChip: $("client-chip"),
  toggle: $("activity-toggle"), railDetails: $("rail-details"), railBody: $("rail-body"), railChip: $("rail-chip"),
  relay: $("relay"), summary: $("draft-summary"), proposal: $("proposal"), proposalDetails: $("proposal-details"),
  stats: $("team-stats"), notices: $("team-notices"), title: $("team-title"),
  boardTitle: $("board-title"), boardIntro: $("board-intro"), boardStats: $("board-stats"),
  boardPlan: $("board-plan"), boardStatus: $("board-status"),
  scoreBlock: $("score-block"), scoreCards: $("score-cards"),
  gateBlock: $("gate-block"), gateCards: $("gate-cards"), objections: $("objections"),
  boardVerdict: $("board-verdict"), boardNext: $("board-next"), scoreboard: $("board-scoreboard"),
  loopTitle: $("loop-title"), loopStats: $("loop-stats"), loopChips: $("loop-chips"),
  loopRounds: $("loop-rounds"), scoresByRound: $("scores-by-round"), whyStopped: $("why-stopped"),
  loopNext: $("loop-next"), loopObjections: $("loop-objections"),
  reportStatus: $("report-status"), reportBody: $("report-body"), verdictBanner: $("verdict-banner"),
  keyNumbers: $("key-numbers"), reportChanges: $("report-changes"), reportProposal: $("report-proposal"),
  reportMemo: $("report-memo"), reportPrep: $("report-prep"), reportNext: $("report-next"), reportMoves: $("report-moves"), reportPrototype: $("report-prototype"),
  newBrief: $("new-brief"),
  clientView: $("client-view"), clientPaper: $("client-paper"),
  briefCheck: $("brief-check"), confirmCheck: $("confirm-check"), startReady: $("start-ready"),
  briefFacts: $("brief-facts"), readLine: $("read-line"),
};
// Each stage's takeaway line: shown when there is something to say, hidden otherwise.
function setTakeaway(id, text) {
  const node = $(id);
  node.textContent = text || "";
  node.hidden = !text;
}

const VIEWS = {
  1: $("view-brief"), 2: $("view-team"), 3: $("view-board"), 4: $("view-revisions"), 5: $("view-report"),
};
// Steps made before the loop started, so the loop's own calls can be counted.
let loopStart = 0;
let currentStage = 1;
let starting = false;
let sampleReady = false; // the recorded sample run can be watched (from /api/health) // a run started from the brief is still working through its stages
// The Brief screen's "This run" facts: placeholders until /api/health answers.
const facts = { agents: "A proposal team, a board of 3 to 5 reviewers and a Revision Editor", mode: null };
let railParts = [];
const NARROW = "(max-width: 1100px)";

// --- Views and stage bar ---

function stageOpen(n) {
  const open = { 1: true, 2: Boolean(run.data), 3: hasDraft(), 4: hasBoard(), 5: hasBoard() && loopStopped() };
  return Boolean(open[n]);
}

function stageDone(n) {
  const done = { 1: Boolean(run.data), 2: hasDraft(), 3: hasBoard(), 4: loopStopped(), 5: hasReport() };
  return Boolean(done[n]);
}

function clientLine(stage) {
  if (!run.data) return "";
  const where = { 1: "", 2: "draft 1", 3: "board round 1", 4: "revisions", 5: "final report" }[stage];
  return where ? `${run.data.case_file.client} · ${where}` : run.data.case_file.client;
}

// Keep the labels file's client-item ids in step with the run's tracker.
function syncLabels() {
  setClientIds(run.data ? run.data.tracker : []);
}

// Smooth scrolling only for people who have not asked for less motion.
function scrollBehavior() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
}

// After a stage change, focus goes to the new stage's heading, so keyboard and screen reader
// users start at the top of what changed.
function focusHeading(stage) {
  const heading = VIEWS[stage] && VIEWS[stage].querySelector("h1");
  if (!heading) return;
  heading.setAttribute("tabindex", "-1");
  heading.focus({ preventScroll: true });
}

function showView(stage) {
  closeClientView();
  syncLabels();
  const changed = stage !== currentStage;
  currentStage = stage;
  document.title = tabTitle(stage);
  for (const [n, view] of Object.entries(VIEWS)) view.hidden = Number(n) !== stage;
  for (const step of els.nav.querySelectorAll(".step")) {
    const n = Number(step.dataset.stage);
    step.disabled = !stageOpen(n);
    step.classList.toggle("done", stageDone(n));
    if (n === stage) step.setAttribute("aria-current", "step");
    else step.removeAttribute("aria-current");
    step.querySelector(".step-state").textContent = stageState(n, stage, stageDone(n));
  }
  els.clientChip.textContent = clientLine(stage);
  els.clientChip.hidden = !run.data;
  renderRail();
  window.scrollTo({ top: 0 });
  if (changed) focusHeading(stage);
}

// --- Agent activity rail ---

// From /api/health: the agents a run uses today and the code calculations, never planned ones.
const PUBLIC_TOOL_WORDS = { public_holidays: "public holidays", currency_rate: "currency rates" };
function agentsText(health) {
  const active = health.active_agents || 0;
  const agents = active ? `${active} agents and a board of 3 to 5 reviewers` : "A board of 3 to 5 reviewers";
  const code = `${health.tools} code ${health.tools === 1 ? "calculation" : "calculations"}`;
  const publicTools = (health.public_tools || []).map((name) => PUBLIC_TOOL_WORDS[name] || name);
  const tools = publicTools.length ? `${code} and ${publicTools.length} public ${publicTools.length === 1 ? "tool" : "tools"} (${publicTools.join(", ")})` : code;
  return `${agents}, with ${tools}`;
}

function factRows() {
  const mode = facts.mode || "Full";
  return [
    ["Agents", facts.agents],
    ["Board", "3 to 5 reviewers, chosen from your brief"],
    ["Time", "About 2 to 3 minutes for a full run"],
    ["Cost", "≈ $0.16 per run (estimate)"],
    ["Mode", h("span", {}, h("span", { class: "pill-ok" }, MODES[mode] || mode), modeNote(mode))],
  ];
}

function railSteps(stage) {
  const plan = run.data ? run.data.board_plan : null;
  const steps = (run.data ? run.data.steps : []).map((s) => ({ ...s, label: stepName(s, plan) }));
  if (stage === 2) return steps.filter((s) => s.stage <= 2);
  if (stage === 3) return steps.filter((s) => s.stage === 3);
  if (stage === 4) {
    // Name each Bid Manager call by its round; the seats after it are that round's vote.
    let round = 0;
    return steps.slice(loopStart).map((s) => {
      if (s.agent !== "bid_manager") return { ...s, label: round ? `${s.label}, vote ${round + 1}` : s.label };
      round += 1;
      return { ...s, label: `${s.label}, round ${round}` };
    });
  }
  return steps;
}

// Redrawn on every view change and around every request; `running` names the work in progress.
function renderRail(running = null) {
  if (railParts.stop) railParts.stop();
  const stage = currentStage;
  const steps = railSteps(stage);
  if (stage === 1 || !run.data) railParts = idleRail(factRows());
  else if (stage === 5 && hasReport() && !running) railParts = runSummary(steps);
  else {
    // The Brief check follows the draft (stage 2) and each revision (stage 4).
    const checks = (stage === 2 || stage === 4) && !running && run.data ? run.data.brief_checks : null;
    railParts = stageRail(stage === 5 ? [] : steps, { parallel: stage === 3, running, checks });
  }
  els.railBody.replaceChildren(...railParts);
  els.railChip.textContent = railChip(stage === 1 ? [] : steps, running);
}

function storage() {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function setActivity(on) {
  document.body.classList.toggle("rail-off", !on);
  els.toggle.textContent = `Agent activity: ${on ? "On" : "Off"}`;
  els.toggle.setAttribute("aria-expanded", String(on));
}

function fitRail() {
  els.railDetails.open = !window.matchMedia(NARROW).matches;
}

function setMode(mode) {
  const label = MODE_LABELS[mode] || "Full";
  els.modeChip.hidden = false;
  els.modeChip.textContent = MODES[label] || label;
  els.modeChip.className = `mode-chip ${label.toLowerCase()}`;
  facts.mode = label;
  renderRail();
}

// --- Brief form ---

// The required fields, checked as the user types, ticks or uploads. Start stays disabled (with
// aria-disabled, so it can still be focused and its reason read) until both are valid.
let startReady = false;

function showFieldMessage(node, text) {
  node.textContent = text || "";
  node.hidden = !text;
}

function refreshStart() {
  const state = startState({ brief: els.brief.value, confirmed: els.confirmed.checked });
  showFieldMessage(els.briefCheck, state.briefMessage);
  // The box's own message once there is a brief to start with, so an empty page is quiet.
  showFieldMessage(els.confirmCheck, els.brief.value.trim() ? state.confirmMessage : "");
  els.startReady.textContent = state.line;
  els.startReady.classList.toggle("ok", state.ready);
  startReady = state.ready;
  els.start.setAttribute("aria-disabled", String(!state.ready));
}

// "Read from your brief": code reads the client and country while the user types (after a short
// pause) or uploads, and shows them under the box. No model call.
let readTimer = null;
let readSeq = 0;
let lastRead = null;

function scheduleRead(now = false) {
  clearTimeout(readTimer);
  readTimer = setTimeout(readNow, now ? 0 : READ_DELAY_MS);
}

async function readNow() {
  const brief = els.brief.value;
  const seq = ++readSeq;
  if (!brief.trim()) {
    lastRead = null;
    showReadLine();
    return;
  }
  const found = await readBriefFacts(brief);
  if (seq !== readSeq) return; // a newer read is on its way
  lastRead = found;
  const fills = fillsFrom(found,
    { value: els.client.value, auto: Boolean(els.client.dataset.auto) },
    { value: els.country.value, auto: Boolean(els.country.dataset.auto) });
  if (fills.client) fillAuto(els.client, fills.client);
  if (fills.country) fillAuto(els.country, fills.country);
  showReadLine();
}

function showReadLine() {
  const line = readLine(lastRead, { country: els.country.value, auto: Boolean(els.country.dataset.auto) });
  els.readLine.textContent = line.text;
  els.readLine.hidden = !line.text;
  els.readLine.classList.toggle("conflict", line.conflict);
}

function updateCounter() {
  const length = els.brief.value.length;
  els.counter.textContent = `${length.toLocaleString("en-US")} / ${BRIEF_MAX_CHARS.toLocaleString("en-US")} characters`;
  els.counter.classList.toggle("over", length > BRIEF_MAX_CHARS);
  refreshStart();
}

let pickedSample = null; // the sample whose text is in the brief box, while it still matches

function unpickSample() {
  pickedSample = null;
  for (const b of els.samples.querySelectorAll(".sample")) b.setAttribute("aria-pressed", "false");
  clearAutoFilled(); // a sample's client and country leave with it; the user's own stay
}

// Client and Country filled by a sample or an upload carry data-auto; a value the user typed or
// chose does not, and is never cleared for them.
function fillAuto(field, value) {
  field.value = value;
  field.dataset.auto = "1";
}

function clearAutoFilled() {
  for (const field of [els.client, els.country]) {
    if (field.dataset.auto) {
      field.value = "";
      delete field.dataset.auto;
    }
  }
}

// --- Brief upload: the file's text goes into the box; Start then checks it like pasted text ---

let uploading = false;
let uploadedText = null; // the text the last upload put in the box

function showUploadMessage(kind, text) {
  els.uploadMessage.textContent = text || "";
  els.uploadMessage.className = `upload-message${kind ? ` msg ${kind}` : ""}`;
  els.uploadMessage.hidden = !text;
}

async function uploadBrief() {
  const file = els.file.files && els.file.files[0];
  if (!file) return;
  uploading = true;
  els.file.disabled = true;
  setBusy(run.busy); // Start and Watch wait while the file is read
  showUploadMessage("m-info", UPLOAD.reading);
  try {
    const shown = afterUpload(els.brief.value, await readBrief(file));
    showUploadMessage(shown.kind, shown.message);
    if (!shown.fileName) return; // a failed upload changes nothing in the box
    els.brief.value = shown.brief;
    uploadedText = shown.brief;
    els.uploadName.textContent = shown.fileName;
    els.uploadFile.hidden = false;
    unpickSample();
    // A labelled client line in the file fills an empty Client field (never the user's own).
    if (shown.client && !els.client.value) fillAuto(els.client, shown.client);
    updateCounter();
    scheduleRead(true);
    showStartMessage(null);
  } finally {
    els.file.value = ""; // the same file can be chosen again
    uploading = false;
    els.file.disabled = false;
    setBusy(run.busy);
  }
}

function removeUpload() {
  if (els.brief.value === uploadedText) els.brief.value = "";
  uploadedText = null;
  els.uploadFile.hidden = true;
  els.uploadName.textContent = "";
  showUploadMessage("", "");
  updateCounter();
  scheduleRead(true);
}

function unpickSampleIfEdited() {
  if (!pickedSample || els.brief.value === pickedSample.brief) return;
  unpickSample();
}

function pickSample(sample, buttonNode) {
  pickedSample = sample;
  fillAuto(els.client, sample.client);
  fillAuto(els.country, sample.country);
  els.brief.value = sample.brief;
  for (const b of els.samples.querySelectorAll(".sample")) b.setAttribute("aria-pressed", String(b === buttonNode));
  updateCounter();
  showStartMessage(null); // the fields changed: an old problem no longer applies
  scheduleRead(true);
}

async function loadSamples() {
  const samples = (await getJson("/static/sample/briefs.json")) || [];
  for (const sample of samples) {
    const node = h("button", { type: "button", class: "sample", "aria-pressed": "false" }, sample.title, h("small", {}, sample.subtitle));
    node.addEventListener("click", () => pickSample(sample, node));
    els.samples.append(node);
  }
}

function showStartMessage(node) {
  els.startMessage.replaceChildren(node || "");
}

function formBody() {
  return {
    client: els.client.value,
    country: els.country.value,
    brief: els.brief.value,
    confirmed_fake: els.confirmed.checked,
  };
}

function precheck(body) {
  if (!body.confirmed_fake) return "Please confirm the data is made up or public.";
  if (!body.brief.trim()) return "Please paste a client brief.";
  if (body.brief.length > BRIEF_MAX_CHARS) return `The brief is over ${BRIEF_MAX_CHARS.toLocaleString("en-US")} characters. Please shorten it.`;
  return null;
}

// --- Stage 1: discover ---

// In flight: Start, Watch and every request button are disabled, and their handlers do
// nothing, so a second click never sends a second request.
function inProgress() {
  return run.busy || starting || uploading;
}

function setBusy(busy) {
  run.busy = busy;
  els.start.disabled = inProgress(); // no second run while one is still running
  setWatchDisabled(inProgress());
  setFlightButtons(document, inProgress());
}

async function startLive() {
  if (run.busy || starting) return;
  if (!startReady && facts.mode !== "Sample") return; // the line beside Start says what is missing
  if (facts.mode === "Sample") {
    // Live runs are paused: the recorded sample replays instead, and the brief is not used.
    showStartMessage(message("m-info", null, WORDS.livePaused));
    await watchSample(false);
    return;
  }
  starting = true;
  els.start.disabled = true;
  try {
    await startRunFromBrief();
  } finally {
    starting = false;
    setBusy(run.busy); // buttons made while starting come back on
  }
}

function setRecordedView(on) {
  setRecorded(on);
  els.recordedBanner.hidden = !on;
}

function resetRun() {
  run.data = null;
  els.relay.replaceChildren();
  els.summary.hidden = true;
  els.proposal.hidden = true;
  els.proposalDetails.hidden = true;
  els.proposalDetails.open = false; // a new run starts with the full draft closed
  els.stats.replaceChildren();
  els.notices.replaceChildren();
  els.title.textContent = "The proposal team is writing draft 1";
  setTakeaway("team-takeaway", null);
  setTakeaway("team-requirements", null);
  showFieldMessage(els.briefFacts, "");
}

async function startRunFromBrief() {
  const body = formBody();
  const problem = precheck(body);
  if (problem) {
    showStartMessage(message("m-err", null, problem));
    return;
  }
  showStartMessage(null);
  stopReplay();
  setRecordedView(false);
  setPasscode(els.passcode.value);
  resetRun();
  showView(2);
  await discover(body);
}

// A recorded sample run, stage by stage through the same screens, with a short pause per
// stage. No model call and no cost; every screen says it is recorded. With no id, the first
// sample. The brief, Client and Country fields are left exactly as they are.
async function watchSample(clearMessage = true, id = null) {
  if (run.busy || starting) return;
  const responses = await getJson(sampleUrl(id));
  if (!responses || !responses.recorded) {
    showStartMessage(message("m-err", null, WORDS.sampleMissing));
    return;
  }
  if (clearMessage) showStartMessage(null);
  starting = true;
  setWatchDisabled(true);
  els.start.disabled = true;
  try {
    startReplay(responses);
    setRecordedView(true);
    resetRun();
    showView(2);
    await discover({});
    if (!hasDraft()) return;
    await board();
    if (hasBoard() && !loopStopped()) await startLoop();
    await showReport();
  } finally {
    stopReplay();
    starting = false;
    setBusy(run.busy);
  }
}

// While the page waits to try a busy stage again, it says so.
function showBusy(on) {
  els.busyNote.textContent = on ? BUSY_RETRYING : "";
  els.busyNote.hidden = !on;
}

// The failure screens' second choice: the recorded sample, when there is one to show.
function sampleChoice() {
  return sampleReady ? () => watchSample() : null;
}

function setWatchDisabled(disabled) {
  const cards = els.sampleRunsList.querySelectorAll("button");
  for (const button of [els.watch, els.watch2, ...cards]) button.disabled = disabled || !sampleReady;
}

// The chooser: one card per recorded run in the index. With none listed, the single
// "Watch the sample run" button stays, as before.
async function loadSampleRuns(choose) {
  const samples = usableSamples(await getJson("/api/samples"));
  els.sampleRunsList.replaceChildren(...sampleRunCards(samples, choose));
  els.sampleRuns.hidden = samples.length === 0;
  els.watch.hidden = samples.length > 0;
  setWatchDisabled(inProgress());
}

async function discover(body) {
  if (run.busy) return;
  setBusy(true);
  const working = workingCard(1, "Business Analyst is reading the brief. Code checked it first.");
  els.relay.replaceChildren(working);
  renderRail("Business Analyst");
  const result = await callStage("/api/discover", body, showBusy);
  working.stop();
  setBusy(false);
  renderRail();
  if (result.error && INPUT_ERRORS.has(result.error)) {
    showView(1);
    showStartMessage(failurePanel(result, () => els.brief.focus(), sampleChoice()));
    return;
  }
  if (result.error) {
    els.relay.replaceChildren(retryCard(1, result, () => discover(body), sampleChoice()));
    return;
  }
  startRun(result);
  setMode(result.mode);
  showFieldMessage(els.briefFacts, factsLine(result.case_file)); // on the Brief page
  els.briefFacts.classList.toggle("conflict", countryConflict(result.case_file));
  els.notices.replaceChildren(...result.notices.map((n) => message("m-warn", "Instructions aimed at an AI.", n)));
  els.relay.replaceChildren(analystCard(run.data));
  showView(2);
  await draft();
}

// --- Stage 2: draft ---

async function draft() {
  if (run.busy) return;
  setBusy(true);
  const working = workingCard(2, `Solution Architect, then Delivery Manager, then ${ROLES.proposal_manager} and ${ROLES.risk_analyst} at the same time. This takes about a minute.`);
  els.relay.append(working);
  renderRail(`Solution Architect, Delivery Manager, ${ROLES.proposal_manager}, ${ROLES.risk_analyst}`);
  const result = await callStage("/api/draft", stateForServer(), showBusy);
  working.stop();
  working.remove();
  setBusy(false);
  renderRail();
  if (result.error) {
    els.relay.append(retryCard(2, result, () => {
      els.relay.lastChild.remove();
      draft();
    }, sampleChoice()));
    return;
  }
  addDraft(result);
  showDraft(result);
}

function showDraft(result) {
  // One card per step, by agent; the Risk & Compliance Analyst runs beside the Proposal Writer.
  const cardFor = {
    solution_architect: (step) => architectCard(2, step, result.design),
    delivery_manager: (step) => deliveryCard(3, step, run.data),
    proposal_manager: (step) => managerCard(4, step),
    risk_analyst: (step) => riskCard(5, step),
  };
  result.steps.forEach((step, i) => {
    if (i && ranTogether(result.steps[i - 1], step)) els.relay.append(togetherMarker());
    const make = cardFor[step.agent] || ((s) => managerCard(i + 2, s));
    els.relay.append(make(step));
  });
  els.title.textContent = "The proposal team wrote draft 1";
  setTakeaway("team-takeaway", teamTakeaway(run.data));
  setTakeaway("team-requirements", requirementsLine(run.data.case_file, run.data.claims));
  els.stats.replaceChildren(...stats(run.data.steps.filter((s) => s.stage <= 2)));
  els.summary.replaceChildren(...draftSummary(run.data, board));
  els.summary.hidden = false;
  els.proposal.replaceChildren(...proposal(run.data.claims));
  els.proposal.hidden = false;
  els.proposalDetails.hidden = false;
  showView(2);
}

// --- Stage 3: the client board ---

function boardSteps() {
  return run.data.steps.filter((s) => s.stage === 3);
}

function countWords(count, one, many) {
  return `${count} ${count === 1 ? one : many}`;
}

function boardIntro(round) {
  const scoring = round.seats.filter((s) => s.kind === "scoring").length;
  const gates = round.seats.length - scoring;
  const checked = gates ? ` and ${countWords(gates, WORDS.signOffReviewer, WORDS.signOffReviewers)} checked it` : "";
  return `Fixed rules picked the board from the brief. ${countWords(scoring, "executive", "executives")} scored the proposal${checked}, all at the same time. Fixed rules turned their answers into votes.`;
}

function setBoardLoading() {
  els.boardTitle.textContent = "The client's board is reviewing draft 1";
  setTakeaway("board-takeaway", null);
  els.boardStats.replaceChildren();
  els.scoreBlock.hidden = true;
  els.gateBlock.hidden = true;
  els.objections.hidden = true;
  els.boardVerdict.replaceChildren();
  els.scoreboard.hidden = true;
  els.boardPlan.hidden = false;
  els.boardNext.replaceChildren();
}

async function board() {
  if (run.busy) return;
  setBusy(true);
  setBoardLoading();
  els.boardPlan.replaceChildren(...boardPlan(run.data.board_plan));
  showView(3);
  const seats = run.data.board_plan.seats.length;
  const working = workingCard(1, `${countWords(seats, "reviewer is", "reviewers are")} reviewing draft 1 at the same time.`);
  els.boardStatus.replaceChildren(h("ol", { class: "relay" }, working));
  renderRail(`${reviewerCount(seats)}, at the same time`);
  const result = await callStage("/api/board", stateForServer(), showBusy);
  working.stop();
  setBusy(false);
  renderRail();
  if (result.error) {
    els.boardStatus.replaceChildren(h("ol", { class: "relay" }, retryCard(1, result, board, sampleChoice())));
    return;
  }
  addBoard(result);
  showBoard();
}

function showBoard() {
  syncLabels();
  const round = run.data.rounds.at(-1);
  const steps = Object.fromEntries(boardSteps().map((s) => [s.agent, s]));
  const card = (seat) => (seat.kind === "scoring" ? scoreCard : gateCard)(seat, steps[seat.seat_id], (event) => retrySeat(seat.seat_id, event));
  const scoring = round.seats.filter((s) => s.kind === "scoring");
  const gates = round.seats.filter((s) => s.kind === "gate");
  els.boardStatus.replaceChildren();
  els.boardTitle.textContent = "The client's board reviewed draft 1";
  setTakeaway("board-takeaway", boardTakeaway(round));
  els.boardIntro.textContent = boardIntro(round);
  els.boardStats.replaceChildren(...boardStats(boardSteps(), round.progress));
  els.boardVerdict.replaceChildren(run.data.verdictLabel ? verdictSoFar(run.data.verdictLabel, round.progress, round) : "");
  els.scoreboard.replaceChildren(...scoreboard(round, run.data.tracker, run.data.board_plan));
  els.scoreboard.hidden = false;
  els.boardPlan.hidden = true;
  els.scoreCards.replaceChildren(...scoring.map(card));
  els.gateCards.replaceChildren(...gates.map(card));
  els.scoreBlock.hidden = scoring.length === 0;
  els.gateBlock.hidden = gates.length === 0;
  const next = loopStopped()
    ? { label: "Next: the final report →", onClick: showReport, stopped: true }
    : { label: `Next: the ${ROLES.bid_manager} answers the objections →`, onClick: startLoop };
  els.objections.replaceChildren(...objectionsLog(run.data.tracker, round.seats, { stopped: next.stopped }));
  els.objections.hidden = false;
  els.boardNext.replaceChildren(flightButton(next.label, "btn btn-primary", next.onClick));
  showView(3);
}

async function retrySeat(seatId, event) {
  if (run.busy) return;
  const trigger = event.currentTarget;
  trigger.disabled = true;
  trigger.textContent = WORDS.retryingReviewer;
  setBusy(true);
  const result = await callStage("/api/board/retry", { state: stateForServer(), seat_id: seatId }, showBusy);
  setBusy(false);
  if (result.error) {
    trigger.disabled = false;
    trigger.textContent = WORDS.retryReviewer;
    trigger.after(message("m-err", null, result.message));
    return;
  }
  addRetriedSeat(result);
  showBoard();
}

// --- Stage 4: the revision loop, one Bid Manager round per request ---

function loopSteps() {
  return run.data.steps.slice(loopStart);
}

function bidSteps() {
  return run.data.steps.filter((s) => s.agent === "bid_manager");
}

function loopTitle() {
  const answered = new Set(run.data.revisions.flatMap((r) => r.answered));
  const rounds = run.data.revisions.length;
  if (!loopStopped()) return `The ${ROLES.bid_manager} is answering the objections`;
  if (!rounds) return `Fixed rules stopped the loop before a ${ROLES.bid_manager} round`;
  return `The ${ROLES.bid_manager} answered ${answered.size} ${answered.size === 1 ? "objection" : "objections"} in ${rounds} ${rounds === 1 ? "round" : "rounds"}`;
}

function renderLoop(running) {
  syncLabels();
  const { rounds, revisions, tracker, stop } = run.data;
  const steps = bidSteps();
  els.loopTitle.textContent = loopTitle();
  setTakeaway("loop-takeaway", loopStopped() ? loopTakeaway(revisions, tracker, rounds[0].seats) : null);
  els.loopStats.replaceChildren(...loopStats(loopSteps()));
  els.loopChips.replaceChildren(...loopChips(rounds, stop, running));
  // The latest round is open; earlier rounds collapse to their one-line summary.
  els.loopRounds.replaceChildren(...revisions.map((rev, i) =>
    bidRoundCard(rev, steps[i], rounds[i], rounds[i + 1], tracker, loopStopped() && i === revisions.length - 1, i === revisions.length - 1)));
  els.scoresByRound.replaceChildren(...scoresByRound(rounds));
  els.whyStopped.replaceChildren(...whyStopped(stop), ...gatesByRound(rounds));
  els.loopObjections.replaceChildren(...objectionsTable(tracker, rounds[0].seats, revisions));
  els.loopNext.replaceChildren(loopStopped() ? flightButton("Next: the final report →", "btn btn-primary wide-btn", showReport) : "");
}

async function startLoop() {
  if (run.busy) return;
  loopStart = run.data.steps.length;
  showView(4);
  renderLoop(true);
  await nextRound();
}

async function nextRound() {
  if (loopStopped()) {
    renderLoop(false);
    showView(4);
    return;
  }
  if (run.busy) return;
  setBusy(true);
  const roundNo = run.data.revisions.length + 1;
  const working = workingCard(roundNo, `${ROLES.bid_manager} round ${roundNo}, then the whole board votes again.`);
  const holder = h("ol", { class: "relay" }, working);
  els.loopRounds.append(holder);
  renderRail(`${ROLES.bid_manager}, round ${roundNo}, then the board`);
  const result = await callStage("/api/revise", { state: stateForServer(), round_no: roundNo }, showBusy);
  working.stop();
  setBusy(false);
  renderRail();
  if (result.error) {
    els.loopChips.replaceChildren(...loopChips(run.data.rounds, run.data.stop, false));
    holder.replaceChildren(retryCard(roundNo, result, () => { holder.remove(); nextRound(); }, sampleChoice()));
    return;
  }
  if (result.failed) {
    // The round did not complete: keep the run as it was, stop the loop, say why.
    run.data = { ...run.data, stop: result.stop, steps: [...run.data.steps, ...result.steps] };
    keepSealed(result);
    holder.remove();
    renderLoop(false);
    showView(4);
    return;
  }
  addRevision(result);
  renderLoop(!loopStopped());
  showView(4);
  if (!loopStopped()) await nextRound();
}

// --- Stage 5: the final report ---

function downloadRun() {
  const payload = { ...runRecord(), report: run.data.report };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = h("a", { href: url, download: `boardroom-twin-run-${run.data.run_id}.json` });
  document.body.append(link); // some browsers ignore a click on a link that is not on the page
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

// --- The proposal for the client: a clean document from the run object, printed to PDF by
// the browser. It reads only the run, so a recorded replay and a live run work the same. ---

function localToday() {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

function clientProposal() {
  return buildClientProposal(run.data, localToday());
}

function openClientView(print) {
  const doc = clientProposal();
  els.clientPaper.replaceChildren(clientDocument(doc));
  document.body.classList.add("client-open");
  els.clientView.hidden = false;
  document.title = doc.title;
  window.scrollTo({ top: 0 });
  els.clientView.focus({ preventScroll: true });
  if (print) setTimeout(() => window.print(), 50); // after the view is drawn
}

function closeClientView() {
  if (!document.body.classList.contains("client-open")) return;
  document.body.classList.remove("client-open");
  els.clientView.hidden = true;
}

function backToReport() {
  closeClientView();
  showView(5);
}

// The coverage tile's link opens the requirements table and moves to it.
function openRequirements(event) {
  event.preventDefault();
  const section = $("report-reqs");
  const toggle = section.querySelector("button[aria-expanded]");
  const table = section.querySelector("#req-table");
  if (toggle && table) setTableOpen(toggle, table, true);
  section.scrollIntoView({ behavior: scrollBehavior(), block: "start" });
  if (toggle) toggle.focus({ preventScroll: true });
}

function renderReport() {
  syncLabels();
  const report = run.data.report;
  setTakeaway("report-takeaway", reportTakeaway(report));
  const failed = (report.stop && report.stop.reasons.includes("failed")) ? report.stop.lines : [];
  $("report-failed").replaceChildren(...failed.map((line) => message("m-warn", null, line)));
  const checks = briefChecks(report.brief_checks);
  const notes = (report.brief_notes || []).map((line) => message("m-info", null, line));
  $("report-checks").replaceChildren(...checks, ...notes);
  $("report-checks").hidden = !checks.length && !notes.length;
  const actions = {
    onClient: () => openClientView(true),
    onPreview: () => openClientView(false),
    onPrint: () => window.print(),
    onDownload: downloadRun,
    confirmCount: clientProposal().itemsToConfirm.length,
  };
  els.verdictBanner.replaceChildren(verdictBanner(report, actions, run.data.rounds.at(-1)));
  els.keyNumbers.replaceChildren(...keyNumbers(report.numbers, openRequirements));
  const reqs = requirementsTable(run.data.case_file ? run.data.case_file.requirements : [], run.data.claims);
  $("report-reqs").replaceChildren(...reqs);
  $("report-reqs").hidden = !reqs.length;
  const moves = scoreMoves(run.data.rounds);
  els.reportMoves.replaceChildren(...moves);
  els.reportMoves.hidden = !moves.length;
  els.reportChanges.replaceChildren(...changesSince(report.changes, report.not_answered || [], run.data.tracker));
  els.reportProposal.replaceChildren(...finalProposal(run.data.claims, run.data.draft_no, run.data.case_file.client));
  els.reportMemo.replaceChildren(...decisionMemo(report.memo));
  const next = whatNext(report.confirm_with_client, report.decisions || [], report.decision_details || [], report.requirement_gaps || [], report.check_before_sending || []);
  els.reportNext.replaceChildren(...next);
  els.reportNext.hidden = !next.length;
  els.reportPrep.replaceChildren(...meetingPrep(report.confirm_with_client));
  els.reportPrototype.replaceChildren(...prototypeCard());
  els.reportBody.hidden = false;
}

async function showReport() {
  if (run.busy) return;
  showView(5);
  if (hasReport()) {
    renderReport();
    focusHeading(5); // the report's heading exists once it is drawn
    return;
  }
  setBusy(true);
  els.reportBody.hidden = true;
  const working = workingCard(1, "Code is assembling the final report.");
  els.reportStatus.replaceChildren(h("ol", { class: "relay" }, working));
  renderRail("Code assembles the report");
  const result = await callApi("/api/report", stateForServer());
  working.stop();
  setBusy(false);
  renderRail();
  if (result.error) {
    els.reportStatus.replaceChildren(h("ol", { class: "relay" }, retryCard(1, result, showReport, sampleChoice())));
    return;
  }
  els.reportStatus.replaceChildren();
  setReport(result.report);
  renderReport();
  showView(5);
  focusHeading(5); // the report's heading exists once it is drawn
}

// --- Start up ---

function openStage(n) {
  if (n === 4) renderLoop(false);
  if (n === 5 && hasReport()) renderReport();
  showView(n);
}

// Static page texts come from the labels file too, so a rename is one edit.
function applyPageText() {
  for (const node of document.querySelectorAll("[data-text]")) {
    if (PAGE_TEXT[node.dataset.text]) node.textContent = PAGE_TEXT[node.dataset.text];
  }
}

async function init() {
  applyPageText();
  els.brief.addEventListener("input", updateCounter);
  els.brief.addEventListener("input", unpickSampleIfEdited); // an edited brief is no longer the sample
  els.brief.addEventListener("input", () => scheduleRead());
  els.country.addEventListener("change", showReadLine); // a new choice may now differ from the brief
  // A value the user types or chooses is theirs: it is never cleared with a sample.
  for (const field of [els.client, els.country]) {
    field.addEventListener("input", () => delete field.dataset.auto);
    field.addEventListener("change", () => delete field.dataset.auto);
  }
  // A problem shown under Start goes as soon as the box is ticked or any field changes.
  for (const field of [els.brief, els.client, els.country, els.confirmed]) {
    field.addEventListener("input", () => showStartMessage(null));
    field.addEventListener("change", () => showStartMessage(null));
  }
  els.confirmed.addEventListener("change", refreshStart);
  setFlightCheck(inProgress);
  els.start.addEventListener("click", inFlight(inProgress, startLive));
  const watch = inFlight(inProgress, () => watchSample());
  els.file.addEventListener("change", inFlight(() => run.busy || starting, uploadBrief));
  els.uploadRemove.addEventListener("click", removeUpload);
  $("upload-label").textContent = UPLOAD.label;
  $("upload-hint").textContent = UPLOAD.hint;
  els.uploadRemove.textContent = UPLOAD.remove;
  els.watch.addEventListener("click", watch);
  els.watch2.addEventListener("click", watch);
  $("sample-runs-h").textContent = SAMPLE_RUNS.heading;
  $("sample-runs-intro").textContent = SAMPLE_RUNS.intro;
  const watchOne = inFlight(inProgress, (id) => watchSample(true, id));
  $("start-with-brief").addEventListener("click", () => {
    $("brief-card").scrollIntoView({ behavior: scrollBehavior(), block: "start" });
    els.brief.focus({ preventScroll: true });
  });
  els.newBrief.addEventListener("click", () => showView(1));
  $("client-back").addEventListener("click", backToReport);
  $("client-print").addEventListener("click", () => window.print());
  for (const step of els.nav.querySelectorAll(".step")) {
    step.addEventListener("click", () => openStage(Number(step.dataset.stage)));
  }
  setActivity(readActivity(storage()));
  els.toggle.addEventListener("click", () => {
    const on = document.body.classList.contains("rail-off");
    setActivity(on);
    writeActivity(storage(), on);
  });
  fitRail();
  window.matchMedia(NARROW).addEventListener("change", fitRail);
  showView(1);
  updateCounter();
  const health = await getJson("/api/health");
  if (health) {
    Object.assign(configured, health.models);
    setMode(health.mode);
    facts.agents = agentsText(health);
    sampleReady = Boolean(health.sample_available);
    els.uploadBox.hidden = !(health.features && health.features.upload);
    // The passcode field shows only when live runs need one.
    els.passField.hidden = !health.passcode_required;
    $("passcode-note").hidden = !health.passcode_required;
    setWatchDisabled(false);
    for (const note of [$("sample-note"), $("sample-note-2")]) note.hidden = sampleReady;
    renderRail();
  }
  await loadSampleRuns(watchOne);
  await loadSamples();
}

init();
