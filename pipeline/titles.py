"""Titles and occupations of the heading person, for the Titel/yrke filter.

The catalogue writes them after the name, and after the life dates when the
card has them: "Abell, Johan (1650-1710), överste", "Adlerfelt, Per, riksråd",
"[Achlek, Carl, dräng]". parse.py keeps the part after the dates as "role";
without dates the titles are the lower-case parts of the forenames.

Each title is written in one form, so the filter has one value for it:

- several titles are split: "generalmajor, landshövding", "skald o. professor"
- what follows a preposition goes: "professor i medicin i Åbo" is "professor"
- nationality goes: "ty. förf", "svensk konung"
- abbreviations are written out: "förf" "författare", "prof" "professor"
- old spellings and hyphens are modernised: "öfverste", "general-major"

Female forms stay their own values: "förf:a" is "författarinna".
"""

from __future__ import annotations

import re
from collections import Counter

# Abbreviations, as the catalogue writes them (lower case, without the final dot).
ABBREVIATIONS = {
    "förf": "författare", "förf:a": "författarinna", "förf: a": "författarinna", "författ": "författare",
    "prof": "professor", "teol.prof": "professor", "teol. prof": "professor",
    "pres": "president", "vice pres": "vice president", "v. pres": "vice president",
    "kanslipres": "kanslipresident", "red": "redaktör", "chefred": "chefredaktör",
    "skriftst": "skriftställare", "stud": "student", "doc": "docent", "övers": "översättare",
    "skådesp": "skådespelare", "skådesp:a": "skådespelerska", "operasång:a": "operasångerska",
    "konstn": "konstnär", "konsthist": "konsthistoriker", "litt.historiker": "litteraturhistoriker",
    "litt.-hist": "litteraturhistoriker", "litt. hist": "litteraturhistoriker",
    "litt.hist": "litteraturhistoriker", "litteraturhist": "litteraturhistoriker",
    "fil.dr": "filosofie doktor", "fil. dr": "filosofie doktor", "fil. d:r": "filosofie doktor",
    "teol.dr": "teologie doktor", "teol. dr": "teologie doktor",
    "med.dr": "medicine doktor", "med. dr": "medicine doktor", "jur.dr": "juris doktor",
    "fil.lic": "filosofie licentiat", "fil. lic": "filosofie licentiat",
    "fil.mag": "filosofie magister", "fil. mag": "filosofie magister",
    "fil.kand": "filosofie kandidat", "fil. kand": "filosofie kandidat",
    "frih": "friherre", "kyrkoh": "kyrkoherde", "löjtn": "löjtnant", "generallöjtn": "generallöjtnant",
    "landshövd": "landshövding", "bibl:ie": "bibliotekarie", "bibl:e": "bibliotekarie",
    "riksbibl:ie": "riksbibliotekarie", "riksbibli:ie": "riksbibliotekarie", "riksbibl": "riksbibliotekarie",
    "bibl.-amanuens": "biblioteksamanuens", "ordf": "ordförande", "riksd.-man": "riksdagsman",
    "lärov.-adj": "läroverksadjunkt", "publ": "publicist", "kungl. sekr": "sekreterare",
    "ex. sekr": "expeditionssekreterare", "expeditionsekr": "expeditionssekreterare",
    "expeditionsekreterare": "expeditionssekreterare", "generaldir": "generaldirektör",
    "general amiral": "generalamiral", "vice amiral": "viceamiral", "kommerserad": "kommerseråd",
    "kanslråd": "kansliråd", "överståhållare": "överståthållare", "generellöljtnant": "generallöjtnant",
    "bibl.man": "biblioteksman", "m.dr": "medicine doktor", "med.doktor": "medicine doktor",
    "med.kand": "medicine kandidat", "univ.lär": "universitetslärare", "tonsätt": "tonsättare",
    "exp. sekr": "expeditionssekreterare", "exp.sekr": "expeditionssekreterare", "prot.sekr": "protokollsekreterare",
    "överbibl:ie": "överbibliotekarie", "utrikesminist": "utrikesminister", "porf": "professor",
    "verkst. dir": "verkställande direktör", "just.-statsminister": "justitiestatsminister",
    "feol. prof": "professor", "journ": "journalist", "skåd": "skådespelare",
    "landsh": "landshövding",
}
# Word endings that are abbreviated the same way everywhere: "statssekr", "överdir".
ENDINGS = [(re.compile(r"sekr$"), "sekreterare"), (re.compile(r"dir$"), "direktör"),
           (re.compile(r"(?<=\w)pres$"), "president")]
