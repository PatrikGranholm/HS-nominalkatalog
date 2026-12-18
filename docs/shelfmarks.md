# Shelfmarks and the filter panel

How shelfmarks (signa) get from the OCR text to the Signum filter in the web app,
and where to change the rules. Figures are from the full catalogue as of 2026-10-16.

```
OCR text ──► pipeline/parse.py ──────────────► web/src/facets.ts ──────────────► web/src/main.ts
             finds the shelfmarks on a card    normalizes each one and keeps     draws the panel:
             (card JSON "shelfmarks",          only KB's forms (whitelist)       class → series → volume
             search.json "m")
```

The card itself always shows the shelfmarks as parsed. The whitelist only decides which ones become
filter values.

## 1. Finding shelfmarks (`pipeline/parse.py`)

A card's shelfmarks come from four places:

| where | example | rule |
|---|---|---|
| after `i:` | `i: Vt. 128:1` | `SHELF_RE`, takes anything after `i:` |
| above the heading, usually top right | `* D.183.` | `is_corner_shelfmark` |
| a block of its own below the description | `D 1020 c`, `F.l.9:2.` | `SHELF_ONLY_RE` |
| at the end of a block, after the work | `… riksd. 1812. D.1059:3` | `END_SHELF_RE` |

Lists such as `D. 1034, 1035` are split into one shelfmark each (`split_shelf_list`).

Cleanup and exclusions:

- **The l of F.l., H.l., I.l. and J.l.** is often read as `1` or `L` (`F.1.9:2`, `I. L. 24`). `clean()` writes it
  as `l` (`SERIES_L_RE`). This affects about 600 places in the card texts.
- **A corner mark on two lines** that the OCR read as two blocks is joined back into one: `E.S.` above
  `Osign. 20:3` becomes `E.S. Osign. 20:3` (`continues_corner`). This only applies when the first line has no
  number and the second is directly below it. A continuation number or year next to a shelfmark (`1.` and
  `I.a.7d:1-7`) stays apart.
- **Dotted sub-series** (`F.m. 30`, `I.b. 12`) are accepted in a block of their own and at the end of a block.
- **An item number in parentheses** may follow the shelfmark and is kept with it: `Engestr. B.III.2.19.(nr 13)`,
  `(N:o 11 & 16)`. Without this, about 1,130 Engestr. shelfmarks were missed.
- **Not shelfmarks:**
  - formats and dates: `1 Vol. 4:o`, `Jan. 1758`
  - "utan år": `U.å.`
  - a year after initials: `P.E. 1823`
  - a book in another archive: `Ant.-ark., bok E. 52`. This applies only after the word "bok" on its own;
    `stambok I. d. 2 a` is a real shelfmark.

Tests: `pipeline/tests/test_parse.py`. After changing the parser, rebuild the web data with
`.venv/bin/python -m pipeline.build`.

## 2. Normalizing (`shelfValues` in `web/src/facets.ts`)

Each parsed shelfmark gets zero or more facet values:

| value | meaning | example |
|---|---|---|
| `k:` | class: a letter, Ep, or a named class | `k:D`, `k:Ep`, `k:Engestr.`, `k:Autografsamlingen` |
| `s:` | series within the class | `s:D`, `s:Fl`, `s:Ep S` |
| `v:` | volume | `v:D 944`, `v:Ep S 53`, `v:Rål. 4:o 174a`, `v:Acc. 1982/73` |
| `c:` | entry under Samlingar (none on the cards so far) | `c:Til.` |

Before matching, these are removed from the start: a continuation number (`1. L.35`), `i:` or `i` with no colon,
`efter`, an asterisk, a raised `x`/`×`, and the OCR artefact `annotation "`.

Spelling variants then become one canonical form:

