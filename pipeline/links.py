"""Links from cards to descriptions elsewhere: manuscripta.se, Arken, and
Riksarkivet for archives handed over to it.

All are matched by the card's shelfmarks.

  data/links/manuscripta.json  KB's manuscripts in manuscripta.se, from its
                               database dump (pipeline/manuscripta.py)
  data/links/arken.json        KB's archives in Arken, through their Libris
                               records (pipeline/arken.py)

A shelfmark matches when it is the same after shelfmark_key(): "Vp. 11 e" is
"HS Vp11e". A shelfmark that points into a volume or archive, "L 87:8" or
"L 97:3:11", also matches the whole one, "HS L87" or "HS L97", when nothing
matches it more closely. So does a lettered part of an L or R archive in Arken,
"L 20 d" or "R. 33 a", unless Libris has lettered archives of that number.

A shelfmark naming several volumes, "F.a. 9,15", "F. c. 5 & 6", "F d 6a-d",
matches each of them when it does not match as a whole, and so do the ranges
and lists in manuscripta.se's own entries ("Fd 4:2-5", "Fl 5:3 + Fl 5:7"). A
volume that manuscripta.se describes only in parts ("F.l. 9": Fl 9:1-9:5)
links to every part.

A collection the cards name that has since got a signum of its own links to
its archive in Arken: "Ellen Keys saml. 68:6" to HS L41, "Samf:s Pro fide et
christianismo arkiv, 3:2:4" to HS Acc2013/73.

An archive handed over to Riksarkivet links to its description there, the
same for every volume: LA, Frisinnade Landsföreningens arkiv (1990).

Arken is not matched by person: Libris names a writer as the creator of each
of their manuscripts that Arken describes, 340 of them for Strindberg.
"""

from __future__ import annotations

import re

from pipeline.kbapi import DATA, read_json

LINKS = DATA / "links"
MANUSCRIPTA = LINKS / "manuscripta.json"
ARKEN = LINKS / "arken.json"

# Collections named on the cards, and their signum now
RENAMED = [
    (re.compile(r"^(?:i\s*:\s*)?S[aá]mf:?s\.?\s?Pro fide et christianismo arkiv", re.I), "Acc 2013/73"),
    (re.compile(r"^(?:i\s*:\s*)?Ellen\s?Keys\s?saml", re.I), "L 41"),
]

# Archives handed over to Riksarkivet: the shelfmarks, the label, the description.
RIKSARKIVET = [
    (re.compile(r"^(?:i\s*:\s*)?LA\s?\d"), "Frisinnade Landsföreningens arkiv (LA)",
     "https://sok.riksarkivet.se/arkiv/X9FYFecRrH6d0G02H087k3"),
]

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
    """The shelfmark without what goes before it and the notes after it. Before
    it, as in shelfValues (web/src/facets.ts): the card's number among cards that
    belong together, "i:" or "i" ("i L 62:46"), "HS", "efter", and a raised x or
    an asterisk ("* F. m. 40", "×F. m. 26"). After it: a page ("F h 9 s. 25",
    "F.d.23 bl.40-43") and a note in parentheses or brackets, but a letter in
    parentheses is the volume's: "F.l. 4 (c)" is Fl 4c."""
    s = re.sub(r'^\s*(?:\d{1,2}[.:]\s)?(?:i\s*[:;]\s*|i\s(?=[A-ZÅÄÖ])|HS\s)?(?:annotation\s+")?(?:efter\s)?'
               r"[\s*×]*(?:x(?=[A-ZÅÄÖ]))?", "", s)
    s = re.sub(r"(?<=\d)\s*\.?\s*\(([a-z])\.?\)\s*$", r"\1", s)
    s = re.sub(r"(?<=\S)(?:\s*\(|(?:\s+|\.\s*)\[).*$", "", s)  # not Libris's "L135[tillägg]"
    s = re.sub(r"\s+efter\b.*$", "", s)  # what it was copied from: "A 134 b efter: A. 244"
    s = re.sub(r"(?<=\d)[.,]?\s*(?:s|sid|bl)\.\s*\d.*$", "", s)
    return isl(s)


