export interface Box {
  box: number;
  range: string;
  title: string;
  dark_id: string;
  manifest: string;
  digitalt: string;
  libris: string | null;
  license: string | null;
  cards: number;
  ocr: number;
}

/** [x0, y0, x1, y1, text]; coordinates on a 0–1000 scale, null when unknown. */
export type Block = [number | null, number | null, number | null, number | null, string];

/** A person's ids in authority files (see pipeline/authority.py). */
export interface Authority {
  libris?: string;
  wikidata?: string;
  sbl?: string;
  viaf?: string;
  isni?: string;
}

/** A description of the card's material elsewhere (see pipeline/links.py). */
export interface ExternalLink {
  shelfmark: string; // the card's shelfmark it was found from
  site: "manuscripta" | "arken" | "riksarkivet";
  label: string; // the shelfmark, or the archive's title and signum
  url: string;
}

export interface Card {
  id: string;
  box: number;
  seq: number;
  canvas: string;
  iiif: string;
  width: number;
  height: number;
  ocr: { engine: string; model: string } | null;
  heading?: string | null;
  surname?: string | null;
  forenames?: string | null;
  others?: string[]; // more persons in the heading: "& Acke, Eva", "och Barbier, Pierre"
  dates?: string | null;
  role?: string | null;
  description?: string | null;
  shelfmarks?: string[];
  see?: string[];
  marker?: string | null;
  guide?: boolean;
  kind?: "person" | "place" | "org" | "work" | "other" | null; // what the heading names
  mentions?: string[]; // persons named in the description and references
  titles?: string[]; // the heading person's titles and occupations, one form each
  years?: [number, number][]; // years the material is from
  years_from?: "life"; // the years are the heading's life dates, as the text gives none
  kb?: number | null; // number in KB's search service, kortkataloger.kb.se/hsnominal/{kb}/
  authority?: Authority; // the heading person's
  mention_links?: Record<string, Authority>; // mentioned name -> the person's
  links?: ExternalLink[]; // manuscripta.se and Arken
  // corrected shelfmark -> what was read, and whether the OCR or the card had it wrong (data/corrections/)
  shelfmarks_read?: Record<string, { read: string; cause: "ocr" | "card" }>;
  heading_read?: { read: string; cause: "ocr" | "card" }; // the heading as read, when corrected by hand
  kind_read?: { read: string; cause: "ocr" | "card" }; // the kind of heading as read, when corrected
  text?: string;
  blocks?: Block[];
}

export interface SearchDoc {
  id: string;
  h: string; // heading
  s: string; // surname
  d: string; // dates
  m: string; // shelfmarks
  k: string; // heading kind: person, place, org, other
  n: string; // mentioned persons
  p: string; // persons for the Person facet: the heading person and the mentioned ones, one form each
  r: string; // the heading person's titles and occupations, one form each, for the Titel/yrke facet
  l: string; // sites the card links to, for the Länkar facet: "manuscripta arken riksarkivet"
  y: string; // years the material is from: "1661-1663 1700-1799", or else the life dates
  t: string; // full text
}

const base = import.meta.env.BASE_URL;

async function getJSON<T>(path: string): Promise<T> {
  const r = await fetch(`${base}${path}`);
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json() as Promise<T>;
}

export const loadBoxes = () => getJSON<Box[]>("data/boxes.json");
export const loadSearchDocs = () => getJSON<SearchDoc[]>("data/search.json");

const boxCache = new Map<number, Promise<Card[]>>();

export function loadBox(box: number): Promise<Card[]> {
  let p = boxCache.get(box);
  if (!p) {
    p = getJSON<Card[]>(`data/cards/${String(box).padStart(2, "0")}.json`);
    boxCache.set(box, p);
    p.catch(() => boxCache.delete(box));
  }
  return p;
}

export async function loadCard(id: string): Promise<{ card: Card; cards: Card[] } | null> {
  const box = Number(id.split("-")[0]);
  if (!Number.isFinite(box)) return null;
  const cards = await loadBox(box);
  const card = cards.find((c) => c.id === id);
  return card ? { card, cards } : null;
}

export const boxOf = (id: string) => Number(id.split("-")[0]);

export const thumb = (c: Card, w = 400) => `${c.iiif}/full/${w},/0/default.jpg`;
