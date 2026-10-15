import MiniSearch, { type SearchResult } from "minisearch";
import type { SearchDoc } from "./data";

/** Fold case and diacritics so "Akerhielm" finds "Åkerhielm" and "Aakjær". */
export function fold(s: string): string {
  return s
    .toLowerCase()
    .replace(/æ/g, "ae")
    .replace(/ø/g, "o")
    .replace(/œ/g, "oe")
    .replace(/ß/g, "ss")
    .normalize("NFKD") // also "2ʳ" -> "2r", "ˣ" -> "x"
    .replace(/[̀-ͯ]/g, "");
}

// Split on anything that is not a letter or digit, so "L 147:1" -> l, 147, 1.
const tokenize = (s: string) => s.split(/[^\p{L}\p{N}]+/u).filter(Boolean);

export function buildIndex(docs: SearchDoc[]): MiniSearch<SearchDoc> {
  const ms = new MiniSearch<SearchDoc>({
    fields: ["h", "s", "d", "m", "n", "t"],
    storeFields: ["id", "m", "k"],
    tokenize,
    processTerm: (t) => fold(t) || null,
    searchOptions: {
      boost: { s: 4, h: 3, m: 2, d: 1.5, n: 1.2 },
      combineWith: "AND",
      prefix: (term) => term.length >= 3,
      fuzzy: (term) => (term.length >= 5 ? 0.2 : false),
    },
  });
  ms.addAll(docs);
  return ms;
}

export type Field = "" | "person" | "plats" | "organisation" | "verk" | "ovrigt" | "signum";

/** Search modes, with the heading kind each one is limited to. */
export const FIELDS: Record<Exclude<Field, "">, { label: string; kind?: string }> = {
  person: { label: "Person", kind: "person" },
  plats: { label: "Plats", kind: "place" },
  organisation: { label: "Organisation", kind: "org" },
  verk: { label: "Verk", kind: "work" },
  ovrigt: { label: "Ämne/övrigt", kind: "other" },
  signum: { label: "Signum" },
};

/** Letters and digits only, folded: "L 147:1" -> "l1471". */
const compact = (s: string) => fold(s).replace(/[^\p{L}\p{N}]+/gu, "");

type Pass = { fields?: string[]; keep?: (r: SearchResult) => boolean };

/** Run the passes in order, first all with exact spellings (and prefixes), then
 * all again allowing near spellings, so "Moberg" lists Moberg before Boberg.
 * Each card appears once, at its first and best place. */
function tiered(ms: MiniSearch<SearchDoc>, q: string, passes: Pass[], inBox: (r: SearchResult) => boolean,
                withFuzzy: boolean): SearchResult[] {
  const seen = new Set<string>();
  const out: SearchResult[] = [];
  for (const fuzzy of withFuzzy ? [false, undefined] : [false])
    for (const { fields, keep } of passes)
      for (const r of ms.search(q, {
        ...(fields ? { fields } : {}),
        ...(fuzzy === false ? { fuzzy: false } : {}),
        filter: (r) => inBox(r) && (!keep || keep(r)) && !seen.has(r.id),
      })) {
        seen.add(r.id);
        out.push(r);
      }
  return out;
}

/** fuzzy=false: exact spellings and prefixes only. */
export function search(ms: MiniSearch<SearchDoc>, q: string, box?: number, field: Field = "", fuzzy = true): SearchResult[] {
  const prefix = box ? String(box).padStart(2, "0") + "-" : null;
  const inBox = (r: SearchResult) => !prefix || r.id.startsWith(prefix);
  if (field === "person") {
    // Cards about the person (a person heading), then cards where NER found the
    // name in the description or references.
    return tiered(ms, q, [{ fields: ["h", "s", "d"], keep: (r) => r.k === "person" }, { fields: ["n"] }], inBox, fuzzy);
  }
  if (field === "plats" || field === "organisation" || field === "verk" || field === "ovrigt") {
    const kind = FIELDS[field].kind;
    return tiered(ms, q, [{ fields: ["h"], keep: (r) => r.k === kind }], inBox, fuzzy);
  }
  if (field === "signum") {
    // Shelfmarks must contain the query as typed, ignoring spaces and punctuation,
    // so "L 147:1" finds "L 147:1" and "L 147:12" but not "L 1:147".
    const want = compact(q);
    return ms.search(q, {
      fields: ["m"], fuzzy: false,
      filter: (r) => inBox(r) && String(r.m).split(" ; ").some((m) => compact(m).includes(want)),
    });
  }
  return tiered(ms, q, [{}], inBox, fuzzy);
}

/** Query terms (folded) for highlighting. */
export const queryTerms = (q: string) => tokenize(q).map(fold).filter((t) => t.length > 0);
