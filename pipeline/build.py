"""Build static data for the web app and enriched IIIF manifests.

Outputs (under web/public/):
  data/boxes.json         box list with card counts and OCR coverage
  data/search.json        compact documents for the client-side search index
  data/cards/{NN}.json    full per-card records for box NN
  iiif/{NN}/manifest.json KB's manifest + OCR as supplementing annotations
  iiif/collection.json    IIIF collection of all enriched manifests
"""

from __future__ import annotations

import argparse
import os
import re
from collections import Counter

from pipeline.authority import Authorities
from pipeline.corrections import Corrections
from pipeline.kbapi import CACHE, ROOT, load_boxes, load_cards, read_json, write_json
from pipeline.links import Links
from pipeline.names import Persons, body_text, card_persons, heading_kind, mentioned_names, split_name
from pipeline.ner import load_ner
from pipeline.ocr import load_ocr
from pipeline.parse import collapse_spaced, fold, parse
from pipeline.titles import card_titles, merge_variants
from pipeline.years import life_years, years

WORD_RE = re.compile(r"[^\W\d_]+")

# A word split at a line end that the OCR left as "Alm- gren". Not after a digit
# (open date ranges, "1890- förf."), after an initial ("A- från") or before a
# conjunction ("Memorial- och").
SPLIT_RE = re.compile(r"([^\W\d_]{2,})- +(?!(?:och|eller|samt|o\.)(?!\w))([a-zåäöéü]\w*)")

OUT = ROOT / "web" / "public"
DEFAULT_TAG = "LightOnOCR-3-0.8B-grounding-1536px"
DEFAULT_BASE = os.environ.get("SITE_URL", "https://patrikgranholm.github.io/HS-nominalkatalog")


def catalogue_stats(tag: str, corrections: Corrections | None = None) -> tuple[set[str], Counter, Persons, dict[str, str]]:
    """Four things learnt from the whole catalogue:

    - Forenames: words the headings use mostly as forenames, e.g. "Carl",
      "Nils". "Gustaf, prins af Vasa" makes "Gustaf" a surname once, so this
      counts uses rather than excluding every word ever seen as a surname.
      Used to drop lone forenames from the mentioned names.
    - Vocabulary: how often each (folded) word occurs, used to rejoin words
      split by a stray space ("Lin copense", see split_words).
    - Persons: the person headings, which mentioned names are matched against
      for the Person facet (see names.person_key).
    - Title variants: rare misreadings of a common title ("kyrkoberde"), and
      the title they are (see titles.merge_variants).

    Headings corrected by hand count as corrected."""
    corrections = corrections or Corrections()
    fore, sur, vocab, titles = Counter(), Counter(), Counter(), Counter()
    persons = Persons()
    for box in load_boxes():
        ner = load_ner(tag, box["box"])
        for card in load_cards(box["box"]):
            ocr = load_ocr(tag, card)
            if ocr:
                p = parse(ocr["text"], fixed := corrections.heading(card["id"]))
                vocab.update(fold(w) for w in WORD_RE.findall(collapse_spaced(p["text"])))
                fore.update(w for w in re.findall(r"\w+", p["forenames"] or "") if w[:1].isupper())
                if p["forenames"]:
                    sur[p["surname"] or ""] += 1
                head = None if fixed else ner.get(card["id"], {}).get("head")
                if not p["guide"] and (corrections.kind(card["id"]) or heading_kind(p, head)) == "person":
                    persons.add(p["surname"], p["forenames"])
                    for other in p["others"]:  # "& Acke, Eva", "och Barbier, Pierre"
                        if "," in other:
                            persons.add(*split_name(other))
                    titles.update(card_titles(p, "person"))
    return {w for w, n in fore.items() if n > sur[w]}, vocab, persons, merge_variants(titles)


