import "./style.css";
import type MiniSearch from "minisearch";
import { correctionLink } from "./correction-form";
import { type Authority, type Box, type Card, type SearchDoc, boxOf, loadBox, loadBoxes, loadCard, loadSearchDocs, thumb } from "./data";
import { FIELDS, buildIndex, fold, hasPhrase, marksFor, phraseWord, phrases, search, seeTarget, type Field, type Marks } from "./search";
import { CardViewer } from "./viewer";
import { type Suggestion, type Without, initPanel, pillsFor, renderPills, suggest } from "./qualifiers";
import { CLASS_LABELS, COLLECTIONS, OLD_COLLECTIONS, SERIES_LABELS, FACETS, LINK_VALUES, SIGNUM_ORDER, type Counts, type FacetKey, type Selected, applyFacets, facetSep, shelfValues, splitFacet, valueLabel, valuesOf } from "./facets";

const PAGE = 60;
const $ = <T extends HTMLElement>(sel: string) => document.querySelector<T>(sel)!;
const resultsEl = $<HTMLElement>("#results");
const facetsEl = $<HTMLElement>("#facets");
const cardEl = $<HTMLElement>("#card-view");
const mainEl = $<HTMLElement>("#main");
const qInput = $<HTMLInputElement>("#q");
const fuzzySwitch = $<HTMLButtonElement>("#fuzzy");
const pillsEl = $<HTMLElement>("#pills");

let boxes: Box[] = [];
let index: MiniSearch<SearchDoc> | null = null;
let docs: SearchDoc[] = [];
const yearsById = new Map<string, [number, number][]>();
const facetValues = new Map<string, Record<FacetKey, string[]>>();
let catalogue: Counts | null = null; // facet counts over all cards, for suggestions
const noFacets = () => Object.fromEntries(FACETS.map(({ key }) => [key, []])) as unknown as Selected;
const anyFacet = (r: Route) => FACETS.some(({ key }) => r.facets[key].length);

/** Does the card have material from the route's year range? */
function inYears(id: string, r: Route): boolean {
  if (!r.from && !r.to) return true;
  const from = r.from ?? 0, to = r.to ?? 9999;
  return (yearsById.get(id) ?? []).some(([a, b]) => a <= to && b >= from);
}

const yearLabel = (r: Route) =>
  r.from && r.to ? ` från ${r.from}–${r.to}` : r.from ? ` från ${r.from} och senare` : r.to ? ` till och med ${r.to}` : "";
let viewer: CardViewer | null = null;

/** KB's official search service for the catalogue; this app complements it. */
const OFFICIAL = "https://kortkataloger.kb.se/hsnominal/";

// ---------- utilities ----------

/** Same rule as the search: prefix match only for terms of 3+ characters. */
const matches = (word: string, terms: string[]) =>
  terms.some((t) => word === t || (t.length >= 3 && word.startsWith(t)));

/** Links to a person's records in authority files, the ones that exist. */
function authorityLinks(a: Authority | undefined): string {
  if (!a) return "";
  const links: [string | undefined, string, string][] = [
    [a.libris, "Libris", `https://libris.kb.se/${a.libris}`],
    [a.wikidata, "Wikidata", `https://www.wikidata.org/wiki/${a.wikidata}`],
    [a.sbl, "SBL", `https://sok.riksarkivet.se/sbl/Presentation.aspx?id=${a.sbl}`],
    [a.viaf, "VIAF", `https://viaf.org/viaf/${a.viaf}`],
  ];
  return links
    .filter(([id]) => id)
    .map(([, label, url]) => `<a class="decoration-1 underline-offset-[0.2em] not-first:before:mx-[0.45em] not-first:before:inline-block not-first:before:text-subtle not-first:before:content-['·']" href="${esc(url)}" ${NEW_TAB}>${label}</a>`)
    .join("");
}

const esc = (s: string) =>
  s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

/** Escape text and wrap in <mark> the words that match (the start of) a
 * query word, and each phrase where it stands whole, as one span. */
function highlight(text: string, m: Marks): string {
  if (!m.words.length && !m.phrases.length) return esc(text);
  const parts = text.split(/([\p{L}\p{N}]+)/u); // words at the odd places
  const n = (parts.length - 1) / 2;
  const word = (k: number) => fold(parts[2 * k + 1]);
  // the phrases' spans, as the last word of a span starting at a word
  const spans = new Map<number, number>();
  for (const p of m.phrases)
    for (let k = 0; k + p.words.length <= n; k++)
      if (p.words.every((_, j) => phraseWord(p, j, word(k + j)))) spans.set(k, Math.max(spans.get(k) ?? -1, k + p.words.length - 1));
  let out = esc(parts[0]);
  for (let k = 0; k < n; k++) {
    if (spans.has(k)) {
      // overlapping phrases make one span
      let last = spans.get(k)!;
      for (let i = k + 1; i <= last; i++) last = Math.max(last, spans.get(i) ?? -1);
      out += `<mark>${esc(parts.slice(2 * k + 1, 2 * last + 2).join(""))}</mark>${esc(parts[2 * last + 2])}`;
      k = last;
      continue;
    }
    const w = parts[2 * k + 1];
    out += (matches(word(k), m.words) ? `<mark>${esc(w)}</mark>` : esc(w)) + esc(parts[2 * k + 2]);
  }
  return out;
}

/** Does the text have something to mark? */
const marked = (text: string, m: Marks) =>
  text.split(/[^\p{L}\p{N}]+/u).some((w) => matches(fold(w), m.words)) || m.phrases.some((p) => hasPhrase(text, p));

const blockHits = (card: Card, m: Marks) => {
  const hits = new Set<number>();
  (card.blocks ?? []).forEach((b, i) => {
    if (marked(b[4], m)) hits.add(i);
  });
  return hits;
};

const boxLabel = (n: number) => {
  const b = boxes.find((x) => x.box === n);
  return b ? `Låda ${b.box} (${b.range})` : `Låda ${n}`;
};

const cardTitle = (c: Card) => c.heading || (c.ocr ? "(ingen text)" : "(ej transkriberat än)");

// as Libris's sort-select (lxlviewer, SearchResultSort.svelte), and as in
// HS-realkatalog, with Katalogordning, the order of the boxes and their cards
type ResultSort = "relevans" | "katalog" | "az" | "za" | "signum" | "nyast" | "aldst";
const RESULT_SORTS: [ResultSort, string][] = [
  ["relevans", "Relevans"],
  ["katalog", "Katalogordning"],
  ["az", "A–Ö"],
  ["za", "Ö–A"],
  ["signum", "Signum"],
  ["nyast", "Nyast (årtal)"],
  ["aldst", "Äldst (årtal)"],
];

interface Route {
  q: string;
  field: Field;
  exact: boolean; // no near spellings
  from: number | null; // years the material is from
  to: number | null;
  box: number | null;
  facets: Selected; // chosen facet values
  card: string | null;
  sort: ResultSort | null; // null: the default, relevance for a search, otherwise the catalogue's order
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
    facets: Object.fromEntries(FACETS.map(({ key }) => [key, splitFacet(key, p.get(key) ?? "")])) as Selected,
    card: p.get("kort"),
    sort: RESULT_SORTS.some(([v]) => v === p.get("sort")) ? (p.get("sort") as ResultSort) : null,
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
  for (const { key } of FACETS) if (r.facets?.[key].length) p.set(key, r.facets[key].join(facetSep(key)));
  if (r.sort) p.set("sort", r.sort);
  if (r.page && r.page > 1) p.set("sida", String(r.page));
  if (r.card) p.set("kort", r.card);
  const s = p.toString();
  return s ? `#${s}` : "#";
}

// ---------- views ----------

// Tailwind classes used in more than one place. Tailwind finds classes by
// reading the source, so they are always whole strings, never pieced together.
// group-data-card/layout: <main> has data-card while a card is open.
const RESULTS = "max-w-5xl divide-y divide-line border-b border-line";
// 48px high, as the Filter row beside it, so their lines meet
const STATUS = "m-0 min-h-12 border-b border-line px-4 pt-3.5 pb-3.25 text-sm leading-5 lg:px-6"; // "33 träffar för …"
// the same with a sort menu at its end
const STATUS_ROW = "flex min-h-12 flex-wrap items-center gap-x-4 gap-y-1 border-b border-line px-4 py-2 text-sm leading-5 lg:px-6";
const BADGE = "min-w-4.5 rounded-full bg-accent px-1.5 text-center text-2xs text-on-accent";

/** How many filters are chosen: facet values, the box and the years. */
const filterCount = (r: Route) =>
  FACETS.reduce((n, { key }) => n + r.facets[key].length, 0) + (r.box ? 1 : 0) + (r.from || r.to ? 1 : 0);

