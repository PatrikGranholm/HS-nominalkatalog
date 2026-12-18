from pipeline.parse import clean, collapse_spaced, fold, parse, split_blocks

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


def test_block_label_variants():
    raw = ("![text](40,181,999,251) Kramer, Joachim 1-5. 1 ![text+](164,431,1000,494) Brev.\n\n"
           "![footer_image](464,831,533,948) black circular stamp with vertical white line\n\n"
           '![header_image](701,33,900,90) stamp "J.e. 2 h"')
    assert [b["text"] for b in split_blocks(raw)] == ["Kramer, Joachim 1-5. 1", "Brev.", "J.e. 2 h"]


def test_shelfmark_on_its_own_line():
    r = parse("![text](30,200,600,260) Anckarström, Jacob Johan\n\n![text](30,300,600,360) Se: Anckarström\n\n![text](30,400,300,450) D 1020 c")
    assert r["shelfmarks"] == ["D 1020 c"]
    assert parse("![title](30,200,600,260) Stenstil\n\n![text](30,300,600,360) Brev 1758")["shelfmarks"] == []
    # with a range of parts (45-0699)
    r = parse("![title](57,111,896,237) Sturdza-Saucesti, Marcel\n\n![text](57,277,764,344) Armorial românesc. Vol. 1-4.\n\n"
              "![text](94,511,798,573) i: Arvid Berghmans heraldiska samling.\n\n![text](666,626,839,687) Y 108:1-4")
    assert r["shelfmarks"] == ["Arvid Berghmans heraldiska samling", "Y 108:1-4"]


def test_collection_and_its_shelfmark():
    # 16-0293: the collection and its shelfmark after one "i:"
    r = parse("![title](55,96,487,168) Grünwald, [Paul]\n\n"
              "![text](59,215,860,394) Se: Wappenbuch, Grünwaldsches. Omkr. 1470. i: Arvid Berghmans heraldiska samling. Y 105")
    assert r["shelfmarks"] == ["Arvid Berghmans heraldiska samling", "Y 105"]


def test_shelfmark_after_each_work():
    raw = ("![title](27,247,833,319) Riksdagsanteckningar\n\n"
           "![text](29,362,974,539) Se: Lanærus, A.: Utdrag 1792.- i: Wåhlin, Chr.: Anteckn. 1812. D.1059:3\n\n"
           "![text](31,651,981,830) \" : Wåhlin, Chr.: Anteckningar vid 1809 och 1818 års riksdagar.D.1059: 1-4.")
    assert parse(raw)["shelfmarks"][-1] == "D.1059: 1-4"
    assert parse("![title](1,200,500,260) Sevelin\n\n![text](1,300,900,360) Brev 1 Vol. 4:o")["shelfmarks"] == []
    assert parse("![title](1,200,500,260) Sevelin\n\n![text](1,300,900,360) Se : Sevelin, P.E. 1823")["shelfmarks"] == []
    assert parse("![title](1,200,500,260) X\n\n![text](1,300,900,360) Afskrifter. = Engestr. C.XII.1.6.")["shelfmarks"] == ["Engestr. C.XII.1.6"]


def test_shelfmark_lists_split():
    from pipeline.parse import split_shelf_list
    assert split_shelf_list("D. 1034, 1035") == ["D. 1034", "D. 1035"]
    assert split_shelf_list("B. 63, 67") == ["B. 63", "B. 67"]
    assert split_shelf_list("Engestr. B.VI.2,35") == ["Engestr. B.VI.2,35"]
    assert split_shelf_list("L 70:57") == ["L 70:57"]
    r = parse("![title](1,200,500,260) Sveaborg .\n\n![text](1,300,900,360) Se: Hausswolff, Journal 1808. 4:o.Orig. D. 1034, 1035.")
    assert r["shelfmarks"] == ["D. 1034", "D. 1035"]


def test_space_before_shelfmark_dot():
    r = parse("![text](27,187,481,259) Koskinen, Yrjö\n\n![text](27,297,985,377) Se: Forssman, G.Z., Om...Sprengtporten. $^{\\text{D}}$ .1017.")
    assert r["shelfmarks"] == ["D.1017"]


