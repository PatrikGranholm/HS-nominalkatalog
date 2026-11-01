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