# Old spellings and the OCR's usual misreadings.
SPELLINGS = [(re.compile(p), r) for p, r in [
    (r"öfver", "över"), (r"höfd", "hövd"), (r"grefve", "greve"), (r"^generel", "general"),
    (r"^tit\.\s*", "titulär "),  # "tit. landshövding"
    (r"(?<=\w)-(?=\w)", ""),  # "general-major", "hov-predikant", "kommerse-råd"
    (r"\s+", " "),
]]

# Nationality before the title: "ty. förf", "fra. förf", "no författare",
# "fr.-sv. målare", "vä.ty. politiker", "svensk konung", "chilensk förf". The
# abbreviations as the catalogue writes them, alone or joined by a dot or a
# hyphen; and any adjective in -sk ("chilensl" is the OCR's "chilensk").
NATIONS = ("sv|svensk|ty|tysk|fr|fra|fransk|eng|engelsk|ry|rysk|no|norsk|da|dansk|fi|finsk|finl|finh|finländsk"
           "|it|ital|sp|spa|span|am|amer|amerik|irl|po|pol|port|österr|öster|ö|holl|hol|isl|ung|gr|nederl|belg"
           "|schw|schweiz|est|lett|tj|tjeck|slov|preuss|vä|öst|rom|ind|usa|jap|kin|mex|bras|arg|chil|kan|austr"
           "|skot|skotsk")
NATION = rf"(?:{NATIONS})(?::s)?"
NATION_RE = re.compile(rf"^(?:{NATION}(?:\.?-?\s?{NATION})*(?:\.\s*|-\s*|\s+)"
                       rf"|[^\W\d_]{{3,}}(?:sk|skt|ska|sl)\s+)(?=[^\W\d_])")
# Alone, only adjectives count: "svenska", "polska", "estetisk"; not the female
# forms in -erska and -orska ("sångerska", "majorska").
NATION_ONLY = re.compile(rf"^(?:{NATION}(?:\.?-?\s?{NATION})*|[^\W\d_]{{2,}}[nilt]ska?)$")

# Words that start a new title: "skald o. professor", "hov- och stadsarkitekt".
AND_RE = re.compile(r"\s(?:o\.|och|&|samt|u\.|el\.|eller)\s")
# A preposition ends a title: "professor i medicin", "kyrkoherde vid Klara".
PREP_RE = re.compile(r"\s(?:i|vid|på|av|af|till|för|hos|under|efter|från|in|of|de|à|över|med|för|åt)\s")
# What is not a title: a birth name or spouse ("f. Gylencrona", "g. Oxenstierna"),
# "adlad Benzelstierna", "d.ä.", "m.fl.", a family, a subject after a
# professorship ("logik o. metafysik", "modern litt").
NOT_TITLE = re.compile(r"^(?:f|g|d|e|ef|född|gift|adl|adlad|ogift|se|jfr)(?:\.|\s|$)|^d\.\s?[äy]$|^m\.\s?fl$"
                       r"|^släkt|ik$|^(?:modern )?litt$|^litteratur$|^historia$|^teologi$|^filosofi$|^medicin$")
LETTERS = re.compile(r"^[^\W\d_][^\W\d_ .:'-]*(?:[ .:'-]+[^\W\d_][^\W\d_ .:'-]*)*$")


PARTICLES = {"von", "af", "av", "de", "la", "le", "du", "van", "der", "den", "zu", "di", "da"}


def title_text(p: dict) -> str | None:
    """The titles as the heading writes them: after the life dates, or else
    the lower-case parts of the forenames ("Per, riksråd")."""
    if p.get("dates"):
        return p.get("role")
    parts = [x.strip(" []") for x in (p.get("forenames") or "").split(",")]
    # the first part is the forenames, unless it is lower case: "Kristina, sv.
    # drottning"; not a name particle ("af Wetterstedt")
    tail = [x for i, x in enumerate(parts)
            if x[:1].islower() and (i or x.split()[0] not in PARTICLES)]
    return ", ".join(tail) or None


