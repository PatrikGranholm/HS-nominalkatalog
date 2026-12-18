# Shelfmarks and the filter panel

How shelfmarks (signa) get from the OCR text to the Signum filter in the web app,
and where to change the rules. Figures are from the full catalogue as of 2026-12-18.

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
| after `I:` at the start of a line | `I: A. 148, bl. 0.` | `SHELF_CAP_RE`, not when a line starts with `II:` (then I is the first of numbered volumes) |
| above the heading, usually top right | `* D.183.` | `is_corner_shelfmark` |
| a block of its own below the description | `D 1020 c`, `F.l.9:2.`, `Y 108:1-4` | `SHELF_ONLY_RE` |
| at the end of a block, after the work | `… riksd. 1812. D.1059:3` | `END_SHELF_RE` |
| an Icelandic manuscript anywhere in the text | `Cod. Isl. Papp. 4:o., Nr 53` | `ISL_TEXT_RE`, not after `signum ` or `=` (07-0002 lists former C shelfmarks and their Isl. ones) |

Lists such as `D. 1034, 1035` are split into one shelfmark each (`split_shelf_list`). A collection and its
shelfmark after one `i:`, `Arvid Berghmans heraldiska samling. Y 105`, become two (`NAMED_SHELF_RE`, only after a
name ending in `samling` or `saml.`).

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
| `k:` | class: a letter, Ep, or a named class | `k:D`, `k:Ep`, `k:Engestr.`, `k:Autografsamlingen`, `k:Gamla samlingsbeteckningar` |
| `s:` | series within the class | `s:D`, `s:Fl`, `s:Ep S`, `s:LA` |
| `v:` | volume | `v:D 944`, `v:Ep S 53`, `v:Ep 4`, `v:Rål. 4:o 174a`, `v:Acc. 1982/73`, `v:LA 1` |

Before matching, these are removed from the start:
- a continuation number: `1. L.35`, `3 L.17.a-c` (never 0: `0. 31` is O 31)
- `i:` or `i` with no colon, `I :` before a capital (`I : : Vs. 144:2`), a second `i` (`i: i Vt. 128`), and the
  OCR's `c` for it (`c * D.944`)
