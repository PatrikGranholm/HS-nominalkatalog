"""Turn OCR text of a card into a structured, best-effort record.

Typical card:

    A b e l l , Johannes [Johan Abel von Minden],
                "tilförordnadh Ryttemestarr ..."
    Kvitto över pengar mottagna vid 1605 års uppbörd ...
        i: Autografsaml.

The heading (first block) names the person, with the surname typed
letter-spaced and often followed by life dates and a role. Further blocks
describe the manuscript; "i: ..." gives the volume/collection (shelfmark)
it is found in, "Se: ..." is a cross-reference. A leading "+" or a "⌊"
corner mark (OCR'd as "L") precede some headings.

LightOnOCR in grounding mode emits one block per paragraph:

    ![text](55,109,673,227) L A a k j a e r, Jeppe (1866–1930) da. förf.

with coordinates normalised to 0–1000 of the image.
"""

from __future__ import annotations

import re
import unicodedata

# Labels may end in "+" ("text+", "list+"), apparently a block continuing another.
BLOCK_RE = re.compile(r"^!\[(\w+)\+?\]\((\d+),(\d+),(\d+),(\d+)\)\s*(.*)$")
# A block start the model put on the same line as the previous block's text.
INLINE_BLOCK_RE = re.compile(r"[ \t]*(?=!\[\w+\+?\]\(\d+,\d+,\d+,\d+\))")
# Image blocks with a shelfmark come with a description: 'stamp "15-16"'.
DESCRIBED_RE = re.compile(r'^(?:stamp|handwritten|printed|typed)\s+"?(.*?)"?$', re.I)
# Markup LightOnOCR may emit (markdown headings, emphasis, html tags).
# Leading "* " / "- " are kept: typed asterisks occur in shelfmarks ("* D.183.").
MD_RE = re.compile(r"^\s*#{1,6}\s+|\*\*|__|</?[a-z][^>]*>", re.M)
# "A b e l l" / "A a k j ae r": runs of 1–2 letter tokens separated by single spaces.
SPACED_RE = re.compile(r"(?<![\w])((?:[^\W\d_]{1,2} ){2,}[^\W\d_]{1,2})(?![\w])")
DATES_RE = re.compile(r"\(\s*([^()]*?\d{3,4}[^()]*?)\s*\)")
SHELF_RE = re.compile(r"(?:^|(?<=\s))i\s*[:;]\s*(\S.*?)\s*$", re.M)
# and at the start of a line also "I: A. 148, bl. 0.", unless I is the first of
# numbered volumes, "I: för åren 1583-1771; / II: 1772-1784;" (elsewhere a
# capital I before a colon can be a numeral too: "Vol. I: Brev")
SHELF_CAP_RE = re.compile(r"(?:(?:^|(?<=\s))i|^I)\s*[:;]\s*(\S.*?)\s*$", re.M)
NUMBERED_RE = re.compile(r"^II\s*[:;]", re.M)
# An Icelandic manuscript anywhere in the text: "C.1= Isl.perg. fol.10", "Cod. Isl.
# Papp. 4:o., Nr 53", "Isl. perg. nr 33 4:o". Not where the catalogue is pointed
# to, "före signum Isl. Perg. fol. 1", nor in a list of former shelfmarks and
# their Isl. ones, "C.1= Isl.perg. fol.10" (07-0002).
_ISL_FORMAT = r"(?:fol|4:[o0]|8:[o0]|12:[o0])\.?"
_ISL_NR = r"(?:nr|n:o)?\.?\s?"
ISL_TEXT_RE = re.compile(r"(?<!signum )(?<!=)(?<!= )(?<![\w.])(?:cod\.?\s?)?isl\.?\s?-?\s?(?:perg|papp)\.?[\s,.-]*"
                         rf"(?:{_ISL_FORMAT}[\s,.-]*{_ISL_NR}\d{{1,4}}|{_ISL_NR}\d{{1,4}}\s?,?\s?{_ISL_FORMAT})(?!\d)", re.I)
