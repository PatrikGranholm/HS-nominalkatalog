from pipeline.build import search_text


def test_split_words_joined_for_search():
    t = search_text("Brev till Alm- gren och Ritter- schaft")
    assert t.splitlines()[0] == "Brev till Alm- gren och Ritter- schaft"
    assert t.splitlines()[1] == "Almgren Ritterschaft"


def test_real_hyphens_not_joined():
    assert search_text("Memorial- och skrivböcker (1890- banktjänsteman)") == \
        "Memorial- och skrivböcker (1890- banktjänsteman)"
    assert search_text("Brev från A- från Lund") == "Brev från A- från Lund"
