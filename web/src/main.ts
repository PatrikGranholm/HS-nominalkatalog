import "./style.css";
import type MiniSearch from "minisearch";
import { type Box, type Card, type SearchDoc, boxOf, loadBox, loadBoxes, loadCard, loadSearchDocs, thumb } from "./data";
import { FIELDS, buildIndex, fold, queryTerms, search, seeTarget, type Field } from "./search";
import { CardViewer } from "./viewer";

const PAGE = 60;
const $ = <T extends HTMLElement>(sel: string) => document.querySelector<T>(sel)!;
const resultsEl = $<HTMLElement>("#results");
const cardEl = $<HTMLElement>("#card-view");
const mainEl = $<HTMLElement>("#main");
const qInput = $<HTMLInputElement>("#q");
const boxSelect = $<HTMLSelectElement>("#box-filter");
const fieldSelect = $<HTMLSelectElement>("#field-filter");
const fuzzyBox = $<HTMLInputElement>("#fuzzy");
const yearFrom = $<HTMLInputElement>("#year-from");
const yearTo = $<HTMLInputElement>("#year-to");

let boxes: Box[] = [];
let index: MiniSearch<SearchDoc> | null = null;
let docs: SearchDoc[] = [];
const yearsById = new Map<string, [number, number][]>();

/** Does the card have material from the route's year range? */
function inYears(id: string, r: Route): boolean {
  if (!r.from && !r.to) return true;
  const from = r.from ?? 0, to = r.to ?? 9999;
  return (yearsById.get(id) ?? []).some(([a, b]) => a <= to && b >= from);
}

const yearLabel = (r: Route) =>
  r.from && r.to ? ` från ${r.from}–${r.to}` : r.from ? ` från ${r.from} och senare` : r.to ? ` till och med ${r.to}` : "";
let viewer: CardViewer | null = null;

// ---------- utilities ----------

/** Same rule as the search: prefix match only for terms of 3+ characters. */
const matches = (word: string, terms: string[]) =>
  terms.some((t) => word === t || (t.length >= 3 && word.startsWith(t)));

const esc = (s: string) =>
  s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

/** Escape text and wrap words that match (prefix of) a query term in <mark>. */
function highlight(text: string, terms: string[]): string {
  if (!terms.length) return esc(text);
  return text
    .split(/([\p{L}\p{N}]+)/u)
    .map((part, i) => {
      if (i % 2 === 0) return esc(part);
      return matches(fold(part), terms) ? `<mark>${esc(part)}</mark>` : esc(part);
    })
    .join("");
}

const blockHits = (card: Card, terms: string[]) => {
  const hits = new Set<number>();
  (card.blocks ?? []).forEach((b, i) => {
    const words = b[4].split(/[^\p{L}\p{N}]+/u).map(fold);
    if (words.some((w) => matches(w, terms))) hits.add(i);
  });
  return hits;
};

const boxLabel = (n: number) => {
  const b = boxes.find((x) => x.box === n);
  return b ? `Låda ${b.box} (${b.range})` : `Låda ${n}`;
};

const cardTitle = (c: Card) => c.heading || (c.ocr ? "(ingen text)" : "(ej transkriberat än)");

interface Route {
  q: string;
  field: Field;
  exact: boolean; // no near spellings
  from: number | null; // years the material is from
  to: number | null;
  box: number | null;
  card: string | null;
  page: number;
}

function parseHash(): Route {
  const p = new URLSearchParams(location.hash.slice(1));
  const box = Number(p.get("låda") ?? p.get("lada"));
  return {
    q: p.get("q") ?? "",
    exact: p.get("exakt") === "1",
    from: Number(p.get("från")) || null,
    to: Number(p.get("till")) || null,
    field: (p.get("fält") ?? "") in FIELDS ? (p.get("fält") as Field) : "",
    box: Number.isFinite(box) && box > 0 ? box : null,
    card: p.get("kort"),
    page: Math.max(1, Number(p.get("sida")) || 1),
  };
}

