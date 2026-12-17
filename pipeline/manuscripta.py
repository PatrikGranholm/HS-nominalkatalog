"""KB's manuscripts in manuscripta.se, from a dump of its database.

Reads the TEI files of the dump (msDescs/*.xml) and keeps the manuscripts held
by KB (repository place/100040): shelfmark and manuscripta.se URL. The result,
data/links/manuscripta.json, is committed, so the build does not need the dump.

  python -m pipeline.manuscripta [--source ../manuscripta/data/msDescs]
"""

from __future__ import annotations

import argparse
from pathlib import Path
from xml.etree import ElementTree as ET

from pipeline.kbapi import ROOT, write_json
from pipeline.links import MANUSCRIPTA

TEI = {"t": "http://www.tei-c.org/ns/1.0"}
KB = "https://www.manuscripta.se/place/100040"
SOURCE = ROOT.parent / "manuscripta" / "data" / "msDescs"


def manuscript(path: Path) -> dict | None:
    """{"shelfmark", "url"} of a KB manuscript, or None."""
    root = ET.parse(path).getroot()
    ident = root.find(".//t:msDesc/t:msIdentifier", TEI)
    if ident is None:
        return None
    repo = ident.find("t:repository", TEI)
    shelfmark = ident.find("t:idno[@type='shelfmark']", TEI)
    url = root.find(".//t:publicationStmt/t:idno[@subtype='Manuscripta']", TEI)
    if repo is None or repo.get("ref") != KB or shelfmark is None or url is None:
        return None
    return {"shelfmark": " ".join(shelfmark.text.split()), "url": url.text.strip()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", type=Path, default=SOURCE, help="folder of the dump's msDesc files")
    args = ap.parse_args()
    found = [m for p in sorted(args.source.glob("*.xml")) if (m := manuscript(p))]
    found.sort(key=lambda m: m["url"])
    write_json(MANUSCRIPTA, found)
    print(f"{len(found)} manuscripts at KB")


if __name__ == "__main__":
    main()
