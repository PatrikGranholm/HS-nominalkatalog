"""Evaluate OCR result sets against hand-checked ground truth.

  python -m pipeline.evaluate sample --n 40 --box 1-2   # pick eval/sample.txt
  python -m pipeline.evaluate report                    # write eval/report.md

Ground truth lives in eval/gt/{id}.txt: the card text as typed, one
paragraph per block separated by blank lines, letter-spaced names written
normally ("Abell", not "A b e l l"). Words split at a line end are joined
("insänt", not "in- sänt"); hyphens that belong to the word are kept.
Handwriting is transcribed only when it adds something; faint duplicates
of typed text are left out.
"""

from __future__ import annotations

import argparse
import difflib
import random
import re
import statistics
import unicodedata

from pipeline.kbapi import DATA, ROOT, box_selection, load_cards, read_json
from pipeline.parse import collapse_spaced, parse, split_blocks

EVAL = ROOT / "eval"
QUOTES = str.maketrans({"–": "-", "—": "-", "’": "'", "‘": "'", "´": "'", "”": '"', "“": '"', "„": '"', "⌊": ""})


def normalise(text: str) -> str:
    """Comparable form: no grounding markup, collapsed letter spacing,
    unified dashes/quotes, single spaces."""
    text = "\n".join(b["text"] for b in split_blocks(text))
    text = unicodedata.normalize("NFC", collapse_spaced(text)).translate(QUOTES)
    text = re.sub(r"^\s*[L|]\s+(?=\S)", "", text)  # corner mark read as "L"
    text = re.sub(r"(\w)-\s+(?=[a-zåäöéü])", r"\1", text)  # rejoin line-end hyphenation
    text = re.sub(r"\[\s+", "[", re.sub(r"\s+\]", "]", text))
    return " ".join(text.split())


def with_layout(ref: str, ocr: str) -> str:
    """Give each ground-truth paragraph the label and box of the OCR block it
    best matches, so field parsing of the reference sees the same layout
    (e.g. a note in the top-right corner) as parsing of the OCR. Only used for
    the field checks; CER/WER compare the plain text."""
    blocks = [b for b in split_blocks(ocr) if b["box"]]
    out, used = [], set()
    for para in (p.strip() for p in ref.strip().split("\n\n")):
        key = normalise(para).lower()
        score, i = max(((difflib.SequenceMatcher(None, key, normalise(b["text"]).lower()).ratio(), i)
                        for i, b in enumerate(blocks) if i not in used), default=(0, None))
        if score >= 0.6:
            used.add(i)
            b = blocks[i]
            para = f"![{b['label']}]({','.join(map(str, b['box']))}) {para}"
        out.append(para)
    return "\n\n".join(out)


def cmd_sample(args) -> None:
    rng = random.Random(args.seed)
    cards = [c for b in box_selection(args.box) for c in load_cards(b)]
    ids = sorted(c["id"] for c in rng.sample(cards, args.n))
    (EVAL / "sample.txt").parent.mkdir(exist_ok=True)
    (EVAL / "sample.txt").write_text("\n".join(ids) + "\n")
    print(f"{len(ids)} kort -> eval/sample.txt")


def cmd_report(args) -> None:
    import jiwer

    gt = {p.stem: p.read_text(encoding="utf-8") for p in sorted((EVAL / "gt").glob("*.txt"))}
    if not gt:
        raise SystemExit("Ingen ground truth i eval/gt/")
    rows = []
    for tag_dir in sorted((DATA / "ocr").iterdir()):
        refs, hyps, secs, runs, surname_ok, shelf_ok, n_fields = [], [], [], set(), 0, 0, 0
        for cid, ref_raw in gt.items():
            p = tag_dir / cid[:2] / f"{cid}.json"
            if not p.exists():
                break
            res = read_json(p)
            refs.append(normalise(ref_raw) or " ")
            hyps.append(normalise(res["text"]) or " ")
            secs.append(res["seconds"])
            # Results from before "device" was recorded all ran on CPU.
            runs.add(f"{res['engine']}, {res.get('device', 'cpu')}"
                     + (f", {res['workers']} parallella" if res.get("workers", 1) > 1 else ""))
            r, h = parse(with_layout(ref_raw, res["text"])), parse(res["text"])
            if not r["guide"]:
                n_fields += 1
                surname_ok += (r["surname"] or "").lower() == (h["surname"] or "").lower()
                shelf_ok += [s.replace(" ", "") for s in r["shelfmarks"]] == [s.replace(" ", "") for s in h["shelfmarks"]]
        else:
            rows.append({
                "tag": tag_dir.name, "n": len(refs), "run": "; ".join(sorted(runs)),
                "cer": jiwer.cer(refs, hyps), "wer": jiwer.wer(refs, hyps),
                "surname": surname_ok / max(n_fields, 1), "shelf": shelf_ok / max(n_fields, 1),
                "secs": statistics.mean(secs),
                "worst": sorted(((jiwer.cer(r, h), cid) for r, h, cid in zip(refs, hyps, gt)), reverse=True)[:5],
            })
            continue
        print(f"{tag_dir.name}: saknar resultat för alla {len(gt)} kort, hoppar över")

    lines = [
        "# OCR-utvärdering", "",
        f"{len(gt)} handgranskade kort (`eval/gt/`). CER/WER efter normalisering "
        "(spärrade namn hopdragna, enhetliga streck/citattecken, blanksteg). "
        "Fälten tolkas med OCR:ens blockpositioner även för facit, så att t.ex. en anteckning "
        "i övre högra hörnet inte tas för rubriken.", "",
        "Tid = modellens sekunder per kort i respektive körning. Jämför bara tider från samma "
        "körning (motor och enhet): vid parallella anrop till vLLM är det svarstiden per anrop, "
        "inte genomströmningen, och CPU-tider påverkas av annan last på datorn.", "",
        "| Resultat | Kort | CER | WER | Efternamn rätt | Signum rätt | s/kort | Körning |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in sorted(rows, key=lambda r: r["cer"]):
        lines.append(f"| {r['tag']} | {r['n']} | {r['cer']:.2%} | {r['wer']:.2%} | "
                     f"{r['surname']:.0%} | {r['shelf']:.0%} | {r['secs']:.1f} | {r['run']} |")
    lines += ["", "## Sämsta kort per resultat", ""]
    for r in rows:
        lines.append(f"- **{r['tag']}**: " + ", ".join(f"{cid} ({c:.0%})" for c, cid in r["worst"]))
    (EVAL / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--n", type=int, default=40)
    s.add_argument("--box", default="1-2")
    s.add_argument("--seed", type=int, default=1)
    sub.add_parser("report")
    args = ap.parse_args()
    {"sample": cmd_sample, "report": cmd_report}[args.cmd](args)


if __name__ == "__main__":
    main()