function hashFor(r: Partial<Route>): string {
  const p = new URLSearchParams();
  if (r.q) p.set("q", r.q);
  if (r.field) p.set("fält", r.field);
  if (r.exact) p.set("exakt", "1");
  if (r.from) p.set("från", String(r.from));
  if (r.to) p.set("till", String(r.to));
  if (r.box) p.set("låda", String(r.box));
  if (r.page && r.page > 1) p.set("sida", String(r.page));
  if (r.card) p.set("kort", r.card);
  const s = p.toString();
  return s ? `#${s}` : "#";
}

// ---------- views ----------

function renderHome(): void {
  const total = boxes.reduce((n, b) => n + b.cards, 0);
  const done = boxes.reduce((n, b) => n + b.ocr, 0);
  resultsEl.innerHTML = `
    <div class="intro">
      <h1>Sök i kortkatalogen över KB:s handskriftssamling</h1>
      <p>Katalogen består av ${total.toLocaleString("sv")} kort i ${boxes.length} lådor, digitaliserade av Kungliga biblioteket
      och tillgängliga via IIIF. Texten på korten har tolkats automatiskt med
      <a href="https://huggingface.co/lightonai/LightOnOCR-3-0.8B">LightOnOCR-3</a> och kan innehålla fel – kontrollera alltid mot bilden.</p>
      <p class="progress-note">Transkriberat hittills: <strong>${done.toLocaleString("sv")}</strong> av ${total.toLocaleString("sv")} kort.</p>
    </div>
    <h2 class="section-title">Bläddra låda för låda</h2>
    <ol class="box-grid">
      ${boxes
        .map(
          (b) => `<li><a href="${hashFor({ box: b.box })}" class="box-tile${b.ocr ? " has-ocr" : ""}">
            <span class="box-no">${b.box}</span>
            <span class="box-range">${esc(b.range)}</span>
            <span class="box-meta">${b.cards} kort${b.ocr ? ` · ${Math.round((100 * b.ocr) / b.cards)} % sökbart` : ""}</span>
          </a></li>`,
        )
        .join("")}
    </ol>`;
}

function resultItem(c: Card, r: Route, terms: string[]): string {
  const href = hashFor({ ...r, card: c.id });
  const meta = [c.dates, ...(c.shelfmarks ?? []).map((s) => `i: ${s}`)].filter(Boolean).join(" · ");
  const desc = c.description ?? c.text ?? "";
  // Mentioned names that match the query; the description preview may cut them off.
  const named = (c.mentions ?? []).filter((n) => n.split(/[^\p{L}\p{N}]+/u).some((w) => matches(fold(w), terms)));
  return `<li><a class="result${r.card === c.id ? " current" : ""}" href="${href}" data-id="${c.id}">
    <img loading="lazy" src="${thumb(c, 300)}" alt="" width="150" height="${Math.round((150 * c.height) / c.width)}" />
    <span class="result-body">
      <span class="result-heading">${highlight(cardTitle(c), terms)}</span>
      ${meta ? `<span class="result-meta">${highlight(meta, terms)}</span>` : ""}
      ${desc ? `<span class="result-desc">${highlight(desc.slice(0, 220), terms)}</span>` : ""}
      ${named.length ? `<span class="result-named">Nämnd: ${named.map((n) => highlight(n, terms)).join(" ; ")}</span>` : ""}
      <span class="result-loc">${esc(boxLabel(c.box))}, kort ${c.seq}</span>
    </span></a></li>`;
}

function pager(r: Route, total: number): string {
  const pages = Math.ceil(total / PAGE);
  if (pages <= 1) return "";
  const link = (p: number, label: string) =>
    p < 1 || p > pages || p === r.page ? `<span class="disabled">${label}</span>` : `<a href="${hashFor({ ...r, card: null, page: p })}">${label}</a>`;
  return `<nav class="pager" aria-label="Sidor">${link(r.page - 1, "← Föregående")}<span>Sida ${r.page} av ${pages}</span>${link(r.page + 1, "Nästa →")}</nav>`;
}

