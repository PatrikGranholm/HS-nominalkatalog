"""Authority links for the catalogue's person headings: Libris XL, then Wikidata.

A heading person is identified by name and exact life years, "Bellman, Carl
Michael|1740|1795": the Person facet groups by name only, and some names
stand for several persons ("Kristina", two queens). An identity is linked only
when surname, forenames and both years agree with exactly one record:

  1. Libris XL (KB's authority file): https://libris.kb.se/find.jsonld, the
     record and its variant name forms (royals: "name", "hasVariant").
  2. Wikidata, for identities Libris has no match for: humans found by name
     with the same birth and death year.
  3. Wikidata, for every match: QID, Libris id, VIAF, SBL and ISNI.

Wikidata is asked through its API (www.wikidata.org/w/api.php), not the query
service, which rate-limits hard (1 request a minute during outages).

Results go to data/authority/persons.json, every identity with its links or
null. data/authority/overrides.json changes them by hand: an identity mapped
to null drops its link, to an object sets it. Raw responses are cached in
cache/authority/, so a rerun only asks for what it hasn't seen.

  python -m pipeline.authority [--box 1-2] [--force]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from pipeline.kbapi import CACHE, DATA, KBClient, box_selection, load_cards, read_json, write_json
from pipeline.names import fore_keys, person_key, spelling, split_name
from pipeline.years import birth_death

LIBRIS_FIND = "https://libris.kb.se/find.jsonld"
WD_API = "https://www.wikidata.org/w/api.php"
OUT = DATA / "authority" / "persons.json"
OVERRIDES = DATA / "authority" / "overrides.json"
CACHE_DIR = CACHE / "authority"
LINK_FIELDS = ("libris", "wikidata", "sbl", "viaf", "isni")
WIKIDATA_AGENT = "HS-nominalkatalog-authority/0.1 (+https://github.com/patrikgranholm/HS-nominalkatalog)"


# ---------- identities ----------

def identity(rec: dict) -> str | None:
    """'Surname, Forenames|birth|death' of a card's heading person, when the
    heading gives both years exactly."""
    if rec.get("kind") != "person" or not rec.get("persons") or not (bd := birth_death(rec.get("dates"))):
        return None
    return f"{rec['persons'][0]}|{bd[0]}|{bd[1]}"


def parse_identity(ident: str) -> tuple[str, str, int, int]:
    """Surname, forenames, birth, death."""
    name, birth, death = ident.rsplit("|", 2)
    sur, _, fore = name.partition(",")
    return sur.strip(), fore.strip(), int(birth), int(death)


# ---------- matching ----------

def life_span(s: str | None) -> tuple[int, int] | None:
    """Birth and death year of an authority's lifeSpan: "1740-1795", "1642-98"."""
    m = re.fullmatch(r"\s*(\d{3,4})\s*[-–]\s*(\d{2,4})\s*", s or "")
    if not m:
        return None
    a = int(m[1])
    b = int(m[2]) if len(m[2]) >= len(m[1]) else int(m[1][: len(m[1]) - len(m[2])] + m[2])
    return a, b


def key(s: str) -> str:
    """spelling(), with ä/æ as ae and ö/ø as oe: "Aakjaer" is "Aakjær"."""
    return spelling(s).replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")


def keys(words: str) -> set[str]:
    return {key(w) for w in re.split(r"[\s-]+", words) if w}


def name_matches(sur: str, fore: str, family: str | None, given: str | None, name: str | None) -> bool:
    """Does one name form of a record fit the heading? The surname must be the
    same and the heading's full forenames among the record's, both after
    spelling(). A heading without forenames ("Kristina", "Wilhelm") matches a
    record's plain name."""
    full = {key(w) for w in fore.split() if spelling(w) in fore_keys(fore)[0]}
    if family:
        return key(family) == key(sur) and full <= keys(given or "")
    if name and not fore:
        return key(name) == key(sur)
    if name and fore:  # a full name as one string: "Johan Gabriel Oxenstierna"
        s, f = split_name(name)
        return key(s) == key(sur) and full <= keys(f)
    return False


