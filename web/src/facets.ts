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
/** The chosen values of a facet as the URL gives them. A shelfmark value can
 * have a comma of its own ("s:Eichhorn, Konsthist. saml."): only a comma
 * before the next value's level separates. */
export const splitFacet = (key: FacetKey, s: string) =>
  s.split(key === "signum" ? /,(?=[ksv]:)/ : facetSep(key)).filter(Boolean);

export const KINDS: Record<string, string> = {
  person: "Person", place: "Plats", org: "Organisation", work: "Verk", other: "Ämne/övrigt",
};

/** Values of the Länkar facet, in their order: the sites a card links to
 * (see pipeline/links.py), or none. */
export const LINK_VALUES: Record<string, string> = {
  manuscripta: "manuscripta.se", arken: "arken.kb.se", riksarkivet: "riksarkivet.se", ingen: "Inga länkar",
};

/** Subject of each shelfmark letter. Only A is confirmed so far; add the
 * others as they are known and they show next to the letter. */
// the letters' subjects from the department's list of its shelfmarks
// (SignumHS.docx, KSy 2014); G is vacant, and C and K are both Danica
export const CLASS_LABELS: Record<string, string> = {
  A: "Teologi",
  B: "Juridik",
  C: "Danica",
  D: "Historia",
  Ep: "Brevsamlingar",
  F: "Fornkunskap",
  H: "Genealogi",
  I: "Biografi",
  J: "Sällskap",
  K: "Danica",
  L: "Enskilda arkiv",
  M: "Geografi",
  N: "Språkvetenskap",
  O: "Undervisning",
  P: "Filosofi",
  Q: "Film",
  R: "Litteraturhistoria",
  S: "Skön konst",
  T: "Teater",
  U: "Bibliografi",
  V: "Vitterhet",
  X: "Diverse",
  Y: "Heraldik",
  MfH: "Mikrofilm",
};
/** What a collection's short name stands for, shown next to it. */
export const SERIES_LABELS: Record<string, string> = {
  LA: "Frisinnade Landsföreningens arkiv", // handed over to Riksarkivet in 1990
};

