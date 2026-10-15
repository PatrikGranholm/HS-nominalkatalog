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
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "");
}

// Split on anything that is not a letter or digit, so "L 147:1" -> l, 147, 1.
const tokenize = (s: string) => s.split(/[^\p{L}\p{N}]+/u).filter(Boolean);

export function buildIndex(docs: SearchDoc[]): MiniSearch<SearchDoc> {
  const ms = new MiniSearch<SearchDoc>({
    fields: ["h", "s", "d", "m", "t"],
    storeFields: ["id", "m"],
    tokenize,
    processTerm: (t) => fold(t) || null,
    searchOptions: {
      boost: { s: 4, h: 3, m: 2, d: 1.5 },
      combineWith: "AND",
      prefix: (term) => term.length >= 3,
      fuzzy: (term) => (term.length >= 5 ? 0.2 : false),
    },
  });
  ms.addAll(docs);
  return ms;
}

export type Field = "" | "person" | "signum";

/** Letters and digits only, folded: "L 147:1" -> "l1471". */
const compact = (s: string) => fold(s).replace(/[^\p{L}\p{N}]+/gu, "");

export function search(ms: MiniSearch<SearchDoc>, q: string, box?: number, field: Field = ""): SearchResult[] {
  const prefix = box ? String(box).padStart(2, "0") + "-" : null;
  const inBox = (r: SearchResult) => !prefix || r.id.startsWith(prefix);
  if (field === "person") {
    // The heading: name, life dates and title, not names mentioned in the description.
    return ms.search(q, { fields: ["h", "s", "d"], filter: inBox });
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
  return ms.search(q, { filter: inBox });
}

/** Query terms (folded) for highlighting. */
export const queryTerms = (q: string) => tokenize(q).map(fold).filter((t) => t.length > 0);