/** Brings the filter column back on large screens, where folding it hides it
 * entirely: a row of its own over the results with a square button, as
 * Libris's expand-leading-pane button. Shown only while the column is folded.
 * The number of chosen filters sits on the button's corner. */
const filtersButton = (r: Route) => {
  const n = filterCount(r);
  const label = `Visa filter${n ? ` (${n} valda)` : ""}`;
  return `<div class="hidden h-12 items-center border-b border-line px-3 lg:group-has-[details[data-id=panel]:not([open])]/layout:flex">
    <button type="button" data-show-filters aria-controls="facets" aria-label="${label}" title="${label}"
      class="relative flex size-8 items-center justify-center rounded border border-line-strong text-subtle transition-colors hover:bg-hover hover:text-body">
      <svg class="size-4" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" aria-hidden="true"><rect x="2" y="3" width="12" height="10" rx="1.5"/><path d="M6 3v10"/></svg>
      ${n ? `<span class="absolute -top-1.5 -right-1.5 ${BADGE} leading-4" aria-hidden="true">${n}</span>` : ""}
    </button>
  </div>`;
};
const EMPTY = "m-0 px-4 py-8 text-subtle lg:px-6";
const NOTE = "text-2xs text-subtle"; // small print under the card's text
const BTN = "inline-flex min-h-8 items-center justify-center gap-1 rounded border border-line-strong bg-page px-2.5 py-1.5 text-xs font-medium text-body no-underline transition-colors hover:bg-hover hover:no-underline";
const BTN_OFF = "inline-flex min-h-8 items-center justify-center gap-1 rounded border border-line bg-paper px-2.5 py-1.5 text-xs font-medium text-subtle";
// links out, as rounded pills with an arrow
const PILL = "inline-flex items-center gap-1.5 rounded-full border border-line-strong px-3 py-1 text-xs font-medium text-body no-underline transition-colors hover:bg-hover hover:no-underline";
const LINK = `<svg class="size-3.5 text-subtle" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" aria-hidden="true"><path d="M6.5 9.5a3 3 0 0 0 4.2 0l2.3-2.3a3 3 0 0 0-4.2-4.2l-.8.8M9.5 6.5a3 3 0 0 0-4.2 0L3 8.8a3 3 0 0 0 4.2 4.2l.8-.8"/></svg>`;
// links to other sites open in a new tab
const NEW_TAB = `target="_blank" rel="noopener"`;
const EXT = `<svg class="size-3 text-subtle" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" aria-hidden="true"><path d="M7 1.5h3.5V5M10.5 1.5 5.5 6.5M9 7.5V10a.5.5 0 0 1-.5.5h-6.5a.5.5 0 0 1-.5-.5V3.5a.5.5 0 0 1 .5-.5H4.5"/></svg>`;
// facet panel: the top sections, and the volume and series lists inside them
const FACET_LIST = "px-2 pb-1";
const SUB_LIST = "pb-1 pl-6";
const FACET_NOTE = "m-0 px-4 py-2 text-xs text-subtle";
const SUB_NOTE = "m-0 py-1 pr-4 pl-12 text-2xs text-subtle";
const VOL_TOOLS = "mt-1 mr-3 mb-1.5 ml-10 flex flex-wrap items-center gap-2";
const FACET_FILTER = "form-input h-8 min-w-0 flex-[1_1_8em] rounded border-line-strong bg-page px-2 text-xs text-body focus:border-accent focus:ring-accent";
// a chevron that turns when its <details> opens: it sits in that details' <summary>
const CHEVRON = `<svg class="size-4 shrink-0 text-subtle transition-transform [[open]>summary>&]:rotate-180" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>`;
const CHEVRON_SIDE = `<svg class="size-3.5 shrink-0 transition-transform [[open]>summary>&]:rotate-90" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 4 4 4-4 4"/></svg>`;

// ---------- the order of the hits ----------

/** The order in use: relevance only for a search with words. */
const sortOf = (r: Route): ResultSort =>
  r.sort === "relevans" && !r.q.trim() ? "katalog" : r.sort ?? (r.q.trim() ? "relevans" : "katalog");
const catalogueOrder = new Map<string, number>(); // search.json is in box and card order
const headingById = new Map<string, string>();
const docById = new Map<string, SearchDoc>();

/** The cards with every phrase of the query, each phrase within one field. */
function withPhrases(ids: string[], r: Route): string[] {
  const ps = r.field === "signum" ? [] : phrases(r.q);
  if (!ps.length) return ids;
  const fields = (d: SearchDoc) => [d.h, d.s, d.d, d.m, d.n, d.t];
  return ids.filter((id) => {
    const d = docById.get(id);
    return d && ps.every((p) => fields(d).some((f) => f && hasPhrase(f, p)));
  });
}
const collator = new Intl.Collator("sv");
const titleKey = (t: string | null | undefined) => (t ?? "").replace(/^[^\p{L}\p{N}]+/u, ""); // "[Achlek, Carl]" by A

/** A Signum class's place: Autografsamlingen and the other classes before the
 * letters (negative), the letters A-Ö (0), then the named classes in their order. */
function classRank(name: string): number {
  const first = SIGNUM_ORDER.first.indexOf(name);
  const last = SIGNUM_ORDER.last.indexOf(name);
  return first >= 0 ? first - SIGNUM_ORDER.first.length : last + 1;
}
/** Where a shelfmark goes in the Signum order: its class, then its most specific
 * value in the filter (volume, series or class), then, within a volume, the
 * shelfmark as written ("L 97:3:11" before "L 97:5"). Without a volume the
 * spelling is the OCR's ("Autogr.", "Autografsaml"), so it is left out. */
type SignumKey = [rank: number, cls: string, value: string, shelfmark: string];
function signumKey(shelfmark: string): SignumKey | undefined {
  const vs = shelfValues(shelfmark);
  const cls = vs.find((v) => v.startsWith("k:"));
  if (!cls) return undefined;
  const value = vs.find((v) => v.startsWith("v:")) ?? vs.find((v) => v.startsWith("s:")) ?? cls;
  return [classRank(cls.slice(2)), cls.slice(2), value.slice(2), value.startsWith("v:") ? shelfmark : ""];
}
const shelfCompare = (a: string, b: string) => volumeKey(a).localeCompare(volumeKey(b), "sv", { numeric: true });
const compareSignum = (a: SignumKey, b: SignumKey) =>
  a[0] - b[0] || a[1].localeCompare(b[1], "sv") || shelfCompare(a[2], b[2]) || shelfCompare(a[3], b[3]);
/** A card's first shelfmark in the Signum order, from its shelfmarks; cached by the list's text. */
const signumKeys = new Map<string, SignumKey | null>();
function firstSignum(shelfmarks: string[] | undefined): SignumKey | undefined {
  if (!shelfmarks?.length) return undefined;
  const id = shelfmarks.join(" ; ");
  let key = signumKeys.get(id);
  if (key === undefined) {
    const keys = shelfmarks.map(signumKey).filter((k): k is SignumKey => !!k);
    key = keys.length ? keys.reduce((a, b) => (compareSignum(b, a) < 0 ? b : a)) : null;
    signumKeys.set(id, key);
  }
  return key ?? undefined;
}