// Only shelfmarks of the forms KB uses count; anything else the OCR or the
// parser took for a shelfmark (formats, years, titles) gives no facet value.
// The lettered series, in normalized form ("D 944", "Fl 9", "Vp 11d", "Vö 27"),
// and Ep, the letters, by the writer's initial ("Ep S 53") or without one ("Ep 4"):
const SERIES_RE = /^(?:[A-DFH-Y]|[FHIJ][a-zåäö]|Sh|V[a-xö]|Ep [A-ZÅÄÖ]|Ep) \d{1,4}[a-z]?$/;
// and the named ones, as typed, each with the name it is listed under and how
// its volume is named (null: no volumes). The autograph collections are listed
// under Signum before the letters, the others after them in this order:
const fmt = (f: string) => (/^fol$/i.test(f) ? "Fol." : f.replace(/:0$/, ":o")); // "4:0" is the OCR's 4:o
const SIGNUM_FIRST: [RegExp, string, null][] = [
  [/^(?:Autogr|Autogf|Autogäf|Aytogr|Autrogr)/i, "Autografsamlingen", null],
  [/^Kempes\s?autog/i, "Kempes autografsamling", null], // "Kempes autogr. Patkull", "Kempesautograaf"
  [/^Beskow-Dahlgrens\s?auto/i, "Beskow-Dahlgrens autografsamling", null], // "Beskow-Dahlgrens autogr.-saml"
  // also the OCR's "Frits Löfflers autografsaml", and "Frits Läflers autografsaml"
  [/^Frits\s?L[äöa]f{1,2}lers\s?autogr/i, "Frits Läfflers autografsamling", null],
];
const NAMED_SIGNA: [RegExp, string, ((m: RegExpMatchArray) => string) | null][] = [
  // "Cod. orient. 103", "Cod.orient. 97", "Cod. orient. 1a", the OCR's "Col. orient. 102", and without a number
  [/^Co[dl]\.\s?Orient\.?(?:\s?(\d{1,4}[a-z]?)(?![\d\p{L}]))?/iu, "Cod. Orient.", (m) => m[1] ?? ""],
  // "Isl. papp. 4:o nr 72", "Isl.perg. fol.10", "Cod. Isl. Papp. 4:o., Nr 53", and the
  // number first: "Isl. perg. nr 33 4:o" (as pipeline/links.py reads them)
  [/^(?:Cod\.?\s?)?Isl\.?\s?-?\s?(Perg|Papp)\.?[\s,.-]*(?:(Fol|4:[o0]|8:[o0]|12:[o0])\.?[\s,.-]*(?:nr|n:o)?\.?\s?(\d{1,4})|(?:nr|n:o)?\.?\s?(\d{1,4})\s?,?\s?(Fol|4:[o0]|8:[o0]|12:[o0]))(?!\d)/i, "Isl.",
    (m) => `${m[1][0].toUpperCase()}${m[1].slice(1).toLowerCase()}. ${fmt(m[2] ?? m[5])} ${m[3] ?? m[4]}`],
  // "Engestr. B.II.1.12", also "Engestr. saml. B VIII.2.27", "Engestr: B.III.2.19",
  // "Engeströmska samlingen B X, 1, 63", and the OCR's l for 1: "B.I.l.l."
  // (a comma before the last number only where the card writes them all so: "B.I.2,1-2" is B.I.2)
  [/^Engestr(?:ömska)?\s?[.:]?\s?(?:saml(?:\.|ingen)?\s?)?([BC])[.\s]\s?([IVXLCivxlc]+)\s?([.,:])\s?([\dl]+)(?:\s?(\.|,)\s?([\dl]+))?/, "Engestr.",
    (m) => [m[1], m[2].toUpperCase(), m[4], m[5] === "." || m[3] === "," ? m[6] : undefined]
      .filter(Boolean).map((n) => n!.replace(/^l+$|(?<=\d)l|l(?=\d)/g, (x) => x.replace(/l/g, "1"))).join(".")],
  // its unsigned volumes: "E.S. Osign. 20:3", "Engestr. Osign. 18", "Engestr.0sign.25", "Engestr. osigm. 19",
  // "von Engeström osign. 2"
  [/^(?:E\.\s?S\.|Engestr\s?\.|(?:von\s)?Engeström\s)\s?[O0o]sig[nm]\.\s?(?:N:o\s?)?(\d{1,4})/, "Engestr.", (m) => `Osign. ${m[1]}`],
  [/^Huseby\s(\d{1,4})(?:\s?([a-z])(?!\p{L}))?/u, "Huseby", (m) => `${m[1]}${m[2] ?? ""}`],
  // "Rål. 4:o 174", also written out: "Rålamb. saml. Fol. nr 22", "Rålamb.s. 4:0, nr.100", "Rålamb. Fol. N:o 94"
  [/^R[åa]l(?:amb|ams)?\.?\s?(?:s(?:aml)?\.\s?)?(Fol|4:[o0]|8:[o0]|12:[o0])\.?,?\s?(?:(?:nr|N:o)[.,]?\s?)?(\d{1,4})(?:\s?([a-z])(?!\p{L}))?/iu, "Rål.",
    (m) => `${fmt(m[1])} ${m[2]}${m[3] ?? ""}`],
  // Carlheim-Gyllenskölds Strindbergsarkiv, by volume: "SgA:6,1", "SgA: 9", "SgA:Börjesson 18"
  [/^SgA\s?:\s?(\d{1,3}|(?:Bonnier|Börjesson)\s?\d{1,3})(?!\d)/, "SgA", (m) => m[1].replace(/(\D)\s?(\d)/, "$1 $2")],
  [/^SgKB Smirnoff/, "SgKB Smirnoff", null],
  [/^Sg\s?K\s?B/, "SgKB", null], // "SgKB: doss. 2", "Sg KB doss. 1", "SgK Bdoss.: 1"
  // the unsigned ones: "Sg osign. 5", "Sg osign.3", "Sg osigm. 1"
  [/^Sg\.?\s?osig[nm]\.?\s?(\d{1,3})(?!\d)/, "Sg osign.", (m) => m[1]],
  // papers about Nelly Sachs, by accession: "NS 1974/98:3 Edfelt", "NS 1984/78 Lamm [L 90]"
  [/^NS\s?(\d{4}\/\d{1,3})(?!\d)/, "NS", (m) => m[1]],
  // "Acc. 1982/73", "acc. 1987/10 [L]", "Acc 2012/51", "Acc. nr 2002/41:2", "Acc.-nr 1963/32", "Acc.nr: 1989/57",
  // and without "Acc.": "1982/124", "1970/107:1 Pergament"
  [/^(?:Acc\.?(?:-?\s?nr\.?:?)?\s?(\d{4}\/\d{1,3})|((?:19[3-9]|20[0-2])\d\/\d{1,3})(?!\d))/i, "Acc.", (m) => m[1] ?? m[2]],
  // deposits, by number: "Dep. 111", "DEP. 298", "Dep.303 kapsel I:F", "Depos. 40"
  [/^Dep(?:os)?\.?\s?(\d{1,4})(?!\d)/i, "Dep.", (m) => m[1]],
  // by cabinet: "Sköldebrevssamlingen, skåp 2 nr 57", "Samlingen av sköldebrev, Sköldebrevsskåp 1"
  [/^(?:Sköldebrevssamlingen|Samlingen av sköldebrev),?\s?(?:Sköldebrevs)?skåp\s?(\d)/i, "Sköldebrevssamlingen", (m) => `skåp ${m[1]}`],
  // microfilms, by the first number: "MfH 712", "MfH 451, 452 och 453", "(V.u.) MfH 241 & 242"
  [/^(?:\([^)]{1,8}\)\s?)?MfH\s?(\d{1,4})(?!\d)/, "MfH", (m) => m[1]],
];
/** The last class: the collections by their old names. */
export const OLD_COLLECTIONS = "Gamla samlingsbeteckningar";
/** Signum's named classes: those before the letters, and those after. */
export const SIGNUM_ORDER = {
  first: SIGNUM_FIRST.map(([, name]) => name),
  last: [...new Set(NAMED_SIGNA.map(([, name]) => name)), OLD_COLLECTIONS],
};
// and the class of the collections' old names, last, its series these collections (some
// with a signum of their own now, see pipeline/links.py), some by volume, the first number:
const NAMED: [RegExp, string, ((m: RegExpMatchArray) => string) | null][] = [
  // "Samf:s Pro fide et christianismo arkiv, 3:2:4", "Sámfs Pro fide et christianismo arkiv, 22:2"
  [/^S[aá]mf:?s\.?\s?Pro fide et christianismo arkiv[,.]?\s?(\d{1,2})?(?!\d)/i, "Samf:s Pro fide et christianismo arkiv", (m) => m[1] ?? ""],
  // "LA 1: Ö 25:1-3", "LA 5:4:1-4", "LA 7"
  [/^LA\s?(\d{1,2})(?!\d)/, "LA", (m) => m[1]],
  // "Ellen Keys saml. 68:6", "Ellen Keys saml.25:8", "Ellen Keys Samling 65", "Ellen Keys saml. 66-78"
  [/^Ellen\s?Keys\s?saml(?:\.|ing)?\s?(\d{1,2})?(?!\d)/i, "Ellen Keys saml.", (m) => m[1] ?? ""],
  // also "Arvid Bergmans heraldiska samling"
  [/^Arvid\s?Berg?h?mans\s?herald/i, "Arvid Berghmans heraldiska samling", null],
  // "Biographica. Bellman", "Biogr. Sv. (Br.)", "Biografi: Graaner", "Sv. saml. Biographica"
  // (not "Biografiska saml." or "Biogr. saml. rör. sv. konstnärer")
  [/^(?:Sv\.\s?saml\.\s?)?Biogr(?:aphica|afica|afi(?!\p{L})|\.|(?!\p{L}))(?!\.?\s?saml\.?\s?rör)/u, "Biographica", null],
  // "Brocmans samlingar, 6", "Brocmans samlingar.⁶"
  [/^Brocmans\s?samlingar[.,]?\s?([\d⁰¹²³⁴⁵⁶⁷⁸⁹]{1,2})?/, "Brocmans samlingar",
    (m) => (m[1] ?? "").replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹]/g, (c) => String("⁰¹²³⁴⁵⁶⁷⁸⁹".indexOf(c)))],
  [/^Örnhielmiana/, "Örnhielmiana", null],
  // "Eichhorn, Konsthist.saml. 2", "Eichhorn: Konsthist.saml.11. = 1.15"
  [/^Eichhorn[,:]?\s?Konsthist\.\s?saml\.\s?(\d{1,2})?/i, "Eichhorn, Konsthist. saml.", (m) => m[1] ?? ""],
  [/^Lagerlöf-?saml/, "Lagerlöfsaml.", null], // "Lagerlöfsaml.: Släktpapper", "Lagerlöf-saml"
  // "Lagergren, J.E., Saml. till Smålands hist. o. beskrifning. 8"
  [/^Lagergren,?\s?J\.\s?E\.[,:]?\s?Saml\.\s?till\s?Smålands\s?hist[^\d]*(\d{1,2})?/, "Lagergren, Saml. till Smålands hist.", (m) => m[1] ?? ""],
  [/^Til\.\s?(?:Esp|Fr|It|Lat|Ty)\.\s?\d{1,4}/, "Til.", null],
  [/^Osign\./, "Osign.", null], // Til. and Osign.: none on the cards so far
];
/** The series of Gamla samlingsbeteckningar (not of the letter their name starts with: LA is not in L). */
export const COLLECTIONS = new Set(NAMED.map(([, name]) => name));

