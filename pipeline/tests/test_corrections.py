from pipeline.corrections import HEADINGS, SHELFMARKS, Corrections
from pipeline.kbapi import read_json

def as_cards(shelfmarks: dict[str, list[str]]):
    """parsed_card for import_rows, from cards' shelfmarks."""
    return lambda card_id: {"heading": None, "shelfmarks": shelfmarks[card_id]} if card_id in shelfmarks else None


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
    rep = import_rows(rows, by_card, as_cards(cards))

    assert by_card["26-0140"] == [{"from": "L 1 1 c:1-4", "to": "L 11 c:1-4", "cause": "ocr",
                                   "note": "Glesa siffror på kortet. (2026-12-18 09:12:03)"}]
    # no "shown" value: the card's only shelfmark; an earlier correction is replaced
    assert by_card["28-0702"][0]["to"] == "Fb 9" and rep.changed == ["28-0702: 'F. 89' -> 'Fb 9'"]
    # "inget signum" drops it; the sheet's Orsak column answers "Vet inte"
    assert by_card["51-0015"][0] | {"note": ""} == {"from": "W. 1722", "to": None, "cause": "ocr", "note": ""}
    assert rep.waiting == 1 and rep.rejected == 1
    assert len(rep.other_fields) == 1 and "Annat" in rep.other_fields[0]
    assert [p.split(":")[1].strip() for p in rep.problems] == ["12-0001", "12-0005", "inget kort '99-9999'"]
    assert "12-0005" not in by_card
    # a card the parser already reads right
    assert import_rows(rows[:1], {}, as_cards({"26-0140": ["L 11 c:1-4"]})).already == 1

    # a second import of the same answers adds nothing
    again = import_rows(rows, by_card, as_cards(cards))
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
    ], by_card, as_cards(cards))
    assert [(f["from"], f["to"]) for f in by_card["30-0066"]] == [("F. l. 21", "F.b. 21")]
    assert [(f["from"], f["to"]) for f in by_card["02-0551"]] == [("P.20", "O.20")]
    assert [(f["from"], f["to"]) for f in by_card["29-0543"]] == [("x. 658", "X. 658"), ("L. 1852", None)]
    assert "26-0140" not in by_card and len(rep.problems) == 1
    # more right values than shown shelfmarks
    assert import_rows([row("29-0543", "x. 658", "X. 658 ; L 1")], {}, as_cards(cards)).problems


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
        row("12-0001", "Annat", "Ek", "Ekh"),  # rad 5: listed
        row("12-0002", "Annat", "Ek", "Ekh", done="för hand"),  # rad 6: corrected by hand, not listed
    ], {}, as_cards(cards))
    assert rep.to_mark == [2]
    assert len(rep.added) == 2 and len(rep.problems) == 1
    assert len(rep.other_fields) == 1 and "rad 5" in rep.other_fields[0] and rep.done == 1
    # a sheet without the column works as before
    assert import_rows([{k: v for k, v in row("12-0001", "Signum", "A 1", "A 7").items() if k != "Åtgärdad"}],
                       {}, as_cards(cards)).to_mark == [2]


# ---------- headings ----------

KLEMMING = ('![header_image](827,3,966,130) handwritten annotation "N. 49."\n\n![title](35,211,414,277) N. 49.\n\n'
            "Klemming, G. E.\n\n![text](37,319,994,505) Svenska medeltidens bibel-arbeten. 1. Sthm 1848.")
TRE_ROSOR = "+ [Sre Rosor, Slate.] De Jordsbok öfver adelige rättaredomen i Vestergötland. Cod. Isl. Papp. 4:0.nv]2."


def test_corrected_heading_is_parsed_as_the_heading():
    from pipeline.parse import parse

    p = parse("Antikvittets-arkivet\n\nCatalog på graverade portraiter.", "Antikvitets-arkivet")
    assert (p["heading"], p["surname"], p["sort"]) == ("Antikvitets-arkivet", "Antikvitets-arkivet", "antikvitets-arkivet")
    assert p["text"].startswith("Antikvittets-arkivet")  # the transcription stays as read


def test_corrected_heading_found_further_down_leaves_the_description():
    from pipeline.parse import parse

    assert parse(KLEMMING)["heading"] == "N. 49."
    p = parse(KLEMMING, "Klemming, G. E.")
    assert (p["surname"], p["forenames"]) == ("Klemming", "G. E")
    assert p["description"] == "Svenska medeltidens bibel-arbeten. 1. Sthm 1848."


def test_corrected_heading_gives_marker_reference_and_shelfmark():
    from pipeline.parse import parse

    p = parse(TRE_ROSOR, "+ [Tre Rosor, Släkten.] Se Jordebok öfver adelige rättaredömen i Vestergötland. "
                         "Cod. Isl. Papp. 4:o.nr72.")
    assert (p["marker"], p["heading"], p["surname"], p["forenames"]) == ("+", "[Tre Rosor, Släkten.]", "Tre Rosor", "Släkten")
    assert p["see"] == ["Jordebok öfver adelige rättaredömen i Vestergötland. Cod. Isl. Papp. 4:o.nr72."]
    assert p["shelfmarks"] == ["Cod. Isl. Papp. 4:o.nr72"]


