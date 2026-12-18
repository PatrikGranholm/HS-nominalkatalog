"""Corrections by hand of what was read from a card.

data/corrections/shelfmarks.json maps a card's shelfmark, as parsed from the
OCR text, to the right one, or to null when it is no shelfmark at all:

  {"28-0702": [{"from": "F. 89", "to": "Fb 9", "cause": "card",
                "note": "Kortet har ”F. 89”, som inte finns; troligen Fb 9."}]}

"cause" says where the error is: "ocr" when the card is right and the OCR
misread it, "card" when the card itself is wrong. The note says more. The
transcription keeps what the OCR read; the card shows the corrected shelfmark
with what was read ("tolkat som") or what the card has ("på kortet") beside it. A correction whose "from" is not among the card's
shelfmarks, as after a new OCR run, is reported by the build and left out.

Reports come in through a Google Form whose answers land in a Google Sheet
(see docs/rattelser.md). Approved rows are added to the file with

  python -m pipeline.corrections import svar.csv [--dry-run]

which reads the sheet downloaded as CSV, checks each row against the card,
and skips rows already imported.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from pipeline.kbapi import DATA, read_json

SHELFMARKS = DATA / "corrections" / "shelfmarks.json"


class Corrections:
    def __init__(self, shelfmarks: dict[str, list[dict]] | None = None):
        self.by_card = shelfmarks or {}
        self.unused: list[tuple[str, str]] = []

    @classmethod
    def load(cls) -> "Corrections":
        return cls(read_json(SHELFMARKS) if SHELFMARKS.exists() else {})

    def shelfmarks(self, card_id: str, parsed: list[str]) -> tuple[list[str], dict[str, dict]]:
        """The card's shelfmarks corrected, and {corrected: {"read", "cause"}}
        for those changed."""
        fixes = {c["from"]: c for c in self.by_card.get(card_id, [])}
        self.unused += [(card_id, f) for f in fixes if f not in parsed]
        out, changed = [], {}
        for s in parsed:
            if s not in fixes:
                out.append(s)
            elif (to := fixes[s]["to"]) is not None:
                out.append(to)
                changed[to] = {"read": s, "cause": fixes[s]["cause"]}
        return list(dict.fromkeys(out)), changed


# ---------- import from the form's answers ----------

# The form's questions, as the sheet's column titles (see docs/rattelser.md)
COL_TIME = ("Tidstämpel", "Timestamp")
COL_CARD = "Kort"
COL_FIELD = "Vad är fel?"
COL_FROM = "Så här visas det nu"
COL_TO = "Så här ska det vara"
COL_WHERE = "Var finns felet?"
COL_COMMENT = "Källa eller kommentar"
# added by hand in the sheet, right of the answers
COL_STATUS = "Status"
COL_CAUSE = "Orsak"
COL_DONE = "Åtgärdad"  # the date the correction was made, "2026-12-18"

CAUSES = {"Kortet är rätt men har tolkats fel": "ocr", "Felet står på kortet": "card"}
NO_SHELFMARK = {"-", "–", "inget", "inget signum", "inte ett signum"}
CARD_ID_RE = re.compile(r"\d{2}-\d{4}")


def _spacing(s: str) -> str:
    return re.sub(r"\.\s+", ".", " ".join(s.split())).rstrip(".")


def same(a: str, b: str) -> bool:
    """The same shelfmark, whether spaced after its dots or ended with one: the
    form's "F.l. 21" is the card's "F. l. 21", "P. 20." its "P.20". Other
    spaces and letter case count: "L 1 1" is not "L 11", "x. 658" not "X. 658"."""
    return _spacing(a) == _spacing(b)


def parts(value: str) -> list[str]:
    """The shelfmarks of a field, as the card view lists them: "x. 658 ; L. 1852"."""
    return [p for p in re.split(r"\s*;\s*", value) if p]


@dataclass
class ImportReport:
    added: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    already: int = 0
    waiting: int = 0
    rejected: int = 0
    other_fields: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    done: int = 0  # other fields marked Åtgärdad, not listed
    to_mark: list[int] = field(default_factory=list)  # rows now in the file, Åtgärdad still empty


def import_rows(rows: list[dict], by_card: dict[str, list[dict]],
                parsed_shelfmarks: Callable[[str], list[str] | None]) -> ImportReport:
    """Add the approved shelfmark rows to by_card (changed in place).
    parsed_shelfmarks gives a card's shelfmarks as parsed, or None for no such
    card."""
    rep = ImportReport()
    for n, row in enumerate(rows, 2):  # row 1 is the header
        get = lambda col: (row.get(col) or "").strip()
        where = f"rad {n}"
        status = get(COL_STATUS).lower()
        if status in ("avvisad", "avvisat", "nej"):
            rep.rejected += 1
            continue
        if status not in ("godkänd", "godkänt", "ja"):
            rep.waiting += 1
            continue
        card_id = get(COL_CARD)
        if get(COL_FIELD) != "Signum":
            if get(COL_DONE):
                rep.done += 1  # corrected by hand
                continue
            rep.other_fields.append(f"{where}: {card_id} {get(COL_FIELD)}: {get(COL_FROM)!r} -> {get(COL_TO)!r}")
            continue
        if not CARD_ID_RE.fullmatch(card_id) or (parsed := parsed_shelfmarks(card_id)) is None:
            rep.problems.append(f"{where}: inget kort {card_id!r}")
            continue
        cause = get(COL_CAUSE).lower() or CAUSES.get(get(COL_WHERE))
        if cause not in ("ocr", "card"):
            rep.problems.append(f"{where}: {card_id}: skriv ocr eller card i kolumnen {COL_CAUSE}")
            continue
        shown = get(COL_FROM) or (parsed[0] if len(parsed) == 1 else "")
        to = None if get(COL_TO).lower() in NO_SHELFMARK else get(COL_TO)
        if not to and to is not None:
            rep.problems.append(f"{where}: {card_id}: inget rätt värde")
            continue
        # several shelfmarks shown, "x. 658 ; L. 1852" -> "X. 658": each takes the
        # right value in its place, and those left over are no shelfmarks
        froms, tos = parts(shown) or [shown], parts(to) if to else []
        if len(tos) > len(froms):
            rep.problems.append(f"{where}: {card_id}: fler rätta värden än signum, {tos} för {froms}")
            continue
        time = next((get(c) for c in COL_TIME if get(c)), "")
        note = get(COL_COMMENT) or "Rapporterat via formuläret."
        ok = [add_one(rep, by_card, card_id, parsed, shown_one, tos[i] if i < len(tos) else None, cause,
                      note + (f" ({time})" if time else ""), where)
              for i, shown_one in enumerate(froms)]
        if all(ok) and not get(COL_DONE):
            rep.to_mark.append(n)
    return rep


def add_one(rep: ImportReport, by_card: dict[str, list[dict]], card_id: str, parsed: list[str],
            shown: str, to: str | None, cause: str, note: str, where: str) -> bool:
    """Add, change or skip the correction of one shown shelfmark: False when it
    cannot be made."""
    fixes = by_card.setdefault(card_id, [])
    # the shelfmark as parsed, or one already corrected: then its correction changes
    old = next((f for f in fixes if same(f["from"], shown) or (f["to"] and same(f["to"], shown))), None)
    if old is None and to and any(same(p, to) for p in parsed):
        rep.already += 1  # the card already reads it right, by a parse rule
        if not fixes:
            del by_card[card_id]
        return True
    if old is None and not any(same(p, shown) for p in parsed):
        rep.problems.append(f"{where}: {card_id}: {shown!r} finns inte bland kortets signum {parsed}")
        if not fixes:
            del by_card[card_id]
        return False
    entry = {"from": old["from"] if old else next(p for p in parsed if same(p, shown)),
             "to": to, "cause": cause, "note": note}
    if old and old["to"] == entry["to"] and old["cause"] == entry["cause"]:
        rep.already += 1
    elif old:
        fixes[fixes.index(old)] = entry
        rep.changed.append(f"{card_id}: {entry['from']!r} -> {to!r}")
    else:
        fixes.append(entry)
        rep.added.append(f"{card_id}: {entry['from']!r} -> {to!r}")
    return True


def write_shelfmarks(by_card: dict[str, list[dict]], path: Path = SHELFMARKS) -> None:
    """One line per card, in card order, so a diff shows what changed."""
    lines = [f" {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in sorted(by_card.items())]
    path.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")


def parsed_shelfmarks_from_ocr(tag: str) -> Callable[[str], list[str] | None]:
    from pipeline.kbapi import load_cards
    from pipeline.ocr import load_ocr
    from pipeline.parse import parse

    def get(card_id: str) -> list[str] | None:
        box = int(card_id[:2])
        try:
            card = next((c for c in load_cards(box) if c["id"] == card_id), None)
        except FileNotFoundError:
            return None
        if card is None:
            return None
        ocr = load_ocr(tag, card)
        return parse(ocr["text"])["shelfmarks"] if ocr else []
    return get


def main() -> None:
    from pipeline.build import DEFAULT_TAG

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    imp = sub.add_parser("import", help="add the approved rows of the form's answers (CSV)")
    imp.add_argument("csv", type=Path)
    imp.add_argument("--dry-run", action="store_true", help="report only, change nothing")
    imp.add_argument("--tag", default=DEFAULT_TAG, help="OCR result set (folder under data/ocr/)")
    args = ap.parse_args()

    with args.csv.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    missing = [c for c in (COL_CARD, COL_FIELD, COL_FROM, COL_TO, COL_WHERE, COL_STATUS) if rows and c not in rows[0]]
    if missing:
        raise SystemExit(f"kolumner saknas i {args.csv}: {', '.join(missing)}")
    by_card = read_json(SHELFMARKS) if SHELFMARKS.exists() else {}
    rep = import_rows(rows, by_card, parsed_shelfmarks_from_ocr(args.tag))
    for title, items in (("Nya", rep.added), ("Ändrade", rep.changed), ("Andra fält, importeras inte", rep.other_fields),
                         ("Problem, importeras inte", rep.problems)):
        if items:
            print(f"{title}:\n" + "\n".join(f"  {x}" for x in items))
    print(f"{len(rep.added)} nya, {len(rep.changed)} ändrade, {rep.already} redan med, "
          f"{rep.waiting} väntar på granskning, {rep.rejected} avvisade"
          + (f", {rep.done} andra fält åtgärdade" if rep.done else ""))
    if rep.to_mark:
        print(f"Fyll i {COL_DONE} i arket{' när rättelserna är införda' if args.dry_run and (rep.added or rep.changed) else ''}: "
              + ", ".join(f"rad {n}" for n in rep.to_mark))
    if not args.dry_run and (rep.added or rep.changed):
        write_shelfmarks(by_card)
        print(f"skrev {SHELFMARKS.relative_to(DATA.parent)}")


if __name__ == "__main__":
    main()