// Series letters, a volume number and an optional letter after it, however
// spaced and dotted: "D. 944", "A.77 a", "I. t. 23", "V.p.20". Parts after
// the volume ("L 69:190") are left out.
const VOLUME_RE = /^([A-ZÅÄÖ])(?:\s?\.?\s?([a-zåäöA-ZÅÄÖ])(?!\p{L}))?\s?\.?\s?(\d+)(?:\s?([a-z])(?!\p{L}))?/u;

/** Shelfmark values of a card: "k:L" for the letter (subject class), "s:Fl"
 * for a lettered series, "v:Fl 9" for a volume in it, "k:Rål." for a named
 * class listed with the letters ("v:Rål. 4:o 174"), "s:LA" for a collection
 * under Gamla samlingsbeteckningar ("k:Gamla samlingsbeteckningar", "v:LA 1"). Ep is a class of its own, its series the writers'
 * initials: "k:Ep", "s:Ep S", "v:Ep S 53". */
export function shelfValues(shelfmark: string): string[] {
  const values = leadingValues(shelfmark);
  if (values.length) return values;
  // a title, then the shelfmark: "Polhem, Chr., Blandade skrifter ... x. 265:3",
  // "Småskrifter, Vittra ... 4:o. Engestr. Osign. N:o 69", "Mittag-Lefflersamlingen, L233",
  // "Fryxell, A., Samlingar till Sveriges historia. D. 329:1:5", "Isaeus, E.L.: Rerum memorabilium. - = I.i. l",
  // "Strödda handl. ... - i:U. 86", "Verser till och över enskilda. vt.128", "Cicero, De legibus. Va 12",
  // "Baner, Sigrid, Stambok. I. b. l a"
  const tail = shelfmark.match(/(?:[.,-]\s|=\s?)((?:Engestr\.\s?Osign\.|x\.\s?\d|L\s?\d|D\.\s?\d{3}|B\s\d|V[a-zåäö]\s\d|vt\.\s?\d|I\.\s?[a-zåäö]\.\s?[\dl]|i:\s?U\.\s?\d).*)$/);
  return tail ? leadingValues(tail[1]) : [];
}

