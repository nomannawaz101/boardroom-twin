// Brief upload in the page (static/js/upload.js), with fetch mocked: the file goes only to
// /api/extract-brief, its text fills the box, and a failure changes nothing in the box.
import assert from "node:assert/strict";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const js = (name) => pathToFileURL(path.join(here, "..", "..", "static", "js", name)).href;
const up = await import(js("upload.js"));
const { UPLOAD } = await import(js("labels.js"));

const file = (name, size = 1200) => ({ name, size, kind: "file-bytes" });
const reply = (status, body) => ({ ok: status >= 200 && status < 300, status, json: async () => body });

// The file goes to the one endpoint, as raw bytes, with its name encoded in a header.
{
  const calls = [];
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return reply(200, { file_name: "Brief für Q1.pdf", text: "Northwind wants a claim status page.", chars: 36, cut: false, notices: [] });
  };
  const chosen = file("Brief für Q1.pdf");
  const outcome = await up.readBrief(chosen);
  assert.deepEqual(outcome, { ok: true, name: "Brief für Q1.pdf", text: "Northwind wants a claim status page.", notices: [], client: "" });
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, "/api/extract-brief");
  assert.equal(calls[0].options.method, "POST");
  assert.equal(calls[0].options.body, chosen); // the file itself, nothing added
  assert.equal(calls[0].options.headers["X-File-Name"], "Brief%20f%C3%BCr%20Q1.pdf");
  assert.equal(calls[0].options.headers["Content-Type"], "application/octet-stream");
}

// Too big: refused in the page, never sent.
{
  let sent = 0;
  globalThis.fetch = async () => { sent += 1; return reply(200, {}); };
  const outcome = await up.readBrief(file("huge.pdf", up.UPLOAD_MAX_BYTES + 1));
  assert.deepEqual(outcome, { ok: false, message: UPLOAD.tooBig });
  assert.equal(sent, 0);
  assert.deepEqual(await up.readBrief(null), { ok: false, message: UPLOAD.noFile });
}

// The server's plain refusal is shown as it is; a lost connection or a broken reply gets one line.
{
  globalThis.fetch = async () => reply(422, { error: "upload_refused", message: "This file has no readable text. Please paste the brief instead." });
  assert.deepEqual(await up.readBrief(file("scan.pdf")), { ok: false, message: "This file has no readable text. Please paste the brief instead." });
  globalThis.fetch = async () => { throw new TypeError("Failed to fetch"); };
  assert.deepEqual(await up.readBrief(file("a.txt")), { ok: false, message: UPLOAD.sendFailed });
  globalThis.fetch = async () => ({ ok: false, status: 502, json: async () => { throw new Error("html"); } });
  assert.deepEqual(await up.readBrief(file("a.txt")), { ok: false, message: UPLOAD.failed });
}

// The box: a success replaces the text and names the file; a cut file says so; a failure
// leaves the box exactly as it was.
{
  const before = "My pasted brief, half written.";
  const ok = up.afterUpload(before, { ok: true, name: "brief.docx", text: "Text from the file.", notices: [] });
  assert.deepEqual(ok, { brief: "Text from the file.", fileName: "brief.docx", client: "", message: "", kind: "" });
  const cut = up.afterUpload(before, { ok: true, name: "long.txt", text: "x", notices: ["The file was longer than the brief limit; the first part was used."] });
  assert.equal(cut.message, "The file was longer than the brief limit; the first part was used.");
  assert.equal(cut.kind, "m-warn");
  const failed = up.afterUpload(before, { ok: false, message: "This file type is not supported." });
  assert.deepEqual(failed, { brief: before, fileName: null, message: "This file type is not supported.", kind: "m-err", client: "" });
}

// A labelled client line from the file comes through, for an empty Client field.
{
  globalThis.fetch = async () => reply(200, { file_name: "m.txt", text: "Client: Meridian Distribution Group", chars: 35, cut: false, notices: [], client: "Meridian Distribution Group" });
  const outcome = await up.readBrief(file("m.txt"));
  assert.equal(up.afterUpload("", outcome).client, "Meridian Distribution Group");
}

// The wording lives in labels.js.
assert.equal(UPLOAD.label, "Upload a brief (PDF, Word or text)");
assert.equal(up.UPLOAD_ACCEPT, ".pdf,.docx,.txt,.md");

process.stdout.write("upload: all checks passed\n");