/** What an item (a card, or its id) is sorted by. */
interface SortKeys<T> {
  pos: (x: T) => number; // its place in the catalogue
  title: (x: T) => string | null | undefined;
  years: (x: T) => [number, number][] | undefined;
  shelfmarks: (x: T) => string[] | undefined;
}
/** Items in an order other than relevance. */
function sortBy<T>(items: T[], sort: Exclude<ResultSort, "relevans">, k: SortKeys<T>): T[] {
  if (sort === "katalog") return [...items].sort((a, b) => k.pos(a) - k.pos(b));
  const first = (x: T) => {
    const ys = k.years(x);
    return ys?.length ? Math.min(...ys.map((y) => y[0])) : undefined;
  };
  const last = (x: T) => {
    const ys = k.years(x);
    return ys?.length ? Math.max(...ys.map((y) => y[1])) : undefined;
  };
  // cards without a year come last, in the catalogue's order
  const by = (key: (x: T) => number | undefined, dir: 1 | -1) => (a: T, b: T) => {
    const [x, y] = [key(a), key(b)];
    return x === undefined || y === undefined
      ? Number(x === undefined) - Number(y === undefined) || k.pos(a) - k.pos(b)
      : (x - y) * dir || k.pos(a) - k.pos(b);
  };
  // by heading; after them headings starting with a digit, and last cards without one
  const group = (t: string) => (!t ? 2 : /^\p{N}/u.test(t) ? 1 : 0);
  const byTitle = (dir: 1 | -1) => (a: T, b: T) => {
    const [x, y] = [titleKey(k.title(a)), titleKey(k.title(b))];
    return group(x) - group(y) || collator.compare(x, y) * dir || k.pos(a) - k.pos(b);
  };
  // by the first signum in the Signum filter's order; cards without one last
  const bySignum = (a: T, b: T) => {
    const [x, y] = [firstSignum(k.shelfmarks(a)), firstSignum(k.shelfmarks(b))];
    return !x || !y ? Number(!x) - Number(!y) || k.pos(a) - k.pos(b) : compareSignum(x, y) || k.pos(a) - k.pos(b);
  };
  const cmp = { aldst: by(first, 1), nyast: by(last, -1), az: byTitle(1), za: byTitle(-1), signum: bySignum };
  return [...items].sort(cmp[sort]);
}
/** The ids of the hits in the route's order. */
function sortIds(ids: string[], r: Route): string[] {
  const sort = sortOf(r);
  if (sort === "relevans") return ids;
  return sortBy(ids, sort, {
    pos: (id) => catalogueOrder.get(id) ?? 0,
    title: (id) => headingById.get(id),
    years: (id) => yearsById.get(id),
    shelfmarks: (id) => docById.get(id)?.m?.split(" ; "),
  });
}
/** A box's cards in the route's order. */
function sortCards(cards: Card[], r: Route): Card[] {
  const sort = sortOf(r);
  if (sort === "relevans" || sort === "katalog") return cards;
  return sortBy(cards, sort, { pos: (c) => c.seq, title: (c) => c.heading, years: (c) => c.years, shelfmarks: (c) => c.shelfmarks });
}
/** The sort menu beside the number of hits, as Libris's: a native select
 * looking like a button, its label shown when there is room. */
const SORT_ICON = `<svg class="size-3.5" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3.5 2.5v11M1.5 11.5l2 2 2-2M7.5 4h7M7.5 7.5h5M7.5 11h3"/></svg>`;
const SELECT_CHEVRON = `<svg class="size-4 shrink-0" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>`;
const sortSelect = (r: Route) => `<div class="flex items-center gap-2">
    <label for="result-sort" class="sr-only text-xs text-subtle sm:not-sr-only">Sortering:</label>
    <div class="relative">
      <span class="pointer-events-none absolute inset-y-0 left-2 flex items-center text-subtle">${SORT_ICON}</span>
      <select id="result-sort" data-result-sort class="h-8 cursor-pointer appearance-none rounded border border-line-strong bg-page bg-none py-0 pr-7 pl-7 text-xs font-medium text-body transition-colors hover:bg-hover focus:border-accent focus:ring-accent">${RESULT_SORTS.filter(
        ([v]) => v !== "relevans" || r.q.trim(),
      )
        .map(([v, label]) => `<option value="${v}"${sortOf(r) === v ? " selected" : ""}>${label}</option>`)
        .join("")}</select>
      <span class="pointer-events-none absolute inset-y-0 right-1.5 flex items-center text-subtle">${SELECT_CHEVRON}</span>
    </div>
  </div>`;

function renderHome(r: Route): void {
  const total = boxes.reduce((n, b) => n + b.cards, 0);
  resultsEl.innerHTML = `
    ${filtersButton(r)}
    <div class="px-4 py-6 lg:px-8 lg:py-8">
      <div class="max-w-2xl">
        <h1 class="mt-2 mb-4 font-serif text-3xl font-medium tracking-tight text-balance">Sök i kortkatalogen över KB:s handskriftssamling</h1>
        <p class="my-3 leading-relaxed">Katalogen består av ${total.toLocaleString("sv")} kort i ${boxes.length} lådor, digitaliserade av Kungliga biblioteket
        och tillgängliga via IIIF. Texten på korten har tolkats automatiskt med
        <a href="https://huggingface.co/lightonai/LightOnOCR-3-0.8B" ${NEW_TAB}>LightOnOCR-3</a> och kan innehålla fel – kontrollera alltid mot bilden.</p>
        <p class="my-3 leading-relaxed">Den här tjänsten är ett komplement till KB:s officiella söktjänst för katalogen,
        <a href="${OFFICIAL}" ${NEW_TAB}>HS nominalkatalog på kortkataloger.kb.se</a>.</p>
      </div>
      <h2 class="mt-10 mb-4 font-serif text-xl font-medium">Bläddra låda för låda</h2>
      <ol class="grid grid-cols-[repeat(auto-fill,minmax(200px,1fr))] gap-3">
        ${boxes
          .map(
            (b) => `<li><a href="${hashFor({ box: b.box })}" class="grid grid-cols-[auto_1fr] items-baseline gap-x-3 gap-y-0.5 rounded-md border border-line bg-page px-3.5 py-3 text-body no-underline transition-colors hover:border-appbar-line hover:bg-hover hover:no-underline">
              <span class="row-span-2 min-w-[2ch] text-right font-serif text-2xl leading-none font-medium text-brand">${b.box}</span>
              <span class="text-sm font-medium">${esc(b.range)}</span>
              <span class="text-2xs ${b.ocr ? "text-brand" : "text-subtle"}">${b.cards} kort</span>
            </a></li>`,
          )
          .join("")}
      </ol>
      <p class="mt-10 mb-0 text-xs text-subtle">Version ${esc(import.meta.env.VITE_APP_VERSION)} ·
        <a href="andringar.html">Vad är nytt?</a></p>
    </div>`;
}

const setCurrent = (a: HTMLElement, on: boolean) => (on ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current"));

/** One row in the list, as in Libris: where it is, the heading, then details. */
function resultItem(c: Card, r: Route, terms: Marks): string {
  const href = hashFor({ ...r, card: c.id });
  const meta = [c.dates, ...(c.shelfmarks ?? []).map((s) => `i: ${s}`)].filter(Boolean).join(" · ");
  const desc = c.description ?? c.text ?? "";
  // Mentioned names that match the query; the description preview may cut them off.
  const named = (c.mentions ?? []).filter((n) => marked(n, terms));
  return `<li><a class="group/result flex gap-4 px-4 py-4 text-body no-underline transition-colors hover:bg-aside hover:no-underline lg:px-6 aria-[current=true]:bg-hover aria-[current=true]:shadow-[inset_3px_0_0_var(--color-appbar-line)]" href="${href}" data-id="${c.id}"${r.card === c.id ? ` aria-current="true"` : ""}>
    <span class="w-32 flex-none self-start rounded-sm bg-paper p-1.5 max-lg:w-20 group-data-card/layout:w-20">
      <img class="h-auto w-full rounded-xs" loading="lazy" src="${thumb(c, 300)}" alt="" width="150" height="${Math.round((150 * c.height) / c.width)}" />
    </span>
    <span class="flex min-w-0 flex-col gap-1">
      <span class="text-2xs text-subtle">${esc(boxLabel(c.box))} · kort ${c.seq}</span>
      <span class="leading-snug font-medium group-hover/result:underline">${highlight(cardTitle(c), terms)}</span>
      ${meta ? `<span class="text-xs font-medium">${highlight(meta, terms)}</span>` : ""}
      ${desc ? `<span class="line-clamp-2 text-sm text-subtle group-data-card/layout:hidden">${highlight(desc.slice(0, 220), terms)}</span>` : ""}
      ${named.length ? `<span class="text-xs">Nämnd: ${named.map((n) => highlight(n, terms)).join(" ; ")}</span>` : ""}
    </span></a></li>`;
}

// Which <details> in the facet panel are open, kept across re-renders.
const openFacets = new Set<string>(["panel", "typ", "sekel", "signum", "lank"]);
try {
  const saved = localStorage.getItem("facets-open");
  if (saved) for (const x of JSON.parse(saved) as string[]) openFacets.add(x);
  if (localStorage.getItem("facets-closed") === "1" || matchMedia("(width < 64rem)").matches) openFacets.delete("panel");
} catch {
  /* storage unavailable: defaults */
}
// Volume lists are long, so a closed one is left empty and built when opened;
// its search box only redraws the rows under it.
const lazyBodies = new Map<string, () => string>();
const volumeRows = new Map<string, (q: string) => string>();
const volumeQuery = new Map<string, string>();
// Volumes by number of cards, or in their own order; one choice for all lists.
let volumeOrder: "count" | "number" = "count";
try {
  if (localStorage.getItem("facets-volume-order") === "number") volumeOrder = "number";
} catch {
  /* storage unavailable: default */
}
const ROMAN: Record<string, number> = { I: 1, V: 5, X: 10, L: 50, C: 100 };
const roman = (s: string) =>
  [...s].reduce((n, c, i) => n + (ROMAN[c] < (ROMAN[s[i + 1]] ?? 0) ? -ROMAN[c] : ROMAN[c]), 0);
/** Shelfmark order: numbers by value, and the Roman numerals inside a name
 * too ("Engestr. B.IV.1" before "B.IX.1"), not a series letter ("C.XII"). */
const volumeKey = (v: string) => v.replace(/(?<=\.)(?=[IVXLC])(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})(?=\.|$)/g, (m) => String(roman(m)));
const naturalOrder = (a: [string, number], b: [string, number]) =>
  volumeKey(a[0]).localeCompare(volumeKey(b[0]), "sv", { numeric: true });