# the Icelandic manuscripts as cards write them: "Cod.Isl. papp. - Fol. nr.118",
# "Isl. perg. 4:0 nr 15", "Isl. perg. nr 33 4:o"
_FORMAT = r"(fol|4:[o0]|8:[o0]|12:[o0])\.?"
_NR = r"(?:nr|n:o)?\.?\s?"
ISL_RE = re.compile(r"^(?:cod\.?\s?)?isl\.?\s?-?\s?(perg|papp)\.?[\s,.-]*"
                    rf"(?:{_FORMAT}[\s,.-]*{_NR}(\d{{1,4}})|{_NR}(\d{{1,4}})\s?,?\s?{_FORMAT})(?!\d)", re.I)


def isl(s: str) -> str:
    """An Icelandic manuscript as manuscripta.se writes it: 'Isl. papp. fol. 118'.
    What follows the number stays: 'Isl. perg. fol. 9 II'."""
    if not (m := ISL_RE.match(s)):
        return s
    fmt = (m[2] or m[5]).lower().replace(":0", ":o")
    return f"Isl. {m[1].lower()}. {fmt + '.' if fmt == 'fol' else fmt} {m[3] or m[4]}{s[m.end():]}"


def shelfmark_keys(s: str, lettered: frozenset[str] = frozenset()) -> list[str]:
    """The shelfmark's key, then each enclosing part's, up to the whole volume's:
    'L 97:3:11' -> l97:3:11, l97:3, l97; 'L 11 c:1-4' -> l11c:1-4, l11c, l11.
    Then the L or R archive it starts with: 'L 159 Tillägg' -> l159tillägg, l159.
    `lettered`: the L and R archives with lettered archives of their own ('l129')."""
    s = bare(s)
    keys = [shelfmark_key(s)]
    whole = s
    while (part := PART_RE.sub("", whole)) != whole and (k := shelfmark_key(part)):
        keys.append(k)
        whole = part
    if (m := ARCHIVE_RE.match(s)) and (k := f"{m[1]}{m[2]}{m[3] or ''}".lower()) not in keys:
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


# a series and volume: "F.a. 9", "Fd 2", "* F. m. 51", "A 134"
VOLUME_RE = re.compile(r"[A-ZÅÄÖ](?:\s?\.?\s?[a-zåäö](?![\wåäö]))?\s?\.?\s?(?=\d)")
# Peringskiöld's Monumenta, Fh, is cited by volume and page: "F.h. 6,8", "F.h.8. 40,46,47"
FH_RE = re.compile(r"^(F\s?\.?\s?h\s?\.?\s?\d+)(?:\s?\.?\s?,|\.\s\d)")
MAX_RANGE = 20


def volumes(s: str) -> list[str]:
    """The volumes a shelfmark names, each as a shelfmark: 'F.a. 9,15' -> F.a. 9,
    F.a. 15; 'Fd 2:1, 3-5' -> Fd 2:1, Fd 2:3, Fd 2:4, Fd 2:5; 'F d 6a-d' -> F d 6a,
    F d 6b, F d 6c, F d 6d; 'F.l. 1. F.l. 2' -> F.l. 1, F.l. 2. One volume: [s]."""
    s = bare(s).strip()
    if not VOLUME_RE.match(s):  # not a series and volume: "LA 1 A 98-102; B 62-69"
        return [s]
    if m := FH_RE.match(s):
        return [m[1]]
    items = [x for x in re.split(r"\s*(?:;(?!\s*\d)|\+|&|\boch\b)\s*", s) if x]
    # the series written again: "F.l. 1. F.l. 2", "F.b.15 c F.b.15 b. F.b.15 a"
    if (m := VOLUME_RE.match(s)) and (series := shelfmark_key(m[0])):
        again = re.compile(r"(?<=\S)[.\s]+(?=\*?\s?" + r"\s?\.?\s?".join(map(re.escape, series.upper()[0] + series[1:])) + r"\s?\.?\s?\d)")
        items = [y for x in items for y in again.split(x)]
    items = [y for x in items for y in re.split(r"\s*,\s*(?=\d)", x)]
    out: list[str] = []
    for x in items:
        x = x.strip(" .*")
        if out and re.match(r"^\d", x):
            # "15" after "F.a. 9" is F.a. 15, "3-5" after "Fd 2:1" is Fd 2:3-5
            prev = out[-1]
            x = (prev[: prev.rindex(":") + 1] if ":" in prev else re.sub(r"\d+\s?[a-zåäö]?$", "", prev)) + x
        if (m := re.match(r"^(.*?)(\d+)\s?-\s?(\d+)$", x)) and 0 < int(m[3]) - int(m[2]) <= MAX_RANGE:
            out += [f"{m[1]}{n}" for n in range(int(m[2]), int(m[3]) + 1)]
        elif (m := re.match(r"^(.*?\d)\s?([a-z])\s?-\s?([a-z])$", x)) and m[2] < m[3]:
            out += [f"{m[1]}{chr(c)}" for c in range(ord(m[2]), ord(m[3]) + 1)]
        elif x:
            out.append(x)
    return out or [s]


