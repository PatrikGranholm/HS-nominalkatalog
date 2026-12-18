"""Links from cards to descriptions elsewhere: manuscripta.se and Arken.

Both are matched by the card's shelfmarks.

  data/links/manuscripta.json  KB's manuscripts in manuscripta.se, from its
                               database dump (pipeline/manuscripta.py)
  data/links/arken.json        KB's archives in Arken, through their Libris
                               records (pipeline/arken.py)

A shelfmark matches when it is the same after shelfmark_key(): "Vp. 11 e" is
"HS Vp11e". A shelfmark that points into a volume or archive, "L 87:8" or
"L 97:3:11", also matches the whole one, "HS L87" or "HS L97", when nothing
matches it more closely. So does a lettered part of an L or R archive in Arken,
"L 20 d" or "R. 33 a", unless Libris has lettered archives of that number.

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

# "L 20 d", "R. 33 a", "L 8 a - q": a part of an L or R archive, named by a
# letter. Some lettered ones are archives of their own ("HS L129a-k" is not
# HS L129), and then the letter stays.
LETTER_RE = re.compile(r"^([lr]\d+)[a-zåäö](?:-[a-zåäö])?$")

# The L or R archive a shelfmark starts with, whatever follows: "L 159 Tillägg",
# "L 178a Tillägg", "L 120;99", "L 175 175", "L 8 le". Only for L and R: in other
# series a letter or a word names a volume of its own ("A 134 b").
ARCHIVE_RE = re.compile(r"^([LR])\s?\.?\s?(\d+)(?:\s?([a-zåäö])(?![\wåäö]))?")


def shelfmark_key(s: str) -> str:
    """'i: Vp. 11 e' and 'HS Vp11e' -> 'vp11e'. The number of a card among
    cards that belong together goes too, as in shelfValues (web/src/facets.ts):
    '1. L 2:1-14' -> 'l2:1-14'. So does a note in parentheses after it, such
    as the archive's title or a page: 'L 54 (Brändström-Ulich, E. Brev till
    Mia Leche Löfgren)' -> 'l54', 'Fm 18 (nr 4)' -> 'fm18'."""
    return re.sub(r"[\s.]+", "", bare(s)).lower()


def bare(s: str) -> str:
    """The shelfmark without what goes before it and the note after it. Before
    it, as in shelfValues (web/src/facets.ts): the card's number among cards that
    belong together, "i:" or "i" ("i L 62:46"), "HS", "efter", and a raised x or
    an asterisk ("* F. m. 40", "×F. m. 26")."""
    s = re.sub(r'^\s*(?:\d{1,2}[.:]\s)?(?:i\s*[:;]\s*|i\s(?=[A-ZÅÄÖ])|HS\s)?(?:annotation\s+")?(?:efter\s)?'
               r"[\s*×]*(?:x(?=[A-ZÅÄÖ]))?", "", s)
    return re.sub(r"(?<=\S)\s*\(.*$", "", s)


def shelfmark_keys(s: str, lettered: frozenset[str] = frozenset()) -> list[str]:
    """The shelfmark's key, then each enclosing part's, up to the whole volume's:
    'L 97:3:11' -> l97:3:11, l97:3, l97; 'L 11 c:1-4' -> l11c:1-4, l11c, l11.
    Then the L or R archive it starts with: 'L 159 Tillägg' -> l159tillägg, l159.
    `lettered`: the L and R archives with lettered archives of their own ('l129')."""
    keys = [shelfmark_key(s)]
    whole = s
    while (part := PART_RE.sub("", whole)) != whole and (k := shelfmark_key(part)):
        keys.append(k)
        whole = part
    if (m := ARCHIVE_RE.match(bare(s))) and (k := f"{m[1]}{m[2]}{m[3] or ''}".lower()) not in keys:
        keys.append(k)
    if (m := LETTER_RE.match(keys[-1])) and m[1] not in lettered:
        keys.append(m[1])
    return keys


def lettered_archives(signa) -> frozenset[str]:
    """'l129' for 'HS L129a-k': archives whose lettered parts are archives of their own."""
    return frozenset(m[1] for s in signa if (m := LETTER_RE.match(shelfmark_key(s))))


def match_shelfmark(shelfmark: str, index: dict, lettered: frozenset[str] = frozenset()):
    for k in shelfmark_keys(shelfmark, lettered):
        if k in index:
            return index[k]
    return None


class Links:
    """manuscripta.se and Arken links for card records."""

    def __init__(self, manuscripta: list[dict] | None = None, arken: list[dict] | None = None):
        self.manuscripta = {shelfmark_key(m["shelfmark"]): m for m in manuscripta or []}
        self.arken = {a["libris"]: a for a in arken or []}
        self.arken_by_signum = {shelfmark_key(a["signum"]): a["libris"] for a in arken or [] if a.get("signum")}
        # a range of lettered parts also by its first: "L 129 a-j" on the card is HS L129a-k
        for k, i in list(self.arken_by_signum.items()):
            if m := re.match(r"^([lr]\d+[a-zåäö])-[a-zåäö]$", k):
                self.arken_by_signum.setdefault(m[1], i)
        self.lettered = lettered_archives(a["signum"] for a in arken or [] if a.get("signum"))

    @classmethod
    def load(cls) -> "Links":
        return cls(read_json(MANUSCRIPTA) if MANUSCRIPTA.exists() else [],
                   read_json(ARKEN) if ARKEN.exists() else [])

    def arken_ids(self, rec: dict) -> list[str]:
        """Libris ids of the archives that match the card's shelfmarks."""
        ids = [i for s in rec.get("shelfmarks") or [] if (i := match_shelfmark(s, self.arken_by_signum, self.lettered))]
        return list(dict.fromkeys(ids))

    def card(self, rec: dict) -> list[dict]:
        """[{"shelfmark", "site", "label", "url"}]: per card shelfmark, its
        manuscripta.se manuscript, then its Arken archive. A link found from two
        shelfmarks is kept at the first."""
        out = []
        for s in rec.get("shelfmarks") or []:
            if ms := match_shelfmark(s, self.manuscripta):
                out.append({"shelfmark": s, "site": "manuscripta", "label": ms["shelfmark"], "url": ms["url"]})
            if (i := match_shelfmark(s, self.arken_by_signum, self.lettered)) and (a := self.arken[i]).get("url"):
                label = f"{a['title']} ({a['signum']})" if a.get("title") else a["signum"]
                out.append({"shelfmark": s, "site": "arken", "label": label, "url": a["url"]})
        return list({x["url"]: x for x in reversed(out)}.values())[::-1]
