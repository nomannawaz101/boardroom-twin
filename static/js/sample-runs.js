// The recorded sample runs a visitor can choose from on the start page (/api/samples). Every
// title, story, client, country and verdict comes from data/samples/index.json; nothing here
// knows a sample by name. Choosing one replays it; it never fills the Client or Country fields.

import { h } from "./render.js";
import { SAMPLE_RUNS } from "./labels.js";

// Only what the card shows: anything malformed is left out rather than half drawn.
export function usableSamples(data) {
  const list = data && Array.isArray(data.samples) ? data.samples : [];
  return list.filter((s) => s && typeof s.id === "string" && s.id && typeof s.title === "string" && s.title);
}

export function sampleRunCard(sample, onChoose) {
  const where = sample.country ? SAMPLE_RUNS.where(sample.client, sample.country) : sample.client;
  const button = h("button", { type: "button", class: "run-card", "data-sample": sample.id },
    h("span", { class: "run-card-title" }, sample.title),
    h("span", { class: "run-card-story" }, sample.story),
    h("span", { class: "run-card-meta" },
      h("span", { class: "run-card-where" }, where),
      h("span", { class: "pill pill-none run-card-verdict" }, SAMPLE_RUNS.verdict(sample.verdict))),
    h("span", { class: "run-card-note" }, SAMPLE_RUNS.note));
  button.addEventListener("click", () => onChoose(sample.id));
  return h("li", {}, button);
}

export function sampleRunCards(samples, onChoose) {
  return samples.map((s) => sampleRunCard(s, onChoose));
}

// The address of one sample's replay: the id travels as a query value, never as a path.
export function sampleUrl(id) {
  return id ? `/api/sample?id=${encodeURIComponent(id)}` : "/api/sample";
}
