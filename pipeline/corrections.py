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
