"""Named-entity recognition on card headings and descriptions.

Runs KBLab's Swedish BERT NER model on the parsed OCR text of each card and
stores the raw entities in data/ner/{tag}/{NN}.json:

  {"01-0193": {"sha": "...", "head": [["PER", "Adlercreutz", 1.0, 1, 12], ...],
               "body": [["PER", "Carl von Otter", 0.99, 88, 102], ...]}, ...}

Each entity is [label, text, score, start, end], with character offsets into
the heading or body text (see card_texts). Entities are whole words
("max" aggregation), so a name is never cut off mid-word.

"sha" identifies the parsed text the entities came from; cards whose OCR or
parsing has changed since are redone. How the entities are used (heading type, mentioned
names) is decided in pipeline/names.py, so those rules can change without
running the model again.
"""

from __future__ import annotations

import argparse
import hashlib

from pipeline.kbapi import DATA, box_selection, load_cards, read_json, write_json
from pipeline.ocr import load_ocr
from pipeline.names import body_text
from pipeline.parse import parse

MODEL = "KB/bert-base-swedish-cased-ner"
DEFAULT_TAG = "LightOnOCR-3-0.8B-grounding-1536px"


def ner_path(tag: str, box_no: int):
    return DATA / "ner" / tag / f"{box_no:02d}.json"


def load_ner(tag: str, box_no: int) -> dict:
    p = ner_path(tag, box_no)
    return read_json(p) if p.exists() else {}


def card_texts(raw: str) -> tuple[str, str] | None:
    """Heading and body (description plus "Se:" references) of a card."""
    p = parse(raw)
    if p["guide"]:
        return None
    return p["heading"] or "", body_text(p)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--box", default="all")
    ap.add_argument("--tag", default=DEFAULT_TAG, help="OCR result set (folder under data/ocr/)")
    ap.add_argument("--device", default=None, help="'cpu', 'cuda' (default: cuda if available)")
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--force", action="store_true", help="redo cards that already have entities")
    args = ap.parse_args()

    import torch
    from transformers import pipeline

    device = args.device or ("cuda" if torch.cuda.is_available() else "cpu")
    ner = pipeline("ner", model=MODEL, tokenizer=MODEL, aggregation_strategy="max", device=device)

    def entities(texts: list[str]) -> list[list]:
        out = [[] for _ in texts]
        todo = [(i, t) for i, t in enumerate(texts) if t.strip()]
        if not todo:
            return out  # the pipeline refuses an empty batch
        for (i, _), ents in zip(todo, ner([t for _, t in todo], batch_size=args.batch_size)):
            out[i] = [[e["entity_group"], e["word"], round(float(e["score"]), 3), e["start"], e["end"]]
                      for e in ents]
        return out

    for box_no in box_selection(args.box):
        done = load_ner(args.tag, box_no)
        todo = []
        for card in load_cards(box_no):
            ocr = load_ocr(args.tag, card)
            if not ocr:
                continue
            texts = card_texts(ocr["text"])
            if not texts:
                continue
            # of the parsed texts, so a parser change also redoes the card
            sha = hashlib.sha1("\n".join(texts).encode()).hexdigest()[:12]
            if done.get(card["id"], {}).get("sha") == sha and not args.force:
                continue
            todo.append((card["id"], sha, *texts))
        if not todo:
            continue
        heads = entities([t[2] for t in todo])
        bodies = entities([t[3] for t in todo])
        for (cid, sha, _, _), h, b in zip(todo, heads, bodies):
            done[cid] = {"sha": sha, "head": h, "body": b}
        write_json(ner_path(args.tag, box_no), dict(sorted(done.items())), indent=None)
        print(f"låda {box_no}: {len(todo)} kort ({len(done)} totalt)", flush=True)


if __name__ == "__main__":
    main()
