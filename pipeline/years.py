"""Years the material on a card is from, for filtering by period.

Taken from the description and "Se:" references, not the heading: life
dates "(1790-1855)" say when a person lived, not when the material was
written. Recognised:

  1758                    one year
  1661-63, 1685-1730      a range (short end filled in from the start)
  spelåret 1979/80        a season
  1700-talet, 1400-t.     a century: 1700-1799, also before 1000: 900-talet
  1690-talet              a decade: 1690-1699
  1500- och 1600-talen    two joined by och, el., &, a hyphen: 1500-1699;
  1740-60-talet,          1740-1769; 1780-1799; 1600-1799
  1780- och 90-talen,
  16- och 1700-talen

A "-talet" counts in centuries when all its numbers are whole hundreds, and
in decades otherwise: "1800-talet" is 1800-1899, "1790- och 1800-talen"
1790-1809. With no century given ("80- och 90-talen", "40-talet") it gives
no years.

Skipped: life dates of other persons named in the text ("Wuolijoki, Hella
(1886-1954)"), accession numbers ("acc. 1972/16", "1949/31" on its own line is
also an accession), and numbers after "nr", "N:o", "s.", "fol.", "pag."
or "MfH" or a shelfmark's letters ("* D. 1024."), or before "brev", "bl.", "st.", "sidor" etc., which are counts or
page numbers ("1635 brev från 347 brevskrivare").
"""

from __future__ import annotations

import re

FIRST, LAST = 100, 2029
# A century or decade, "-talet", alone or two joined, the first without
# "-talet": "1500- och 1600-talen", "1400- el.1500-talet", "800- l. 900-t." ("l."
# is the OCR's "el.", sometimes read as "1."), "1740-60-talet", "1680-90 talen",
# "1860- och -70-talets". The first may be any two digits ("16- och 1700-talen"),
# otherwise numbers end in 0. "t." needs a hyphen, so "1569 t.o.m." is no decade.
TAL_RE = re.compile(r"\b(\d{2}|\d{2,3}0)(?:\s*[-–]?\s*(?:och|o\.|&|el\.|eller|[l1]\.|,|[-–])\s*[-–]?\s*(\d{1,3}0))?"
                    r"\s*(?:[-–]\s*t\.(?!\s?o\.?\s?m)|[-–]?\s*tal(?:et|ets|en|ens)\b)")
RANGE_RE = re.compile(r"\b(1[0-9]{3}|20[0-2][0-9])\s*[-–]\s*(\d{2,4})\b(?!\s*[-–]\s*t)")
SEASON_RE = re.compile(r"\b(1[0-9]{3}|20[0-2][0-9])\s*/\s*(\d{2})\b")
YEAR_RE = re.compile(r"\b(1[0-9]{3}|20[0-2][0-9])\b")
# what may stand before a number that is not a year
NOT_YEAR_BEFORE = re.compile(r"(?:\b(?:nr|n:o|no|s|fol|pag|pp|sid|acc|MfH|vol|bl)\.?\s*|[:/]"
                             r"|(?<!\d)\d{1,3}\s*[-–]\s*)$", re.I)  # last: end of a page range "s. 835-1071"
# a shelfmark's letters right before the number: "* D. 1024.", "A. 148", "Vs. 1024",
# "D 1020 c" (capitals only when there is no full stop).
# One or two letters only, so "Dat. 1758" and "Dec. 1630" stay years.
SHELF_BEFORE = re.compile(r"(?:^|[^\w])\*?\s*(?:[A-ZÅÄÖ][a-zåäö]?\.|[A-ZÅÄÖ]{1,2})\s*"
                          r"(?:\d+\s?[a-z]?\s?,\s?)*$")  # also the later numbers in "D. 1034, 1035"
# what may follow a number that counts things ("1635 brev", "1200 bl.")
NOT_YEAR_AFTER = re.compile(r"^\s*(?:brev|bl\b|blad|st\b|sidor|s\.|sid|ex\b|exemplar|vol|volymer|ark|kort|"
                            r"nummer|nr|fotografier|bilder|handskrifter|pag|"
                            # amounts and anniversaries: "1200 kr", "1000 daler", "1100-årsminnet"
                            r"kr\b|kronor|riksdaler|rdr|rd\b|daler|dal\b|mark\b|skilling|varieteter|-års)", re.I)
