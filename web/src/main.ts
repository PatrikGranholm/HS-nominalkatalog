import "./style.css";
import type MiniSearch from "minisearch";
import { type Authority, type Box, type Card, type SearchDoc, boxOf, loadBox, loadBoxes, loadCard, loadSearchDocs, thumb } from "./data";
import { FIELDS, buildIndex, fold, queryTerms, search, seeTarget, type Field } from "./search";
import { CardViewer } from "./viewer";
import { CLASS_LABELS, FACETS, SIGNUM_ORDER, type Counts, type FacetKey, type Selected, applyFacets, facetSep, valueLabel, valuesOf } from "./facets";

const PAGE = 60;
const $ = <T extends HTMLElement>(sel: string) => document.querySelector<T>(sel)!;
const resultsEl = $<HTMLElement>("#results");
const facetsEl = $<HTMLElement>("#facets");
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
const facetValues = new Map<string, Record<FacetKey, string[]>>();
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
    .map(([, label, url]) => `<a class="auth-link" href="${esc(url)}">${label}</a>`)
    .join("");
}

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
  facets: Selected; // chosen facet values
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
    facets: Object.fromEntries(FACETS.map(({ key }) => [key, (p.get(key) ?? "").split(facetSep(key)).filter(Boolean)])) as Selected,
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
  for (const { key } of FACETS) if (r.facets?.[key].length) p.set(key, r.facets[key].join(facetSep(key)));
  if (r.page && r.page > 1) p.set("sida", String(r.page));
  if (r.card) p.set("kort", r.card);
  const s = p.toString();
  return s ? `#${s}` : "#";
}

// ---------- views ----------