def test_latex_thin_spaces():
    from pipeline.parse import latex_to_text
    assert latex_to_text("$\\mathcal{A} \\, n \\, s \\, s \\, a$") == "A   n   s   s   a"
    assert parse("![text](31,217,770,292) $\\mathcal{A} \\, n \\, s \\, s \\, a \\, g \\, a$")["heading"] == "Anssaga"
    assert latex_to_text("$\\mathcal{A} n s \\ s a g a \\ b o g s v e i g i s$") == "Ans saga bogsveigis"


def test_letter_spaced_l_name_keeps_its_l():
    assert parse("L i n d e r, Estrid Gurli Maria (1890- ) lärarinna")["surname"] == "Linder"
    r = parse("L A b e l l , Johannes")
    assert r["surname"] == "Abell" and r["marker"] == "⌊"


def test_series_l_read_as_one():
    assert clean("Burs socken, Gotl. län.\nF.1.9:3. bl.75.") == "Burs socken, Gotl. län.\nF.l.9:3. bl.75."
    assert clean("F. 1. 9: 4 s. 56.") == "F. l. 9: 4 s. 56."
    assert clean("I. L. 24 a.") == "I. l. 24 a."
    assert clean("H.1. 4") == "H.l. 4"
    # not other letters, Roman numerals inside a shelfmark, or a plain number
    assert clean("D.1.5") == "D.1.5"
    assert clean("Engestr. C.XII.1.6.") == "Engestr. C.XII.1.6."
    assert clean("F. 1 vol.") == "F. 1 vol."
    raw = "![title](1,200,500,260) Burs\n\n![text](1,300,900,360) Burs socken, Gotl. län.\n\n![text](1,400,300,450) F.1.9:3."
    assert parse(raw)["shelfmarks"] == ["F.l.9:3"]
    raw = "![title](1,200,500,260) Hejde\n\n![text](1,300,900,360) Hejde socken, Gotl. län. F.1.9:3."
    assert parse(raw)["shelfmarks"] == ["F.l.9:3"]
    assert parse("![title](1,200,500,260) X\n\n![text](1,300,900,360) Brev. F.m. 30.")["shelfmarks"] == ["F.m. 30"]
    assert parse("![title](1,200,500,260) X\n\n![text](1,300,900,360) Tryck. U.å. 4:o")["shelfmarks"] == []


def test_shelfmark_with_item_number():
    raw = ("![title](1,200,500,260) Jacobi, Martinus\n\n"
           "![text](1,300,900,360) Gåvobrev 1502. Avskr. ur Peringskiölds utdrag av gamla akter och brev i Ant.-ark., bok E. 52.\n\n"
           "![text](1,400,900,450) Engestr. B.III.2.19.(nr 13).")
    assert parse(raw)["shelfmarks"] == ["Engestr. B.III.2.19.(nr 13)"]
    raw = "![title](1,200,500,260) X\n\n![text](1,300,900,360) Brev 1700. Engestr. B.I.1.25. (N:o 11 & 16)."
    assert parse(raw)["shelfmarks"] == ["Engestr. B.I.1.25. (N:o 11 & 16)"]
    raw = "![title](1,200,500,260) Konow\n\n![text](1,300,900,360) Namnteckning och sentens i Dahlcronas stambok I. d. 2 a."
    assert parse(raw)["shelfmarks"] == ["I. d. 2 a"]


def test_corner_shelfmark_on_two_lines():
    raw = ("![header](664,112,741,164) E.S.\n\n![header](592,167,799,225) Osign. 20:3\n\n"
           "![text](39,257,505,312) Carl XIV Johan\n\n![text](37,370,983,486) Lars von Engeströms Rapporter 1815.")
    r = parse(raw)
    assert r["shelfmarks"] == ["E.S. Osign. 20:3"] and r["heading"] == "Carl XIV Johan"
    # a continuation number, or a mark beside another, is not a first line
    raw = "![header](18,38,62,103) 1.\n\n![header](651,65,875,127) I.a.7d:1-7.\n\n![text](30,240,500,300) Zeller"
    assert parse(raw)["shelfmarks"] == ["1", "I.a.7d:1-7"]
    raw = ('![header_image](879,33,941,114) stamp "[A]"\n\n![header](704,33,944,112) Huseby 1 [A]\n\n'
           "![text](30,240,500,300) Zeller")
    assert parse(raw)["shelfmarks"] == ["[A]", "Huseby 1 [A]"]