# Life dates of a person named in the text, in the catalogue's form "Surname,
# Forenames (dates)": "Wuolijoki, Hella (1886-1954)", "Lindblom, Carl Axel (1856- )".
# A title's dates in parentheses ("Handlingar (1661-63)") are not in that form.
LIFE_DATES_RE = re.compile(r"([A-ZÅÄÖ][\w'-]{1,30},\s*[A-ZÅÄÖ][^()\n]{0,50}?)\s*"
                           r"\(\s*(?:f\.|d\.|född|död)?\s*\d{4}\s*(?:[-–]\s*(?:\d{2,4})?)?\s*\)")
ACCESSION_RE = re.compile(r"(?:\bacc\.?\s*|^\s*)\d{4}\s*/\s*\d+\s*[.,]?\s*$", re.I | re.M)


def full_end(start: int, end: str) -> int:
    """'1661-63' -> 1663, '1698-1702' -> 1702."""
    if len(end) >= 4:
        return int(end)
    return int(str(start)[: 4 - len(end)] + end)


def tal_span(first: str, second: str | None) -> tuple[int, int] | None:
    """The years of a "-talet": "1690" -> 1690-1699, "1700" -> 1700-1799,
    "1780", "90" -> 1780-1799, "16", "1700" -> 1600-1799."""
    if second is None:
        if len(first) < 3:  # "40-talet": which century?
            return None
        a = int(first)
        return a, a + (99 if a % 100 == 0 else 9)
    if len(first) < 3:
        if len(second) < 3 or int(second) % 100:  # "80- och 90-talen", "12, 1760-talet"
            return None
        a = int(first) * 100
    else:
        a = int(first)
    b = full_end(a, second) if len(second) < 3 else int(second)
    if b < a:
        return None
    return a, b + (99 if a % 100 == 0 and b % 100 == 0 else 9)


def years(text: str) -> list[list[int]]:
    """Merged [start, end] intervals of the years mentioned in text."""
    text = LIFE_DATES_RE.sub(lambda m: m[1] + " " * (len(m[0]) - len(m[1])), ACCESSION_RE.sub(" ", text))
    spans: list[list[int]] = []
    taken = [False] * len(text)

    def add(m: re.Match, a: int, b: int, start: int | None = None) -> None:
        start = m.start() if start is None else start
        if any(taken[start:m.end()]):
            return
        # A skipped match still claims its numbers, so the end of a skipped
        # range ("pp. 1002-1044") is not picked up again as a single year.
        for i in range(start, m.end()):
            taken[i] = True
        before = text[:start]
        if NOT_YEAR_BEFORE.search(before) or SHELF_BEFORE.search(before) or NOT_YEAR_AFTER.match(text[m.end():]):
            return
        if FIRST <= a <= b <= LAST and b - a <= 200:
            spans.append([a, b])

    for m in TAL_RE.finditer(text):
        if span := tal_span(m[1], m[2]):
            add(m, *span)
        # the two don't make one ("1650 och 1600-talen"): the second alone
        elif m[2] and (span := tal_span(m[2], None)):
            add(m, *span, start=m.start(2))
    for m in RANGE_RE.finditer(text):
        a = int(m[1])
        add(m, a, full_end(a, m[2]))
    for m in SEASON_RE.finditer(text):
        a = int(m[1])
        add(m, a, full_end(a, m[2]))
    for m in YEAR_RE.finditer(text):
        add(m, int(m[1]), int(m[1]))

    spans.sort()
    merged: list[list[int]] = []
    for a, b in spans:
        if merged and a <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