function renderHome(): void {
  const total = boxes.reduce((n, b) => n + b.cards, 0);
  resultsEl.innerHTML = `
    <div class="intro">
      <h1>Sök i kortkatalogen över KB:s handskriftssamling</h1>
      <p>Katalogen består av ${total.toLocaleString("sv")} kort i ${boxes.length} lådor, digitaliserade av Kungliga biblioteket
      och tillgängliga via IIIF. Texten på korten har tolkats automatiskt med
      <a href="https://huggingface.co/lightonai/LightOnOCR-3-0.8B">LightOnOCR-3</a> och kan innehålla fel – kontrollera alltid mot bilden.</p>
      <p>Den här tjänsten är ett komplement till KB:s officiella söktjänst för katalogen,
      <a href="${OFFICIAL}">HS nominalkatalog på kortkataloger.kb.se</a>.</p>
    </div>
    <h2 class="section-title">Bläddra låda för låda</h2>
    <ol class="box-grid">
      ${boxes
        .map(
          (b) => `<li><a href="${hashFor({ box: b.box })}" class="box-tile${b.ocr ? " has-ocr" : ""}">
            <span class="box-no">${b.box}</span>
            <span class="box-range">${esc(b.range)}</span>
            <span class="box-meta">${b.cards} kort</span>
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

// Which <details> in the facet panel are open, kept across re-renders.
const openFacets = new Set<string>(["panel", "typ", "sekel", "signum", "c"]);
try {
  const saved = localStorage.getItem("facets-open");
  if (saved) for (const x of JSON.parse(saved) as string[]) openFacets.add(x);
  if (localStorage.getItem("facets-closed") === "1" || matchMedia("(max-width: 860px)").matches) openFacets.delete("panel");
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
  const rows = d.querySelector(".vol-rows");
  if (rows) rows.innerHTML = volumeRows.get(id)?.(volumeQuery.get(id) ?? "") ?? "";
  for (const b of d.querySelectorAll<HTMLElement>("[data-order]")) b.setAttribute("aria-pressed", String(b.dataset.order === volumeOrder));
};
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

const VOLUMES_SHOWN = 20;
const PERSONS_SHOWN = 15;

/** The filter panel in the left margin: one collapsible section per facet,
 * shelfmarks grouped by letter with their series, and named collections. */
function renderFacets(r: Route, counts: Counts | null): void {
  const details = (id: string, summary: string, body: string, cls = "", lazy = false) =>
    `<details class="${cls}" data-id="${id}"${openFacets.has(id) ? " open" : ""}${lazy ? ` data-lazy="1"` : ""}><summary>${summary}</summary>${body}</details>`;
  if (!counts) {
    facetsEl.innerHTML = details("panel", "Filtrera", `<p class="facet-note">Laddar…</p>`, "facet-panel");
    return;
  }
  const toggle = (key: FacetKey, v: string) => {
    const chosen = r.facets[key];
    const next = chosen.includes(v) ? chosen.filter((x) => x !== v) : [...chosen, v];
    return hashFor({ ...r, card: null, page: 1, facets: { ...r.facets, [key]: next } });
  };
  const row = (key: FacetKey, v: string, label: string, n: number) => {
    const on = r.facets[key].includes(v);
    return `<li><a class="facet-row${on ? " on" : ""}" href="${toggle(key, v)}" aria-pressed="${on}"><span class="box" aria-hidden="true"></span><span class="lbl">${label}</span><span class="n">${n.toLocaleString("sv")}</span></a></li>`;
  };
  const list = (key: FacetKey, entries: [string, number][]) =>
    `<ul>${entries.map(([v, n]) => row(key, v, esc(valueLabel(key, v)), n)).join("")}</ul>`;
  const byCount = (m: Map<string, number>, keep: (v: string) => boolean = () => true) =>
    [...m].filter(([v]) => keep(v)).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "sv"));

  const typ = byCount(counts.typ);
  const sekel = [...counts.sekel].sort((a, b) => Number(a[0]) - Number(b[0]));

  // shelfmarks: letters A-Ö, each with its series and their volumes; then
  // named collections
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
      if (!found.length) return `<p class="facet-note">Ingen volym ${esc(series)} ${esc(q)}</p>`;
      return list("signum", shown) + (more ? `<p class="facet-note">${more.toLocaleString("sv")} till – sök på nummer</p>` : "");
    });
    lazyBodies.set(id, () => {
      const q = volumeQuery.get(id) ?? "";
      const search = entries.length > VOLUMES_SHOWN
        ? `<input type="search" class="facet-filter" data-for="${id}" value="${esc(q)}" placeholder="Volym, t.ex. 12" aria-label="Sök volym i ${esc(series)}">`
        : "";
      const order = entries.length > 1
        ? `<span class="vol-order" role="group" aria-label="Ordning">${(["count", "number"] as const)
            .map((o) => `<button type="button" data-order="${o}" aria-pressed="${volumeOrder === o}">${o === "count" ? "Antal" : "Nummer"}</button>`)
            .join("")}</span>`
        : "";
      return `<div class="vol-tools">${order}${search}</div><div class="vol-rows">${volumeRows.get(id)!(q)}</div>`;
    });
    const open = openFacets.has(id);
    const label = `${entries.length.toLocaleString("sv")} ${entries.length === 1 ? "volym" : "volymer"}`;
    return details(id, label, open ? lazyBodies.get(id)!() : "", "facet-sub", !open);
  };
  const withVolumes = (v: string, label: string, n: number, more = "") =>
    row("signum", v, label, n).replace("</li>", `${volumes(v.slice(2))}${more}</li>`);
  // Autografsamlingen, the letters A-Ö, then the named classes in their order
  const rank = (k: string) => {
    const first = SIGNUM_ORDER.first.indexOf(k.slice(2));
    const last = SIGNUM_ORDER.last.indexOf(k.slice(2));
    return first >= 0 ? first - SIGNUM_ORDER.first.length : last + 1;
  };
  const letters = [...sig].filter(([v]) => v.startsWith("k:")).sort((a, b) => rank(a[0]) - rank(b[0]) || a[0].localeCompare(b[0], "sv"));
  const letterRows = letters
    .map(([k, n]) => {
      const letter = k.slice(2);
      const series = byCount(sig, (v) => v.startsWith(`s:${letter}`) && v !== `s:${letter}`);
      const label = `<b>${esc(letter)}</b>${CLASS_LABELS[letter] ? ` ${esc(CLASS_LABELS[letter])}` : ""}`;
      const sub = series.length
        ? details(`k${letter}`, `${series.length} ${series.length === 1 ? "serie" : "serier"}`, `<ul>${series.map(([v, m]) => withVolumes(v, esc(valueLabel("signum", v)), m)).join("")}</ul>`, "facet-sub")
        : "";
      // volumes of the series that is just the letter ("D 944") sit on the letter
      return withVolumes(k, label, n, sub);
    })
    .join("");
  const collections = byCount(sig, (v) => v.startsWith("c:"));
  const chosenOutside = collections.slice(15).filter(([v]) => r.facets.signum.includes(v));
  const collectionList =
    list("signum", [...collections.slice(0, 15), ...chosenOutside]) +
    (collections.length > 15
      ? details("c-more", `${collections.length - 15} till`, list("signum", collections.slice(15).filter(([v]) => !chosenOutside.some(([c]) => c === v))), "facet-sub")
      : "");

  // persons: the most frequent, and the rest by searching; built when opened
  const persons = byCount(counts.person);
  volumeRows.set("person", (q) => {
    const terms = fold(q).split(/[^\p{L}\p{N}]+/u).filter(Boolean);
    const found = terms.length
      ? persons.filter(([v]) => {
          const words = fold(v).split(/[^\p{L}\p{N}]+/u);
          return terms.every((t) => words.some((w) => w.startsWith(t)));
        })
      : persons;
    const shown = found.slice(0, PERSONS_SHOWN);
    shown.push(...found.slice(PERSONS_SHOWN).filter(([v]) => r.facets.person.includes(v)));
    const more = found.length - shown.length;
    if (!found.length) return `<p class="facet-note">Ingen person ${esc(q)}</p>`;
    return list("person", shown) + (more ? `<p class="facet-note">${more.toLocaleString("sv")} till – sök på namn</p>` : "");
  });
  lazyBodies.set("person", () => {
    const q = volumeQuery.get("person") ?? "";
    const search = persons.length > PERSONS_SHOWN
      ? `<div class="vol-tools"><input type="search" class="facet-filter" data-for="person" value="${esc(q)}" placeholder="Namn, t.ex. Strindberg" aria-label="Sök person"></div>`
      : "";
    return `${search}<div class="vol-rows">${volumeRows.get("person")!(q)}</div>`;
  });
  // open when a person is chosen, so the choice shows
  if (r.facets.person.length) openFacets.add("person");
  const personOpen = openFacets.has("person");

  const sections = [
    typ.length ? details("typ", "Rubriktyp", list("typ", typ), "facet") : "",
    sekel.length ? details("sekel", "Århundrade", list("sekel", sekel), "facet") : "",
    letters.length ? details("signum", "Signum", `<ul class="letters">${letterRows}</ul>`, "facet") : "",
    collections.length ? details("c", "Samlingar", collectionList, "facet") : "",
    persons.length ? details("person", "Person", personOpen ? lazyBodies.get("person")!() : "", "facet", !personOpen) : "",
  ].join("");
  const none = Object.fromEntries(FACETS.map(({ key }) => [key, []])) as unknown as Selected;
  const clear = anyFacet(r)
    ? `<a class="facet-clear" href="${hashFor({ ...r, card: null, page: 1, facets: none })}">Rensa filter</a>`
    : "";
  facetsEl.innerHTML = details("panel", `Filtrera${anyFacet(r) ? ` <span class="facet-count">${FACETS.reduce((n, { key }) => n + r.facets[key].length, 0)}</span>` : ""}`, clear + sections, "facet-panel");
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
  const key = JSON.stringify([r.q, r.field, r.exact, r.from, r.to, r.facets, r.box, r.page]);
  if (key === renderedList) {
    for (const a of resultsEl.querySelectorAll<HTMLAnchorElement>("a.result")) {
      a.classList.toggle("current", a.dataset.id === r.card);
      a.href = hashFor({ ...r, card: a.dataset.id! });
    }
    return;
  }
  renderedList = key;
  const terms = queryTerms(r.q);

  // facets over the hits, or over all cards when nothing is searched
  let faceted: { ids: string[]; counts: Counts } | null = null;
  if (index) {
    const prefix = r.box ? String(r.box).padStart(2, "0") + "-" : "";
    const found = r.q
      ? search(index, r.q, r.box ?? undefined, r.field, !r.exact).map((h) => h.id as string)
      : docs.filter((d) => d.id.startsWith(prefix)).map((d) => d.id); // catalogue order
    faceted = applyFacets(found.filter((id) => inYears(id, r)), (id) => facetValues.get(id)!, r.facets);
  }
  renderFacets(r, faceted?.counts ?? null);

  if (r.q || r.from || r.to || anyFacet(r)) {
    if (!faceted) {
      resultsEl.innerHTML = `<p class="status">Laddar sökindex…</p>`;
      return;
    }
    const hits = faceted.ids.map((id) => ({ id }));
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
  const auth = card.authority ? `<dt>Auktoritet</dt><dd class="auth-links">${authorityLinks(card.authority)}</dd>` : "";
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
          + (card.mention_links?.[n] ? ` <span class="auth-links">(${authorityLinks(card.mention_links[n])})</span>` : ""))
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
              .map(([k, v]) => `<dt>${k}</dt><dd>${highlight(v!, terms)}</dd>`
                + (k === "Levnadsår" || (k === "Namn" && !card.dates) ? auth : ""))
              .join("")}${see}${mentions}${yearText ? `<dt>Årtal</dt><dd>${esc(yearText)}${card.years_from === "life" ? ` <span class="years-note">(levnadsår, inga årtal i texten)</span>` : ""}</dd>` : ""}${card.kind ? `<dt>Rubriktyp</dt><dd>${kinds[card.kind]}</dd>` : ""}</dl>`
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
        ${card.kb ? `<a href="${OFFICIAL}${card.kb}/">Kortet i KB:s officiella söktjänst</a>` : `<a href="${OFFICIAL}">KB:s officiella söktjänst</a>`}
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
    facets: r.facets, // keep filters when the query changes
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
  for (const d of docs) facetValues.set(d.id, valuesOf(d, yearsById.get(d.id)));
  index = buildIndex(docs);
  renderedList = "";
  void route();
})();
