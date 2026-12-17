"""Heading type, mentioned names and person keys, from the parsed card and its
NER entities (see pipeline/ner.py).

Heading type: the catalogue's own form "Surname, Forenames (dates) title" is
the strongest sign of a person. NER adds persons without that form ("Adolf
Fredrik", "Albertus Magnus", "Adam av Bremen") and catches places that happen
to contain a comma ("Almunge socken, Sthlms län."). Tested on 200 cards from
boxes 1-2, where the rule alone and NER alone disagreed on 14.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from pipeline.parse import fold

# Headings naming a manuscript or work by its kind: "Codex Borghese",
# "Missale Lincopense", "Nordenskiöld, Codex". NER takes "Codex Borghese" for a
# person ("Carl Borghese"), so these words decide the type before NER does.
WORK_WORDS = ("codex|kodex|missale|breviarium|antiphonarium|psalterium|graduale|evangeliarium|liber|"
              "chronica|chronicon|annales|historia|bönbok|bibel|bibeln|lagbok|vita")
WORK_RE = re.compile(rf"^[\[\"'\s]*(?:{WORK_WORDS})\b|^[^,]*,\s*(?:{WORK_WORDS})\b|^\S*-[ck]odex\b", re.I)

# Words that end up glued to a name at a line or field boundary.
TRAILING = re.compile(r"\s+(?:Se|Jfr|i|och|o\.)$")
# The capitalised first word of a title after its author: "Herodotos Grekiska
# historia", "Afzelius Svenska folkvisor", "Ulphilae Götska". An -isk adjective
# needs three letters before the ending, so the surname "Friske" stays.
TRAILING_ADJ = re.compile(r"\s+(?:\w{3,}isk[ae]|(?:S[vw]en|Romer|Göt|Ty|Fran|Engel|Dan|Nor|Isländ|Fin|Ry|Pol|Span"
                          r"|Holländ|Flamländ|Unger)sk[ae])$")
# and before it: "Hos Hedvig Sofia"
LEADING = re.compile(r"^(?:Hos|Till|Från|Av|Af|Med|Enl|Jfr|Se)\s+")
# Capitalised catalogue words NER takes for names.
NOT_NAMES = {"Fol", "Orig", "Rit", "Anhålla", "Resepass", "Avskrift", "Konc", "Dupl", "Saml", "Vol", "Brev",
             "Anhållan", "Anno", "Comedie", "Qwart", "Guds", "Heraldik", "Mad", "Jesu Christi", "Kristoffers",
             "Christophers", "Folio", "Nov", "Skrivelse"}
# A collection or a law named after a person: "Palmskölds Saml", "Christophers Landslag"
NOT_NAME_RE = re.compile(r"\b(?:Saml|Landslag)\b", re.I)
# A name used as a shelfmark ("Rålamb. saml. Fol. 134", "Rålamb.s. Fol. nr 170",
# "Rålamb. 4:o N:o 108") or naming a law ("Magnus Erikssons landslag").
NOT_PERSON_AFTER = re.compile(r"\.?\s?(?:s(?:aml)?\.|(?:Fol|4:[o0]|8:[o0]|12:[o0])\b)|\s(?:lands|stads)?lag\b", re.I)
# Name particles. The catalogue puts von, af and av after the forenames ("Fersen,
# Axel von"); the others belong to the surname ("De la Gardie", "du Rietz").
PARTICLES = {"von", "af", "av", "de", "la", "le", "du", "van", "der", "den", "zu", "di", "da"}
AFTER_FORENAMES = {"von", "af", "av"}
# Titles that end the forenames in a heading: "Kristina, Drottning"
TITLES = {"Drottning", "Konung", "Kung", "Prins", "Prinsessa", "Hertig", "Hertiginna", "Kronprins", "Greve",
          "Grefve", "Grevinna", "Friherre", "Biskop", "Ärkebiskop", "Påve", "Kejsare", "Kejsarinna"}
ROMAN = re.compile(r"[IVXL]+")


def body_text(p: dict) -> str:
    """The text NER sees besides the heading: description and "Se:" references.
    Entity offsets in data/ner refer to this string."""
    return "\n".join(filter(None, [p["description"], *[f"Se: {s}" for s in p["see"]]]))


def heading_kind(rec: dict, head: list | None) -> str:
    """'person', 'place', 'org', 'work' (a title: "Codex Aureus", "Iliaden") or 'other'."""
    if WORK_RE.search(rec.get("heading") or ""):
        return "work"
    labels = [e[0] for e in head or []]
    catalogue_form = bool(rec.get("forenames") or rec.get("dates"))
    if catalogue_form and ("PER" in labels or not labels):
        return "person"
    if labels:
        first = labels[0]
        if first == "PER":
            return "person"
        if first == "LOC":
            return "place"
        if first == "ORG":
            return "org"
        if first == "WRK":
            return "work"
    return "person" if catalogue_form else "other"


def clean_name(word: str) -> str | None:
    """A usable person name from an NER span, or None for fragments."""
    if "##" in word:
        return None  # a piece of a word the tokenizer split
    word = TRAILING.sub("", " ".join(word.split())).strip(" ,.;:")
    word = TRAILING_ADJ.sub("", word)
    letters = re.sub(r"[^\w]", "", word)
    if len(letters) < 3 or not word[:1].isupper():
        return None  # initials and fragments: "J", "Ne"
    return word


def is_forenames(words: str, forenames: set[str]) -> bool:
    """Whether every word is a known forename, an initial or a particle."""
    ws = re.findall(r"\w+", words)
    return bool(ws) and all(w in forenames or len(w) <= 2 or w in PARTICLES for w in ws)


def merge_inverted(text: str, ents: list, forenames: set[str] = frozenset()) -> list:
    """Join "Ahnlund" + "Nils" back into "Ahnlund, Nils" when the text has the
    catalogue's inverted form, which NER returns as two persons. A list of
    names ("Olof Lindström, Anders Åkelund") stays apart: the part after the
    comma has to be forenames."""
    out: list = []
    for e in ents:
        if (out and e[0] == "PER" and out[-1][0] == "PER" and len(e) == 5
                and re.fullmatch(r",\s*", text[out[-1][4]:e[3]])
                and is_forenames(e[1], forenames)):
            prev = out.pop()
            e = ["PER", text[prev[3]:e[4]], min(prev[2], e[2]), prev[3], e[4]]
        out.append(e)
    return out


def mentioned_names(rec: dict, body: list | None, forenames: set[str] = frozenset()) -> list[str]:
    """Person names mentioned in the description and references, without the
    card's own heading person, in order of appearance. A lone word that the
    catalogue uses as a forename ("Carl", "Nils") is dropped: it is a piece of
    a name NER split, not a name of its own."""
    own = {w.lower() for w in re.findall(r"\w+", rec.get("heading") or "")}
    own |= {w + "s" for w in own}  # genitive: "Karl Asplunds papper"
    text = body_text(rec)
    names: list[str] = []
    for label, word, score, *span in merge_inverted(text, body or [], forenames):
        if label != "PER" or score < 0.8:
            continue
        if span and NOT_PERSON_AFTER.match(text, span[1]):
            continue
        # "fru Robert" -> "Robert": drop leading lower-case titles
        word = LEADING.sub("", re.sub(r"^(?:[a-zåäö]+\s+)+", "", word))
        # a work NER took for a person: "Missale Lincopense" goes, and
        # "Einhard, Vita Caroli Magni" keeps its author
        if WORK_RE.search(word):
            word = word.split(",")[0] if "," in word and not WORK_RE.match(word.split(",")[0]) else ""
        name = clean_name(word)
        if (not name or name in NOT_NAMES or NOT_NAME_RE.search(name)
                or (" " not in name and "," not in name and name in forenames)):
            continue
        if {w.lower() for w in re.findall(r"\w+", name)} <= own:
            continue  # the heading person again ("Karl Asplunds papper")
        if name not in names:
            names.append(name)
    return names


# ---------- person keys (the Person facet) ----------
#
# One person is written in many ways: "Hagen, Ellen" and "Ellen Hagen", "Ahnlund,
# N", "Erik Lindegrens", "Carl XII" and "Karl XII". person_key turns a name into
# the catalogue's form "Surname, Forenames" and, where it can, into the heading
# of the person's own card, so the facet counts each person once.


def spelling(s: str) -> str:
    """Matching key that folds old spellings and spacing: Carl/Karl,
    Gustav/Gustaph/Gustaf, Wasa/Vasa, Ulrica/Ulrika, De la Gardie/DelaGardie."""
    s = fold(s).replace("ph", "f").replace("ch", "k").replace("c", "k").replace("q", "k").replace("w", "v").replace("f", "v")
    return "".join(re.findall(r"\w+", s))


def name_words(s: str) -> str:
    """The capitalised words (and particles) at the start of a heading field, up
    to a comma, a bracket or a lower-case word: "Ellen Helga Lovisa, f.
    Wadström" -> "Ellen Helga Lovisa", "Ulrika Eleonora d.y." -> "Ulrika
    Eleonora". "" when a word ends in ":s", a genitive heading ("Gustaf III:s
    hof")."""
    out: list[str] = []
    for w in re.split(r"[,(\[]", s)[0].split():
        if ":" in w:
            return ""
        if w.rstrip(".") in TITLES:
            break
        if re.fullmatch(r"[A-ZÅÄÖÉÜ][\w'-]*\.?", w) or (w in PARTICLES and out):
            out.append(w)
        else:
            break
    while out and out[-1] in PARTICLES - AFTER_FORENAMES:
        out.pop()  # "De la" without "Gardie"
    return " ".join(out)