SEE_RE = re.compile(r"(?:^|(?<=\s))Se(?: även| också)?\s*(?::\s*|\s+)(\S.*?)\s*$", re.M)
# A block that is nothing but a shelfmark, typed on its own line below the
# description instead of after "i:": "D 1020 c", "L 70:57", "F.l.9:2.", "A. 177.",
# "Y 108:1-4"
SHELF_ONLY_RE = re.compile(r"\*?\s*(?!U\.\s?å\b)[A-ZÅÄÖ](?:\.\s?[a-zåäö]|[A-Za-zåäö]{0,2})\.?\s?\d+(?:\s?[a-z])?(?:[:.,]\s?\d+[a-z]?(?:\s?[-–]\s?\d+[a-z]?)?)*(?:\s?[a-z])?\.?")
# A collection and its shelfmark after "i:": "Arvid Berghmans heraldiska samling. Y 105"
NAMED_SHELF_RE = re.compile(r"(.*\bsaml(?:ing(?:en)?)?)\.\s(" + SHELF_ONLY_RE.pattern + ")")
# The same after "i" without its colon, on a line of its own: "i L 107:23:4",
# "i A. 75 a."
I_SHELF_RE = re.compile(r"i\s+(" + SHELF_ONLY_RE.pattern + ")")
# A shelfmark at the end of a block, after the work it belongs to: "... riksd.
# 1812. D.1059:3", "... Ep. L. 18: 1-8.", "= Engestr. C.XII.1.6." Not formats
# or dates ("1 Vol. 4:o", "Jan. 1758", "U.å." for no year) or a year after
# initials ("P.E. 1823"), or a book in another archive ("Ant.-ark., bok E. 52").
# The item in the volume may follow: "Engestr. B.III.2.19.(nr 13)", "(N:o 5)".
_NUM = r"\d+[a-z]?(?:\s?[:.,]\s?\d+[a-z]?(?:\s?[-–]\s?\d+)?)*(?:\s?[a-z]\b)?"
END_SHELF_RE = re.compile(
    r"(?:^|[\s.(=])((?:"
    r"Engestr\s?\.\s?[A-Z]\.\s?[IVXL]+\.\s?" + _NUM +
    r"|(?:Ep\.\s?)?\*?\s?(?<![A-ZÅÄÖ]\.)(?<!\bbok )"
    r"(?!(?:Vol|Fol|Lit|Orig|Pag|Perg|Papp|Nr|No|Bl|Dat|Tr|Uppl|Jan|Febr?|Mar|Apr|Jun|Jul|Aug|Sept?|Okt|Oct|Nov|Dec)\b|U\.\s?å\b)"
    r"[A-ZÅÄÖ](?:\.\s?[a-zåäö]|[A-Za-zåäö]{0,2})\.\s?" + _NUM +
    r")(?:\.?\s?\((?:[Nn]r\.?|N:o)?\s?\d[^()]*\))?)\.?\s*$")
# "D. 1034, 1035" is two shelfmarks, D. 1034 and D. 1035. Only simple series
# (a few letters and a full stop), not "Engestr. B.VI.2,35", whose comma is
# part of one shelfmark.
SHELF_LIST_RE = re.compile(r"(\*?\s?[A-ZÅÄÖ][A-Za-zåäö]{0,2}\.\s?)(\d+\s?[a-z]?(?:\s?,\s?\d+\s?[a-z]?)+)")

# Rålamb's collection, by format and number, at the end of a line: "Rålamb. Fol.
# N:o 94.", "= Rålamb. 4:0., nr.50.", "Rål. 4:o 174", "Rålamb. 4:o N:o 59,65"
# (two volumes), "… 23,24,24a,105-125b" (a range stays one shelfmark).
_RAL_NO = r"\d{1,4}\s?[a-z]?(?:\s?[-–]\s?\d{1,4}\s?[a-z]?)?"
RAL_RE = re.compile(
    r"(?:^|(?<=[\s=.]))(R[åa]l(?:amb|ams)?\.?\s?(?:s(?:aml)?\.\s?)?(?:Fol|4:[o0]|8:[o0]|12:[o0])\.?,?\s?"
    r"(?:(?:N:o|[Nn]r)[.,]?\s?)?)(" + _RAL_NO + r"(?:\s?,\s?" + _RAL_NO + r")*)\.?\s*$", re.M)
