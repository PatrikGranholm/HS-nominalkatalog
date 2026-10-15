from pipeline.parse import collapse_spaced, fold, parse

AAKJAER = """\
A a k j ae r, Jeppe (1866-1930)
da. förf.

E k, Emy, Excerpter och anteckningar
i: L 147:1
"""

ABELL = """\
A b e l l , Johannes [Johan Abel von Minden],
"tilförordnadh Ryttemestarr öffuer
en phane Smålandhs Rytarr"

Kvitto över pengar mottagna vid 1605 års uppbörd
"til Ryttarnes upfordring" i Stockaryd

i: Autografsaml.
"""


def test_collapse_spaced():
    assert collapse_spaced("A b e l l , Johannes") == "Abell, Johannes"
    assert collapse_spaced("A a k j ae r, Jeppe") == "Aakjaer, Jeppe"
    # ordinary short words must survive
    assert collapse_spaced("Brev i 2 vol.") == "Brev i 2 vol."


def test_aakjaer():
    r = parse(AAKJAER)
    assert r["surname"] == "Aakjaer"
    assert r["forenames"] == "Jeppe"
    assert r["dates"] == "1866-1930"
    assert r["shelfmarks"] == ["L 147:1"]
    assert "Excerpter" in r["description"]


def test_abell():
    r = parse(ABELL)
    assert r["surname"] == "Abell"
    assert r["forenames"].startswith("Johannes [Johan Abel von Minden]")
    assert r["shelfmarks"] == ["Autografsaml"]
    assert "Stockaryd" in r["description"]


def test_guide_card():
    r = parse("START I A-Am")
    assert r["guide"] is True


def test_markdown_is_stripped():
    r = parse("**A b e l l**, Johannes\n\n# Brev\n\ni: Autografsaml.")
    assert r["surname"] == "Abell"
    assert r["description"] == "Brev"


def test_fold():
    assert fold("Åkerhielm") == fold("åkerhielm")
    assert fold("Ægidius") == "ägidius"
    assert fold("Émile") == "emile"


GROUNDED_AAKJAER = """\
![text](55,109,673,227) L A a k j a e r, Jeppe (1866–1930) da. förf.

![text](53,281,733,396) E k, Emy, Excerpter och anteckningar i: L 147:1
"""

GROUNDED_AARNE = """\
![text](12,107,977,231) Aarne, Antti Amatus (1867–1925), finländsk folklorist o. skolman

![text](12,284,954,405) Hyltén-Cavallius’ och Stephens’ typkatalog med A:s numrering.

![text](112,451,731,518) ligger främst i Vs 3:6 nr.0–54
"""

PLAIN_AALBERG = (
    "+ [ A a l b e r g, Ida ] Se: Josephson, L., Studier och kritiker. "
    "2. Eleonora Duse och Ida Aalberg. J. 16 : 2."
)


def test_grounded_aakjaer():
    r = parse(GROUNDED_AAKJAER)
    assert r["marker"] == "⌊"
    assert r["surname"] == "Aakjaer"
    assert r["forenames"] == "Jeppe"
    assert r["dates"] == "1866-1930"
    assert r["role"] == "da. förf"
    assert r["shelfmarks"] == ["L 147:1"]
    assert r["description"] == "E k, Emy, Excerpter och anteckningar"
    assert r["blocks"][0]["box"] == [55, 109, 673, 227]


def test_grounded_aarne():
    r = parse(GROUNDED_AARNE)
    assert r["surname"] == "Aarne"
    assert r["forenames"] == "Antti Amatus"
    assert r["role"] == "finländsk folklorist o. skolman"
    assert "Vs 3:6" in r["description"]
    assert r["shelfmarks"] == []  # "i Vs 3:6" without colon is prose


def test_cross_reference():
    r = parse(PLAIN_AALBERG)
    assert r["marker"] == "+"
    assert r["surname"] == "Aalberg"
    assert r["forenames"] == "Ida"
    assert r["see"][0].startswith("Josephson, L., Studier")


