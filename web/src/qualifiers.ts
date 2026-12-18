import type { Box } from "./data";
import { CLASS_LABELS, FACETS, SERIES_LABELS, KINDS, LINK_VALUES, type Counts, type FacetKey, type Selected, shelfValues, valueLabel } from "./facets";
import { FIELDS, fold, type Field } from "./search";

/** The search field's pills and panel, after Libris's qualifiers: each
 * chosen filter shows in the field as a pill with a remove link. Clicking in
 * the field opens a panel: a row that searches the text, filters whose values
 * match the text, and the kinds of filter to add. Choosing a kind puts it in
 * the field as a pill being edited, and the list then offers its values only.
 * A pill is always an exact filter (a facet value, a box or a year range),
 * never free text; or, with text, the field it is searched in. */

export type Choice =
  | { key: FacetKey; value: string }
  | { key: "box"; value: number }
  | { key: "years"; from: number | null; to: number | null }
  | { key: "field"; value: Exclude<Field, ""> } // search the typed text in one field only
  | { key: "text" }; // search the typed text, as Enter always did

/** The kinds of filter that can be added from the panel, and what to type
 * before a colon to start one ("person:", "låda:"). */
export const SCOPES = [
  { key: "person", label: "Person", typed: ["person"] },
  { key: "titel", label: "Titel/yrke", typed: ["titel", "yrke"] },
  { key: "signum", label: "Signum", typed: ["signum"] },
  { key: "box", label: "Låda", typed: ["låda", "lada"] },
  { key: "years", label: "Årtal", typed: ["år", "årtal", "ar", "artal"] },
  { key: "sekel", label: "Århundrade", typed: ["århundrade", "sekel"] },
  { key: "typ", label: "Rubriktyp", typed: ["rubriktyp", "typ"] },
  { key: "lank", label: "Länkar", typed: ["länkar", "lankar", "länk", "lank"] },
] as const;
export type Scope = (typeof SCOPES)[number]["key"];

export interface Suggestion {
  choice: Choice;
  kind: string; // what it filters on: "Person", "Signum" …
  label: string;
  count: number; // cards in the whole catalogue
}

/** What a pill takes away from the route when removed. */
export type Without = { field?: ""; box?: null; from?: null; to?: null; facets?: Selected };

export interface Pill {
  kind: string;
  label: string;
  without: Without;
}

interface Filters {
  q: string;
  field: Field;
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
  if (v.startsWith("s:") && SERIES_LABELS[name]) return `${name} ${SERIES_LABELS[name]}`;
  return name;
}

const label = (key: FacetKey, v: string) => (key === "signum" ? signumLabel(v) : valueLabel(key, v));

/** The pills for a route's filters, in the order the sidebar lists them:
 * Rubriktyp, Person, Titel/yrke, Tid (years, then centuries), Signum, Länkar, Låda. */
