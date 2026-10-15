"""Heading type and mentioned names, from the parsed card and its NER entities
(see pipeline/ner.py).

Heading type: the catalogue's own form "Surname, Forenames (dates) title" is
the strongest sign of a person. NER adds persons without that form ("Adolf
Fredrik", "Albertus Magnus", "Adam av Bremen") and catches places that happen
to contain a comma ("Almunge socken, Sthlms län."). Tested on 200 cards from
boxes 1-2, where the rule alone and NER alone disagreed on 14.
"""

from __future__ import annotations

import re

# Headings naming a manuscript or work by its kind: "Codex Borghese",
# "Missale Lincopense", "Nordenskiöld, Codex". NER takes "Codex Borghese" for a
# person ("Carl Borghese"), so these words decide the type before NER does.
WORK_WORDS = ("codex|kodex|missale|breviarium|antiphonarium|psalterium|graduale|evangeliarium|liber|"
              "chronica|chronicon|annales|historia|bönbok|bibel|bibeln|lagbok|vita")
WORK_RE = re.compile(rf"^[\[\"'\s]*(?:{WORK_WORDS})\b|^[^,]*,\s*(?:{WORK_WORDS})\b|^\S*-[ck]odex\b", re.I)

# Words that end up glued to a name at a line or field boundary.
TRAILING = re.compile(r"\s+(?:Se|Jfr|i|och|o\.)$")
# Capitalised catalogue words NER takes for names.
NOT_NAMES = {"Fol", "Orig", "Rit", "Anhålla", "Resepass", "Avskrift", "Konc", "Dupl", "Saml", "Vol", "Brev",
             "Anhållan", "Anno", "Comedie", "Qwart"}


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
    letters = re.sub(r"[^\w]", "", word)
    if len(letters) < 3 or not word[:1].isupper():
        return None  # initials and fragments: "J", "Ne"
    return word


def merge_inverted(text: str, ents: list) -> list:
    """Join "Ahnlund" + "Nils" back into "Ahnlund, Nils" when the text has the
    catalogue's inverted form, which NER returns as two persons."""
    out: list = []
    for e in ents:
        if (out and e[0] == "PER" and out[-1][0] == "PER" and len(e) == 5
                and re.fullmatch(r",\s*", text[out[-1][4]:e[3]])):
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
    names: list[str] = []
    for label, word, score, *_ in merge_inverted(body_text(rec), body or []):
        if label != "PER" or score < 0.8:
            continue
        # "fru Robert" -> "Robert": drop leading lower-case titles
        word = re.sub(r"^(?:[a-zåäö]+\s+)+", "", word)
        # a work NER took for a person: "Missale Lincopense" goes, and
        # "Einhard, Vita Caroli Magni" keeps its author
        if WORK_RE.search(word):
            word = word.split(",")[0] if "," in word and not WORK_RE.match(word.split(",")[0]) else ""
        name = clean_name(word)
        if not name or name in NOT_NAMES or (" " not in name and "," not in name and name in forenames):
            continue
        if {w.lower() for w in re.findall(r"\w+", name)} <= own:
            continue  # the heading person again ("Karl Asplunds papper")
        if name not in names:
            names.append(name)
    return names
