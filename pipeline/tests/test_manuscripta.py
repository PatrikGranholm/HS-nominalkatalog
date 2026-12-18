from pipeline.manuscripta import KB, manuscript

TEI = """<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc>
<publicationStmt><idno type="URI" subtype="Manuscripta">https://www.manuscripta.se/ms/{id}</idno></publicationStmt>
<sourceDesc><msDesc><msIdentifier>
<repository ref="{repo}">Library</repository><idno type="shelfmark">{shelfmark}</idno>
</msIdentifier></msDesc></sourceDesc></fileDesc></teiHeader></TEI>"""


def write(tmp_path, id, repo, shelfmark):
    path = tmp_path / f"{id}.xml"
    path.write_text(TEI.format(id=id, repo=repo, shelfmark=shelfmark), encoding="utf-8")
    return path


def test_kb_manuscripts_and_those_given_away_under_kbs_shelfmark(tmp_path):
    assert manuscript(write(tmp_path, 100225, KB, "A 49")) == \
        {"shelfmark": "A 49", "url": "https://www.manuscripta.se/ms/100225"}
    faroe = "https://www.manuscripta.se/place/100340"
    assert manuscript(write(tmp_path, 101293, faroe, "Kongsbókin (Isl. perg. 4:o 33)")) == \
        {"shelfmark": "Isl. perg. 4:o 33", "url": "https://www.manuscripta.se/ms/101293"}
    assert manuscript(write(tmp_path, 102569, faroe, "Ämbetsarkiv 2, A 1 a/31")) is None