export function pillsFor(r: Filters, boxLabel: (n: number) => string): Pill[] {
  const pills: Pill[] = [];
  const facet = (key: FacetKey) => {
    for (const v of r.facets[key])
      pills.push({
        kind: FACET_LABEL[key],
        label: label(key, v),
        without: { facets: { ...r.facets, [key]: r.facets[key].filter((x) => x !== v) } },
      });
  };
  // set by the card page's links ("Nämnda personer") and the signum row below
  if (r.field && r.q) pills.push({ kind: "Sökt i", label: FIELDS[r.field].label, without: { field: "" } });
  facet("typ");
  facet("person");
  facet("titel");
  if (r.from || r.to)
    pills.push({
      kind: "Årtal",
      label: r.from && r.to ? `${r.from}–${r.to}` : r.from ? `${r.from}–` : `–${r.to}`,
      without: { from: null, to: null },
    });
  facet("sekel");
  facet("signum");
  facet("lank");
  if (r.box) pills.push({ kind: "Låda", label: boxLabel(r.box).replace(/^Låda /, ""), without: { box: null } });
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

const sv = (a: string, b: string) => a.localeCompare(b, "sv", { sensitivity: "base" });

/** The boxes whose alphabetical range takes the text: "strindberg" is in
 * Str-Sva, as in the physical catalogue. */
function boxesFor(text: string, boxes: Box[]): Box[] {
  const t = text.trim().toLowerCase();
  if (!/^\p{L}/u.test(t)) return [];
  return boxes.filter((b) => {
    const [from, to = from] = b.range.toLowerCase().split("-");
    return sv(t, from) >= 0 && sv(t.slice(0, to.length), to) <= 0;
  });
}

/** "1750", "1700-1750", "1700–", "–1750": a year range. */
function yearRange(text: string): { from: number | null; to: number | null } | null {
  const m = text.trim().match(/^(\d{3,4})?\s*([-–]\s*(\d{3,4})?)?$/);
  if (!m || (!m[1] && !m[3])) return null;
  const from = m[1] ? Number(m[1]) : null;
  const to = m[3] ? Number(m[3]) : m[2] ? null : from;
  return from && to && from > to ? { from: to, to: from } : { from, to };
}

const MANY = 8; // values listed for a chosen kind of filter

const person = (v: string, n: number): Suggestion => ({ choice: { key: "person", value: v }, kind: "Person", label: v, count: n });
const signum = (v: string, n: number): Suggestion => ({ choice: { key: "signum", value: v }, kind: "Signum", label: signumLabel(v), count: n });
const box = (b: Box): Suggestion => ({ choice: { key: "box", value: b.box }, kind: "Låda", label: `${b.box} (${b.range})`, count: b.cards });

/** Titles and occupations whose words the text starts: "lands" finds
 * landshövding and vice landshövding; the most used first. */
function titles(terms: string[], all: Counts, chosen: Filters, limit: number): Suggestion[] {
  return [...all.titel]
    .filter(([v]) => !chosen.facets.titel.includes(v) && (!terms.length || nameMatches(v, terms)))
    .sort(([a, n], [b, m]) => m - n || sv(a, b))
    .slice(0, limit)
    .map(([v, n]) => ({ choice: { key: "titel", value: v }, kind: "Titel/yrke", label: v, count: n }));
}

function persons(terms: string[], all: Counts, chosen: Filters, limit: number): Suggestion[] {
  // those whose surname the text starts, then the rest; each by cards
  const first = terms[0] ?? "";
  return [...all.person]
    .filter(([v]) => !chosen.facets.person.includes(v) && nameMatches(v, terms))
    .sort(([a, n], [b, m]) => Number(wordsOf(b)[0]?.startsWith(first)) - Number(wordsOf(a)[0]?.startsWith(first)) || m - n || sv(a, b))
    .slice(0, limit)
    .map(([v, n]) => person(v, n));
}

/** Shelfmarks the text starts, ignoring spaces and dots ("l147" finds
 * "L 147"), and classes whose subject has a word it starts ("teol" finds
 * A Teologi); the shortest first, so a series comes before its volumes. With
 * no text: the letters and named classes, the largest first. */
function signa(text: string, all: Counts, chosen: Filters, limit: number): Suggestion[] {
  const want = compact(text);
  const bySubject = (v: string) =>
    v.startsWith("k:") && (CLASS_LABELS[v.slice(2)] ?? "").split(/\s+/).some((w) => compact(w).startsWith(want));
  return [...all.signum]
    .filter(([v]) => !chosen.facets.signum.includes(v) && (want ? compact(valueLabel("signum", v)).startsWith(want) || bySubject(v) : v.startsWith("k:")))
    .sort(([a, n], [b, m]) => (want ? a.length - b.length : 0) || m - n)
    .slice(0, limit)
    .map(([v, n]) => signum(v, n));
}

/** The values of one kind of filter that match the text; with no text, the
 * most used, or all of a short list. */
function suggestIn(scope: Scope, text: string, all: Counts, boxes: Box[], chosen: Filters): Suggestion[] {
  const terms = wordsOf(text);
  switch (scope) {
    case "person":
      return persons(terms, all, chosen, MANY);
    case "titel":
      return titles(terms, all, chosen, MANY);
    case "signum":
      return signa(text, all, chosen, MANY);
    case "box": {
      const no = text.trim().match(/^\d{1,2}$/);
      const found = !text.trim() ? boxes : no ? boxes.filter((b) => String(b.box).startsWith(no[0])) : boxesFor(text, boxes);
      return found.filter((b) => b.box !== chosen.box).map(box);
    }
    case "years": {
      const r = yearRange(text);
      if (!r) return [];
      const label = r.from === r.to ? String(r.from) : `${r.from ?? ""}–${r.to ?? ""}`;
      return [{ choice: { key: "years", ...r }, kind: "Årtal", label, count: 0 }];
    }
    case "sekel": {
      const y = text.trim().match(/^\d{1,4}/);
      return [...all.sekel]
        .filter(([c]) => !chosen.facets.sekel.includes(c) && (!y || c.startsWith(y[0]) || String(Math.floor(Number(y[0]) / 100) * 100) === c))
        .sort(([a], [b]) => Number(a) - Number(b))
        .map(([c, n]) => ({ choice: { key: "sekel", value: c }, kind: "Århundrade", label: `${c}-talet`, count: n }));
    }
    case "typ":
      return Object.entries(KINDS)
        .filter(([v, name]) => all.typ.get(v) && !chosen.facets.typ.includes(v) && fold(name).startsWith(fold(text.trim())))
        .map(([v, name]) => ({ choice: { key: "typ", value: v }, kind: "Rubriktyp", label: name, count: all.typ.get(v)! }));
    case "lank":
      return Object.entries(LINK_VALUES)
        .filter(([v, name]) => all.lank.get(v) && !chosen.facets.lank.includes(v) && fold(name).startsWith(fold(text.trim())))
        .map(([v, name]) => ({ choice: { key: "lank", value: v }, kind: "Länkar", label: name, count: all.lank.get(v)! }));
  }
}

/** Filters that match the typed text, best first: a box, a century or a
 * heading type when the text names one, then persons, titles and shelfmarks.
 * `all` is the facet counts over the whole catalogue. Values already chosen
 * are left out. With a scope, only that kind of filter. */
export function suggest(q: string, all: Counts, boxes: Box[], chosen: Filters, scope: Scope | null = null): Suggestion[] {
  if (scope) return suggestIn(scope, q, all, boxes, chosen);
  const text = q.trim();
  const terms = wordsOf(text);
  if (!terms.length || compact(text).length < 2) return [];
  const out: Suggestion[] = [];

  // "l 147:1", "Ep S 12": search the text as a shelfmark only
  if (chosen.field !== "signum" && shelfValues(text.charAt(0).toUpperCase() + text.slice(1)).length)
    out.push({ choice: { key: "field", value: "signum" }, kind: "Signum", label: text, count: 0 });

  // "45", "låda 45"
  const boxNo = text.match(/^(?:l[åa]da\s*)?(\d{1,2})$/i);
  if (boxNo) {
    const b = boxes.find((x) => x.box === Number(boxNo[1]));
    if (b && chosen.box !== b.box) out.push(box(b));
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

  const people = persons(terms, all, chosen, 5);
  // a title needs three letters: "pro" is professor, "a" is nothing yet
  const roles = compact(text).length >= 3 ? titles(terms, all, chosen, 3) : [];
  const shelf = /\p{L}/u.test(compact(text)) ? signa(text, all, chosen, 4) : [];
  // text that is a shelfmark as typed ("Ep S", "L 147") wants shelfmarks first
  const isShelf = shelf.some((x) => compact(valueLabel("signum", (x.choice as { value: string }).value)) === compact(text));
  return [...out, ...(isShelf ? [...shelf, ...people, ...roles] : [...people, ...roles, ...shelf])];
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

// ---------- the panel ----------

const ICON_SEARCH = `<svg class="size-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/></svg>`;
const ICON_ENTER = `<svg class="size-4 shrink-0" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M13 3v5.5a1.5 1.5 0 0 1-1.5 1.5H3M6 7 3 10l3 3"/></svg>`;
const ICON_FILTER = `<svg class="size-4 shrink-0" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" aria-hidden="true"><path d="M2 4h12M4.5 8h7M7 12h2"/></svg>`;

/** What to show while a kind of filter waits for its value. */
const HINTS: Partial<Record<Scope, string>> = {
  person: "Skriv ett namn, t.ex. Strindberg",
  titel: "Skriv en titel eller ett yrke, t.ex. landshövding eller målare",
  signum: "Skriv ett signum, t.ex. L 147 eller Ep S",
  box: "Skriv ett nummer, eller ett namn för att se vilken låda det står i",
  years: "Skriv ett år eller ett intervall, t.ex. 1750 eller 1700–1750",
};

export interface Panel {
  /** A kind of filter is being edited: the text is its value, not a search. */
  scoped: () => boolean;
  refresh: () => void;
}

/**
 * The search field as a combobox (WAI-ARIA 1.2) whose popup is Libris's
 * panel. Focus or a click opens it. ↓ and ↑ move through its rows, Enter
 * takes the marked one; the first row, marked from the start, searches the
 * text as Enter always did. Esc closes the panel. The filter kinds under the
 * list are buttons; Tab reaches them.
 */
export function initPanel(
  input: HTMLInputElement,
  form: HTMLElement,
  find: (q: string, scope: Scope | null) => Suggestion[],
  choose: (s: Suggestion) => void,
): Panel {
  const panel = form.querySelector<HTMLElement>("#search-panel")!;
  const list = panel.querySelector<HTMLElement>("#suggestions")!;
  const hint = panel.querySelector<HTMLElement>("#search-hint")!;
  const kinds = panel.querySelector<HTMLElement>("#filter-kinds")!;
  const editing = form.querySelector<HTMLElement>("#editing")!;
  const helpToggle = panel.querySelector<HTMLElement>("#help-toggle")!;
  const help = panel.querySelector<HTMLElement>("#search-help")!;
  let items: Suggestion[] = [];
  let active = -1;
  let scope: Scope | null = null;

  kinds.innerHTML = `<span class="flex items-center gap-1.5 text-xs text-subtle">${ICON_FILTER}Lägg till filter</span>`
    + SCOPES.map(({ key, label }) => `<button type="button" data-scope="${key}"
        class="rounded border border-chip-line bg-chip px-2 py-0.5 text-xs text-body transition-colors hover:bg-chip-hover">${label}</button>`).join("");

  const mark = (i: number) => {
    active = i;
    for (const li of list.querySelectorAll<HTMLElement>("[role=option]")) li.setAttribute("aria-selected", String(Number(li.dataset.i) === i));
    if (i < 0) input.removeAttribute("aria-activedescendant");
    else {
      input.setAttribute("aria-activedescendant", `suggestion-${i}`);
      list.querySelector(`#suggestion-${i}`)?.scrollIntoView({ block: "nearest" });
    }
  };

  const close = () => {
    panel.hidden = true;
    help.hidden = true; // folded again next time
    helpToggle.setAttribute("aria-expanded", "false");
    input.setAttribute("aria-expanded", "false");
    mark(-1);
  };

  const render = () => {
    const text = input.value;
    items = find(text, scope);
    // the search row first, when there is text to search and no filter waiting for it
    if (!scope && text.trim()) items.unshift({ choice: { key: "text" }, kind: "", label: text.trim(), count: 0 });
    const terms = wordsOf(text);
    list.innerHTML = items
      .map((s, i) =>
        s.choice.key === "text" || s.choice.key === "field"
          ? `<li role="option" id="suggestion-${i}" data-i="${i}" aria-selected="false"
                class="mx-1 my-0.5 flex cursor-pointer items-center gap-3 rounded px-2.5 py-2 text-sm font-medium text-link aria-selected:bg-chip">
               ${ICON_SEARCH}<span class="min-w-0 flex-1 truncate">${s.choice.key === "field" ? `Sök ”${esc(s.label)}” som ${FIELDS[s.choice.value].label.toLowerCase()}` : `Sök efter ”${esc(s.label)}”`}</span>${i === 0 ? ICON_ENTER : ""}
             </li>`
          : `<li role="option" id="suggestion-${i}" data-i="${i}" aria-selected="false"
                class="mx-1 flex cursor-pointer items-baseline gap-3 rounded px-2.5 py-2 text-sm aria-selected:bg-hover">
               <span class="w-20 shrink-0 text-2xs text-subtle">${esc(s.kind)}</span>
               <span class="min-w-0 flex-1">${emphasise(s.label, terms)}</span>
               ${s.count ? `<span class="shrink-0 text-2xs text-subtle tabular-nums">${s.count.toLocaleString("sv")} kort</span>` : ""}
             </li>`,
      )
      .join("");
    hint.textContent = scope && !items.length ? (text.trim() ? "Inga träffar" : HINTS[scope] ?? "") : "";
    hint.hidden = !hint.textContent;
    kinds.hidden = scope !== null;
    editing.innerHTML = scope
      ? `<span class="inline-flex items-center gap-1 rounded-md border border-dashed border-accent bg-chip py-0.5 pr-1 pl-2 text-xs leading-6 font-medium">
           ${SCOPES.find((x) => x.key === scope)!.label}
           <button type="button" data-cancel class="flex items-center rounded px-1 text-subtle hover:bg-chip-hover hover:text-body" aria-label="Avbryt filtret">
             <svg class="size-3" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="m3 3 6 6M9 3 3 9"/></svg>
           </button>
         </span>`
      : "";
    input.toggleAttribute("data-scoped", scope !== null); // hides the placeholder
    panel.hidden = false;
    input.setAttribute("aria-expanded", "true");
    // the first row is what Enter does; with a filter waiting, its first value
    mark(items.length ? 0 : -1);
  };

  const setScope = (s: Scope | null) => {
    scope = s;
    input.focus();
    render();
  };

  const take = (i: number) => {
    const s = items[i];
    if (!s) return;
    scope = null;
    editing.innerHTML = "";
    input.removeAttribute("data-scoped");
    close();
    choose(s);
  };

  input.addEventListener("focus", render);
  input.addEventListener("click", () => panel.hidden && render());
  input.addEventListener("input", () => {
    // "person:", "låda: 45" starts that kind of filter
    const typed = !scope && input.value.match(/^\s*([\p{L}]+):\s*(.*)$/u);
    const kind = typed && SCOPES.find((x) => (x.typed as readonly string[]).includes(typed[1].toLowerCase()));
    if (typed && kind) {
      input.value = typed[2];
      scope = kind.key;
    }
    render();
  });
  // keystrokes are the combobox's; run before the page's own handlers
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (panel.hidden) render();
      if (!items.length) return;
      e.preventDefault();
      const next = active + (e.key === "ArrowDown" ? 1 : -1);
      mark(next < 0 ? items.length - 1 : next >= items.length ? 0 : next);
    } else if (e.key === "Enter") {
      if (active >= 0) {
        e.preventDefault();
        take(active);
      } else if (scope) e.preventDefault(); // nothing to search while a filter waits for its value
    } else if (e.key === "Escape") {
      if (panel.hidden && !scope) return;
      e.preventDefault();
      e.stopPropagation();
      if (scope) setScope(null);
      else close();
    } else if (e.key === "Backspace" && scope && !input.value) {
      e.preventDefault();
      e.stopImmediatePropagation(); // not the page's "remove the last pill"
      setScope(null);
    }
  });
  // mousedown, so the input keeps focus and the panel stays open
  panel.addEventListener("mousedown", (e) => {
    if ((e.target as HTMLElement).closest("[role=option], [data-scope]")) e.preventDefault();
  });
  // the help text, folded out under the panel's last row
  helpToggle.addEventListener("click", () => {
    help.hidden = !help.hidden;
    helpToggle.setAttribute("aria-expanded", String(!help.hidden));
  });
  panel.addEventListener("click", (e) => {
    const t = e.target as HTMLElement;
    const li = t.closest<HTMLElement>("[role=option]");
    if (li) return take(Number(li.dataset.i));
    const b = t.closest<HTMLElement>("[data-scope]");
    if (b) setScope(b.dataset.scope as Scope);
  });
  panel.addEventListener("mousemove", (e) => {
    const li = (e.target as HTMLElement).closest<HTMLElement>("[role=option]");
    if (li && Number(li.dataset.i) !== active) mark(Number(li.dataset.i));
  });
  editing.addEventListener("mousedown", (e) => e.preventDefault());
  editing.addEventListener("click", (e) => {
    if ((e.target as HTMLElement).closest("[data-cancel]")) setScope(null);
  });
  // close when focus leaves the field and its panel, e.g. by Tab past the filter kinds
  form.addEventListener("focusout", (e) => {
    if (!form.contains(e.relatedTarget as Node | null)) {
      scope = null;
      editing.innerHTML = "";
      input.removeAttribute("data-scoped");
      close();
    }
  });

  return { scoped: () => scope !== null, refresh: () => (panel.hidden ? undefined : render()) };
}
