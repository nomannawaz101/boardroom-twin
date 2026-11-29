// Draws the client proposal (data from clientProposal.js) as a plain document: black text on
// white, one heading per section, plain bullets and two small tables. Every text goes in as a
// text node (guard G12).

import { h } from "./render.js";

function table(data, label) {
  const align = (i) => (data.numeric && data.numeric[i] ? "cd-num" : null);
  return h("table", { class: "cd-table", "aria-label": label },
    h("thead", {}, h("tr", {}, ...data.columns.map((c, i) => h("th", { scope: "col", class: align(i) }, c)))),
    h("tbody", {}, ...data.rows.map((row) => h("tr", {}, ...row.map((cell, i) => h("td", { class: align(i) }, cell))))),
    h("tfoot", {}, h("tr", {}, ...data.total.map((cell, i) => h("td", { class: align(i) }, cell)))));
}

function section(s) {
  const parts = [h("h2", {}, s.heading)];
  if (s.bullets.length) parts.push(h("ul", { class: "cd-list" }, ...s.bullets.map((b) => h("li", {}, b))));
  if (s.table) parts.push(table(s.table, s.heading));
  for (const note of s.notes) parts.push(h("p", { class: "cd-note" }, note));
  if (s.items && s.items.length) {
    parts.push(h("h3", {}, "Items to confirm"), h("ul", { class: "cd-list cd-items" }, ...s.items.map((i) => h("li", {}, i))));
  } else if (s.noItems) {
    parts.push(h("h3", {}, "Items to confirm"), h("p", { class: "cd-note" }, s.noItems));
  }
  return h("section", { class: "cd-sec", "data-section": s.id }, ...parts);
}

export function clientDocument(doc) {
  return h("article", { class: "client-doc" },
    h("header", { class: "cd-head" }, h("strong", { class: "cd-firm" }, doc.firm), h("span", { class: "cd-status" }, doc.status)),
    h("h1", { class: "cd-title" }, doc.title),
    h("p", { class: "cd-date" }, doc.date),
    ...doc.sections.map(section));
}
