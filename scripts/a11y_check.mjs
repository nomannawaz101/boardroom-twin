// Accessibility and layout check, for development only (not part of the deployed app).
//
// Replays a recorded run through the real page in headless Edge or Chrome (the /api/sample answer
// is swapped for the given replay and every stage request is refused, so no model is called),
// then on the start page (first as it loads, with the sample chooser, then after the run), each
// stage page, the report and the client view, at 390, 768 and 1280 px wide: runs axe-core,
// checks for horizontal scroll and clipped text, and counts h1. The list of samples
// (/api/samples) comes from the app itself; the run is started from the first sample card, or
// from the single "Watch the sample run" button when the app lists none.
//
// axe-core is not a dependency of the app. Get it once, outside the repo:
//   npm install --no-save --prefix <some folder> axe-core@4
// Usage:
//   node scripts/a11y_check.mjs <app_url> <browser.exe> <axe.min.js> <replay.json> [profile_dir]
// Exit 1 when axe finds a serious or critical violation, a page scrolls sideways, or text is cut.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const [appUrl, browser, axePath, replayFile, profileArg] = process.argv.slice(2);
if (!appUrl || !browser || !axePath || !replayFile) {
  process.stdout.write("Usage: node scripts/a11y_check.mjs <app_url> <browser.exe> <axe.min.js> <replay.json> [profile_dir]\n");
  process.exit(2);
}
const WIDTHS = [390, 768, 1280];
const PORT = 9351;
const profile = profileArg || fs.mkdtempSync(path.join(os.tmpdir(), "a11y-"));
const axeSource = fs.readFileSync(axePath, "utf8");
const replay = fs.readFileSync(replayFile, "utf8");
const proc = spawn(browser, ["--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`,
  "--no-first-run", "--disable-extensions", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let wsUrl = null;
for (let i = 0; i < 60 && !wsUrl; i++) {
  try {
    const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
    wsUrl = (list.find((t) => t.type === "page") || {}).webSocketDebuggerUrl;
  } catch { /* not up yet */ }
  if (!wsUrl) await sleep(200);
}
const ws = new WebSocket(wsUrl);
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
let nextId = 1;
const pending = new Map();
const pageErrors = [];
const send = (method, params = {}) => new Promise((resolve) => {
  const id = nextId++;
  pending.set(id, resolve);
  ws.send(JSON.stringify({ id, method, params }));
});
ws.addEventListener("message", (event) => {
  const msg = JSON.parse(event.data);
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg.result || msg.error); pending.delete(msg.id); return; }
  if (msg.method === "Runtime.exceptionThrown") pageErrors.push(msg.params.exceptionDetails.text);
  if (msg.method === "Fetch.requestPaused") {
    const { requestId, request } = msg.params;
    if (request.method !== "GET") { send("Fetch.failRequest", { requestId, errorReason: "BlockedByClient" }); return; }
    send("Fetch.fulfillRequest", { requestId, responseCode: 200, responseHeaders: [{ name: "Content-Type", value: "application/json" }], body: Buffer.from(replay).toString("base64") });
  }
});
const evaluate = async (expression) => (await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true })).result.value;
const until = async (expr, ms = 60000) => { for (let t = 0; t < ms; t += 250) { if (await evaluate(expr)) return true; await sleep(250); } return false; };

await send("Runtime.enable");
await send("Page.enable");
// "*/api/sample" and "*/api/sample?*", not "*/api/sample*": the list at /api/samples is the
// app's own.
const SWAPPED = ["sample", "sample?*", "discover*", "draft*", "board*", "revise*", "report*"];
await send("Fetch.enable", { patterns: SWAPPED.map((p) => ({ urlPattern: `*/api/${p}` })) });
// The control that starts the replay: the first sample card, or the single button.
const WATCH = "(document.querySelector('#sample-runs-list .run-card') || document.getElementById('watch-sample'))";

// What each view is, and how to get to it once the replay has reached the report.
const VIEWS = [
  ["start", "document.querySelector('.step[data-stage=\"1\"]').click()"],
  ["proposal team", "document.querySelector('.step[data-stage=\"2\"]').click()"],
  ["client board", "document.querySelector('.step[data-stage=\"3\"]').click()"],
  ["revisions", "document.querySelector('.step[data-stage=\"4\"]').click()"],
  ["report", "document.querySelector('.step[data-stage=\"5\"]').click()"],
  ["client view", "[...document.querySelectorAll('.verdict-actions button')].find((b) => b.textContent === 'Preview it first').click()"],
];

const LAYOUT = `(() => {
  const wide = document.documentElement.scrollWidth > window.innerWidth + 1;
  const cut = [...document.querySelectorAll('button, .pill-bad, .pill-cond, .pill-good, th, td, .chip, .tag')]
    .filter((e) => e.offsetParent && getComputedStyle(e).overflow !== 'visible' && e.scrollWidth > e.clientWidth + 1)
    .map((e) => e.textContent.trim().slice(0, 40));
  const h1 = [...document.querySelectorAll('h1')].filter((e) => e.offsetParent).length;
  return { wide, scrollWidth: document.documentElement.scrollWidth, cut, h1 };
})()`;