async function cardsFor(ids: string[]): Promise<Card[]> {
  const byBox = new Map<number, Card[]>();
  await Promise.all([...new Set(ids.map(boxOf))].map(async (b) => byBox.set(b, await loadBox(b))));
  return ids.map((id) => byBox.get(boxOf(id))!.find((c) => c.id === id)!).filter(Boolean);
}

let renderedList = "";

async function renderList(r: Route): Promise<void> {
  const key = JSON.stringify([r.q, r.field, r.exact, r.from, r.to, r.box, r.page]);
  if (key === renderedList) {
    for (const a of resultsEl.querySelectorAll<HTMLAnchorElement>("a.result")) {
      a.classList.toggle("current", a.dataset.id === r.card);
      a.href = hashFor({ ...r, card: a.dataset.id! });
    }
    return;
  }
  renderedList = key;
  const terms = queryTerms(r.q);

  if (r.q || r.from || r.to) {
    if (!index) {
      resultsEl.innerHTML = `<p class="status">Laddar sökindex…</p>`;
      return;
    }
    const prefix = r.box ? String(r.box).padStart(2, "0") + "-" : "";
    const found = r.q
      ? search(index, r.q, r.box ?? undefined, r.field, !r.exact).map((h) => h.id as string)
      : docs.filter((d) => d.id.startsWith(prefix)).map((d) => d.id); // catalogue order
    const hits = found.filter((id) => inYears(id, r)).map((id) => ({ id }));
    const slice = hits.slice((r.page - 1) * PAGE, r.page * PAGE).map((h) => h.id as string);
    const cards = await cardsFor(slice);
    if (renderedList !== key) return;
    resultsEl.innerHTML = `
      <p class="status">${hits.length.toLocaleString("sv")} ${r.q ? `träffar för <strong>${esc(r.q)}</strong>` : "kort"}${yearLabel(r)}${r.field && r.q ? ` i ${FIELDS[r.field].label.toLowerCase()}` : ""}${r.box ? ` i ${esc(boxLabel(r.box))}` : ""}</p>
      ${hits.length ? `<ol class="result-list">${cards.map((c) => resultItem(c, r, terms)).join("")}</ol>` : `<p class="empty">Inga träffar. Prova en kortare sökning eller kontrollera stavningen – OCR-texten kan avvika från kortet.</p>`}
      ${pager(r, hits.length)}`;
  } else if (r.box) {
    const all = await loadBox(r.box);
    if (renderedList !== key) return;
    const b = boxes.find((x) => x.box === r.box);
    const slice = all.slice((r.page - 1) * PAGE, r.page * PAGE);
    resultsEl.innerHTML = `
      <p class="status"><a href="#">Alla lådor</a> › <strong>${esc(boxLabel(r.box))}</strong> · ${all.length} kort
      ${b ? ` · <a href="${b.digitalt}">KB Digitalt</a> · <a href="${b.manifest}">IIIF-manifest</a>` : ""}</p>
      <ol class="result-list">${slice.map((c) => resultItem(c, r, terms)).join("")}</ol>
      ${pager(r, all.length)}`;
  } else {
    renderHome();
  }
}

