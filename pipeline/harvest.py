"""Harvest the box list and per-box IIIF manifests.

Outputs:
  data/boxes.json          one entry per box (låda)
  data/cards/{NN}.json     one entry per card (canvas) in box NN
  cache/manifests/{id}.json  raw KB manifests
"""

from __future__ import annotations

import argparse
import re

from pipeline.kbapi import (
    CACHE, DATA, DATASET, DIGITALT_URL, MANIFEST_URL, SEARCH_URL,
    KBClient, read_json, write_json,
)

TITLE_RE = re.compile(r"låda\s+(\d+)\s*\(([^)]*)\)", re.I)


def fetch_boxes(kb: KBClient) -> list[dict]:
    # The search API takes `limit` (not `_limit`, which caps at 20 and has no
    # working offset).
    res = kb.get_json(SEARCH_URL, params={"q": "*", "inDataset": DATASET, "limit": 200})
    hits = {hit["@id"]: hit for hit in res["hits"]}
    boxes = []
    for hit in hits.values():
        m = TITLE_RE.search(hit["title"])
        if not m:
            raise ValueError(f"Unexpected title: {hit['title']}")
        dark_id = hit["@id"].rsplit("/", 1)[-1]
        boxes.append({
            "box": int(m.group(1)),
            "range": m.group(2).strip(),
            "title": hit["title"],
            "dark_id": dark_id,
            "manifest": MANIFEST_URL.format(dark_id=dark_id),
            "digitalt": DIGITALT_URL.format(dark_id=dark_id),
            "libris": (hit.get("hasIntellectualEntity") or {}).get("@id"),
            "license": (hit.get("usageAndAccessPolicy") or [{}])[0].get("@id"),
        })
    boxes.sort(key=lambda b: b["box"])
    if len(boxes) != res["total"]:
        raise RuntimeError(f"Got {len(boxes)} boxes but total is {res['total']}")
    return boxes


def cards_from_manifest(box: dict, manifest: dict) -> list[dict]:
    cards = []
    for seq, canvas in enumerate(manifest["items"], start=1):
        body = canvas["items"][0]["items"][0]["body"]
        service = body["service"][0]
        cards.append({
            "id": f"{box['box']:02d}-{seq:04d}",
            "box": box["box"],
            "seq": seq,
            "canvas": canvas["id"],
            "image": body["id"],
            "iiif": service.get("id") or service.get("@id"),
            "width": canvas["width"],
            "height": canvas["height"],
        })
    return cards


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--refresh", action="store_true", help="re-download cached manifests")
    args = ap.parse_args()

    kb = KBClient()
    boxes = fetch_boxes(kb)
    total = 0
    for box in boxes:
        raw = CACHE / "manifests" / f"{box['dark_id']}.json"
        if args.refresh or not raw.exists():
            write_json(raw, kb.get_json(box["manifest"], headers={"Accept": "application/ld+json"}), indent=None)
        cards = cards_from_manifest(box, read_json(raw))
        box["cards"] = len(cards)
        write_json(DATA / "cards" / f"{box['box']:02d}.json", cards)
        total += len(cards)
        print(f"låda {box['box']:2d} ({box['range']}): {len(cards)} kort")
    write_json(DATA / "boxes.json", boxes)
    print(f"{len(boxes)} lådor, {total} kort totalt")


if __name__ == "__main__":
    main()
