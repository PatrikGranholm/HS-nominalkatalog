from pipeline.build import search_doc, search_text


def test_split_words_joined_for_search():
    t = search_text("Brev till Alm- gren och Ritter- schaft")
    assert t.splitlines()[0] == "Brev till Alm- gren och Ritter- schaft"
    assert t.splitlines()[1] == "Almgren Ritterschaft"


def test_real_hyphens_not_joined():
    assert search_text("Memorial- och skrivböcker (1890- banktjänsteman)") == \
        "Memorial- och skrivböcker (1890- banktjänsteman)"
    assert search_text("Brev från A- från Lund") == "Brev från A- från Lund"


def test_manuscript_headings_are_works():
    from pipeline.names import heading_kind
    per = [["PER", "Codex Borghese", 0.99]]
    assert heading_kind({"heading": "Codex Borghese."}, per) == "work"
    assert heading_kind({"heading": "Nordenskiöld, Codex", "forenames": "Codex"}, per) == "work"
    assert heading_kind({"heading": "[Birgitta], Vita"}, per) == "work"
    assert heading_kind({"heading": "Liberg, Carl (1800-1870)", "forenames": "Carl"}, per) == "person"
    assert heading_kind({"heading": "Historiska föreningen"}, [["ORG", "Historiska föreningen", 0.9]]) == "org"


def test_stray_space_joined_when_word_known():
    from collections import Counter
    from pipeline.build import split_words
    vocab = Counter({"lincopense": 5, "anckarsvärd": 3})
    assert split_words("Missale Lin copense", vocab) == ["Lincopense"]
    assert split_words("Anckarsvär d, Michael", vocab) == ["Anckarsvärd"]
    assert split_words("brev och anteckningar", vocab) == []


def test_works_are_not_mentioned_persons():
    from pipeline.names import mentioned_names
    rec = {"heading": "Skinberga kyrka", "description": None, "see": ["Missale Lincopense. Einhard, Vita Caroli Magni"]}
    body = [["PER", "Missale Lincopense", 0.99, 4, 22], ["PER", "Einhard, Vita Caroli Magni", 0.95, 24, 50]]
    assert mentioned_names(rec, body) == ["Einhard"]


def test_kb_numbers_skip_the_card_kb_lacks():
    from pipeline.build import number_kb
    records = [{"id": "14-0520"}, {"id": "14-0521"}, {"id": "14-0522"}]
    assert number_kb(records, 11215) == 11217
    assert [r["kb"] for r in records] == [11216, None, 11217]


def test_range_labels():
    from pipeline.build import range_label
    assert range_label("Fr-Foe") == "Fr-Fö"
    assert range_label("Vim-Voe") == "Vim-Vö"
    assert range_label("X-OE_Siffror") == "X-Ö, siffror"
    assert range_label("Me-Moy") == "Me-Moy"
    assert range_label("A-Am") == "A-Am"


def test_shared_surname():
    from pipeline.build import shared_surname
    forenames = {"Jacobine", "Olof", "Emil", "Einar", "Anne"}
    assert shared_surname("Jacobine", "Ring", forenames) == "Ring, Jacobine"
    assert shared_surname("Olof Emil Einar", "Sporrong", forenames) == "Sporrong, Olof Emil Einar"
    assert shared_surname("Grundel Arvid Filip", "Staaff", forenames) == "Grundel Arvid Filip"
    assert shared_surname("Barbier, Pierre", "Barbier", forenames) == "Barbier, Pierre"


def test_search_doc_lists_each_linked_site_once():
    rec = {"id": "01-0001", "links": [{"site": "arken"}, {"site": "manuscripta"}, {"site": "arken"}]}
    assert search_doc(rec)["l"] == "arken manuscripta"
    assert search_doc({"id": "01-0002"})["l"] == ""
