import pytest

from pipeline.authority import (Authorities, claim_values, identity, life_span, person_links, pick_libris, pick_wikidata,
                                wikidata_rows)

# from https://libris.kb.se/find.jsonld?q=Bellman Carl Michael&@type=Person (trimmed)
BELLMAN = [
    {"@id": "https://libris.kb.se/ljx00n142pjxdt1#it", "@type": "Person", "givenName": "Carl Michael",
     "familyName": "Bellman", "lifeSpan": "1740-1795"},
    {"@id": "https://libris.kb.se/qn2462n81sxd8gs#it", "@type": "Person", "givenName": "Johan Arndt",
     "familyName": "Bellman", "lifeSpan": "1664-1709"},
]
# Prince Wilhelm: no family name, variants under hasVariant
WILHELM = [{"@id": "https://libris.kb.se/qn2411l8559dzzh#it", "@type": "Person", "name": "Wilhelm", "lifeSpan": "1884-1965",
            "hasVariant": [{"@type": "Person", "name": "Vilhelm", "lifeSpan": "1884-1965"},
                           {"@type": "Person", "familyName": "Bernadotte", "givenName": "Wilhelm", "lifeSpan": "1884-1965"}]}]


def test_identity_needs_exact_life_years():
    rec = {"kind": "person", "persons": ["Bellman, Carl Michael"], "dates": "1740-95"}
    assert identity(rec) == "Bellman, Carl Michael|1740|1795"
    assert identity({**rec, "dates": "omkr.1740-1795"}) is None
    assert identity({**rec, "dates": None}) is None
    assert identity({**rec, "kind": "place"}) is None


def test_life_span():
    assert life_span("1740-1795") == (1740, 1795)
    assert life_span("1642-98") == (1642, 1698)
    assert life_span("1849-") is None
    assert life_span(None) is None


def test_libris_picks_the_one_with_the_same_years():
    assert pick_libris(BELLMAN, "Bellman", "Carl Michael", 1740, 1795) == "ljx00n142pjxdt1"
    assert pick_libris(BELLMAN, "Bellman", "Carl Mikael", 1740, 1795) == "ljx00n142pjxdt1"  # spelling folded
    assert pick_libris(BELLMAN, "Bellman", "Carl Michael", 1740, 1796) is None  # other years
    assert pick_libris(BELLMAN, "Bellman", "Johan Arndt", 1740, 1795) is None  # other forenames
    assert pick_libris(BELLMAN, "Bellmann", "Carl Michael", 1740, 1795) is None


def test_libris_heading_forenames_may_be_fewer():
    assert pick_libris(BELLMAN, "Bellman", "Carl", 1740, 1795) == "ljx00n142pjxdt1"


def test_libris_two_fitting_records_give_none():
    twin = {**BELLMAN[0], "@id": "https://libris.kb.se/xxxxxxxxxxxxxxx#it"}
    assert pick_libris(BELLMAN + [twin], "Bellman", "Carl Michael", 1740, 1795) is None


def test_libris_royal_by_name_and_variants():
    assert pick_libris(WILHELM, "Wilhelm", "", 1884, 1965) == "qn2411l8559dzzh"
    assert pick_libris(WILHELM, "Vilhelm", "", 1884, 1965) == "qn2411l8559dzzh"
    assert pick_libris(WILHELM, "Wilhelm", "", 1884, 1966) is None


def test_wikidata_label():
    rows = [{"item": "Q477283", "label": "Carl Gustaf Dücker"}, {"item": "Q1", "label": "Hedvig Dücker"}]
    assert pick_wikidata(rows, "Dücker", "Carl Gustaf") == "Q477283"
    assert pick_wikidata(rows, "Dücker", "Johan") is None
    assert pick_wikidata([{"item": "Q53", "label": "Kristina"}], "Kristina", "") == "Q53"