async function renderCard(r: Route): Promise<void> {
  if (!r.card) {
    cardEl.hidden = true;
    mainEl.classList.remove("has-card");
    return;
  }
  const found = await loadCard(r.card);
  if (!found) {
    cardEl.hidden = false;
    cardEl.innerHTML = `<p class="empty">Kortet ${esc(r.card)} finns inte.</p>`;
    return;
  }
  const { card, cards } = found;
  const terms = queryTerms(r.q);
  const i = cards.indexOf(card);
  const prev = cards[i - 1];
  const next = cards[i + 1];
  const box = boxes.find((b) => b.box === card.box);
  const nn = String(card.box).padStart(2, "0");
  const base = import.meta.env.BASE_URL;
  const nav = (c: Card | undefined, label: string, rel: string) =>
    c ? `<a class="btn" rel="${rel}" href="${hashFor({ ...r, card: c.id })}">${label}</a>` : `<span class="btn disabled">${label}</span>`;

  const fields: [string, string | null | undefined][] = [
    ["Namn", [card.surname, card.forenames].filter(Boolean).join(", ") || null],
    ["Levnadsår", card.dates],
    ["Titel/yrke", card.role],
    ["Finns i", card.shelfmarks?.join(" ; ")],
  ];
  const yearText = card.years?.map(([a, b]) => (a === b ? String(a) : `${a}–${b}`)).join(", ");
  const kinds = { person: "Person", place: "Plats", org: "Organisation", work: "Verk", other: "Ämne/övrigt" };
  const see = card.see?.length
    ? `<dt>Se</dt><dd>${card.see
        .map((ref) => {
          if (!index) return highlight(ref, terms);
          const t = seeTarget(index, ref, card.id);
          return t.hits
            ? `<a href="${hashFor({ q: t.q, field: t.field ?? "" })}" title="Sök ”${esc(t.q)}” (${t.hits} kort)">${highlight(ref, terms)}</a>`
            : highlight(ref, terms);
        })
        .join(" ; ")}</dd>`
    : "";
  const mentions = card.mentions?.length
    ? `<dt>Nämnda personer</dt><dd>${card.mentions
        .map((n) => `<a href="${hashFor({ q: n, field: "person" })}">${highlight(n, terms)}</a>`)
        .join(" ; ")}</dd>`
    : "";

  cardEl.hidden = false;
  mainEl.classList.add("has-card");
  cardEl.innerHTML = `
    <div class="card-toolbar">
      <a class="btn back" href="${hashFor({ ...r, card: null })}">← Tillbaka</a>
      <span class="card-loc">${esc(boxLabel(card.box))}, kort ${card.seq} av ${cards.length}</span>
      <span class="card-nav">${nav(prev, "‹ Föregående", "prev")}${nav(next, "Nästa ›", "next")}</span>
    </div>
    <div class="viewer" id="viewer" role="img" aria-label="Bild av katalogkortet"></div>
    <div class="card-text">
      <h2>${highlight(cardTitle(card), terms)}</h2>
      ${
        card.ocr && !card.guide
          ? `<dl class="fields">${fields
              .filter(([, v]) => v)
              .map(([k, v]) => `<dt>${k}</dt><dd>${highlight(v!, terms)}</dd>`)
              .join("")}${see}${mentions}${yearText ? `<dt>Årtal</dt><dd>${esc(yearText)}</dd>` : ""}${card.kind ? `<dt>Rubriktyp</dt><dd>${kinds[card.kind]}</dd>` : ""}</dl>`
          : ""
      }
      ${
        card.blocks?.length
          ? `<h3>Transkription</h3><div class="transcript">${card.blocks
              .map((b, j) => `<p data-i="${j}">${highlight(b[4], terms)}</p>`)
              .join("")}</div>
             <p class="ocr-note">Automatisk tolkning med ${esc(card.ocr!.model)}. Kontrollera mot bilden.</p>`
          : `<p class="ocr-note">Kortet har inte transkriberats än.</p>`
      }
      <p class="links">
        ${box ? `<a href="${box.digitalt}">Visa lådan i KB Digitalt</a>` : ""}
        <a href="${card.iiif}/full/max/0/default.jpg">Bild i full storlek</a>
        ${box ? `<a href="${box.manifest}">KB:s IIIF-manifest</a>` : ""}
        ${card.ocr ? `<a href="${base}iiif/${nn}/manifest.json">IIIF-manifest med transkription</a>` : ""}
        <a href="https://creativecommons.org/publicdomain/mark/1.0/deed.sv">Public Domain Mark</a>
      </p>
    </div>`;

  viewer?.destroy();
  viewer = new CardViewer(cardEl.querySelector<HTMLElement>("#viewer")!);
  viewer.show(card, blockHits(card, terms));
  for (const p of cardEl.querySelectorAll<HTMLElement>(".transcript p")) {
    p.addEventListener("mouseenter", () => viewer?.focus(Number(p.dataset.i)));
    p.addEventListener("mouseleave", () => viewer?.focus(null));
  }
  resultsEl.querySelector(".current")?.scrollIntoView({ block: "nearest" });
}