const findings = [];
let failed = false;
async function check(width, name) {
  const layout = await evaluate(LAYOUT);
  const axe = await evaluate(`axe.run(document, { resultTypes: ['violations'] }).then((r) => r.violations.map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.length, help: v.help, targets: v.nodes.slice(0, 3).map((n) => n.target.join(' ')) })))`);
  const serious = axe.filter((v) => v.impact === "serious" || v.impact === "critical");
  if (serious.length || layout.wide || layout.cut.length) failed = true;
  findings.push({ width, view: name, layout, axe });
  process.stdout.write(`${width}px ${name}: h1 ${layout.h1}, sideways scroll ${layout.wide ? `yes (${layout.scrollWidth}px)` : "no"}, cut text ${layout.cut.length ? JSON.stringify(layout.cut) : "none"}, axe ${axe.length ? axe.map((v) => `${v.id} (${v.impact}, ${v.nodes})`).join("; ") : "clean"}\n`);
}
for (const width of WIDTHS) {
  await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: width < 600 });
  await send("Page.navigate", { url: appUrl });
  await sleep(1500);
  await until(`!${WATCH}.disabled`, 10000);
  await evaluate(axeSource + "; true");
  await check(width, "start, before a run");
  await evaluate(`${WATCH}.click(), true`);
  if (!(await until("!document.getElementById('report-body').hidden && !!document.querySelector('.client-btn')"))) {
    process.stdout.write(`${width}px: the replay did not reach the report\n`);
    failed = true;
    continue;
  }
  await evaluate(axeSource + "; true");
  for (const [name, go] of VIEWS) {
    if (name === "client view") await evaluate("document.querySelector('.step[data-stage=\"5\"]').click(), true");
    await evaluate(`(${go}), true`);
    await sleep(500);
    await check(width, name);
  }
}
// Keyboard: from the start page to the report and the client PDF button with Tab, Enter and
// Space only; focus visible on every control reached; focus on the new stage heading after a
// stage change; no trap (focus keeps moving).
const key = async (name, code, keyCode) => {
  for (const type of ["keyDown", "keyUp"]) {
    const text = { " ": " ", Enter: "\r" }[name];
    await send("Input.dispatchKeyEvent", { type, key: name, code, windowsVirtualKeyCode: keyCode, text: type === "keyDown" ? text : undefined });
  }
};
const tab = () => key("Tab", "Tab", 9);
const focusInfo = `(() => { const e = document.activeElement; const s = getComputedStyle(e);
  return { id: e.id, tag: e.tagName, cls: e.className, text: (e.textContent || '').trim().slice(0, 40),
    visible: s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0 }; })()`;
const tabTo = async (test, max = 250) => {
  const seen = new Set();
  for (let i = 0; i < max; i++) {
    await tab();
    const f = await evaluate(focusInfo);
    seen.add(`${f.tag}#${f.id}.${f.cls}:${f.text}`);
    if (f.tag !== "BODY" && !f.visible) keyboard.unseenFocus.add(`${f.tag} ${f.id || f.text}`);
    if (await evaluate(test)) return { found: true, distinct: seen.size };
  }
  return { found: false, distinct: seen.size };
};
const keyboard = { unseenFocus: new Set() };
await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url: appUrl });
await sleep(1500);
await until(`!${WATCH}.disabled`, 10000);
const toWatch = await tabTo("document.activeElement.classList.contains('run-card') || document.activeElement.id === 'watch-sample' || document.activeElement.id === 'watch-sample-2'");
await key("Enter", "Enter", 13);
const reachedReport = await until("!document.getElementById('report-body').hidden && !!document.querySelector('.client-btn')");
const reportFocus = await evaluate("document.activeElement.tagName === 'H1' && !!document.activeElement.closest('#view-report')");
const toClient = await tabTo("document.activeElement.classList.contains('client-btn')");
await key(" ", "Space", 32);
await sleep(500);
const clientOpen = await evaluate("!document.getElementById('client-view').hidden && document.getElementById('client-view').contains(document.activeElement)");
const noTrap = await tabTo("false", 40);
keyboard.result = {
  tabToWatch: toWatch.found, enterStartsReplay: reachedReport, focusOnReportHeading: reportFocus,
  tabToClientPdf: toClient.found, spaceOpensClientView: clientOpen, focusKeepsMoving: noTrap.distinct >= 2, // stuck on one element would be a trap
};
process.stdout.write(`keyboard: ${JSON.stringify(keyboard.result)}\n`);
process.stdout.write(`focus without a visible outline: ${JSON.stringify([...keyboard.unseenFocus])}\n`);
if (Object.values(keyboard.result).some((v) => !v) || keyboard.unseenFocus.size) failed = true;

if (process.env.A11Y_JSON) fs.writeFileSync(process.env.A11Y_JSON, JSON.stringify(findings, null, 1));
process.stdout.write(`page errors: ${JSON.stringify(pageErrors)}\n`);
ws.close();
proc.kill();
process.exit(failed ? 1 : 0);
