import type { SearchDoc } from "./data";

/** Facets over a result list, or the whole catalogue. Values within a facet
 * combine with OR, facets with AND. Each facet's counts are taken over the
 * hits that pass the other facets, so a count says how many cards choosing
 * that value would give. */

export type FacetKey = "typ" | "sekel" | "signum" | "person" | "titel" | "lank";
export type Selected = Record<FacetKey, string[]>;
export type Counts = Record<FacetKey, Map<string, number>>;

export const FACETS: { key: FacetKey; label: string }[] = [
  { key: "typ", label: "Rubriktyp" },
  { key: "sekel", label: "Århundrade" },
  { key: "signum", label: "Signum" },
  { key: "person", label: "Person" },
  { key: "titel", label: "Titel/yrke" },
  { key: "lank", label: "Länkar" },
];

/** Separator of chosen values in the URL. Person values have a comma of their
 * own ("Ahnlund, Nils"). */
export const facetSep = (key: FacetKey) => (key === "person" ? ";" : ",");

export const KINDS: Record<string, string> = {
  person: "Person", place: "Plats", org: "Organisation", work: "Verk", other: "Ämne/övrigt",
};

/** Values of the Länkar facet, in their order: the sites a card links to
 * (see pipeline/links.py), or none. */
export const LINK_VALUES: Record<string, string> = {
  manuscripta: "manuscripta.se", arken: "arken.kb.se", ingen: "Inga länkar",
};

/** Subject of each shelfmark letter. Only A is confirmed so far; add the
 * others as they are known and they show next to the letter. */
export const CLASS_LABELS: Record<string, string> = {
  A: "Teologi",
};

