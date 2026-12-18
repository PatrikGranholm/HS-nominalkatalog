"""KB's archives in Arken (arken.kb.se), through their Libris records.

Libris holds a record for each archive described in Arken, in the bibliography
HARK (https://libris.kb.se/000008n4259jbt88): its KB signum ("HS L87") and
title. The Arken URL is only in the full record (isPrimaryTopicOf), and
its form varies ("SE-S-HS-Acc2010-25", "se-s-hs-acc2019-115"), so it is read
from there, for the archives that match a card (see pipeline/links.py).

Results go to data/links/arken.json, the matching archives with their URL.
Raw responses are cached in cache/arken/, so a rerun only asks for what it
hasn't seen.

  python -m pipeline.arken [--force]
"""

from __future__ import annotations

import argparse
import json
import re

from pipeline.kbapi import CACHE, KBClient, load_boxes, load_cards, read_json, write_json
from pipeline.links import ARKEN, LETTER_RE, Links, shelfmark_key

FIND = "https://libris.kb.se/find.jsonld"
HARK = "https://libris.kb.se/library/HARK"
CACHE_DIR = CACHE / "arken"
PAGE = 200


def archive(item: dict) -> dict | None:
    """{"libris", "signum", "title"} of a HARK record in search results."""
    m = re.match(r"https://libris\.kb\.se/([^/#]+)#it$", item.get("@id") or "")
    signum = next((x.get("value") for x in item.get("identifiedBy") or []
                   if "(KB-signum)" in (x.get("qualifier") or [])), None) or item.get("librissearch:instanceIdentifier")
    if not m or not signum:
        return None
    t = (item.get("hasTitle") or [{}])[0]
    title = " : ".join(x for x in (t.get("mainTitle"), t.get("subtitle")) if x)
    return {"libris": m[1], "signum": " ".join(signum.split()), "title": title or None}


def arken_url(record: dict) -> str | None:
    for node in record.get("@graph") or []:
        for doc in node.get("isPrimaryTopicOf") or []:
            for uri in doc.get("uri") or []:
                if "arken.kb.se" in uri:
                    return uri
    return None


class Fetcher:
    def __init__(self, force: bool = False):
        self.force = force
        self.client = KBClient(min_interval=0.5)
        self.asked = 0

    def json(self, name: str, url: str, params: dict | None = None):
        path = CACHE_DIR / f"{name}.json"
        if path.exists() and not self.force:
            return read_json(path)
        self.asked += 1
        data = self.client.get_json(url, params=params, headers={"Accept": "application/ld+json"})
        write_json(path, data, indent=None)
        return data

    def archives(self) -> list[dict]:
        out, offset = [], 0
        while True:
            res = self.json(f"list/{offset}", FIND, {"q": "*", "meta.bibliography.@id": HARK,
                                                     "_limit": PAGE, "_offset": offset})
            out += [a for it in res.get("items") or [] if (a := archive(it))]
            offset += PAGE
            if offset >= res.get("totalItems", 0):
                return out

    def url(self, libris: str) -> str | None:
        return arken_url(self.json(f"records/{libris}", f"https://libris.kb.se/{libris}"))


def catalogue_records(tag: str):
    """Card records without links, for their corrected shelfmarks."""
    from pipeline.build import catalogue_stats, card_record  # build imports pipeline.links
    from pipeline.corrections import Corrections
    from pipeline.ner import load_ner
    from pipeline.ocr import load_ocr

    forenames, _, persons, _ = catalogue_stats(tag)
    corrections = Corrections.load()
    for box in load_boxes():
        ner = load_ner(tag, box["box"])
        for card in load_cards(box["box"]):
            yield card_record(card, load_ocr(tag, card), ner.get(card["id"]), forenames, persons,
                              corrections=corrections)


def main() -> None:
    from pipeline.build import DEFAULT_TAG

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tag", default=DEFAULT_TAG, help="OCR result set (folder under data/ocr/)")
    ap.add_argument("--force", action="store_true", help="ask again instead of using cache/arken/")
    args = ap.parse_args()

    fetch = Fetcher(force=args.force)
    archives = fetch.archives()
    print(f"{len(archives)} archives in Libris", flush=True)
    links = Links(arken=archives)
    cards: dict[str, int] = {}
    for rec in catalogue_records(args.tag):
        for i in links.arken_ids(rec):
            cards[i] = cards.get(i, 0) + 1
    found = []
    for n, a in enumerate(sorted((a for a in archives if a["libris"] in cards), key=lambda a: a["libris"]), 1):
        if url := fetch.url(a["libris"]):
            found.append({**a, "url": url})
        if n % 100 == 0:
            print(f"  {n}/{len(cards)} ({fetch.asked} requests)", flush=True)
    # lettered L and R archives keep a lettered part of another from matching it
    # ("L 129 a-j" is HS L129a-k, not HS L129), linked or not (see pipeline/links.py)
    found += [a for a in archives if a["libris"] not in cards and LETTER_RE.match(shelfmark_key(a["signum"]))]
    write_json(ARKEN, sorted(found, key=lambda a: a["libris"]))
    linked = [a for a in found if a.get("url")]
    print(f"{len(linked)} archives linked on {sum(cards[a['libris']] for a in linked)} cards "
          f"({len(cards) - len(linked)} without an Arken URL); {fetch.asked} requests")


if __name__ == "__main__":
    main()
