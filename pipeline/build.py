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

from pipeline.kbapi import CACHE, ROOT, load_boxes, load_cards, read_json, write_json
from pipeline.names import heading_kind, mentioned_names
from pipeline.ner import load_ner
from pipeline.ocr import load_ocr
from pipeline.parse import collapse_spaced, parse

# A word split at a line end that the OCR left as "Alm- gren". Not after a digit
# (open date ranges, "1890- förf."), after an initial ("A- från") or before a
# conjunction ("Memorial- och").
SPLIT_RE = re.compile(r"([^\W\d_]{2,})- +(?!(?:och|eller|samt|o\.)(?!\w))([a-zåäöéü]\w*)")

OUT = ROOT / "web" / "public"
DEFAULT_TAG = "LightOnOCR-3-0.8B-grounding-1536px"
DEFAULT_BASE = os.environ.get("SITE_URL", "https://patrikgranholm.github.io/HS-nominalkatalog")


def catalogue_forenames(tag: str) -> set[str]:
    """Words the catalogue's own headings use mostly as forenames, e.g. "Carl",
    "Nils". "Gustaf, prins af Vasa" makes "Gustaf" a surname once, so this
    counts uses rather than excluding every word ever seen as a surname. Used
    to drop lone forenames from the mentioned names."""
    fore, sur = Counter(), Counter()
    for box in load_boxes():
        for card in load_cards(box["box"]):
            ocr = load_ocr(tag, card)
            if ocr:
                p = parse(ocr["text"])
                fore.update(w for w in re.findall(r"\w+", p["forenames"] or "") if w[:1].isupper())
                if p["forenames"]:
                    sur[p["surname"] or ""] += 1
    return {w for w, n in fore.items() if n > sur[w]}


def card_record(card: dict, ocr: dict | None, ner: dict | None = None, forenames: set[str] = frozenset()) -> dict:
    rec = {k: card[k] for k in ("id", "box", "seq", "canvas", "iiif", "width", "height")}
    if not ocr:
        rec["ocr"] = None
        return rec
    p = parse(ocr["text"])
    rec.update({
        "ocr": {"engine": ocr["engine"], "model": ocr["model"]},
        "heading": p["heading"], "surname": p["surname"], "forenames": p["forenames"],
        "dates": p["dates"], "role": p["role"], "description": p["description"],
        "shelfmarks": p["shelfmarks"], "see": p["see"], "marker": p["marker"],
        "guide": p["guide"], "sort": p["sort"], "text": p["text"],
        "kind": None if p["guide"] else heading_kind(p, (ner or {}).get("head")),
        "mentions": mentioned_names(p, (ner or {}).get("body"), forenames),
        # [x0, y0, x1, y1] on a 0–1000 scale, or null when unknown
        "blocks": [[*(b["box"] or [None] * 4), b["text"]] for b in p["blocks"]],
    })
    return rec


def search_doc(rec: dict) -> dict:
    return {
        "id": rec["id"],
        "h": rec.get("heading") or "",
        "s": rec.get("surname") or "",
        "d": rec.get("dates") or "",
        "m": " ; ".join(rec.get("shelfmarks") or []),
        "k": rec.get("kind") or "",
        "n": " ; ".join(rec.get("mentions") or []),
        "t": search_text(rec.get("text") or ""),
    }


def search_text(text: str) -> str:
    """Card text for the search index, with the joined form of words split at a
    line end appended ("Alm- gren" also gives "Almgren"). The card itself keeps
    the text as read; a wrong join only adds a word nobody searches for."""
    text = collapse_spaced(text)
    joined = [a + b for a, b in SPLIT_RE.findall(text)]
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


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tag", default=DEFAULT_TAG, help="OCR result set (folder under data/ocr/)")
    ap.add_argument("--base-url", default=DEFAULT_BASE, help="public URL of the site, used in IIIF ids")
    args = ap.parse_args()
    base = args.base_url.rstrip("/")

    boxes_out, search, collection_items = [], [], []
    forenames = catalogue_forenames(args.tag)
    for box in load_boxes():
        nn = f"{box['box']:02d}"
        ner = load_ner(args.tag, box["box"])
        records = [card_record(c, load_ocr(args.tag, c), ner.get(c["id"]), forenames) for c in load_cards(box["box"])]
        n_ocr = sum(1 for r in records if r["ocr"])
        boxes_out.append({k: box[k] for k in ("box", "range", "title", "dark_id", "manifest", "digitalt", "libris", "license")}
                         | {"cards": len(records), "ocr": n_ocr})
        write_json(OUT / "data" / "cards" / f"{nn}.json", records, indent=None)
        search += [search_doc(r) for r in records if r["ocr"] and not r.get("guide")]

        if n_ocr:
            kb_manifest = read_json(CACHE / "manifests" / f"{box['dark_id']}.json")
            by_canvas = {r["canvas"]: r for r in records}
            write_json(OUT / "iiif" / nn / "manifest.json", enrich_manifest(box, kb_manifest, by_canvas, base), indent=None)
            collection_items.append({"id": f"{base}/iiif/{nn}/manifest.json", "type": "Manifest",
                                     "label": {"sv": [box["title"]]}})
        print(f"låda {box['box']:2d}: {len(records)} kort, {n_ocr} med OCR")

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
