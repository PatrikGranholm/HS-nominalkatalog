from pipeline.arken import archive, arken_url
from pipeline.links import Links, shelfmark_key, shelfmark_keys

MANUSCRIPTA = [
    {"shelfmark": "A 24", "url": "https://www.manuscripta.se/ms/100214"},
    {"shelfmark": "Va 7:1", "url": "https://www.manuscripta.se/ms/101001"},
    {"shelfmark": "Isl. papp. 4:o 56", "url": "https://www.manuscripta.se/ms/101500"},
]
ARKEN = [
    {"libris": "l87", "signum": "HS L87", "title": "Ellen Hagens samling",
     "url": "https://arken.kb.se/SE-S-HS-L87"},
    {"libris": "acc", "signum": "HS Acc2010/25", "title": "Ninnan Santesson : Brev",
     "url": "https://arken.kb.se/SE-S-HS-Acc2010-25"},
]


def card(shelfmarks=()):
    return {"shelfmarks": list(shelfmarks)}


def test_shelfmark_key():
    assert shelfmark_key("i: Vp. 11 e") == shelfmark_key("HS Vp11e") == "vp11e"
    assert shelfmark_key("Isl. papp. 4:o 56") == "islpapp4:o56"
    assert shelfmark_key("1. L 2:1-14") == shelfmark_key("1: L 2:1-14") == "l2:1-14"
    assert shelfmark_key("L 2:1-14") == "l2:1-14"
    assert shelfmark_key("i L 62:46") == shelfmark_key("i; L 62:46") == "l62:46"
    assert shelfmark_key("* F. m. 40") == shelfmark_key("×F. m. 40") == shelfmark_key("xF. m. 40") == "fm40"
    assert shelfmark_key("efter Vp 11 e") == "vp11e"
    assert shelfmark_key("L 54 (Brändström-Ulich, E. Brev till Mia-Leche Löfgren)") == "l54"
    assert shelfmark_key("Engestr. B.III.1.19.(nr 5)") == "engestrbiii119"


def test_a_part_also_matches_the_whole():
    assert shelfmark_keys("L 87:8") == ["l87:8", "l87"]
    assert shelfmark_keys("Isl. papp. 4:o 56") == ["islpapp4:o56"]  # "4:o" is a format, not a part


def test_manuscripta_by_shelfmark():
    links = Links(MANUSCRIPTA)
    assert links.card(card(["A. 24"])) == [
        {"shelfmark": "A. 24", "site": "manuscripta", "label": "A 24", "url": MANUSCRIPTA[0]["url"]}]
    assert links.card(card(["Va 7:1"]))[0]["url"] == MANUSCRIPTA[1]["url"]  # the exact one, not "Va 7"
    assert links.card(card(["A 240"])) == []


def test_arken_by_shelfmark_and_whole_archive():
    links = Links(arken=ARKEN)
    assert links.card(card(["HS Acc2010/25"]))[0]["url"] == "https://arken.kb.se/SE-S-HS-Acc2010-25"
    assert links.card(card(["L 87:8"])) == [
        {"shelfmark": "L 87:8", "site": "arken", "label": "Ellen Hagens samling (HS L87)",
         "url": "https://arken.kb.se/SE-S-HS-L87"}]
    assert links.card(card(["L 87:3:11"]))[0]["url"] == "https://arken.kb.se/SE-S-HS-L87"


def test_shelfmark_keys_strip_every_part():
    assert shelfmark_keys("L 97:3:11") == ["l97:3:11", "l97:3", "l97"]
    assert shelfmark_keys("Vp 11 e") == ["vp11e"]
    assert shelfmark_keys("L 69:114:Erik XIV") == ["l69:114:erikxiv", "l69:114", "l69"]
    assert shelfmark_keys("SgA:Börjesson 1") == ["sga:börjesson1", "sga"]
    assert shelfmark_keys("L 20 d") == ["l20d", "l20"]
    assert shelfmark_keys("L 129 a-j", frozenset({"l129"})) == ["l129a-j", "l129a"]
    assert shelfmark_keys("L 159 Tillägg") == ["l159tillägg", "l159"]
    assert shelfmark_keys("L 178a Tillägg") == ["l178atillägg", "l178a", "l178"]
    assert shelfmark_keys("L 120;99")[-1] == "l120"
    assert shelfmark_keys("A 134 b") == ["a134b"]


def test_a_link_from_two_shelfmarks_stays_at_the_first():
    links = Links(arken=ARKEN)
    assert [x["shelfmark"] for x in links.card(card(["L 87:1", "L 87:8"]))] == ["L 87:1"]


def test_archive_from_libris_search():
    item = {"@id": "https://libris.kb.se/2h6jk2gw0htdgpxt#it",
            "identifiedBy": [{"@type": "Identifier", "qualifier": ["(KB-signum)"], "value": "HS Acc2010/25"}],
            "hasTitle": [{"@type": "Title", "mainTitle": "Ninnan Santesson", "subtitle": "Brev och anteckningsböcker"}],
            "instanceOf": {"contribution": [
                {"@type": "PrimaryContribution", "role": [{"label": "arkivbildare"}],
                 "agent": {"@type": "Person", "familyName": "Santesson", "givenName": "Ninnan", "lifeSpan": "1891-1969"}},
                {"@type": "Contribution", "agent": {"@type": "Organization", "name": "Svenska Akademien"}}]}}
    assert archive(item) == {"libris": "2h6jk2gw0htdgpxt", "signum": "HS Acc2010/25",
                             "title": "Ninnan Santesson : Brev och anteckningsböcker"}