def normalize(title: str) -> str | None:
    """One title in its single form, or None when it is not a title."""
    t = title.strip(" .,:;[]()\"'").lower()
    t = NATION_RE.sub("", t).strip(" .")
    if not t or NATION_ONLY.match(t):
        return None
    if t in ABBREVIATIONS:
        return ABBREVIATIONS[t]
    for pat, rep in SPELLINGS:
        t = pat.sub(rep, t)
    t = ABBREVIATIONS.get(t, t)
    for pat, rep in ENDINGS:
        t = pat.sub(rep, t)
    # one to three words of letters; names, dates and sentences are not titles
    if NOT_TITLE.search(t) or not LETTERS.match(t) or len(t.split()) > 3 or len(t) < 3 or t.endswith("-"):
        return None
    return t


def split_titles(text: str) -> list[str]:
    """The titles in a heading's title text, each in its single form."""
    # a second person ("& Lyth, Ragnar", "och Barbier, Pierre") is not this one's title
    # ("och" a name, a comma and a forename: not "pres. i Åbo o. Svea hovrätt")
    text = re.split(r"&|\b(?:och|o\.)\s+(?=[A-ZÅÄÖ][^\W\d_]*(?: [^\W\d_]+)?,\s*[A-ZÅÄÖ])", text)[0]
    text = text.replace("[", "").replace("]", "")
    # a word broken at the line end: "lands- hövding", but not "hov- och"
    text = re.sub(r"([^\W\d_])- +(?!(?:och|o\.|eller|samt)\s)([a-zåäö])", r"\1\2", text)
    out: list[str] = []
    # commas, and the dot after a long abbreviation: "generallöjtn. landshövding"
    # (but not "fil. dr", "kungl. sekr")
    for part in re.split(r"[,;]|(?<=[^\W\d_]{7})\.\s+(?=[a-zåäö])", text):
        part = PREP_RE.split(f" {part.strip()} ")[0]
        # a capital after the first word starts the description: "generalmajor
        # Resepass för livdrabanten …", "Professor Dagbok över min resa"
        part = re.split(r"\s(?=[A-ZÅÄÖ])", part.strip(), maxsplit=1)[0] if part.strip() else part
        for t in AND_RE.split(f" {part.strip()} "):
            if (n := normalize(t)) and n not in out:
                out.append(n)
    return out


def card_titles(p: dict, kind: str | None) -> list[str]:
    """The heading person's titles, for person headings only."""
    if kind != "person" or p.get("guide"):
        return []
    text = title_text(p)
    return split_titles(text) if text else []


# Titles one letter from a commoner one that are words of their own.
NOT_VARIANTS = {"resident", "biblioteksaman", "stadssekreterare"}


def merge_variants(counts: Counter, min_len: int = 7) -> dict[str, str]:
    """Rare forms one letter from a much commoner title, from the OCR
    ("generallöjtnamt", "kyrkoberde"): a map from each to the common form. The
    first letter must agree: "resident" is not "president"."""
    common = [t for t, n in counts.most_common() if n >= 5]
    out = {}
    for t, n in counts.items():
        if len(t) < min_len or n >= 5 or t in NOT_VARIANTS:
            continue
        for c in common:
            if (counts[c] >= 10 * n and abs(len(c) - len(t)) <= 1 and t[0] == c[0]
                    and one_edit(t, c) and not female_pair(t, c)):
                out[t] = c
                break
    return out


def female_pair(a: str, b: str) -> bool:
    """"lärarinna"/"lärare" and the like: kept apart, as the catalogue does."""
    return a.endswith(("inna", "ska", "essa")) != b.endswith(("inna", "ska", "essa"))


def one_edit(a: str, b: str) -> bool:
    """Whether a and b differ by one letter added, dropped or changed."""
    if a == b:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    if len(a) > len(b):
        a, b = b, a
    i = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), len(a))
    return a[i:] == b[i + 1:]
