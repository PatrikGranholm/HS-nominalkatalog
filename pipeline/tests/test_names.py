from pipeline.names import Persons, card_persons, mentioned_names, merge_inverted, person_key

FORENAMES = {"Nils", "Anders", "Olof", "Ellen", "Erik", "Axel"}


def persons():
    p = Persons()
    for sur, fore in [("Ahnlund", "Nils"), ("Hagen", "Ellen Helga Lovisa, f. Wadström"), ("Hagen", "Lorentz"),
                      ("Lindegren", "Erik"), ("Karl XII", None), ("Karl XII", None), ("Carl XII", None),
                      ("Fersen", "Axel von"), ("Fersen", "Hans von"), ("Ulrika Eleonora d.y.", None), ("Kristina", "sv. drottning"),
                      ("Carlander", "C. M"), ("Gustaf III:s hof", None),
                      ("Strindberg. August", None), ("Strindberg", "Johan August"), ("Strindberg", "Johan August"),
                      ("Rålamb", "Claes"), ("Rålamb", "Claes"), ("Rålamb", "Claes Brorsson"), ("Rålamb", "Gustaf")]:
        p.add(sur, fore)
    return p


def test_merge_inverted_joins_only_forenames():
    text = "Ahnlund, Nils"
    ents = [["PER", "Ahnlund", 1.0, 0, 7], ["PER", "Nils", 1.0, 9, 13]]
    assert merge_inverted(text, ents, FORENAMES) == [["PER", "Ahnlund, Nils", 1.0, 0, 13]]
    text = "Olof Lindström, Anders Åkelund"
    ents = [["PER", "Olof Lindström", 1.0, 0, 14], ["PER", "Anders Åkelund", 1.0, 16, 30]]
    assert merge_inverted(text, ents, FORENAMES) == ents


def test_person_key_resolves_to_heading():
    p = persons()
    assert person_key("Ahnlund, Nils", p) == "Ahnlund, Nils"
    assert person_key("Ahnlund", p) == "Ahnlund, Nils"  # only one Ahnlund
    assert person_key("Ahnlund, N", p) == "Ahnlund, Nils"
    assert person_key("Ellen Hagen", p) == "Hagen, Ellen Helga Lovisa"
    assert person_key("Hagen", p) == "Hagen"  # two Hagens
    assert person_key("Erik Lindegrens", p) == "Lindegren, Erik"
    assert person_key("Axel von Fersen", p) == "Fersen, Axel von"
    # "Strindberg. August" is "Strindberg, August", one person with "Johan August"
    assert person_key("August Strindberg", p) == "Strindberg, Johan August"
    assert person_key("Strindberg", p) == "Strindberg, Johan August"
    assert person_key("Claes Rålamb", p) == "Rålamb, Claes"
    assert person_key("Rålamb", p) == "Rålamb"  # no one Rålamb has nine in ten cards


def test_person_key_rulers():
    p = persons()
    assert person_key("Carl XII", p) == "Karl XII"
    assert person_key("Karl XII : s", p) == "Karl XII"
    assert person_key("Ulrica Eleonora", p) == "Ulrika Eleonora"
    assert person_key("Gustaf V", p) == "Gustaf V"
    assert person_key("CARL XII", p) == "Karl XII"
    assert person_key("Karl XII:s", p) == "Karl XII"
    assert person_key("Kristina, Drottning", p) == "Kristina"


def test_person_key_unknown_names():
    p = persons()
    assert person_key("Per Erik Wahlund", p) == "Wahlund, Per Erik"
    assert person_key("Charlotta De Geer", p) == "De Geer, Charlotta"
    assert person_key("Axel Julius de la Gardie", p) == "de la Gardie, Axel Julius"
    assert "Gustaf" not in p  # a genitive heading is not a person
    assert "Carlander" not in p  # initials only


def test_mentioned_names_drops_non_persons():
    text = "Rålamb. saml. Fol. 134. Guds ord. Palmskölds Saml. Rålamb. 4:o N:o 108. Magnus Erikssons landslag"
    rec = {"heading": "Alander", "description": text, "see": []}
    body = [["PER", w, 1.0, text.index(w), text.index(w) + len(w)]
            for w in ["Rålamb", "Guds", "Palmskölds Saml", "Magnus Erikssons"]]
    body.append(["PER", "Rålamb", 1.0, 51, 57])
    assert mentioned_names(rec, body) == []


def test_card_persons():
    p = persons()
    rec = {"kind": "person", "surname": "Ahnlund", "forenames": "Nils"}
    assert card_persons(rec, ["Ahnlund, N", "Ellen Hagen"], p) == ["Ahnlund, Nils", "Hagen, Ellen Helga Lovisa"]


def test_mentioned_names_drops_title_word_after_author():
    text = "Samskr. m. Herodotos Grekiska historia. Geijers och Afzelius Svenska folkvisor. Intyg för Anders Friske"
    rec = {"heading": "Thukydides", "description": text, "see": []}
    body = [["PER", w, 1.0, text.index(w), text.index(w) + len(w)]
            for w in ["Herodotos Grekiska", "Afzelius Svenska", "Anders Friske"]]
    assert mentioned_names(rec, body) == ["Herodotos", "Afzelius", "Anders Friske"]


def test_card_persons_takes_the_headings_other_persons():
    rec = {"kind": "person", "surname": "Barbier", "forenames": "Jules", "others": ["Barbier, Pierre"]}
    assert card_persons(rec, [], Persons()) == ["Barbier, Jules", "Barbier, Pierre"]
