"""Get card images into cache/img/{NN}/{id}.jpg, either via the IIIF Image
API or, with --from-dir, from a local copy of the scanned files.

The local copy must have one folder per box named "NN_..." (e.g.
"01_A-Am") holding the files under the names KB published
("Nominal_20151207_070619_000001.jpg"). Other folders are ignored.
"""

from __future__ import annotations

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image

from pipeline.kbapi import CACHE, KBClient, box_selection, load_cards

# Longest side LightOnOCR-3 recommends. KB's server rejects "!w,h" but accepts
# "^!w,h" (cards are ~2950 px wide, so nothing is actually upscaled).
SIZE = "^!2048,2048"
MAX_SIDE = 2048


def image_path(card: dict):
    return CACHE / "img" / f"{card['box']:02d}" / f"{card['id']}.jpg"


def local_file(folder: Path, card: dict) -> Path:
    return folder / Path(card["image"]).with_suffix(".jpg").name


def box_folders(root: Path) -> dict[int, Path]:
    folders = {}
    for p in root.iterdir():
        if p.is_dir() and p.name[:2].isdigit() and p.name[2:3] == "_":
            folders[int(p.name[:2])] = p
    return folders


def import_one(src: Path, dest: Path, size: tuple[int, int]) -> str | None:
    """Scale src like the IIIF request above and save it as dest. Returns an
    error message instead of raising, so one bad file doesn't stop the run."""
    try:
        with Image.open(src) as im:
            if im.size != size:
                return f"{src.name}: {im.size[0]}x{im.size[1]}, KB har {size[0]}x{size[1]}"
            im = im.convert("RGB")
            scale = MAX_SIDE / max(im.size)
            im = im.resize((round(im.width * scale), round(im.height * scale)), Image.Resampling.LANCZOS)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".tmp")
        im.save(tmp, "JPEG", quality=90)
        tmp.replace(dest)
    except OSError as e:
        return f"{src.name}: {e}"
    return None


def import_local(root: Path, boxes: list[int], limit: int | None, workers: int) -> None:
    folders = box_folders(root)
    with ProcessPoolExecutor(workers) as ex:
        for box_no in boxes:
            if box_no not in folders:
                print(f"låda {box_no}: ingen mapp {box_no:02d}_* i {root}", flush=True)
                continue
            cards = [c for c in load_cards(box_no)[:limit] if not image_path(c).exists()]
            missing = [c["id"] for c in cards if not local_file(folders[box_no], c).exists()]
            jobs = [ex.submit(import_one, local_file(folders[box_no], c), image_path(c), (c["width"], c["height"]))
                    for c in cards if c["id"] not in missing]
            errors = [e for e in (j.result() for j in jobs) if e]
            print(f"låda {box_no}: {len(jobs) - len(errors)} importerade från {folders[box_no].name}"
                  + (f", {len(missing)} saknas: {', '.join(missing[:5])}" if missing else ""), flush=True)
            for e in errors:
                print(f"  fel: {e}", flush=True)


def download(boxes: list[int], limit: int | None, interval: float) -> None:
    kb = KBClient(min_interval=interval)
    for box_no in boxes:
        cards = load_cards(box_no)[:limit]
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


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--box", default="1", help="'1', '1,2', '1-3' or 'all'")
    ap.add_argument("--limit", type=int, help="max cards per box")
    ap.add_argument("--interval", type=float, default=0.5, help="seconds between requests to KB")
    ap.add_argument("--from-dir", type=Path, help="import from local scans instead of downloading")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 4, help="parallel imports (--from-dir)")
    args = ap.parse_args()

    boxes = box_selection(args.box)
    if args.from_dir:
        import_local(args.from_dir, boxes, args.limit, args.workers)
    else:
        download(boxes, args.limit, args.interval)


if __name__ == "__main__":
    main()
