// The run state lives in the browser and goes back with each stage request (plan section 7.2).
// It never holds a key or a passcode. The server validates it on every request.

export const BRIEF_MAX_CHARS = 15000;

const SERVER_KEYS = [
  "run_id", "mode", "brief", "case_file", "flags", "board_plan", "design", "estimate",
  "schedule", "claims", "draft_no", "rounds", "tracker", "verdict", "steps", "revisions", "stop",
];

export const run = {
  data: null,
  busy: false,
};

export function startRun(discovered) {
  run.data = { ...discovered, claims: [], draft_no: 0, rounds: [], tracker: [], revisions: [], stop: null, report: null, sealed: discovered.state || null };
}

// The server returns the whole next state, sealed, after every stage. The page keeps it and
// sends exactly that back; it never edits it.
export function keepSealed(result) {
  if (run.data && result && result.state) run.data = { ...run.data, sealed: result.state };
}

export function addDraft(drafted) {
  run.data = {
    ...run.data,
    ...drafted,
    rounds: [],
    tracker: [],
    revisions: [],
    stop: null,
    report: null,
    steps: [...run.data.steps.filter((s) => s.stage < 2), ...drafted.steps],
  };
  keepSealed(drafted);
}

// What goes back to the server: only the token when the state is signed. The token is an
// opaque string, so the browser's JSON cannot change what was signed (it turns 12000.0 into
// 12000, which broke a seal made over the state's JSON).
export function stateForServer() {
  if (run.data && run.data.sealed && run.data.sealed.seal) return { seal: run.data.sealed.seal };
  return runRecord();
}

// The whole state, for the run data download.
export function runRecord() {
  if (run.data && run.data.sealed) return run.data.sealed;
  const state = {};
  for (const key of SERVER_KEYS) {
    if (run.data && run.data[key] !== undefined) state[key] = run.data[key];
  }
  return state;
}

export function hasDraft() {
  return Boolean(run.data && run.data.draft_no > 0);
}

export function addBoard(board) {
  run.data = {
    ...run.data,
    rounds: [board.round],
    tracker: board.tracker,
    verdict: board.verdict.code,
    verdictLabel: board.verdict,
    stop: board.stop,
    revisions: [],
    report: null,
    steps: [...run.data.steps.filter((s) => s.stage < 3), ...board.steps],
  };
  keepSealed(board);
}

export function addRetriedSeat(board) {
  const step = board.steps[0];
  run.data = {
    ...run.data,
    rounds: [...run.data.rounds.slice(0, -1), board.round],
    tracker: board.tracker,
    verdict: board.verdict.code,
    verdictLabel: board.verdict,
    stop: board.stop,
    steps: run.data.steps.map((s) => (s.agent === step.agent ? step : s)),
  };
  keepSealed(board);
}

export function hasBoard() {
  return Boolean(run.data && run.data.rounds && run.data.rounds.length > 0);
}

export function addRevision(body) {
  run.data = {
    ...run.data,
    rounds: [...run.data.rounds, body.round],
    revisions: [...run.data.revisions, body.bid_round],
    claims: body.claims,
    draft_no: body.draft_no,
    tracker: body.tracker,
    verdict: body.verdict.code,
    verdictLabel: body.verdict,
    stop: body.stop,
    steps: [...run.data.steps, ...body.steps],
    brief_checks: body.brief_checks || run.data.brief_checks,
  };
  keepSealed(body);
}

export function setReport(report) {
  run.data = { ...run.data, report };
}

export function loopStopped() {
  return Boolean(run.data && run.data.stop && run.data.stop.stopped);
}

export function hasReport() {
  return Boolean(run.data && run.data.report);
}