facetsEl.addEventListener(
  "toggle",
  (e) => {
    const d = e.target as HTMLDetailsElement;
    if (!d.dataset.id) return;
    if (d.open && d.dataset.lazy) {
      d.insertAdjacentHTML("beforeend", lazyBodies.get(d.dataset.id)?.() ?? "");
      delete d.dataset.lazy;
    }
    if (d.open) openFacets.add(d.dataset.id);
    else openFacets.delete(d.dataset.id);
    // folding hides the column on large screens: keep focus on the way back
    if (d.dataset.id === "panel" && !d.open && facetsEl.contains(document.activeElement) && matchMedia("(width >= 64rem)").matches)
      resultsEl.querySelector<HTMLElement>("[data-show-filters]")?.focus();
    try {
      localStorage.setItem("facets-closed", openFacets.has("panel") ? "0" : "1");
    } catch {
      /* ignore */
    }
  },
  true,
);
const redrawVolumes = (d: HTMLElement) => {
  const id = d.dataset.id!;
  const rows = d.querySelector("[data-rows]");
  if (rows) rows.innerHTML = volumeRows.get(id)?.(volumeQuery.get(id) ?? "") ?? "";
  for (const b of d.querySelectorAll<HTMLElement>("[data-order]")) b.setAttribute("aria-pressed", String(b.dataset.order === volumeOrder));
};
// "Länk till posten": a click copies the card's own address, without the
// search; ctrl-, cmd- or middle-click opens it as any link does
cardEl.addEventListener("click", (e) => {
  const a = (e.target as HTMLElement).closest<HTMLAnchorElement>("a[data-permalink]");
  if (!a || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  const label = a.querySelector<HTMLElement>("[data-label]")!;
  navigator.clipboard.writeText(a.href).then(
    () => {
      label.textContent = "Länken kopierad";
      setTimeout(() => (label.textContent = "Länk till posten"), 2000);
    },
    () => (location.href = a.href), // no clipboard: go to the address, to copy it from there
  );
});

// the sort menu over the hits; a new order starts on the first page
resultsEl.addEventListener("change", (e) => {
  const el = e.target as HTMLSelectElement;
  if (!el.matches("select[data-result-sort]")) return;
  const r = parseHash();
  // the default order is left out of the address
  const sort = el.value === (r.q.trim() ? "relevans" : "katalog") ? null : (el.value as ResultSort);
  history.pushState(null, "", hashFor({ ...r, sort, page: 1 }));
  void route();
});

// "Filter" over the results: unfold the column again and go to it
resultsEl.addEventListener("click", (e) => {
  if (!(e.target as HTMLElement).closest("[data-show-filters]")) return;
  const d = facetsEl.querySelector<HTMLDetailsElement>("details[data-id=panel]");
  if (!d) return;
  d.open = true;
  d.querySelector("summary")?.focus();
});
// the years in the Tid section, taken on Enter or when the field is left
const takeYears = () => {
  const val = (w: string) => Number(facetsEl.querySelector<HTMLInputElement>(`[data-year=${w}]`)?.value) || null;
  const r = parseHash();
  let [from, to] = [val("from"), val("to")];
  if (from && to && from > to) [from, to] = [to, from];
  if (from === r.from && to === r.to) return;
  history.pushState(null, "", hashFor({ ...r, from, to, card: null, page: 1 }));
  void route();
};
facetsEl.addEventListener("change", (e) => {
  if ((e.target as HTMLElement).dataset.year) takeYears();
});
facetsEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.target as HTMLElement).dataset.year) takeYears();
});
facetsEl.addEventListener("input", (e) => {
  const el = e.target as HTMLInputElement;
  const d = el.closest<HTMLElement>("details");
  if (!el.dataset.for || !d) return;
  volumeQuery.set(el.dataset.for, el.value);
  redrawVolumes(d);
});
facetsEl.addEventListener("click", (e) => {
  const b = (e.target as HTMLElement).closest<HTMLElement>("[data-order]");
  if (!b) return;
  volumeOrder = b.dataset.order === "number" ? "number" : "count";
  try {
    localStorage.setItem("facets-volume-order", volumeOrder);
  } catch {
    /* ignore */
  }
  for (const d of facetsEl.querySelectorAll<HTMLElement>("details[data-id^='v']:not([data-lazy])")) redrawVolumes(d);
});

// The order of each section's rows, chosen with its sort button as in Libris.
// Each starts in the order it always had; the shelfmark tree keeps its own.
type SortOrder = "most" | "least" | "az" | "za";
const SORTS: [SortOrder, string][] = [["most", "Flest träffar"], ["least", "Minst träffar"], ["az", "A–Ö"], ["za", "Ö–A"]];
const SORT_DEFAULTS: Record<string, SortOrder> = { typ: "most", sekel: "az", lada: "az", person: "most", titel: "most" };
const facetSort: Record<string, SortOrder> = { ...SORT_DEFAULTS };
try {
  const saved = JSON.parse(localStorage.getItem("facets-sort") ?? "{}") as Record<string, string>;
  for (const [id, o] of Object.entries(saved))
    if (id in SORT_DEFAULTS && SORTS.some(([x]) => x === o)) facetSort[id] = o as SortOrder;
} catch {
  /* storage unavailable or spoiled: defaults */
}
let redrawFacets = () => {};

const sortMenus = () => facetsEl.querySelectorAll<HTMLElement>("[data-sort-menu]:not([hidden])");
function closeSortMenus(): void {
  for (const m of sortMenus()) {
    m.hidden = true;
    m.previousElementSibling?.setAttribute("aria-expanded", "false");
  }
}
// the sort button and its menu sit in a section's summary: keep clicks on
// them from folding the section
facetsEl.addEventListener("click", (e) => {
  const t = e.target as HTMLElement;
  if (!t.closest("[data-sort-wrap]")) return;
  e.preventDefault();
  const toggle = t.closest<HTMLElement>("[data-sort-toggle]");
  if (toggle) {
    const menu = toggle.nextElementSibling as HTMLElement;
    const opening = menu.hidden;
    closeSortMenus();
    if (opening) {
      menu.hidden = false;
      toggle.setAttribute("aria-expanded", "true");
      menu.querySelector<HTMLElement>("[aria-checked=true]")?.focus();
    }
    return;
  }
  const item = t.closest<HTMLElement>("[data-sort]");
  if (!item) return;
  const [id, order] = item.dataset.sort!.split(":") as [string, SortOrder];
  facetSort[id] = order;
  try {
    localStorage.setItem("facets-sort", JSON.stringify(facetSort));
  } catch {
    /* ignore */
  }
  redrawFacets();
  facetsEl.querySelector<HTMLElement>(`[data-sort-toggle="${id}"]`)?.focus();
});
// the menu's keys: arrows move, Esc closes back to the button, Tab leaves
facetsEl.addEventListener("keydown", (e) => {
  const menu = (e.target as HTMLElement).closest<HTMLElement>("[data-sort-menu]");
  if (!menu) return;
  const items = [...menu.querySelectorAll<HTMLElement>("[data-sort]")];
  const i = items.indexOf(e.target as HTMLElement);
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    items[(i + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length].focus();
  } else if (e.key === "Home" || e.key === "End") {
    e.preventDefault();
    items[e.key === "Home" ? 0 : items.length - 1].focus();
  } else if (e.key === "Escape") {
    e.preventDefault();
    e.stopPropagation(); // not the card's "close"
    closeSortMenus();
    (menu.previousElementSibling as HTMLElement).focus();
  } else if (e.key === "Tab") closeSortMenus();
});
document.addEventListener("click", (e) => {
  if (!(e.target as HTMLElement).closest("[data-sort-wrap]")) closeSortMenus();
});

const VOLUMES_SHOWN = 20;
const SEARCHABLE_SHOWN = 15; // rows of Person and Titel/yrke before searching

/** The filter panel in the left margin: one collapsible section per facet,
 * shelfmarks grouped by letter with their series, and named collections. */
