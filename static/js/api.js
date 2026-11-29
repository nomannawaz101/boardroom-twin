// One helper for every call: a timeout, a non-JSON error page or a network failure becomes a
// Retry card, never a crash (plan section 10). A typed server error keeps its friendly message.

const STEP_FAILED = Object.freeze({
  error: "step_failed",
  message: "This step could not finish. Your earlier work is kept.",
});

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
    if (!response.ok || data === null) return STEP_FAILED;
    return data;
  } catch {
    return STEP_FAILED;
  }
}

export async function getJson(url) {
  try {
    const response = await fetch(url);
    return response.ok ? await readJson(response) : null;
  } catch {
    return null;
  }
}