# A reference with its shelfmark at the end, after "i:": "Utläggning och övers.
# av Den heliga skrift, s. 390-406. = A. 1", "Eichhorn, Konsthist. saml. 5. I. 15".
# The OCR's "l" for the number 1: "= A. l".
TRAILING_L_RE = re.compile(r"(?<=[A-ZÅÄÖ]\.\s)l\.?$|(?<=[A-ZÅÄÖ]\.)l\.?$")
I_PREFIX_RE = re.compile(r"(?:i\s*[:;]\s*)?[\s*×=]*")


def ral_shelfmarks(line: str) -> list[str]:
    """The Rålamb shelfmarks at the end of a line, one per number."""
    m = RAL_RE.search(line)
    if not m:
        return []
    return [m[1] + n.strip() for n in m[2].split(",")]


def shelfmarks_of_reference(s: str) -> list[str]:
    """The shelfmarks at the end of a reference, "… Lovisa Ulrika. D. 934, D. 934 a"
    giving both; the text as it is when it is a shelfmark itself ("i: Vt. 128")
    or has none at the end ("Autografsaml")."""
    t = TRAILING_L_RE.sub("1", " ".join(s.split()))
    found = []
    while (m := END_SHELF_RE.search(t)) and not I_PREFIX_RE.fullmatch(t[: m.start(1)]):
        found.insert(0, m.group(1).strip())
        t = t[: m.start(1)].rstrip(" =")
        if not t.endswith(","):
            break
        t = t[:-1]
    if not found and (m := NAMED_SHELF_RE.fullmatch(t)):
        return [m[1], m[2].rstrip(".,")]
    return found or [s]

# A volume number spaced out by the typewriter and read digit by digit: "L 1 1
# c:1-4" is L 11 c:1-4, "L 6 9 : 1 1 9" L 69:119 (the rest is joined too). Only
# when the series' number itself is spaced, and only runs of single digits: in
# "I 1 39" the 1 is the OCR's l (Il 39), and "Vp 11d:1992/93:8 2 vol" stays.
# Not Ep, whose "Ep. 0 6" has a misread initial.
SPACED_VOLUME_RE = re.compile(r"[A-ZÅÄÖ][a-zåäö]?\.?\s\d(?: \d)+(?![\d\w])")
SPACED_DIGITS_RE = re.compile(r"(?<![\d\w])\d(?: \d)+(?![\d\w])")


# The undotted form of SERIES_L_RE's l: "I 1 21 k" is I l 21 k (the I series
# go by the creator's surname, Ljungquist in I l). A lone 1 between the series
# letter and the volume number can only be the sub-series' l.
SERIES_L_UNDOTTED_RE = re.compile(r"^((?:i:\s*)?[FHIJ] )1(?= \d)")


def join_spaced_digits(s: str) -> str:
    """The shelfmark with the OCR's spacing and 1-for-l errors in its series and
    volume number undone."""
    s = SERIES_L_UNDOTTED_RE.sub(r"\1l", s)
    if s.startswith("Ep") or not SPACED_VOLUME_RE.match(s):
        return s
    return SPACED_DIGITS_RE.sub(lambda m: m[0].replace(" ", ""), s)


def split_shelf_list(s: str) -> list[str]:
    m = SHELF_LIST_RE.fullmatch(s)
    if not m:
        return [s]
    return [m[1] + n.strip() for n in m[2].split(",")]