# Life dates of the heading, as parse.py gives them (spaces removed): "1866-1930",
# "1642-98", "omkr.1550-1624", "f.1743,d.1820", "1849-", "-1609", "d.1868",
# "+1706", "1200-talet", "1660-talet-1724". Years before Christ ("445-385f.Kr.")
# are left out.
APPROX = r"(?:omkr\.|c:a|ca\.?|c\.|o\.|dpt|tidigare)?"
LIFE_RANGE_RE = re.compile(rf"^{APPROX}(\d{{3,4}})(?:-talet)?(?:el\.\d{{2,4}})?-{APPROX}(\d{{2,4}})(?:-?talet)?(?!\d)")
LIFE_BIRTH_RE = re.compile(rf"^(?:f\.)?{APPROX}(\d{{4}})(?:-(?:\.+|förf\.?)?)?$|^f\.(\d{{4}})")
LIFE_DEATH_RE = re.compile(rf"(?:^-|^\+|(?:^|,)d\.){APPROX}(\d{{4}})")
LIFE_CENTURY_RE = re.compile(rf"^{APPROX}(\d{{1,2}})00-talet$")
LIFESPAN = 100  # assumed for a person with only a birth or a death year
SCANNED = 2015  # the cards were scanned in 2015 (a few cards in 2016-17)


def life_years(dates: str | None, until: int = SCANNED) -> list[list[int]]:
    """The heading's life dates as one [start, end] interval, for a card whose
    text gives no years of its own: the person's lifetime is then the best guess
    at when the material is from. A birth or death year alone is taken to span
    LIFESPAN years after or before it. The interval ends at the latest in
    `until`, the year the cards were scanned: "Ahlin, Lars (1937- )" gives
    1937-2015, since the material can't be from later than the card."""
    span = _life_span(dates)
    if not span or span[0] > until:
        return []
    return [[span[0], min(span[1], until)]]


def _life_span(dates: str | None) -> list[int] | None:
    if not dates or "Kr" in dates:
        return None
    if m := LIFE_CENTURY_RE.match(dates):
        a = int(m[1]) * 100
        return [a, a + 99]
    if (m := re.search(r"f\.(\d{4}),d\.(\d{4})", dates)) or (m := LIFE_RANGE_RE.match(dates)):
        a, b = int(m[1]), full_end(int(m[1]), m[2])
        if "talet" in dates[: m.end(1) + 6]:  # "1660-talet-1724": born in the 1660s
            a = a // 10 * 10
        return [a, b] if FIRST <= a <= b <= LAST and b - a <= 120 else None
    if m := LIFE_DEATH_RE.search(dates):
        b = int(m[1])
        return [max(FIRST, b - LIFESPAN), b] if FIRST <= b <= LAST else None
    if m := LIFE_BIRTH_RE.match(dates):
        a = int(m[1] or m[2])
        if "-" in dates or dates.startswith("f."):
            return [a, min(LAST, a + LIFESPAN)] if FIRST <= a <= LAST else None
    return None


# Birth and death years written out in full, for matching against authority
# records: "1740-1795", "1642-98", "f.1743,d.1820", "Lagerlöf,Selma,1858-1940,förf.".
# Approximate or partial dates ("omkr.1550-1624", "dpt1667-1732", "1660-talet-1724",
# "1408el.1409-1470", "1849-", "-1609") give none.
NOT_EXACT_RE = re.compile(r"omkr|c:a|\bca\b|\bc\.|\bo\.\d|dpt|tidigare|talet|el\.|\?|Kr")
BIRTH_DEATH_RE = re.compile(r"(?<![\d.])(\d{4})-(\d{2}|\d{4})(?![\d/-])")


def birth_death(dates: str | None) -> tuple[int, int] | None:
    """The heading's birth and death year, when both are given exactly."""
    if not dates or NOT_EXACT_RE.search(dates):
        return None
    if m := re.search(r"f\.(\d{4}),d\.(\d{4})", dates):
        a, b = int(m[1]), int(m[2])
    elif len(found := BIRTH_DEATH_RE.findall(dates)) == 1:
        a = int(found[0][0])
        b = full_end(a, found[0][1])
    else:
        return None
    return (a, b) if FIRST <= a < b <= LAST and b - a <= 110 else None
