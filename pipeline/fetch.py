"""Download card images via the IIIF Image API into cache/img/{NN}/{id}.jpg."""

from __future__ import annotations

import argparse

from pipeline.kbapi import CACHE, KBClient, box_selection, load_cards

# Longest side LightOnOCR-3 recommends. KB's server rejects "!w,h" but accepts
# "^!w,h" (cards are ~2950 px wide, so nothing is actually upscaled).
SIZE = "^!2048,2048"


def image_path(card: dict):
    return CACHE / "img" / f"{card['box']:02d}" / f"{card['id']}.jpg"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--box", default="1", help="'1', '1,2', '1-3' or 'all'")
    ap.add_argument("--limit", type=int, help="max cards per box")
    ap.add_argument("--interval", type=float, default=0.5, help="seconds between requests")
    args = ap.parse_args()

    kb = KBClient(min_interval=args.interval)
    for box_no in box_selection(args.box):
        cards = load_cards(box_no)[: args.limit]
        done = 0
        for card in cards:
            path = image_path(card)
            if path.exists():
                continue
            r = kb.get(f"{card['iiif']}/full/{SIZE}/0/default.jpg")
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(r.content)
            tmp.replace(path)
            done += 1
            if done % 50 == 0:
                print(f"låda {box_no}: {done} nya bilder", flush=True)
        print(f"låda {box_no}: klar ({len(cards)} kort, {done} nedladdade)", flush=True)


if __name__ == "__main__":
    main()