GUIDE_RE = re.compile(r"^\s*(START|SLUT|STOP)\b", re.I)
# Corner mark (⌊ read as L/|/[) or "+" before a heading, followed by a spaced
# surname or a bracketed name.
# The mark is followed by the capitalised surname ("L A b e l l"); a name's own
# L is followed by lower case ("L i n d e r") and must stay.
MARKER_RE = re.compile(r"^\s*(?:([L⌊|+])\s+(?=[A-ZÅÄÖ]\s(?:[^\W\d_]{1,2} ){1,}|\[)|(\+)\s*(?=\[))")
# Grounding labels that describe non-text regions (e.g. the punch hole,
# which the model reports as "black circular stamp ...").
NON_TEXT = {"image", "footer_image", "figure", "picture", "chart", "photo", "logo", "stamp"}
# Boxes 43-52 have an upside-down "box  card" number stamp ("43 064") at the
# bottom, right of the punch hole. LightOnOCR reads it as its own block, often
# with upside-down digits taken for letters ("891 44", "LbO Lb").
STAMP_RE = re.compile(r"[\dLbOoSsZzlIEƐhq]{2,3} [\dLbOoSsZzlIEƐhq]{2,3}")
# With a position the test can be looser: in that corner, two or three short
# groups of any letters, digits or currency signs ("90€ 87", "• 250 εγ",
# "52 212 25") and no punctuation, which real text there has ("1958/41.").
STAMP_AT_RE = re.compile(r"[•·]?\s*[\w€£]{1,3}(?: [\w€£]{1,3}){1,2}")


def is_stamp(box: list[int] | None, text: str) -> bool:
    if box is None:
        return bool(STAMP_RE.fullmatch(text))
    return box[0] >= 600 and box[1] >= 750 and bool(STAMP_AT_RE.fullmatch(text))
DASHES = str.maketrans({"–": "-", "—": "-", "’": "'", "´": "'", "‘": "'"})


def split_blocks(raw: str) -> list[dict]:
    """Split OCR output into blocks; plain (non-grounding) text becomes
    paragraph blocks without boxes."""
    raw = unicodedata.normalize("NFC", raw).replace(" ", " ")
    raw = INLINE_BLOCK_RE.sub("\n\n", raw)
    blocks: list[dict] = []
    for chunk in re.split(r"\n\s*\n", raw.strip()):
        chunk = chunk.strip()
        if not chunk:
            continue
        m = BLOCK_RE.match(chunk.splitlines()[0])
        if m:
            label, x0, y0, x1, y1, first = m.groups()
            if label.lower() in NON_TEXT:
                continue
            rest = chunk.splitlines()[1:]
            text = "\n".join([first, *rest]).strip()
            if label == "header_image":
                text = DESCRIBED_RE.sub(r"\1", text)
            box = [int(x0), int(y0), int(x1), int(y1)]
            if is_stamp(box, clean(text)):
                continue
            blocks.append({"label": label, "box": box, "text": clean(text)})
        else:
            blocks.append({"label": "text", "box": None, "text": clean(chunk)})
    blocks = [b for b in blocks if b["text"]]
    if len(blocks) == 1 and blocks[0]["box"] is None and "\n" in blocks[0]["text"]:
        # Plain text without blank lines: fall back to one block per line.
        blocks = [{"label": "text", "box": None, "text": ln.strip()}
                  for ln in blocks[0]["text"].splitlines() if ln.strip()]
    # Without boxes the stamp can only be recognised as the last block.
    if blocks and blocks[-1]["box"] is None and is_stamp(None, blocks[-1]["text"]):
        blocks.pop()
    return blocks


# LightOnOCR writes raised or unusual characters as LaTeX maths: folio
# references "fol. $2^r$-$118^r$", the raised x before shelfmarks
# "$^{\\times}$D. 772.", or plain text wrapped in "$\\text{D. 570.}$".
SUPERSCRIPT = dict(zip("abcdefghijklmnoprstuvwxyz0123456789",
                       "ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ⁰¹²³⁴⁵⁶⁷⁸⁹"))
LATEX_SYMBOLS = {
    "quad": " ", "qquad": " ", "bullet": "•", "sim": "~", "prime": "′", "dagger": "†", "checkmark": "✓",
    "ell": "l", "leq": "≤", "in": "∈", "uparrow": "↑", "vee": "∨", "sum": "∑",
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "Delta": "Δ", "varepsilon": "ε", "eta": "η",
    "iota": "ι", "lambda": "λ", "nu": "ν", "pi": "π", "varphi": "φ", "chi": "χ",
}
FRACTIONS = {("1", "2"): "½", ("1", "4"): "¼", ("3", "4"): "¾", ("1", "3"): "⅓", ("2", "3"): "⅔"}
MATH_RE = re.compile(r"\$([^$\n]{1,300})\$")
WRAPPER_RE = re.compile(r"\\(?:text|textbf|textit|math[a-z]*|underline|overline|boxed|bar|dot|tilde|check|acute)"
                        r"\s*\{([^{}]*)\}")