def card_record(card: dict, ocr: dict | None, ner: dict | None = None, forenames: set[str] = frozenset(),
                persons: Persons | None = None, authorities: Authorities | None = None,
                title_variants: dict[str, str] | None = None, external: Links | None = None,
                corrections: Corrections | None = None) -> dict:
    rec = {k: card[k] for k in ("id", "box", "seq", "canvas", "iiif", "width", "height")}
    if not ocr:
        rec["ocr"] = None
        return rec
    # a heading corrected by hand takes the place of the one read (see pipeline/corrections.py); the
    # NER of the heading as read does not fit it
    fixed = corrections.heading(card["id"]) if corrections else None
    p = parse(ocr["text"], fixed)
    head = None if fixed else (ner or {}).get("head")
    # shelfmarks corrected by hand (see pipeline/corrections.py)
    shelfmarks, corrected = corrections.shelfmarks(card["id"], p["shelfmarks"]) if corrections else (p["shelfmarks"], {})
    rec.update({
        "ocr": {"engine": ocr["engine"], "model": ocr["model"]},
        "heading": p["heading"], "surname": p["surname"], "forenames": p["forenames"],
        "dates": p["dates"], "role": p["role"], "description": p["description"],
        "shelfmarks": shelfmarks, "see": p["see"], "marker": p["marker"],
        "guide": p["guide"], "sort": p["sort"], "text": p["text"],
        "kind": None if p["guide"] else heading_kind(p, head),
        "mentions": mentioned_names(p, (ner or {}).get("body"), forenames),
        # years the material is from, as [start, end] intervals: from the text,
        # or else the heading's life dates (see life_years)
        "years": years(body_text(p)),
        # [x0, y0, x1, y1] on a 0–1000 scale, or null when unknown
        "blocks": [[*(b["box"] or [None] * 4), b["text"]] for b in p["blocks"]],
    })
    if corrected:
        rec["shelfmarks_read"] = corrected  # corrected shelfmark -> {"read", "cause": "ocr" | "card"}
    # the heading and its kind as read, beside the corrected ones: {"read", "cause": "ocr" | "card"}
    if fixed is not None and (read := parse(ocr["text"])["heading"]) != rec["heading"]:
        rec["heading_read"] = {"read": read, "cause": corrections.cause(card["id"])}
    if corrections and (kind := corrections.kind(card["id"])) and not p["guide"]:
        if rec["kind"] != kind:
            rec["kind_read"] = {"read": rec["kind"], "cause": corrections.cause(card["id"])}
        rec["kind"] = kind
    # more persons in the heading: "& Acke, Eva", "och Barbier, Pierre"; forenames
    # alone share the first person's surname: "Lundegård, Axel & Jeanie" is Jeanie Lundegård
    rec["others"] = [shared_surname(o, p["surname"], forenames) for o in p["others"]] if rec["kind"] == "person" else []
    # the heading person's titles and occupations, one form each (see pipeline/titles.py)
    variants = title_variants or {}
    rec["titles"] = list(dict.fromkeys(variants.get(t, t) for t in card_titles(p, rec["kind"])))
    if not rec["years"] and not p["guide"] and (life := life_years(p["dates"])):
        rec["years"], rec["years_from"] = life, "life"
    # the heading person and the mentioned ones, one form per person
    rec["persons"] = card_persons(rec, rec["mentions"], persons or Persons())
    # links to Libris, Wikidata, SBL, VIAF (see pipeline/authority.py)
    if authorities:
        if link := authorities.heading(rec):
            rec["authority"] = link
        if links := authorities.mentions(rec, persons or Persons()):
            rec["mention_links"] = links
    # descriptions in manuscripta.se and Arken (see pipeline/links.py)
    if external and (found := external.card(rec)):
        rec["links"] = found
    return rec


def shared_surname(other: str, surname: str | None, forenames: set[str]) -> str:
    """"Jeanie" after "Lundegård, Axel" -> "Lundegård, Jeanie": a name without a
    comma whose words are all forenames the catalogue uses. "Grundel Arvid
    Filip" starts with a surname and stays."""
    words = re.findall(r"[^\W\d_]+", other)
    if surname and "," not in other and all(w in forenames for w in words):
        return f"{surname}, {other}"
    return other