| typed / read as | normalized |
|---|---|
| `*A. 572`, `A.572`, `A 572` | `A 572` |
| `A.77 a` | `A 77a` |
| `I. t. 23`, `I.t.23`, `It 23` | `It 23` |
| `V.p.20`, `Vp. 20` | `Vp 20` |
| `I.S. 51`, `VÖ 16` (capital for the small letter) | `Is 51`, `Vö 16` |
| `L 69:190`, `L 97:4:2a` | `L 69`, `L 97` (the part after `:` is dropped) |
| `Ep. S. 12`, `Ep.S 12` | `Ep S 12` |
| `Engestr. B.III.2.19.(nr 13)` | `Engestr. B.III.2.19` |
| `E.S. Osign. 20:3` (E.S. is Engestr.) | `Engestr. Osign. 20` |
| `Rålamb. saml. 4:0, nr 152`, `Rål. 4:o 152`, `Rålamb. 4:o N:o 152` | `Rål. 4:o 152` |
| `Cod.Isl. papp. - Fol. nr.118` | `Isl. Papp. Fol. 118` |

## 3. The whitelist

A shelfmark only gets a facet value if its normalized form matches one of KB's forms. The starting point was this
pattern:

```
^(efter\s)?([A-X]|F[a-x]|I[a-x]|V[a-x]|(Isl.\s(Perg.|Papp.)\s(Fol.|4:o|8:o|12:o)\snr)|(Cod.\sOrient.)|Huseby
|Rål.\s(Fol.|4:o|8:o|12:o)|Til.\s(Esp.|Fr.|It.|Lat.|Ty.))\s\d{1,4}[a-z]?|Acc.\s\d{4}/\d{1,3}
|Engestr.\s([BC]\.(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})\.\d*\.\d*)|Osign.|SgKB Smirnoff
```

It was then extended with Ep, Vö, the H and J sub-series, Y, SgKB and Autografsamlingen, and E and G were removed.
The current rules:

| listed under | what counts | where in `facets.ts` |
|---|---|---|
| Signum, letters | `A`–`Y` except E and G | `SERIES_RE` |
| Signum, sub-series | `F`, `H`, `I`, `J` + `a`–`x`; `V` + `a`–`x` or `ö` | `SERIES_RE` |
| Signum, Ep | `Ep` + the writer's initial + number | `SERIES_RE` |
| Signum, before A | Autografsamlingen (and its OCR misspellings) | `SIGNUM_FIRST` |
| Signum, after Y | Isl., Engestr., Huseby, Rål., SgKB Smirnoff, SgKB, Acc. (in this order) | `NAMED_SIGNA` |
| Samlingar | Til., Cod. Orient., Osign. (no cards so far, so the section is hidden) | `NAMED` |

The volume number is 1–4 digits with an optional letter (`D 944`, `Vp 11d`).

To change the whitelist:
- **Add a letter or sub-series:** edit the character classes in `SERIES_RE`.
- **Add a named class to Signum:** add an entry to `NAMED_SIGNA` (after Y) or `SIGNUM_FIRST` (before A). Its
  position in the list is its position in the panel. Its function builds the volume name, and `null` means the
  class has no volumes (Autografsamlingen, SgKB).
- **Add an entry to Samlingar:** add it to `NAMED`.

No rebuild is needed; the dev server reloads.

**Coverage:** 29,836 of the 31,971 parsed shelfmarks get a value, on 29,169 of the 35,114 searchable cards. There
are 30 classes, 121 series and 9,015 volumes. The largest classes are Autografsamlingen (4,919 cards), V (4,763),
L (3,967), Engestr. (2,405), I (2,091) and D (1,417). Rål. has 713 cards in 382 volumes, Acc. 47 cards in 38.

## 4. The filter panel (`web/src/main.ts`)

- **Combining:** values within a facet combine with OR, facets with AND. Each count says how many cards choosing
  that value would give. With no search, the facets apply to the whole catalogue.
- **Hierarchy:** class → series → volume. The volumes of the series that is the letter itself (`D 944`) sit
  directly on the letter row. Ep is a class of its own, and its series are the writers' initials (`Ep S`, `Ep L`).
  A volume belongs to the longest class or series name it starts with. A class's series are listed in alphabetical
  order (Fa, Fb, Fc …), its volumes by the chosen order below.
- **Volume lists** are built only when opened, so the panel stays at a few hundred rows. Each shows 20 volumes,
  plus any selected ones beyond that.
- **Search box:** lists with more than 20 volumes get one. It matches the start of any part of the name: `118`
  finds `Isl. Papp. Fol. 118`, and `B.III.2` finds Engestr. B.III.2.1 to B.III.2.19.
