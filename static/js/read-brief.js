// "Read from your brief": what code finds in the brief text before any stage (a labelled client
// line and the first country named), from /api/read-brief. No model call, nothing kept.

import { READ_LINE } from "./labels.js";

export const READ_URL = "/api/read-brief";
export const READ_DELAY_MS = 600; // after the last keystroke

export async function readBriefFacts(brief) {
  try {
    const response = await fetch(READ_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ brief }),
    });
    if (!response.ok) return null;
    const data = await response.json();
    return { client: data.client || "", country: data.country || "", listed: Boolean(data.listed) };
  } catch {
    return null;
  }
}

const withThe = (country) => (READ_LINE.needsThe.includes(country) ? `the ${country}` : country);

// The line under the brief box, and whether it shows a conflict with a country the user chose
// (a value the user picked, not one a sample or this line filled in).
export function readLine(found, chosen = { country: "", auto: false }) {
  if (!found) return { text: "", conflict: false };
  const userCountry = !chosen.auto && chosen.country && chosen.country !== "other" ? chosen.country : "";
  if (userCountry && found.country && found.country !== userCountry) {
    return { text: READ_LINE.conflict(userCountry, withThe(found.country)), conflict: true };
  }
  const client = found.client ? READ_LINE.client(found.client) : READ_LINE.noClient;
  const country = found.country ? READ_LINE.country(found.country) : READ_LINE.noCountry;
  const change = found.client || found.country ? READ_LINE.change : "";
  return { text: `${READ_LINE.prefix} ${client} · ${country}${change}`, conflict: false };
}

// What the Client and Country controls should become: only an empty or automatically filled
// control takes the brief's value; a value the user chose stays.
export function fillsFrom(found, client, country) {
  const out = {};
  if (!found) return out;
  if (found.client && (!client.value || client.auto)) out.client = found.client;
  if (found.country && (!country.value || country.auto)) out.country = found.listed ? found.country : "other";
  return out;
}
