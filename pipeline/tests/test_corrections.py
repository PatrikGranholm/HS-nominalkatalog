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


def test_import_from_the_form():
    import csv
    from pathlib import Path

    from pipeline.corrections import import_rows

    cards = {"26-0140": ["L 1 1 c:1-4"], "28-0702": ["F. 89"], "51-0015": ["i: Vt. 128", "W. 1722"],
             "12-0001": ["A 1"], "12-0002": [], "12-0005": ["Y 3"]}
    with (Path(__file__).parent / "data" / "rattelser.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    by_card = {"28-0702": [{"from": "F. 89", "to": "Fb 8", "cause": "card", "note": "Fel."}]}
    rep = import_rows(rows, by_card, cards.get)

    assert by_card["26-0140"] == [{"from": "L 1 1 c:1-4", "to": "L 11 c:1-4", "cause": "ocr",
                                   "note": "Glesa siffror på kortet. (2026-12-18 09:12:03)"}]
    # no "shown" value: the card's only shelfmark; an earlier correction is replaced
    assert by_card["28-0702"][0]["to"] == "Fb 9" and rep.changed == ["28-0702: 'F. 89' -> 'Fb 9'"]
    # "inget signum" drops it; the sheet's Orsak column answers "Vet inte"
    assert by_card["51-0015"][0] | {"note": ""} == {"from": "W. 1722", "to": None, "cause": "ocr", "note": ""}
    assert rep.waiting == 1 and rep.rejected == 1
    assert len(rep.other_fields) == 1 and "Namn" in rep.other_fields[0]
    assert [p.split(":")[1].strip() for p in rep.problems] == ["12-0001", "12-0005", "inget kort '99-9999'"]
    assert "12-0005" not in by_card
    # a card the parser already reads right
    assert import_rows(rows[:1], {}, {"26-0140": ["L 11 c:1-4"]}.get).already == 1

    # a second import of the same answers adds nothing
    again = import_rows(rows, by_card, cards.get)
    assert again.added == again.changed == [] and again.already == 3


def test_written_file_keeps_its_form(tmp_path):
    from pipeline.corrections import write_shelfmarks

    out = tmp_path / "s.json"
    write_shelfmarks(read_json(SHELFMARKS), out)
    assert out.read_text(encoding="utf-8") == SHELFMARKS.read_text(encoding="utf-8")


def test_import_matches_spacing_and_several_shelfmarks():
    from pipeline.corrections import import_rows

    row = lambda card, shown, to, where="Kortet är rätt men har tolkats fel": {
        "Kort": card, "Vad är fel?": "Signum", "Så här visas det nu": shown, "Så här ska det vara": to,
        "Var finns felet?": where, "Status": "godkänd"}
    cards = {"30-0066": ["Aschaneus saml", "F. l. 21"], "02-0551": ["P.20", "Örnhielmiana"],
             "29-0543": ["x. 658", "L. 1852"], "26-0140": ["L 11 c:1-4"]}
    by_card: dict = {}
    rep = import_rows([
        row("30-0066", "F.l. 21", "F.b. 21", "Felet står på kortet"),  # spaced otherwise than the card
        row("02-0551", "P. 20.", "O.20", "Felet står på kortet"),  # and a dot at the end
        row("29-0543", "x. 658 ; L. 1852", "X. 658"),  # two shown, one right: the other is none
        row("26-0140", "L 1 1 c:1-4", "L 12 c:1-4"),  # other spaces count
    ], by_card, cards.get)
    assert [(f["from"], f["to"]) for f in by_card["30-0066"]] == [("F. l. 21", "F.b. 21")]
    assert [(f["from"], f["to"]) for f in by_card["02-0551"]] == [("P.20", "O.20")]
    assert [(f["from"], f["to"]) for f in by_card["29-0543"]] == [("x. 658", "X. 658"), ("L. 1852", None)]
    assert "26-0140" not in by_card and len(rep.problems) == 1
    # more right values than shown shelfmarks
    assert import_rows([row("29-0543", "x. 658", "X. 658 ; L 1")], {}, cards.get).problems


def test_rows_to_mark_done():
    from pipeline.corrections import import_rows

    row = lambda card, field, shown, to, done="": {
        "Kort": card, "Vad är fel?": field, "Så här visas det nu": shown, "Så här ska det vara": to,
        "Var finns felet?": "Kortet är rätt men har tolkats fel", "Status": "godkänd", "Åtgärdad": done}
    cards = {"12-0001": ["A 1"], "12-0002": ["B 2"], "12-0003": ["C 3"]}
    rep = import_rows([
        row("12-0001", "Signum", "A 1", "A 7"),  # rad 2: imported, to be marked
        row("12-0002", "Signum", "B 2", "B 8", done="2026-12-18"),  # rad 3: marked already, still imported
        row("12-0003", "Signum", "X 9", "C 9"),  # rad 4: a problem, not to be marked
        row("12-0001", "Namn", "Ek", "Ekh"),  # rad 5: listed
        row("12-0002", "Namn", "Ek", "Ekh", done="för hand"),  # rad 6: corrected by hand, not listed
    ], {}, cards.get)
    assert rep.to_mark == [2]
    assert len(rep.added) == 2 and len(rep.problems) == 1
    assert len(rep.other_fields) == 1 and "rad 5" in rep.other_fields[0] and rep.done == 1
    # a sheet without the column works as before
    assert import_rows([{k: v for k, v in row("12-0001", "Signum", "A 1", "A 7").items() if k != "Åtgärdad"}],
                       {}, cards.get).to_mark == [2]
