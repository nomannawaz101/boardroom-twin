// The start page's required fields, checked as the user types or uploads: the brief (long
// enough, within the limit) and the made-up data box. Start stays disabled, with the reason,
// until both are valid. The server checks everything again. No DOM access here.

import { START_FORM } from "./labels.js";
import { BRIEF_MAX_CHARS } from "./state.js";

export const BRIEF_MIN_CHARS = 40; // the same minimum as an uploaded file's text

const number = (n) => n.toLocaleString("en-US");

// What the start page shows: a message under the brief, one under the box, and one line beside
// Start that names exactly what is missing, or says it is ready.
export function startState({ brief = "", confirmed = false, uploadError = "" } = {}) {
  const length = brief.trim().length;
  let briefMessage = "";
  if (uploadError) briefMessage = uploadError;
  else if (length > BRIEF_MAX_CHARS) briefMessage = START_FORM.tooLong(number(length), number(BRIEF_MAX_CHARS));
  else if (length > 0 && length < BRIEF_MIN_CHARS) briefMessage = START_FORM.tooShort(BRIEF_MIN_CHARS - length);
  const confirmMessage = confirmed ? "" : START_FORM.tickBox;
  const missing = [];
  if (length === 0) missing.push(START_FORM.missingBrief);
  else if (length < BRIEF_MIN_CHARS) missing.push(START_FORM.missingLonger);
  else if (length > BRIEF_MAX_CHARS) missing.push(START_FORM.missingShorter);
  if (!confirmed) missing.push(START_FORM.missingConfirm);
  const ready = missing.length === 0;
  return {
    briefMessage,
    confirmMessage,
    ready,
    line: ready ? START_FORM.ready : START_FORM.missing(missing),
  };
}

// After the Brief stage: where the client and the country came from.
export function factsLine(caseFile) {
  if (!caseFile) return "";
  const source = (s) => START_FORM.sources[s] || START_FORM.sources.assumed;
  const client = caseFile.client || "the client";
  const country = caseFile.country || START_FORM.noCountry;
  const clientPart = `Client: ${client} (${source(caseFile.client_source)})`;
  if (countryConflict(caseFile)) {
    return `${clientPart} · Country: ${country} (${START_FORM.chosen}), the brief names ${caseFile.brief_country}`;
  }
  return `${clientPart} · Country: ${country} (${source(caseFile.country_source)})`;
}

// The user chose a country and the brief names another one.
export function countryConflict(caseFile) {
  return Boolean(caseFile && caseFile.country_source === "form" && caseFile.country
    && caseFile.brief_country && caseFile.brief_country !== caseFile.country);
}