function renderFacets(r: Route, counts: Counts | null, boxCounts: Map<number, number> | null): void {
  // the whole panel, one facet in it, or a folded list under a row; each
  // summary gets its decoration: the panel a "Filter" button, a facet a chevron
  // on the right, a folded list a small chevron before its label
  const look = {
    panel: [
      "group/panel",
      "flex h-12 cursor-pointer items-center gap-2 px-3 group-open/panel:border-b group-open/panel:border-line", // as high as STATUS
      // on large screens the row ends in a "hide" mark, as Libris's collapse button;
      // the whole row is the toggle, and folding it hides the column
      (t: string) => `<span class="inline-flex items-center gap-1.5 rounded border border-chip-line bg-chip px-2 py-1 text-xs font-medium">
        <svg class="size-3.5" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" aria-hidden="true"><path d="M2 4.5h7M12 4.5h2M2 11.5h2M7 11.5h7"/><circle cx="10.5" cy="4.5" r="1.5"/><circle cx="5.5" cy="11.5" r="1.5"/></svg>${t}</span>
        <span class="ml-auto hidden size-8 items-center justify-center rounded border border-line-strong text-subtle transition-colors hover:bg-hover hover:text-body lg:flex" title="Dölj filter">
          <svg class="size-4" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M13.5 3v10M10 8H2.5M5.5 5l-3 3 3 3"/></svg>
          <span class="sr-only">Dölj filter</span>
        </span>`,
    ],
    facet: [
      "border-b border-line py-1 last:border-b-0",
      "flex min-h-10 cursor-pointer items-center gap-1 px-4 py-1.5 text-sm font-medium",
      (t: string, id: string) => `<span class="flex-1">${t}</span>${id in SORT_DEFAULTS ? sortControl(id, t) : ""}${CHEVRON}`,
    ],
    sub: ["", "ml-8 flex cursor-pointer items-center gap-1 py-0.5 text-2xs text-subtle hover:text-body", (t: string) => `${CHEVRON_SIDE}${t}`],
  } as const;
  const details = (id: string, summary: string, body: string, kind: keyof typeof look, lazy = false) =>
    `<details class="${look[kind][0]}" data-id="${id}"${openFacets.has(id) ? " open" : ""}${lazy ? ` data-lazy="1"` : ""}><summary class="${look[kind][1]}">${look[kind][2](summary, id)}</summary>${body}</details>`;
  // a section's sort button and its menu of orders
  const sortControl = (id: string, name: string) => `<span class="relative flex" data-sort-wrap>
      <button type="button" data-sort-toggle="${id}" aria-haspopup="menu" aria-expanded="false" aria-label="Sortera ${name}" title="Sortera"
        class="flex size-7 items-center justify-center rounded text-subtle transition-colors hover:bg-hover hover:text-body aria-expanded:bg-hover aria-expanded:text-body">
        <svg class="size-4" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 2.5v11M1.5 11 4 13.5 6.5 11M8.5 3.5h6M8.5 7h4.5M8.5 10.5h3"/></svg>
      </button>
      <span role="menu" hidden data-sort-menu aria-label="Sortera ${name}"
        class="absolute top-full right-0 z-20 mt-1 flex w-36 flex-col rounded-md border border-line bg-page py-1 font-normal shadow-lg">
        ${SORTS.map(([o, label]) => `<button type="button" role="menuitemradio" data-sort="${id}:${o}" aria-checked="${facetSort[id] === o}" tabindex="-1"
          class="mx-1 rounded px-2.5 py-1.5 text-left text-sm text-body hover:bg-hover focus-visible:bg-hover focus-visible:outline-none aria-checked:bg-chip aria-checked:font-medium">${label}</button>`).join("")}
      </span>
    </span>`;
  // rows in the section's chosen order; ties, and A-Ö, by the shown name
  const sorted = (id: string, entries: [string, number][], name: (v: string) => string = (v) => v) => {
    const az = (a: [string, number], b: [string, number]) => name(a[0]).localeCompare(name(b[0]), "sv", { numeric: true, sensitivity: "base" });
    const o = facetSort[id];
    return [...entries].sort(
      o === "most" ? (a, b) => b[1] - a[1] || az(a, b) : o === "least" ? (a, b) => a[1] - b[1] || az(a, b) : o === "az" ? az : (a, b) => az(b, a),
    );
  };
  if (!counts) {
    facetsEl.innerHTML = details("panel", "Filter", `<p class="${FACET_NOTE}">Laddar…</p>`, "panel");
    return;
  }
  redrawFacets = () => renderFacets(r, counts, boxCounts);
  const toggle = (key: FacetKey, v: string) => {
    const chosen = r.facets[key];
    const next = chosen.includes(v) ? chosen.filter((x) => x !== v) : [...chosen, v];
    return hashFor({ ...r, card: null, page: 1, facets: { ...r.facets, [key]: next } });
  };
  const row = (key: FacetKey, v: string, label: string, n: number) => rowLink(toggle(key, v), r.facets[key].includes(v), label, n);
  const rowLink = (href: string, on: boolean, label: string, n: number) => {
    return `<li><a class="group/row flex items-start gap-2.5 rounded px-2 py-1 text-sm text-body no-underline transition-colors hover:bg-hover hover:no-underline" href="${href}" aria-pressed="${on}"><span class="mt-0.5 flex size-4 shrink-0 items-center justify-center rounded-sm border border-line-strong bg-page text-transparent group-aria-pressed/row:border-accent group-aria-pressed/row:bg-accent group-aria-pressed/row:text-on-accent" aria-hidden="true"><svg class="size-3" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m2.5 6.5 2.5 2.5 4.5-6"/></svg></span><span class="min-w-0 group-aria-pressed/row:font-medium">${label}<span class="ml-1.5 text-2xs text-subtle tabular-nums">${n.toLocaleString("sv")}</span></span></a></li>`;
  };
  const list = (key: FacetKey, entries: [string, number][], sub = false) =>
    `<ul class="${sub ? SUB_LIST : FACET_LIST}">${entries.map(([v, n]) => row(key, v, esc(valueLabel(key, v)), n)).join("")}</ul>`;
  const byCount = (m: Map<string, number>, keep: (v: string) => boolean = () => true) =>
    [...m].filter(([v]) => keep(v)).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "sv"));

  const typ = sorted("typ", [...counts.typ], (v) => valueLabel("typ", v));
  const sekel = sorted("sekel", [...counts.sekel]);
  // the sites in a fixed order, then cards without links
  const lank = Object.keys(LINK_VALUES).filter((v) => counts.lank.has(v) || r.facets.lank.includes(v)).map((v): [string, number] => [v, counts.lank.get(v) ?? 0]);

  // shelfmarks: letters A-Ö, each with its series and their volumes; the
  // named classes; and Gamla samlingsbeteckningar, its series the collections
  const sig = counts.signum;
  const volumesBySeries = new Map<string, [string, number][]>();
  // a volume's series is the longest class or series its name starts with
  // ("v:Ep S 53" is in Ep S, "v:Rål. 4:o 174" in Rål.)
  const names = [...sig.keys()].filter((v) => /^[ks]:/.test(v)).map((v) => v.slice(2)).sort((a, b) => b.length - a.length);
  for (const e of byCount(sig, (v) => v.startsWith("v:"))) {
    const series = names.find((n) => e[0].startsWith(`v:${n} `));
    if (!series) continue;
    volumesBySeries.set(series, [...(volumesBySeries.get(series) ?? []), e]);
  }
  lazyBodies.clear();
  volumeRows.clear();
  const volumes = (series: string) => {
    const entries = volumesBySeries.get(series);
    if (!entries) return "";
    const id = `v${series}`;
    // the volume's name after the series, whole and from each part: "Papp. Fol. 118"
    // is found by "papp", "fol" and "118"
    const parts = (v: string) => {
      const rest = v.slice(series.length + 3).toLowerCase();
      return [rest.replace(/[\s.]/g, ""), ...rest.split(/[\s.]+/)];
    };
    volumeRows.set(id, (q) => {
      const query = q.replace(/[\s.]/g, "").toLowerCase();
      // matches of a search always in order
      const found = query
        ? entries.filter(([v]) => parts(v).some((p) => p.startsWith(query))).sort(naturalOrder)
        : volumeOrder === "number" ? [...entries].sort(naturalOrder) : entries;
      const shown = found.slice(0, VOLUMES_SHOWN);
      shown.push(...found.slice(VOLUMES_SHOWN).filter(([v]) => r.facets.signum.includes(v)));
      const more = found.length - shown.length;
      if (!found.length) return `<p class="${SUB_NOTE}">Ingen volym ${esc(series)} ${esc(q)}</p>`;
      return list("signum", shown, true) + (more ? `<p class="${SUB_NOTE}">${more.toLocaleString("sv")} till – sök på nummer</p>` : "");
    });
    lazyBodies.set(id, () => {
      const q = volumeQuery.get(id) ?? "";
      const search = entries.length > VOLUMES_SHOWN
        ? `<input type="search" class="${FACET_FILTER}" data-for="${id}" value="${esc(q)}" placeholder="Volym, t.ex. 12" aria-label="Sök volym i ${esc(series)}">`
        : "";
      const order = entries.length > 1
        ? `<span class="inline-flex" role="group" aria-label="Ordning">${(["count", "number"] as const)
            .map((o) => `<button type="button" class="h-8 cursor-pointer border border-line-strong bg-page px-2 text-2xs font-medium text-subtle first:rounded-l last:rounded-r not-first:border-l-0 hover:bg-hover aria-pressed:bg-chip aria-pressed:text-body" data-order="${o}" aria-pressed="${volumeOrder === o}">${o === "count" ? "Antal" : "Nummer"}</button>`)
            .join("")}</span>`
        : "";
      return `<div class="${VOL_TOOLS}">${order}${search}</div><div data-rows>${volumeRows.get(id)!(q)}</div>`;
    });
    const open = openFacets.has(id);
    const label = `${entries.length.toLocaleString("sv")} ${entries.length === 1 ? "volym" : "volymer"}`;
    return details(id, label, open ? lazyBodies.get(id)!() : "", "sub", !open);
  };
  const withVolumes = (v: string, label: string, n: number, more = "") =>
    row("signum", v, label, n).replace("</li>", `${volumes(v.slice(2))}${more}</li>`);
  const letters = [...sig].filter(([v]) => v.startsWith("k:")).sort((a, b) => classRank(a[0].slice(2)) - classRank(b[0].slice(2)) || a[0].localeCompare(b[0], "sv"));
  const letterRows = letters
    .map(([k, n]) => {
      const letter = k.slice(2);
      // the letter's series in alphabetical order: Fa, Fb, Fc …; those of Gamla samlingsbeteckningar by name
      const inClass = (v: string) =>
        letter === OLD_COLLECTIONS ? COLLECTIONS.has(v.slice(2)) : v.startsWith(`s:${letter}`) && v !== `s:${letter}` && !COLLECTIONS.has(v.slice(2));
      const series = [...sig]
        .filter(([v]) => v.startsWith("s:") && inClass(v))
        .sort((a, b) => a[0].localeCompare(b[0], "sv"));
      const label = `<b>${esc(letter)}</b>${CLASS_LABELS[letter] ? ` ${esc(CLASS_LABELS[letter])}` : ""}`;
      const sub = series.length
        ? details(`k${letter}`, `${series.length} ${series.length === 1 ? "serie" : "serier"}`, `<ul class="${SUB_LIST}">${series.map(([v, m]) => withVolumes(v, esc(valueLabel("signum", v)) + (SERIES_LABELS[v.slice(2)] ? ` ${esc(SERIES_LABELS[v.slice(2)])}` : ""), m)).join("")}</ul>`, "sub")
        : "";
      // volumes of the series that is just the letter ("D 944") sit on the letter
      return withVolumes(k, label, n, sub);
    })
    .join("");

  // persons and titles: the most frequent, and the rest by searching; built when opened
  const searchable = (key: "person" | "titel", label: string, placeholder: string, none: string, more: string) => {
    const entries = sorted(key, [...counts[key]]);
    if (!entries.length) return "";
    volumeRows.set(key, (q) => {
      const terms = fold(q).split(/[^\p{L}\p{N}]+/u).filter(Boolean);
      const found = terms.length
        ? entries.filter(([v]) => {
            const words = fold(v).split(/[^\p{L}\p{N}]+/u);
            return terms.every((t) => words.some((w) => w.startsWith(t)));
          })
        : entries;
      const shown = found.slice(0, SEARCHABLE_SHOWN);
      shown.push(...found.slice(SEARCHABLE_SHOWN).filter(([v]) => r.facets[key].includes(v)));
      const rest = found.length - shown.length;
      if (!found.length) return `<p class="${FACET_NOTE}">${none} ${esc(q)}</p>`;
      return list(key, shown) + (rest ? `<p class="${FACET_NOTE}">${rest.toLocaleString("sv")} till – ${more}</p>` : "");
    });
    lazyBodies.set(key, () => {
      const q = volumeQuery.get(key) ?? "";
      const search = entries.length > SEARCHABLE_SHOWN
        ? `<div class="${VOL_TOOLS}"><input type="search" class="${FACET_FILTER}" data-for="${key}" value="${esc(q)}" placeholder="${placeholder}" aria-label="Sök ${label.toLowerCase()}"></div>`
        : "";
      return `${search}<div data-rows>${volumeRows.get(key)!(q)}</div>`;
    });
    // open when a value is chosen, so the choice shows
    if (r.facets[key].length) openFacets.add(key);
    const open = openFacets.has(key);
    return details(key, label, open ? lazyBodies.get(key)!() : "", "facet", !open);
  };

  // boxes: one at a time, in their order; choosing the chosen one again lets go
  if (r.box) openFacets.add("lada");
  const boxRows = sorted("lada", boxes
    .filter((b) => boxCounts?.get(b.box) || b.box === r.box)
    .map((b) => [String(b.box), boxCounts?.get(b.box) ?? 0]))
    .map(([v, n]) => {
      const b = boxes.find((x) => String(x.box) === v)!;
      return rowLink(hashFor({ ...r, card: null, page: 1, box: b.box === r.box ? null : b.box }), b.box === r.box,
        `${b.box} <span class="text-subtle">${esc(b.range)}</span>`, n);
    })
    .join("");

  // time: a range of years, typed (taken on Enter or when leaving the field), and the centuries
  const yearInput = (which: "from" | "to", v: number | null, label: string) =>
    `<input type="number" inputmode="numeric" min="100" max="2029" data-year="${which}" value="${v ?? ""}" placeholder="${label}" aria-label="År ${label}"
       class="form-input h-8 w-20 rounded border-line-strong bg-page px-2 text-xs text-body focus:border-accent focus:ring-accent">`;
  const years = `<div class="flex items-center gap-2 px-4 pt-1 pb-2" role="group" aria-label="Årtal">
      ${yearInput("from", r.from, "från")}<span class="text-subtle" aria-hidden="true">–</span>${yearInput("to", r.to, "till")}
    </div>`;

  // the order of the sections; pillsFor in qualifiers.ts lists the pills in the same order
  const sections = [
    typ.length ? details("typ", "Rubriktyp", list("typ", typ), "facet") : "",
    searchable("person", "Person", "Namn, t.ex. Strindberg", "Ingen person", "sök på namn"),
    searchable("titel", "Titel/yrke", "T.ex. landshövding", "Ingen titel", "sök på titel"),
    details("sekel", "Tid", years + (sekel.length ? list("sekel", sekel) : ""), "facet"),
    letters.length ? details("signum", "Signum", `<ul class="${FACET_LIST}">${letterRows}</ul>`, "facet") : "",
    lank.length ? details("lank", "Länkar", list("lank", lank), "facet") : "",
    boxRows ? details("lada", "Låda", `<ul class="${FACET_LIST}">${boxRows}</ul>`, "facet") : "",
  ].join("");
  const none = Object.fromEntries(FACETS.map(({ key }) => [key, []])) as unknown as Selected;
  const chosen = filterCount(r);
  const clear = chosen
    ? `<a class="block px-4 pt-3 pb-1 text-sm" href="${hashFor({ ...r, card: null, page: 1, facets: none, box: null, from: null, to: null })}">Rensa filter</a>`
    : "";
  facetsEl.innerHTML = details("panel", `Filter${chosen ? ` <span class="${BADGE}">${chosen}</span>` : ""}`, clear + sections, "panel");
}