def libris_id(item: dict) -> str | None:
    m = re.match(r"https://libris\.kb\.se/([^/#]+)#it$", item.get("@id") or "")
    return m[1] if m else None


def libris_forms(item: dict) -> list[dict]:
    """The record's own name form and its variants with the same life span."""
    forms = [item]
    for v in item.get("hasVariant") or []:
        if isinstance(v, dict) and v.get("@type") == "Person" and v.get("lifeSpan", item.get("lifeSpan")) == item.get("lifeSpan"):
            forms.append(v)
    return forms


def pick_libris(items: list[dict], sur: str, fore: str, birth: int, death: int) -> str | None:
    """The Libris id of the one record that fits the identity, or None."""
    ids = set()
    for it in items:
        if it.get("@type") != "Person" or life_span(it.get("lifeSpan")) != (birth, death):
            continue
        if any(name_matches(sur, fore, f.get("familyName"), f.get("givenName"), f.get("name")) for f in libris_forms(it)):
            if i := libris_id(it):
                ids.add(i)
    return ids.pop() if len(ids) == 1 else None


def pick_wikidata(rows: list[dict], sur: str, fore: str) -> str | None:
    """The QID of the one human whose label fits, among rows already limited to
    the identity's birth and death year: {"item": "Q477283", "label": "Carl
    Gustaf Dücker"}."""
    qids = {r["item"] for r in rows if label_fits(r.get("label") or "", sur, fore)}
    return qids.pop() if len(qids) == 1 else None


def label_fits(label: str, sur: str, fore: str) -> bool:
    """Does a Wikidata label name the heading person? "Carl Gustaf Dücker",
    "Dücker, Carl Gustaf"; a plain name for a heading without forenames."""
    if not fore and key(label) == key(sur):  # "Kristina", "Karl XII"
        return True
    s, f = split_name(label)
    return bool(f) and name_matches(sur, fore, s, f, None)


# ---------- requests, cached ----------

@dataclass
class Fetcher:
    force: bool = False
    kb: KBClient = field(default_factory=lambda: KBClient(min_interval=0.5))
    wd_client: KBClient = field(default_factory=lambda: KBClient(min_interval=0.5))
    asked: Counter = field(default_factory=Counter)

    def __post_init__(self) -> None:
        self.wd_client.http.headers["User-Agent"] = WIKIDATA_AGENT

    def cached(self, kind: str, key: str, fetch):
        path = CACHE_DIR / kind / f"{hashlib.sha1(key.encode()).hexdigest()}.json"
        if path.exists() and not self.force:
            return read_json(path)
        self.asked[kind] += 1
        data = fetch()
        write_json(path, data, indent=None)
        return data

    def libris(self, q: str, limit: int) -> list[dict]:
        def fetch():
            res = self.kb.get_json(LIBRIS_FIND, params={"q": q, "@type": "Person", "_limit": limit},
                                   headers={"Accept": "application/ld+json"})
            # keep what matching needs
            keep = ("@id", "@type", "name", "givenName", "familyName", "lifeSpan", "hasVariant")
            return [{k: it[k] for k in keep if k in it} for it in res.get("items", [])]
        return self.cached("libris", f"{q}|{limit}", fetch)

    def wd(self, **params) -> dict:
        params = {**params, "format": "json"}
        return self.cached("wikidata", json.dumps(params, sort_keys=True), lambda: self.wd_fetch(params))

    def wd_fetch(self, params: dict, tries: int = 5, wait: float = 10.0) -> dict:
        """A Wikidata answer, never an error: the API reports "too busy" in a
        200 response, which must not be cached as the answer."""
        for n in range(tries):
            res = self.wd_client.get_json(WD_API, params=params)
            if "error" not in res:
                return res
            if n + 1 < tries:
                time.sleep(wait * (n + 1))
        raise RuntimeError(f"Wikidata: {res['error'].get('code')}: {res['error'].get('info')}")

    def wd_entities(self, ids: list[str]) -> dict[str, dict]:
        """Labels and claims of up to 50 items, trimmed to what we use."""
        out = {}
        for i in range(0, len(ids), 50):
            res = self.wd(action="wbgetentities", ids="|".join(ids[i:i + 50]), props="labels|claims", languages="sv|en")
            for qid, e in res.get("entities", {}).items():
                out[qid] = {"labels": [v["value"] for v in e.get("labels", {}).values()],
                            **{p: claim_values(e, p) for p in ("P31", "P569", "P570", "P5587", "P214", "P3217", "P213")}}
        return out


