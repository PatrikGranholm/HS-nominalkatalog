# Persons and the Person filter

How person names get from the card text to the Person filter in the web app, and where to change the rules.
Figures are from the full catalogue as of 2026-11-01.

```
pipeline/ner.py ──────────► pipeline/names.py ───────────────────────► web/src/facets.ts, main.ts
KB-BERT NER on heading      mentioned_names: PER entities, cleaned     Person section in the filter
and body (data/ner/)        person_key: one form per person            panel, top 15 + name search
                            (card JSON "persons", search.json "p")
```

The card shows the mentioned names as NER found them ("Nämnda personer", search field `n`). The Person filter
uses the normalized form, one value per person.

## 1. Mentioned names (`mentioned_names`)

PER entities from the description and the "Se:" references with a score of at least 0.8, without the card's own
heading person. Dropped:

- catalogue words and non-persons: `NOT_NAMES` (`Fol`, `Guds`, `Heraldik`, …), and names containing `Saml` or
  `Landslag` (`NOT_NAME_RE`)
- a name followed by a shelfmark or a law, `NOT_PERSON_AFTER`: `Rålamb. saml. Fol. 134`, `Rålamb. 4:o N:o 108`,
  `Magnus Erikssons landslag`. Without this, "Rålamb" was the second most frequent "person".
- a lone forename (`Carl`, `Nils`), and initials

`merge_inverted` joins `Ahnlund` + `Nils` into `Ahnlund, Nils`. It does this only when the part after the comma
consists of forenames, initials or particles; before, a list such as `Olof Lindström, Anders Åkelund, Anders
Dahlström` became one name.

## 2. One form per person (`person_key`)

The person headings of the catalogue (`Persons`, built in `build.catalogue_stats`) are the authority. A name is
written as `Surname, Forenames` and matched against it:

| written | becomes | rule |
|---|---|---|
| `Ellen Hagen` | `Hagen, Ellen Helga Lovisa` | inverted; the forenames match one heading |
| `Ahnlund, N` | `Ahnlund, Nils` | an initial or abbreviation (`Aug.`) matches one heading |
| `Erik Lindegrens` | `Lindegren, Johan Erik` | genitive -s dropped when the catalogue knows the name without it |
| `Axel von Fersen` | `Fersen, Axel von` | von, af, av after the forenames; de, la, du belong to the surname |
| `Carl XII`, `Karl XII:s` | `Karl XII` | spelling folded for matching (`spelling`): c/k, ph/f/v, w/v, ch/k |
| `Strindberg` | `Strindberg, August` | a surname alone, when one person has nine in ten of its heading cards |
| `Per Erik Wahlund` | `Wahlund, Per Erik` | no heading: the name in catalogue form |

Headings for one surname are grouped as one person when:

- their forenames are the same after spelling folding: `Carl Michael` and `Carl Mikael`
- the forenames are a subset of the only wider form found on two or more cards: `Strindberg, August` and
  `Strindberg, Johan August`
- a heading found on a single card has a narrower form that is more frequent. That covers title words the parser
  took for forenames: `Strindberg, August Kopiebok` goes with `Strindberg, August`.

The group is named by its most frequent heading.

Each card's values (`persons`) are its heading person, when the heading type is person, followed by the
mentioned persons.

Result: 53,580 values on 29,814 cards, 21,722 distinct persons. Of the mentioned names, 57% resolve to a heading
person. The rest are persons without a card of their own, surnames shared by several persons (`Dahlgren`,
`Josephson`), and some remaining NER noise in the long tail.

Tests: `pipeline/tests/test_names.py`. After changing a rule, rebuild with `.venv/bin/python -m pipeline.build`
(no need to run NER again).

## 3. The filter (`web/src/facets.ts`, `web/src/main.ts`)

"Person" is the last section of the filter panel and starts closed, since over the whole catalogue it is long and
led by `Ahnlund, Nils`. When opened it shows the 15 persons with the most hits and a search box for the rest
(prefix match on any word of the name). A chosen person is always shown, and opens the section.

In the URL, chosen persons are separated by `;` (`person=Ahnlund, Nils;Strindberg, August`), since the values
contain commas.

## 4. Authority links (`pipeline/authority.py`)

Heading persons with exact life years are linked to Libris authority records and Wikidata. The card shows the links
in an "Auktoritet" row (Libris, Wikidata, SBL, VIAF), and in brackets after linked names under "Nämnda personer".

**Identities.** A heading person counts when `birth_death()` in `pipeline/years.py` gives both years: `1740-1795`,
`1642-98` or `f.1743,d.1820`. Approximate or partial dates (`omkr.`, `c:a`, `1849-`, `-1609`, `1678-1755/1771`) give
none. The identity is `"{person key}|{birth}|{death}"`. That is 4,709 identities on 9,297 cards.

**Matching.** A record is accepted only when exactly one candidate has the same surname (or `name`, for royals), all
the heading's forenames, and the same birth and death years.

1. Libris: `find.jsonld?q=…&@type=Person`, first with the years in the query, then on the names alone. Variant
   forms in `hasVariant` with the same life span count, so `Ahlberg, Daniel` finds `Edelcreutz, Daniel`.
2. Wikidata, for what Libris didn't match: `wbsearchentities` on the full name and on the surname, then birth
   (P569) and death (P570) years of the humans (P31 Q5) whose label fits.
3. Enrichment: Libris ids are turned into QIDs with `haswbstatement:P5587=…`, and the Wikidata records give SBL
   (P3217), VIAF (P214) and ISNI (P213).

The Wikidata Query Service is not used: it was rate-limited to one request a minute during the run. Wikidata also
throttles requests without contact details in the User-Agent, so `WIKIDATA_AGENT` carries the repo URL.

**Result** (2026-12-15): 2,471 of 4,709 identities linked, 1,853 via Libris and 618 via Wikidata. 2,277 have a QID,
1,211 an SBL id, 1,917 a VIAF id. In a hand check of 30 random links from boxes 1–2, all 30 were right. Most
unmatched persons are simply in neither source.

**From identities to cards** (`Authorities` in `pipeline/authority.py`, used by `pipeline/build.py`). A person key
gets key-level links when all its linked identities are the same record, and any unlinked identity is within two
years of it (an OCR variant such as `1849-1913` for `1849-1912`). Key-level links go to the key's undated headings
and to mentioned names that resolve to it through `person_key`. Keys with two different persons, such as `Kristina`,
get none. Altogether 9,298 cards have a linked heading person and 4,194 cards at least one linked mentioned name.

**Overrides.** `data/authority/overrides.json` maps an identity to `null` to drop its link, or to an object
(`{"libris": "…", "wikidata": "Q…"}`) to set it. Overrides are applied last, at build time.

**Rerun.** `.venv/bin/python -m pipeline.authority [--box 1-2] [--force] [--workers 4]`, then
`.venv/bin/python -m pipeline.build`. Raw responses are cached in `cache/authority/` (not committed), so a rerun only
asks for identities it hasn't seen; `--force` asks again. A full run from an empty cache takes about an hour. Results
go to `data/authority/persons.json`, which is committed. Tests: `pipeline/tests/test_authority.py`.