def heading_name(surname: str | None, forenames: str | None) -> tuple[str, str]:
    """Surname and forenames of a person heading, cleaned for matching. A
    heading the OCR read with a full stop for the comma ("Strindberg. August")
    is split there."""
    surname = surname or ""
    if not forenames and (m := re.fullmatch(r"(\w{3,})\.\s+([A-ZÅÄÖ].*)", surname)):
        surname, forenames = m.groups()
    sur = " ".join(w.capitalize() if w.isupper() and len(w) > 3 and not ROMAN.fullmatch(w) else w for w in name_words(surname).split())
    return sur.rstrip("."), name_words(forenames or "")


def is_initial(w: str) -> bool:
    return len(w.rstrip(".")) <= 1 or (w.isupper() and len(w) <= 3)  # "N", "N.", "CGV"


def fore_keys(fore: str) -> tuple[set[str], set[str]]:
    """Spelling keys of the full forenames, and of the initials and
    abbreviations ("C. M.", "Aug."), ignoring particles."""
    words = [w for w in fore.split() if w not in PARTICLES]
    full = {spelling(w) for w in words if not is_initial(w) and not w.endswith(".")}
    short = {spelling(c) for w in words if is_initial(w) for c in w if c.isalpha()}
    short |= {spelling(w) for w in words if w.endswith(".") and not is_initial(w)}
    return full, short