def test_see_without_colon():
    r = parse("![text](66,81,288,134) Aaron Isaac.\n\n![text](60,200,400,260) Se Isaac, Aaron")
    assert r["surname"] == "Aaron Isaac"
    assert r["see"] == ["Isaac, Aaron"]


def test_header_shelfmark_and_image_blocks():
    r = parse(
        "![header](650,57,974,134) Vp 11d:1965/66:42\n\n"
        "![text](74,170,804,289) Aspenström, Karl Werner (1918- förf.\n\n"
        "![text](77,351,338,404) Huset. Komedi.\n\n"
        "![image](466,811,538,931) black circular stamp with vertical white line"
    )
    assert r["shelfmarks"] == ["Vp 11d:1965/66:42"]
    assert r["surname"] == "Aspenström"
    assert "stamp" not in r["text"]
    assert r["description"] == "Huset. Komedi."


def test_plain_corner_shelfmark():
    r = parse("* D.183.\n\nAcrel, Olof af (1717-1806) kirurg\n\nBrev")
    assert r["shelfmarks"] == ["* D.183"]
    assert r["surname"] == "Acrel"


def test_plus_without_space_and_spaced_hyphen():
    assert parse("+[Almlöf, Knut]\n\nBrev")["surname"] == "Almlöf"
    assert parse("Angered - Strandberg, Hilma\n\nBrev")["surname"] == "Angered-Strandberg"


def test_number_stamp_dropped():
    # Boxes 43-52: upside-down "box card" stamp at the bottom, read as its own block.
    raw = """![title](29,247,340,312) Stenstil

![text](35,371,980,450) Se: Runor.

![page_number](714,798,886,877) 891 44"""
    r = parse(raw)
    assert [b["text"] for b in r["blocks"]] == ["Stenstil", "Se: Runor."]
    assert parse("Tegnér\n\nSe: Lund.\n\nLbO Lb")["text"] == "Tegnér\nSe: Lund."
    # a short number pair elsewhere on the card is kept
    assert parse("![header](800,20,960,90) 12 345\n\n![text](30,240,500,300) Zeller")["shelfmarks"] == ["12 345"]


def test_latex_from_ocr():
    from pipeline.parse import latex_to_text
    assert latex_to_text('198: fol. $2^r$-$118^r$ (pos.)') == "198: fol. 2ʳ-118ʳ (pos.)"
    assert latex_to_text("$^{\\times}$D. 772.") == "*D. 772."
    assert latex_to_text("$\\times A. 712.$") == "* A. 712."
    assert latex_to_text("$^xA. 728.$") == "*A. 728."
    assert latex_to_text("$\\text{D. 570.}$") == "D. 570."
    assert latex_to_text("$^{\\text{D.}}$ 12") == "D. 12"
    assert latex_to_text("$\\mathcal{L}$ Aakjaer") == "L Aakjaer"
    assert latex_to_text("2 $\\frac{1}{2}$ ark") == "2 ½ ark"
    assert latex_to_text("$\\text{ELb} \\quad \\text{Eb}$") == "ELb   Eb"
    assert latex_to_text("Brev 1788. Kostar $5") == "Brev 1788. Kostar $5"
    assert latex_to_text("i: Vs. 31\\. \\[L]\\") == "i: Vs. 31. [L]"


def test_stamp_in_latex_dropped():
    raw = "![title](29,247,340,312) Stenstil\n\n![text](700,800,870,880) $\\text{43 87}$"
    assert [b["text"] for b in parse(raw)["blocks"]] == ["Stenstil"]


def test_short_heading_with_digit_is_not_a_shelfmark():
    r = parse("![text](22,234,927,312) Codex Vaticanus lat. 5742\n\n![text](24,354,920,424) Se: Missale plenum.")
    assert r["heading"] == "Codex Vaticanus lat. 5742" and r["shelfmarks"] == []
    r = parse("![header](54,37,400,90) 1. Ep. A 2 a:1-11\n\n![title](30,200,600,260) Dalupproret 1743")
    assert r["shelfmarks"] == ["1. Ep. A 2 a:1-11"] and r["heading"] == "Dalupproret 1743"