- **Order:** *Antal* (most cards first) or *Nummer* (natural order: `D 3`, `D 3a`, `D 4`). In Nummer order, roman
  numerals sort by value (B.IV < B.V < B.IX < B.X), and search results are always in this order. The choice applies
  to all lists and is kept in `localStorage` (`facets-volume-order`).
- **Selecting:** a selected volume is in the URL, e.g. `#signum=v:D+944`. Selecting both a class and one of its
  volumes gives the whole class (OR), and the class row isn't marked when only a volume is selected.

## 5. Known gaps

- **Shelfmark mid-block:** a shelfmark followed by more text in the same block (`F.l.9:3. bl.75.`) is not found.
- **Ep with no initial or a misread one:** 25 such shelfmarks get no value. Most have no initial (`Ep. 2`), a few
  have a zero for it (`Ep. 0 6`, O or Ö?), and the rest are odd forms like `Ep.a.8`.
- **What is left:** the shelfmarks that still get no value, about 2% of them, are listed by kind in
  [shelfmarks-remaining.md](shelfmarks-remaining.md), with the card numbers.
- **Possible noise:** the H and J sub-series accept any letter `a`–`x`, so a few one-card series such as Ho, Ja
  and Jt may be OCR errors. The single letter O (4 cards) is also doubtful.
- **Corrections by hand:** `data/corrections/shelfmarks.json` changes a card's shelfmark as parsed to the right one,
  or to `null` when it is none, with a note on why (see `pipeline/corrections.py`). The first ones remove the
  series F, V and W, which KB doesn't have: OCR errors (`F11.9:4` for F.l.9:4, `F. 31` for a handwritten T. 31,
  `V 97` for Vt 97), typos on the card (`V. 128` for Vt. 128, `F. 89`, most likely Fb 9) and two years read as
  shelfmarks (`Verser till W. 1722`). Each correction says where the error is,
  `"cause": "ocr"` (the card is right, the OCR misread it) or `"card"` (the card is wrong). The card shows the
  corrected shelfmark with what was read, "(tolkat som II 16a)", or what the card has, "(på kortet: F. 89)".
- **E:** if E is put back on the whitelist, its series list would also pick up Ep's initials, because the panel
  matches series by prefix.
- **Series mark after a title:** after "i:", a reference that ends in a shelfmark gives that shelfmark
  (`parse.shelfmarks_of_reference`): `Tilas, … saml. 3. M.23:3` is M.23:3, `Utläggning och övers. av Den heliga
  skrift, s. 390-406. = A. 1` is A. 1 (also with the OCR's `A. l`), and `… Lovisa Ulrika. D. 934, D. 934 a` gives
  both. Marks in the middle of a long reference (`… M.23. " : Cronholm, … M.110. …`) are still missed.
- **Rålamb:** a line ending in a Rålamb shelfmark gives it (`parse.ral_shelfmarks`): `Rålamb. Fol. N:o 94.`,
  `= Rålamb. 4:0., nr.50.`, and one per number in `Rålamb. 4:o N:o 59,65` or `… 23,24a,105-125b` (a range stays
  one shelfmark and is filed under its first number).
- **Spaced volume numbers:** a volume number spaced out by the typewriter, `L 1 1 c:1-4`, is joined to
  `L 11 c:1-4` (`parse.join_spaced_digits`). Only when the number right after the series is a run of single digits:
  `Vp 11d:1992/93:8 2 vol` stays as it is.
- **1 for l, undotted:** the I sub-series go by the creator's surname (Ljungquist in I l), and the OCR often
  reads that l as 1. A lone 1 between F, H, I or J and the volume number is the l: `I 1 21 k` is `I l 21 k`
  (eight cards). The dotted form (`I.1.32`) is fixed in the text by `SERIES_L_RE`. `II 16a` (28-0338, Lindblad),
  which could be I l or Ii, is corrected by hand to `Il 16a`.
- **Named series have no middle level:** Engestr. (849 volumes) and Rål. are flat lists. Engestr. could be grouped
  by B/C and roman numeral.