class Persons:
    """The person headings of the catalogue, which names are matched against.

    Headings for one surname are taken for one person when their forenames
    are the same ("Carl Michael", "Carl Mikael"), or a subset of another's
    ("Strindberg, August" and "Strindberg, Johan August") when that is the
    only wider form on two or more cards. A heading on a single card goes with
    its most frequent narrower form: "Strindberg, August Kopiebok", a title
    the parser took for forenames, is "Strindberg, August". The group is named
    by its most frequent heading."""

    def __init__(self) -> None:
        self.labels: dict[str, Counter] = defaultdict(Counter)  # spelling(surname) -> "Surname, Forenames"
        self._groups: dict[str, dict[str, str]] | None = None

    def add(self, surname: str | None, forenames: str | None) -> None:
        sur, fore = heading_name(surname, forenames)
        if not sur:
            return
        full, _ = fore_keys(fore)
        if fore and not full:
            return  # initials only: "Carlander, C. M"
        self.labels[spelling(sur)][f"{sur}, {fore}" if fore else sur] += 1
        self._groups = None

    def __contains__(self, surname: str) -> bool:
        return spelling(surname) in self.labels

    def groups(self, sur: str) -> dict[str, str]:
        """Label -> the label naming its group, for one surname key."""
        if self._groups is None:
            self._groups = {}
        if sur not in self._groups:
            labels = self.labels.get(sur, Counter())
            words = {lab: fore_keys(lab.partition(",")[2])[0] for lab in labels}
            parent = {lab: lab for lab in labels}

            def root(x: str) -> str:
                while parent[x] != x:
                    x = parent[x]
                return x

            by_set: dict[frozenset, str] = {}
            for lab, ws in words.items():  # the same forenames, and every label without any
                key = frozenset(ws)
                if key in by_set:
                    parent[root(lab)] = root(by_set[key])
                else:
                    by_set[key] = lab
            for lab, ws in words.items():
                if not ws:
                    continue
                narrower = [m for m, mw in words.items() if mw and mw < ws and labels[m] >= 2]
                if labels[lab] == 1 and narrower:
                    target = max(narrower, key=lambda m: labels[m])
                else:
                    wider = [m for m, mw in words.items() if ws < mw and labels[m] >= 2]
                    widest = [m for m in wider if not any(words[m] < words[o] for o in wider)]
                    if len(widest) != 1:
                        continue
                    target = widest[0]
                if root(lab) != root(target):
                    parent[root(lab)] = root(target)
            members: dict[str, list[str]] = defaultdict(list)
            for lab in labels:
                members[root(lab)].append(lab)
            self._groups[sur] = {lab: max(ms, key=lambda m: (labels[m], m)) for ms in members.values() for lab in ms}
        return self._groups[sur]

    def resolve(self, sur: str, fore: str) -> str | None:
        """The heading of the one person a surname and forenames can be, or None."""
        groups = self.groups(spelling(sur))
        if not groups:
            return None
        full, initials = fore_keys(fore)
        if not full and not initials:
            named = Counter()
            for lab, g in groups.items():
                if "," in lab:
                    named[g] += self.labels[spelling(sur)][lab]
            if not named:
                cands = set(groups.values())
            else:
                # a surname alone is the person with nine in ten of its cards:
                # "Strindberg" is August
                (top, n), = named.most_common(1)
                cands = {top} if n >= 10 and n >= 0.9 * sum(named.values()) else set(named)
        else:
            cands = set()
            for lab, g in groups.items():
                lf, _ = fore_keys(lab.partition(",")[2])
                if lf and full <= lf and all(any(w.startswith(i) for w in lf) for i in initials):
                    cands.add(g)
        return next(iter(cands)) if len(cands) == 1 else None