def superscript(s: str) -> str:
    return "".join(SUPERSCRIPT[c] for c in s) if s and all(c in SUPERSCRIPT for c in s) else s


def latex_to_text(text: str) -> str:
    """Plain text for the LaTeX maths LightOnOCR sometimes emits."""
    if "$" not in text and "\\" not in text:
        return text

    def convert(m: re.Match) -> str:
        s = m.group(1)
        # Letter-spaced text typeset as maths with "\\ " between words:
        # "$\\mathcal{A} n s \\ s a g a \\ b o g s$" -> "Ans saga bogs".
        if "\\ " in s:
            plain = WRAPPER_RE.sub(r"\1", s)
            letters = plain.replace("\\ ", " ").split()
            if len(letters) >= 6 and sum(len(t) == 1 for t in letters) / len(letters) > 0.8:
                return " ".join("".join(w.split()) for w in plain.split("\\ "))
        for _ in range(3):  # nested wrappers: "^{\\text{D.}}"
            s = WRAPPER_RE.sub(r"\1", s)
        s = re.sub(r"\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}",
                   lambda f: FRACTIONS.get((f[1].strip(), f[2].strip()), f"{f[1]}/{f[2]}"), s)
        s = re.sub(r"\\sqrt\s*\{([^{}]*)\}", r"√\1", s)
        # the catalogue's raised x before shelfmarks, written like the OCR's plain "*"
        s = re.sub(r"\^\{?\s*(?:\\times|x)\s*\}?|\\times", "*", s)
        s = re.sub(r"\^\{([^{}]*)\}|\^(\w)", lambda u: superscript((u[1] or u[2]).strip()), s)
        s = re.sub(r"_\{([^{}]*)\}|_(\w)", lambda u: u[1] or u[2], s)
        s = re.sub(r"\\(begin|end)\s*\{[^{}]*\}", "", s)
        s = re.sub(r"\\[,;:! ]", " ", s)  # LaTeX spacing: letter-spaced headings come as "A \\, n \\, s"
        s = re.sub(r"\\([A-Za-z]+)", lambda c: LATEX_SYMBOLS.get(c[1], ""), s)
        return s.replace("{", "").replace("}", "")

    text = MATH_RE.sub(convert, text)
    if "\\" in text:
        text = re.sub(r"\\(?![A-Za-z])", "", text)  # Markdown escapes "\." "\[" and stray backslashes
        text = convert(re.match(r"(.*)", text, re.S))
    return text


# "D .1017", "X . 817": a space before a shelfmark's full stop, mostly where
# the OCR went through LaTeX ("$^{\\text{D}}$ .1017").
SPACED_DOT_RE = re.compile(r"\b([A-ZÅÄÖ][a-zåäö]{0,2}) \.(?=\s?\d)")
# The l of the series F.l., H.l., I.l. and J.l. ("F.l.9:2", "I. l. 32"), read
# as 1 or L: "F.1.9:2", "I. L. 24".
SERIES_L_RE = re.compile(r"(?<![\w.])([FHIJ]\s?\.\s?)[1L](?=\s?\.\s?\d)")


def clean(text: str) -> str:
    text = SPACED_DOT_RE.sub(r"\1.", MD_RE.sub("", latex_to_text(text)))
    text = SERIES_L_RE.sub(r"\1l", text)
    return "\n".join(" ".join(ln.split()) for ln in text.splitlines()).strip()