def claim_values(entity: dict, prop: str) -> list[str]:
    """The values of a property: item ids, strings, or the time of a date."""
    out = []
    for c in entity.get("claims", {}).get(prop, []):
        v = (c.get("mainsnak", {}).get("datavalue") or {}).get("value")
        if isinstance(v, dict):
            v = v.get("id") or v.get("time")
        if isinstance(v, str):
            out.append(v)
    return out


def year(time: str) -> int | None:
    """+1663-01-01T00:00:00Z -> 1663."""
    m = re.match(r"\+(\d{3,4})-", time)
    return int(m[1]) if m else None


def wikidata_rows(entities: dict[str, dict], birth: int, death: int) -> list[dict]:
    """Humans born and died in the identity's years, one row per label."""
    rows = []
    for qid, e in entities.items():
        if "Q5" in e["P31"] and birth in map(year, e["P569"]) and death in map(year, e["P570"]):
            rows += [{"item": qid, "label": label} for label in e["labels"]]
    return rows


# ---------- the run ----------

def match(ident: str, fetch: Fetcher) -> dict | None:
    sur, fore, birth, death = parse_identity(ident)
    names = f"{sur} {fore}".strip()
    items = fetch.libris(f"{names} {birth}-{death}", 20) or fetch.libris(names, 100)
    if lid := pick_libris(items, sur, fore, birth, death):
        return {"libris": lid, "via": "libris"}
    # Wikidata: the name as people write it ("Carl Gustaf Dücker"), then the surname
    for search in dict.fromkeys([f"{fore} {sur}".strip(), sur]):
        found = fetch.wd(action="wbsearchentities", search=search, language="sv", type="item", limit=50)
        # full records only for hits whose label or matched alias fits the name
        ids = [r["id"] for r in found.get("search", [])
               if any(label_fits(t, sur, fore) for t in (r.get("label") or "", (r.get("match") or {}).get("text") or ""))]
        if qid := pick_wikidata(wikidata_rows(fetch.wd_entities(ids), birth, death), sur, fore):
            return {"wikidata": qid, "via": "wikidata"}
    return None


def enrich(links: dict[str, dict | None], fetch: Fetcher, batch: int = 40) -> None:
    """Add Wikidata, Libris, VIAF, SBL and ISNI to the matched identities."""
    found = [v for v in links.values() if v]
    libris = sorted({v["libris"] for v in found if v.get("libris")})
    qids = {v["wikidata"] for v in found if v.get("wikidata")}
    for i in range(0, len(libris), batch):  # Libris id -> item, by the item's P5587
        terms = "|".join(f"P5587={x}" for x in libris[i:i + batch])
        res = fetch.wd(action="query", list="search", srsearch=f'haswbstatement:"{terms}"', srlimit=batch * 2)
        qids |= {h["title"] for h in res.get("query", {}).get("search", [])}
    entities = fetch.wd_entities(sorted(qids))
    by_libris = {lid: qid for qid, e in entities.items() for lid in e["P5587"]}
    for v in found:
        qid = by_libris.get(v.get("libris")) or v.get("wikidata")
        e = entities.get(qid or "")
        if not e:
            continue
        v.setdefault("wikidata", qid)
        for k, prop in (("libris", "P5587"), ("viaf", "P214"), ("sbl", "P3217"), ("isni", "P213")):
            if e[prop]:
                v.setdefault(k, e[prop][0])


def collect_identities(boxes: list[int], tag: str) -> Counter:
    """Identities of the heading persons in the given boxes, with their card counts."""
    from pipeline.build import catalogue_stats, card_record  # build imports this module
    from pipeline.ner import load_ner
    from pipeline.ocr import load_ocr

    forenames, _, persons, _ = catalogue_stats(tag)
    out: Counter = Counter()
    for b in boxes:
        ner = load_ner(tag, b)
        for card in load_cards(b):
            rec = card_record(card, load_ocr(tag, card), ner.get(card["id"]), forenames, persons)
            if ident := identity(rec):
                out[ident] += 1
    return out