def test_person_links_only_when_one_person():
    links = {
        "Strindberg, August|1849|1912": {"libris": "a", "wikidata": "Q7724", "via": "libris"},
        "Strindberg, August|1849|1913": None,  # an OCR variant of the dates
        "Kristina|1573|1625": {"wikidata": "Q1", "via": "wikidata"},
        "Kristina|1626|1689": None,  # another person with the same name
    }
    assert person_links(links) == {"Strindberg, August": {"libris": "a", "wikidata": "Q7724"}}


def test_heading_and_mentions():
    auth = Authorities({"Bellman, Carl Michael|1740|1795": {"libris": "ljx00n142pjxdt1", "via": "libris"}})
    rec = {"kind": "person", "persons": ["Bellman, Carl Michael"], "dates": "1740-1795"}
    assert auth.heading(rec) == {"libris": "ljx00n142pjxdt1"}
    assert auth.heading({**rec, "dates": None}) == {"libris": "ljx00n142pjxdt1"}  # via the key
    assert auth.heading({**rec, "persons": ["Bellman, Johan Arndt"]}) is None


def test_overrides_win():
    links = {"Bellman, Carl Michael|1740|1795": {"libris": "wrong", "via": "libris"}}
    auth = Authorities(links, {"Bellman, Carl Michael|1740|1795": None})
    assert auth.heading({"kind": "person", "persons": ["Bellman, Carl Michael"], "dates": "1740-1795"}) is None


def test_ae_and_ae_ligature_are_one_spelling():
    aakjaer = [{"@id": "https://libris.kb.se/97mprx5t4dwn1k7#it", "@type": "Person", "givenName": "Jeppe",
                "familyName": "Aakjær", "lifeSpan": "1866-1930"}]
    assert pick_libris(aakjaer, "Aakjaer", "Jeppe", 1866, 1930) == "97mprx5t4dwn1k7"


# from https://www.wikidata.org/w/api.php?action=wbgetentities&ids=Q477283 (trimmed)
DUCKER = {"labels": {"sv": {"value": "Carl Gustaf Dücker"}}, "claims": {
    "P31": [{"mainsnak": {"datavalue": {"value": {"id": "Q5"}}}}],
    "P569": [{"mainsnak": {"datavalue": {"value": {"time": "+1663-01-01T00:00:00Z"}}}}],
    "P570": [{"mainsnak": {"datavalue": {"value": {"time": "+1732-06-05T00:00:00Z"}}}}],
    "P214": [{"mainsnak": {"datavalue": {"value": "1234"}}}]}}


def test_wikidata_rows_keep_humans_with_the_same_years():
    e = {"labels": ["Carl Gustaf Dücker"], **{p: claim_values(DUCKER, p) for p in ("P31", "P569", "P570")}}
    assert claim_values(DUCKER, "P214") == ["1234"]
    assert wikidata_rows({"Q477283": e}, 1663, 1732) == [{"item": "Q477283", "label": "Carl Gustaf Dücker"}]
    assert wikidata_rows({"Q477283": e}, 1663, 1733) == []
    assert pick_wikidata(wikidata_rows({"Q477283": e}, 1663, 1732), "Dücker", "Carl Gustaf") == "Q477283"


def test_wikidata_busy_answer_is_retried_not_kept():
    from pipeline.authority import Fetcher

    class Client:
        def __init__(self, answers):
            self.answers = answers

        def get_json(self, url, params):
            return self.answers.pop(0)

    busy = {"error": {"code": "cirrussearch-too-busy-error", "info": "Search is currently too busy."}}
    fetch = Fetcher()
    fetch.wd_client = Client([busy, {"query": {"search": []}}])
    assert fetch.wd_fetch({}, wait=0) == {"query": {"search": []}}
    fetch.wd_client = Client([busy, busy])
    with pytest.raises(RuntimeError, match="too-busy"):
        fetch.wd_fetch({}, tries=2, wait=0)