// Only shelfmarks of the forms KB uses count; anything else the OCR or the
// parser took for a shelfmark (formats, years, titles) gives no facet value.
// The lettered series, in normalized form ("D 944", "Fl 9", "Vp 11d", "Vö 27"),
// and Ep, the letters, by the writer's initial ("Ep S 53"):
const SERIES_RE = /^(?:[A-DFH-Y]|[FHIJ][a-x]|Sh|V[a-xö]|Ep [A-ZÅÄÖ]) \d{1,4}[a-z]?$/;
// and the named ones, as typed, each with the name it is listed under and how
// its volume is named (null: no volumes). Autografsamlingen is listed under
// Signum before the letters, the others after them in this order:
const fmt = (f: string) => (/^fol$/i.test(f) ? "Fol." : f.replace(/:0$/, ":o")); // "4:0" is the OCR's 4:o
const SIGNUM_FIRST: [RegExp, string, null][] = [
  [/^(?:Autogr|Autogf|Autogäf|Aytogr|Autrogr)/i, "Autografsamlingen", null],
];
const NAMED_SIGNA: [RegExp, string, ((m: RegExpMatchArray) => string) | null][] = [
  // "Isl. papp. 4:o nr 72", "Isl.perg. fol.10", "Cod. Isl. Papp. 4:o., Nr 53", and the
  // number first: "Isl. perg. nr 33 4:o" (as pipeline/links.py reads them)
  [/^(?:Cod\.?\s?)?Isl\.?\s?-?\s?(Perg|Papp)\.?[\s,.-]*(?:(Fol|4:[o0]|8:[o0]|12:[o0])\.?[\s,.-]*(?:nr|n:o)?\.?\s?(\d{1,4})|(?:nr|n:o)?\.?\s?(\d{1,4})\s?,?\s?(Fol|4:[o0]|8:[o0]|12:[o0]))(?!\d)/i, "Isl.",
    (m) => `${m[1][0].toUpperCase()}${m[1].slice(1).toLowerCase()}. ${fmt(m[2] ?? m[5])} ${m[3] ?? m[4]}`],
  [/^Engestr\s?\.\s?([BC])\.\s?([IVXLC]+)\.\s?(\d+)(?:\s?\.\s?(\d+))?/, "Engestr.",
    (m) => [m[1], m[2], m[3], m[4]].filter(Boolean).join(".")],
  // E.S. is Engestr.; its unsigned volumes: "E.S. Osign. 20:3"
  [/^E\.\s?S\.\s?Osign\.\s?(\d{1,4})/, "Engestr.", (m) => `Osign. ${m[1]}`],
  [/^Huseby\s(\d{1,4})(?:\s?([a-z])(?!\p{L}))?/u, "Huseby", (m) => `${m[1]}${m[2] ?? ""}`],
  // "Rål. 4:o 174", also written out: "Rålamb. saml. Fol. nr 22", "Rålamb.s. 4:0, nr.100", "Rålamb. Fol. N:o 94"
  [/^R[åa]l(?:amb|ams)?\.?\s?(?:s(?:aml)?\.\s?)?(Fol|4:[o0]|8:[o0]|12:[o0])\.?,?\s?(?:(?:nr|N:o)[.,]?\s?)?(\d{1,4})(?:\s?([a-z])(?!\p{L}))?/iu, "Rål.",
    (m) => `${fmt(m[1])} ${m[2]}${m[3] ?? ""}`],
  // Carlheim-Gyllenskölds Strindbergsarkiv, by volume: "SgA:6,1", "SgA: 9", "SgA:Börjesson 18"
  [/^SgA\s?:\s?(\d{1,3}|(?:Bonnier|Börjesson)\s?\d{1,3})(?!\d)/, "SgA", (m) => m[1].replace(/(\D)\s?(\d)/, "$1 $2")],
  [/^SgKB Smirnoff/, "SgKB Smirnoff", null],
  [/^Sg\s?K\s?B/, "SgKB", null], // "SgKB: doss. 2", "Sg KB doss. 1", "SgK Bdoss.: 1"
  // papers about Nelly Sachs, by accession: "NS 1974/98:3 Edfelt", "NS 1984/78 Lamm [L 90]"
  [/^NS\s?(\d{4}\/\d{1,3})(?!\d)/, "NS", (m) => m[1]],
  [/^Acc\.?\s?(\d{4}\/\d{1,3})/i, "Acc.", (m) => m[1]], // "Acc. 1982/73", "acc. 1987/10 [L]", "Acc 2012/51"
  // deposits, by number: "Dep. 111", "DEP. 298", "Dep.303 kapsel I:F", "Depos. 40"
  [/^Dep(?:os)?\.?\s?(\d{1,4})(?!\d)/i, "Dep.", (m) => m[1]],
];
/** Signum's named classes: those before the letters, and those after. */
export const SIGNUM_ORDER = {
  first: SIGNUM_FIRST.map(([, name]) => name),
  last: [...new Set(NAMED_SIGNA.map(([, name]) => name))],
};
// and these under Samlingar (none on the cards so far):
const NAMED: [RegExp, string][] = [
  [/^Til\.\s?(?:Esp|Fr|It|Lat|Ty)\.\s?\d{1,4}/, "Til."],
  [/^Cod\.\s?Orient\.\s?\d{1,4}/, "Cod. Orient."],
  [/^Osign\./, "Osign."],
];

// Series letters, a volume number and an optional letter after it, however
// spaced and dotted: "D. 944", "A.77 a", "I. t. 23", "V.p.20". Parts after
// the volume ("L 69:190") are left out.
const VOLUME_RE = /^([A-ZÅÄÖ])(?:\s?\.?\s?([a-zåäöA-ZÅÄÖ])(?!\p{L}))?\s?\.?\s?(\d+)(?:\s?([a-z])(?!\p{L}))?/u;

/** Shelfmark values of a card: "k:L" for the letter (subject class), "s:Fl"
 * for a lettered series, "v:Fl 9" for a volume in it, "k:Rål." for a named
 * class listed with the letters ("v:Rål. 4:o 174"), "c:Til." for one listed
 * under Samlingar. Ep is a class of its own, its series the writers'
 * initials: "k:Ep", "s:Ep S", "v:Ep S 53". */