def test_card_03_0160():
    # the letter-spaced surname read with one space left, and "i" without its colon
    raw = ("![text](51,150,998,260) Barbi er, Jules (1825-1901) och Barbi er, Pierre författare\n\n"
           "![text](53,322,945,434) Hoffmans äventyr. Text till Offenbachs operett i översättning av Alf Henrikson.\n\n"
           "![text](146,491,372,550) i L 107:23:4")
    p = parse(raw)
    assert p["heading"] == "Barbier, Jules (1825-1901) och Barbier, Pierre författare"
    assert p["surname"] == "Barbier"
    assert p["shelfmarks"] == ["L 107:23:4"]
    assert "i L 107" not in (p["description"] or "")


def test_join_split_name():
    from pipeline.parse import join_split_name
    assert join_split_name("Westerb erg, Carl") == "Westerberg, Carl"
    assert join_split_name("Anckarsvär d, Carl Henrik") == "Anckarsvärd, Carl Henrik"
    # particles, parishes and words stay
    assert join_split_name("Fredrika von, x") == "Fredrika von, x"
    assert join_split_name("Bro sn, Uppland") == "Bro sn, Uppland"
    assert join_split_name("Skaraborgs län, x") == "Skaraborgs län, x"
    assert join_split_name("Ekströms död, x") == "Ekströms död, x"


def test_shelfmark_after_i_without_colon():
    p = parse("![text](0,100,900,200) Abel, Carl\n\n![text](0,300,900,400) Brev.\n\n![text](0,500,900,550) i A. 75 a.")
    assert p["shelfmarks"] == ["A. 75 a"]


def test_split_persons():
    from pipeline.parse import split_persons
    assert split_persons("Barbier, Jules (1825-1901) och Barbier, Pierre författare") == (
        "Barbier, Jules (1825-1901)", ["Barbier, Pierre"])
    assert split_persons("Acke, Johan Axel Gustaf (1859-1924) & Acke, Eva, f. Topelius (1855-1929)") == (
        "Acke, Johan Axel Gustaf (1859-1924)", ["Acke, Eva"])  # the birth name goes
    assert split_persons("Aischylos (o. 525-456 f. Kr.) & Sofokles (497-406 f. Kr.) & Euripides (480-406 f. Kr.)")[1] == [
        "Sofokles", "Euripides"]
    # a work after the name, a role, an initial alone
    assert split_persons("Bratt, Peter (1944- ) & Melander, Bo B. Klyvningen.")[1] == ["Melander, Bo B"]
    assert split_persons("Berling, Christian & Willgren, Olof skåd. Kenta Åhmans Lonely Dreams.")[1] == ["Willgren, Olof"]
    assert split_persons("Lindeberg, P. E. & G.")[1] == []
    # not persons: an institution, places, a heading that is no person
    assert split_persons("Kungl. Vitterhets och Antikvitets Akademien, Stockholm") == (
        "Kungl. Vitterhets och Antikvitets Akademien, Stockholm", [])
    assert split_persons("Bitterna socken, Öster- & Väster-, Skarab.län.")[1] == []
    assert split_persons("Strindberg, August Schwarze Fahnen. München & Leipzig, 1908.")[1] == []
    assert split_persons("Barn- och ungdomslitteratur i Sverige. Red.: Vivi Edström & Lars Furuland. Nr 1")[1] == []


def test_card_03_0160_persons():
    p = parse("![text](51,150,998,260) Barbi er, Jules (1825-1901) och Barbi er, Pierre författare")
    assert (p["surname"], p["forenames"], p["dates"], p["role"]) == ("Barbier", "Jules", "1825-1901", None)
    assert p["others"] == ["Barbier, Pierre"]


def test_other_person_with_birth_name_unspaced():
    from pipeline.parse import split_persons
    assert split_persons("Acke, Johan Axel Gustaf (1859-1924) & Acke, Eva,f.Topelius (1855-1929)")[1] == ["Acke, Eva"]


