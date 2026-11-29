// One helper for every call: a timeout, a non-JSON error page or a network failure becomes a
// Retry card, never a crash (plan section 10). A typed server error keeps its friendly message.

const STEP_FAILED = Object.freeze({
  error: "step_failed",
  message: "This step could not finish. Your earlier work is kept.",
});
// The page could not reach the server at all.
const NETWORK_LOST = Object.freeze({
  error: "network_lost",
  message: "The page could not reach the server.",
  retry: true,
});
// A host's own busy or timeout page (no typed body) gets the same screens as the server's.
const BUSY = Object.freeze({ error: "step_failed", cause: "service_busy", retry: true, message: "The model service was busy." });
const TIMED_OUT = Object.freeze({ error: "step_failed", cause: "timed_out", retry: true, message: "This step ran out of time." });

function untyped(status) {
  if (status === 429 || status === 503) return BUSY;
  if (status === 504) return TIMED_OUT;
  return STEP_FAILED;
}

async function readJson(response) {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

function isTypedError(data) {
  return data !== null && typeof data === "object" && typeof data.error === "string";
}

// The recorded sample run: while it replays, every stage request is answered from the
// recording after a short pause, through the same screens. No model call, no cost.
let replay = null;

export function startReplay(responses, pause = () => 800 + Math.random() * 700) {
  replay = { responses, pause };
}

export function stopReplay() {
  replay = null;
}

export function replaying() {
  return replay !== null;
}

function recordedAnswer(url, body) {
  const r = replay.responses;
  if (url === "/api/discover") return r.discover;
  if (url === "/api/draft") return r.draft;
  if (url === "/api/board") return r.board;
  if (url === "/api/revise") return (r.revise || [])[(body && body.round_no) - 1];
  if (url === "/api/report") return r.report;
  return null;
}

async function fromReplay(url, body) {
  await new Promise((resolve) => setTimeout(resolve, replay.pause()));
  return recordedAnswer(url, body) || STEP_FAILED;
}

// The passcode for live runs, when one is required: sent in a header with each stage call,
// never kept in the run state.
let passcode = "";
export function setPasscode(value) {
  passcode = String(value || "");
}

export async function callApi(url, body) {
  if (replay) return fromReplay(url, body);
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: passcode ? { "Content-Type": "application/json", "X-Passcode": passcode } : { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await readJson(response);
    if (isTypedError(data)) return data;
    if (!response.ok || data === null) return untyped(response.status);
    return data;
  } catch {
    return NETWORK_LOST;
  }
}

// Busy: the server already retried its model calls. The page waits a few seconds (with
// jitter, so busy runs do not all come back at once) and tries the stage again, at most
// BUSY_RETRIES times, saying so on screen; then the failure screen says it stayed busy.
export const BUSY_RETRIES = 2;
const BUSY_WAIT_MS = 3000;
const BUSY_JITTER_MS = 2000;
let busyPause = () => BUSY_WAIT_MS + Math.random() * BUSY_JITTER_MS;
export function setBusyPause(pause) {
  busyPause = pause;
}

export function isBusy(result) {
  return Boolean(result) && (result.error === "rate_limited" || (Boolean(result.error) && result.cause === "service_busy"));
}

export async function callStage(url, body, onBusy = () => {}) {
  let result = await callApi(url, body);
  for (let tries = 0; tries < BUSY_RETRIES && isBusy(result) && !replay; tries += 1) {
    onBusy(true);
    await new Promise((resolve) => setTimeout(resolve, busyPause()));
    result = await callApi(url, body);
  }
  onBusy(false);
  return result;
}

export async function getJson(url) {
  try {
    const response = await fetch(url);
    return response.ok ? await readJson(response) : null;
  } catch {
    return null;
  }
}
