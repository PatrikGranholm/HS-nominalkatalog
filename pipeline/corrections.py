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

data/corrections/headings.json maps a card to its heading as it should
read, and/or the kind of heading ("person", "place", "org", "work", "other"):

  {"02-0277": {"to": "Antikvitets-arkivet", "cause": "ocr", "note": "…"},
   "12-0002": {"kind": "place", "cause": "ocr", "note": "…"}}

"to" takes the place of the heading block as read, before it is parsed into
name, dates and kind (see parse.parse), so the search, the Person facet, the
sort order and the authority links follow it; like the block it may start
with a "+" and end with "Se …". The card shows it with the heading as read
beside it, and a corrected kind with the kind as read.

Reports come in through a Google Form whose answers land in a Google Sheet
(see docs/rattelser.md). Approved rows about shelfmarks, names, life dates
and kinds of heading are added to the files with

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
HEADINGS = DATA / "corrections" / "headings.json"
# the kinds of heading as the card view names them ("Rubriktyp"), in lower case
KINDS = {"person": "person", "plats": "place", "organisation": "org", "verk": "work",
         "ämne/övrigt": "other", "ämne": "other", "övrigt": "other"}


class Corrections:
    def __init__(self, shelfmarks: dict[str, list[dict]] | None = None, headings: dict[str, dict] | None = None):
        self.by_card = shelfmarks or {}
        self.headings = headings or {}
        self.unused: list[tuple[str, str]] = []

    @classmethod
    def load(cls) -> "Corrections":
        return cls(read_json(SHELFMARKS) if SHELFMARKS.exists() else {},
                   read_json(HEADINGS) if HEADINGS.exists() else {})

    def heading(self, card_id: str) -> str | None:
        """The card's heading corrected, for parse.parse, or None."""
        return self.headings.get(card_id, {}).get("to")

    def kind(self, card_id: str) -> str | None:
        """The card's kind of heading corrected, or None."""
        return self.headings.get(card_id, {}).get("kind")

    def cause(self, card_id: str) -> str:
        return self.headings[card_id]["cause"]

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


def same_text(a: str, b: str) -> bool:
    return " ".join(a.split()) == " ".join(b.split())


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


HEADING_FIELDS = ("Namn", "Levnadsår", "Rubriktyp")


