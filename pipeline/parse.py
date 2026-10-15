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

BLOCK_RE = re.compile(r"^!\[(\w+)\]\((\d+),(\d+),(\d+),(\d+)\)\s*(.*)$")
# Markup LightOnOCR may emit (markdown headings, emphasis, html tags).
# Leading "* " / "- " are kept: typed asterisks occur in shelfmarks ("* D.183.").
MD_RE = re.compile(r"^\s*#{1,6}\s+|\*\*|__|</?[a-z][^>]*>", re.M)
# "A b e l l" / "A a k j ae r": runs of 1–2 letter tokens separated by single spaces.
SPACED_RE = re.compile(r"(?<![\w])((?:[^\W\d_]{1,2} ){2,}[^\W\d_]{1,2})(?![\w])")
DATES_RE = re.compile(r"\(\s*([^()]*?\d{3,4}[^()]*?)\s*\)")
SHELF_RE = re.compile(r"(?:^|(?<=\s))i\s*[:;]\s*(\S.*?)\s*$", re.M)
SEE_RE = re.compile(r"(?:^|(?<=\s))Se(?: även| också)?\s*(?::\s*|\s+)(\S.*?)\s*$", re.M)
GUIDE_RE = re.compile(r"^\s*(START|SLUT|STOP)\b", re.I)
# Corner mark (⌊ read as L/|/[) or "+" before a heading, followed by a spaced
# surname or a bracketed name.
MARKER_RE = re.compile(r"^\s*(?:([L⌊|+])\s+(?=(?:[^\W\d_]{1,2} ){2,}|\[)|(\+)\s*(?=\[))")
# Grounding labels that describe non-text regions (e.g. the punch hole,
# which the model reports as "black circular stamp ...").
NON_TEXT = {"image", "figure", "picture", "chart", "photo", "logo", "stamp"}
# Boxes 43-52 have an upside-down "box  card" number stamp ("43 064") at the
# bottom, right of the punch hole. LightOnOCR reads it as its own block, often
# with upside-down digits taken for letters ("891 44", "LbO Lb").
STAMP_RE = re.compile(r"[\dLbOoSsZzlIEƐhq]{2,3} [\dLbOoSsZzlIEƐhq]{2,3}")


def is_stamp(box: list[int] | None, text: str) -> bool:
    if not STAMP_RE.fullmatch(text):
        return False
    return box is None or (box[0] >= 600 and box[1] >= 750)
DASHES = str.maketrans({"–": "-", "—": "-", "’": "'", "´": "'", "‘": "'"})


def split_blocks(raw: str) -> list[dict]:
    """Split OCR output into blocks; plain (non-grounding) text becomes
    paragraph blocks without boxes."""
    raw = unicodedata.normalize("NFC", raw).replace(" ", " ")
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


def clean(text: str) -> str:
    text = MD_RE.sub("", text)
    return "\n".join(" ".join(ln.split()) for ln in text.splitlines()).strip()


def collapse_spaced(s: str) -> str:
    """'A b e l l , Johannes' -> 'Abell, Johannes'."""
    s = SPACED_RE.sub(lambda m: m.group(1).replace(" ", ""), s)
    s = re.sub(r"\s+,", ",", s)
    return re.sub(r"\[\s+", "[", re.sub(r"\s+\]", "]", s))


def is_corner_shelfmark(b: dict) -> bool:
    """Shelfmark typed in the top-right corner, e.g. "Vp 11d:1965/66:42",
    "* D.183.", "1982/124". Grounding marks it as a header at the top right;
    in plain text it is a short first block with a digit and no "(" (headings
    with life dates always have one)."""
    if b["label"] == "header" and b["box"] and b["box"][0] >= 500 and b["box"][1] <= 200:
        return True
    t = b["text"]
    return len(t) <= 25 and any(c.isdigit() for c in t) and "(" not in t


def fold(s: str) -> str:
    """Lower-case, diacritic-folded key (keeps å/ä/ö distinct as in Swedish)."""
    s = s.lower().replace("æ", "ä").replace("ø", "ö").replace("œ", "oe")
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c) or c in "̊̈")
    return unicodedata.normalize("NFC", s)


def parse(raw: str) -> dict:
    blocks = split_blocks(raw)
    text = "\n".join(b["text"] for b in blocks)
    rec: dict = {
        "text": text, "blocks": blocks, "heading": None, "surname": None, "forenames": None,
        "dates": None, "role": None, "description": None, "shelfmarks": [], "see": [],
        "marker": None, "guide": False, "sort": "",
    }
    if not blocks:
        return rec
    if GUIDE_RE.match(text):
        rec["guide"] = True  # divider card, e.g. "START I A-Am"
        rec["heading"] = " ".join(text.split())
        return rec

    texts = []
    for b in blocks:
        t = b["text"]
        if not texts and len(blocks) > 1 and is_corner_shelfmark(b):
            rec["shelfmarks"].append(t.rstrip(".,"))
            continue
        rec["shelfmarks"] += [m.group(1).rstrip(".,") for m in SHELF_RE.finditer(t)]
        t = SHELF_RE.sub("", t).strip()
        if t:
            texts.append(t)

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
    for i, t in enumerate(body):
        sm = SEE_RE.search(t)
        if sm:
            rec["see"].append(sm.group(1))

    heading = collapse_spaced(heading_raw).translate(DASHES)
    heading = re.sub(r"(?<=[^\W\d_]) - (?=[^\W\d_])", "-", heading)  # "Angered - Strandberg"
    rec["heading"] = heading

    dm = DATES_RE.search(heading)
    if dm:
        rec["dates"] = dm.group(1).replace(" ", "")
        rec["role"] = heading[dm.end():].strip(" ,.") or None
        name_part = heading[: dm.start()]
    else:
        name_part = heading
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
