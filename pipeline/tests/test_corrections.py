from pipeline.corrections import SHELFMARKS, Corrections
from pipeline.kbapi import read_json

FIXES = {
    "28-0702": [{"from": "F. 89", "to": "Fb 9", "cause": "card", "note": ""}],
    "51-0015": [{"from": "W. 1722", "to": None, "cause": "ocr", "note": ""}],
}


def test_corrected_and_as_read():
    c = Corrections(FIXES)
    assert c.shelfmarks("28-0702", ["F. 89"]) == (["Fb 9"], {"Fb 9": {"read": "F. 89", "cause": "card"}})


def test_null_drops_a_non_shelfmark():
    c = Corrections(FIXES)
    assert c.shelfmarks("51-0015", ["i: Vt. 128", "W. 1722"]) == (["i: Vt. 128"], {})


def test_other_cards_unchanged():
    c = Corrections(FIXES)
    assert c.shelfmarks("01-0001", ["F. 89"]) == (["F. 89"], {})
    assert c.unused == []


def test_stale_correction_is_reported():
    c = Corrections(FIXES)
    assert c.shelfmarks("28-0702", ["Fb. 9"]) == (["Fb. 9"], {})
    assert c.unused == [("28-0702", "F. 89")]


def test_correction_file_is_well_formed():
    for card_id, fixes in read_json(SHELFMARKS).items():
        assert len(card_id) == 7 and card_id[2] == "-"
        for f in fixes:
            assert set(f) == {"from", "to", "cause", "note"} and f["from"] and f["note"]
            assert f["cause"] in ("ocr", "card")