async function route(): Promise<void> {
  const r = parseHash();
  if (document.activeElement !== qInput) qInput.value = r.q;
  boxSelect.value = r.box ? String(r.box) : "";
  fieldSelect.value = r.field;
  fuzzyBox.checked = !r.exact;
  if (document.activeElement !== yearFrom) yearFrom.value = r.from ? String(r.from) : "";
  if (document.activeElement !== yearTo) yearTo.value = r.to ? String(r.to) : "";
  document.title = r.card
    ? `Kort ${r.card} – Handskriftssamlingens kortkatalog`
    : r.q
      ? `”${r.q}” – Handskriftssamlingens kortkatalog`
      : "Handskriftssamlingens kortkatalog";
  await Promise.all([renderList(r), renderCard(r)]);
}

// ---------- events ----------

let typing: number | undefined;
function submit(replace: boolean): void {
  const r = parseHash();
  const h = hashFor({
    q: qInput.value.trim(),
    field: fieldSelect.value as Field,
    exact: !fuzzyBox.checked,
    from: Number(yearFrom.value) || null,
    to: Number(yearTo.value) || null,
    box: boxSelect.value ? Number(boxSelect.value) : null,
  });
  if (replace && r.q) history.replaceState(null, "", h);
  else history.pushState(null, "", h);
  void route();
}

$<HTMLFormElement>("#search-form").addEventListener("submit", (e) => {
  e.preventDefault();
  clearTimeout(typing);
  submit(false);
});
qInput.addEventListener("input", () => {
  clearTimeout(typing);
  typing = window.setTimeout(() => submit(true), 250);
});
boxSelect.addEventListener("change", () => submit(false));
fieldSelect.addEventListener("change", () => submit(false));
fuzzyBox.addEventListener("change", () => submit(false));
for (const el of [yearFrom, yearTo]) {
  el.addEventListener("change", () => submit(false));
  el.addEventListener("input", () => {
    clearTimeout(typing);
    // wait for a whole year before searching
    if (!el.value || el.value.length === 4) typing = window.setTimeout(() => submit(true), 400);
  });
}
window.addEventListener("hashchange", () => void route());
document.addEventListener("keydown", (e) => {
  if (!parseHash().card || e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement) return;
  const rel = e.key === "ArrowLeft" ? "prev" : e.key === "ArrowRight" ? "next" : null;
  if (rel) cardEl.querySelector<HTMLAnchorElement>(`a[rel=${rel}]`)?.click();
  if (e.key === "Escape") cardEl.querySelector<HTMLAnchorElement>("a.back")?.click();
});

// ---------- start ----------

(async () => {
  try {
    boxes = await loadBoxes();
  } catch (e) {
    resultsEl.innerHTML = `<p class="empty">Kunde inte ladda katalogdata (${esc(String(e))}).</p>`;
    return;
  }
  boxSelect.insertAdjacentHTML(
    "beforeend",
    boxes.map((b) => `<option value="${b.box}">Låda ${b.box} (${esc(b.range)})</option>`).join(""),
  );
  void route();
  docs = await loadSearchDocs();
  for (const d of docs)
    if (d.y) yearsById.set(d.id, d.y.split(" ").map((s) => s.split("-").map(Number) as [number, number]));
  index = buildIndex(docs);
  renderedList = "";
  void route();
})();
