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

/** Where a "Se:" reference leads: the first of a few searches that finds
 * another card. "Collijn, I., Anteckningar ..." names a person, so first the
 * surname among persons; then the reference's lead words, fewer and fewer
 * ("Missale plenum. Fotogr. ..." -> "Missale plenum" -> "Missale"). */
export function seeTarget(ms: MiniSearch<SearchDoc>, ref: string, selfId: string): { q: string; field?: Field; hits: number } {
  const clean = ref.replace(/^[\s\["'+]+/, "");
  const tries: { q: string; field?: Field }[] = [];
  // "= Rålamb. Fol., nr.52." / "= Vf. 65. (Cedergren)": a shelfmark
  const shelf = clean.match(/^=\s*([^()]+?)[.\s-]*(?:\(|$)/);
  if (shelf) tries.push({ q: shelf[1], field: "signum" });
  const person = clean.match(/^([\p{Lu}][\p{L}'-]+(?: (?:af|von|de|van) [\p{Lu}][\p{L}'-]+)?),\s*\p{Lu}/u);
  if (person) tries.push({ q: person[1], field: "person" });
  const words = clean.split(/[.:;=,\]]\s|\s-\s|[.:;\]]$/)[0].trim().split(/\s+/).filter(Boolean);
  for (const n of [4, 2, 1]) if (words.length >= n) tries.push({ q: words.slice(0, n).join(" ") });
  for (const t of tries) {
    const hits = search(ms, t.q, undefined, t.field ?? "").filter((h) => h.id !== selfId).length;
    if (hits) return { ...t, hits };
  }
  return { ...(tries[0] ?? { q: clean.slice(0, 60) }), hits: 0 };
}

/** Query terms (folded) for highlighting. */
export const queryTerms = (q: string) => tokenize(q).map(fold).filter((t) => t.length > 0);

// straight and typographic quotes: "…", ”…”, „…“, «…»
const QUOTE = /["“”„«»]/;

/** A phrase in quotes: its words, folded. Until its quote is closed, its last
 * word may be the start of a word, so the hits stay while it is typed. */
export interface Phrase {
  words: string[];
  open: boolean;
}

/** The phrases in a query: `"Carl Gustaf" brev` has one. */
export function phrases(q: string): Phrase[] {
  const parts = q.split(QUOTE);
  const out: Phrase[] = [];
  for (let i = 1; i < parts.length; i += 2) {
    const words = tokenize(parts[i]).map(fold).filter(Boolean);
    if (words.length) out.push({ words, open: i === parts.length - 1 });
  }
  return out;
}

/** Is the word (folded) the phrase's j-th word? */
export const phraseWord = (p: Phrase, j: number, w: string) =>
  p.open && j === p.words.length - 1 ? w.startsWith(p.words[j]) : w === p.words[j];

/** Does the text have the phrase's words next to each other, in order? The
 * words are whole words, without prefixes or near spellings. */
export function hasPhrase(text: string, p: Phrase): boolean {
  const words = tokenize(text).map(fold);
  const n = p.words.length;
  for (let i = 0; i + n <= words.length; i++) if (p.words.every((_, j) => phraseWord(p, j, words[i + j]))) return true;
  return false;
}

/** What to mark in the text of the hits: the words outside quotes one by
 * one, and each phrase only where it stands whole. */
export interface Marks {
  words: string[];
  phrases: Phrase[];
}
export function marksFor(q: string, field: Field = ""): Marks {
  if (field === "signum") return { words: queryTerms(q), phrases: [] }; // no phrases in shelfmarks
  const outside = q.split(QUOTE).filter((_, i) => i % 2 === 0).join(" ");
  return { words: queryTerms(outside), phrases: phrases(q) };
}