def split_words(text: str, vocab: Counter) -> list[str]:
    """Words split in two by a stray space, from the typewriter ("Missale Lin
    copense") or the OCR ("Anckarsvär d"), joined back: two neighbours whose
    joined form occurs at least twice elsewhere in the catalogue, the second
    starting in lower case."""
    words = re.findall(r"\S+", text)
    out = []
    for a, b in zip(words, words[1:]):
        b = b.rstrip(".,;:")
        if WORD_RE.fullmatch(a) and WORD_RE.fullmatch(b) and b[:1].islower():
            joined = a + b
            if len(joined) >= 6 and vocab[fold(joined)] >= 2:
                out.append(joined)
    return out


def search_doc(rec: dict, vocab: Counter = Counter()) -> dict:
    heading = collapse_spaced(rec.get("heading") or "")
    joined = split_words(heading, vocab)
    return {
        "id": rec["id"],
        "h": heading + ("\n" + " ".join(joined) if joined else ""),
        "s": rec.get("surname") or "",
        "d": rec.get("dates") or "",
        "m": " ; ".join(rec.get("shelfmarks") or []),
        "k": rec.get("kind") or "",
        "n": " ; ".join(rec.get("mentions") or []),
        "p": " ; ".join(rec.get("persons") or []),
        "r": " ; ".join(rec.get("titles") or []),
        "y": " ".join(f"{a}-{b}" for a, b in rec.get("years") or []),
        "l": " ".join(dict.fromkeys(x["site"] for x in rec.get("links") or [])),
        "t": search_text(rec.get("text") or "", vocab),
    }


def search_text(text: str, vocab: Counter = Counter()) -> str:
    """Card text for the search index, with the joined form of words split at a
    line end ("Alm- gren" also gives "Almgren") or by a stray space ("Lin
    copense") appended. The card itself keeps the text as read; a wrong join
    only adds a word nobody searches for."""
    text = collapse_spaced(text)
    joined = [a + b for a, b in SPLIT_RE.findall(text)] + split_words(text, vocab)
    return text + ("\n" + " ".join(joined) if joined else "")


def xywh(block: list, width: int, height: int) -> str | None:
    x0, y0, x1, y1 = block[:4]
    if x0 is None:
        return None
    x, y = round(x0 * width / 1000), round(y0 * height / 1000)
    return f"{x},{y},{round(x1 * width / 1000) - x},{round(y1 * height / 1000) - y}"


def enrich_manifest(box: dict, manifest: dict, records: dict[str, dict], base: str) -> dict:
    manifest = dict(manifest)
    nn = f"{box['box']:02d}"
    manifest["id"] = f"{base}/iiif/{nn}/manifest.json"
    manifest["seeAlso"] = [{"id": box["manifest"], "type": "Manifest", "label": {"sv": ["KB:s originalmanifest"]}}]
    manifest["rights"] = box.get("license") or "https://creativecommons.org/publicdomain/mark/1.0/"
    canvases = []
    for canvas in manifest["items"]:
        rec = records.get(canvas["id"])
        canvas = dict(canvas)
        if rec and rec.get("ocr"):
            seq = rec["seq"]
            page_id = f"{base}/iiif/{nn}/annotations/{seq}"
            items = []
            for i, block in enumerate(rec["blocks"], start=1):
                frag = xywh(block, canvas["width"], canvas["height"])
                items.append({
                    "id": f"{page_id}/{i}",
                    "type": "Annotation",
                    "motivation": "supplementing",
                    "body": {"type": "TextualBody", "value": block[4], "format": "text/plain", "language": "sv"},
                    "target": canvas["id"] + (f"#xywh={frag}" if frag else ""),
                })
            canvas["annotations"] = [{
                "id": page_id, "type": "AnnotationPage",
                "label": {"sv": [f"Transkription ({rec['ocr']['model']})"]},
                "items": items,
            }]
        canvases.append(canvas)
    manifest["items"] = canvases
    return manifest


