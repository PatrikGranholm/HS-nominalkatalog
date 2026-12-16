import type { Box } from "./data";
import { CLASS_LABELS, FACETS, KINDS, type Counts, type FacetKey, type Selected, valueLabel } from "./facets";
import { fold } from "./search";

/** The search field's pills and suggestions, after Libris's qualifiers: each
 * chosen filter shows in the field as a pill with a remove link, and while
 * typing, a list offers filters whose values match the text. A pill is always
 * an exact filter (a facet value, a box or a year range), never free text. */

export type Choice = { key: FacetKey; value: string } | { key: "box"; value: number };

export interface Suggestion {
  choice: Choice;
  kind: string; // what it filters on: "Person", "Signum" …
  label: string;
  count: number; // cards in the whole catalogue
}

/** What a pill takes away from the route when removed. */
export type Without = { box?: null; from?: null; to?: null; facets?: Selected };

export interface Pill {
  kind: string;
  label: string;
  without: Without;
}

interface Filters {
  box: number | null;
  from: number | null;
  to: number | null;
  facets: Selected;
}

const FACET_LABEL = Object.fromEntries(FACETS.map(({ key, label }) => [key, label])) as Record<FacetKey, string>;

/** Shelfmark values read with their level: "Signum L", "Serie Fl", "Volym Fl 9". */
function signumLabel(v: string): string {
  const name = valueLabel("signum", v);
  if (v.startsWith("k:") && CLASS_LABELS[name]) return `${name} ${CLASS_LABELS[name]}`;
  return name;
}

const label = (key: FacetKey, v: string) => (key === "signum" ? signumLabel(v) : valueLabel(key, v));

/** The pills for a route's filters, in the order the sidebar lists them. */
export function pillsFor(r: Filters, boxLabel: (n: number) => string): Pill[] {
  const pills: Pill[] = [];
  if (r.box) pills.push({ kind: "Låda", label: boxLabel(r.box).replace(/^Låda /, ""), without: { box: null } });
  if (r.from || r.to)
    pills.push({
      kind: "Årtal",
      label: r.from && r.to ? `${r.from}–${r.to}` : r.from ? `${r.from}–` : `–${r.to}`,
      without: { from: null, to: null },
    });
  for (const { key } of FACETS)
    for (const v of r.facets[key])
      pills.push({
        kind: FACET_LABEL[key],
        label: label(key, v),
        without: { facets: { ...r.facets, [key]: r.facets[key].filter((x) => x !== v) } },
      });
  return pills;
}

const esc = (s: string) =>
  s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

/** Pills as in Libris: the filter's name, its value, and a remove link. */
export function renderPills(pills: Pill[], href: (w: Without) => string): string {
  return pills
    .map(
      (p) => `<span class="inline-flex max-w-full items-stretch overflow-hidden rounded-md border border-chip-line bg-chip text-sm leading-6" data-pill>
        <span class="shrink-0 py-0.5 pl-2 text-xs leading-6 text-subtle">${esc(p.kind)}</span>
        <span class="truncate py-0.5 pr-1 pl-1.5 font-medium text-link">${esc(p.label)}</span>
        <a class="flex shrink-0 items-center px-1.5 text-subtle no-underline transition-colors hover:bg-chip-hover hover:text-body hover:no-underline" href="${href(p.without)}" aria-label="Ta bort filtret ${esc(p.kind)}: ${esc(p.label)}">
          <svg class="size-3" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="m3 3 6 6M9 3 3 9"/></svg>
        </a>
      </span>`,
    )
    .join("");
}

// ---------- suggestions ----------

const wordsOf = (s: string) => fold(s).split(/[^\p{L}\p{N}]+/u).filter(Boolean);
const compact = (s: string) => fold(s).replace(/[^\p{L}\p{N}]+/gu, "");

/** Every query word is the start of some word in the name, in any order:
 * "aug strind" finds "Strindberg, August". */
const nameMatches = (name: string, terms: string[]) => {
  const words = wordsOf(name);
  return terms.every((t) => words.some((w) => w.startsWith(t)));
};

const PERSONS = 5;
const SIGNA = 4;

/** Filters that match the typed text, best first: a box, a century or a
 * heading type when the text names one, then persons, then shelfmarks.
 * `all` is the facet counts over the whole catalogue. Values already chosen
 * are left out. */