# A letter-spaced surname the OCR collapsed all but one space of: "B a r b i e
# r" read as "Barbi er", "Westerb erg", "Gripenhie lm". A word, a fragment of
# one to three lower-case letters and the comma after the surname. Not a name
# particle ("Fredrika von,"), a parish ("Bro sn,", "Giresta skn,") or another
# word ("Skaraborgs län,", "Ekströms död,").
SPLIT_NAME_RE = re.compile(r"\b([A-ZÅÄÖ][^\W\d_]+) ([a-zåäöéü]{1,3})(?=,)")
NOT_FRAGMENTS = {"von", "af", "av", "de", "la", "le", "du", "van", "der", "den", "zu", "di", "da", "y", "e", "del",
                 "des", "dos", "das", "län", "sn", "skn", "sin", "död", "och", "i", "på", "om", "med", "se", "jfr",
                 "el", "ur", "vid", "st", "s", "bl", "nr", "ff", "fol", "kr", "ab", "co", "the", "of", "ett", "en", "år"}


# More persons in one heading: "Acke, Johan (1859-1924) & Acke, Eva (1855-1929)",
# "Barbier, Jules (1825-1901) och Barbier, Pierre författare". After "&" a
# capital; after "och" a name, a comma and a forename, so "Svea och Göta
# hovrätt" and "landshövding, pres. i Åbo o. Svea hovrätt" are not split.
OTHER_RE = re.compile(r"\s*&\s*(?=\[?[A-ZÅÄÖ])"
                      r"|\s+(?:och|o\.)\s+(?=\[?[A-ZÅÄÖ][^\W\d_]*(?:[ -][^\W\d_]+)?,\s*[A-ZÅÄÖ])")
# A heading person's name without dates, titles or a work after it: "Barbier,
# Pierre författare", "Willgren, Olof skåd. Kenta Åhmans …", "Melander, Bo B.
# Klyvningen." -> "Melander, Bo B". Name particles and initials stay.
NAME_END_RE = re.compile(r'\s*[(\["].*$'
                         r"|(?:,\s*|\s+)(?!(?:von|af|av|de|la|le|du|van|der|den|zu|di|da)\b)[a-zåäö].*$"
                         r"|\.\s+[A-ZÅÄÖ][a-zåäö]{2,}.*$")
# The heading starts with a person: a surname of up to three words and a comma
# ("Acke, ", "De Besche, "), or a name with dates ("Aischylos (o. 525-456 f. Kr.)").
PERSON_START_RE = re.compile(r"^\[?[A-ZÅÄÖ][^\W\d_'-]*(?:[ '-][^\W\d_]+){0,2}\s?(?:,|\(\s*[^()]*\d)")


def split_persons(heading: str) -> tuple[str, list[str]]:
    """The first person of a heading, and the others' names, when the heading
    starts with a person. Not initials alone ("& S. Lindblom"), places
    ("Öster- & Väster-", "München & Leipzig, 1908") or a name with a work
    after it, more than four words. A name of forenames only ("& Jacobine, f.
    MacDowall") shares the first person's surname: see build.card_record."""
    parts = OTHER_RE.split(heading)
    if len(parts) == 1 or not PERSON_START_RE.match(parts[0]):
        return heading, []
    others = []
    for part in parts[1:]:
        name = NAME_END_RE.sub("", part).strip(" ,.[]")
        words = re.findall(r"[^\W\d_]+", name)
        if (not words or len(words) > 4 or max(map(len, words)) < 2 or re.match(r"[^\W\d_]+-(?:[\s,]|$)", name)
                or not re.fullmatch(r"[A-ZÅÄÖ][^,]*(?:,\s*[A-ZÅÄÖ][^,]*)?", name)):
            continue
        others.append(name)
    return parts[0], others


def join_split_name(s: str) -> str:
    """"Barbi er, Jules" -> "Barbier, Jules". A lone "d" or "o" is a particle
    or "och" after a short word, but the end of a long one: "Anckarsvär d"."""
    def join(m: re.Match) -> str:
        word, frag = m[1], m[2]
        if frag in NOT_FRAGMENTS or (frag in ("d", "o") and len(word) < 6):
            return m[0]
        return word + frag
    return SPLIT_NAME_RE.sub(join, s)


