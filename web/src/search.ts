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
    storeFields: ["id"],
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

export function search(ms: MiniSearch<SearchDoc>, q: string, box?: number): SearchResult[] {
  const filter = box ? (r: SearchResult) => r.id.startsWith(String(box).padStart(2, "0") + "-") : undefined;
  return ms.search(q, { filter });
}

/** Query terms (folded) for highlighting. */
export const queryTerms = (q: string) => tokenize(q).map(fold).filter((t) => t.length > 0);