export function suggest(q: string, all: Counts, boxes: Box[], chosen: Filters): Suggestion[] {
  const text = q.trim();
  const terms = wordsOf(text);
  if (!terms.length || compact(text).length < 2) return [];
  const out: Suggestion[] = [];

  // "45", "låda 45"
  const boxNo = text.match(/^(?:l[åa]da\s*)?(\d{1,2})$/i);
  if (boxNo) {
    const b = boxes.find((x) => x.box === Number(boxNo[1]));
    if (b && chosen.box !== b.box) out.push({ choice: { key: "box", value: b.box }, kind: "Låda", label: `${b.box} (${b.range})`, count: b.cards });
  }

  // "1750", "1700-talet": the century
  const year = text.match(/^(\d{3,4})(?:-?talet)?$/i);
  if (year) {
    const c = String(Math.floor(Number(year[1]) / 100) * 100);
    const n = all.sekel.get(c);
    if (n && !chosen.facets.sekel.includes(c)) out.push({ choice: { key: "sekel", value: c }, kind: "Århundrade", label: `${c}-talet`, count: n });
  }

  // "plats", "org"
  if (compact(text).length >= 3)
    for (const [v, name] of Object.entries(KINDS)) {
      const n = all.typ.get(v);
      if (n && fold(name).startsWith(fold(text)) && !chosen.facets.typ.includes(v))
        out.push({ choice: { key: "typ", value: v }, kind: "Rubriktyp", label: name, count: n });
    }

  // persons: those whose surname the text starts, then the rest; each by cards
  const people: Suggestion[] = [];
  const first = terms[0];
  const persons = [...all.person]
    .filter(([v]) => !chosen.facets.person.includes(v) && nameMatches(v, terms))
    .sort(([a, n], [b, m]) => Number(wordsOf(b)[0].startsWith(first)) - Number(wordsOf(a)[0].startsWith(first)) || m - n || a.localeCompare(b, "sv"))
    .slice(0, PERSONS);
  for (const [v, n] of persons) people.push({ choice: { key: "person", value: v }, kind: "Person", label: v, count: n });

  // shelfmarks the text starts, ignoring spaces and dots: "l147" finds "L 147";
  // the shortest first, so a series comes before its volumes
  const want = compact(text);
  const shelf: Suggestion[] = [];
  if (/\p{L}/u.test(want)) {
    const signa = [...all.signum]
      .filter(([v]) => !chosen.facets.signum.includes(v) && compact(valueLabel("signum", v)).startsWith(want))
      .sort(([a, n], [b, m]) => a.length - b.length || m - n)
      .slice(0, SIGNA);
    for (const [v, n] of signa) shelf.push({ choice: { key: "signum", value: v }, kind: "Signum", label: signumLabel(v), count: n });
  }
  // text that is a shelfmark as typed ("Ep S", "L 147") wants shelfmarks first
  const isShelf = shelf.some((x) => compact(valueLabel("signum", (x.choice as { value: string }).value)) === want);
  return [...out, ...(isShelf ? [...shelf, ...people] : [...people, ...shelf])];
}

/** The label with the starts of words that match the query in bold. */
function emphasise(s: string, terms: string[]): string {
  return s
    .split(/([\p{L}\p{N}]+)/u)
    .map((part, i) => {
      if (i % 2 === 0) return esc(part);
      const f = fold(part);
      const t = terms.filter((t) => f.startsWith(t)).sort((a, b) => b.length - a.length)[0];
      // folding keeps the length of most words; when it does not, bold the whole word
      if (!t) return esc(part);
      const n = f.length === part.length ? t.length : part.length;
      return `<strong class="font-semibold">${esc(part.slice(0, n))}</strong>${esc(part.slice(n))}`;
    })
    .join("");
}

/**
 * The search field as a combobox (WAI-ARIA 1.2): typing opens a list of
 * suggestions under it; ↓ and ↑ move through them, Enter takes the marked one,
 * and Enter with none marked searches the text as before. Esc closes the list.
 */
export function initSuggest(
  input: HTMLInputElement,
  list: HTMLElement,
  find: (q: string) => Suggestion[],
  choose: (s: Suggestion) => void,
): { refresh: () => void } {
  let items: Suggestion[] = [];
  let active = -1;

  const close = () => {
    items = [];
    active = -1;
    list.hidden = true;
    list.innerHTML = "";
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  };

  const mark = (i: number) => {
    active = i;
    for (const li of list.querySelectorAll<HTMLElement>("[role=option]")) li.setAttribute("aria-selected", String(Number(li.dataset.i) === i));
    if (i < 0) input.removeAttribute("aria-activedescendant");
    else {
      input.setAttribute("aria-activedescendant", `suggestion-${i}`);
      list.querySelector(`#suggestion-${i}`)?.scrollIntoView({ block: "nearest" });
    }
  };

  const open = () => {
    items = document.activeElement === input ? find(input.value) : [];
    if (!items.length) return close();
    const terms = wordsOf(input.value);
    list.innerHTML = items
      .map(
        (s, i) => `<li role="option" id="suggestion-${i}" data-i="${i}" aria-selected="false"
            class="flex cursor-pointer items-baseline gap-3 px-3 py-2 text-sm aria-selected:bg-hover">
          <span class="w-20 shrink-0 text-2xs text-subtle">${esc(s.kind)}</span>
          <span class="min-w-0 flex-1">${emphasise(s.label, terms)}</span>
          <span class="shrink-0 text-2xs text-subtle tabular-nums">${s.count.toLocaleString("sv")} kort</span>
        </li>`,
      )
      .join("");
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    mark(-1);
  };

  const take = (i: number) => {
    const s = items[i];
    close();
    if (s) choose(s);
  };

  input.addEventListener("input", open);
  input.addEventListener("focus", open);
  input.addEventListener("blur", close);
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (list.hidden) open();
      if (!items.length) return;
      e.preventDefault();
      const step = e.key === "ArrowDown" ? 1 : -1;
      // past either end: back to the text, unmarked
      const next = active + step;
      mark(next < -1 ? items.length - 1 : next >= items.length ? -1 : next);
    } else if (e.key === "Enter" && active >= 0) {
      e.preventDefault(); // take the suggestion, not a text search
      take(active);
    } else if (e.key === "Escape" && !list.hidden) {
      e.preventDefault();
      e.stopPropagation(); // the card view's Esc is not for this
      close();
    }
  });
  // mousedown, so the input keeps focus and its blur does not close the list first
  list.addEventListener("mousedown", (e) => {
    const li = (e.target as HTMLElement).closest<HTMLElement>("[role=option]");
    if (!li) return;
    e.preventDefault();
    take(Number(li.dataset.i));
  });
  list.addEventListener("mousemove", (e) => {
    const li = (e.target as HTMLElement).closest<HTMLElement>("[role=option]");
    if (li && Number(li.dataset.i) !== active) mark(Number(li.dataset.i));
  });

  return { refresh: () => (list.hidden ? undefined : open()) };
}