export function shelfValues(shelfmark: string): string[] {
  // continuation number ("1. L.35"), "i:", "efter", raised x or asterisk
  const s = shelfmark.replace(/^(?:\d{1,2}[.:]\s)?(?:i\s*[:;]\s*|i\s(?=[A-ZÅÄÖ]))?(?:annotation\s+")?(?:efter\s)?[\s*×]*(?:x(?=[A-ZÅÄÖ]))?/, "")
    // the OCR's small letter for the series' capital: "s. 116", "vf 12", "l. 6:2a-p"
    .replace(/^[a-zåäö](?=(?:\s?\.?\s?[a-zåäö])?\s?\.?\s?\d)/, (c) => c.toUpperCase());
  for (const [re, name, volume] of [...SIGNUM_FIRST, ...NAMED_SIGNA]) {
    const m = s.match(re);
    if (m) return volume ? [`k:${name}`, `v:${name} ${volume(m)}`] : [`k:${name}`];
  }
  for (const [re, name] of NAMED) if (re.test(s)) return [`c:${name}`];
  const ep = s.match(/^Ep\s?\.?\s?([A-ZÅÄÖ])\s?\.?\s?(\d+)(?:\s?([a-z])(?!\p{L}))?/u);
  if (ep) {
    const volume = `Ep ${ep[1]} ${ep[2].replace(/^0+(?=\d)/, "")}${ep[3] ?? ""}`;
    return SERIES_RE.test(volume) ? ["k:Ep", `s:Ep ${ep[1]}`, `v:${volume}`] : [];
  }
  const vol = s.match(VOLUME_RE);
  if (!vol) return [];
  const [, letter, sub = "", num, suffix = ""] = vol;
  // "I.S. 51", "VÖ 16": the OCR's capital for the series' small letter
  const series = letter + (/[FHIJV]/.test(letter) ? sub.toLowerCase() : sub);
  const volume = `${series} ${num.replace(/^0+(?=\d)/, "")}${suffix}`;
  return SERIES_RE.test(volume) ? [`k:${letter}`, `s:${series}`, `v:${volume}`] : [];
}

export function valueLabel(key: FacetKey, v: string): string {
  if (key === "typ") return KINDS[v] ?? v;
  if (key === "sekel") return `${v}-talet`;
  if (key === "lank") return LINK_VALUES[v] ?? v;
  if (key === "person" || key === "titel") return v;
  return v.slice(2);
}

/** Facet values of one card. */
export function valuesOf(doc: SearchDoc, years: [number, number][] | undefined): Record<FacetKey, string[]> {
  const centuries = new Set<string>();
  for (const [a, b] of years ?? []) for (let c = Math.floor(a / 100); c <= Math.floor(b / 100); c++) centuries.add(`${c}00`);
  const shelf = new Set<string>();
  for (const s of doc.m ? doc.m.split(" ; ") : []) for (const v of shelfValues(s)) shelf.add(v);
  return {
    typ: doc.k ? [doc.k] : [], sekel: [...centuries], signum: [...shelf],
    person: doc.p ? doc.p.split(" ; ") : [], titel: doc.r ? doc.r.split(" ; ") : [],
    lank: doc.l ? doc.l.split(" ") : ["ingen"],
  };
}

const passes = (v: Record<FacetKey, string[]>, sel: Selected, skip?: FacetKey) =>
  (Object.keys(sel) as FacetKey[]).every((k) => k === skip || !sel[k].length || sel[k].some((x) => v[k].includes(x)));

/** Filter ids by the selected values and count each facet's values. */
export function applyFacets(
  ids: string[],
  values: (id: string) => Record<FacetKey, string[]>,
  sel: Selected,
): { ids: string[]; counts: Counts } {
  const counts = Object.fromEntries(FACETS.map(({ key }) => [key, new Map()])) as Counts;
  const kept: string[] = [];
  for (const id of ids) {
    const v = values(id);
    if (passes(v, sel)) kept.push(id);
    for (const { key } of FACETS)
      if (passes(v, sel, key)) for (const x of v[key]) counts[key].set(x, (counts[key].get(x) ?? 0) + 1);
  }
  return { ids: kept, counts };
}
