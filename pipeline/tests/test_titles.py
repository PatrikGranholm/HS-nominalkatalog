from collections import Counter

from pipeline.titles import card_titles, merge_variants, split_titles, title_text


def test_split_and_write_out():
    assert split_titles("generalmajor, landshövding") == ["generalmajor", "landshövding"]
    assert split_titles("skald o. prof") == ["skald", "professor"]
    assert split_titles("förf., regissör, översättare") == ["författare", "regissör", "översättare"]
    assert split_titles("fil.dr., författare") == ["filosofie doktor", "författare"]
    assert split_titles("statssekr") == ["statssekreterare"]
    assert split_titles("generallöjtn. landshövding") == ["generallöjtnant", "landshövding"]


def test_female_forms_stay_apart():
    assert split_titles("förf:a") == ["författarinna"]
    assert split_titles("skådesp:a") == ["skådespelerska"]
    assert split_titles("målarinna") == ["målarinna"]


def test_nationality_goes():
    assert split_titles("ty. förf") == ["författare"]
    assert split_titles("fr.förf") == ["författare"]
    assert split_titles("no författare") == ["författare"]
    assert split_titles("svensk konung]") == ["konung"]
    assert split_titles("finländsk folklorist o. skolman") == ["folklorist", "skolman"]


def test_spellings_and_hyphens():
    assert split_titles("Landshöfding") == ["landshövding"]
    assert split_titles("öfverste") == ["överste"]
    assert split_titles("Grefve") == ["greve"]
    assert split_titles("general-major") == ["generalmajor"]
    assert split_titles("vice lands- hövding") == ["vice landshövding"]


def test_what_is_not_a_title():
    # subject, place, birth name, a second person, a description after the title
    assert split_titles("professor i medicin i Åbo") == ["professor"]
    assert split_titles("kyrkoherde vid Klara") == ["kyrkoherde"]
    assert split_titles("f. Gylencrona") == []
    assert split_titles("generalmajor, & Lyth, Ragnar") == ["generalmajor"]
    assert split_titles("generalmajor Resepass för livdrabanten Gustaf Meurman, 1742") == ["generalmajor"]
    assert split_titles("d.ä") == []


def test_title_text():
    assert title_text({"dates": "1650-1710", "role": "överste", "forenames": "Johan"}) == "överste"
    assert title_text({"dates": None, "role": None, "forenames": "Per, riksråd"}) == "riksråd"
    assert title_text({"dates": None, "role": None, "forenames": "Carl, dräng]"}) == "dräng"
    assert title_text({"dates": None, "role": None, "forenames": "sv. drottning"}) == "sv. drottning"
    assert title_text({"dates": None, "role": None, "forenames": "af Wetterstedt"}) is None
    assert title_text({"dates": None, "role": None, "forenames": "Axel von"}) is None


def test_only_person_headings():
    p = {"dates": "1650-1710", "role": "överste", "forenames": "Johan", "guide": False}
    assert card_titles(p, "person") == ["överste"]
    assert card_titles(p, "place") == []


def test_merge_variants():
    counts = Counter({"kyrkoherde": 120, "kyrkoberde": 1, "president": 230, "resident": 2,
                      "lärare": 50, "lärarinna": 8, "statssekreterare": 88, "stadssekreterare": 1})
    assert merge_variants(counts) == {"kyrkoberde": "kyrkoherde"}


def test_titular():
    assert split_titles("tit. landshövding") == ["titulär landshövding"]
    assert split_titles("landsh") == ["landshövding"]


def test_more_nationalities():
    assert split_titles("fra. förf") == ["författare"]
    assert split_titles("spa. förf") == ["författare"]
    assert split_titles("chilensk förf") == ["författare"]
    assert split_titles("chilensl förf") == ["författare"]
    assert split_titles("fra kommissarie") == ["kommissarie"]
    assert split_titles("fr.-sv. målare") == ["målare"]
    assert split_titles("vä.ty. politiker") == ["politiker"]
    assert split_titles("tj.-slov:s president") == ["president"]
    assert split_titles("svensknorsk konung") == ["konung"]
    assert split_titles("franska") == []
    # not nationalities
    assert split_titles("framgifven") == ["framgifven"]
    assert split_titles("vice landshövding") == ["vice landshövding"]


def test_second_person_after_och():
    # 03-0160: "Barbier, Jules (1825-1901) och Barbier, Pierre författare"
    assert split_titles("och Barbi er, Pierre författare") == []
    assert split_titles("skald och professor") == ["skald", "professor"]


def test_female_forms_are_not_nationalities():
    for t in ("hushållerska", "sångerska", "sjuksköterska", "skådespelerska", "majorska"):
        assert split_titles(t) == [t]
    assert split_titles("svenska") == []
    assert split_titles("polska") == []


def test_och_before_an_institution():
    assert split_titles("landshövding, pres. i Åbo o. Svea hovrätt, rikskammarråd") == [
        "landshövding", "president", "rikskammarråd"]