def test_built_record_follows_the_corrected_heading():
    from pipeline.build import card_record, search_doc

    card = {"id": "23-0491", "box": 23, "seq": 491, "canvas": "", "iiif": "", "width": 1, "height": 1}
    ocr = {"engine": "e", "model": "m", "text": KLEMMING}
    head = {"head": [["WRK", "N. 49."]]}  # the NER of the heading as read does not count
    fixes = Corrections(None, {"23-0491": {"to": "Klemming, G. E.", "cause": "ocr", "note": ""}})
    rec = card_record(card, ocr, head, corrections=fixes)
    assert (rec["heading"], rec["surname"], rec["kind"], rec["sort"]) == ("Klemming, G. E.", "Klemming", "person", "klemming")
    assert rec["heading_read"] == {"read": "N. 49.", "cause": "ocr"}
    assert search_doc(rec)["h"] == "Klemming, G. E." and "Klemming" in search_doc(rec)["p"]
    assert "heading_read" not in card_record(card, ocr, head)

    kind = Corrections(None, {"23-0491": {"to": "Klemming, G. E.", "kind": "org", "cause": "ocr", "note": ""}})
    rec = card_record(card, ocr, head, corrections=kind)
    assert rec["kind"] == "org" and rec["kind_read"] == {"read": "person", "cause": "ocr"}


def test_import_heading_rows():
    from pipeline.corrections import import_rows

    row = lambda card, field, shown, to, where="Kortet är rätt men har tolkats fel": {
        "Kort": card, "Vad är fel?": field, "Så här visas det nu": shown, "Så här ska det vara": to,
        "Var finns felet?": where, "Status": "godkänd", "Tidstämpel": "2026-12-18 10:00:00"}
    cards = {
        "02-0277": {"heading": "Antikvittets-arkivet", "surname": "Antikvittets-arkivet", "forenames": None, "kind": "other"},
        "01-0001": {"heading": "Abell, Johannes (1650-1702) kyrkoherde", "surname": "Abell", "forenames": "Johannes",
                    "kind": "person"},
        "01-0002": {"heading": "Ek, Per, kapten", "surname": "Ek", "forenames": "Per", "kind": "person"},
        "01-0003": {"heading": "Uppsala", "surname": "Uppsala", "forenames": None, "kind": "person"},
    }
    headings: dict = {}
    rep = import_rows([
        row("02-0277", "Namn", "Antikvittets-arkivet", "Antikvitets-arkivet"),
        row("01-0001", "Levnadsår", "1650–1702", "1651-1702", "Felet står på kortet"),  # dashes as shown
        row("01-0002", "Levnadsår", "", "(1700-1760)"),  # none read: after the name
        row("01-0003", "Rubriktyp", "Person", "Plats"),
        row("01-0002", "Namn", "Eck, Per", "Ek, Pehr"),  # not in the heading
        row("01-0003", "Rubriktyp", "Person", "Stad"),  # no such kind
        row("01-0003", "Annat", "", "Något"),
    ], {}, cards.get, headings)
    assert headings == {
        "02-0277": {"to": "Antikvitets-arkivet", "cause": "ocr", "note": "Rapporterat via formuläret. (2026-12-18 10:00:00)"},
        "01-0001": {"to": "Abell, Johannes (1651-1702) kyrkoherde", "cause": "card", "note": headings["01-0001"]["note"]},
        "01-0002": {"to": "Ek, Per (1700-1760), kapten", "cause": "ocr", "note": headings["01-0002"]["note"]},
        "01-0003": {"kind": "place", "cause": "ocr", "note": headings["01-0003"]["note"]},
    }
    assert len(rep.added) == 4 and len(rep.problems) == 2 and len(rep.other_fields) == 1
    assert rep.to_mark == [2, 3, 4, 5]  # imported, Åtgärdad to be filled in

    # the build reads the cards corrected: imported again, nothing changes
    fixed = {i: c | {"heading": headings[i].get("to", c["heading"]), "kind": headings[i].get("kind", c["kind"])}
             for i, c in cards.items()}
    again = import_rows([row("02-0277", "Namn", "Antikvittets-arkivet", "Antikvitets-arkivet"),
                         row("01-0003", "Rubriktyp", "Person", "Plats")], {}, fixed.get, headings)
    assert again.added == again.changed == [] and again.already == 2
    # a second correction of a card builds on the first and keeps its kind
    more = import_rows([row("01-0003", "Namn", "Uppsala", "Upsala")], {}, fixed.get, headings)
    assert more.changed == ["01-0003 Namn: 'Uppsala' -> 'Upsala'"]
    assert headings["01-0003"] | {"note": ""} == {"to": "Upsala", "kind": "place", "cause": "ocr", "note": ""}


def test_heading_file_is_well_formed(tmp_path):
    from pipeline.corrections import KINDS, write_headings

    for card_id, fix in read_json(HEADINGS).items():
        assert len(card_id) == 7 and card_id[2] == "-"
        assert set(fix) - {"to", "kind"} == {"cause", "note"} and ("to" in fix or "kind" in fix) and fix["note"]
        assert fix["cause"] in ("ocr", "card") and fix.get("kind", "other") in KINDS.values()
    out = tmp_path / "h.json"
    write_headings(read_json(HEADINGS), out)
    assert out.read_text(encoding="utf-8") == HEADINGS.read_text(encoding="utf-8")


def test_heading_rows_imported_before():
    from pipeline.corrections import import_rows

    row = lambda field, shown, to: {"Kort": "01-0001", "Vad är fel?": field, "Så här visas det nu": shown,
                                    "Så här ska det vara": to, "Var finns felet?": "Felet står på kortet",
                                    "Status": "godkänd"}
    fixed = {"01-0001": {"heading": "Abell, Johannes (1651-1702)", "surname": "Abell", "forenames": "Johannes"}}
    rep = import_rows([row("Namn", "Abel, Johannes", "Abell, Johannes"), row("Levnadsår", "1650-1702", "1651–1702")],
                      {}, fixed.get, {})
    assert rep.already == 2 and rep.problems == [] and rep.added == []