def main() -> None:
    from pipeline.build import DEFAULT_TAG

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--box", default="all")
    ap.add_argument("--tag", default=DEFAULT_TAG, help="OCR result set (folder under data/ocr/)")
    ap.add_argument("--force", action="store_true", help="ask again instead of using cache/authority/")
    ap.add_argument("--workers", type=int, default=4, help="persons looked up at once (each host stays throttled)")
    args = ap.parse_args()

    idents = collect_identities(box_selection(args.box), args.tag)
    print(f"{len(idents)} identities on {sum(idents.values())} cards", flush=True)
    links: dict[str, dict | None] = read_json(OUT) if OUT.exists() else {}
    fetch = Fetcher(force=args.force)
    todo = sorted(idents)
    with ThreadPoolExecutor(args.workers) as pool:
        results = pool.map(lambda i: match(i, fetch), todo)
        for n, (ident, link) in enumerate(zip(todo, results), 1):
            links[ident] = link
            if n % 100 == 0:
                print(f"  {n}/{len(idents)} ({dict(fetch.asked)} requests)", flush=True)
                write_json(OUT, dict(sorted(links.items())))
    enrich(links, fetch)
    write_json(OUT, dict(sorted(links.items())))

    via = Counter((links[i] or {}).get("via", "none") for i in idents)
    cards = Counter()
    for i, n in idents.items():
        cards[(links[i] or {}).get("via", "none")] += n
    print(f"matched: Libris {via['libris']}, Wikidata {via['wikidata']}, none {via['none']} "
          f"(cards: {dict(cards)}); requests {dict(fetch.asked)}")


# ---------- used by the build ----------

class Authorities:
    """The links for card records: by identity, and by person key where all of
    a key's dated identities are one person."""

    def __init__(self, links: dict[str, dict | None] | None = None, overrides: dict[str, dict | None] | None = None):
        self.links = {**(links or {}), **(overrides or {})}
        self.by_person = person_links(self.links)

    @classmethod
    def load(cls) -> "Authorities":
        return cls(read_json(OUT) if OUT.exists() else {}, read_json(OVERRIDES) if OVERRIDES.exists() else {})

    def heading(self, rec: dict) -> dict | None:
        """The heading person's links: its own identity's, or else its key's."""
        ident = identity(rec)
        if ident and (link := self.links.get(ident)):
            return public(link)
        if rec.get("kind") == "person" and rec.get("persons"):
            return self.by_person.get(rec["persons"][0])
        return None

    def mentions(self, rec: dict, persons) -> dict[str, dict]:
        """Links of the mentioned names whose person key is linked."""
        out = {}
        for name in rec.get("mentions") or []:
            if link := self.by_person.get(person_key(name, persons)):
                out[name] = link
        return out


def public(link: dict) -> dict:
    return {k: link[k] for k in LINK_FIELDS if link.get(k)}


def same(a: dict, b: dict) -> bool:
    return any(a.get(k) and a.get(k) == b.get(k) for k in ("libris", "wikidata"))


def person_links(links: dict[str, dict | None]) -> dict[str, dict]:
    """Person key -> links, where the key's dated identities are one linked
    person. Unlinked identities whose years are each within two of the linked
    one are taken for OCR variants of it ("1849-1913" for "1849-1912"); any
    other dated identity means the key may stand for several persons."""
    by_key: dict[str, list[tuple[int, int, dict | None]]] = defaultdict(list)
    for ident, link in links.items():
        name, birth, death = ident.rsplit("|", 2)
        by_key[name].append((int(birth), int(death), link))
    out = {}
    for key, idents in by_key.items():
        linked = [x for x in idents if x[2]]
        if not linked or any(not same(linked[0][2], x[2]) for x in linked):
            continue
        ref = linked[0]
        if all(x[2] or (abs(x[0] - ref[0]) <= 2 and abs(x[1] - ref[1]) <= 2) for x in idents):
            out[key] = public(ref[2])
    return out


if __name__ == "__main__":
    main()
