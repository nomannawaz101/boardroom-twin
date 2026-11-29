// Brief upload: the chosen file goes to /api/extract-brief only, and its plain text comes back
// for the brief box. Nothing else receives the file and nothing is kept. The text then goes
// through the same checks as pasted text when the user presses Start.

import { UPLOAD } from "./labels.js";

export const UPLOAD_MAX_BYTES = 3 * 1024 * 1024;
export const UPLOAD_URL = "/api/extract-brief";
export const UPLOAD_ACCEPT = ".pdf,.docx,.txt,.md";

async function readJson(response) {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

// The file's bytes in the body and its name, percent-encoded, in a header.
export async function sendFile(file) {
  try {
    const response = await fetch(UPLOAD_URL, {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream", "X-File-Name": encodeURIComponent(file.name) },
      body: file,
    });
    const data = await readJson(response);
    if (data && typeof data.error === "string") return { ok: false, message: data.message || UPLOAD.failed };
    if (!response.ok || !data || typeof data.text !== "string") return { ok: false, message: UPLOAD.failed };
    return { ok: true, name: data.file_name || file.name, text: data.text, notices: data.notices || [], client: data.client || "" };
  } catch {
    return { ok: false, message: UPLOAD.sendFailed };
  }
}

// One file in, one outcome out. A file over the limit is refused here and never sent.
export async function readBrief(file, send = sendFile) {
  if (!file) return { ok: false, message: UPLOAD.noFile };
  if (file.size > UPLOAD_MAX_BYTES) return { ok: false, message: UPLOAD.tooBig };
  return send(file);
}

// What the brief area shows after an upload. A failure leaves the box exactly as it was.
export function afterUpload(brief, outcome) {
  if (!outcome.ok) return { brief, fileName: null, message: outcome.message, kind: "m-err", client: "" };
  return {
    brief: outcome.text,
    fileName: outcome.name,
    client: outcome.client || "",
    message: outcome.notices.length ? outcome.notices.join(" ") : "",
    kind: outcome.notices.length ? "m-warn" : "",
  };
}