# Cards in KB's official search service, kortkataloger.kb.se/hsnominal/{n}/, are
# numbered from 1 in catalogue order, the same order as ours. Its box 14 is an
# earlier scan (2017-02-20) than the one in KB's IIIF manifest (2017-02-27), and
# lacks one card the later scan has, so that card has no number and the later
# ones are one lower: 35,205 numbers for 35,206 cards.
NOT_IN_KB = {"14-0521"}


def range_label(r: str) -> str:
    """A box's range as shown in the app. KB's titles write ö as oe at the end of
    a range ("Fr-Foe") and box 52 as "X-OE_Siffror"."""
    r = re.sub(r"oe(?![A-Za-z])", "ö", r)
    return re.sub(r"OE(?![A-Za-z])", "Ö", r).replace("_Siffror", ", siffror")


def number_kb(records: list[dict], last: int) -> int:
    """Give each record its number in KB's search service ("kb"), counting on from
    last; returns the last number given."""
    for r in records:
        if r["id"] in NOT_IN_KB:
            r["kb"] = None
        else:
            last += 1
            r["kb"] = last
    return last


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tag", default=DEFAULT_TAG, help="OCR result set (folder under data/ocr/)")
    ap.add_argument("--base-url", default=DEFAULT_BASE, help="public URL of the site, used in IIIF ids")
    args = ap.parse_args()
    base = args.base_url.rstrip("/")

    boxes_out, search, collection_items = [], [], []
    kb = 0
    corrections = Corrections.load()
    forenames, vocab, persons, title_variants = catalogue_stats(args.tag, corrections)
    authorities = Authorities.load()
    external = Links.load()
    for box in load_boxes():
        nn = f"{box['box']:02d}"
        ner = load_ner(args.tag, box["box"])
        records = [card_record(c, load_ocr(args.tag, c), ner.get(c["id"]), forenames, persons, authorities, title_variants, external, corrections)
                   for c in load_cards(box["box"])]
        kb = number_kb(records, kb)
        n_ocr = sum(1 for r in records if r["ocr"])
        boxes_out.append({k: box[k] for k in ("box", "range", "title", "dark_id", "manifest", "digitalt", "libris", "license")}
                         | {"range": range_label(box["range"]), "cards": len(records), "ocr": n_ocr})
        write_json(OUT / "data" / "cards" / f"{nn}.json", records, indent=None)
        search += [search_doc(r, vocab) for r in records if r["ocr"] and not r.get("guide")]

        if n_ocr:
            kb_manifest = read_json(CACHE / "manifests" / f"{box['dark_id']}.json")
            by_canvas = {r["canvas"]: r for r in records}
            write_json(OUT / "iiif" / nn / "manifest.json", enrich_manifest(box, kb_manifest, by_canvas, base), indent=None)
            collection_items.append({"id": f"{base}/iiif/{nn}/manifest.json", "type": "Manifest",
                                     "label": {"sv": [box["title"]]}})
        print(f"låda {box['box']:2d}: {len(records)} kort, {n_ocr} med OCR")

    for card_id, shelfmark in corrections.unused:
        print(f"rättelse används inte: {card_id} {shelfmark!r} finns inte bland kortets signum")
    write_json(OUT / "data" / "boxes.json", boxes_out)
    write_json(OUT / "data" / "search.json", search, indent=None)
    write_json(OUT / "iiif" / "collection.json", {
        "@context": "http://iiif.io/api/presentation/3/context.json",
        "id": f"{base}/iiif/collection.json",
        "type": "Collection",
        "label": {"sv": ["Kortkatalog över KB:s handskriftssamling (med OCR)"]},
        "items": collection_items,
    })
    print(f"{len(search)} sökbara kort")


if __name__ == "__main__":
    main()
