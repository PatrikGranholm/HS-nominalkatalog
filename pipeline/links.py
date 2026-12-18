"""Links from cards to descriptions elsewhere: manuscripta.se and Arken.

Both are matched by the card's shelfmarks.

  data/links/manuscripta.json  KB's manuscripts in manuscripta.se, from its
                               database dump (pipeline/manuscripta.py)
  data/links/arken.json        KB's archives in Arken, through their Libris
                               records (pipeline/arken.py)

A shelfmark matches when it is the same after shelfmark_key(): "Vp. 11 e" is
"HS Vp11e". A shelfmark that points into a volume or archive, "L 87:8" or
"L 97:3:11", also matches the whole one, "HS L87" or "HS L97", when nothing
matches it more closely.

Arken is not matched by person: Libris names a writer as the creator of each
of their manuscripts that Arken describes, 340 of them for Strindberg.
"""

from __future__ import annotations

import re

from pipeline.kbapi import DATA, read_json

LINKS = DATA / "links"
MANUSCRIPTA = LINKS / "manuscripta.json"
ARKEN = LINKS / "arken.json"

# "L 87:8", "L 69:114:Erik XIV", "SgA:Börjesson 1": a part of the volume or
# archive after a colon. "4:o" is a format, not a part: "Isl. papp. 4:o 56".
PART_RE = re.compile(r":(?!\s*o\b)[^:]*$")


def shelfmark_key(s: str) -> str:
    """'i: Vp. 11 e' and 'HS Vp11e' -> 'vp11e'. The number of a card among
    cards that belong together goes too, as in shelfValues (web/src/facets.ts):
    '1. L 2:1-14' -> 'l2:1-14'."""
    s = re.sub(r"^\s*(?:\d{1,2}[.:]\s)?(?:i:|HS\s)?\s*", "", s)
    return re.sub(r"[\s.]+", "", s).lower()


def shelfmark_keys(s: str) -> list[str]:
    """The shelfmark's key, then each enclosing part's, up to the whole volume's:
    'L 97:3:11' -> l97:3:11, l97:3, l97."""
    keys = [shelfmark_key(s)]
    while (whole := PART_RE.sub("", s)) != s and (k := shelfmark_key(whole)):
        keys.append(k)
        s = whole
    return keys


def match_shelfmark(shelfmark: str, index: dict):
    for k in shelfmark_keys(shelfmark):
        if k in index:
            return index[k]
    return None


class Links:
    """manuscripta.se and Arken links for card records."""

    def __init__(self, manuscripta: list[dict] | None = None, arken: list[dict] | None = None):
        self.manuscripta = {shelfmark_key(m["shelfmark"]): m for m in manuscripta or []}
        self.arken = {a["libris"]: a for a in arken or []}
        self.arken_by_signum = {shelfmark_key(a["signum"]): a["libris"] for a in arken or [] if a.get("signum")}

    @classmethod
    def load(cls) -> "Links":
        return cls(read_json(MANUSCRIPTA) if MANUSCRIPTA.exists() else [],
                   read_json(ARKEN) if ARKEN.exists() else [])

    def arken_ids(self, rec: dict) -> list[str]:
        """Libris ids of the archives that match the card's shelfmarks."""
        ids = [i for s in rec.get("shelfmarks") or [] if (i := match_shelfmark(s, self.arken_by_signum))]
        return list(dict.fromkeys(ids))

    def card(self, rec: dict) -> list[dict]:
        """[{"shelfmark", "site", "label", "url"}]: per card shelfmark, its
        manuscripta.se manuscript, then its Arken archive. A link found from two
        shelfmarks is kept at the first."""
        out = []
        for s in rec.get("shelfmarks") or []:
            if ms := match_shelfmark(s, self.manuscripta):
                out.append({"shelfmark": s, "site": "manuscripta", "label": ms["shelfmark"], "url": ms["url"]})
            if (i := match_shelfmark(s, self.arken_by_signum)) and (a := self.arken[i]).get("url"):
                label = f"{a['title']} ({a['signum']})" if a.get("title") else a["signum"]
                out.append({"shelfmark": s, "site": "arken", "label": label, "url": a["url"]})
        return list({x["url"]: x for x in reversed(out)}.values())[::-1]