def split_name(name: str) -> tuple[str, str]:
    """Surname and forenames of a name in either order: "Ahnlund, Nils",
    "Axel von Fersen" -> ("Fersen", "Axel von"), "Charlotta De Geer" -> ("De
    Geer", "Charlotta")."""
    if "," in name:
        sur, fore = name.split(",", 1)
        fore = re.split(rf"\b(?:{'|'.join(TITLES)})\b", fore)[0]  # "Kristina, Drottning"
        return sur.strip(), fore.strip(" ,")
    words = name.split()
    for i, w in enumerate(words[1:], 1):
        if w in AFTER_FORENAMES:
            return " ".join(words[i + 1:]) or w, " ".join(words[:i + 1])
        if w.lower() in PARTICLES:
            return " ".join(words[i:]), " ".join(words[:i])
    return words[-1], " ".join(words[:-1])


def person_key(name: str, persons: Persons) -> str:
    """The facet value for a person name: the heading of the person's own card
    when only one matches, otherwise the name in the form "Surname,
    Forenames" with a genitive -s dropped where the catalogue knows the name
    without it."""
    name = re.sub(r"\s*:\s*s$", "", name.strip())
    name = " ".join(w.capitalize() if w.isupper() and len(w) > 3 and not ROMAN.fullmatch(w) else w for w in name.split())  # "STRINDBERG"
    bare = name[:-1] if name.endswith("s") else None
    # a name the catalogue has as a heading of its own: "Karl XII", "Ulrika Eleonora"
    for n in filter(None, [name, bare]):
        if n in persons and (hit := persons.resolve(n, "")):
            return hit
    words = name.split()
    if " " not in name or any(ROMAN.fullmatch(w) for w in words) and "," not in name:
        # one word, or a ruler not found above: "Gustaf V"; "Strindbergs" -> "Strindberg"
        return bare if bare and bare in persons and name not in persons else name
    sur, fore = split_name(name)
    for s in filter(None, [sur, sur[:-1] if sur.endswith("s") else None]):
        if s in persons:
            return persons.resolve(s, fore) or (f"{s}, {fore}" if fore else s)
    return f"{sur}, {fore}" if fore else sur


def card_persons(rec: dict, mentions: list[str], persons: Persons) -> list[str]:
    """Person facet values of a card: the heading person, the heading's other
    persons ("& Acke, Eva"), then the mentioned ones."""
    out: list[str] = []
    if rec.get("kind") == "person":
        sur, fore = heading_name(rec.get("surname"), rec.get("forenames"))
        if sur:
            out.append(person_key(f"{sur}, {fore}" if fore else sur, persons))
        for n in rec.get("others") or []:
            if (k := person_key(n, persons)) not in out:
                out.append(k)
    for n in mentions:
        k = person_key(n, persons)
        if k not in out:
            out.append(k)
    return out