- notes: `efter`, `Låne-exp.`, `[L]:`, the OCR's `annotation "`, `red stamp "`, `logo "` and `signature "`
- marks: an asterisk (`*.D.792`), a raised `x`/`×`, `~`, `^`, `=`, an opening bracket (`[U 408] Tj.-rum`) and a
  stray `n` before Ep (`nEp.A.2b`)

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
| `Cod.Isl. papp. - Fol. nr.118`, `Isl. perg. nr 33 4:o` | `Isl. Papp. Fol. 118`, `Isl. Perg. 4:o 33` |
| `0. 31`, `Ep. 0 6` (zero for O) | `O 31`, `Ep O 6` |
| `s. 116`, `vf 12` (small letter for the series' capital) | `S 116`, `Vf 12` |
| `I a l a`, `Ep. L.l` (l for the number 1; not the series' l in `F.l. 9`) | `Ia 1a`, `Ep L 1` |
| `i:B: 190 b`, `I. j: 1 a`, `X,75`, `Vt,128:1` (colon or comma after the series) | `B 190b`, `Ij 1a`, `X 75`, `Vt 128` |
| `I Å:1` | `Iå 1` |
| `1982/124` (an accession without `Acc.`, years 1930–2029) | `Acc. 1982/124` |

**A title, then the shelfmark:** when nothing matches at the start, the end of the string is tried after `. `,
`, `, `- ` or `=`, for these series only: `x.`, `L`, `D.` with three digits, `B`, `V` with a sub-series, `vt.`,
`I.` with a sub-series, `i:U.` and `Engestr. Osign.`: `Polhem, Chr., Blandade skrifter ... x. 265:3` is X 265,
`Mittag-Lefflersamlingen, L233` is L 233. The list is short on purpose: `Peringsköld, Monumenta, D. 8` is a volume
in Uppsala, and Aschaneus's `F.b.5` may be another archive's.

## 3. The whitelist

A shelfmark only gets a facet value if its normalized form matches one of KB's forms. The starting point was this
pattern:

```
^(efter\s)?([A-X]|F[a-x]|I[a-x]|V[a-x]|(Isl.\s(Perg.|Papp.)\s(Fol.|4:o|8:o|12:o)\snr)|(Cod.\sOrient.)|Huseby
|Rål.\s(Fol.|4:o|8:o|12:o)|Til.\s(Esp.|Fr.|It.|Lat.|Ty.))\s\d{1,4}[a-z]?|Acc.\s\d{4}/\d{1,3}
|Engestr.\s([BC]\.(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})\.\d*\.\d*)|Osign.|SgKB Smirnoff
```

It was then extended with Ep, Vö, the H and J sub-series, Y, SgKB and Autografsamlingen, and E and G were removed.
Later rounds added the other autograph collections, more named classes and Gamla samlingsbeteckningar. All of Signum,
in the panel's order:

| place in Signum | what counts | volumes | where in `facets.ts` |
|---|---|---|---|
| before A | Autografsamlingen, Kempes autografsamling, Beskow-Dahlgrens autografsamling, Frits Läfflers autografsamling (also the OCR's `Löfflers`) | none: what follows is the writer | `SIGNUM_FIRST` |
| letters | `A`–`Y` except E and G; sub-series `F`, `H`, `I`, `J` + a small letter (`Fl`, `Iå`), `V` + `a`–`x` or `ö`, and `Sh` under S | `D 944`, `Vp 11d` | `SERIES_RE` |
| Ep | `Ep` + the writer's initial + number, or a number alone (`Ep. 4:1-4`) | `Ep S 53`, `Ep 4` | `SERIES_RE` |
| after Y, in this order | Cod. Orient. (also `Col. orient.`) | `Cod. Orient. 97` | `NAMED_SIGNA` |
| | Isl. | `Isl. Papp. Fol. 118` | |
| | Engestr. (also `E.S.`, `Engeströmska samlingen`, `von Engeström osign.`) | `Engestr. B.III.2.19`, `Engestr. Osign. 20` | |
| | Huseby | `Huseby 12` | |
| | Rål. | `Rål. 4:o 174a` | |
| | SgA, Carlheim-Gyllenskölds Strindbergsarkiv | `SgA 6`, `SgA Börjesson 18` | |
| | SgKB Smirnoff, SgKB | none | |
| | Sg osign. | `Sg osign. 5` | |
| | NS, the papers about Nelly Sachs, by accession | `NS 1974/98` | |
| | Acc. | `Acc. 1982/73` | |
| | Dep. (also `Depos.`) | `Dep. 111` | |
| | Sköldebrevssamlingen, by cabinet | `Sköldebrevssamlingen skåp 2` | |
| | MfH, microfilms | `MfH 712` | |
| last | Gamla samlingsbeteckningar: collections by their old designation, each a series | | `NAMED` |
| | Samf:s Pro fide et christianismo arkiv (now Acc. 2013/73) | `… arkiv 3` | |
| | LA, Frisinnade Landsföreningens arkiv (at Riksarkivet since 1990) | `LA 1` | |
| | Ellen Keys saml. (now L 41) | `Ellen Keys saml. 68` | |
| | Arvid Berghmans heraldiska samling, Biographica, Örnhielmiana, Lagerlöfsaml. | none | |
| | Brocmans samlingar, Eichhorn, Konsthist. saml., Lagergren, Saml. till Smålands hist. | `Brocmans samlingar 6` | |

A volume number is 1–4 digits with an optional letter. For a named class it is the first number: `MfH 451, 452 och
453` is MfH 451, `Ellen Keys saml. 66-78` is volume 66, `Samf:s Pro fide … 3:2:4` is volume 3. Til. and Osign. are
also in `NAMED` but on no card.

A class or series can have a description shown after its name: `CLASS_LABELS` (A Teologi, MfH Mikrofilm) and
`SERIES_LABELS` (LA Frisinnade Landsföreningens arkiv). The letters' subjects come from the department's own list of
its shelfmarks (*Handskriftssamlingen, signaturer m.m.*, 2014), where the letters A–M are the list's numbering:
A Teologi, B Juridik, C Danica, D Historia, E (Ep) Brevsamlingar, F Fornkunskap, G vacant, H Genealogi, I Biografi,
J Sällskap, K Danica (C and K both), L Enskilda arkiv, M Geografi, N Språkvetenskap, O Undervisning, P Filosofi,
Q Film, R Litteraturhistoria, S Skön konst, T Teater, U Bibliografi, V Vitterhet (the list says Klassiska författare), X Diverse, Y Heraldik.
The `signum:` suggestions also find a class by a word of its subject: `signum: teol` gives A Teologi.

To change the whitelist:
- **Add a letter or sub-series:** edit the character classes in `SERIES_RE`.
- **Add a named class to Signum:** add an entry to `NAMED_SIGNA` (after Y) or `SIGNUM_FIRST` (before A). Its
  position in the list is its position in the panel. Its function builds the volume name, and `null` or an empty
  name means no volume.
- **Add a collection to Gamla samlingsbeteckningar:** add it to `NAMED`. Its series is listed under that class
  only, not under the letter its name starts with (`COLLECTIONS`): LA is not a series of L.

No rebuild is needed; the dev server reloads. Before and after a change, run every shelfmark on the cards through
`shelfValues` and compare: a new rule should only add values, not change existing ones.

**Coverage:** 31,575 of the 32,272 parsed shelfmarks get a value, on 30,850 of the 35,114 searchable cards. There
are 41 classes, 139 series and 9,428 volumes. The largest classes are Autografsamlingen (4,936 cards), V (4,798),
L (4,046), Engestr. (2,434), I (2,201) and D (1,489). Rål. has 716 cards in 382 volumes, Acc. 84 cards in 61, and
Gamla samlingsbeteckningar 528 cards.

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
- **Gamla samlingsbeteckningar** is the last class. Its series are the collections in `NAMED`, by name, and their
  volumes sit under each series as under a letter's.
- **Selecting:** a selected volume is in the URL, e.g. `#signum=v:D+944`. Selecting both a class and one of its
  volumes gives the whole class (OR), and the class row isn't marked when only a volume is selected. Several values
  are separated by commas, and a comma only separates when the next value's level follows (`k:`, `s:`, `v:`), so
  `s:Eichhorn, Konsthist. saml.` stays one value (`splitFacet`).

## 5. Known gaps

- **Shelfmark mid-block:** a shelfmark followed by more text in the same block (`F.l.9:3. bl.75.`) is not found.
- **Ep with no initial** gets the class and a volume but no series (`Ep 4`). Not when a letter or another number
  follows the number: `Ep 11d:1968/69:98` is the OCR's Vp 11d. A zero for the initial is read as O (`Ep O 6`).
- **What is left:** the shelfmarks that still get no value, about 2% of them, are listed by kind in
  [shelfmarks-remaining.md](shelfmarks-remaining.md), with the card numbers.
- **Possible noise:** the H and J sub-series accept any small letter, so a few one-card series such as Ho, Ja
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