def test_ralamb_shelfmarks():
    from pipeline.parse import ral_shelfmarks
    assert ral_shelfmarks("Rålamb. 4:o N:o 59,65.") == ["Rålamb. 4:o N:o 59", "Rålamb. 4:o N:o 65"]
    assert ral_shelfmarks("Kavallerireglemente. Afskr.- = Rålamb. 4:0., nr.50.") == ["Rålamb. 4:0., nr.50"]
    assert ral_shelfmarks("Rålamb. 4:o N:o 23,24a,105-125b.") == [
        "Rålamb. 4:o N:o 23", "Rålamb. 4:o N:o 24a", "Rålamb. 4:o N:o 105-125b"]
    # the name, not the collection
    assert ral_shelfmarks("Diarium … med Clas Rålamb, 1657-1658. Frag. Orig. 4:o.") == []


def test_card_29_0422():
    text = ("Luther, Martin\n\nUtläggning öfver evangelisten Johannes 14e och 15e kapitel. Öfvers. "
            "samt 16e och 17e kap.\n\nRålamb. 4:o N:o 59,65.")
    assert parse(text)["shelfmarks"] == ["Rålamb. 4:o N:o 59", "Rålamb. 4:o N:o 65"]


def test_shelfmark_at_the_end_of_a_reference():
    from pipeline.parse import shelfmarks_of_reference as ref
    assert ref("Utläggnning och övers. av Den heliga skrift, s. 390-406. = A. 1") == ["A. 1"]
    assert ref("Utläggning och övers. av Den heliga skrift, s.327-372. = A. l") == ["A. 1"]  # OCR l for 1
    assert ref("Brev till drottning Lovisa Ulrika. D. 934, D. 934 a") == ["D. 934", "D. 934 a"]
    # a shelfmark itself, or a reference without one, stays as it is
    assert ref("i: V. 128") == ["i: V. 128"]
    assert ref("Engestr. B.I.2:3") == ["Engestr. B.I.2:3"]
    assert ref("Autografsaml") == ["Autografsaml"]


def test_card_12_0638():
    text = ("Esters bok\n\nSvensk övers. av Jöns Budde.- i: Utläggnning och övers. av Den heliga skrift, "
            "s. 390-406. = A. 1.")
    assert parse(text)["shelfmarks"] == ["A. 1"]


def test_spaced_volume_number():
    from pipeline.parse import join_spaced_digits as j
    assert j("L 1 1 c:1-4") == "L 11 c:1-4"  # 26-0140
    assert j("L 6 9 : 1 1 9") == "L 69 : 119"
    assert j("I 1 39") == "I l 39"  # the OCR's 1 for the l of I.l., not I 139
    assert j("I 1 21 k") == "I l 21 k"  # 29-0038, Ljungquist
    assert j("I 1 34: 8-13") == "I l 34: 8-13"
    assert j("I. 1") == "I. 1" and j("J 1") == "J 1"  # no volume number after it
    assert j("Vp 11d:1992/93:8 2 vol") == "Vp 11d:1992/93:8 2 vol"
    assert j("Ep. 0 6") == "Ep. 0 6"


def test_capital_i_reference_at_line_start():
    assert parse("Abel, Bo\nBrev.\nI: D. 151, s. 441.")["shelfmarks"] == ["D. 151, s. 441"]
    # numbered volumes, not a reference
    rec = parse("Ep. 4:1-4.\nGjörwell, Carl\nBref.\nI: för åren 1583-1771;\nII: 1772-1784;")
    assert rec["shelfmarks"] == ["Ep. 4:1-4"]


def test_icelandic_manuscripts_in_the_text():
    assert parse("Janua Linguarum\nÖfwersatt på Isländska.- Isl.papp.- 8:o. 24.")["shelfmarks"] == ["Isl.papp.- 8:o. 24"]
    # a list of former shelfmarks and their Isl. ones, not the card's manuscripts
    assert parse("C-handskrifter som inordnats bland Islandica\nC.1= Isl.perg. fol.10\nC.12= Isl.papp.4:0 67")["shelfmarks"] == []
    assert parse("Vilkina saga\nSe: Vilkina saga. Svensk övers. Cod. Isl. Papp. 4:o., Nr 53.")["shelfmarks"] == \
        ["Cod. Isl. Papp. 4:o., Nr 53"]
    assert parse("Isländska handskrifter\nÖversikt finns i realkatalogen före signum Isl. Perg. fol. 1!")["shelfmarks"] == []
