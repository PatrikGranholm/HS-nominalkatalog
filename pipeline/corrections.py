"""Corrections by hand of what was read from a card.

data/corrections/shelfmarks.json maps a card's shelfmark, as parsed from the
OCR text, to the right one, or to null when it is no shelfmark at all:

  {"28-0702": [{"from": "F. 89", "to": "Fb 9",
                "note": "Kortet har ”F. 89”, som inte finns; troligen Fb 9."}]}

The reason, OCR or a typo on the card, goes in the note. The transcription
keeps what the OCR read; the card shows the corrected shelfmark with the
original beside it. A correction whose "from" is not among the card's
shelfmarks, as after a new OCR run, is reported by the build and left out.
"""

from __future__ import annotations

from pipeline.kbapi import DATA, read_json

SHELFMARKS = DATA / "corrections" / "shelfmarks.json"


class Corrections:
    def __init__(self, shelfmarks: dict[str, list[dict]] | None = None):
        self.by_card = shelfmarks or {}
        self.unused: list[tuple[str, str]] = []

    @classmethod
    def load(cls) -> "Corrections":
        return cls(read_json(SHELFMARKS) if SHELFMARKS.exists() else {})

    def shelfmarks(self, card_id: str, parsed: list[str]) -> tuple[list[str], dict[str, str]]:
        """The card's shelfmarks corrected, and {corrected: as read} for those
        changed."""
        fixes = {c["from"]: c["to"] for c in self.by_card.get(card_id, [])}
        self.unused += [(card_id, f) for f in fixes if f not in parsed]
        out, changed = [], {}
        for s in parsed:
            if s not in fixes:
                out.append(s)
            elif (to := fixes[s]) is not None:
                out.append(to)
                changed[to] = s
        return list(dict.fromkeys(out)), changed