def test_arken_url_from_full_record():
    record = {"@graph": [{"@id": "https://libris.kb.se/m2r34mdsk64w81mk"},
                         {"@id": "https://libris.kb.se/m2r34mdsk64w81mk#it",
                          "isPrimaryTopicOf": [{"@type": "Document", "uri": ["https://arken.kb.se/SE-S-HS-SgKB_Dossier4"]}]}]}
    assert arken_url(record) == "https://arken.kb.se/SE-S-HS-SgKB_Dossier4"
    assert arken_url({"@graph": [{}]}) is None


def test_a_lettered_range_matches_the_archive_of_its_first_letter():
    links = Links(arken=[{"libris": "x", "signum": "HS L129a-k", "title": "Teofron Dahlmans samling", "url": "https://arken.kb.se/x"},
                         {"libris": "y", "signum": "HS L129", "title": "Einar Forseths samling", "url": "https://arken.kb.se/y"}])
    assert [x["url"] for x in links.card(card(["L 129 a-j"]))] == ["https://arken.kb.se/x"]
    assert [x["url"] for x in links.card(card(["L 129:4"]))] == ["https://arken.kb.se/y"]


MS = [{"shelfmark": s, "url": f"https://www.manuscripta.se/ms/{i}"} for i, s in enumerate(
    ["Fl 9:1", "Fl 9:2", "Fl 7a", "Fl 7b", "Fd 4:1", "Fd 4:2-5", "Fl 5:3 + Fl 5:7", "Fa 9", "Fa 15",
     "Fh 6", "Fh 8", "Fc 5", "Fc 6", "Fl 4c", "B 179 [1]", "B 179 [2]", "D 121b", "Fm 18"])]


def labels(links, *shelfmarks):
    return [x["label"] for x in links.card(card(list(shelfmarks)))]


def test_a_volume_described_in_parts_links_every_part():
    links = Links(manuscripta=MS)
    assert labels(links, "F.l. 9") == ["Fl 9:1", "Fl 9:2"]
    assert labels(links, "F.l. 7") == ["Fl 7a", "Fl 7b"]
    assert labels(links, "F.d. 4") == ["Fd 4:1", "Fd 4:2-5"]
    assert labels(links, "B. 179") == ["B 179 [1]", "B 179 [2]"]
    assert labels(links, "D. 121") == []  # D 121b is a volume of its own


def test_ranges_and_lists_in_entries_and_on_cards():
    links = Links(manuscripta=MS)
    assert labels(links, "F d 4:3") == ["Fd 4:2-5"]
    assert labels(links, "F. l. 5: 7") == ["Fl 5:3 + Fl 5:7"]
    assert labels(links, "F.a. 9,15") == ["Fa 9", "Fa 15"]
    assert labels(links, "F. c. 5 & 6") == ["Fc 5", "Fc 6"]
    assert labels(links, "F.h. 6,8") == ["Fh 6"]  # Fh 6, page 8
    assert labels(links, "F.l. 4 (c)") == ["Fl 4c"]
    assert labels(links, "F.b.6, s. 1-6", "i: F. m. 18.[Nr 3.]") == ["Fm 18"]
    # not HS volumes: LA's own, at Riksarkivet
    assert labels(links, "LA 1 A 98-102; Fa 9") == ["Frisinnade Landsföreningens arkiv (LA)"]


def test_collections_with_a_signum_now():
    links = Links(arken=[{"libris": "l41", "signum": "HS L41", "title": "Ellen Keys samling", "url": "u1"},
                         {"libris": "l41a", "signum": "HS L41a", "title": "Ellen Keys samling, tillägg"},
                         {"libris": "pf", "signum": "HS Acc2013/73", "title": "Samfundet Pro Fide et Christianismos arkiv", "url": "u2"}])
    assert links.archives("Ellen Keys saml. 68:6") == ["l41"]
    assert links.archives("i: Ellen Keys saml. 66") == ["l41"]
    assert links.archives("Samf:s Pro fide et christianismo arkiv, 3:2:4") == ["pf"]
    assert links.archives("Sámfs Pro fide et christianismo arkiv, 22:2") == ["pf"]


def test_archives_handed_over_to_riksarkivet():
    out = Links().card({"shelfmarks": ["LA 1: Ö 25:1-3", "LA 5:4:1-4", "L 87:8"]})
    assert [(x["shelfmark"], x["site"]) for x in out] == [("LA 1: Ö 25:1-3", "riksarkivet")]
    assert out[0]["url"] == "https://sok.riksarkivet.se/arkiv/X9FYFecRrH6d0G02H087k3"


def test_icelandic_manuscripts_as_cards_write_them():
    links = Links(manuscripta=[{"shelfmark": s, "url": s} for s in
                               ["Isl. papp. fol. 118", "Isl. papp. 4:o 72", "Isl. perg. 4:o 15", "Isl. perg. fol. 9 II"]])
    assert labels(links, "Cod.Isl. papp. - Fol. nr.118") == ["Isl. papp. fol. 118"]
    assert labels(links, "Cod.Isl.papp. - 4:0. Nr.72") == ["Isl. papp. 4:o 72"]
    assert labels(links, "Isl. papp. 4:o nr 72, bl. 144-147") == ["Isl. papp. 4:o 72"]
    assert labels(links, "Isl. perg. 4:0 nr 15") == ["Isl. perg. 4:o 15"]
    assert labels(links, "Isl. perg. fol. nr. 9") == []  # Isl. perg. fol. 9 II is another volume
