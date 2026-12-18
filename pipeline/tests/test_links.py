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