function leadingValues(shelfmark: string): string[] {
  // continuation number ("1. L.35", "3 L.17.a-c", never 0: "0. 31" is O 31), "i:" (also "I : : Vs. 144:2", "I: V.s. 143"),
  // the OCR's note of a stamp or logo ("red stamp \"Vf 93a", "logo \"Biogr. Sv. Pts."), "efter", a tilde ("~ D. 358"),
  // raised x or asterisk ("x A. 412", "*.D.792"), the OCR's stray n ("nEp.A.2b"),
  // and "=" where a card gives the shelfmark of the same volume ("= D.924:3")
  const s = shelfmark.replace(/^(?:[1-9]\d?(?:[.:]\s|\s(?=[A-ZÅÄÖ])))?(?:i\s*[:;]\s*|I\s?[:;](?:\s?:)?\s*(?=[A-ZÅÄÖ])|i\s(?=[A-ZÅÄÖ]))?(?:annotation\s+"|red\s(?:stamp|signature)\s"(?=[A-ZÅÄÖ])|(?:logo|signature)\s")?(?:efter\s)?[\s*×=~^]*(?:(?<=\*)\.)?(?:x\s?(?=[A-ZÅÄÖ])|n(?=Ep))?/, "")
    // and after it a second "i" or a note: "i: i Vt. 128", "annotation \"i H. 36", "i Låne-exp. U 156 a", "i.* A.809",
    // the OCR's c for i ("c * D.944", "c : Vt.128:1"), "[L]: 1982/66", a bracket ("[U 408] Tj.-rum")
    .replace(/^(?:i\s(?=[A-ZÅÄÖ])|Låne-exp\.\s|i\.\*\s?|c\s[:*]\s*(?=[A-ZÅÄÖ])|\[L\]:?\s?|\[(?=[A-ZÅÄÖ][a-zåäö]?\.?\s?\d))+/, "")
    // a comma after the series: "X,75", "Vt,128:1"
    .replace(/^([A-ZÅÄÖ][a-zåäö]?\.?),\s?(?=\d)/, "$1 ")
    // Iå with a colon: "I Å:1"
    .replace(/^I\s?Å\s?:\s?(?=\d)/, "Iå ")
    // a colon after the series: "i:B: 190 b", "I. j: 1 a"
    .replace(/^([A-ZÅÄÖ](?:\.\s?[a-zåäö])?):\s?(?=\d)/, "$1 ")
    // the OCR's 0 for O: "0. 31", "0 30 c", "Ep. 0 6"
    .replace(/^(Ep\s?\.?\s?)?0(?=\.?\s?\d)/, "$1O")
    // the OCR's small letter for the series' capital: "s. 116", "vf 12", "l. 6:2a-p"
    .replace(/^[a-zåäö](?=(?:\s?\.?\s?[a-zåäö])?\s?\.?\s?\d)/, (c) => c.toUpperCase())
    // the OCR's l for 1 where the volume's number goes: "I a l a", "H. m. l", "Ep. L.l"
    // (not the series' l, "F.l. 9", "Il 16a", where the number follows)
    .replace(/^((?:Ep\s?\.?\s?)?[A-ZÅÄÖ](?:\s?\.?\s?[a-zåäöA-ZÅÄÖ](?!\p{L}))?\s?\.?\s?)l(?=(?:\s?[a-zåäö])?(?:$|[\s.:,;]))(?!\s?\.?\s?\d)/u, "$11");
  for (const [re, name, volume] of [...SIGNUM_FIRST, ...NAMED_SIGNA]) {
    const m = s.match(re);
    if (!m) continue;
    const v = volume?.(m);
    return v ? [`k:${name}`, `v:${name} ${v}`] : [`k:${name}`];
  }
  for (const [re, name, volume] of NAMED) {
    const m = s.match(re);
    if (!m) continue;
    const v = volume?.(m);
    return v ? [`k:${OLD_COLLECTIONS}`, `s:${name}`, `v:${name} ${v}`] : [`k:${OLD_COLLECTIONS}`, `s:${name}`];
  }
  // also "Ep.a.8", "Ep. M: 3b", and without an initial: "Ep. 4:1-4"
  const ep = s.match(/^Ep\s?[.,]?\s?(?:([A-ZÅÄÖa-zåäö])(?!\p{L})\s?[.:]?\s?)?(\d+)(?:\s?([a-z])(?!\p{L}))?/u);
  if (ep) {
    const initial = ep[1]?.toUpperCase();
    // without an initial, a plain number ("Ep. 4:1-4"): "Ep 11d:1968/69:98" is the OCR's Vp 11d
    if (!initial && (ep[3] || /^\s?\d/.test(s.slice(ep[0].length)))) return [];
    const volume = `Ep ${initial ? `${initial} ` : ""}${ep[2].replace(/^0+(?=\d)/, "")}${ep[3] ?? ""}`;
    if (!SERIES_RE.test(volume)) return [];
    return initial ? ["k:Ep", `s:Ep ${initial}`, `v:${volume}`] : ["k:Ep", `v:${volume}`];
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