class Links:
    """manuscripta.se and Arken links for card records."""

    def __init__(self, manuscripta: list[dict] | None = None, arken: list[dict] | None = None):
        # "B 179 [1]" … "B 179 [4]" are parts of B 179
        named = [(re.sub(r"\s*\[(\d+)\]$", r":\1", m["shelfmark"]), m) for m in manuscripta or []]
        self.manuscripta = {shelfmark_key(sm): m for sm, m in named}
        # an entry's ranges and lists also by each volume: "Fd 4:2-5" is Fd 4:3
        for sm, m in named:
            for v in volumes(sm):
                self.manuscripta.setdefault(shelfmark_key(v), m)
        # the parts of a volume manuscripta.se describes only in parts: fl9 -> Fl 9:1 … Fl 9:5,
        # and in the F series by letter, fl7 -> Fl 7a, Fl 7b (elsewhere D 121b is not part of D 121)
        self.ms_parts: dict[str, list[dict]] = {}
        for k, m in sorted(self.manuscripta.items(), key=lambda x: natural(x[0])):
            wholes = []
            whole = k
            while ":" in whole:
                whole = whole.rsplit(":", 1)[0]
                wholes.append(whole)
            if lettered := re.match(r"^(f[a-zåäö]\d+)[a-zåäö]$", whole):
                wholes.append(lettered[1])
            for whole in wholes:
                if whole not in self.manuscripta and m not in (parts := self.ms_parts.setdefault(whole, [])):
                    parts.append(m)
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

    def manuscripts(self, s: str) -> list[dict]:
        """The manuscripta.se entries of a card shelfmark: its own, the parts of the
        volume it names, or else those of each volume it names."""
        def one(v: str) -> list[dict]:
            if hit := match_shelfmark(v, self.manuscripta):
                return [hit]
            return self.ms_parts.get(shelfmark_key(v), [])
        if found := one(s):
            return found
        vols = volumes(s)
        return list({id(m): m for v in vols for m in one(v)}.values()) if vols != [bare(s).strip()] else []

    def archives(self, s: str) -> list[str]:
        """Libris ids of the Arken archives of a card shelfmark, or else of each volume it names."""
        for re_, signum in RENAMED:
            if re_.match(s):
                return [i] if (i := match_shelfmark(signum, self.arken_by_signum)) else []
        if i := match_shelfmark(s, self.arken_by_signum, self.lettered):
            return [i]
        vols = volumes(s)
        if vols == [bare(s).strip()]:
            return []
        return list(dict.fromkeys(i for v in vols if (i := match_shelfmark(v, self.arken_by_signum, self.lettered))))

    def arken_ids(self, rec: dict) -> list[str]:
        """Libris ids of the archives that match the card's shelfmarks."""
        return list(dict.fromkeys(i for s in rec.get("shelfmarks") or [] for i in self.archives(s)))

    def card(self, rec: dict) -> list[dict]:
        """[{"shelfmark", "site", "label", "url"}]: per card shelfmark, its
        manuscripta.se manuscripts, then its Arken archives, then the archive at
        Riksarkivet it was handed over to. A link found from two
        shelfmarks is kept at the first."""
        out = []
        for s in rec.get("shelfmarks") or []:
            for ms in self.manuscripts(s):
                out.append({"shelfmark": s, "site": "manuscripta", "label": ms["shelfmark"], "url": ms["url"]})
            for i in self.archives(s):
                if (a := self.arken[i]).get("url"):
                    label = f"{a['title']} ({a['signum']})" if a.get("title") else a["signum"]
                    out.append({"shelfmark": s, "site": "arken", "label": label, "url": a["url"]})
            for re_, label, url in RIKSARKIVET:
                if re_.match(s):
                    out.append({"shelfmark": s, "site": "riksarkivet", "label": label, "url": url})
        return list({x["url"]: x for x in reversed(out)}.values())[::-1]


def natural(k: str) -> list:
    """'fl9:10' after 'fl9:2'."""
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", k)]