def collapse_spaced(s: str) -> str:
    """'A b e l l , Johannes' -> 'Abell, Johannes'."""
    s = SPACED_RE.sub(lambda m: m.group(1).replace(" ", ""), s)
    s = re.sub(r"\s+,", ",", s)
    return re.sub(r"\[\s+", "[", re.sub(r"\s+\]", "]", s))


def is_corner_shelfmark(b: dict) -> bool:
    """Shelfmark typed above the heading, usually in the top-right corner, e.g.
    "Vp 11d:1965/66:42", "* D.183.", "1982/124", or a continuation card's
    "1. Ep. A 2 a:1-11" at the top left. In plain text it is a short first
    block with a digit and no "(" (headings with life dates always have one).
    With grounding, the block's label and position decide: the model labels
    shelfmarks header or page_number, while headings that happen to be short
    and contain a digit ("Codex Vaticanus lat. 5742", "Dalupproret 1743")
    come as title, list or text blocks further down."""
    t = b["text"]
    short = len(t) <= 25 and any(c.isdigit() for c in t) and "(" not in t
    if not b["box"]:
        return short
    x0, y0 = b["box"][:2]
    if b["label"] in ("header", "page_number", "header_image"):
        return (x0 >= 500 and y0 <= 200) or short
    if re.fullmatch(r"\d{1,2}\s*\.?", t):
        return True  # continuation card number "1.", "2."
    return b["label"] == "text" and y0 <= 130 and short


def continues_corner(prev: dict, b: dict) -> bool:
    """A corner shelfmark typed on two lines and read as two blocks, "E.S." above
    "Osign. 20:3": the first line has no number, and the second is right below
    it. Two marks side by side, or a continuation number or year before a
    shelfmark ("1." and "I.a.7d:1-7", "1687." and "Vs. 30."), stay apart."""
    if any(c.isdigit() for c in prev["text"]) or not prev["box"] or not b["box"]:
        return False
    px0, _, px1, py1 = prev["box"]
    x0, y0, x1, _ = b["box"]
    return py1 - 20 <= y0 <= py1 + 40 and x0 < px1 and px0 < x1


def fold(s: str) -> str:
    """Lower-case, diacritic-folded key (keeps å/ä/ö distinct as in Swedish)."""
    s = s.lower().replace("æ", "ä").replace("ø", "ö").replace("œ", "oe")
    s = unicodedata.normalize("NFKD", s)  # NFKD also turns "2ʳ" into "2r"
    s = "".join(c for c in s if not unicodedata.combining(c) or c in "̊̈")
    return unicodedata.normalize("NFC", s)