function pager(r: Route, total: number): string {
  const pages = Math.ceil(total / PAGE);
  if (pages <= 1) return "";
  const link = (p: number, label: string) =>
    p < 1 || p > pages || p === r.page ? `<span class="${BTN_OFF}">${label}</span>` : `<a class="${BTN}" href="${hashFor({ ...r, card: null, page: p })}">${label}</a>`;
  return `<nav class="my-6 flex max-w-5xl items-center justify-center gap-3 text-xs" aria-label="Sidor">${link(r.page - 1, "← Föregående")}<span class="text-subtle">Sida ${r.page} av ${pages}</span>${link(r.page + 1, "Nästa →")}</nav>`;
}

async function cardsFor(ids: string[]): Promise<Card[]> {
  const byBox = new Map<number, Card[]>();
  await Promise.all([...new Set(ids.map(boxOf))].map(async (b) => byBox.set(b, await loadBox(b))));
  return ids.map((id) => byBox.get(boxOf(id))!.find((c) => c.id === id)!).filter(Boolean);
}

let renderedList = "";

async function renderList(r: Route): Promise<void> {
  const key = JSON.stringify([r.q, r.field, r.exact, r.from, r.to, r.facets, r.box, r.sort, r.page]);
  if (key === renderedList) {
    for (const a of resultsEl.querySelectorAll<HTMLAnchorElement>("a[data-id]")) {
      setCurrent(a, a.dataset.id === r.card);
      a.href = hashFor({ ...r, card: a.dataset.id! });
    }
    return;
  }
  renderedList = key;
  const terms = marksFor(r.q, r.field);

  // facets over the hits, or over all cards when nothing is searched; the box
  // is a filter like them, its counts over the hits that pass the others
  let faceted: { ids: string[]; counts: Counts } | null = null;
  let boxCounts: Map<number, number> | null = null;
  if (index) {
    const found = (r.q ? withPhrases(search(index, r.q, undefined, r.field, !r.exact).map((h) => h.id as string), r) : docs.map((d) => d.id)) // catalogue order
      .filter((id) => inYears(id, r));
    const values = (id: string) => facetValues.get(id)!;
    const everyBox = applyFacets(found, values, r.facets);
    boxCounts = new Map();
    for (const id of everyBox.ids) boxCounts.set(boxOf(id), (boxCounts.get(boxOf(id)) ?? 0) + 1);
    faceted = r.box ? applyFacets(found.filter((id) => boxOf(id) === r.box), values, r.facets) : everyBox;
  }
  renderFacets(r, faceted?.counts ?? null, boxCounts);

  if (r.q || r.from || r.to || anyFacet(r)) {
    if (!faceted) {
      resultsEl.innerHTML = `${filtersButton(r)}<p class="${STATUS}">Laddar sökindex…</p>`;
      return;
    }
    const hits = sortIds(faceted.ids, r);
    const slice = hits.slice((r.page - 1) * PAGE, r.page * PAGE);
    const cards = await cardsFor(slice);
    if (renderedList !== key) return;
    resultsEl.innerHTML = `
      ${filtersButton(r)}
      <div class="${STATUS_ROW}"><p class="m-0 flex-1">${hits.length.toLocaleString("sv")} ${r.q ? `träffar för <strong>${esc(r.q)}</strong>` : "kort"}${yearLabel(r)}${r.field && r.q ? ` i ${FIELDS[r.field].label.toLowerCase()}` : ""}${r.box ? ` i ${esc(boxLabel(r.box))}` : ""}</p>${hits.length > 1 ? sortSelect(r) : ""}</div>
      ${hits.length ? `<ol class="${RESULTS}">${cards.map((c) => resultItem(c, r, terms)).join("")}</ol>` : `<p class="${EMPTY}">Inga träffar. Prova en kortare sökning eller kontrollera stavningen – OCR-texten kan avvika från kortet.</p>`}
      ${pager(r, hits.length)}`;
  } else if (r.box) {
    const all = sortCards(await loadBox(r.box), r);
    if (renderedList !== key) return;
    const b = boxes.find((x) => x.box === r.box);
    const slice = all.slice((r.page - 1) * PAGE, r.page * PAGE);
    resultsEl.innerHTML = `
      ${filtersButton(r)}
      <div class="${STATUS_ROW}"><p class="m-0 flex-1"><a href="#">Alla lådor</a> › <strong>${esc(boxLabel(r.box))}</strong> · ${all.length} kort
      ${b ? ` · <a href="${b.digitalt}">KB Digitalt</a> · <a href="${b.manifest}">IIIF-manifest</a>` : ""}</p>${all.length > 1 ? sortSelect(r) : ""}</div>
      <ol class="${RESULTS}">${slice.map((c) => resultItem(c, r, terms)).join("")}</ol>
      ${pager(r, all.length)}`;
  } else {
    renderHome(r);
  }
}