def import_rows(rows: list[dict], by_card: dict[str, list[dict]], parsed_card: Callable[[str], dict | None],
                headings: dict[str, dict] | None = None) -> ImportReport:
    """Add the approved rows to by_card (shelfmarks) and headings (name, life
    dates, kind of heading), both changed in place; rows about anything else
    are listed. parsed_card gives a card as the build reads it (parse.parse
    with its heading correction, and its "kind"), or None for no such card."""
    rep = ImportReport()
    headings = {} if headings is None else headings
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
        card_id, what = get(COL_CARD), get(COL_FIELD)
        if what != "Signum" and what not in HEADING_FIELDS:
            if get(COL_DONE):
                rep.done += 1  # corrected by hand
                continue
            rep.other_fields.append(f"{where}: {card_id} {what}: {get(COL_FROM)!r} -> {get(COL_TO)!r}")
            continue
        if not CARD_ID_RE.fullmatch(card_id) or (card := parsed_card(card_id)) is None:
            rep.problems.append(f"{where}: inget kort {card_id!r}")
            continue
        cause = get(COL_CAUSE).lower() or CAUSES.get(get(COL_WHERE))
        if cause not in ("ocr", "card"):
            rep.problems.append(f"{where}: {card_id}: skriv ocr eller card i kolumnen {COL_CAUSE}")
            continue
        time = next((get(c) for c in COL_TIME if get(c)), "")
        note = (get(COL_COMMENT) or "Rapporterat via formuläret.") + (f" ({time})" if time else "")
        if what in HEADING_FIELDS:
            if add_heading(rep, headings, card_id, card, what, get(COL_FROM), get(COL_TO), cause, note, where) \
                    and not get(COL_DONE):
                rep.to_mark.append(n)
            continue
        parsed = card["shelfmarks"]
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
        ok = [add_one(rep, by_card, card_id, parsed, shown_one, tos[i] if i < len(tos) else None, cause, note, where)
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


def new_heading(what: str, card: dict, shown: str, to: str) -> str:
    """The card's heading, as parsed, with a name or life dates replaced; a
    ValueError when what is shown is not in it. Without the marker and a
    cross-reference: parse keeps those from the card."""
    from pipeline.parse import DASHES, DATES_RE, split_persons

    heading = card["heading"] or ""
    name = ", ".join(filter(None, (card["surname"], card["forenames"])))
    if what == "Namn":
        # the name as the card view shows it ("Abell, Johannes"), a part of it, or the whole heading
        shown, to = " ".join(shown.split()) or name, " ".join(to.split())
        if shown not in heading and to in heading:
            return heading  # imported before
        if not shown or shown not in heading:
            raise ValueError(f"{shown!r} finns inte i rubriken {heading!r}")
        return heading.replace(shown, to, 1)
    # Levnadsår: in the parentheses after the first person's name
    to = to.strip().strip("()").strip()
    first, _ = split_persons(heading)
    if m := DATES_RE.search(first):
        if m.group(1).replace(" ", "") == to.replace(" ", "").translate(DASHES):
            return heading  # imported before
        if shown and shown.replace(" ", "").translate(DASHES).strip("()") != m.group(1).replace(" ", ""):
            raise ValueError(f"{shown!r} är inte levnadsåren i rubriken {heading!r}")
        return heading[:m.start(1)] + to + heading[m.end(1):]
    if shown:
        raise ValueError(f"rubriken {heading!r} har inga levnadsår")
    at = heading.find(name) + len(name) if name and name in heading else len(first.rstrip(" ,."))
    return f"{heading[:at]} ({to}){heading[at:]}"


def add_heading(rep: ImportReport, headings: dict[str, dict], card_id: str, card: dict, what: str,
                shown: str, to: str, cause: str, note: str, where: str) -> bool:
    """Add, change or skip the correction of a card's name, life dates or kind
    of heading: False when it cannot be made. A second correction of a card
    builds on the first."""
    if not to:
        rep.problems.append(f"{where}: {card_id}: inget rätt värde")
        return False
    if what == "Rubriktyp":
        key, value, now = "kind", KINDS.get(to.lower()), card.get("kind")
        if value is None:
            rep.problems.append(f"{where}: {card_id}: okänd rubriktyp {to!r}, skriv en av Person, Plats, "
                                "Organisation, Verk, Ämne/övrigt")
            return False
    else:
        key, now = "to", card["heading"] or ""
        try:
            value = new_heading(what, card, shown, to)
        except ValueError as e:
            rep.problems.append(f"{where}: {card_id}: {e}")
            return False
    if value == now or (key == "to" and same_text(value, now)):
        rep.already += 1  # imported before, or the card already reads it right
        return True
    old = headings.get(card_id)
    entry = {k: v for k, v in (old or {}).items() if k in ("to", "kind")} | {key: value}
    entry |= {"cause": cause, "note": note if not old or note in old["note"] else f"{old['note']} {note}"}
    headings[card_id] = {k: entry[k] for k in ("to", "kind", "cause", "note") if k in entry}
    (rep.changed if old else rep.added).append(f"{card_id} {what}: {now!r} -> {value!r}")
    return True


def write_shelfmarks(by_card: dict[str, list[dict]], path: Path = SHELFMARKS) -> None:
    """One line per card, in card order, so a diff shows what changed."""
    lines = [f" {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in sorted(by_card.items())]
    path.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")


def write_headings(headings: dict[str, dict], path: Path = HEADINGS) -> None:
    write_shelfmarks(headings, path)


def parsed_cards_from_ocr(tag: str, corrections: Corrections) -> Callable[[str], dict | None]:
    """A card as the build reads it: its heading corrected, and its kind."""
    from pipeline.kbapi import load_cards
    from pipeline.names import heading_kind
    from pipeline.ner import load_ner
    from pipeline.ocr import load_ocr
    from pipeline.parse import parse

    def get(card_id: str) -> dict | None:
        box = int(card_id[:2])
        try:
            card = next((c for c in load_cards(box) if c["id"] == card_id), None)
        except FileNotFoundError:
            return None
        if card is None:
            return None
        if not (ocr := load_ocr(tag, card)):
            return {"heading": None, "surname": None, "forenames": None, "shelfmarks": [], "kind": None}
        p = parse(ocr["text"], fixed := corrections.heading(card_id))
        head = None if fixed else load_ner(tag, box).get(card_id, {}).get("head")
        p["kind"] = corrections.kind(card_id) or (None if p["guide"] else heading_kind(p, head))
        return p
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
    corrections = Corrections.load()
    by_card, headings = corrections.by_card, corrections.headings
    before = json.dumps([by_card, headings])
    rep = import_rows(rows, by_card, parsed_cards_from_ocr(args.tag, Corrections(None, dict(headings))), headings)
    for title, items in (("Nya", rep.added), ("Ändrade", rep.changed), ("Annat, importeras inte", rep.other_fields),
                         ("Problem, importeras inte", rep.problems)):
        if items:
            print(f"{title}:\n" + "\n".join(f"  {x}" for x in items))
    print(f"{len(rep.added)} nya, {len(rep.changed)} ändrade, {rep.already} redan med, "
          f"{rep.waiting} väntar på granskning, {rep.rejected} avvisade"
          + (f", {rep.done} andra fält åtgärdade" if rep.done else ""))
    if rep.to_mark:
        print(f"Fyll i {COL_DONE} i arket{' när rättelserna är införda' if args.dry_run and (rep.added or rep.changed) else ''}: "
              + ", ".join(f"rad {n}" for n in rep.to_mark))
    if not args.dry_run and json.dumps([by_card, headings]) != before:
        write_shelfmarks(by_card)
        write_headings(headings)
        print(f"skrev {SHELFMARKS.relative_to(DATA.parent)} och {HEADINGS.relative_to(DATA.parent)}")


if __name__ == "__main__":
    main()