def parse(raw: str, heading: str | None = None) -> dict:
    """The card's parts. heading, a heading corrected by hand (see
    pipeline/corrections.py), takes the place of the heading block as read and
    is parsed as it would have been: a leading "+" and a "Se …" in it are the
    marker and a cross-reference, and an Icelandic shelfmark in it counts. The
    same text as a block further down, where the OCR took another line for the
    heading, leaves the description. The text and blocks stay as read."""
    blocks = split_blocks(raw)
    text = "\n".join(b["text"] for b in blocks)
    rec: dict = {
        "text": text, "blocks": blocks, "heading": None, "surname": None, "forenames": None,
        "dates": None, "role": None, "others": [], "description": None, "shelfmarks": [], "see": [],
        "marker": None, "guide": False, "sort": "",
    }
    if not blocks:
        return rec
    if GUIDE_RE.match(text):
        rec["guide"] = True  # divider card, e.g. "START I A-Am"
        rec["heading"] = " ".join(text.split())
        return rec

    texts = []
    shelf_re = SHELF_RE if NUMBERED_RE.search(text) else SHELF_CAP_RE
    corner = None  # the last corner block taken as a shelfmark
    for b in blocks:
        t = b["text"]
        if not texts and len(blocks) > 1 and is_corner_shelfmark(b):
            if corner and continues_corner(corner, b):
                rec["shelfmarks"][-1] = f"{corner['text']} {t}".rstrip(".,")
            else:
                rec["shelfmarks"].append(t.rstrip(".,"))
            corner = b
            continue
        if texts and SHELF_ONLY_RE.fullmatch(t):
            rec["shelfmarks"].append(t.rstrip(".,"))
            continue
        if texts and (im := I_SHELF_RE.fullmatch(t)):
            rec["shelfmarks"].append(im.group(1).rstrip(".,"))
            continue
        rec["shelfmarks"] += [x for m in shelf_re.finditer(t) for x in shelfmarks_of_reference(m.group(1).rstrip(".,"))]
        t = shelf_re.sub("", t).strip()
        if t:
            texts.append(t)

    # shelfmarks typed after each work in the description or references
    have = "".join(rec["shelfmarks"]).replace(" ", "")
    for t in texts[1:]:
        if ral := [r for line in t.split("\n") for r in ral_shelfmarks(line.strip())]:
            rec["shelfmarks"] += [r for r in ral if r.replace(" ", "") not in have]
            have += "".join(ral).replace(" ", "")
            continue
        m = END_SHELF_RE.search(" ".join(t.split()))
        if m and m.group(1).replace(" ", "") not in have:
            rec["shelfmarks"].append(m.group(1).strip())
            have += m.group(1).replace(" ", "")

    # Icelandic manuscripts named in the text, if not taken already
    for m in ISL_TEXT_RE.finditer(" ".join(f"{text} {heading or ''}".split())):
        if (isl := m.group(0).rstrip(".,")).replace(" ", "") not in have:
            rec["shelfmarks"].append(isl)
            have += isl.replace(" ", "")

    rec["shelfmarks"] = [s for sm in rec["shelfmarks"] for s in split_shelf_list(join_spaced_digits(sm))]

    heading_raw = " ".join(texts[0].split()) if texts else ""
    body = texts[1:]
    m = MARKER_RE.match(heading_raw)
    if m:
        rec["marker"] = "+" if "+" in (m.group(1), m.group(2)) else "⌊"
        heading_raw = heading_raw[m.end():]

    # Cross-reference ("Se: ...") may sit in the heading block or the body.
    see_m = SEE_RE.search(heading_raw)
    if see_m:
        rec["see"].append(see_m.group(1))
        heading_raw = heading_raw[: see_m.start()].strip()
    if heading is not None:
        # corrected by hand: its marker and cross-reference go before the misread ones
        heading_raw = " ".join(heading.split())
        if m := MARKER_RE.match(heading_raw):
            rec["marker"] = "+" if "+" in (m.group(1), m.group(2)) else "⌊"
            heading_raw = heading_raw[m.end():]
        if see_m := SEE_RE.search(heading_raw):
            rec["see"] = [see_m.group(1)]
            heading_raw = heading_raw[: see_m.start()].strip()
        same = collapse_spaced(heading_raw).translate(DASHES)
        body = [t for t in body if collapse_spaced(" ".join(t.split())).translate(DASHES).rstrip(".") != same.rstrip(".")]
    for i, t in enumerate(body):
        sm = SEE_RE.search(t)
        if sm:
            rec["see"].append(sm.group(1))

    heading = join_split_name(collapse_spaced(heading_raw)).translate(DASHES)
    heading = re.sub(r"(?<=[^\W\d_]) - (?=[^\W\d_])", "-", heading)  # "Angered - Strandberg"
    rec["heading"] = heading
    first, rec["others"] = split_persons(heading)

    dm = DATES_RE.search(first)
    if dm:
        rec["dates"] = dm.group(1).replace(" ", "")
        rec["role"] = first[dm.end():].strip(" ,.") or None
        name_part = first[: dm.start()]
    else:
        name_part = first
    name_part = name_part.strip(" ,.").strip("[]").strip()

    if "," in name_part:
        surname, rest = name_part.split(",", 1)
        rec["surname"] = surname.strip(" []")
        rec["forenames"] = rest.strip(" ,.[]") or None
    else:
        rec["surname"] = name_part or None

    rec["description"] = "\n".join(t.translate(DASHES) for t in body) or None
    rec["sort"] = fold(rec["surname"] or heading)
    return rec