async function renderCard(r: Route): Promise<void> {
  if (!r.card) {
    cardEl.hidden = true;
    delete mainEl.dataset.card;
    return;
  }
  const found = await loadCard(r.card);
  if (!found) {
    cardEl.hidden = false;
    cardEl.innerHTML = `<p class="${EMPTY}">Kortet ${esc(r.card)} finns inte.</p>`;
    return;
  }
  const { card, cards } = found;
  const terms = marksFor(r.q, r.field);
  const i = cards.indexOf(card);
  const prev = cards[i - 1];
  const next = cards[i + 1];
  const box = boxes.find((b) => b.box === card.box);
  const nn = String(card.box).padStart(2, "0");
  const base = import.meta.env.BASE_URL;
  const nav = (c: Card | undefined, label: string, rel: string) =>
    c ? `<a class="${BTN}" rel="${rel}" href="${hashFor({ ...r, card: c.id })}">${label}</a>` : `<span class="${BTN_OFF}">${label}</span>`;

  const fields: [string, string | null | undefined][] = [
    ["Namn", [[card.surname, card.forenames].filter(Boolean).join(", "), ...(card.others ?? [])].filter(Boolean).join(" ; ") || null],
    ["Levnadsår", card.dates],
    ["Titel/yrke", card.role || (card.titles?.length ? "" : null)],
    ["Finns i", card.shelfmarks?.join(" ; ")],
  ];
  // what was read or the card has, beside a value corrected by hand (see data/corrections/)
  const asRead = (fix: { read: string; cause: "ocr" | "card" } | undefined, shown = (s: string) => esc(s), cls = "") =>
    fix ? ` <span class="${NOTE}${cls}" title="Rättat för hand">(${fix.cause === "card" ? "på kortet:" : "tolkat som"} ${shown(fix.read)})</span>` : "";
  // the shelfmarks, a corrected one with what the OCR read or the card has
  // and the descriptions found from it in manuscripta.se, Arken and Riksarkivet: one shelfmark a line when there are any
  const SITES = { manuscripta: "manuscripta.se", arken: "Arken", riksarkivet: "Riksarkivet" };
  const shelfmarkText = () => {
    const items = (card.shelfmarks ?? []).map((s) =>
      highlight(s, terms)
      + asRead(card.shelfmarks_read?.[s])
      + (card.links ?? [])
        .filter((l) => l.shelfmark === s)
        .map((l) => ` <span class="text-subtle">→</span> ${SITES[l.site]}: <a class="inline-flex items-center gap-1" href="${esc(l.url)}" ${NEW_TAB}>${esc(l.label)}${EXT}</a>`)
        .join(""));
    return card.links?.length
      ? `<ul class="m-0 list-none p-0">${items.map((i) => `<li>${i}</li>`).join("")}</ul>`
      : items.join(" ; ");
  };
  // the titles as written, then each in its single form as a link to the filter
  const titleLinks = (written: string) => {
    const links = (card.titles ?? [])
      .map((t) => `<a href="${hashFor({ facets: { ...noFacets(), titel: [t] } })}" title="Alla kort med titeln ${esc(t)}">${esc(t)}</a>`)
      .join(", ");
    if (!written) return links;
    return highlight(written, terms) + (links ? ` <span class="text-2xs text-subtle">(${links})</span>` : "");
  };
  const auth = card.authority ? `<dt>Auktoritet</dt><dd class="text-xs">${authorityLinks(card.authority)}</dd>` : "";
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
        .map((n) => `<a href="${hashFor({ q: n, field: "person" })}">${highlight(n, terms)}</a>`
          + (card.mention_links?.[n] ? ` <span class="text-2xs">(${authorityLinks(card.mention_links[n])})</span>` : ""))
        .join(" ; ")}</dd>`
    : "";

  const fix = correctionLink(card.id, card.shelfmarks);
  cardEl.hidden = false;
  mainEl.dataset.card = "";
  cardEl.innerHTML = `
    <div class="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2">
      <a class="${BTN} lg:hidden" data-back href="${hashFor({ ...r, card: null })}">← Tillbaka</a>
      <span class="text-xs text-subtle">${esc(boxLabel(card.box))} · kort ${card.seq} av ${cards.length}</span>
      <span class="flex flex-wrap gap-2 lg:ml-auto">
        <a class="${BTN}" data-permalink href="${hashFor({ card: card.id })}" title="Kopiera en länk till kortet, utan sökningen">${LINK}<span data-label aria-live="polite">Länk till posten</span></a>
        ${nav(prev, "‹ Föregående", "prev")}${nav(next, "Nästa ›", "next")}
      </span>
    </div>
    <div class="aspect-[5/3.2] max-h-[62dvh] w-full overflow-hidden rounded-md bg-paper lg:aspect-[5/3]" id="viewer" role="img" aria-label="Bild av katalogkortet"></div>
    <div class="max-w-3xl">
      <h2 class="mt-6 mb-5 font-serif text-2xl leading-snug font-medium text-balance">${highlight(cardTitle(card), terms)}${asRead(card.heading_read, undefined, " font-sans font-normal")}</h2>
      ${
        card.ocr && !card.guide
          ? `<dl class="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-2 text-sm [&>dt]:text-subtle">${fields
              .filter(([k, v]) => v || (k === "Titel/yrke" && v === "")) // "": titles without written text
              .map(([k, v]) => `<dt>${k}</dt><dd>${k === "Titel/yrke" ? titleLinks(v!) : k === "Finns i" ? shelfmarkText() : highlight(v!, terms)}</dd>`
                + (k === "Levnadsår" || (k === "Namn" && !card.dates) ? auth : ""))
              .join("")}${see}${mentions}${yearText ? `<dt>Årtal</dt><dd>${esc(yearText)}${card.years_from === "life" ? ` <span class="${NOTE}">(levnadsår, inga årtal i texten)</span>` : ""}</dd>` : ""}${card.kind ? `<dt>Rubriktyp</dt><dd>${kinds[card.kind]}${asRead(card.kind_read, (k) => kinds[k as keyof typeof kinds] ?? esc(k))}</dd>` : ""}</dl>`
          : ""
      }
      ${
        card.blocks?.length
          ? `<h3 class="mt-8 mb-2 text-sm font-medium">Transkription</h3><div class="rounded-md border border-line bg-aside px-3 py-3 font-mono text-sm whitespace-pre-wrap">${card.blocks
              .map((b, j) => `<p class="mb-2 rounded-sm px-1.5 py-0.5 last:mb-0 hover:bg-glow" data-i="${j}">${highlight(b[4], terms)}</p>`)
              .join("")}</div>
             <p class="my-2 ${NOTE}">Automatisk tolkning med ${esc(card.ocr!.model)}. Kontrollera mot bilden.</p>`
          : `<p class="my-2 ${NOTE}">Kortet har inte transkriberats än.</p>`
      }
      <h3 class="mt-8 mb-2 text-sm font-medium">Länkar</h3>
      <p class="m-0 flex flex-wrap gap-2">
        ${box ? `<a class="${PILL}" href="${box.digitalt}" ${NEW_TAB}>Visa lådan i KB Digitalt${EXT}</a>` : ""}
        ${card.kb ? `<a class="${PILL}" href="${OFFICIAL}${card.kb}/" ${NEW_TAB}>Kortet i KB:s officiella söktjänst${EXT}</a>` : `<a class="${PILL}" href="${OFFICIAL}" ${NEW_TAB}>KB:s officiella söktjänst${EXT}</a>`}
        <a class="${PILL}" href="${card.iiif}/full/max/0/default.jpg" ${NEW_TAB}>Bild i full storlek${EXT}</a>
        ${box ? `<a class="${PILL}" href="${box.manifest}" ${NEW_TAB}>KB:s IIIF-manifest${EXT}</a>` : ""}
        ${card.ocr ? `<a class="${PILL}" href="${base}iiif/${nn}/manifest.json" ${NEW_TAB}>IIIF-manifest med transkription${EXT}</a>` : ""}
        <a class="${PILL}" href="https://creativecommons.org/publicdomain/mark/1.0/deed.sv" ${NEW_TAB}>Public Domain Mark${EXT}</a>
        ${fix ? `<a class="${PILL}" href="${esc(fix)}" ${NEW_TAB}>Föreslå rättelse${EXT}</a>` : ""}
      </p>
    </div>`;

  viewer?.destroy();
  viewer = new CardViewer(cardEl.querySelector<HTMLElement>("#viewer")!);
  viewer.show(card, blockHits(card, terms));
  for (const p of cardEl.querySelectorAll<HTMLElement>("p[data-i]")) {
    p.addEventListener("mouseenter", () => viewer?.focus(Number(p.dataset.i)));
    p.addEventListener("mouseleave", () => viewer?.focus(null));
  }
  resultsEl.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest" });
}

async function route(): Promise<void> {
  const r = parseHash();
  if (document.activeElement !== qInput) qInput.value = r.q;
  fuzzySwitch.setAttribute("aria-checked", String(!r.exact));
  document.title = r.card
    ? `Kort ${r.card} – Handskriftssamlingens nominalkatalog`
    : r.q
      ? `”${r.q}” – Handskriftssamlingens nominalkatalog`
      : "Handskriftssamlingens nominalkatalog";
  showPills(r);
  await Promise.all([renderList(r), renderCard(r)]);
}

// ---------- pills and suggestions in the search field ----------

/** The route without a pill's filter: from the first page, with no card open. */
const pillHref = (r: Route) => (w: Without) => hashFor({ ...r, ...w, card: null, page: 1 });

const PLACEHOLDER = qInput.placeholder;

function showPills(r: Route): void {
  const pills = pillsFor(r, boxLabel);
  pillsEl.innerHTML = renderPills(pills, pillHref(r));
  // with filters in the field, the examples would only crowd it
  qInput.placeholder = pills.length ? "Lägg till sökord…" : PLACEHOLDER;
}

/** Take a row of the panel: the search rows search the text (the signum row
 * in shelfmarks only); a filter replaces the text that found it. */
function choose(s: Suggestion): void {
  clearTimeout(typing);
  const c = s.choice;
  if (c.key === "text") return submit(false);
  const r = parseHash();
  if (c.key === "field") {
    history.pushState(null, "", hashFor({ ...r, q: s.label, field: c.value, card: null, page: 1 }));
    return void route();
  }
  qInput.value = "";
  const base = { ...r, q: "", card: null, page: 1 };
  const h = c.key === "box" ? hashFor({ ...base, box: c.value })
    : c.key === "years" ? hashFor({ ...base, from: c.from, to: c.to })
    : hashFor({ ...base, facets: { ...r.facets, [c.key]: [...r.facets[c.key], c.value] } });
  history.pushState(null, "", h);
  void route();
}

const panel = initPanel(
  qInput,
  $<HTMLElement>("#search-form"),
  (q, scope) => (catalogue ? suggest(q, catalogue, boxes, parseHash(), scope) : []),
  choose,
);

// Backspace in an empty field takes away the last pill.
qInput.addEventListener("keydown", (e) => {
  if (e.key !== "Backspace" || qInput.value || qInput.selectionStart !== 0) return;
  const last = pillsEl.querySelector<HTMLAnchorElement>("[data-pill]:last-child a");
  if (!last) return;
  e.preventDefault();
  history.pushState(null, "", last.getAttribute("href")!);
  void route();
});

// ---------- events ----------

let typing: number | undefined;
function submit(replace: boolean): void {
  const r = parseHash();
  // the field, spelling, years, box and filters stay when the text changes
  const h = hashFor({ ...r, q: qInput.value.trim(), card: null, page: 1 });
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
  // while a filter waits for its value, the text is that value, not a search
  if (!panel.scoped()) typing = window.setTimeout(() => submit(true), 250);
});
fuzzySwitch.addEventListener("click", () => {
  const r = parseHash();
  history.pushState(null, "", hashFor({ ...r, exact: !r.exact, card: null, page: 1 }));
  void route();
});
window.addEventListener("hashchange", () => void route());
document.addEventListener("keydown", (e) => {
  if (!parseHash().card || e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement) return;
  const rel = e.key === "ArrowLeft" ? "prev" : e.key === "ArrowRight" ? "next" : null;
  if (rel) cardEl.querySelector<HTMLAnchorElement>(`a[rel=${rel}]`)?.click();
  if (e.key === "Escape") cardEl.querySelector<HTMLAnchorElement>("a[data-back]")?.click();
});

// ---------- start ----------

(async () => {
  try {
    boxes = await loadBoxes();
  } catch (e) {
    resultsEl.innerHTML = `<p class="${EMPTY}">Kunde inte ladda katalogdata (${esc(String(e))}).</p>`;
    return;
  }
  void route();
  docs = await loadSearchDocs();
  for (const d of docs)
    if (d.y) yearsById.set(d.id, d.y.split(" ").map((s) => s.split("-").map(Number) as [number, number]));
  for (const d of docs) {
    facetValues.set(d.id, valuesOf(d, yearsById.get(d.id)));
    catalogueOrder.set(d.id, catalogueOrder.size);
    headingById.set(d.id, d.h);
    docById.set(d.id, d);
  }
  const none = Object.fromEntries(FACETS.map(({ key }) => [key, []])) as unknown as Selected;
  catalogue = applyFacets(docs.map((d) => d.id), (id) => facetValues.get(id)!, none).counts;
  panel.refresh();
  index = buildIndex(docs);
  renderedList = "";
  void route();
})();
